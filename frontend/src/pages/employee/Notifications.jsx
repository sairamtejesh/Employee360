import { useEffect, useRef, useState } from "react";
import { Bell, CheckCircle2, Clock3, Eye, Loader2, Trash2 } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import api from "../../api/client.js";
import { getNotificationPayload, getPageUrl } from "../../api/response.js";
import EmptyState from "../../components/EmptyState.jsx";
import PageHeader from "../../components/PageHeader.jsx";
import PaginationControls from "../../components/PaginationControls.jsx";
import StatusBadge from "../../components/StatusBadge.jsx";
import { useSweetAlert } from "../../components/SweetAlertProvider.jsx";

const filters = [
  ["all", "All"],
  ["unread", "Unread"],
  ["read", "Seen"],
];

export default function Notifications() {
  const navigate = useNavigate();
  const alert = useSweetAlert();
  const clearedOnOpenRef = useRef(false);
  const [data, setData] = useState({ unread_count: 0, notifications: [] });
  const [page, setPage] = useState({ count: 0, next: null, previous: null, hasNext: false, hasPrevious: false });
  const [status, setStatus] = useState("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [savingId, setSavingId] = useState(null);
  const [markingAll, setMarkingAll] = useState(false);
  const [deletingId, setDeletingId] = useState(null);
  const [deletingAll, setDeletingAll] = useState(false);
  const load = (url = "/employee/notifications/") => {
    setLoading(true);
    setError("");
    const params = status === "all" ? {} : { status };
    return api.get(url, { params })
      .then((res) => {
        const payload = getNotificationPayload(res);
        setData({ unread_count: payload.unread_count, notifications: payload.notifications });
        setPage(payload.page);
      })
      .catch((err) => setError(err.message || "Could not load notifications."))
      .finally(() => setLoading(false));
  };
  useEffect(() => {
    let alive = true;
    const openScreen = async () => {
      if (!clearedOnOpenRef.current) {
        clearedOnOpenRef.current = true;
        try {
          await api.post("/employee/notifications/mark-all-read/", {});
          window.dispatchEvent(new CustomEvent("employee360:notification.read", { detail: { unread_count: 0 } }));
        } catch {
          // The list request below still gives the user a usable screen.
        }
      }
      if (alive) await load();
    };
    openScreen();
    return () => { alive = false; };
  }, [status]);
  useEffect(() => {
    const handleNotificationEvent = () => load();
    window.addEventListener("employee360:notification.new", handleNotificationEvent);
    window.addEventListener("employee360:notification.read", handleNotificationEvent);
    return () => {
      window.removeEventListener("employee360:notification.new", handleNotificationEvent);
      window.removeEventListener("employee360:notification.read", handleNotificationEvent);
    };
  }, [status]);

  async function markRead(id) {
    if (savingId) return;
    setSavingId(id);
    setError("");
    try {
      await api.put(`/employee/notifications/${id}/read/`, {});
      await load();
    } catch (err) {
      setError(err.message || "Could not mark notification as read.");
    } finally {
      setSavingId(null);
    }
  }

  async function markAllRead() {
    if (markingAll || !data.unread_count) return;
    setMarkingAll(true);
    setError("");
    try {
      await api.post("/employee/notifications/mark-all-read/", {});
      setData((current) => ({
        unread_count: 0,
        notifications: (current.notifications || []).map((notification) => ({ ...notification, is_read: true })),
      }));
      window.dispatchEvent(new CustomEvent("employee360:notification.read", { detail: { unread_count: 0 } }));
      await load();
    } catch (err) {
      setError(err.message || "Could not mark notifications as seen.");
    } finally {
      setMarkingAll(false);
    }
  }

  async function openNotification(notification) {
    if (!notification.is_read) await markRead(notification.id);
    if (notification.notification_type === "TEAM_CHAT") {
      navigate(notification.chat_conversation_id ? `/employee/chat?conversation=${notification.chat_conversation_id}` : "/employee/chat");
    } else if (notification.task) {
      navigate(`/employee/tasks?task=${notification.task}`);
    } else if (notification.title?.startsWith("Payslip available")) {
      navigate("/employee/payslips");
    } else if (notification.leave_request) {
      navigate("/employee/leave-requests");
    }
  }

  async function deleteNotification(notification) {
    if (deletingId) return;
    const confirmed = await alert.confirm("Delete notification permanently?", "This notification cannot be restored.", "Delete permanently");
    if (!confirmed) return;
    setDeletingId(notification.id);
    setError("");
    try {
      const response = await api.delete(`/employee/notifications/${notification.id}/`);
      window.dispatchEvent(new CustomEvent("employee360:notification.read", { detail: { unread_count: response.data?.unread_count || 0 } }));
      await load();
    } catch (err) {
      setError(err.message || "Could not delete notification.");
    } finally {
      setDeletingId(null);
    }
  }

  async function deleteAllNotifications() {
    if (deletingAll || !data.notifications?.length) return;
    const confirmed = await alert.confirm("Delete all notifications permanently?", "Every notification in your account will be removed and cannot be restored.", "Delete all permanently");
    if (!confirmed) return;
    setDeletingAll(true);
    setError("");
    try {
      await api.delete("/employee/notifications/delete-all/");
      setData({ unread_count: 0, notifications: [] });
      window.dispatchEvent(new CustomEvent("employee360:notification.read", { detail: { unread_count: 0 } }));
      await load();
    } catch (err) {
      setError(err.message || "Could not delete notifications.");
    } finally {
      setDeletingAll(false);
    }
  }

  return (
    <>
      <PageHeader
        eyebrow="Updates"
        title="Notifications"
        description="Task assignments, task updates, and project/team changes that need your attention."
      />
      <div className="mb-5 grid gap-3 md:grid-cols-[1fr_auto]">
        <div className="panel p-4">
          <div className="flex items-center gap-3">
            <div className="rounded-md bg-brand/10 p-2 text-brand"><Bell size={18} /></div>
            <div>
              <div className="text-2xl font-bold text-ink">{data.unread_count || 0}</div>
              <div className="text-sm font-semibold text-slate-500">Unread notifications</div>
            </div>
          </div>
        </div>
        <div className="panel flex items-center gap-2 p-3">
          {filters.map(([value, label]) => (
            <button key={value} className={status === value ? "btn-primary" : "btn-secondary"} onClick={() => setStatus(value)}>
              {label}
            </button>
          ))}
          <button className="btn-secondary" disabled={markingAll || !data.unread_count} onClick={markAllRead}>
            {markingAll ? <Loader2 size={16} className="animate-spin" /> : <CheckCircle2 size={16} />}
            Mark all seen
          </button>
          <button className="btn-danger" disabled={deletingAll || !data.notifications?.length} onClick={deleteAllNotifications}>
            {deletingAll ? <Loader2 size={16} className="animate-spin" /> : <Trash2 size={16} />}
            Delete all
          </button>
        </div>
      </div>

      {error && <div className="mb-4 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm font-semibold text-accent">{error}</div>}
      {loading ? (
        <div className="grid gap-3">
          {[1, 2, 3].map((item) => <div key={item} className="panel h-32 animate-pulse bg-white/70" />)}
        </div>
      ) : data.notifications?.length ? (
        <>
          <div className="grid gap-3">
            {data.notifications.map((notification) => (
              <div key={notification.id} className={`panel overflow-hidden ${notification.is_read ? "opacity-75" : "border-brand/30"}`}>
              <div className="p-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <button type="button" className="text-left font-bold hover:text-brand" onClick={() => openNotification(notification)}>{notification.title}</button>
                      <StatusBadge value={notification.notification_type} />
                      {notification.task_priority && <StatusBadge value={notification.task_priority} />}
                    </div>
                    <p className="mt-2 text-sm leading-6 text-slate-600">{notification.message}</p>
                    <div className="mt-3 flex flex-wrap items-center gap-2 text-xs font-semibold text-slate-400">
                      <span>{notification.project_name || "No project"}</span>
                      {notification.task_title && <span>{notification.task_title}</span>}
                      {notification.task_due_date && <span className="inline-flex items-center gap-1"><Clock3 size={13} /> Due {notification.task_due_date}</span>}
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {notification.notification_type === "TEAM_CHAT" && (
                      <button className="btn-secondary" onClick={() => openNotification(notification)}><Eye size={16} /> Open Chat</button>
                    )}
                    {notification.title?.startsWith("Payslip available") && (
                      <Link className="btn-secondary" to="/employee/payslips">
                        <Eye size={16} /> View Payslip
                      </Link>
                    )}
                    {notification.task && (
                      <Link className="btn-secondary" to={`/employee/tasks?task=${notification.task}`}>
                        <Eye size={16} /> View Task
                      </Link>
                    )}
                    {!notification.is_read && (
                      <button className="btn-secondary" disabled={savingId === notification.id} onClick={() => markRead(notification.id)}>
                        {savingId === notification.id ? <Loader2 size={16} className="animate-spin" /> : <CheckCircle2 size={16} />}
                        Mark seen
                      </button>
                    )}
                    <button className="btn-danger" disabled={deletingId === notification.id} onClick={() => deleteNotification(notification)}>
                      {deletingId === notification.id ? <Loader2 size={16} className="animate-spin" /> : <Trash2 size={16} />}
                      Delete
                    </button>
                  </div>
                </div>
              </div>
              </div>
            ))}
          </div>
          <PaginationControls page={page} onPrevious={() => load(page.previous)} onNext={() => load(page.next)} onPageChange={(nextPage) => load(getPageUrl(page, nextPage))} className="rounded-lg border border-line" />
        </>
      ) : (
        <EmptyState title="No notifications" message="New assignments and updates will appear here." />
      )}
    </>
  );
}
