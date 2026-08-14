import { useState } from "react";
import { ApiError, api } from "../api/client";
import { ContextCard } from "../components/ContextCard";
import { useMainButton } from "../hooks/useMainButton";
import { formatFullDate, formatDuration, formatPrice } from "../lib/format";
import { useBooking } from "../store/booking";
import { haptic } from "../telegram/webapp";

export function ConfirmStep() {
  const {
    service,
    doctor,
    day,
    slot,
    patientName,
    patientPhone,
    setAppointmentId,
    goTo,
  } = useBooking();

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async () => {
    if (!service || !day || !slot) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.createAppointment({
        service_id: service.id,
        doctor_id: doctor?.id ?? null,
        date: day.date,
        time: slot.time,
        patient: { name: patientName, phone: patientPhone },
      });
      haptic.success();
      setAppointmentId(res.appointment_id);
      goTo("success");
    } catch (e) {
      haptic.error();
      const msg = e instanceof ApiError ? e.message : "Не удалось создать запись";
      setError(msg);
      // Слот занят — предлагаем вернуться к выбору времени.
      if (e instanceof ApiError && e.status === 409) {
        setTimeout(() => goTo("time"), 1200);
      }
    } finally {
      setLoading(false);
    }
  };

  useMainButton({
    text: "Подтвердить запись",
    loading,
    onClick: submit,
  });

  const rows = [
    { key: "Услуга", val: service?.title ?? "" },
    { key: "Длительность", val: service ? formatDuration(service.duration_min) : "" },
    { key: "Врач", val: doctor?.name ?? "" },
    { key: "Дата", val: day ? formatFullDate(day.date, day.weekday) : "" },
    { key: "Время", val: slot?.time ?? "" },
    { key: "Имя", val: patientName },
    { key: "Телефон", val: patientPhone },
  ];
  if (service?.price != null) {
    rows.splice(1, 0, { key: "Стоимость", val: formatPrice(service.price) });
  }

  return (
    <div>
      <h1 className="title">Проверьте запись</h1>
      <ContextCard rows={rows} />
      {error && <div className="field__error" style={{ marginTop: 4 }}>{error}</div>}
      <div className="subtitle" style={{ marginTop: 14 }}>
        Нажимая «Подтвердить», вы соглашаетесь на обработку персональных данных.
      </div>
    </div>
  );
}
