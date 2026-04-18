# TG-broadcast

Мульти-аккаунтная рассылка в Telegram с прокси на аккаунт, прогревом, ступенчатыми лимитами, поддержкой премиум-эмодзи через донор-форвард и веб-панелью.

**Статус:** итерация 1 — каркас, импорт готовых `.session`, привязка прокси и device-метаданных, периодический health-check, базовая веб-панель (аккаунты, прокси).

## Требования

- Python 3.11+
- Telegram API credentials с [my.telegram.org](https://my.telegram.org): `api_id` и `api_hash`

## Быстрый старт (локально)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
cp .env.example .env
# отредактируйте .env — TELEGRAM_API_ID, TELEGRAM_API_HASH, ADMIN_PASSWORD, SECRET_KEY
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Откройте `http://localhost:8000`, войдите логином/паролем из `.env`.

## Быстрый старт (Docker)

```bash
cp .env.example .env
# заполните .env
docker compose up -d
```

## Что умеет в итерации 1

- **Прокси:** CRUD (SOCKS5/SOCKS4/HTTP/MTProto), TCP-проверка.
- **Аккаунты:** импорт существующего `.session`-файла, привязка прокси, фиксированные device-метаданные (`device_model`, `system_version`, `app_version`, `lang_code`). Все параметры сохраняются в БД и не меняются между сессиями — это требование анти-детект-слоя.
- **Health-check:** фоновая задача (по умолчанию каждые 10 минут) — подключается к Telegram через прокси аккаунта, вызывает `is_user_authorized` + `get_me`, классифицирует ошибки (`banned`, `flood`, `logged_out`, `error`).
- **Веб-панель:** FastAPI + Jinja2 + HTMX-friendly, одна учётка админа (cookie-сессия).

## Что будет дальше (см. план в `/root/.claude/plans/fluttering-juggling-zebra.md`)

2. Регистрация новых аккаунтов прямо из панели (номер → код → `sign_up`, опц. через SMS-активацию).
3. Отправка сообщений + базовый анти-детект (spintax, typing, задержки, активные часы).
4. Кампании и лимиты.
5. Редактирование профиля и мониторинг.
6. Прогрев (онлайн-сессии, чтение, подписка на общий пул каналов).
7. Взаимные DM между своими аккаунтами с генерацией реплик через бесплатный LLM-API (Gemini Flash / Groq).
8. Premium emoji через донор-форвард.
9. Полировка, Docker, e2e-тесты.

## Структура

```
app/
  config.py           # настройки (.env)
  main.py             # FastAPI + lifespan + планировщик
  db/
    models.py         # SQLAlchemy: Account, Proxy, AccountAction, SendLog
    session.py        # async engine + init_db
  core/
    accounts.py       # импорт .session, make_client, health_check
    proxy.py          # конвертация Proxy → Telethon-аргумент, TCP-проба
    monitor.py        # APScheduler с периодическим health-check
  web/
    auth.py           # cookie-сессия для одного админа
    routes.py         # HTML-роуты
    templates/        # Jinja2
    static/app.css
```

## Юридическое предупреждение

Массовые рассылки в Telegram нарушают ToS платформы и могут приводить к блокировке аккаунтов. Инструмент рассчитан на рассылки по собственной аудитории (подписчики, клиенты, доски объявлений с явно разрешённой коммуникацией). Ответственность за использование лежит на операторе.
