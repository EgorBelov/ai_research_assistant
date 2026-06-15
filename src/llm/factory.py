"""Фабрика LLM-провайдеров."""

from __future__ import annotations

import os

from .base import LLMProvider

AVAILABLE_MODELS: dict[str, list[str]] = {
    "gemini": ["gemini-2.5-flash", "gemini-2.5-pro"],
    "groq": ["llama-3.3-70b-versatile", "deepseek-r1-distill-llama-70b"],
    "gigachat": ["GigaChat-2-Max", "GigaChat-2-Pro"],
}


def create_llm_provider(
    provider: str | None = None,
    model: str | None = None,
) -> LLMProvider:
    """Создать инстанс LLM-провайдера по имени.

    Имя провайдера может быть передано параметром или взято из env LLM_PROVIDER.
    """
    name = (provider or os.getenv("LLM_PROVIDER") or "groq").strip().lower()

    if name == "gemini":
        from .gemini_provider import GeminiProvider

        return GeminiProvider(model=model)
    if name == "groq":
        from .groq_provider import GroqProvider

        return GroqProvider(model=model)
    if name == "gigachat":
        from .gigachat_provider import GigaChatProvider

        return GigaChatProvider(model=model)

    raise ValueError(
        f"Неизвестный LLM-провайдер: {name!r}. "
        f"Доступные: {list(AVAILABLE_MODELS)}"
    )
