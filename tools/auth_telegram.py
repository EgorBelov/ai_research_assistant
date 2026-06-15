"""Одноразовая интерактивная авторизация Telethon-сессии.

Запусти ОДИН РАЗ из терминала:

    python tools/auth_telegram.py

Скрипт спросит номер телефона и код подтверждения, после чего создаст файл
сессии (по умолчанию `research_agent.session`) рядом с проектом. После этого
streamlit-приложение сможет отправлять отчёты в Telegram без интерактива.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def main() -> int:
    try:
        from telethon.sync import TelegramClient
    except ImportError:
        print("❌ telethon не установлен. Запусти: pip install -r requirements.txt")
        return 1

    api_id_raw = os.getenv("TELEGRAM_API_ID", "").strip()
    api_hash = os.getenv("TELEGRAM_API_HASH", "").strip()
    session_name = os.getenv("TELEGRAM_SESSION_NAME", "research_agent").strip()
    target = os.getenv("TELEGRAM_TARGET", "me").strip()

    if not api_id_raw or not api_hash:
        print("❌ В .env не заданы TELEGRAM_API_ID / TELEGRAM_API_HASH.")
        print("   Получи их на https://my.telegram.org → API development tools.")
        return 1

    try:
        api_id = int(api_id_raw)
    except ValueError:
        print(f"❌ TELEGRAM_API_ID должен быть числом, а не {api_id_raw!r}")
        return 1

    session_path = ROOT / f"{session_name}.session"
    print(f"Папка проекта:    {ROOT}")
    print(f"Файл сессии:      {session_path.name}")
    print(f"API ID:           {api_id}")
    print(f"Целевой чат:      {target}")
    print()
    print("Сейчас Telegram попросит номер телефона (в формате +7…) и код из SMS/Telegram.")
    print()

    client = TelegramClient(str(ROOT / session_name), api_id, api_hash)
    client.start()  # интерактив: номер + код + (опц.) 2FA-пароль

    me = client.get_me()
    print()
    print(f"✅ Авторизован как: {me.first_name} (id={me.id}, username={me.username})")

    # Пробное сообщение, чтобы убедиться, что target валиден
    try:
        client.send_message(target, "🤖 Сессия research_agent готова. Это проверочное сообщение.")
        print(f"✅ Тестовое сообщение отправлено в: {target}")
    except Exception as exc:  # noqa: BLE001
        print(f"⚠️  Не удалось отправить тест в {target!r}: {exc}")
        print("   Сессия всё равно создана; поправь TELEGRAM_TARGET и перезапусти приложение.")

    client.disconnect()
    print()
    print(f"Готово. Файл сессии: {session_path}")
    print("Теперь можно запускать `streamlit run app.py` — отправка в Telegram заработает.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
