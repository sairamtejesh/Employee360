import { useEffect, useState } from "react";
import { CalendarDays, Check, Edit, Plus, Save, Search, Trash2, X } from "lucide-react";
import api from "../../api/client.js";
import { getList, getPageInfo, getPageUrl } from "../../api/response.js";
import EmptyState from "../../components/EmptyState.jsx";
import PageHeader from "../../components/PageHeader.jsx";
import PaginationControls from "../../components/PaginationControls.jsx";
import { useSweetAlert } from "../../components/SweetAlertProvider.jsx";

const currentYear = new Date().getFullYear();
const holidayTypes = [
  ["NATIONAL", "National Holiday"],
  ["FESTIVAL", "Festival"],
  ["COMPANY", "Company Holiday"],
  ["OPTIONAL", "Optional Holiday"],
  ["OTHER", "Other"],
];
const colorOptions = [
  ["EMERALD", "bg-emerald-500"],
  ["BLUE", "bg-blue-500"],
  ["VIOLET", "bg-violet-500"],
  ["AMBER", "bg-amber-500"],
  ["ROSE", "bg-rose-500"],
  ["CYAN", "bg-cyan-500"],
];
const cardThemes = {
  EMERALD: "border-emerald-200 bg-emerald-50/70 text-emerald-800",
  BLUE: "border-blue-200 bg-blue-50/70 text-blue-800",
  VIOLET: "border-violet-200 bg-violet-50/70 text-violet-800",
  AMBER: "border-amber-200 bg-amber-50/70 text-amber-800",
  ROSE: "border-rose-200 bg-rose-50/70 text-rose-800",
  CYAN: "border-cyan-200 bg-cyan-50/70 text-cyan-800",
};
const emptyForm = { title: "", date: "", holiday_type: "COMPANY", color: "EMERALD", description: "" };
const PAGE_SIZE = 10;

function formatHolidayDate(value) {
  return new Date(`${value}T00:00:00`).toLocaleDateString(undefined, {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
  });
}

export default function Holidays() {
  const alert = useSweetAlert();
  const [holidays, setHolidays] = useState([]);
  const [page, setPage] = useState({ count: 0, next: null, previous: null, hasNext: false, hasPrevious: false });
  const [filters, setFilters] = useState({ year: currentYear, holiday_type: "", search: "", page_size: PAGE_SIZE });
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(emptyForm);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const load = (url = "/admin/holidays/", params = filters) => api.get(url, { params }).then((response) => {
    setHolidays(getList(response));
    setPage(getPageInfo(response));
  });

  useEffect(() => { load(); }, []);

  function openEditor(holiday = null) {
    setEditing(holiday);
    setForm(holiday ? {
      title: holiday.title,
      date: holiday.date,
      holiday_type: holiday.holiday_type,
      color: holiday.color,
      description: holiday.description || "",
    } : emptyForm);
    setError("");
    setModalOpen(true);
  }

  async function saveHoliday(event) {
    event.preventDefault();
    setSaving(true);
    setError("");
    try {
      if (editing) await api.put(`/admin/holidays/${editing.id}/`, form);
      else await api.post("/admin/holidays/", form);
      setModalOpen(false);
      setEditing(null);
      setForm(emptyForm);
      await load();
      await alert.success(editing ? "Holiday updated" : "Holiday created", "The employee calendar has been updated.");
    } catch (err) {
      setError(err.message || "Could not save the holiday.");
    } finally {
      setSaving(false);
    }
  }

  async function deleteHoliday(holiday) {
    const confirmed = await alert.confirm("Delete holiday?", `${holiday.title} will be removed from the employee calendar.`, "Delete");
    if (!confirmed) return;
    try {
      await api.delete(`/admin/holidays/${holiday.id}/`);
      await load();
      await alert.success("Holiday deleted", "The calendar entry was removed.");
    } catch (err) {
      alert.error("Delete failed", err.message || "Could not delete the holiday.");
    }
  }

  return (
    <>
      <PageHeader
        eyebrow="Company calendar"
        title="Holiday Calendar"
        description="Publish organization holidays and optional days for every employee."
        actions={<button className="btn-primary" onClick={() => openEditor()}><Plus size={16} /> Add Holiday</button>}
      />

      <div className="panel mb-4 grid gap-3 p-4 md:grid-cols-[160px_220px_minmax(0,1fr)_auto]">
        <select className="field" value={filters.year} onChange={(event) => setFilters({ ...filters, year: Number(event.target.value) })}>
          {[currentYear - 1, currentYear, currentYear + 1, currentYear + 2].map((year) => <option key={year} value={year}>{year}</option>)}
        </select>
        <select className="field" value={filters.holiday_type} onChange={(event) => setFilters({ ...filters, holiday_type: event.target.value })}>
          <option value="">All holiday types</option>
          {holidayTypes.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
        <input className="field" placeholder="Search holiday" value={filters.search} onChange={(event) => setFilters({ ...filters, search: event.target.value })} />
        <button className="btn-secondary !w-auto" onClick={() => load()}><Search size={16} /> Apply</button>
      </div>

      {holidays.length ? (
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {holidays.map((holiday) => (
            <article key={holiday.id} className={`rounded-lg border p-4 ${cardThemes[holiday.color] || cardThemes.EMERALD}`}>
              <div className="flex items-start justify-between gap-3">
                <div className="flex min-w-0 items-start gap-3">
                  <div className="grid h-12 w-12 shrink-0 place-items-center rounded-md bg-white/80 shadow-sm">
                    <CalendarDays size={22} />
                  </div>
                  <div className="min-w-0">
                    <div className="text-xs font-black uppercase opacity-70">{holiday.holiday_type_label}</div>
                    <h2 className="mt-1 break-words text-lg font-black">{holiday.title}</h2>
                  </div>
                </div>
                <div className="flex shrink-0 gap-1">
                  <button className="btn-secondary !min-h-9 !w-9 !p-2" onClick={() => openEditor(holiday)} title="Edit holiday"><Edit size={15} /></button>
                  <button className="btn-danger !min-h-9 !w-9 !p-2" onClick={() => deleteHoliday(holiday)} title="Delete holiday"><Trash2 size={15} /></button>
                </div>
              </div>
              <div className="mt-4 text-sm font-black">{formatHolidayDate(holiday.date)}</div>
              {holiday.description && <p className="mt-2 text-sm font-semibold leading-5 opacity-80">{holiday.description}</p>}
            </article>
          ))}
        </div>
      ) : (
        <EmptyState title="No holidays published" message="Add the first holiday to make it visible to employees." action={<button className="btn-primary" onClick={() => openEditor()}>Add Holiday</button>} />
      )}
      <PaginationControls page={page} onPrevious={() => load(page.previous, {})} onNext={() => load(page.next, {})} onPageChange={(nextPage) => load(getPageUrl(page, nextPage), {})} className="mt-4 rounded-lg border border-line" />

      {modalOpen && (
        <div className="modal-backdrop">
          <form onSubmit={saveHoliday} className="modal-card max-w-2xl">
            <div className="flex items-start justify-between gap-3 border-b border-line p-4">
              <div>
                <div className="text-xs font-black uppercase text-brand">Calendar entry</div>
                <h2 className="mt-1 text-xl font-black text-ink">{editing ? "Edit Holiday" : "Add Holiday"}</h2>
              </div>
              <button type="button" className="btn-secondary !w-auto" onClick={() => setModalOpen(false)} aria-label="Close holiday editor"><X size={18} /></button>
            </div>
            <div className="modal-body grid gap-4 p-4 sm:grid-cols-2">
              <label className="block sm:col-span-2"><span className="mb-1 block text-sm font-semibold text-slate-600">Holiday name</span><input className="field" value={form.title} onChange={(event) => setForm({ ...form, title: event.target.value })} required /></label>
              <label className="block"><span className="mb-1 block text-sm font-semibold text-slate-600">Date</span><input className="field" type="date" value={form.date} onChange={(event) => setForm({ ...form, date: event.target.value })} required /></label>
              <label className="block"><span className="mb-1 block text-sm font-semibold text-slate-600">Type</span><select className="field" value={form.holiday_type} onChange={(event) => setForm({ ...form, holiday_type: event.target.value })}>{holidayTypes.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
              <label className="block sm:col-span-2"><span className="mb-2 block text-sm font-semibold text-slate-600">Card color</span><div className="flex flex-wrap gap-3">{colorOptions.map(([value, colorClass]) => <button key={value} type="button" className={`grid h-9 w-9 place-items-center rounded-md ${colorClass} text-white ring-offset-2 ${form.color === value ? "ring-2 ring-slate-500" : ""}`} onClick={() => setForm({ ...form, color: value })} title={value.toLowerCase()}>{form.color === value && <Check size={16} />}</button>)}</div></label>
              <label className="block sm:col-span-2"><span className="mb-1 block text-sm font-semibold text-slate-600">Description</span><textarea className="field min-h-24 resize-y" value={form.description} onChange={(event) => setForm({ ...form, description: event.target.value })} /></label>
              {error && <div className="sm:col-span-2 rounded-md bg-red-50 p-3 text-sm font-semibold text-red-700">{error}</div>}
            </div>
            <div className="modal-actions">
              <button type="button" className="btn-secondary !w-auto" onClick={() => setModalOpen(false)}>Cancel</button>
              <button type="submit" className="btn-primary !w-auto" disabled={saving}><Save size={16} /> {saving ? "Saving" : "Save Holiday"}</button>
            </div>
          </form>
        </div>
      )}
    </>
  );
}
