"""Провайдер Google Gemini на актуальном SDK google-genai."""

from __future__ import annotations

import asyncio
import os

from .base import LLMProvider


class GeminiProvider(LLMProvider):
    """Обёртка над google-genai (новый официальный SDK)."""

    name = "gemini"
    DEFAULT_MODEL = "gemini-2.5-flash"

    def __init__(self, model: str | None = None, api_key: str | None = None) -> None:
        super().__init__(model=model or self.DEFAULT_MODEL)
        self.api_key = api_key or os.getenv("GEMINI_API_KEY", "")
        if not self.api_key:
            raise RuntimeError(
                "GEMINI_API_KEY не задан. Укажите ключ в .env или передайте в конструктор."
            )

        try:
            from google import genai  # noqa: WPS433
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError(
                "Не установлен пакет google-genai. Запустите: pip install google-genai"
            ) from exc

        self._client = genai.Client(api_key=self.api_key)

    async def _generate(self, prompt: str) -> str:
        loop = asyncio.get_running_loop()

        def _call() -> str:
            response = self._client.models.generate_content(
                model=self.model,
                contents=prompt,
            )
            text = getattr(response, "text", None)
            if text:
                return text.strip()
            try:
                return response.candidates[0].content.parts[0].text.strip()
            except (AttributeError, IndexError, KeyError, TypeError):
                return ""

        return await loop.run_in_executor(None, _call)
