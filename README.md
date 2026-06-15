# AI Research Assistant with Live Execution Graph

Учебный проект: **ИИ-агент**, который по теме на естественном языке самостоятельно
строит план исследования, ищет источники в интернете, анализирует их через LLM,
формирует исследовательский отчёт (Markdown + DOCX) и при настроенной интеграции
отправляет результат в Telegram. Весь процесс отображается в реальном времени:
live-граф выполнения, live-лог событий и метрики времени по этапам.

---

## Что делает агент

Пользователь задаёт цель, например:

> **«Подготовь отчёт по влиянию искусственного интеллекта на образование»**

После этого агент **сам**:

1. Понимает цель.
2. Генерирует через LLM 3–5 поисковых запросов.
3. Ищет источники в DuckDuckGo.
4. Анализирует и фильтрует найденное (LLM → JSON со структурой:
   `summary`, `theses`, `conclusions`, `limitations`, `used_sources`).
5. Собирает отчёт в Markdown и DOCX.
6. Сохраняет файлы в `reports/`.
7. Отправляет результат в Telegram (Telethon, по умолчанию в *Saved Messages*).
8. Помечает граф как завершённый.

Это **именно агент, а не чат-бот**: пользователь даёт *цель*, а агент
сам выбирает последовательность инструментов (поисковик, LLM, генератор отчёта,
файловая система, Telegram) и оркеструет их в pipeline с явным состоянием.

---

## Почему это ИИ-агент

| Признак агента | Реализация в проекте |
|---|---|
| Постановка цели на естественном языке | Поле ввода темы в Streamlit |
| Планирование действий | `plan_search`: LLM генерирует список поисковых запросов |
| Использование инструментов | DuckDuckGo, LLM, python-docx, Telethon |
| Многошаговое исполнение | 8-этапный pipeline с явным `AgentState` |
| Рефлексия / обработка ошибок | Каждый этап имеет статус + fallback-ветки |
| Артефакты | DOCX, Markdown, Telegram-сообщение |
| Прозрачность | Live-граф + live-лог + метрики |

---

## Архитектура

```
ai_research_assistant/
├── app.py                  # Streamlit UI: форма + live-граф + лог + результаты
├── requirements.txt
├── README.md
├── .env.example
├── reports/                # сюда сохраняются .md и .docx
│
└── src/
    ├── agent.py            # Pipeline агента (8 этапов)
    ├── state.py            # AgentState, NodeStatus, лог
    ├── graph_renderer.py   # DOT/Mermaid рендер графа
    ├── search_engine.py    # DuckDuckGo + дедупликация
    ├── report_generator.py # Markdown + DOCX
    ├── telegram_sender.py  # Telethon
    ├── metrics.py          # метрики этапов и итоговая статистика
    │
    └── llm/
        ├── base.py             # абстракция LLMProvider
        ├── factory.py          # create_llm_provider(provider, model)
        ├── gemini_provider.py
        ├── groq_provider.py
        └── gigachat_provider.py
```

Основной агент **не знает** про конкретные LLM — он работает только с
интерфейсом `LLMProvider`, а конкретного провайдера выбирает `factory.py`
по имени из UI или из `LLM_PROVIDER` в `.env`.

---

## Граф выполнения

```
receive_task
     ↓
plan_search
     ↓
web_search
     ↓
analyze_sources
     ↓
generate_report
     ↓
save_files
     ↓
send_telegram
     ↓
   done
```

Каждый узел имеет статус и подсвечивается цветом:

| Статус   | Цвет     |
|----------|----------|
| pending  | серый    |
| running  | жёлтый   |
| done     | зелёный  |
| error    | красный  |
| skipped  | темно-серый (например, Telegram не настроен) |

Граф рендерится через **Graphviz** (`st.graphviz_chart`).
Реализация: `src/graph_renderer.py` (есть также Mermaid-вариант).

---

## Live-лог

В правой колонке отображается список событий с таймстампами:

- ℹ️ Получена тема исследования
- ℹ️ Сформированы поисковые запросы: …
- ℹ️ Найдено N источников
- ℹ️ Источники проанализированы
- ✅ Сформирован отчёт
- ✅ Создан DOCX / Markdown
- ✅ Отчёт отправлен в Telegram
- ✅ Задача завершена

---

## Метрики

После завершения работы выводятся:

- общее время агента,
- количество найденных и использованных источников,
- размер отчёта (в словах),
- столбчатый график длительности этапов (Plotly).

---

## Установка

Требуется **Python 3.11+**.

```bash
git clone <repo>
cd ai_research_assistant

python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

pip install -r requirements.txt

cp .env.example .env
# отредактируйте .env
```

---

## Настройка LLM

В `.env` укажите провайдер по умолчанию (можно менять в UI):

```env
LLM_PROVIDER=groq
```

### Gemini

1. Получите ключ на <https://aistudio.google.com/app/apikey>.
2. В `.env`:
   ```env
   GEMINI_API_KEY=ваш_ключ
   ```
3. Модели в UI: `gemini-2.5-flash`, `gemini-2.5-pro`.

### Groq

1. Получите ключ на <https://console.groq.com/keys>.
2. В `.env`:
   ```env
   GROQ_API_KEY=gsk_...
   ```
3. Модели в UI: `llama-3.3-70b-versatile`, `deepseek-r1-distill-llama-70b`.

### GigaChat

1. Зарегистрируйтесь в [Сбер ID для разработчиков](https://developers.sber.ru/portal/products/gigachat-api).
2. Получите `Client ID` и `Client Secret`.
3. В `.env`:
   ```env
   GIGACHAT_CLIENT_ID=...
   GIGACHAT_CLIENT_SECRET=...
   GIGACHAT_SCOPE=GIGACHAT_API_PERS
   ```
4. Модели в UI: `GigaChat-2-Max`, `GigaChat-2-Pro`.

> Примечание: GigaChat использует собственный корневой сертификат; в учебном
> проекте TLS-валидация отключена (`verify=False`). В продакшене так делать нельзя.

---

## Настройка Telegram

Поддерживаются два режима. Если включены оба — приоритет у **bot-режима**.

### Вариант 1 (рекомендуется) — bot-токен

1. В Telegram открой **@BotFather**, выполни `/newbot`, дай имя и username — получишь **токен** вида `123456:ABC-DEF...`.
2. В Telegram найди своего нового бота и нажми **START** (или отправь любое сообщение) — без этого бот не сможет тебе писать.
3. В `.env` положи токен:
   ```env
   TELEGRAM_BOT_TOKEN=123456:ABC-DEF...
   ```
4. Найди свой `chat_id`:
   ```bash
   python tools/get_chat_id.py
   ```
   Скрипт покажет все чаты, в которые бот получал сообщения, сам пошлёт тестовое сообщение в первый private-чат и подскажет, какой `chat_id` положить в `.env`.
5. Допиши в `.env`:
   ```env
   TELEGRAM_CHAT_ID=123456789
   ```

Никаких SMS, никакого антифрод-блока на login — Bot API работает через обычный HTTPS.

### Вариант 2 (fallback) — Telethon user-сессия

1. Получи `api_id` / `api_hash` на <https://my.telegram.org>.
2. В `.env`:
   ```env
   TELEGRAM_API_ID=1234567
   TELEGRAM_API_HASH=abcdef...
   TELEGRAM_SESSION_NAME=research_agent
   TELEGRAM_TARGET=me
   ```
3. Один раз авторизуйся в терминале (Telegram попросит номер и код):
   ```bash
   python tools/auth_telegram.py
   ```
   Создастся файл `research_agent.session`.

Если Telegram не настроен ни одним способом, этап `send_telegram` помечается
как **skipped** и приложение продолжает работать.

---

## Запуск

```bash
streamlit run app.py
```

Откроется браузер на <http://localhost:8501>.

1. В сайдбаре выберите LLM-провайдер, модель, размер отчёта.
2. Введите тему исследования.
3. Нажмите **🚀 Запустить агента**.
4. Наблюдайте live-граф и live-лог.
5. По завершении — метрики, предпросмотр отчёта, кнопки скачивания.

---

## Пример работы

Тема:

> Влияние ИИ на образование

Агент:

```
receive_task     ✅ 0.01s
plan_search      ✅ 1.42s   →  5 поисковых запросов
web_search       ✅ 2.81s   →  9 источников
analyze_sources  ✅ 4.73s   →  summary + 6 тезисов + 4 вывода
generate_report  ✅ 0.11s
save_files       ✅ 0.05s   →  reports/report_20260615_142512_влияние_ии_на_образование.md
                                reports/report_20260615_142512_влияние_ии_на_образование.docx
send_telegram    ✅ 0.83s
done             ✅
```

В Telegram (Saved Messages) приходит короткое сообщение + DOCX-файл.

---

## Скриншоты для отчёта по лабораторной работе

В отчёт по лабораторной работе рекомендуется приложить:

1. **Главный экран Streamlit**: сайдбар с выбором LLM/модели/размера + форма ввода темы.
2. **Live-граф во время работы**: один узел жёлтый (running), часть зелёные (done).
3. **Live-лог**: список событий с таймстампами.
4. **Финальный экран**: график длительности этапов + предпросмотр отчёта + кнопки скачивания.
5. **Файл DOCX**, открытый в Word / LibreOffice.
6. **Telegram (Saved Messages)** с пришедшим сообщением и файлом.

---

## Надёжность

- Каждый этап обёрнут в `async with self._stage(...)`, который автоматически
  ставит статус `running` → `done` / `error` и считает длительность.
- При ошибке этапа:
  - узел графа становится красным,
  - запись попадает в лог,
  - pipeline завершается gracefully, без падения Streamlit.
- Если LLM недоступна — работают fallback-ветки:
  - `plan_search` → фиксированный набор запросов (`тема`, `тема обзор`, …),
  - `analyze_sources` → анализ по `title + snippet` без LLM.
- Если Telegram не настроен — этап `skipped`, приложение продолжает работу.

---

## Зависимости

См. `requirements.txt`. Ключевое:

- `streamlit` — UI
- `duckduckgo-search` — поиск
- `python-docx`, `markdown` — отчёт
- `telethon` — Telegram
- `google-generativeai`, `groq`, `httpx` — LLM
- `graphviz`, `plotly`, `pandas` — визуализация
- `python-dotenv` — .env
