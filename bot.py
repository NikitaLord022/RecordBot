import asyncio
import logging
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from zoneinfo import ZoneInfo

from telegram import BotCommand, MenuButtonCommands, MenuButtonWebApp, WebAppInfo
from telegram.ext import Application, ApplicationBuilder, CommandHandler

from config.business_loader import load_business_config
from config.settings import load_settings
from handlers import admin as admin_h
from handlers import antiflood as antiflood_h
from handlers import booking as booking_h
from handlers import contact as contact_h
from handlers import info as info_h
from handlers import my_appointments as my_h
from handlers import reminder_actions as rem_h
from handlers.common import cmd_menu, cmd_start, error_handler
from models import appointments as appt_db
from models import db
from services import reminders as reminders_svc
from services import sheets as sheets_svc

logger = logging.getLogger(__name__)


async def _autocomplete_past_job(context) -> None:
    """Раз в час помечает прошедшие подтверждённые записи как 'completed' и
    синхронизирует их статус в Google-таблицу."""
    tz: ZoneInfo = context.application.bot_data["tz"]
    settings = context.application.bot_data["settings"]
    ids = await appt_db.complete_past(datetime.now(tz))
    if not ids:
        return
    logger.info("Авто-завершено прошедших записей: %d", len(ids))
    for appt_id in ids:
        appt = await appt_db.get(appt_id)
        if appt:
            await sheets_svc.sync_appointment(appt, settings, tz)


def setup_logging(level: str, log_dir: str = "logs") -> None:
    """Прод-логирование: консоль + ротация файлов (bot.log, errors.log)."""
    root = logging.getLogger()
    if root.handlers:  # уже настроено
        return
    root.setLevel(level)
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s [%(name)s] %(message)s")

    console = logging.StreamHandler()
    console.setFormatter(fmt)
    root.addHandler(console)

    try:
        Path(log_dir).mkdir(parents=True, exist_ok=True)
        app_file = RotatingFileHandler(
            Path(log_dir) / "bot.log", maxBytes=5_000_000, backupCount=5, encoding="utf-8"
        )
        app_file.setFormatter(fmt)
        root.addHandler(app_file)

        err_file = RotatingFileHandler(
            Path(log_dir) / "errors.log", maxBytes=2_000_000, backupCount=5, encoding="utf-8"
        )
        err_file.setLevel(logging.ERROR)
        err_file.setFormatter(fmt)
        root.addHandler(err_file)
    except Exception:
        root.warning("Не удалось настроить запись логов в файл", exc_info=True)

    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("telegram").setLevel(logging.INFO)
    logging.getLogger("apscheduler").setLevel(logging.WARNING)
    logging.getLogger("uvicorn").setLevel(logging.INFO)


async def post_init(application: Application) -> None:
    settings = application.bot_data["settings"]
    tz: ZoneInfo = application.bot_data["tz"]
    db.configure(settings.db_path)
    await db.init_schema()

    # Накладываем сохранённые правки из админки (услуги + контакты) на конфиг.
    from config.business_loader import (
        apply_info_overrides,
        apply_service_overrides,
        apply_working_hours,
        build_services,
    )
    from models import overrides as ov_db

    business = application.bot_data["business"]
    business = build_services(
        business, await ov_db.get_custom_services(), await ov_db.get_deleted_ids()
    )
    business = apply_service_overrides(business, await ov_db.get_service_overrides())
    business = apply_info_overrides(business, await ov_db.get_info_overrides())
    business = apply_working_hours(business, await ov_db.get_working_hours_overrides())
    application.bot_data["business"] = business

    await reminders_svc.reschedule_all(application, settings, tz)

    # Фоновое автозакрытие прошедших записей (раз в час, первый прогон через 30 c).
    application.job_queue.run_repeating(
        _autocomplete_past_job, interval=3600, first=30, name="autocomplete_past"
    )

    await application.bot.set_my_commands([BotCommand("start", "Открыть главное меню")])
    # Меню-кнопка слева от поля ввода. Если задан WEBAPP_URL — открывает Mini App,
    # иначе откатываемся на меню команд (как раньше).
    if settings.webapp_enabled and settings.webapp_url:
        await application.bot.set_chat_menu_button(
            menu_button=MenuButtonWebApp(
                text="📅 Запись",
                web_app=WebAppInfo(url=settings.webapp_url),
            )
        )
        logger.info("Menu Button → Mini App: %s", settings.webapp_url)
    else:
        await application.bot.set_chat_menu_button(menu_button=MenuButtonCommands())


def main() -> None:
    settings = load_settings()
    setup_logging(settings.log_level, settings.log_dir)
    logger = logging.getLogger(__name__)

    business = load_business_config(settings.business_config_path)
    try:
        tz = ZoneInfo(settings.tz)
    except Exception:
        logger.warning("Не удалось загрузить таймзону %r, использую UTC", settings.tz)
        tz = ZoneInfo("UTC")

    application = ApplicationBuilder().token(settings.bot_token).post_init(post_init).build()
    application.bot_data["settings"] = settings
    application.bot_data["business"] = business
    application.bot_data["tz"] = tz

    # Антифлуд-защита (группа -1, выполняется раньше всех)
    antiflood_h.register(application)

    # Команды
    application.add_handler(CommandHandler("start", cmd_start))
    application.add_handler(CommandHandler("menu", cmd_menu))

    # ConversationHandler для записи и переноса
    booking_h.register(application)

    # Остальные кнопки
    info_h.register(application)
    my_h.register(application)
    rem_h.register(application)
    contact_h.register(application)

    # Админ-панель студии (/admin)
    admin_h.register(application)

    application.add_error_handler(error_handler)

    logger.info("Бот запускается для студии: %s", business.info.name)

    if settings.webapp_enabled:
        asyncio.run(run_with_api(application, business, settings, tz))
    else:
        application.run_polling()


async def run_with_api(application, business, settings, tz) -> None:
    """Запускает бота (polling) и FastAPI (uvicorn) в одном event loop, чтобы они
    делили общий JobQueue и коннект к БД."""
    import uvicorn

    from api.app import create_app

    logger = logging.getLogger(__name__)
    api_app = create_app(application, business, settings, tz)
    config = uvicorn.Config(
        api_app,
        host=settings.api_host,
        port=settings.api_port,
        log_level=settings.log_level.lower(),
        loop="asyncio",
    )
    server = uvicorn.Server(config)

    async with application:  # initialize()/shutdown()
        # ВАЖНО: при ручном жизненном цикле PTB НЕ вызывает post_init сам
        # (это делает только run_polling/run_webhook). Зовём вручную — иначе
        # БД не сконфигурирована и напоминания не перепланированы.
        await post_init(application)
        await application.start()
        await application.updater.start_polling()
        logger.info("API слушает %s:%s", settings.api_host, settings.api_port)
        try:
            await server.serve()  # блокирует до SIGINT/SIGTERM
        finally:
            await application.updater.stop()
            await application.stop()


if __name__ == "__main__":
    main()
