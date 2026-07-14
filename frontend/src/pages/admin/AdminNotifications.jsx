import { useEffect, useRef, useState } from "react";
import { Bell, CalendarCheck2, CheckCircle2, Clock3, Eye, Loader2, Trash2, X, XCircle } from "lucide-react";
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

export default function AdminNotifications() {
  const alert = useSweetAlert();
  const navigate = useNavigate();
  const clearedOnOpenRef = useRef(false);
  const [data, setData] = useState({ unread_count: 0, notifications: [] });
  const [page, setPage] = useState({ count: 0, next: null, previous: null, hasNext: false, hasPrevious: false });
  const [status, setStatus] = useState("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [savingId, setSavingId] = useState(null);
  const [decisionId, setDecisionId] = useState(null);
  const [reviewModal, setReviewModal] = useState({ open: false, notification: null });
  const [markingAll, setMarkingAll] = useState(false);
  const [deletingId, setDeletingId] = useState(null);
  const [deletingAll, setDeletingAll] = useState(false);

  const load = (url = "/admin/notifications/") => {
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
          await api.post("/admin/notifications/mark-all-read/", {});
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
      await api.put(`/admin/notifications/${id}/read/`, {});
      await load();
    } catch (err) {
      setError(err.message || "Could not mark notification as seen.");
    } finally {
      setSavingId(null);
    }
  }

  async function markAllRead() {
    if (markingAll || !data.unread_count) return;
    setMarkingAll(true);
    setError("");
    try {
      await api.post("/admin/notifications/mark-all-read/", {});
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
      navigate(notification.chat_conversation_id ? `/admin/chat?conversation=${notification.chat_conversation_id}` : "/admin/chat");
    } else if (notification.task) {
      navigate(`/admin/tasks?task=${notification.task}`);
    } else if (notification.leave_request) {
      openLeaveReview(notification);
    } else if (notification.notification_type === "ATTENDANCE_CORRECTION") {
      navigate("/admin/attendance");
    }
  }

  async function deleteNotification(notification) {
    if (deletingId) return;
    const confirmed = await alert.confirm("Delete notification permanently?", "This notification cannot be restored.", "Delete permanently");
    if (!confirmed) return;
    setDeletingId(notification.id);
    setError("");
    try {
      const response = await api.delete(`/admin/notifications/${notification.id}/`);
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
      await api.delete("/admin/notifications/delete-all/");
      setData({ unread_count: 0, notifications: [] });
      window.dispatchEvent(new CustomEvent("employee360:notification.read", { detail: { unread_count: 0 } }));
      await load();
    } catch (err) {
      setError(err.message || "Could not delete notifications.");
    } finally {
      setDeletingAll(false);
    }
  }

  function openLeaveReview(notification, status = "") {
    if (status) {
      decideLeave(notification, status);
      return;
    }
    setReviewModal({ open: true, notification });
  }

  async function decideLeave(notification = reviewModal.notification, status = "APPROVED") {
    if (decisionId || !notification?.leave_request) return;
    const confirmed = await alert.confirm(
      `${status === "APPROVED" ? "Approve" : "Reject"} request?`,
      `${notification.leave_employee_name || "Employee"}'s request will be ${status.toLowerCase()}.`,
      status === "APPROVED" ? "Approve" : "Reject"
    );
    if (!confirmed) return;
    setDecisionId(notification.id);
    setError("");
    try {
      await api.post(`/admin/leave-requests/${notification.leave_request}/decision/`, { status, decision_note: "" });
      await alert.success("Request reviewed", `The request was ${status.toLowerCase()}.`);
      setReviewModal({ open: false, notification: null });
      await load();
    } catch (err) {
      setError(err.message || "Could not review leave request.");
    } finally {
      setDecisionId(null);
    }
  }

  return (
    <>
      <PageHeader
        eyebrow="Alerts"
        title="Notifications"
        description="Task activity, leave requests, and work from home approvals that need admin attention."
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
            <button
              key={value}
              className={status === value ? "btn-primary" : "btn-secondary"}
              onClick={() => setStatus(value)}
            >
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
                      {notification.leave_request_status && <StatusBadge value={notification.leave_request_status} />}
                    </div>
                    <p className="mt-2 text-sm leading-6 text-slate-600">{notification.message}</p>
                    {notification.leave_request && (
                      <div className="mt-3 grid gap-3 rounded-md border border-line bg-slate-50 p-3 sm:grid-cols-4">
                        <InfoTile label="Employee" value={notification.leave_employee_name || "-"} />
                        <InfoTile label="Type" value={String(notification.leave_request_type || "LEAVE").replaceAll("_", " ")} />
                        <InfoTile label="Dates" value={`${notification.leave_start_date || "-"} to ${notification.leave_end_date || "-"}`} />
                        <InfoTile label="Days" value={notification.leave_total_days || 0} />
                      </div>
                    )}
                    <div className="mt-3 flex flex-wrap items-center gap-2 text-xs font-semibold text-slate-400">
                      <span>{notification.leave_employee_name || notification.employee_name || "Employee"}</span>
                      <span>{notification.project_name || "No project"}</span>
                      {notification.task_title && <span>{notification.task_title}</span>}
                      {notification.task_due_date && <span className="inline-flex items-center gap-1"><Clock3 size={13} /> Due {notification.task_due_date}</span>}
                      {notification.leave_request && <span className="inline-flex items-center gap-1"><CalendarCheck2 size={13} /> {notification.leave_employee_department || "Leave request"}</span>}
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {notification.notification_type === "TEAM_CHAT" && (
                      <button className="btn-secondary" onClick={() => openNotification(notification)}><Eye size={16} /> Open Chat</button>
                    )}
                    {notification.leave_request && (
                      <button className="btn-secondary" onClick={() => openLeaveReview(notification)}>
                        <Eye size={16} /> View Request
                      </button>
                    )}
                    {notification.leave_request && notification.leave_request_status === "PENDING" && (
                      <>
                        <button className="btn-secondary" disabled={decisionId === notification.id} onClick={() => openLeaveReview(notification, "APPROVED")}>
                          {decisionId === notification.id ? <Loader2 size={16} className="animate-spin" /> : <CheckCircle2 size={16} />}
                          Approve
                        </button>
                        <button className="btn-danger" disabled={decisionId === notification.id} onClick={() => openLeaveReview(notification, "REJECTED")}>
                          <XCircle size={16} /> Reject
                        </button>
                      </>
                    )}
                    {notification.task && (
                      <Link className="btn-secondary" to={`/admin/tasks?task=${notification.task}`}>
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
        <EmptyState title="No notifications" message="Task activity and leave request approvals will appear here." />
      )}
      {reviewModal.open && (
        <NotificationLeaveReviewModal
          notification={reviewModal.notification}
          saving={decisionId === reviewModal.notification?.id}
          onClose={() => setReviewModal({ open: false, notification: null })}
          onDecide={(status) => decideLeave(reviewModal.notification, status)}
        />
      )}
    </>
  );
}

function NotificationLeaveReviewModal({ notification, saving, onClose, onDecide }) {
  if (!notification) return null;
  const pending = notification.leave_request_status === "PENDING";
  const typeLabel = String(notification.leave_request_type || "LEAVE").replaceAll("_", " ");

  return (
    <div className="modal-backdrop">
      <div className="modal-card max-w-2xl">
        <div className="flex items-start justify-between gap-3 border-b border-line p-5">
          <div>
            <div className="text-xs font-black uppercase text-brand">Leave approval</div>
            <h2 className="mt-1 text-xl font-black text-ink">{notification.leave_employee_name || "Employee"}</h2>
            <p className="mt-1 text-sm font-semibold text-slate-500">{typeLabel}</p>
          </div>
          <button type="button" className="btn-secondary !w-auto" onClick={onClose} aria-label="Close leave request">
            <X size={18} />
          </button>
        </div>

        <div className="modal-body grid gap-4 p-5 sm:grid-cols-2">
          <InfoTile label="Designation" value={notification.leave_employee_department || "-"} />
          <InfoTile label="Status" value={<StatusBadge value={notification.leave_request_status} />} />
          <InfoTile label="Dates" value={`${notification.leave_start_date || "-"} to ${notification.leave_end_date || "-"}`} />
          <InfoTile label="Days" value={notification.leave_total_days || 0} />
          <div className="sm:col-span-2 rounded-md bg-slate-50 p-3 text-sm font-semibold leading-6 text-slate-700">
            {notification.message}
          </div>
        </div>

        <div className="modal-actions">
          <button type="button" className="btn-secondary" onClick={onClose}>Close</button>
          {pending && (
            <>
              <button
                type="button"
                className="btn-primary"
                onClick={() => onDecide("APPROVED")}
                disabled={saving}
              >
                <CheckCircle2 size={16} /> Approve
              </button>
              <button
                type="button"
                className="btn-danger"
                onClick={() => onDecide("REJECTED")}
                disabled={saving}
              >
                <XCircle size={16} /> Reject
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}

function InfoTile({ label, value }) {
  return (
    <div>
      <div className="text-[11px] font-black uppercase text-slate-400">{label}</div>
      <div className="mt-1 break-words text-sm font-bold text-ink">{value}</div>
    </div>
  );
}
