import EmptyState from "./EmptyState.jsx";

export default function SimpleBarChart({ data = [], labelKey, valueKey, title, formatter = (value) => value }) {
  const rows = data.filter((item) => Number(item[valueKey] || 0) > 0);
  const max = Math.max(...rows.map((item) => Number(item[valueKey] || 0)), 1);

  return (
    <div className="min-w-0">
      {title && <h2 className="mb-4 break-words font-bold">{title}</h2>}
      {rows.length ? (
        <div className="space-y-3">
          {rows.map((item, index) => {
            const label = typeof labelKey === "function" ? labelKey(item) : item[labelKey];
            const value = Number(item[valueKey] || 0);
            return (
              <div key={`${label}-${index}`}>
                <div className="mb-1 grid grid-cols-[minmax(0,1fr)_auto] items-center gap-3 text-xs font-semibold text-slate-500">
                  <span className="truncate" title={label || "Unassigned"}>{label || "Unassigned"}</span>
                  <span className="shrink-0">{formatter(value)}</span>
                </div>
                <div className="h-2.5 overflow-hidden rounded-full bg-slate-100">
                  <div className="h-full rounded-full bg-brand" style={{ width: `${Math.max((value / max) * 100, 4)}%` }} />
                </div>
              </div>
            );
          })}
        </div>
      ) : (
        <EmptyState title="No chart data" message="Try widening the date range or clearing filters." />
      )}
    </div>
  );
}
