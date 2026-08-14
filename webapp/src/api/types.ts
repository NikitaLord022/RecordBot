// Контракт API — повторяет api/schemas.py на бэкенде.

export interface User {
  id: number;
  first_name: string;
  last_name: string;
  username: string | null;
}

export interface AuthResponse {
  user: User;
  business_name: string;
}

export interface Service {
  id: string;
  title: string;
  duration_min: number;
  price: number | null;
}

export interface Doctor {
  id: string; // "any" для «Любой свободный»
  name: string;
  specialty: string;
  any: boolean;
}

export interface Day {
  date: string; // "2026-06-12"
  weekday: string; // "Пт"
  is_weekend: boolean;
  has_slots: boolean;
}

export interface Slot {
  time: string; // "09:00"
  available: boolean;
}

export interface SlotsResponse {
  date: string;
  weekday: string;
  free_count: number;
  duration_min: number;
  slots: Slot[];
}

export interface Patient {
  name: string;
  phone: string;
}

export interface AppointmentRequest {
  service_id: string;
  doctor_id: string | null; // null или "any" → «Любой свободный»
  date: string;
  time: string;
  patient: Patient;
}

export interface AppointmentSummary {
  service_name: string;
  doctor_name: string;
  date: string;
  time: string;
  client_name: string;
  client_phone: string;
}

export interface AppointmentResponse {
  ok: boolean;
  appointment_id: number;
  summary: AppointmentSummary;
}
