import { CheckCircle2, Code2, RefreshCcw, ShieldCheck } from "lucide-react";
import StatusBadge from "./StatusBadge.jsx";

const roleMeta = {
  BACKEND: { label: "Backend", icon: Code2, tone: "bg-violet-50 text-violet-700" },
  FRONTEND: { label: "Frontend", icon: Code2, tone: "bg-sky-50 text-sky-700" },
  TESTER: { label: "Testing", icon: ShieldCheck, tone: "bg-amber-50 text-amber-700" },
};

export default function TaskWorkStatus({ assignments = [], title = "Role work tracking", emptyMessage = "No role assignments available." }) {
  if (!assignments.length) {
    return <div className="rounded-md border border-dashed border-line bg-white p-4 text-sm font-semibold text-slate-500">{emptyMessage}</div>;
  }

  return (
    <section aria-label={title}>
      <div className="mb-3 flex items-center gap-2 text-sm font-black text-ink">
        <CheckCircle2 size={17} className="text-brand" /> {title}
      </div>
      <div className="grid gap-2 md:grid-cols-2">
        {assignments.map((assignment) => {
          const meta = roleMeta[assignment.role] || roleMeta.BACKEND;
          const Icon = meta.icon;
          return (
            <article key={assignment.id || `${assignment.role}-${assignment.employee}`} className="rounded-md border border-line bg-white p-3">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className={`grid h-8 w-8 shrink-0 place-items-center rounded-md ${meta.tone}`}><Icon size={16} /></span>
                    <div>
                      <div className="truncate text-sm font-black text-ink">{assignment.employee_name || "Team member"}</div>
                      <div className="text-[11px] font-bold uppercase tracking-wide text-slate-500">{meta.label}{assignment.employee_code ? ` · ${assignment.employee_code}` : ""}</div>
                    </div>
                  </div>
                </div>
                <StatusBadge value={assignment.status} />
              </div>
              <div className="mt-3 flex flex-wrap gap-2 text-xs font-bold text-slate-600">
                <span className="rounded-full bg-emerald-50 px-2.5 py-1 text-emerald-700">Completed {assignment.completion_count || 0}×</span>
                {!!assignment.reopen_count && <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2.5 py-1 text-amber-700"><RefreshCcw size={12} /> Reopened {assignment.reopen_count}×</span>}
              </div>
              {assignment.last_outcome && <div className="mt-2 text-xs font-semibold text-slate-500">Last result: {String(assignment.last_outcome).replaceAll("_", " ")}</div>}
            </article>
          );
        })}
      </div>
    </section>
  );
}
