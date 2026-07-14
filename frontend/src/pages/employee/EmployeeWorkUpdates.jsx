import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Loader2, Plus, Trash2 } from "lucide-react";
import api from "../../api/client.js";
import { getList, getPageInfo, getPageUrl } from "../../api/response.js";
import EmptyState from "../../components/EmptyState.jsx";
import PageHeader from "../../components/PageHeader.jsx";
import PaginationControls from "../../components/PaginationControls.jsx";
import StatusBadge from "../../components/StatusBadge.jsx";
import { useSweetAlert } from "../../components/SweetAlertProvider.jsx";

export default function EmployeeWorkUpdates() {
  const alert = useSweetAlert();
  const [updates, setUpdates] = useState([]);
  const [deletingId, setDeletingId] = useState(null);
  const [page, setPage] = useState({ count: 0, next: null, previous: null, hasNext: false, hasPrevious: false });
  const load = (url = "/employee/work-updates/") => api.get(url).then((res) => {
    setUpdates(getList(res));
    setPage(getPageInfo(res));
  });
  useEffect(() => { load(); }, []);

  async function deleteUpdate(update) {
    const confirmed = await alert.confirm(
      "Permanently delete work update?",
      `"${update.title}" will be removed permanently and cannot be recovered.`,
      "Delete Permanently",
    );
    if (!confirmed) return;
    setDeletingId(update.id);
    try {
      await api.delete(`/employee/work-updates/${update.id}/`);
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
        eyebrow="Daily log"
        title="My Work Updates"
        description="Your submitted updates are organized by date with time spent and current status."
        actions={<Link className="btn-primary" to="/employee/work-updates/create"><Plus size={16} /> Create Update</Link>}
      />
      <div className="panel overflow-hidden">
        {updates.length ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="table-head"><tr><th className="p-3">Date</th><th>Title</th><th>Status</th><th>Minutes</th><th>Action</th></tr></thead>
              <tbody>{updates.map((u) => <tr key={u.id} className="table-row"><td className="p-3 font-medium">{u.work_date}</td><td>{u.title}</td><td><StatusBadge value={u.status} /></td><td>{u.time_spent_minutes}</td><td><button className="btn-danger btn-icon-only" disabled={deletingId === u.id} onClick={() => deleteUpdate(u)} title="Permanently delete update" aria-label="Permanently delete update">{deletingId === u.id ? <Loader2 size={15} className="animate-spin" /> : <Trash2 size={15} />}</button></td></tr>)}</tbody>
            </table>
            <PaginationControls page={page} onPrevious={() => load(page.previous)} onNext={() => load(page.next)} onPageChange={(nextPage) => load(getPageUrl(page, nextPage))} />
          </div>
        ) : (
          <EmptyState title="No work updates yet" message="Create your first daily work update." action={<Link className="btn-primary" to="/employee/work-updates/create">Create Update</Link>} />
        )}
      </div>
    </>
  );
}
