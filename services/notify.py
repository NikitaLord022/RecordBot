"""Уведомления администраторам студии (по ADMIN_IDS): новая заявка, вопрос клиента.

Все отправки безопасны: ошибка доставки одному админу (бот не запущен у него в
личке, заблокирован и т.п.) логируется, но не ломает основной сценарий клиента.
"""

import logging

from telegram.constants import ParseMode
from telegram.ext import Application

from config.settings import Settings
from models.appointments import Appointment
from texts import ru

logger = logging.getLogger(__name__)


def _targets(settings: Settings, demo_user_id: int) -> list[int]:
    """Кому слать уведомление. В демо — самому тестирующему (id заранее не нужен),
    иначе — всем админам из ADMIN_IDS."""
    if settings.demo_mode:
        return [demo_user_id]
    return list(settings.admin_ids)


async def _broadcast(application: Application, targets: list[int], text: str) -> None:
    for chat_id in targets:
        try:
            await application.bot.send_message(
                chat_id=chat_id, text=text, parse_mode=ParseMode.HTML
            )
        except Exception:
            logger.warning("Не удалось отправить уведомление %s", chat_id, exc_info=True)


async def notify_new_booking(
    application: Application, appt: Appointment, settings: Settings
) -> None:
    """Сообщить о новой записи (админам, в демо — самому записавшемуся)."""
    targets = _targets(settings, appt.tg_user_id)
    if not targets:
        return
    text = ru.admin_new_booking(appt)
    if settings.demo_mode:
        text = ru.demo_admin_note() + text
    await _broadcast(application, targets, text)


async def notify_question(
    application: Application,
    settings: Settings,
    user_name: str,
    username: str | None,
    user_id: int,
    question: str,
) -> None:
    """Переслать вопрос клиента админам (в демо — самому задавшему, для показа)."""
    targets = _targets(settings, user_id)
    if not targets:
        return
    text = ru.admin_question(user_name, username, user_id, question)
    if settings.demo_mode:
        text = ru.demo_admin_note() + text
    await _broadcast(application, targets, text)
