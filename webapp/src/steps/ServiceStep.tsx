import { api } from "../api/client";
import { ErrorState, SkeletonList } from "../components/states";
import { useAsync } from "../hooks/useAsync";
import { formatDuration, formatPrice } from "../lib/format";
import { useBooking } from "../store/booking";
import { haptic } from "../telegram/webapp";

export function ServiceStep() {
  const { service, setService, next } = useBooking();
  const { data, loading, error, reload } = useAsync(() => api.services(), []);

  return (
    <div>
      <h1 className="title">Выберите услугу</h1>

      {loading && <SkeletonList rows={4} />}
      {error && <ErrorState message={error} onRetry={reload} />}

      {data && (
        <div className="list">
          {data.map((s) => (
            <button
              key={s.id}
              className={`option ${service?.id === s.id ? "option--selected" : ""}`}
              onClick={() => {
                haptic.selection();
                setService(s);
                next();
              }}
            >
              <span className="option__main">
                <span className="option__title">{s.title}</span>
                <span className="option__sub">{formatDuration(s.duration_min)}</span>
              </span>
              {s.price != null && (
                <span className="option__price">{formatPrice(s.price)}</span>
              )}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
