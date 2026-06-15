"""Генерация Markdown и DOCX отчётов."""

from __future__ import annotations

import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any


REPORTS_DIR = Path(__file__).resolve().parent.parent / "reports"


def _ensure_reports_dir() -> Path:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    return REPORTS_DIR


def _slugify(text: str) -> str:
    text = text.strip().lower()
    text = re.sub(r"[^\w\s-]", "", text, flags=re.UNICODE)
    text = re.sub(r"[\s_-]+", "_", text)
    return text[:60] or "report"


def build_markdown(
    topic: str,
    analysis: dict[str, Any],
    sources: list[dict[str, Any]],
    provider_name: str,
    model: str,
) -> str:
    """Собрать Markdown-отчёт из результатов анализа."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    summary = (analysis.get("summary") or "").strip()
    theses = analysis.get("theses") or []
    conclusions = analysis.get("conclusions") or []
    limitations = (analysis.get("limitations") or "").strip()

    lines: list[str] = []
    lines.append(f"# Исследовательский отчёт: {topic}")
    lines.append("")
    lines.append(f"**Дата генерации:** {now}  ")
    lines.append(f"**Тема исследования:** {topic}  ")
    lines.append(f"**LLM-провайдер:** {provider_name} ({model})  ")
    lines.append("")

    lines.append("## Краткое резюме")
    lines.append("")
    lines.append(summary or "_Резюме не сформировано._")
    lines.append("")

    lines.append("## Основные тезисы")
    lines.append("")
    if theses:
        for thesis in theses:
            lines.append(f"- {thesis}")
    else:
        lines.append("_Тезисы не сформированы._")
    lines.append("")

    lines.append("## Основные выводы")
    lines.append("")
    if conclusions:
        for conclusion in conclusions:
            lines.append(f"- {conclusion}")
    else:
        lines.append("_Выводы не сформированы._")
    lines.append("")

    lines.append("## Ограничения исследования")
    lines.append("")
    lines.append(
        limitations
        or (
            "Отчёт сгенерирован автоматически на основе открытых источников "
            "из поисковой выдачи DuckDuckGo. Глубина анализа ограничена "
            "сниппетами поисковика, отсутствует проверка фактов экспертом."
        )
    )
    lines.append("")

    lines.append("## Список источников")
    lines.append("")
    if sources:
        for idx, src in enumerate(sources, start=1):
            title = src.get("title") or src.get("url") or "Источник"
            url = src.get("url") or ""
            lines.append(f"{idx}. [{title}]({url})")
    else:
        lines.append("_Источники не найдены._")
    lines.append("")

    return "\n".join(lines)


def save_markdown(topic: str, markdown_text: str) -> str:
    _ensure_reports_dir()
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    slug = _slugify(topic)
    path = REPORTS_DIR / f"report_{ts}_{slug}.md"
    path.write_text(markdown_text, encoding="utf-8")
    return str(path)


def save_docx(topic: str, analysis: dict[str, Any], sources: list[dict[str, Any]]) -> str:
    """Создать DOCX через python-docx."""
    from docx import Document
    from docx.shared import Pt

    _ensure_reports_dir()
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    slug = _slugify(topic)
    path = REPORTS_DIR / f"report_{ts}_{slug}.docx"

    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)

    doc.add_heading(f"Исследовательский отчёт: {topic}", level=0)
    doc.add_paragraph(f"Дата генерации: {datetime.now():%Y-%m-%d %H:%M:%S}")
    doc.add_paragraph(f"Тема исследования: {topic}")

    doc.add_heading("Краткое резюме", level=1)
    doc.add_paragraph((analysis.get("summary") or "").strip() or "Резюме не сформировано.")

    doc.add_heading("Основные тезисы", level=1)
    theses = analysis.get("theses") or []
    if theses:
        for thesis in theses:
            doc.add_paragraph(thesis, style="List Bullet")
    else:
        doc.add_paragraph("Тезисы не сформированы.")

    doc.add_heading("Основные выводы", level=1)
    conclusions = analysis.get("conclusions") or []
    if conclusions:
        for conclusion in conclusions:
            doc.add_paragraph(conclusion, style="List Bullet")
    else:
        doc.add_paragraph("Выводы не сформированы.")

    doc.add_heading("Ограничения исследования", level=1)
    doc.add_paragraph(
        (analysis.get("limitations") or "").strip()
        or (
            "Отчёт сгенерирован автоматически на основе открытых источников. "
            "Глубина анализа ограничена сниппетами поисковика."
        )
    )

    doc.add_heading("Список источников", level=1)
    if sources:
        for idx, src in enumerate(sources, start=1):
            title = src.get("title") or src.get("url") or "Источник"
            url = src.get("url") or ""
            doc.add_paragraph(f"{idx}. {title} — {url}")
    else:
        doc.add_paragraph("Источники не найдены.")

    doc.save(str(path))
    return str(path)
