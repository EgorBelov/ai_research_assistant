"""Генерирует REPORT.docx из структуры отчёта по лабораторной работе."""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "REPORT.docx"


def _shade(cell, hex_color: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    tc_pr.append(shd)


def screenshot_box(doc: Document, number: int, caption: str) -> None:
    """Жёлтый блок-плейсхолдер под скриншот."""
    table = doc.add_table(rows=1, cols=1)
    table.autofit = True
    cell = table.rows[0].cells[0]
    _shade(cell, "FFF3B0")
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(f"📷 Скриншот {number}. {caption}")
    run.bold = True
    run.font.size = Pt(11)
    run.font.color.rgb = RGBColor(0x66, 0x4D, 0x00)
    doc.add_paragraph()


def code_block(doc: Document, text: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.6)
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(6)
    run = p.add_run(text)
    run.font.name = "Menlo"
    run.font.size = Pt(9)
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs"):
        rfonts.set(qn(attr), "Menlo")


def add_table(doc: Document, headers: list[str], rows: list[list[str]]) -> None:
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.style = "Light Grid Accent 1"
    hdr_cells = table.rows[0].cells
    for i, h in enumerate(headers):
        hdr_cells[i].text = h
        for run in hdr_cells[i].paragraphs[0].runs:
            run.bold = True
    for r_idx, row in enumerate(rows, start=1):
        for c_idx, val in enumerate(row):
            table.rows[r_idx].cells[c_idx].text = val
    doc.add_paragraph()


def main() -> None:
    doc = Document()

    # ---------- базовые стили ----------
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)

    # ---------- титул ----------
    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = title.add_run("Отчёт по лабораторной работе")
    r.bold = True
    r.font.size = Pt(20)

    sub = doc.add_paragraph()
    sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub.add_run("AI Research Assistant with Live Execution Graph").italic = True

    meta = doc.add_paragraph()
    meta.alignment = WD_ALIGN_PARAGRAPH.CENTER
    meta.add_run("Автор: Белов Егор   ·   Дата: 15.06.2026\n")
    meta.add_run("Репозиторий: https://github.com/EgorBelov/ai_research_assistant")

    doc.add_paragraph()

    # ---------- 1. Цель ----------
    doc.add_heading("1. Цель работы", level=1)
    doc.add_paragraph(
        "Разработать ИИ-агента, который по теме на естественном языке самостоятельно "
        "проводит исследование: строит план поиска, ищет источники в интернете, анализирует "
        "их с помощью LLM, формирует исследовательский отчёт в Markdown и DOCX, сохраняет "
        "в файл и отправляет результат в Telegram. Пользователь должен видеть live-граф "
        "выполнения, обновляющийся в реальном времени."
    )
    doc.add_paragraph(
        "Принципиально, что это именно агент, а не чат-бот: пользователь задаёт цель, "
        "а агент сам выбирает последовательность инструментов (поисковик, LLM, генератор "
        "отчёта, Telegram) и оркеструет их в pipeline с явным состоянием."
    )

    # ---------- 2. Технологии ----------
    doc.add_heading("2. Используемые технологии", level=1)
    add_table(
        doc,
        ["Назначение", "Инструмент"],
        [
            ["Язык программирования", "Python 3.11+"],
            ["Интерфейс", "Streamlit"],
            ["Поиск в интернете", "ddgs (DuckDuckGo Search)"],
            ["Генерация отчёта", "python-docx, markdown"],
            ["Telegram", "Bot API (httpx) + Telethon (fallback)"],
            ["LLM-провайдеры", "Gemini (google-genai), Groq, GigaChat"],
            ["Визуализация графа", "Graphviz"],
            ["Метрики", "Plotly, Pandas"],
            ["Конфигурация", "python-dotenv"],
        ],
    )

    # ---------- 3. Архитектура ----------
    doc.add_heading("3. Архитектура проекта", level=1)
    code_block(
        doc,
        "ai_research_assistant/\n"
        "├── app.py                  # Streamlit UI: форма + live-граф + лог + результаты\n"
        "├── requirements.txt\n"
        "├── README.md\n"
        "├── .env.example\n"
        "├── reports/                # сгенерированные .md / .docx\n"
        "├── tools/\n"
        "│   ├── auth_telegram.py    # одноразовая авторизация Telethon\n"
        "│   └── get_chat_id.py      # поиск chat_id для bot-режима\n"
        "└── src/\n"
        "    ├── agent.py            # ResearchAgent — 8-этапный async pipeline\n"
        "    ├── state.py            # AgentState, NodeStatus, LogEntry\n"
        "    ├── graph_renderer.py   # рендер графа (Graphviz + Mermaid)\n"
        "    ├── search_engine.py    # DuckDuckGo + дедупликация\n"
        "    ├── report_generator.py # Markdown + DOCX\n"
        "    ├── telegram_sender.py  # Bot API / Telethon\n"
        "    ├── metrics.py          # метрики этапов\n"
        "    └── llm/\n"
        "        ├── base.py             # абстракция LLMProvider + auto-retry\n"
        "        ├── factory.py          # create_llm_provider(...)\n"
        "        ├── gemini_provider.py\n"
        "        ├── groq_provider.py\n"
        "        └── gigachat_provider.py\n",
    )
    doc.add_paragraph(
        "Основной агент не знает про конкретные LLM — он работает только с интерфейсом "
        "LLMProvider. Это позволяет менять провайдера прямо в UI без правки бизнес-логики."
    )
    screenshot_box(doc, 1, "Дерево проекта в IDE (Finder / VS Code / PyCharm)")

    # ---------- 4. Pipeline ----------
    doc.add_heading("4. Pipeline агента", level=1)
    doc.add_paragraph(
        "Агент выполняет 8 этапов, каждый — узел в графе со своим статусом:"
    )
    code_block(
        doc,
        "receive_task → plan_search → web_search → analyze_sources\n"
        "            → generate_report → save_files → send_telegram → done",
    )
    add_table(
        doc,
        ["Узел", "Действие"],
        [
            ["receive_task", "Получение темы от пользователя"],
            ["plan_search", "LLM генерирует 3–5 поисковых запросов"],
            ["web_search", "Поиск в DuckDuckGo, дедупликация, 5–10 источников"],
            [
                "analyze_sources",
                "LLM возвращает JSON: summary, theses, conclusions, limitations, used_sources",
            ],
            ["generate_report", "Сборка Markdown из результатов анализа"],
            ["save_files", "Сохранение .md и .docx в reports/"],
            ["send_telegram", "Отправка отчёта (Bot API) или skipped"],
            ["done", "Завершение"],
        ],
    )
    doc.add_paragraph(
        "Цветовая схема узлов: pending — серый, running — жёлтый (с анимированным "
        "спиннером ◐◑◒◓), done — зелёный (показывает длительность), error — красный, "
        "skipped — тёмно-серый."
    )
    screenshot_box(
        doc, 2,
        "Схема графа выполнения (из приложения, в момент когда часть узлов done, часть pending)",
    )

    # ---------- 5. Интерфейс ----------
    doc.add_heading("5. Интерфейс", level=1)
    doc.add_paragraph(
        "Главный экран Streamlit состоит из:"
    )
    for bullet in [
        "сайдбара с выбором LLM-провайдера, модели, размера отчёта;",
        "индикатора статуса Telegram-интеграции;",
        "формы ввода темы исследования;",
        "кнопки запуска агента.",
    ]:
        doc.add_paragraph(bullet, style="List Bullet")
    screenshot_box(doc, 3, "Главный экран Streamlit с сайдбаром и формой ввода темы")

    # ---------- 6. Live-граф ----------
    doc.add_heading("6. Live-граф во время работы", level=1)
    doc.add_paragraph(
        "Во время выполнения пользователь видит, на каком этапе находится агент: "
        "у активного узла горит жёлтый цвет и крутится спиннер, у завершённых — "
        "зелёный + длительность в секундах."
    )
    screenshot_box(
        doc, 4,
        "Live-граф в момент работы (один узел running, остальные done/pending)",
    )

    # ---------- 7. Live-лог ----------
    doc.add_heading("7. Live-лог", level=1)
    doc.add_paragraph(
        "Логи пополняются в реальном времени и включают как технические события "
        "(«Сформированы поисковые запросы», «Найдено N источников», «Создан DOCX»), "
        "так и фоновые «болталки» от агента — забавные сообщения, чтобы интерфейс не "
        "выглядел замёрзшим во время долгих этапов:"
    )
    for bullet in [
        "🦆 Уточка ныряет за источниками…",
        "🧠 Раскладываю мысли по полочкам…",
        "✍️ Пишу как Толстой, но короче…",
    ]:
        doc.add_paragraph(bullet, style="List Bullet")
    screenshot_box(
        doc, 5,
        "Live-лог с цветными иконками и забавными сообщениями",
    )

    # ---------- 8. Метрики ----------
    doc.add_heading("8. Метрики и предпросмотр отчёта", level=1)
    doc.add_paragraph("После завершения работы агент показывает:")
    for bullet in [
        "общее время работы;",
        "количество найденных и использованных источников;",
        "объём отчёта в словах;",
        "столбчатый график длительности по этапам (Plotly);",
        "сам отчёт в Markdown-предпросмотре;",
        "кнопки скачивания .md и .docx.",
    ]:
        doc.add_paragraph(bullet, style="List Bullet")
    screenshot_box(doc, 6, "Метрики + график длительностей этапов")
    screenshot_box(
        doc, 7,
        "Предпросмотр отчёта в Streamlit + кнопки «Скачать Markdown / DOCX»",
    )

    # ---------- 9. Файлы ----------
    doc.add_heading("9. Файлы отчёта", level=1)
    doc.add_paragraph("Каждый запуск создаёт два файла в reports/:")
    for bullet in [
        "report_<timestamp>_<slug>.md",
        "report_<timestamp>_<slug>.docx",
    ]:
        doc.add_paragraph(bullet, style="List Bullet")
    doc.add_paragraph(
        "Структура отчёта: заголовок, дата, тема, краткое резюме, основные тезисы, "
        "основные выводы, ограничения исследования, список источников."
    )
    screenshot_box(doc, 8, "Открытый DOCX в Word / LibreOffice")

    # ---------- 10. Telegram ----------
    doc.add_heading("10. Telegram-интеграция", level=1)
    doc.add_paragraph("Поддерживаются два режима:")
    doc.add_paragraph(
        "1. Bot API (рекомендуется) — токен от @BotFather + chat_id, найденный "
        "скриптом tools/get_chat_id.py. Работает через обычный HTTPS, без SMS и "
        "без антифрод-блока."
    )
    doc.add_paragraph(
        "2. Telethon user-сессия — fallback через tools/auth_telegram.py."
    )
    doc.add_paragraph(
        "После завершения работы в Telegram приходят сообщение и DOCX-файл с отчётом."
    )
    screenshot_box(
        doc, 9,
        "Чат с ботом в Telegram — пришло сообщение и DOCX-файл",
    )

    # ---------- 11. Надёжность ----------
    doc.add_heading("11. Надёжность", level=1)
    for bullet in [
        "Каждый этап обёрнут в async-контекстный менеджер _stage(...), который "
        "автоматически проставляет статусы (running → done / error) и считает длительность.",
        "LLMProvider.generate() делает до 3 ретраев с экспонентой 1.5 → 3 → 6 сек "
        "при транзиентных ошибках (503/429/UNAVAILABLE).",
        "Если LLM недоступна — используются fallback-ветки (plan_search берёт стандартный "
        "набор запросов, analyze_sources строит анализ по title + snippet источников).",
        "Если Telegram не настроен — узел send_telegram помечается как skipped, "
        "приложение продолжает работу.",
    ]:
        doc.add_paragraph(bullet, style="List Bullet")
    screenshot_box(
        doc, 10,
        "(опционально) Пример работы fallback — узел send_telegram skipped или "
        "предупреждение в логах",
    )

    # ---------- 12. Вывод ----------
    doc.add_heading("12. Вывод", level=1)
    doc.add_paragraph(
        "В рамках работы реализован полноценный автономный ИИ-агент, который:"
    )
    for bullet in [
        "принимает цель на естественном языке;",
        "сам декомпозирует её на план действий;",
        "использует набор инструментов (поисковик, LLM, файловая система, Telegram) "
        "для достижения цели;",
        "возвращает пользователю готовый артефакт — структурированный исследовательский отчёт.",
    ]:
        doc.add_paragraph(bullet, style="List Bullet")
    doc.add_paragraph(
        "Архитектура полностью отвязывает бизнес-логику агента от конкретного LLM-провайдера "
        "(через интерфейс LLMProvider), что позволяет расширять систему новыми моделями "
        "без правки агента. Live-граф и live-лог делают работу агента полностью прозрачной "
        "для пользователя."
    )

    # ---------- Приложение А ----------
    doc.add_heading("Приложение А. Запуск", level=1)
    code_block(
        doc,
        "git clone git@github.com:EgorBelov/ai_research_assistant.git\n"
        "cd ai_research_assistant\n\n"
        "python3 -m venv .venv\n"
        "source .venv/bin/activate\n"
        "pip install -r requirements.txt\n\n"
        "cp .env.example .env   # затем заполнить ключи\n\n"
        "streamlit run app.py",
    )
    doc.add_paragraph(
        "Открыть http://localhost:8501 → выбрать LLM/модель/размер отчёта → ввести "
        "тему → нажать «🚀 Запустить агента»."
    )

    # ---------- футер со ссылкой ----------
    doc.add_paragraph()
    footer = doc.add_paragraph()
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fr = footer.add_run(
        "Исходный код: https://github.com/EgorBelov/ai_research_assistant"
    )
    fr.italic = True
    fr.font.size = Pt(9)
    fr.font.color.rgb = RGBColor(0x55, 0x55, 0x55)

    doc.save(str(OUT))
    print(f"OK → {OUT}")


if __name__ == "__main__":
    main()
