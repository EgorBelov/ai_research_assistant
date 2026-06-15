"""Провайдер GigaChat (Сбер)."""

from __future__ import annotations

import base64
import os
import ssl
import time
import uuid

import httpx

from .base import LLMProvider


class GigaChatProvider(LLMProvider):
    """Минималистичный async-клиент GigaChat REST API."""

    name = "gigachat"
    DEFAULT_MODEL = "GigaChat-2-Max"

    AUTH_URL = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
    CHAT_URL = "https://gigachat.devices.sberbank.ru/api/v1/chat/completions"

    def __init__(
        self,
        model: str | None = None,
        client_id: str | None = None,
        client_secret: str | None = None,
        scope: str | None = None,
    ) -> None:
        super().__init__(model=model or self.DEFAULT_MODEL)
        self.client_id = client_id or os.getenv("GIGACHAT_CLIENT_ID", "")
        self.client_secret = client_secret or os.getenv("GIGACHAT_CLIENT_SECRET", "")
        self.scope = scope or os.getenv("GIGACHAT_SCOPE", "GIGACHAT_API_PERS")

        if not self.client_id or not self.client_secret:
            raise RuntimeError(
                "GIGACHAT_CLIENT_ID / GIGACHAT_CLIENT_SECRET не заданы."
            )

        self._token: str | None = None
        self._token_expires: float = 0.0
        # У GigaChat корп. сертификат — у пользователей часто нет в системе.
        # Делаем verify=False, чтобы учебный проект не падал на TLS-валидации.
        self._verify: bool | ssl.SSLContext = False

    async def _ensure_token(self) -> str:
        if self._token and time.time() < self._token_expires - 30:
            return self._token

        creds = f"{self.client_id}:{self.client_secret}".encode("utf-8")
        b64 = base64.b64encode(creds).decode("ascii")
        headers = {
            "Authorization": f"Basic {b64}",
            "RqUID": str(uuid.uuid4()),
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
        }
        data = {"scope": self.scope}

        async with httpx.AsyncClient(verify=self._verify, timeout=30.0) as client:
            resp = await client.post(self.AUTH_URL, headers=headers, data=data)
            resp.raise_for_status()
            payload = resp.json()

        self._token = payload["access_token"]
        # expires_at приходит в миллисекундах
        expires_at = payload.get("expires_at")
        if expires_at:
            self._token_expires = float(expires_at) / 1000.0
        else:
            self._token_expires = time.time() + 25 * 60
        return self._token

    async def _generate(self, prompt: str) -> str:
        token = await self._ensure_token()
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "Ты — экспертный ассистент-исследователь. "
                        "Отвечай по делу, на русском языке, чётко и структурировано."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.4,
            "max_tokens": 4096,
        }

        async with httpx.AsyncClient(verify=self._verify, timeout=120.0) as client:
            resp = await client.post(self.CHAT_URL, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()

        try:
            return data["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError, TypeError):
            return ""
