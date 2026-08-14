import { api } from "../api/client";
import { ContextCard } from "../components/ContextCard";
import { ErrorState, SkeletonList } from "../components/states";
import { useAsync } from "../hooks/useAsync";
import { useBooking } from "../store/booking";
import { haptic } from "../telegram/webapp";

export function DoctorStep() {
  const { service, doctor, setDoctor, next } = useBooking();
  const { data, loading, error, reload } = useAsync(
    () => api.doctors(service!.id),
    [service?.id],
  );

  return (
    <div>
      <ContextCard rows={[{ key: "Услуга", val: service?.title ?? "" }]} />
      <h1 className="title">Выберите врача</h1>

      {loading && <SkeletonList rows={4} />}
      {error && <ErrorState message={error} onRetry={reload} />}

      {data && (
        <div className="list">
          {data.map((d) => (
            <button
              key={d.id}
              className={`option ${doctor?.id === d.id ? "option--selected" : ""}`}
              onClick={() => {
                haptic.selection();
                setDoctor(d);
                next();
              }}
            >
              <span className="option__main">
                <span className="option__title">
                  {d.any ? "✨ " : ""}
                  {d.name}
                </span>
                {d.specialty && <span className="option__sub">{d.specialty}</span>}
              </span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
