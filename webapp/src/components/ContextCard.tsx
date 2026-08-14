interface Row {
  key: string;
  val: string;
}

/** Карточка-контекст сверху шага: что уже выбрано (услуга, врач, дата…). */
export function ContextCard({ rows }: { rows: Row[] }) {
  if (rows.length === 0) return null;
  return (
    <div className="context">
      {rows.map((r) => (
        <div className="context__row" key={r.key}>
          <span className="context__key">{r.key}</span>
          <span className="context__val">{r.val}</span>
        </div>
      ))}
    </div>
  );
}
