import { Inbox } from "lucide-react";

export default function EmptyState({ title = "No records found", message = "Try changing filters or adding a new record.", action }) {
  return (
    <div className="flex min-h-56 flex-col items-center justify-center rounded-lg border border-dashed border-line bg-slate-50/70 p-8 text-center">
      <div className="mb-3 rounded-full bg-white p-3 text-brand shadow-sm">
        <Inbox size={24} />
      </div>
      <h3 className="font-semibold text-ink">{title}</h3>
      <p className="mt-1 max-w-sm text-sm text-slate-500">{message}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}
