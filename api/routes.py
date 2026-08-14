"""REST-эндпоинты Mini App. Бизнес-логика не дублируется — переиспользуются
существующие services/* и models/*.
"""

import logging
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from api.auth import TgUser, get_current_user
from api.schemas import (
    AppointmentIn,
    AppointmentOut,
    AppointmentSummary,
    AuthOut,
    DayOut,
    DoctorOut,
    ServiceOut,
    SlotOut,
    SlotsOut,
    UserOut,
)
from config.business_loader import BusinessConfig
from config.settings import Settings
from models import analytics
from models import appointments as appt_db
from services import notify as notify_svc
from services import reminders as reminders_svc
from services import sheets as sheets_svc
from services import slots as slots_svc
from services import validators

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api")

WEEKDAYS_RU = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]


# ---------- доступ к общему состоянию приложения ----------


def _business(request: Request) -> BusinessConfig:
    return request.app.state.business


def _settings(request: Request) -> Settings:
    return request.app.state.settings


def _tz(request: Request) -> ZoneInfo:
    return request.app.state.tz


def _doctor_id_or_none(doctor_id: str | None) -> str | None:
    if doctor_id in (None, "", "any"):
        return None
    return doctor_id


def _doctor_display_name(doctor) -> str:
    return f"{doctor.name} ({doctor.specialty})" if doctor.specialty else doctor.name


# ---------- эндпоинты ----------


@router.post("/auth", response_model=AuthOut)
async def auth(request: Request, user: TgUser = Depends(get_current_user)) -> AuthOut:
    business = _business(request)
    return AuthOut(
        user=UserOut(
            id=user.id,
            first_name=user.first_name,
            last_name=user.last_name,
            username=user.username,
        ),
        business_name=business.info.name,
    )


@router.get("/services", response_model=list[ServiceOut])
async def services(request: Request, _: TgUser = Depends(get_current_user)) -> list[ServiceOut]:
    business = _business(request)
    return [
        ServiceOut(id=s.id, title=s.name, duration_min=s.duration_min, price=s.price)
        for s in business.services
    ]


@router.get("/doctors", response_model=list[DoctorOut])
async def doctors(
    request: Request,
    service_id: str = Query(...),
    _: TgUser = Depends(get_current_user),
) -> list[DoctorOut]:
    business = _business(request)
    if business.get_service(service_id) is None:
        raise HTTPException(status_code=404, detail="Услуга не найдена")
    result = [DoctorOut(id="any", name="Любой свободный бокс", specialty="", any=True)]
    for d in business.doctors_for_service(service_id):
        result.append(DoctorOut(id=d.id, name=d.name, specialty=d.specialty, any=False))
    return result


@router.get("/days", response_model=list[DayOut])
async def days(
    request: Request,
    service_id: str = Query(...),
    doctor_id: str | None = Query(default=None),
    _: TgUser = Depends(get_current_user),
) -> list[DayOut]:
    business = _business(request)
    settings = _settings(request)
    tz = _tz(request)
    if business.get_service(service_id) is None:
        raise HTTPException(status_code=404, detail="Услуга не найдена")

    today = datetime.now(tz).date()
    now = datetime.now(tz)
    did = _doctor_id_or_none(doctor_id)
    working_days = slots_svc.get_working_days(today, settings.booking_days_ahead, business)

    out: list[DayOut] = []
    for d in working_days:
        day_slots = await slots_svc.get_day_slots(
            day=d,
            doctor_id=did,
            service_id=service_id,
            business=business,
            slot_step_min=settings.slot_step_minutes,
            tz=tz,
            today=today,
            now=now,
        )
        has_slots = any(available for _, available in day_slots)
        out.append(
            DayOut(
                date=d.isoformat(),
                weekday=WEEKDAYS_RU[d.weekday()],
                is_weekend=d.weekday() >= 5,
                has_slots=has_slots,
            )
        )
    return out


@router.get("/slots", response_model=SlotsOut)
async def slots(
    request: Request,
    service_id: str = Query(...),
    date_str: str = Query(..., alias="date"),
    doctor_id: str | None = Query(default=None),
    _: TgUser = Depends(get_current_user),
) -> SlotsOut:
    business = _business(request)
    settings = _settings(request)
    tz = _tz(request)
    if business.get_service(service_id) is None:
        raise HTTPException(status_code=404, detail="Услуга не найдена")
    try:
        chosen = date.fromisoformat(date_str)
    except ValueError:
        raise HTTPException(status_code=400, detail="Неверный формат даты") from None

    today = datetime.now(tz).date()
    now = datetime.now(tz)
    did = _doctor_id_or_none(doctor_id)
    day_slots = await slots_svc.get_day_slots(
        day=chosen,
        doctor_id=did,
        service_id=service_id,
        business=business,
        slot_step_min=settings.slot_step_minutes,
        tz=tz,
        today=today,
        now=now,
    )
    service = business.get_service(service_id)
    slot_models = [
        SlotOut(time=dt.strftime("%H:%M"), available=available) for dt, available in day_slots
    ]
    return SlotsOut(
        date=chosen.isoformat(),
        weekday=WEEKDAYS_RU[chosen.weekday()],
        free_count=sum(1 for s in slot_models if s.available),
        duration_min=service.duration_min,
        slots=slot_models,
    )


@router.post("/appointments", response_model=AppointmentOut, status_code=status.HTTP_201_CREATED)
async def create_appointment(
    request: Request,
    payload: AppointmentIn,
    user: TgUser = Depends(get_current_user),
) -> AppointmentOut:
    business = _business(request)
    settings = _settings(request)
    tz = _tz(request)
    application = request.app.state.application

    service = business.get_service(payload.service_id)
    if service is None:
        raise HTTPException(status_code=404, detail="Услуга не найдена")

    # Валидация контактов теми же правилами, что и в боте.
    name = (payload.patient.name or "").strip()
    if not validators.is_valid_name(name):
        raise HTTPException(status_code=422, detail="Некорректное имя")
    phone = validators.normalize_phone(payload.patient.phone)
    if phone is None:
        raise HTTPException(status_code=422, detail="Некорректный телефон")

    # Сборка datetime слота.
    try:
        chosen_date = date.fromisoformat(payload.date)
        hh, mm = map(int, payload.time.split(":"))
        start_at = datetime.combine(chosen_date, time(hh, mm), tzinfo=tz)
    except (ValueError, TypeError):
        raise HTTPException(status_code=400, detail="Неверная дата или время") from None
    end_at = start_at + timedelta(minutes=service.duration_min)

    now = datetime.now(tz)
    today = now.date()
    if start_at < now:
        raise HTTPException(status_code=409, detail="Этот слот уже в прошлом")

    did = _doctor_id_or_none(payload.doctor_id)

    # «Любой свободный» → выбираем конкретного врача в момент подтверждения.
    if did is None:
        free = await slots_svc.find_free_doctor(start_at, end_at, service.id, business, today, tz)
        if free is None:
            raise HTTPException(status_code=409, detail="Слот уже занят, выберите другое время")
        doctor_id = free.id
        doctor_name = _doctor_display_name(free)
    else:
        doctor = business.get_doctor(did)
        if doctor is None:
            raise HTTPException(status_code=404, detail="Врач не найден")
        if not await slots_svc.is_slot_free(start_at, end_at, doctor.id, business, today, tz):
            raise HTTPException(status_code=409, detail="Слот уже занят, выберите другое время")
        doctor_id = doctor.id
        doctor_name = _doctor_display_name(doctor)

    # В приватном чате chat_id == tg_user_id — этого достаточно для напоминаний.
    chat_id = user.id
    await appt_db.upsert_user(user.id, chat_id, name, phone)
    # Атомарно: создаём запись, только если слот всё ещё свободен.
    appt_id = await appt_db.create_if_free(
        tg_user_id=user.id,
        service_id=service.id,
        service_name=service.name,
        doctor_id=doctor_id,
        doctor_name=doctor_name,
        start_at=start_at,
        end_at=end_at,
        client_name=name,
        client_phone=phone,
    )
    if appt_id is None:
        raise HTTPException(status_code=409, detail="Слот уже занят, выберите другое время")
    appt = await appt_db.get(appt_id)
    assert appt is not None

    # Та же служба напоминаний, что и у инлайн-флоу (общий JobQueue).
    await reminders_svc.schedule_for_appointment(application, appt, settings, tz)
    # Выгрузка/уведомление/метрика — «вдогонку», чтобы ответ Mini App был быстрым.
    application.create_task(sheets_svc.export_appointment(appt, settings, tz))
    application.create_task(notify_svc.notify_new_booking(application, appt, settings))
    application.create_task(analytics.track_event(analytics.EV_BOOK_CONFIRMED, user.id))

    return AppointmentOut(
        ok=True,
        appointment_id=appt_id,
        summary=AppointmentSummary(
            service_name=service.name,
            doctor_name=doctor_name,
            date=chosen_date.isoformat(),
            time=start_at.strftime("%H:%M"),
            client_name=name,
            client_phone=phone,
        ),
    )
