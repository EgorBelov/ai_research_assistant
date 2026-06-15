"""Найти chat_id для общения с твоим Telegram-ботом.

Использование:

1. В @BotFather создай бота — получи токен и положи его в `.env`:
       TELEGRAM_BOT_TOKEN=...
2. Открой своего бота в Telegram и нажми START (или отправь любое сообщение).
3. Запусти этот скрипт:
       python tools/get_chat_id.py
4. Возьми один из найденных chat_id и положи в `.env`:
       TELEGRAM_CHAT_ID=...

Скрипт сразу же шлёт в найденный чат проверочное сообщение, чтобы убедиться,
что бот действительно может тебе написать.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def main() -> int:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        print("❌ В .env не задан TELEGRAM_BOT_TOKEN.")
        print("   Создай бота через @BotFather, получи токен и положи в .env.")
        return 1

    base = f"https://api.telegram.org/bot{token}"

    # 1) проверим, что токен валиден
    me_resp = httpx.get(f"{base}/getMe", timeout=15.0)
    me_data = me_resp.json()
    if not me_data.get("ok"):
        print(f"❌ Токен некорректен: {me_data.get('description')}")
        return 1
    me = me_data["result"]
    print(f"✅ Бот: @{me.get('username')} (id={me['id']}, name={me.get('first_name')!r})")

    # 2) забираем обновления — там увидим chat_id всех, кто писал боту
    updates_resp = httpx.get(f"{base}/getUpdates", timeout=15.0)
    updates_data = updates_resp.json()
    if not updates_data.get("ok"):
        print(f"❌ getUpdates: {updates_data.get('description')}")
        return 1

    updates = updates_data.get("result", [])
    if not updates:
        print()
        print("⚠️  Бот ещё не получал ни одного сообщения.")
        print("   Открой в Telegram своего бота и нажми START "
              "(или отправь ему любое сообщение), потом запусти скрипт снова.")
        return 1

    seen: dict[int, dict[str, str]] = {}
    for upd in updates:
        msg = upd.get("message") or upd.get("edited_message") or {}
        chat = msg.get("chat")
        if not chat:
            continue
        seen[chat["id"]] = {
            "type": chat.get("type", ""),
            "title": chat.get("title")
            or " ".join(
                filter(None, [chat.get("first_name"), chat.get("last_name")])
            )
            or chat.get("username", ""),
            "username": chat.get("username", ""),
        }

    if not seen:
        print("⚠️  В апдейтах нет сообщений с chat_id.")
        return 1

    print()
    print("Найденные чаты (тот, который ты — обычно type=private):")
    for chat_id, meta in seen.items():
        marker = " ⬅ скорее всего твой" if meta["type"] == "private" else ""
        print(
            f"  chat_id={chat_id:<14}  type={meta['type']:<8}  {meta['title']}"
            f"{marker}"
        )

    # 3) пробное сообщение в первый private-чат
    private_ids = [cid for cid, m in seen.items() if m["type"] == "private"]
    if not private_ids:
        print()
        print("ℹ️  Скопируй chat_id вручную в .env как TELEGRAM_CHAT_ID.")
        return 0

    target_id = private_ids[0]
    test_resp = httpx.post(
        f"{base}/sendMessage",
        json={"chat_id": target_id, "text": "🤖 Проверка связи: бот готов отправлять отчёты."},
        timeout=15.0,
    )
    test_data = test_resp.json()
    if test_data.get("ok"):
        print()
        print(f"✅ Отправил тестовое сообщение в chat_id={target_id}")
        print(f"   Положи в .env:  TELEGRAM_CHAT_ID={target_id}")
    else:
        print(f"❌ sendMessage: {test_data.get('description')}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
