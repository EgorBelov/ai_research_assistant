"""Базовый интерфейс LLM-провайдера с автоматическим ретраем."""

from __future__ import annotations

import asyncio
from abc import ABC, abstractmethod


class LLMProvider(ABC):
    """Унифицированный интерфейс для всех LLM-провайдеров.

    Агент работает только с этим интерфейсом и ничего не знает
    о конкретной реализации (Gemini, Groq, GigaChat).

    ``generate()`` обрабатывает транзиентные ошибки (503/429/UNAVAILABLE/
    RESOURCE_EXHAUSTED/overloaded) автоматически: 3 попытки с экспонентой
    1.5 → 3.0 → 6.0 секунд. Конкретный провайдер реализует ``_generate()``.
    """

    name: str = "base"
    MAX_RETRIES = 3
    BASE_RETRY_DELAY = 1.5
    RETRY_MARKERS = (
        "503",
        "429",
        "unavailable",
        "resource_exhausted",
        "overloaded",
        "rate limit",
        "too many requests",
        "timeout",
    )

    def __init__(self, model: str | None = None) -> None:
        self.model = model

    @abstractmethod
    async def _generate(self, prompt: str) -> str:
        """Внутренний метод: один вызов модели без ретраев."""
        raise NotImplementedError

    async def generate(self, prompt: str) -> str:
        """Сгенерировать ответ с автоматическим ретраем транзиентных ошибок."""
        last_exc: BaseException | None = None
        for attempt in range(self.MAX_RETRIES):
            try:
                return await self._generate(prompt)
            except Exception as exc:  # noqa: BLE001
                if not _is_transient(exc):
                    raise
                last_exc = exc
                if attempt == self.MAX_RETRIES - 1:
                    break
                delay = self.BASE_RETRY_DELAY * (2 ** attempt)
                await asyncio.sleep(delay)
        if last_exc is not None:
            raise last_exc
        return ""

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} model={self.model!r}>"


def _is_transient(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(marker in msg for marker in LLMProvider.RETRY_MARKERS)
