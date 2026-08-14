import { create } from "zustand";
import type { Day, Doctor, Service, Slot } from "../api/types";

export type StepKey =
  | "service"
  | "doctor"
  | "date"
  | "time"
  | "patient"
  | "confirm"
  | "success";

export const STEP_ORDER: StepKey[] = [
  "service",
  "doctor",
  "date",
  "time",
  "patient",
  "confirm",
  "success",
];

export const TOTAL_STEPS = 7;

interface BookingState {
  step: StepKey;
  direction: 1 | -1; // для анимации перехода

  service: Service | null;
  doctor: Doctor | null;
  day: Day | null;
  slot: Slot | null;
  patientName: string;
  patientPhone: string;
  appointmentId: number | null;

  setService: (s: Service) => void;
  setDoctor: (d: Doctor) => void;
  setDay: (d: Day) => void;
  setSlot: (s: Slot) => void;
  setPatient: (name: string, phone: string) => void;
  setAppointmentId: (id: number) => void;

  goTo: (step: StepKey) => void;
  next: () => void;
  back: () => void;
  reset: () => void;
}

function neighbor(step: StepKey, delta: number): StepKey {
  const i = STEP_ORDER.indexOf(step);
  const j = Math.min(STEP_ORDER.length - 1, Math.max(0, i + delta));
  return STEP_ORDER[j];
}

export const useBooking = create<BookingState>((set, get) => ({
  step: "service",
  direction: 1,

  service: null,
  doctor: null,
  day: null,
  slot: null,
  patientName: "",
  patientPhone: "",
  appointmentId: null,

  setService: (service) =>
    set({ service, doctor: null, day: null, slot: null }),
  setDoctor: (doctor) => set({ doctor, day: null, slot: null }),
  setDay: (day) => set({ day, slot: null }),
  setSlot: (slot) => set({ slot }),
  setPatient: (patientName, patientPhone) => set({ patientName, patientPhone }),
  setAppointmentId: (appointmentId) => set({ appointmentId }),

  goTo: (step) => {
    const dir =
      STEP_ORDER.indexOf(step) >= STEP_ORDER.indexOf(get().step) ? 1 : -1;
    set({ step, direction: dir });
  },
  next: () => set({ step: neighbor(get().step, 1), direction: 1 }),
  back: () => set({ step: neighbor(get().step, -1), direction: -1 }),

  reset: () =>
    set({
      step: "service",
      direction: 1,
      service: null,
      doctor: null,
      day: null,
      slot: null,
      patientName: "",
      patientPhone: "",
      appointmentId: null,
    }),
}));

/** Индекс текущего шага (1..7) для прогресса. */
export function stepNumber(step: StepKey): number {
  return STEP_ORDER.indexOf(step) + 1;
}
