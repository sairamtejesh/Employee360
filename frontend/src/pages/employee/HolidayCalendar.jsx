import { useEffect, useMemo, useState } from "react";
import { CalendarDays, PartyPopper } from "lucide-react";
import api from "../../api/client.js";
import EmptyState from "../../components/EmptyState.jsx";
import PageHeader from "../../components/PageHeader.jsx";

const currentYear = new Date().getFullYear();
const themes = {
  EMERALD: { card: "border-emerald-200 bg-emerald-50", band: "bg-emerald-500", text: "text-emerald-800", badge: "bg-emerald-100 text-emerald-700" },
  BLUE: { card: "border-blue-200 bg-blue-50", band: "bg-blue-500", text: "text-blue-800", badge: "bg-blue-100 text-blue-700" },
  VIOLET: { card: "border-violet-200 bg-violet-50", band: "bg-violet-500", text: "text-violet-800", badge: "bg-violet-100 text-violet-700" },
  AMBER: { card: "border-amber-200 bg-amber-50", band: "bg-amber-500", text: "text-amber-800", badge: "bg-amber-100 text-amber-700" },
  ROSE: { card: "border-rose-200 bg-rose-50", band: "bg-rose-500", text: "text-rose-800", badge: "bg-rose-100 text-rose-700" },
  CYAN: { card: "border-cyan-200 bg-cyan-50", band: "bg-cyan-500", text: "text-cyan-800", badge: "bg-cyan-100 text-cyan-700" },
};

function dateParts(value) {
  const date = new Date(`${value}T00:00:00`);
  return {
    day: date.toLocaleDateString(undefined, { day: "2-digit" }),
    month: date.toLocaleDateString(undefined, { month: "short" }).toUpperCase(),
    weekday: date.toLocaleDateString(undefined, { weekday: "long" }),
  };
}

export default function HolidayCalendar() {
  const [year, setYear] = useState(currentYear);
  const [holidays, setHolidays] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    setLoading(true);
    setError("");
    api.get("/employee/holidays/", { params: { year } })
      .then((response) => setHolidays(Array.isArray(response.data) ? response.data : []))
      .catch((err) => setError(err.message || "Could not load the holiday calendar."))
      .finally(() => setLoading(false));
  }, [year]);

  const upcomingCount = useMemo(() => {
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    return holidays.filter((holiday) => new Date(`${holiday.date}T00:00:00`) >= today).length;
  }, [holidays]);

  return (
    <>
      <PageHeader
        eyebrow="Time to recharge"
        title="Holiday Calendar"
        description="Plan ahead with company holidays, festivals, and optional days."
        actions={
          <select className="field min-w-32" value={year} onChange={(event) => setYear(Number(event.target.value))} aria-label="Holiday year">
            {[currentYear - 1, currentYear, currentYear + 1, currentYear + 2].map((option) => <option key={option} value={option}>{option}</option>)}
          </select>
        }
      />

      <div className="mb-4 flex flex-wrap items-center gap-x-6 gap-y-2 border-y border-line py-3 text-sm font-bold text-slate-600">
        <span className="flex items-center gap-2"><CalendarDays size={17} className="text-brand" /> {holidays.length} holidays in {year}</span>
        <span className="flex items-center gap-2"><PartyPopper size={17} className="text-rose-500" /> {upcomingCount} upcoming</span>
      </div>

      {loading && <div className="py-12 text-center text-sm font-semibold text-slate-500">Loading holiday calendar...</div>}
      {error && <div className="rounded-md bg-red-50 p-4 text-sm font-semibold text-red-700">{error}</div>}
      {!loading && !error && holidays.length > 0 && (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {holidays.map((holiday) => {
            const theme = themes[holiday.color] || themes.EMERALD;
            const parts = dateParts(holiday.date);
            return (
              <article key={holiday.id} className={`overflow-hidden rounded-lg border ${theme.card}`}>
                <div className={`h-2 ${theme.band}`} />
                <div className="flex min-h-44 gap-4 p-4">
                  <div className={`grid h-20 w-20 shrink-0 content-center place-items-center rounded-lg bg-white shadow-sm ${theme.text}`}>
                    <div className="text-xs font-black uppercase">{parts.month}</div>
                    <div className="text-3xl font-black leading-none">{parts.day}</div>
                  </div>
                  <div className="min-w-0 flex-1">
                    <span className={`inline-flex rounded px-2 py-1 text-xs font-black ${theme.badge}`}>{holiday.holiday_type_label}</span>
                    <h2 className={`mt-3 break-words text-xl font-black ${theme.text}`}>{holiday.title}</h2>
                    <div className="mt-1 text-sm font-bold text-slate-600">{parts.weekday}</div>
                    {holiday.description && <p className="mt-2 text-sm font-semibold leading-5 text-slate-600">{holiday.description}</p>}
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      )}
      {!loading && !error && !holidays.length && <EmptyState title="No holidays published" message={`The admin has not added holidays for ${year} yet.`} />}
    </>
  );
}
