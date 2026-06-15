"""Streamlit-интерфейс AI Research Assistant."""

from __future__ import annotations

import asyncio
import os
import threading
import time
from queue import Empty, Queue
from typing import Any

import streamlit as st
from dotenv import load_dotenv

from src.agent import SIZE_HINTS, ResearchAgent
from src.graph_renderer import render_graphviz
from src.llm.factory import AVAILABLE_MODELS, create_llm_provider
from src.metrics import build_durations_dataframe, collect_metrics
from src.state import AgentState
from src.telegram_sender import telegram_configured, telegram_mode

load_dotenv()

st.set_page_config(
    page_title="AI Research Assistant",
    page_icon="🧠",
    layout="wide",
)

# ---------------------------------------------------------------------
# Session state
# ---------------------------------------------------------------------

if "agent_state" not in st.session_state:
    st.session_state.agent_state = None  # type: AgentState | None
if "running" not in st.session_state:
    st.session_state.running = False
if "queue" not in st.session_state:
    st.session_state.queue = None  # type: Queue[AgentState] | None
if "worker" not in st.session_state:
    st.session_state.worker = None  # type: threading.Thread | None
if "metrics" not in st.session_state:
    st.session_state.metrics = None
if "last_error" not in st.session_state:
    st.session_state.last_error = None


# ---------------------------------------------------------------------
# Worker
# ---------------------------------------------------------------------


def _run_agent_in_thread(
    topic: str,
    provider: str,
    model: str,
    size: str,
    queue: "Queue[AgentState]",
) -> None:
    """Запускает агента в отдельном потоке и постит обновления в очередь."""

    def on_update(state: AgentState) -> None:
        # копируем состояние, чтобы UI видел consistent snapshot
        import copy

        queue.put(copy.deepcopy(state))

    try:
        llm = create_llm_provider(provider=provider, model=model)
    except Exception as exc:  # noqa: BLE001
        # формируем «упавший» state, чтобы UI его показал
        state = AgentState(topic=topic, report_size=size)
        state.provider_name = provider
        state.model = model
        state.error = f"Не удалось создать LLM-провайдер: {exc}"
        state.log(state.error, level="error")
        state.finished = True
        queue.put(state)
        return

    agent = ResearchAgent(llm=llm, on_update=on_update)
    state = AgentState(topic=topic, report_size=size)

    async def _main() -> None:
        await agent.run(state)

    try:
        asyncio.run(_main())
    except Exception as exc:  # noqa: BLE001
        state.error = str(exc)
        state.finished = True
        state.log(f"Фатальная ошибка: {exc}", level="error")
        queue.put(state)


# ---------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------

with st.sidebar:
    st.title("AI Research Assistant")
    st.caption("ИИ-агент с live-графом выполнения")

    provider_choice = st.selectbox(
        "LLM провайдер",
        options=list(AVAILABLE_MODELS.keys()),
        index=list(AVAILABLE_MODELS.keys()).index(
            os.getenv("LLM_PROVIDER", "groq").lower()
            if os.getenv("LLM_PROVIDER", "groq").lower() in AVAILABLE_MODELS
            else "groq"
        ),
    )
    model_choice = st.selectbox(
        "Модель",
        options=AVAILABLE_MODELS[provider_choice],
    )
    size_map = {"Краткий": "short", "Средний": "medium", "Подробный": "long"}
    size_label = st.selectbox("Размер отчёта", options=list(size_map.keys()), index=1)
    size_choice = size_map[size_label]

    st.divider()
    st.markdown("**Статус интеграций**")
    mode = telegram_mode()
    mode_label = {
        "bot": "✅ bot-токен",
        "user": "✅ user-сессия",
        "none": "⚠️ не настроен",
    }[mode]
    st.markdown(f"- Telegram: {mode_label}")
    st.markdown(f"- Reports dir: `reports/`")

    st.divider()
    st.markdown(
        "**Подсказка**: создайте `.env` на основе `.env.example`, заполните API-ключи."
    )


# ---------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------

st.title("🧠 AI Research Assistant")
st.markdown(
    "Введите тему исследования. Агент сам построит план, найдёт источники, "
    "проанализирует их, сгенерирует отчёт и (опц.) отправит в Telegram."
)

with st.form("topic_form"):
    topic = st.text_input(
        "Тема исследования",
        value="Влияние искусственного интеллекта на образование",
        placeholder="Например: Влияние ИИ на образование",
    )
    submitted = st.form_submit_button(
        "🚀 Запустить агента",
        disabled=st.session_state.running,
        width="stretch",
    )

if submitted:
    if not topic.strip():
        st.error("Введите тему исследования.")
    else:
        st.session_state.running = True
        st.session_state.metrics = None
        st.session_state.last_error = None
        queue: "Queue[AgentState]" = Queue()
        st.session_state.queue = queue
        # стартовое пустое состояние, чтобы граф отрисовался сразу
        st.session_state.agent_state = AgentState(topic=topic, report_size=size_choice)
        st.session_state.agent_state.provider_name = provider_choice
        st.session_state.agent_state.model = model_choice

        worker = threading.Thread(
            target=_run_agent_in_thread,
            args=(topic, provider_choice, model_choice, size_choice, queue),
            daemon=True,
        )
        worker.start()
        st.session_state.worker = worker

# ---------------------------------------------------------------------
# Render placeholders
# ---------------------------------------------------------------------

col_graph, col_log = st.columns([1, 1])
graph_placeholder = col_graph.empty()
log_placeholder = col_log.empty()

st.divider()
status_placeholder = st.empty()

metrics_placeholder = st.empty()
report_placeholder = st.empty()
files_placeholder = st.empty()


def _render_log(state: AgentState) -> None:
    """Отрисовать live-лог в правой колонке."""
    icon = {"info": "ℹ️", "warn": "⚠️", "error": "❌", "success": "✅"}
    lines: list[str] = ["#### Live-лог"]
    if not state.logs:
        lines.append("_Ожидание событий..._")
    for entry in state.logs[-50:]:
        emoji = icon.get(entry.level, "•")
        lines.append(f"- `{entry.timestamp}` {emoji} {entry.message}")
    log_placeholder.markdown("\n".join(lines))


def _render_graph(state: AgentState) -> None:
    graph_placeholder.markdown("#### Граф выполнения")
    graph_placeholder.graphviz_chart(render_graphviz(state), width="stretch")


def _render_full(state: AgentState) -> None:
    # Один общий контейнер для графа + лога, чтобы перерисовка была атомарной
    with graph_placeholder.container():
        st.markdown("#### Граф выполнения")
        st.graphviz_chart(render_graphviz(state), width="stretch")
    _render_log(state)


def _render_results(state: AgentState) -> None:
    metrics = collect_metrics(state)

    with metrics_placeholder.container():
        st.subheader("📊 Метрики")
        cols = st.columns(4)
        cols[0].metric("Общее время", f"{metrics['total_duration']} сек")
        cols[1].metric("Найдено источников", metrics["sources_found"])
        cols[2].metric("Использовано", metrics["sources_used"])
        cols[3].metric("Объём отчёта", f"{metrics['report_words']} слов")

        df = build_durations_dataframe(state)
        if not df.empty:
            try:
                import plotly.express as px

                fig = px.bar(
                    df,
                    x="stage",
                    y="seconds",
                    title="Время выполнения по этапам",
                )
                st.plotly_chart(fig, width="stretch")
            except Exception:  # noqa: BLE001
                st.bar_chart(df.set_index("stage"))

        st.caption(
            f"Provider: {metrics['provider']} ({metrics['model']}) · "
            f"Telegram: {metrics['telegram_status']}"
        )
        if metrics["errors"]:
            st.error(
                "Ошибки этапов: "
                + ", ".join(f"{e['node']} — {e['error']}" for e in metrics["errors"])
            )

    with report_placeholder.container():
        st.subheader("📄 Предпросмотр отчёта")
        if state.report_markdown:
            st.markdown(state.report_markdown)
        else:
            st.info("Отчёт не сгенерирован.")

    with files_placeholder.container():
        st.subheader("📎 Файлы")
        if state.report_md_path and os.path.exists(state.report_md_path):
            with open(state.report_md_path, "rb") as fh:
                st.download_button(
                    "Скачать Markdown",
                    fh.read(),
                    file_name=os.path.basename(state.report_md_path),
                    mime="text/markdown",
                )
        if state.report_docx_path and os.path.exists(state.report_docx_path):
            with open(state.report_docx_path, "rb") as fh:
                st.download_button(
                    "Скачать DOCX",
                    fh.read(),
                    file_name=os.path.basename(state.report_docx_path),
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
        if state.telegram_status == "sent":
            st.success(f"Telegram: {state.telegram_detail}")
        elif state.telegram_status == "skipped":
            st.warning(f"Telegram: {state.telegram_detail}")
        elif state.telegram_status == "error":
            st.error(f"Telegram: {state.telegram_detail}")


# ---------------------------------------------------------------------
# Live loop: пока worker жив — забираем обновления из очереди
# ---------------------------------------------------------------------

if st.session_state.agent_state is not None:
    state: AgentState = st.session_state.agent_state
    _render_full(state)

if st.session_state.running:
    queue = st.session_state.queue
    worker = st.session_state.worker
    status_placeholder.info("⏳ Агент работает…")

    while True:
        try:
            new_state = queue.get(timeout=0.4)
            st.session_state.agent_state = new_state
            _render_full(new_state)
            if new_state.finished:
                break
        except Empty:
            if worker is not None and not worker.is_alive():
                # вычерпываем хвост
                while True:
                    try:
                        new_state = queue.get_nowait()
                        st.session_state.agent_state = new_state
                    except Empty:
                        break
                _render_full(st.session_state.agent_state)
                break

    st.session_state.running = False
    state = st.session_state.agent_state
    if state and state.error and not any(
        n.error for n in state.nodes.values()
    ):
        status_placeholder.error(f"Ошибка: {state.error}")
    elif state and state.finished:
        status_placeholder.success("✅ Агент завершил работу.")

# финальный рендер результатов
if (
    st.session_state.agent_state is not None
    and st.session_state.agent_state.finished
):
    _render_results(st.session_state.agent_state)
