import { useEffect, useState } from "react";
import { Eye, Loader2, RefreshCw, RotateCcw, Search, Trash2, X } from "lucide-react";
import api from "../../api/client.js";
import { getList, getPageInfo } from "../../api/response.js";
import EmptyState from "../../components/EmptyState.jsx";
import PageHeader from "../../components/PageHeader.jsx";
import PaginationControls from "../../components/PaginationControls.jsx";
import StatusBadge from "../../components/StatusBadge.jsx";
import { useSweetAlert } from "../../components/SweetAlertProvider.jsx";

const PAGE_SIZE = 10;

export default function AdminWorkUpdates() {
  const alert = useSweetAlert();
  const [updates, setUpdates] = useState([]);
  const [page, setPage] = useState({ count: 0, next: null, previous: null, hasNext: false, hasPrevious: false });
  const [employees, setEmployees] = useState([]);
  const [filters, setFilters] = useState({ date: "", employee: "", department: "", status: "", page_size: PAGE_SIZE });
  const [selectedUpdate, setSelectedUpdate] = useState(null);
  const [deletingId, setDeletingId] = useState(null);
  const load = (url = "/admin/work-updates/", params = filters) => api.get(url, { params }).then((res) => {
    setUpdates(getList(res));
    setPage(getPageInfo(res));
  });
  useEffect(() => {
    api.get("/admin/employees/", { params: { active: "true", page_size: 200 } }).then((res) => setEmployees(getList(res)));
    load();
  }, []);

  async function deleteUpdate(update) {
    const confirmed = await alert.confirm(
      "Permanently delete work update?",
      `"${update.title}" will be removed permanently and cannot be recovered.`,
      "Delete Permanently",
    );
    if (!confirmed) return;
    setDeletingId(update.id);
    try {
      await api.delete(`/admin/work-updates/${update.id}/`);
      setSelectedUpdate((current) => current?.id === update.id ? null : current);
      await load();
      await alert.success("Work update deleted", "The work update was permanently removed.");
    } catch (error) {
      await alert.error("Delete failed", error.message || "Could not delete the work update.");
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <>
      <PageHeader
        eyebrow="Tracking"
        title="Work Updates"
        description="Filter daily updates by date, designation, and status to review employee output."
        actions={<button className="btn-secondary" onClick={() => load()}><RefreshCw size={16} /> Refresh</button>}
      />
      <div className="panel mb-4 grid gap-3 p-4 md:grid-cols-3 xl:grid-cols-5">
        <input className="field" type="date" value={filters.date} onChange={(e) => setFilters({ ...filters, date: e.target.value })} />
        <select className="field" value={filters.employee} onChange={(e) => setFilters({ ...filters, employee: e.target.value })}>
          <option value="">All employees</option>
          {employees.map((employee) => <option key={employee.id} value={employee.id}>{employee.full_name}</option>)}
        </select>
        <input className="field" placeholder="Designation" value={filters.department} onChange={(e) => setFilters({ ...filters, department: e.target.value })} />
        <select className="field" value={filters.status} onChange={(e) => setFilters({ ...filters, status: e.target.value })}><option value="">All</option><option>PENDING</option><option>IN_PROGRESS</option><option>COMPLETED</option><option>BLOCKED</option></select>
        <div className="flex gap-2">
          <button className="btn-secondary flex-1" onClick={() => { const next = { ...filters, page: 1 }; setFilters(next); load("/admin/work-updates/", next); }}><Search size={16} /> Apply</button>
          <button className="btn-secondary" onClick={() => { const next = { date: "", employee: "", department: "", status: "", page_size: PAGE_SIZE }; setFilters(next); load("/admin/work-updates/", next); }}><RotateCcw size={16} /></button>
        </div>
      </div>
      <div className="panel overflow-hidden">
        {updates.length ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="table-head"><tr><th className="p-3">Date</th><th>Employee</th><th>Designation</th><th>Title</th><th>Status</th><th>Minutes</th><th>Action</th></tr></thead>
              <tbody>{updates.map((u) => <tr key={u.id} className="table-row"><td className="p-3 font-medium">{u.work_date}</td><td>{u.employee_detail?.full_name}</td><td>{u.employee_detail?.designation || u.employee_detail?.department}</td><td>{u.title}</td><td><StatusBadge value={u.status} /></td><td>{u.time_spent_minutes}</td><td><div className="flex gap-2"><button className="btn-secondary !w-auto" onClick={() => setSelectedUpdate(u)} title="View update"><Eye size={15} /></button><button className="btn-danger btn-icon-only" disabled={deletingId === u.id} onClick={() => deleteUpdate(u)} title="Permanently delete update" aria-label="Permanently delete update">{deletingId === u.id ? <Loader2 size={15} className="animate-spin" /> : <Trash2 size={15} />}</button></div></td></tr>)}</tbody>
            </table>
            <PaginationControls page={page} onPrevious={() => load(page.previous, {})} onNext={() => load(page.next, {})} onPageChange={(nextPage) => { const next = { ...filters, page: nextPage }; setFilters(next); load("/admin/work-updates/", next); }} onPageSizeChange={(page_size) => { const next = { ...filters, page: 1, page_size }; setFilters(next); load("/admin/work-updates/", next); }} />
          </div>
        ) : (
          <EmptyState title="No work updates found" message="Try changing the date, designation, or status filter." />
        )}
      </div>
      {selectedUpdate && (
        <div className="sweet-alert-backdrop" role="dialog" aria-modal="true">
          <div className="w-full max-w-2xl rounded-lg bg-white p-5 shadow-xl">
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="text-xs font-black uppercase text-slate-400">{selectedUpdate.work_date}</div>
                <h2 className="mt-1 text-xl font-black text-ink">{selectedUpdate.title}</h2>
                <div className="mt-2 flex flex-wrap items-center gap-2 text-sm text-slate-500">
                  <span className="font-semibold">{selectedUpdate.employee_detail?.full_name}</span>
                  <span>{selectedUpdate.employee_detail?.designation || selectedUpdate.employee_detail?.department}</span>
                  <StatusBadge value={selectedUpdate.status} />
                </div>
              </div>
              <button className="btn-secondary !w-auto" onClick={() => setSelectedUpdate(null)} aria-label="Close"><X size={16} /></button>
            </div>
            <div className="mt-5 grid gap-4 text-sm leading-6 text-slate-600">
              <div><div className="mb-1 text-xs font-black uppercase text-slate-400">Description</div><p className="whitespace-pre-wrap">{selectedUpdate.description}</p></div>
              {selectedUpdate.remarks && <div><div className="mb-1 text-xs font-black uppercase text-slate-400">Remarks</div><p className="whitespace-pre-wrap">{selectedUpdate.remarks}</p></div>}
              <div className="grid gap-3 sm:grid-cols-2">
                <div className="rounded-md border border-line p-3"><div className="text-xs font-black uppercase text-slate-400">Time spent</div><div className="mt-1 font-bold text-ink">{selectedUpdate.time_spent_minutes} minutes</div></div>
                <div className="rounded-md border border-line p-3"><div className="text-xs font-black uppercase text-slate-400">Linked task</div><div className="mt-1 font-bold text-ink">{selectedUpdate.task_detail?.title || "No linked task"}</div></div>
              </div>
            </div>
            <div className="mt-5 flex justify-end">
              <button className="btn-danger !w-auto" disabled={deletingId === selectedUpdate.id} onClick={() => deleteUpdate(selectedUpdate)}>
                {deletingId === selectedUpdate.id ? <Loader2 size={16} className="animate-spin" /> : <Trash2 size={16} />} Delete Permanently
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
