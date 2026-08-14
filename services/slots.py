import logging
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from config.business_loader import BusinessConfig, Doctor, PrebookedSlot, WorkingDay
from models import appointments as appt_db

logger = logging.getLogger(__name__)


def parse_hm(s: str) -> time:
    h, m = s.split(":")
    return time(int(h), int(m))


def get_working_days(today: date, days_ahead: int, business: BusinessConfig) -> list[date]:
    """Возвращает ближайшие days_ahead рабочих дней, начиная с today (включительно)."""
    result: list[date] = []
    cursor = today
    safety = days_ahead * 3 + 14
    while len(result) < days_ahead and safety > 0:
        wd = cursor.weekday()
        if business.working_hours.get(wd) is not None:
            result.append(cursor)
        cursor += timedelta(days=1)
        safety -= 1
    return result


def _generate_slot_times(
    day: date, working_day: WorkingDay, step_min: int, duration_min: int, tz: ZoneInfo
) -> list[datetime]:
    start_t = parse_hm(working_day.start)
    end_t = parse_hm(working_day.end)
    start_dt = datetime.combine(day, start_t, tzinfo=tz)
    end_dt = datetime.combine(day, end_t, tzinfo=tz)
    slots: list[datetime] = []
    cursor = start_dt
    while cursor + timedelta(minutes=duration_min) <= end_dt:
        slots.append(cursor)
        cursor += timedelta(minutes=step_min)
    return slots


def _prebooked_intervals(
    day: date,
    doctor_id: str,
    prebooked: tuple[PrebookedSlot, ...],
    today: date,
    tz: ZoneInfo,
) -> list[tuple[datetime, datetime]]:
    intervals: list[tuple[datetime, datetime]] = []
    for p in prebooked:
        if p.doctor_id != doctor_id:
            continue
        slot_day = today + timedelta(days=p.days_offset)
        if slot_day != day:
            continue
        start_dt = datetime.combine(day, parse_hm(p.time), tzinfo=tz)
        end_dt = start_dt + timedelta(minutes=p.duration_min)
        intervals.append((start_dt, end_dt))
    return intervals


def _overlaps(
    a_start: datetime, a_end: datetime, intervals: list[tuple[datetime, datetime]]
) -> bool:
    for b_start, b_end in intervals:
        if a_start < b_end and a_end > b_start:
            return True
    return False


async def get_available_slots(
    day: date,
    doctor_id: str | None,
    service_id: str,
    business: BusinessConfig,
    slot_step_min: int,
    tz: ZoneInfo,
    today: date,
    now: datetime,
) -> list[datetime]:
    """Возвращает свободные слоты на день для услуги/врача.

    Если doctor_id is None — режим «любой свободный»: слот свободен, если хотя бы
    один врач, оказывающий услугу, свободен в этот интервал.
    """
    working_day = business.working_hours.get(day.weekday())
    if working_day is None:
        return []

    service = business.get_service(service_id)
    if service is None:
        return []
    duration = service.duration_min

    raw_slots = _generate_slot_times(day, working_day, slot_step_min, duration, tz)

    day_start = datetime.combine(day, time(0, 0), tzinfo=tz)
    day_end = day_start + timedelta(days=1)

    if doctor_id is not None:
        taken = await appt_db.get_taken_slots(doctor_id, day_start, day_end)
        prebooked = _prebooked_intervals(day, doctor_id, business.prebooked_slots, today, tz)
        busy = taken + prebooked
        result: list[datetime] = []
        for s in raw_slots:
            s_end = s + timedelta(minutes=duration)
            if s < now:
                continue
            if _overlaps(s, s_end, busy):
                continue
            result.append(s)
        return result

    # Любой свободный: считаем свободным, если есть хотя бы один свободный врач
    doctors = business.doctors_for_service(service_id)
    if not doctors:
        return []
    doctor_busy: dict[str, list[tuple[datetime, datetime]]] = {}
    for d in doctors:
        taken = await appt_db.get_taken_slots(d.id, day_start, day_end)
        pre = _prebooked_intervals(day, d.id, business.prebooked_slots, today, tz)
        doctor_busy[d.id] = taken + pre

    result = []
    for s in raw_slots:
        s_end = s + timedelta(minutes=duration)
        if s < now:
            continue
        any_free = False
        for d in doctors:
            if not _overlaps(s, s_end, doctor_busy[d.id]):
                any_free = True
                break
        if any_free:
            result.append(s)
    return result


async def get_day_slots(
    day: date,
    doctor_id: str | None,
    service_id: str,
    business: BusinessConfig,
    slot_step_min: int,
    tz: ZoneInfo,
    today: date,
    now: datetime,
) -> list[tuple[datetime, bool]]:
    """Все слоты дня с флагом доступности (занятые НЕ скрываются, а помечаются).

    В отличие от get_available_slots, возвращает и занятые слоты — Mini App
    показывает их приглушёнными. Прошедшие слоты опускаются.
    Возвращает список кортежей (start_datetime, available).
    """
    working_day = business.working_hours.get(day.weekday())
    if working_day is None:
        return []

    service = business.get_service(service_id)
    if service is None:
        return []
    duration = service.duration_min

    raw_slots = _generate_slot_times(day, working_day, slot_step_min, duration, tz)
    day_start = datetime.combine(day, time(0, 0), tzinfo=tz)
    day_end = day_start + timedelta(days=1)

    if doctor_id is not None:
        taken = await appt_db.get_taken_slots(doctor_id, day_start, day_end)
        prebooked = _prebooked_intervals(day, doctor_id, business.prebooked_slots, today, tz)
        busy = taken + prebooked
        result: list[tuple[datetime, bool]] = []
        for s in raw_slots:
            if s < now:
                continue
            s_end = s + timedelta(minutes=duration)
            result.append((s, not _overlaps(s, s_end, busy)))
        return result

    # Любой свободный: слот доступен, если свободен хотя бы один подходящий врач
    doctors = business.doctors_for_service(service_id)
    if not doctors:
        return []
    doctor_busy: dict[str, list[tuple[datetime, datetime]]] = {}
    for d in doctors:
        taken = await appt_db.get_taken_slots(d.id, day_start, day_end)
        pre = _prebooked_intervals(day, d.id, business.prebooked_slots, today, tz)
        doctor_busy[d.id] = taken + pre

    result = []
    for s in raw_slots:
        if s < now:
            continue
        s_end = s + timedelta(minutes=duration)
        available = any(not _overlaps(s, s_end, doctor_busy[d.id]) for d in doctors)
        result.append((s, available))
    return result


async def is_slot_free(
    start_at: datetime,
    end_at: datetime,
    doctor_id: str,
    business: BusinessConfig,
    today: date,
    tz: ZoneInfo,
) -> bool:
    """Проверка занятости конкретного врача на конкретный интервал (для финального
    подтверждения записи из Mini App)."""
    day = start_at.date()
    day_start = datetime.combine(day, time(0, 0), tzinfo=tz)
    day_end = day_start + timedelta(days=1)
    taken = await appt_db.get_taken_slots(doctor_id, day_start, day_end)
    if _overlaps(start_at, end_at, taken):
        return False
    pre = _prebooked_intervals(day, doctor_id, business.prebooked_slots, today, tz)
    return not _overlaps(start_at, end_at, pre)


async def find_free_doctor(
    start_at: datetime,
    end_at: datetime,
    service_id: str,
    business: BusinessConfig,
    today: date,
    tz: ZoneInfo,
) -> Doctor | None:
    """Для режима «любой свободный»: выбирает первого свободного врача на слот."""
    doctors = business.doctors_for_service(service_id)
    day = start_at.date()
    day_start = datetime.combine(day, time(0, 0), tzinfo=tz)
    day_end = day_start + timedelta(days=1)
    for d in doctors:
        taken = await appt_db.get_taken_slots(d.id, day_start, day_end)
        if _overlaps(start_at, end_at, taken):
            continue
        pre = _prebooked_intervals(day, d.id, business.prebooked_slots, today, tz)
        if _overlaps(start_at, end_at, pre):
            continue
        return d
    return None
