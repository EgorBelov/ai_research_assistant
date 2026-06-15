"""Отправка отчётов в Telegram.

Поддерживается два режима:

1. **Bot API** (рекомендуется). Активируется при наличии переменных
   ``TELEGRAM_BOT_TOKEN`` и ``TELEGRAM_CHAT_ID``. Использует обычный
   HTTPS Bot API через httpx — без сессий, без SMS, без антифрода
   на login.

2. **Telethon user-сессия** (fallback). Используется только если bot-токен
   не задан, но есть ``TELEGRAM_API_ID`` / ``TELEGRAM_API_HASH`` и
   созданный ``*.session`` файл.

Если ничего из этого не настроено — отправка пропускается, pipeline
помечает узел ``send_telegram`` как ``skipped``.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv

# Подхватываем .env в самом модуле — даже если приложение давно запущено
# и пользователь только что положил TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID.
_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"


def _reload_env() -> None:
    if _ENV_PATH.exists():
        load_dotenv(_ENV_PATH, override=False)

BOT_API_BASE = "https://api.telegram.org/bot{token}"


# ---------------------------------------------------------------------
# Определение доступного режима
# ---------------------------------------------------------------------


def _bot_configured() -> bool:
    _reload_env()
    return bool(
        (os.getenv("TELEGRAM_BOT_TOKEN") or "").strip()
        and (os.getenv("TELEGRAM_CHAT_ID") or "").strip()
    )


def _user_configured() -> bool:
    _reload_env()
    return bool(
        (os.getenv("TELEGRAM_API_ID") or "").strip()
        and (os.getenv("TELEGRAM_API_HASH") or "").strip()
    )


def telegram_configured() -> bool:
    return _bot_configured() or _user_configured()


def telegram_mode() -> str:
    """Возвращает 'bot' | 'user' | 'none' для UI."""
    if _bot_configured():
        return "bot"
    if _user_configured():
        return "user"
    return "none"


# ---------------------------------------------------------------------
# Bot API режим (через httpx)
# ---------------------------------------------------------------------


async def _send_via_bot(
    message: str,
    docx_path: str | None,
    md_path: str | None,
) -> dict[str, Any]:
    token = os.environ["TELEGRAM_BOT_TOKEN"].strip()
    chat_id = os.environ["TELEGRAM_CHAT_ID"].strip()

    base = BOT_API_BASE.format(token=token)

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                f"{base}/sendMessage",
                json={
                    "chat_id": chat_id,
                    "text": message,
                    "disable_web_page_preview": True,
                },
            )
            data = resp.json()
            if not data.get("ok"):
                return {
                    "status": "error",
                    "detail": (
                        f"sendMessage: {data.get('description', resp.text)}. "
                        "Убедись, что ты сам отправил /start своему боту."
                    ),
                }

            for path in (docx_path, md_path):
                if not path:
                    continue
                p = Path(path)
                if not p.exists():
                    continue
                with p.open("rb") as fh:
                    files = {"document": (p.name, fh)}
                    data = {"chat_id": chat_id}
                    doc_resp = await client.post(
                        f"{base}/sendDocument",
                        data=data,
                        files=files,
                    )
                doc_data = doc_resp.json()
                if not doc_data.get("ok"):
                    return {
                        "status": "error",
                        "detail": f"sendDocument({p.name}): {doc_data.get('description')}",
                    }

        return {
            "status": "sent",
            "detail": f"Bot API → chat_id={chat_id}",
        }
    except httpx.HTTPError as exc:
        return {"status": "error", "detail": f"HTTP-ошибка Telegram Bot API: {exc}"}


# ---------------------------------------------------------------------
# Telethon user-режим (fallback)
# ---------------------------------------------------------------------


def _resolve_target(raw: str | None) -> Any:
    target = (raw or "me").strip()
    if target.lower() == "me":
        return "me"
    if target.lstrip("-").isdigit():
        return int(target)
    return target


async def _send_via_user(
    message: str,
    docx_path: str | None,
    md_path: str | None,
) -> dict[str, Any]:
    try:
        from telethon import TelegramClient  # noqa: WPS433
    except ImportError as exc:  # pragma: no cover
        return {"status": "error", "detail": f"telethon не установлен: {exc}"}

    try:
        api_id = int(os.environ["TELEGRAM_API_ID"])
    except (KeyError, ValueError) as exc:
        return {"status": "error", "detail": f"Некорректный TELEGRAM_API_ID: {exc}"}

    api_hash = os.environ["TELEGRAM_API_HASH"]
    session_name = os.getenv("TELEGRAM_SESSION_NAME", "research_agent")
    target = _resolve_target(os.getenv("TELEGRAM_TARGET", "me"))

    client = TelegramClient(session_name, api_id, api_hash)
    try:
        await client.connect()
        if not await client.is_user_authorized():
            return {
                "status": "error",
                "detail": (
                    "Telethon-сессия не авторизована. "
                    "Запусти python tools/auth_telegram.py один раз "
                    "или переключись на bot-режим (TELEGRAM_BOT_TOKEN)."
                ),
            }

        await client.send_message(target, message)
        for path in (docx_path, md_path):
            if path and Path(path).exists():
                await client.send_file(target, path)

        return {"status": "sent", "detail": f"User-сессия → {target}"}
    except Exception as exc:  # noqa: BLE001
        return {"status": "error", "detail": f"Ошибка Telethon: {exc}"}
    finally:
        try:
            await client.disconnect()
        except Exception:  # noqa: BLE001
            pass


# ---------------------------------------------------------------------
# Точка входа
# ---------------------------------------------------------------------


async def send_report(
    message: str,
    docx_path: str | None = None,
    md_path: str | None = None,
) -> dict[str, Any]:
    """Универсальный отправитель: сам выбирает режим."""
    mode = telegram_mode()
    if mode == "bot":
        return await _send_via_bot(message, docx_path, md_path)
    if mode == "user":
        return await _send_via_user(message, docx_path, md_path)
    return {
        "status": "skipped",
        "detail": "Telegram не настроен (нет TELEGRAM_BOT_TOKEN и нет TELEGRAM_API_ID).",
    }
