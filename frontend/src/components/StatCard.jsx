export default function StatCard({ label, value, icon: Icon, tone = "brand", hint, className = "" }) {
  const tones = {
    brand: "bg-brand/10 text-brand ring-brand/10",
    accent: "bg-accent/10 text-accent ring-accent/10",
    notice: "bg-notice/15 text-amber-700 ring-amber-500/10",
    slate: "bg-slate-100 text-slate-700 ring-slate-500/10",
    sky: "bg-sky-100 text-sky-700 ring-sky-500/10",
    violet: "bg-violet-100 text-violet-700 ring-violet-500/10"
  };

  return (
    <div className={`panel stat-card p-4 transition hover:-translate-y-0.5 hover:shadow-md ${className}`}>
      <div className="flex items-start justify-between gap-3">
        <div>
          <div className="text-xs font-bold uppercase text-slate-500">{label}</div>
          <div className="mt-2 text-3xl font-black text-ink">{value ?? 0}</div>
        </div>
        {Icon && (
          <div className={`rounded-lg p-2.5 ring-1 ${tones[tone] || tones.brand}`}>
            <Icon size={20} />
          </div>
        )}
      </div>
      {hint && <div className="mt-3 text-xs font-medium text-slate-500">{hint}</div>}
    </div>
  );
}
