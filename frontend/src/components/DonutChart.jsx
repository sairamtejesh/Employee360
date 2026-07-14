import EmptyState from "./EmptyState.jsx";

const palette = ["#1e6b5f", "#c75146", "#e6a33a", "#3b82f6", "#64748b", "#7c3aed"];

export default function DonutChart({ data = [], labelKey, valueKey = "count", title }) {
  const rows = data.filter((item) => Number(item[valueKey] || 0) > 0);
  const total = rows.reduce((sum, item) => sum + Number(item[valueKey] || 0), 0);
  let cursor = 0;
  const gradient = rows
    .map((item, index) => {
      const value = Number(item[valueKey] || 0);
      const start = cursor;
      const end = cursor + (value / total) * 100;
      cursor = end;
      return `${palette[index % palette.length]} ${start}% ${end}%`;
    })
    .join(", ");

  return (
    <div className="min-w-0">
      {title && <h2 className="mb-4 break-words font-bold">{title}</h2>}
      {rows.length ? (
        <div className="grid gap-5 sm:grid-cols-[150px_1fr] sm:items-center">
          <div
            className="relative mx-auto h-36 w-36 rounded-full"
            style={{ background: `conic-gradient(${gradient})` }}
          >
            <div className="absolute inset-5 flex flex-col items-center justify-center rounded-full bg-white text-center shadow-inner">
              <span className="text-2xl font-bold text-ink">{total}</span>
              <span className="text-xs font-semibold text-slate-500">Total</span>
            </div>
          </div>
          <div className="space-y-2">
            {rows.map((item, index) => {
              const label = String(item[labelKey] || "Unassigned").replaceAll("_", " ");
              const value = Number(item[valueKey] || 0);
              return (
                <div key={`${label}-${index}`} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-3 rounded-md bg-slate-50 p-2 text-sm">
                  <span className="flex min-w-0 items-center gap-2 font-medium">
                    <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ backgroundColor: palette[index % palette.length] }} />
                    <span className="truncate" title={label}>{label}</span>
                  </span>
                  <span className="font-bold text-ink">{value}</span>
                </div>
              );
            })}
          </div>
        </div>
      ) : (
        <EmptyState title="No chart data" message="There are no matching tasks for this filter." />
      )}
    </div>
  );
}
