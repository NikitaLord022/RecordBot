interface ErrorStateProps {
  message: string;
  onRetry?: () => void;
}

export function ErrorState({ message, onRetry }: ErrorStateProps) {
  return (
    <div className="state">
      <div className="state__emoji">⚠️</div>
      <div className="state__title">Что-то пошло не так</div>
      <div className="state__hint">{message}</div>
      {onRetry && (
        <button className="retry-btn" onClick={onRetry}>
          Повторить
        </button>
      )}
    </div>
  );
}

export function EmptyState({
  title,
  hint,
}: {
  title: string;
  hint?: string;
}) {
  return (
    <div className="state">
      <div className="state__emoji">🗓️</div>
      <div className="state__title">{title}</div>
      {hint && <div className="state__hint">{hint}</div>}
    </div>
  );
}

/** Skeleton-плейсхолдеры вместо спиннера на весь экран. */
export function SkeletonList({ rows = 5, height = 56 }: { rows?: number; height?: number }) {
  return (
    <div className="list">
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="skeleton" style={{ height }} />
      ))}
    </div>
  );
}

export function SkeletonGrid({
  cells = 12,
  cols = 4,
  height = 48,
}: {
  cells?: number;
  cols?: number;
  height?: number;
}) {
  return (
    <div
      style={{
        display: "grid",
        gridTemplateColumns: `repeat(${cols}, 1fr)`,
        gap: 10,
      }}
    >
      {Array.from({ length: cells }).map((_, i) => (
        <div key={i} className="skeleton" style={{ height }} />
      ))}
    </div>
  );
}
