import { motion } from "framer-motion";
import { ContextCard } from "../components/ContextCard";
import { useMainButton } from "../hooks/useMainButton";
import { formatFullDate } from "../lib/format";
import { useBooking } from "../store/booking";
import { tg } from "../telegram/webapp";

export function SuccessStep() {
  const { service, doctor, day, slot } = useBooking();

  useMainButton({
    text: "Готово",
    onClick: () => tg?.close(),
  });

  return (
    <div className="success">
      <motion.div
        className="success__check"
        initial={{ scale: 0 }}
        animate={{ scale: 1 }}
        transition={{ type: "spring", stiffness: 260, damping: 18 }}
      >
        ✓
      </motion.div>
      <div className="success__title">Вы записаны!</div>

      <ContextCard
        rows={[
          { key: "Услуга", val: service?.title ?? "" },
          { key: "Врач", val: doctor?.name ?? "" },
          { key: "Когда", val: day ? formatFullDate(day.date, day.weekday) : "" },
          { key: "Время", val: slot?.time ?? "" },
        ]}
      />

      <div className="subtitle" style={{ marginTop: 16 }}>
        Подтверждение придёт в чат с ботом. Там же можно перенести или отменить
        запись.
      </div>
    </div>
  );
}
