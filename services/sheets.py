"""Опциональная выгрузка записей в Google Sheets.

Включается, только если в .env заданы GOOGLE_SHEET_ID и GOOGLE_CREDENTIALS_JSON
(путь к JSON сервис-аккаунта). Если не настроено — все функции тихо ничего не делают,
бот работает как обычно.

gspread синхронный, поэтому сетевые вызовы выполняются в asyncio.to_thread, чтобы
не блокировать event loop бота.
"""

import asyncio
import json
import logging
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from config.settings import Settings
from models.appointments import Appointment

logger = logging.getLogger(__name__)

WORKSHEET_NAME = "Записи"
HEADERS = ["ID", "Создана", "Дата визита", "Услуга", "Бокс", "Имя", "Телефон", "Статус"]
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]

# Человекочитаемые статусы для таблицы (в БД они хранятся по-английски).
STATUS_RU = {
    "confirmed": "Подтверждена",
    "cancelled": "Отменена",
    "completed": "Выполнена",
}


def _status_ru(status: str) -> str:
    return STATUS_RU.get(status, status)

# Кэш worksheet между вызовами (одна авторизация на процесс).
_worksheet = None
_init_failed = False


def _looks_like_json(value: str) -> bool:
    """Креды можно задать либо путём к JSON-файлу (локальная разработка),
    либо самим содержимым JSON (облачные деплои — Railway/Fly: секрет в env-переменной)."""
    return value.lstrip().startswith("{")


def is_enabled(settings: Settings) -> bool:
    """Настроена ли выгрузка: задан sheet_id и креды (файл ИЛИ JSON-контент)."""
    if not settings.google_sheet_id or not settings.google_credentials_json:
        return False
    value = settings.google_credentials_json
    if _looks_like_json(value):
        return True
    return Path(value).is_file()


def _get_worksheet(settings: Settings):
    """Ленивая инициализация листа «Записи» (создаёт с заголовками при отсутствии).

    Выполняется в потоке (синхронный gspread). Результат кэшируется.
    """
    global _worksheet, _init_failed
    if _worksheet is not None:
        return _worksheet
    if _init_failed:
        return None

    try:
        import gspread
        from google.oauth2.service_account import Credentials

        value = settings.google_credentials_json
        if _looks_like_json(value):
            creds = Credentials.from_service_account_info(json.loads(value), scopes=SCOPES)
        else:
            creds = Credentials.from_service_account_file(value, scopes=SCOPES)
        gc = gspread.authorize(creds)
        sh = gc.open_by_key(settings.google_sheet_id)
        try:
            ws = sh.worksheet(WORKSHEET_NAME)
        except gspread.WorksheetNotFound:
            ws = sh.add_worksheet(WORKSHEET_NAME, rows=1000, cols=len(HEADERS))
            ws.append_row(HEADERS, value_input_option="USER_ENTERED")
        _worksheet = ws
        return ws
    except Exception:
        _init_failed = True
        logger.exception("Google Sheets: не удалось инициализировать лист — выгрузка отключена")
        return None


def _append_sync(settings: Settings, row: list) -> None:
    ws = _get_worksheet(settings)
    if ws is None:
        return
    ws.append_row(row, value_input_option="USER_ENTERED")


def _row_values(appt: Appointment, tz: ZoneInfo) -> list:
    created = datetime.now(tz).strftime("%d.%m.%Y %H:%M")
    visit = appt.start_at.astimezone(tz).strftime("%d.%m.%Y %H:%M")
    return [
        appt.id,
        created,
        visit,
        appt.service_name,
        appt.doctor_name or "—",
        appt.client_name,
        appt.client_phone,
        _status_ru(appt.status),
    ]


def _sync_sync(settings: Settings, appt: Appointment, tz: ZoneInfo) -> None:
    """Найти строку записи по ID (колонка A) и обновить дату визита + статус.

    Если строка не найдена (запись не выгружалась) — тихо ничего не делаем.
    """
    ws = _get_worksheet(settings)
    if ws is None:
        return
    try:
        cell = ws.find(str(appt.id), in_column=1)
    except Exception:
        cell = None
    if cell is None:
        return
    visit = appt.start_at.astimezone(tz).strftime("%d.%m.%Y %H:%M")
    # Колонка C — дата визита (могла измениться при переносе), H — статус.
    ws.update_cell(cell.row, 3, visit)
    ws.update_cell(cell.row, 8, _status_ru(appt.status))


async def export_appointment(appt: Appointment, settings: Settings, tz: ZoneInfo) -> None:
    """Добавить запись строкой в Google Sheets. Тихо ничего не делает, если выгрузка
    не настроена; ошибки логируются, но не пробрасываются (бронь уже сохранена в БД)."""
    if not is_enabled(settings):
        return

    row = _row_values(appt, tz)
    try:
        await asyncio.to_thread(_append_sync, settings, row)
        logger.info("Google Sheets: запись #%s выгружена", appt.id)
    except Exception:
        logger.exception("Google Sheets: не удалось выгрузить запись #%s", appt.id)


async def sync_appointment(appt: Appointment, settings: Settings, tz: ZoneInfo) -> None:
    """Обновить статус (и дату визита) уже выгруженной записи в Google Sheets.

    Вызывается при отмене / выполнении / переносе. Тихо ничего не делает, если
    выгрузка не настроена; ошибки логируются, но не пробрасываются."""
    if not is_enabled(settings):
        return
    try:
        await asyncio.to_thread(_sync_sync, settings, appt, tz)
        logger.info("Google Sheets: статус записи #%s синхронизирован (%s)", appt.id, appt.status)
    except Exception:
        logger.exception("Google Sheets: не удалось синхронизировать запись #%s", appt.id)
