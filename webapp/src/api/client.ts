import { tg } from "../telegram/webapp";
import type {
  AppointmentRequest,
  AppointmentResponse,
  AuthResponse,
  Day,
  Doctor,
  Service,
  SlotsResponse,
} from "./types";

const BASE = import.meta.env.VITE_API_BASE ?? "";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

/**
 * Все запросы шлют «сырую» initData в заголовке Authorization — сервер
 * валидирует подпись. initData доступна только внутри Telegram.
 */
function authHeader(): Record<string, string> {
  const initData = tg?.initData ?? "";
  return initData ? { Authorization: `tma ${initData}` } : {};
}

// Бесплатный ngrok отдаёт страницу-предупреждение на обычные запросы из браузера.
// Этот заголовок заставляет ngrok пропускать её и возвращать настоящий JSON.
// Для других хостингов он просто игнорируется.
const NGROK_SKIP = { "ngrok-skip-browser-warning": "true" };

async function request<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        ...NGROK_SKIP,
        ...authHeader(),
        ...(options.headers ?? {}),
      },
    });
  } catch {
    throw new ApiError(0, "Нет соединения с сервером");
  }

  if (!res.ok) {
    let detail = `Ошибка ${res.status}`;
    try {
      const body = await res.json();
      if (body?.detail) detail = body.detail;
    } catch {
      /* ignore */
    }
    throw new ApiError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  auth: () => request<AuthResponse>("/api/auth", { method: "POST" }),

  services: () => request<Service[]>("/api/services"),

  doctors: (serviceId: string) =>
    request<Doctor[]>(`/api/doctors?service_id=${encodeURIComponent(serviceId)}`),

  days: (serviceId: string, doctorId: string | null) => {
    const params = new URLSearchParams({ service_id: serviceId });
    if (doctorId) params.set("doctor_id", doctorId);
    return request<Day[]>(`/api/days?${params.toString()}`);
  },

  slots: (serviceId: string, doctorId: string | null, date: string) => {
    const params = new URLSearchParams({ service_id: serviceId, date });
    if (doctorId) params.set("doctor_id", doctorId);
    return request<SlotsResponse>(`/api/slots?${params.toString()}`);
  },

  createAppointment: (payload: AppointmentRequest) =>
    request<AppointmentResponse>("/api/appointments", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};
