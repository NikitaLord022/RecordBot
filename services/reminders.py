import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from telegram.constants import ParseMode
from telegram.ext import Application, ContextTypes

from config.settings import Settings
from models import appointments as appt_db
from models.appointments import Appointment

logger = logging.getLogger(__name__)


def _job_name(reminder_id: int) -> str:
    return f"reminder:{reminder_id}"


async def schedule_for_appointment(
    application: Application,
    appointment: Appointment,
    settings: Settings,
    tz: ZoneInfo,
) -> None:
    """Планирует напоминания (h24 и опционально h2) для подтверждённой записи.

    Режим работы определяется флагом REMINDER_AFTER_BOOKING:
      • true  — демо: напоминание прилетает через REMINDER_OFFSET_SECONDS секунд
                ПОСЛЕ создания записи (показ заказчику).
      • false — прод: за REMINDER_OFFSET_SECONDS секунд ДО времени приёма.
    """
    now = datetime.now(tz)
    if settings.reminder_after_booking:
        fire_at = now + timedelta(seconds=settings.reminder_offset_seconds)
    else:
        fire_at = appointment.start_at - timedelta(seconds=settings.reminder_offset_seconds)
        if fire_at <= now:
            fire_at = now + timedelta(seconds=5)
    await _schedule_one(application, appointment.id, "h24", fire_at)

    # Второе напоминание (за 2ч) имеет смысл только в прод-режиме
    if settings.reminder_2h_enabled and not settings.reminder_after_booking:
        fire_at_2 = appointment.start_at - timedelta(seconds=settings.reminder_offset_2_seconds)
        if now < fire_at_2 < appointment.start_at:
            await _schedule_one(application, appointment.id, "h2", fire_at_2)


async def _schedule_one(
    application: Application,
    appointment_id: int,
    kind: str,
    fire_at: datetime,
) -> None:
    placeholder_name = f"reminder:pending:{appointment_id}:{kind}"
    rem_id = await appt_db.create_reminder(appointment_id, kind, fire_at, placeholder_name)
    final_name = _job_name(rem_id)
    await appt_db.update_reminder_job_name(rem_id, final_name)
    application.job_queue.run_once(
        _send_reminder,
        when=fire_at,
        name=final_name,
        data={"reminder_id": rem_id, "appointment_id": appointment_id, "kind": kind},
    )
    logger.info(
        "Reminder scheduled: id=%s appt=%s kind=%s fire_at=%s",
        rem_id,
        appointment_id,
        kind,
        fire_at.isoformat(),
    )


async def cancel_for_appointment(application: Application, appointment_id: int) -> None:
    job_names = await appt_db.cancel_reminders_for(appointment_id)
    for jn in job_names:
        for job in application.job_queue.get_jobs_by_name(jn):
            job.schedule_removal()
    if job_names:
        logger.info("Reminders cancelled for appt %s: %s", appointment_id, job_names)


async def reschedule_all(application: Application, settings: Settings, tz: ZoneInfo) -> None:
    """При старте бота — перечитать все запланированные напоминания и положить
    их обратно в JobQueue."""
    now = datetime.now(tz)
    scheduled = await appt_db.get_scheduled_reminders(now)
    for rem in scheduled:
        fire_at = rem.fire_at if rem.fire_at > now else now + timedelta(seconds=5)
        application.job_queue.run_once(
            _send_reminder,
            when=fire_at,
            name=_job_name(rem.id),
            data={
                "reminder_id": rem.id,
                "appointment_id": rem.appointment_id,
                "kind": rem.kind,
            },
        )
    logger.info("Перепланировано напоминаний при старте: %d", len(scheduled))


async def _send_reminder(context: ContextTypes.DEFAULT_TYPE) -> None:
    # Локальные импорты, чтобы избежать циклов
    from keyboards.reminders import build_reminder_keyboard
    from texts import ru

    job = context.job
    data = job.data
    reminder_id = data["reminder_id"]
    appointment_id = data["appointment_id"]

    appt = await appt_db.get(appointment_id)
    if appt is None or appt.status != "confirmed":
        logger.info(
            "Reminder %s: запись %s неактивна (status=%s) — пропускаем",
            reminder_id,
            appointment_id,
            appt.status if appt else None,
        )
        await appt_db.mark_reminder_sent(reminder_id)
        return

    chat_id = await appt_db.get_user_chat_id(appt.tg_user_id)
    if chat_id is None:
        logger.warning("Reminder %s: нет chat_id для пользователя %s", reminder_id, appt.tg_user_id)
        await appt_db.mark_reminder_sent(reminder_id)
        return

    business = context.application.bot_data["business"]
    text = ru.reminder_text(appt, business)
    keyboard = build_reminder_keyboard(appt.id)
    try:
        await context.bot.send_message(
            chat_id=chat_id,
            text=text,
            reply_markup=keyboard,
            parse_mode=ParseMode.HTML,
        )
        await appt_db.mark_reminder_sent(reminder_id)
        logger.info("Reminder %s sent to chat %s", reminder_id, chat_id)
    except Exception:
        logger.exception("Не удалось отправить напоминание %s", reminder_id)
