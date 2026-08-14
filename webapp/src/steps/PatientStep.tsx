import { useEffect, useState } from "react";
import { ContextCard } from "../components/ContextCard";
import { useMainButton } from "../hooks/useMainButton";
import { isValidName, normalizePhone } from "../lib/validators";
import { useBooking } from "../store/booking";
import { haptic, tg } from "../telegram/webapp";

export function PatientStep() {
  const { patientName, patientPhone, setPatient, next } = useBooking();

  const [name, setName] = useState(patientName);
  const [phone, setPhone] = useState(patientPhone);
  const [touched, setTouched] = useState(false);

  // Префилл имени из Telegram-профиля (только для UI; не доверяем как данным).
  useEffect(() => {
    if (!name) {
      const u = tg?.initDataUnsafe?.user;
      const full = [u?.first_name, u?.last_name].filter(Boolean).join(" ");
      if (full) setName(full);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const nameOk = isValidName(name);
  const phoneOk = normalizePhone(phone) !== null;
  const valid = nameOk && phoneOk;

  useMainButton({
    text: "Далее",
    enabled: valid,
    onClick: () => {
      if (!valid) return;
      haptic.impact();
      setPatient(name.trim(), normalizePhone(phone)!);
      next();
    },
  });

  return (
    <div>
      <ContextCard rows={[{ key: "Шаг", val: "Ваши контакты" }]} />
      <h1 className="title">Как с вами связаться?</h1>

      <div className="field">
        <div className="field__label">Имя</div>
        <input
          className="field__input"
          value={name}
          placeholder="Иван Иванов"
          onChange={(e) => setName(e.target.value)}
          onBlur={() => setTouched(true)}
        />
        {touched && !nameOk && (
          <div className="field__error">Введите имя (2–60 символов)</div>
        )}
      </div>

      <div className="field">
        <div className="field__label">Телефон</div>
        <input
          className="field__input"
          value={phone}
          type="tel"
          inputMode="tel"
          placeholder="+7 900 000-00-00"
          onChange={(e) => setPhone(e.target.value)}
          onBlur={() => setTouched(true)}
        />
        {touched && !phoneOk && (
          <div className="field__error">Введите корректный номер телефона</div>
        )}
      </div>
    </div>
  );
}
