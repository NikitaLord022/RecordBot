import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    bot_token: str
    business_config_path: Path
    db_path: Path
    reminder_offset_seconds: int
    reminder_after_booking: bool
    reminder_2h_enabled: bool
    reminder_offset_2_seconds: int
    booking_days_ahead: int
    slot_step_minutes: int
    log_level: str
    log_dir: str
    tz: str
    # Mini App
    webapp_enabled: bool
    webapp_url: str
    api_host: str
    api_port: int
    # Google Sheets (опционально): выгрузка записей в таблицу студии
    google_sheet_id: str
    google_credentials_json: str
    # Telegram ID администраторов студии (доступ к /admin)
    admin_ids: tuple[int, ...]
    # Демо-режим (для показа продукта нескольким студиям одним ботом):
    #   • /admin открыт всем, но кнопки редактирования заблокированы (read-only);
    #   • уведомление о новой заявке/вопросе уходит самому тестирующему, а не
    #     в ADMIN_IDS (не нужно знать id заранее).
    demo_mode: bool


def _get_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _get_int_list(name: str) -> tuple[int, ...]:
    raw = os.getenv(name, "")
    result = []
    for part in raw.replace(";", ",").split(","):
        part = part.strip()
        if part:
            try:
                result.append(int(part))
            except ValueError:
                pass
    return tuple(result)


def load_settings() -> Settings:
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError(
            "BOT_TOKEN не задан. Скопируйте .env.example в .env и впишите токен от @BotFather."
        )
    return Settings(
        bot_token=token,
        business_config_path=Path(os.getenv("BUSINESS_CONFIG_PATH", "config/business.yaml")),
        db_path=Path(os.getenv("DB_PATH", "data/bot.db")),
        reminder_offset_seconds=int(os.getenv("REMINDER_OFFSET_SECONDS", "86400")),
        reminder_after_booking=_get_bool("REMINDER_AFTER_BOOKING", False),
        reminder_2h_enabled=_get_bool("REMINDER_2H_ENABLED", False),
        reminder_offset_2_seconds=int(os.getenv("REMINDER_OFFSET_2_SECONDS", "7200")),
        booking_days_ahead=int(os.getenv("BOOKING_DAYS_AHEAD", "7")),
        slot_step_minutes=int(os.getenv("SLOT_STEP_MINUTES", "30")),
        log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
        log_dir=os.getenv("LOG_DIR", "logs"),
        tz=os.getenv("TZ", "Asia/Irkutsk"),
        webapp_enabled=_get_bool("WEBAPP_ENABLED", False),
        webapp_url=os.getenv("WEBAPP_URL", "").strip(),
        api_host=os.getenv("API_HOST", "0.0.0.0"),
        api_port=int(os.getenv("API_PORT", "8080")),
        google_sheet_id=os.getenv("GOOGLE_SHEET_ID", "").strip(),
        google_credentials_json=os.getenv("GOOGLE_CREDENTIALS_JSON", "").strip(),
        admin_ids=_get_int_list("ADMIN_IDS"),
        demo_mode=_get_bool("DEMO_MODE", False),
    )
