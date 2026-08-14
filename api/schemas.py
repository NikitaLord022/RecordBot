"""Pydantic-схемы ответов/запросов Mini App API.

Это и есть «контракт», который ожидает фронт. Поля подобраны под реальные
сущности бэкенда (config/business.yaml, models/appointments.py).
"""

from pydantic import BaseModel, Field


class UserOut(BaseModel):
    id: int
    first_name: str = ""
    last_name: str = ""
    username: str | None = None


class AuthOut(BaseModel):
    user: UserOut
    business_name: str


class ServiceOut(BaseModel):
    id: str
    title: str
    duration_min: int
    price: float | None = None


class DoctorOut(BaseModel):
    id: str  # "any" для «Любой свободный»
    name: str
    specialty: str = ""
    any: bool = False


class DayOut(BaseModel):
    date: str  # "2026-06-12"
    weekday: str  # "Пт"
    is_weekend: bool
    has_slots: bool


class SlotOut(BaseModel):
    time: str  # "09:00"
    available: bool


class SlotsOut(BaseModel):
    date: str
    weekday: str
    free_count: int
    duration_min: int
    slots: list[SlotOut]


class PatientIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    phone: str = Field(min_length=3, max_length=32)


class AppointmentIn(BaseModel):
    service_id: str
    doctor_id: str | None = None  # None или "any" → «Любой свободный»
    date: str  # "2026-06-12"
    time: str  # "09:00"
    patient: PatientIn


class AppointmentSummary(BaseModel):
    service_name: str
    doctor_name: str
    date: str
    time: str
    client_name: str
    client_phone: str


class AppointmentOut(BaseModel):
    ok: bool
    appointment_id: int
    summary: AppointmentSummary
