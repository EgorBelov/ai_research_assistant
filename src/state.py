"""Состояние агента и узлов pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any


class NodeStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    ERROR = "error"
    SKIPPED = "skipped"


PIPELINE: list[tuple[str, str]] = [
    ("receive_task", "Получение задачи"),
    ("plan_search", "Планирование поиска"),
    ("web_search", "Поиск в интернете"),
    ("analyze_sources", "Анализ источников"),
    ("generate_report", "Генерация отчёта"),
    ("save_files", "Сохранение файлов"),
    ("send_telegram", "Отправка в Telegram"),
    ("done", "Готово"),
]


@dataclass
class NodeState:
    id: str
    label: str
    status: NodeStatus = NodeStatus.PENDING
    started_at: float | None = None
    finished_at: float | None = None
    duration: float | None = None
    error: str | None = None


@dataclass
class LogEntry:
    timestamp: str
    level: str  # info | warn | error | success
    message: str

    @classmethod
    def make(cls, message: str, level: str = "info") -> "LogEntry":
        return cls(
            timestamp=datetime.now().strftime("%H:%M:%S"),
            level=level,
            message=message,
        )


@dataclass
class AgentState:
    """Полное состояние выполнения агента."""

    topic: str = ""
    report_size: str = "medium"  # short | medium | long
    provider_name: str = ""
    model: str = ""

    nodes: dict[str, NodeState] = field(default_factory=dict)
    logs: list[LogEntry] = field(default_factory=list)

    # промежуточные артефакты
    search_queries: list[str] = field(default_factory=list)
    sources: list[dict[str, Any]] = field(default_factory=list)
    analyzed: dict[str, Any] = field(default_factory=dict)
    report_markdown: str = ""

    # результаты
    report_md_path: str | None = None
    report_docx_path: str | None = None
    telegram_status: str = "pending"  # sent | skipped | error
    telegram_detail: str = ""

    total_duration: float = 0.0
    finished: bool = False
    error: str | None = None

    def __post_init__(self) -> None:
        if not self.nodes:
            for node_id, label in PIPELINE:
                self.nodes[node_id] = NodeState(id=node_id, label=label)

    def log(self, message: str, level: str = "info") -> None:
        self.logs.append(LogEntry.make(message, level))
