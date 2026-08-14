# Mini App (Telegram Web App) — онлайн-запись

Современный фронтенд записи к врачу поверх **существующего** бэкенда бота.
Инлайн-флоу никуда не делся — Mini App работает параллельно и переиспользует ту же
бизнес-логику (`services/slots.py`, `models/appointments.py`, `config/business.yaml`,
`services/reminders.py`).

## Что добавлено

```
api/                      # ← НОВОЕ: тонкий REST-слой (FastAPI) поверх существующей логики
  auth.py                 # валидация Telegram initData (HMAC-SHA256)
  schemas.py              # Pydantic-схемы = контракт для фронта
  routes.py               # эндпоинты, переиспользуют services/* и models/*
  app.py                  # сборка FastAPI + отдача собранного фронта (webapp/dist)
webapp/                   # ← НОВОЕ: Mini App (React + TS + Vite)
services/slots.py         # + get_day_slots() / is_slot_free() (занятые слоты тоже отдаём)
bot.py                    # + run_with_api(): бот и API в одном процессе (общий JobQueue)
config/settings.py        # + WEBAPP_* переменные
keyboards/main_menu.py    # кнопка «Записаться» = web_app, если задан WEBAPP_URL
```

**Архитектурное решение:** API запускается **в том же процессе**, что и бот
(`asyncio` + `uvicorn`). Тогда запись из Mini App планирует напоминания через тот же
`application.job_queue`, что и инлайн-флоу — демо-сценарий с напоминаниями работает
без изменений. Фронт собирается в статику и отдаётся тем же FastAPI → **один HTTPS-origin,
один туннель**.

## Стек фронта

React 18 + TypeScript + Vite · `@telegram-apps/telegram-ui` (нативные компоненты,
авто-тема) · zustand (стор мастера) · framer-motion (переходы). Управление оболочкой
Telegram (MainButton / BackButton / Haptic / тема / safe-area / `disableVerticalSwipes`) —
через официальный `window.Telegram.WebApp`, типизированный в `src/telegram/webapp.ts`.

> Почему `window.Telegram.WebApp`, а не «голый» `@telegram-apps/sdk-react`: глобальный
> объект — самый стабильный и полно документированный способ управлять оболочкой во всех
> версиях клиента. UI-компоненты при этом из `@telegram-apps/telegram-ui`, как и просили.

## Контракт API

Все запросы шлют `Authorization: tma <raw initData>`; сервер пересчитывает хэш по
`BOT_TOKEN`. Поля подогнаны под реальные сущности бэкенда.

| Метод | Путь | Ответ |
|---|---|---|
| `POST` | `/api/auth` | `{ user:{id,first_name,last_name,username}, business_name }` |
| `GET` | `/api/services` | `[{ id, title, duration_min, price }]` |
| `GET` | `/api/doctors?service_id=` | `[{ id, name, specialty, any }]` (первый — `any:true` «Любой свободный») |
| `GET` | `/api/days?service_id=&doctor_id=` | `[{ date, weekday, is_weekend, has_slots }]` |
| `GET` | `/api/slots?service_id=&doctor_id=&date=` | `{ date, weekday, free_count, duration_min, slots:[{ time, available }] }` |
| `POST` | `/api/appointments` | `{ ok, appointment_id, summary:{...} }` |

`doctor_id` опционален / `"any"` → режим «Любой свободный» (конкретный врач выбирается
сервером в момент подтверждения, как в инлайн-флоу). Занятые слоты **не скрываются** —
приходят с `available:false`, фронт показывает их приглушёнными. Прошедшие слоты опускаются.

Коды ошибок: `401` — невалидная initData; `409` — слот занят / в прошлом; `422` —
некорректные имя/телефон (та же валидация, что `services/validators.py`); `404` — нет услуги/врача.

### Серверная валидация initData (фрагмент)

Полностью — в `api/auth.py`:

```python
import hashlib, hmac
from urllib.parse import parse_qsl

def validate_init_data(init_data_raw: str, bot_token: str) -> dict:
    pairs = dict(parse_qsl(init_data_raw, keep_blank_values=True))
    received_hash = pairs.pop("hash")
    data_check_string = "\n".join(f"{k}={pairs[k]}" for k in sorted(pairs))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    calc = hmac.new(secret, data_check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calc, received_hash):
        raise ValueError("hash mismatch")
    return pairs   # доверять можно ТОЛЬКО этим данным; initDataUnsafe — лишь для UI
```

## Локальный запуск (dev)

1. Бэкенд + API:
   ```powershell
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   python bot.py            # бот (polling) + API на http://localhost:8080
   ```
2. Фронт (hot-reload, проксирует `/api` на :8080):
   ```bash
   cd webapp
   npm install
   npm run dev              # http://localhost:5173
   ```
   Вне Telegram `initData` пустая → экран авторизации покажет ошибку. Для реальной
   проверки откройте Mini App из Telegram через HTTPS-туннель (см. ниже).

## Прод-сборка (один origin)

```bash
cd webapp && npm run build         # → webapp/dist
```
После этого `python bot.py` сам отдаёт `webapp/dist` на том же порту, что и `/api`.
Поднимите HTTPS перед `API_PORT` (Telegram требует HTTPS для Web App):

- **Быстро (демо):** `cloudflared tunnel --url http://localhost:8080` → получите
  `https://<random>.trycloudflare.com`. Или `ngrok http 8080`.
- **Прод:** ваш домен + reverse-proxy (nginx/Caddy) с сертификатом на `API_PORT`.

Полученный HTTPS-URL впишите в `.env` → `WEBAPP_URL=`.

## Привязка в BotFather

1. `@BotFather` → `/mybots` → ваш бот → **Bot Settings → Menu Button → Configure menu button**
   → отправьте `WEBAPP_URL` и текст кнопки (напр. «📅 Запись»).
2. Кнопка-меню также ставится **из кода** на старте (`bot.py` → `MenuButtonWebApp`),
   если `WEBAPP_URL` задан — отдельно в BotFather можно не настраивать.
3. Inline-кнопка «📅 Записаться на приём» в главном меню автоматически становится
   `web_app`-кнопкой, когда `WEBAPP_URL` задан (см. `keyboards/main_menu.py`).

## Переменные окружения (новое, см. `.env.example`)

| Переменная | Назначение |
|---|---|
| `WEBAPP_ENABLED` | `true` — поднимать встроенный API + отдачу фронта. |
| `WEBAPP_URL` | Публичный HTTPS-URL Mini App. Пусто → Menu Button = меню команд, кнопка «Записаться» = старый инлайн-флоу. |
| `API_HOST` / `API_PORT` | Где слушает встроенный API (за HTTPS-туннелем). По умолчанию `0.0.0.0:8080`. |
| `WEBAPP_DEV_ORIGINS` | CORS-origin для vite-дева (`http://localhost:5173`). В проде не нужен. |
| `VITE_API_BASE` (webapp/.env) | База API для фронта. Пусто = тот же origin. |

## После записи

Запись создаётся через `POST /api/appointments` (НЕ `sendData()` — он закрывает app).
Сервер пишет в ту же БД и планирует напоминание тем же `services/reminders.py`. Бот
присылает напоминание с кнопками «Подтвердить / Перенести / Отменить» в чат — как и при
инлайн-записи. На экране успеха Mini App кнопка «Готово» вызывает `WebApp.close()`.

## Допущения и что подогнать под себя

1. **API в одном процессе с ботом.** Если хотите отдельный сервис — вынесите `api/` и
   замените планирование напоминаний (сейчас нужен общий `application.job_queue`) на
   запись в таблицу `reminders` + перечитывание ботом (`reschedule_all` уже это умеет
   при рестарте; для мгновенности нужен общий процесс или брокер).
2. **`chat_id == tg_user_id`.** Для приватных чатов верно — этого хватает напоминаниям.
   Для записи из групп/каналов добавьте передачу chat_id.
3. **Заголовок авторизации `tma <initData>`** — поменяйте схему в `api/auth.py` +
   `webapp/src/api/client.ts`, если у вас иной формат.
4. **`/api/days` отдаёт ближайшие `BOOKING_DAYS_AHEAD` рабочих дней** (как инлайн-флоу),
   без параметра `from=`. Пагинация дат сейчас клиентская (по 9). Для «дальше в будущее»
   добавьте `from=` в `routes.py::days` и `get_working_days`.
5. **Валидация телефона/имени** дублирована на фронте (`webapp/src/lib/validators.ts`)
   для мгновенной обратной связи; источник истины — `services/validators.py` на сервере.
6. **Свежесть initData** — 24 ч (`MAX_AUTH_AGE_SECONDS` в `api/auth.py`).
7. **Иконки услуг** в контракт не включены (в `business.yaml` их нет). Если добавите поле
   `icon` в услуги — проброшено будет в `ServiceOut.icon` тривиально.
