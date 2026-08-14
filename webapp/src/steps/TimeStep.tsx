import { useMemo } from "react";
import type { Slot } from "../api/types";
import { api } from "../api/client";
import { ContextCard } from "../components/ContextCard";
import { EmptyState, ErrorState, SkeletonGrid } from "../components/states";
import { useAsync } from "../hooks/useAsync";
import { useMainButton } from "../hooks/useMainButton";
import {
  DAY_PART_TITLE,
  dayPart,
  formatFullDate,
  type DayPart,
} from "../lib/format";
import { useBooking } from "../store/booking";
import { haptic } from "../telegram/webapp";

const PART_ORDER: DayPart[] = ["morning", "afternoon", "evening"];

export function TimeStep() {
  const { service, doctor, day, slot, setSlot, next } = useBooking();
  const { data, loading, error, reload } = useAsync(
    () => api.slots(service!.id, doctor!.id, day!.date),
    [service?.id, doctor?.id, day?.date],
  );

  const grouped = useMemo(() => {
    const groups: Record<DayPart, Slot[]> = {
      morning: [],
      afternoon: [],
      evening: [],
    };
    data?.slots.forEach((s) => groups[dayPart(s.time)].push(s));
    return groups;
  }, [data]);

  useMainButton({
    text: "Далее",
    visible: Boolean(slot),
    enabled: Boolean(slot),
    onClick: () => {
      haptic.impact();
      next();
    },
  });

  return (
    <div>
      <ContextCard
        rows={[
          { key: "Услуга", val: service?.title ?? "" },
          { key: "Врач", val: doctor?.name ?? "" },
        ]}
      />
      <h1 className="title">
        {day ? formatFullDate(day.date, day.weekday) : "Выберите время"}
      </h1>
      {data && (
        <div className="subtitle">
          {data.free_count > 0
            ? `Свободно ${data.free_count} ${pluralSlots(data.free_count)}`
            : "Свободных слотов нет"}
        </div>
      )}

      {loading && <SkeletonGrid cells={12} cols={4} height={48} />}
      {error && <ErrorState message={error} onRetry={reload} />}

      {data && data.free_count === 0 && (
        <EmptyState
          title="Нет свободных слотов"
          hint="Попробуйте выбрать другой день"
        />
      )}

      {data &&
        data.free_count > 0 &&
        PART_ORDER.map((part) => {
          const slots = grouped[part];
          if (slots.length === 0) return null;
          return (
            <div className="slot-group" key={part}>
              <div className="slot-group__title">{DAY_PART_TITLE[part]}</div>
              <div className="slot-grid">
                {slots.map((s) => {
                  const selected = slot?.time === s.time;
                  return (
                    <button
                      key={s.time}
                      className={`slot ${selected ? "slot--selected" : ""} ${
                        s.available ? "" : "slot--busy"
                      }`}
                      disabled={!s.available}
                      onClick={() => {
                        haptic.selection();
                        setSlot(s);
                      }}
                    >
                      {s.time}
                    </button>
                  );
                })}
              </div>
            </div>
          );
        })}
    </div>
  );
}

function pluralSlots(n: number): string {
  const mod10 = n % 10;
  const mod100 = n % 100;
  if (mod10 === 1 && mod100 !== 11) return "слот";
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 10 || mod100 >= 20)) return "слота";
  return "слотов";
}
