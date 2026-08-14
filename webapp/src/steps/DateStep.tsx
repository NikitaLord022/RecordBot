import { useMemo, useState } from "react";
import { api } from "../api/client";
import { ContextCard } from "../components/ContextCard";
import { EmptyState, ErrorState, SkeletonGrid } from "../components/states";
import { useAsync } from "../hooks/useAsync";
import { dayNumber, formatMonthYear } from "../lib/format";
import { useBooking } from "../store/booking";
import { haptic } from "../telegram/webapp";

const PAGE_SIZE = 9;

export function DateStep() {
  const { service, doctor, day, setDay, next } = useBooking();
  const { data, loading, error, reload } = useAsync(
    () => api.days(service!.id, doctor!.id),
    [service?.id, doctor?.id],
  );
  const [page, setPage] = useState(0);

  const pageDays = useMemo(() => {
    if (!data) return [];
    return data.slice(page * PAGE_SIZE, page * PAGE_SIZE + PAGE_SIZE);
  }, [data, page]);

  const totalPages = data ? Math.ceil(data.length / PAGE_SIZE) : 1;
  const monthLabel = pageDays.length ? formatMonthYear(pageDays[0].date) : "";

  return (
    <div>
      <ContextCard
        rows={[
          { key: "Услуга", val: service?.title ?? "" },
          { key: "Врач", val: doctor?.name ?? "" },
        ]}
      />
      <h1 className="title">{monthLabel || "Выберите день"}</h1>
      {monthLabel && <div className="subtitle">Выберите удобный день</div>}

      {loading && <SkeletonGrid cells={9} cols={3} height={64} />}
      {error && <ErrorState message={error} onRetry={reload} />}

      {data && data.length === 0 && (
        <EmptyState
          title="Нет доступных дней"
          hint="На ближайшее время свободных дней нет"
        />
      )}

      {data && data.length > 0 && (
        <>
          {totalPages > 1 && (
            <div className="range-nav">
              <button
                className="range-nav__btn"
                disabled={page === 0}
                onClick={() => setPage((p) => p - 1)}
              >
                ‹
              </button>
              <span className="range-nav__label">{monthLabel}</span>
              <button
                className="range-nav__btn"
                disabled={page >= totalPages - 1}
                onClick={() => setPage((p) => p + 1)}
              >
                ›
              </button>
            </div>
          )}

          <div className="day-grid">
            {pageDays.map((d) => {
              const disabled = !d.has_slots;
              const selected = day?.date === d.date;
              return (
                <button
                  key={d.date}
                  className={`day ${selected ? "day--selected" : ""} ${
                    disabled ? "day--disabled" : ""
                  }`}
                  disabled={disabled}
                  onClick={() => {
                    haptic.selection();
                    setDay(d);
                    next();
                  }}
                >
                  <span
                    className={`day__weekday ${
                      d.is_weekend ? "day__weekday--weekend" : ""
                    }`}
                  >
                    {d.weekday}
                  </span>
                  <span className="day__num">{dayNumber(d.date)}</span>
                </button>
              );
            })}
          </div>
        </>
      )}
    </div>
  );
}
