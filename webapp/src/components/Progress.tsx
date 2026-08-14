import { TOTAL_STEPS } from "../store/booking";

export function Progress({ step }: { step: number }) {
  const pct = Math.round((step / TOTAL_STEPS) * 100);
  return (
    <div className="progress">
      <div className="progress__label">
        Шаг {step} из {TOTAL_STEPS}
      </div>
      <div className="progress__track">
        <div className="progress__fill" style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}
