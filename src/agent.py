"""Ядро ИИ-агента: pipeline и оркестрация этапов."""

from __future__ import annotations

import asyncio
import json
import random
import re
import time
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Callable

from .llm import LLMProvider
from .report_generator import build_markdown, save_docx, save_markdown
from .search_engine import search_web
from .state import AgentState, NodeStatus
from .telegram_sender import send_report, telegram_configured

# Подсказка пользователю: насколько глубокий нужен отчёт
SIZE_HINTS: dict[str, dict[str, Any]] = {
    "short": {
        "label": "краткий",
        "queries": 3,
        "per_query": 3,
        "max_sources": 5,
        "theses": "3-4",
        "summary_chars": "400-700",
    },
    "medium": {
        "label": "средний",
        "queries": 4,
        "per_query": 4,
        "max_sources": 8,
        "theses": "5-7",
        "summary_chars": "800-1200",
    },
    "long": {
        "label": "подробный",
        "queries": 5,
        "per_query": 4,
        "max_sources": 10,
        "theses": "7-10",
        "summary_chars": "1400-2000",
    },
}


ProgressCallback = Callable[[AgentState], None]


# Весёлые сообщения, которые «болталка» подкидывает в лог,
# пока соответствующий этап ещё работает.
STAGE_CHATTER: dict[str, list[str]] = {
    "plan_search": [
        "🗺️ Чешу затылок и думаю, что бы такого нагуглить…",
        "🎯 Прицеливаюсь в правильные ключевые слова…",
        "🧩 Подбираю формулировки, как ключи к замку…",
        "🤔 А если зайти с другой стороны?..",
        "📐 Расставляю запросы по углам, чтобы накрыть тему целиком…",
    ],
    "web_search": [
        "🔎 Шарюсь по интернету как кот по коробкам…",
        "📡 Дёргаю DuckDuckGo за хвост…",
        "🌐 Открываю одну вкладку, потом ещё одну, потом ещё двадцать…",
        "🦆 Уточка ныряет за источниками…",
        "🗂️ Складываю ссылки аккуратной стопочкой…",
        "🧹 Подметаю дубли вениками…",
    ],
    "analyze_sources": [
        "🧠 Раскладываю мысли по полочкам…",
        "📚 Читаю быстрее, чем кажется по выражению лица…",
        "🤓 Хмммм, интересный тезис…",
        "🪄 Превращаю сниппеты в инсайты…",
        "⚖️ Взвешиваю аргументы на воображаемых весах…",
        "🧪 Капаю немного логики в пробирку…",
    ],
    "generate_report": [
        "✍️ Пишу как Толстой, но короче…",
        "📝 Подбираю слова поинтереснее…",
        "🎨 Раскрашиваю заголовки…",
        "🧱 Кирпичик к кирпичику складываю отчёт…",
    ],
    "save_files": [
        "💾 Заворачиваю отчёт в .docx как подарок…",
        "🗃️ Прячу копии в reports/, чтобы не потерялись…",
    ],
    "send_telegram": [
        "📨 Седлаю почтового голубя…",
        "🐦 Голубь несёт DOCX, не уронил бы…",
        "📡 Стучусь в Telegram, открывайте…",
    ],
}


class ResearchAgent:
    """Агент, который автономно проводит исследование по теме."""

    def __init__(self, llm: LLMProvider, on_update: ProgressCallback | None = None) -> None:
        self.llm = llm
        self.on_update = on_update or (lambda _state: None)

    # ------------------------------------------------------------------
    # Утилиты управления состоянием узлов
    # ------------------------------------------------------------------

    def _notify(self, state: AgentState) -> None:
        try:
            self.on_update(state)
        except Exception:  # noqa: BLE001
            # callback не должен ронять pipeline
            pass

    async def _chatter(self, state: AgentState, node_id: str) -> None:
        """Фоновая «болталка»: пока этап работает — подкидывает весёлые
        сообщения в лог и оживляет граф периодическими notify."""
        messages = list(STAGE_CHATTER.get(node_id, []))
        if not messages:
            # для коротких этапов всё равно дадим графу пульсировать
            try:
                while True:
                    await asyncio.sleep(0.8)
                    self._notify(state)
            except asyncio.CancelledError:
                return

        random.shuffle(messages)
        idx = 0
        # короткая пауза перед первой шуткой, чтобы быстрые этапы
        # не успели насыпать чатера лишнего
        try:
            await asyncio.sleep(random.uniform(1.2, 2.0))
            while True:
                state.log(messages[idx % len(messages)], level="info")
                self._notify(state)
                idx += 1
                # между шутками — короткие пульсы для спиннера на графе
                for _ in range(random.randint(3, 5)):
                    await asyncio.sleep(0.8)
                    self._notify(state)
        except asyncio.CancelledError:
            return

    @asynccontextmanager
    async def _stage(self, state: AgentState, node_id: str) -> AsyncIterator[None]:
        node = state.nodes[node_id]
        node.status = NodeStatus.RUNNING
        node.started_at = time.time()
        self._notify(state)

        chatter_task = asyncio.create_task(self._chatter(state, node_id))

        try:
            yield
        except Exception as exc:  # noqa: BLE001
            node.status = NodeStatus.ERROR
            node.error = str(exc)
            node.finished_at = time.time()
            node.duration = node.finished_at - (node.started_at or node.finished_at)
            state.log(f"Ошибка на этапе {node.label}: {exc}", level="error")
            self._notify(state)
            raise
        else:
            if node.status == NodeStatus.RUNNING:
                node.status = NodeStatus.DONE
            node.finished_at = time.time()
            node.duration = node.finished_at - (node.started_at or node.finished_at)
            self._notify(state)
        finally:
            chatter_task.cancel()
            try:
                await chatter_task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass

    # ------------------------------------------------------------------
    # Сами этапы pipeline
    # ------------------------------------------------------------------

    async def _stage_receive_task(self, state: AgentState) -> None:
        async with self._stage(state, "receive_task"):
            if not state.topic.strip():
                raise ValueError("Тема исследования пуста.")
            greetings = [
                "👋 Привет! Я ИИ-агент, надеваю аналитические очки…",
                "🤖 Беру тему в работу. Кофе у меня уже есть.",
                "🧭 Прокладываю маршрут к истине…",
            ]
            state.log(random.choice(greetings), level="info")
            state.log(f"Получена тема исследования: «{state.topic}»", level="info")
            state.log(
                f"LLM-провайдер: {state.provider_name} · модель: {state.model}",
                level="info",
            )

    async def _stage_plan_search(self, state: AgentState) -> None:
        async with self._stage(state, "plan_search"):
            hints = SIZE_HINTS[state.report_size]
            prompt = (
                f"Тебе нужно подготовить план веб-поиска по теме исследования.\n"
                f"Тема: «{state.topic}».\n"
                f"Сформируй {hints['queries']} различных поисковых запросов на русском "
                f"и/или английском языке, которые лучше всего покроют тему "
                f"с разных сторон (определения, статистика, кейсы, критика, прогнозы).\n"
                f"Ответ верни СТРОГО как JSON-массив строк, без пояснений. "
                f"Пример: [\"запрос 1\", \"запрос 2\"]."
            )
            queries: list[str] = []
            try:
                raw = await self.llm.generate(prompt)
                queries = _parse_query_list(raw)
            except Exception as exc:  # noqa: BLE001
                state.log(
                    f"LLM-планирование не удалось ({_short_err(exc)}). "
                    "Использую стандартный набор запросов.",
                    level="warn",
                )

            if not queries:
                queries = _fallback_queries(state.topic, hints["queries"])

            state.search_queries = queries[: hints["queries"]]
            state.log(
                "Сформированы поисковые запросы: "
                + "; ".join(state.search_queries),
                level="info",
            )

    async def _stage_web_search(self, state: AgentState) -> None:
        async with self._stage(state, "web_search"):
            hints = SIZE_HINTS[state.report_size]
            sources = await search_web(
                state.search_queries,
                per_query=hints["per_query"],
                target_total=hints["max_sources"] + 2,
            )
            state.sources = sources
            state.log(f"Найдено источников: {len(sources)}", level="info")
            if not sources:
                state.log("DuckDuckGo не вернул источников.", level="warn")

    async def _stage_analyze_sources(self, state: AgentState) -> None:
        async with self._stage(state, "analyze_sources"):
            hints = SIZE_HINTS[state.report_size]
            if not state.sources:
                state.analyzed = _fallback_analysis(state.topic, [], hints)
                state.log("Источников нет, использован fallback-анализ.", level="warn")
                return

            sources_block = _format_sources_for_llm(state.sources)
            prompt = (
                f"Ты — аналитик-исследователь. Тема: «{state.topic}».\n"
                f"Размер отчёта: {hints['label']}.\n\n"
                f"Ниже — найденные источники (title + snippet). "
                f"Выбери самые релевантные, обобщи их и подготовь анализ.\n\n"
                f"ИСТОЧНИКИ:\n{sources_block}\n\n"
                f"Верни СТРОГО валидный JSON со схемой:\n"
                "{\n"
                '  "summary": "краткое резюме на ' + hints["summary_chars"] + ' символов",\n'
                '  "theses": ["тезис 1", "тезис 2", ...],   // '
                + hints["theses"]
                + " пунктов\n"
                '  "conclusions": ["вывод 1", "вывод 2", ...],   // 3-5 пунктов\n'
                '  "limitations": "ограничения исследования",\n'
                '  "used_sources": [1, 2, 3]   // номера использованных источников из списка выше\n'
                "}\n"
                "Не добавляй комментариев вне JSON."
            )
            try:
                raw = await self.llm.generate(prompt)
                parsed = _parse_json_object(raw)
            except Exception as exc:  # noqa: BLE001
                state.log(
                    f"LLM-анализ не удался даже после ретраев ({_short_err(exc)}). "
                    "Переключаюсь на fallback на основе сниппетов.",
                    level="warn",
                )
                parsed = None

            if not parsed:
                parsed = _fallback_analysis(state.topic, state.sources, hints)

            # нормализуем used_sources
            used_idx = parsed.get("used_sources") or []
            used_sources: list[dict[str, Any]] = []
            for raw_idx in used_idx:
                try:
                    i = int(raw_idx) - 1
                    if 0 <= i < len(state.sources):
                        used_sources.append(state.sources[i])
                except (TypeError, ValueError):
                    continue
            if not used_sources:
                used_sources = state.sources[: hints["max_sources"]]
            parsed["used_sources"] = used_sources

            state.analyzed = parsed
            state.log(
                f"Источники проанализированы. Использовано: {len(used_sources)}.",
                level="info",
            )

    async def _stage_generate_report(self, state: AgentState) -> None:
        async with self._stage(state, "generate_report"):
            used_sources = state.analyzed.get("used_sources") or state.sources
            state.report_markdown = build_markdown(
                topic=state.topic,
                analysis=state.analyzed,
                sources=used_sources,
                provider_name=state.provider_name,
                model=state.model,
            )
            state.log("Сформирован Markdown отчёт.", level="success")

    async def _stage_save_files(self, state: AgentState) -> None:
        async with self._stage(state, "save_files"):
            used_sources = state.analyzed.get("used_sources") or state.sources
            md_path = save_markdown(state.topic, state.report_markdown)
            state.report_md_path = md_path
            state.log(f"Создан Markdown: {md_path}", level="success")

            docx_path = save_docx(state.topic, state.analyzed, used_sources)
            state.report_docx_path = docx_path
            state.log(f"Создан DOCX: {docx_path}", level="success")

    async def _stage_send_telegram(self, state: AgentState) -> None:
        node = state.nodes["send_telegram"]
        node.started_at = time.time()

        if not telegram_configured():
            node.status = NodeStatus.SKIPPED
            node.finished_at = time.time()
            node.duration = node.finished_at - node.started_at
            state.telegram_status = "skipped"
            state.telegram_detail = "Telegram не настроен — этап пропущен."
            state.log(state.telegram_detail, level="warn")
            self._notify(state)
            return

        node.status = NodeStatus.RUNNING
        self._notify(state)

        chatter_task = asyncio.create_task(self._chatter(state, "send_telegram"))

        message = (
            f"Отчёт по теме: «{state.topic}»\n"
            f"Провайдер: {state.provider_name} ({state.model})\n"
            f"Источников использовано: {len(state.analyzed.get('used_sources', []))}\n"
        )
        try:
            result = await send_report(
                message=message,
                docx_path=state.report_docx_path,
                md_path=state.report_md_path,
            )
        finally:
            chatter_task.cancel()
            try:
                await chatter_task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
        state.telegram_status = result["status"]
        state.telegram_detail = result["detail"]
        node.finished_at = time.time()
        node.duration = node.finished_at - node.started_at

        if result["status"] == "sent":
            node.status = NodeStatus.DONE
            state.log(f"Отчёт отправлен в Telegram. {result['detail']}", level="success")
        elif result["status"] == "skipped":
            node.status = NodeStatus.SKIPPED
            state.log(result["detail"], level="warn")
        else:
            node.status = NodeStatus.ERROR
            node.error = result["detail"]
            state.log(f"Telegram: {result['detail']}", level="error")

        self._notify(state)

    async def _stage_done(self, state: AgentState) -> None:
        async with self._stage(state, "done"):
            state.log("Задача завершена.", level="success")

    # ------------------------------------------------------------------
    # Точка входа
    # ------------------------------------------------------------------

    async def run(self, state: AgentState) -> AgentState:
        state.provider_name = self.llm.name
        state.model = self.llm.model or ""
        start = time.time()

        stages: list[Callable[[AgentState], Any]] = [
            self._stage_receive_task,
            self._stage_plan_search,
            self._stage_web_search,
            self._stage_analyze_sources,
            self._stage_generate_report,
            self._stage_save_files,
            self._stage_send_telegram,
            self._stage_done,
        ]

        try:
            for stage in stages:
                await stage(state)
        except Exception as exc:  # noqa: BLE001
            state.error = str(exc)
            state.log(f"Pipeline остановлен: {exc}", level="error")

        state.total_duration = time.time() - start
        state.finished = True
        self._notify(state)
        return state


# ---------------------------------------------------------------------
# Парсеры/fallback'и
# ---------------------------------------------------------------------


def _short_err(exc: Exception) -> str:
    """Укоротить сообщение об ошибке для лога — берём первую строку, до 160 симв."""
    msg = str(exc).strip().splitlines()[0] if str(exc).strip() else exc.__class__.__name__
    return msg[:160] + ("…" if len(msg) > 160 else "")


_JSON_BLOCK_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)


def _strip_code_fence(text: str) -> str:
    match = _JSON_BLOCK_RE.search(text)
    if match:
        return match.group(1).strip()
    return text.strip()


def _parse_query_list(raw: str) -> list[str]:
    cleaned = _strip_code_fence(raw)
    # пробуем JSON
    try:
        data = json.loads(cleaned)
        if isinstance(data, list):
            return [str(x).strip() for x in data if str(x).strip()]
    except json.JSONDecodeError:
        pass

    # fallback: построчно
    queries: list[str] = []
    for line in cleaned.splitlines():
        line = line.strip().lstrip("-*0123456789.").strip().strip('"').strip("'")
        if line:
            queries.append(line)
    return queries


def _parse_json_object(raw: str) -> dict[str, Any] | None:
    cleaned = _strip_code_fence(raw)
    # ищем первую { ... }
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    candidate = cleaned[start : end + 1]
    try:
        data = json.loads(candidate)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        return None
    return None


def _fallback_queries(topic: str, count: int) -> list[str]:
    base = [
        topic,
        f"{topic} обзор",
        f"{topic} статистика",
        f"{topic} плюсы и минусы",
        f"{topic} перспективы",
        f"{topic} исследования",
    ]
    return base[:count]


def _format_sources_for_llm(sources: list[dict[str, Any]]) -> str:
    lines: list[str] = []
    for idx, src in enumerate(sources, start=1):
        title = (src.get("title") or "").strip()
        url = (src.get("url") or "").strip()
        snippet = (src.get("snippet") or "").strip()
        lines.append(f"[{idx}] {title}\n    URL: {url}\n    {snippet}")
    return "\n".join(lines)


def _fallback_analysis(
    topic: str,
    sources: list[dict[str, Any]],
    hints: dict[str, Any],
) -> dict[str, Any]:
    """Простой анализ без LLM — на случай недоступности модели."""
    theses: list[str] = []
    for src in sources[: int(str(hints["theses"]).split("-")[-1])]:
        title = (src.get("title") or "").strip()
        snippet = (src.get("snippet") or "").strip()
        if title and snippet:
            theses.append(f"{title}: {snippet[:200]}")
        elif title:
            theses.append(title)

    summary_parts = [src.get("snippet", "")[:300] for src in sources[:3]]
    summary = (
        f"Резюме по теме «{topic}» сформировано без участия LLM "
        f"на основе сниппетов поисковика. Основные акценты: "
        + " | ".join(p for p in summary_parts if p)
    )

    return {
        "summary": summary,
        "theses": theses or [f"Тезисов по теме «{topic}» не выявлено."],
        "conclusions": [
            f"Тема «{topic}» обсуждается в найденных источниках.",
            "Для углублённого анализа требуется ручная экспертная проверка.",
        ],
        "limitations": (
            "LLM-анализ был недоступен; использован fallback на основе сниппетов "
            "поисковика. Глубина и точность ограничены."
        ),
        "used_sources": list(range(1, min(len(sources), hints["max_sources"]) + 1)),
    }
