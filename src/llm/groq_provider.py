"""Провайдер Groq."""

from __future__ import annotations

import asyncio
import os

from .base import LLMProvider


class GroqProvider(LLMProvider):
    """Обёртка над официальным SDK Groq."""

    name = "groq"
    DEFAULT_MODEL = "llama-3.3-70b-versatile"

    def __init__(self, model: str | None = None, api_key: str | None = None) -> None:
        super().__init__(model=model or self.DEFAULT_MODEL)
        self.api_key = api_key or os.getenv("GROQ_API_KEY", "")
        if not self.api_key:
            raise RuntimeError(
                "GROQ_API_KEY не задан. Укажите ключ в .env или передайте в конструктор."
            )

        try:
            from groq import Groq  # noqa: WPS433
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError(
                "Не установлен пакет groq. Запустите: pip install groq"
            ) from exc

        self._client = Groq(api_key=self.api_key)

    async def _generate(self, prompt: str) -> str:
        loop = asyncio.get_running_loop()

        def _call() -> str:
            completion = self._client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "Ты — экспертный ассистент-исследователь. "
                            "Отвечай по делу, на русском языке, чётко и структурировано."
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
                temperature=0.4,
                max_tokens=4096,
            )
            return (completion.choices[0].message.content or "").strip()

        return await loop.run_in_executor(None, _call)
