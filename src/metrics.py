"""Сбор и визуализация метрик выполнения агента."""

from __future__ import annotations

from typing import Any

from .state import AgentState, NodeStatus


def collect_metrics(state: AgentState) -> dict[str, Any]:
    """Собрать сводные метрики по итогам работы."""
    stage_durations = {
        node.label: round(node.duration, 3)
        for node in state.nodes.values()
        if node.duration is not None
    }

    report_chars = len(state.report_markdown)
    report_words = len(state.report_markdown.split()) if state.report_markdown else 0

    return {
        "total_duration": round(state.total_duration, 3),
        "stage_durations": stage_durations,
        "sources_found": len(state.sources),
        "sources_used": len(state.analyzed.get("used_sources", []) or state.sources),
        "report_chars": report_chars,
        "report_words": report_words,
        "telegram_status": state.telegram_status,
        "provider": state.provider_name,
        "model": state.model,
        "errors": [
            {"node": node.id, "error": node.error}
            for node in state.nodes.values()
            if node.status == NodeStatus.ERROR
        ],
    }


def build_durations_dataframe(state: AgentState):
    """Вернуть pandas DataFrame для построения графика длительностей."""
    import pandas as pd

    rows = [
        {"stage": node.label, "seconds": round(node.duration or 0.0, 3)}
        for node in state.nodes.values()
        if node.duration is not None
    ]
    return pd.DataFrame(rows)
