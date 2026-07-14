import { useCallback, useEffect, useMemo, useState } from "react";
import { CalendarDays, CheckCircle2, Clock3, LocateFixed, LogIn, LogOut, RefreshCw, ShieldCheck } from "lucide-react";
import api from "../../api/client.js";
import { getList, getPageInfo, getPageUrl } from "../../api/response.js";
import EmptyState from "../../components/EmptyState.jsx";
import PageHeader from "../../components/PageHeader.jsx";
import PaginationControls from "../../components/PaginationControls.jsx";
import StatCard from "../../components/StatCard.jsx";
import StatusBadge from "../../components/StatusBadge.jsx";
import { useSweetAlert } from "../../components/SweetAlertProvider.jsx";

function formatTime(value) {
  return value ? new Date(value).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "-";
}

function localDateTimeToOffsetIso(value) {
  if (!value) return null;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return null;
  const offsetMinutes = -date.getTimezoneOffset();
  const sign = offsetMinutes >= 0 ? "+" : "-";
  const absolute = Math.abs(offsetMinutes);
  const pad = (number) => String(number).padStart(2, "0");
  return `${value.length === 16 ? `${value}:00` : value}${sign}${pad(Math.floor(absolute / 60))}:${pad(absolute % 60)}`;
}

function browserLocation() {
  return new Promise((resolve, reject) => {
    if (!navigator.geolocation) {
      reject(new Error("GPS is unavailable in this browser."));
      return;
    }
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => resolve({
        latitude: Number(coords.latitude.toFixed(7)),
        longitude: Number(coords.longitude.toFixed(7)),
        accuracy: Number(coords.accuracy.toFixed(2)),
      }),
      (error) => reject(new Error(error.code === 1 ? "Location permission is required for attendance." : "Could not read your location. Please retry.")),
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 }
    );
  });
}

export default function EmployeeAttendance() {
  const alert = useSweetAlert();
  const [today, setToday] = useState({ record: null, policy: null, policy_error: "" });
  const [history, setHistory] = useState([]);
  const [page, setPage] = useState({});
  const [busy, setBusy] = useState("");
  const [message, setMessage] = useState({ type: "", text: "" });
  const [regularization, setRegularization] = useState({ date: "", requested_check_in: "", requested_check_out: "", reason: "" });

  const loadToday = useCallback(() => api.get("/employee/attendance/today/").then((res) => setToday(res.data || {})), []);
  const loadHistory = useCallback((url = "/employee/attendance/history/") => api.get(url, { params: url.includes("?") ? {} : { page_size: 10 } }).then((res) => {
    setHistory(getList(res));
    setPage(getPageInfo(res));
  }), []);

  useEffect(() => { loadToday(); loadHistory(); }, [loadToday, loadHistory]);

  const record = today.record;
  const action = !record ? "check-in" : !record.check_out_at ? "check-out" : "done";
  const worked = useMemo(() => record ? `${Math.floor((record.net_work_minutes || 0) / 60)}h ${(record.net_work_minutes || 0) % 60}m` : "0h 0m", [record]);

  async function markAttendance(type) {
    setBusy(type);
    const actionLabel = type === "check-in" ? "check in" : "check out";
    setMessage({ type: "", text: "Requesting precise browser location..." });
    try {
      const coordinates = await browserLocation();
      setMessage({ type: "", text: `Location captured (accuracy +/- ${coordinates.accuracy}m). Validating attendance...` });
      const res = await api.post(`/employee/attendance/${type}/`, coordinates);
      const successText = res.message || `You have successfully ${type === "check-in" ? "checked in" : "checked out"}.`;
      setMessage({ type: "success", text: successText });
      await alert.success(type === "check-in" ? "Checked in" : "Checked out", successText);
      await Promise.all([loadToday(), loadHistory()]);
    } catch (error) {
      const errorText = error.message || "Attendance could not be recorded.";
      setMessage({ type: "error", text: errorText });
      const isRadiusError = /radius|outside|premises|office/i.test(errorText);
      await alert.error(isRadiusError ? "Not within office radius" : `Could not ${actionLabel}`, errorText);
    } finally {
      setBusy("");
    }
  }

  async function submitRegularization(event) {
    event.preventDefault();
    if (!regularization.requested_check_in && !regularization.requested_check_out) {
      const errorText = "Enter at least one requested check-in or check-out time.";
      setMessage({ type: "error", text: errorText });
      alert.error("Request not submitted", errorText);
      return;
    }
    setBusy("regularization");
    try {
      const payload = {
        ...regularization,
        requested_check_in: localDateTimeToOffsetIso(regularization.requested_check_in),
        requested_check_out: localDateTimeToOffsetIso(regularization.requested_check_out),
      };
      const res = await api.post("/employee/attendance/regularizations/", payload);
      setMessage({ type: "success", text: res.message });
      await alert.success("Correction request sent", res.message || "Your correction request was submitted.");
      setRegularization({ date: "", requested_check_in: "", requested_check_out: "", reason: "" });
    } catch (error) {
      const errorText = error.message || "Could not submit correction request.";
      setMessage({ type: "error", text: errorText });
      alert.error("Request not submitted", errorText);
    } finally {
      setBusy("");
    }
  }

  return (
    <>
      <PageHeader eyebrow="Browser-secured attendance" title="My Attendance" description="Check in and out using precise browser GPS. Signing in to MyHub does not mark attendance." actions={<button className="btn-secondary" onClick={loadToday}><RefreshCw size={16} /> Refresh</button>} />

      {message.text && <div className={`mb-4 rounded-md border p-3 text-sm font-semibold ${message.type === "error" ? "border-red-200 bg-red-50 text-red-700" : message.type === "success" ? "border-emerald-200 bg-emerald-50 text-emerald-700" : "border-blue-200 bg-blue-50 text-blue-700"}`}>{message.text}</div>}
      {today.policy_error && <div className="mb-4 rounded-md border border-amber-200 bg-amber-50 p-3 text-sm font-semibold text-amber-800">{today.policy_error}</div>}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Today's Status" value={record?.attendance_status?.replaceAll("_", " ") || "Not checked in"} icon={ShieldCheck} />
        <StatCard label="Check In" value={formatTime(record?.check_in_at)} icon={LogIn} tone="sky" />
        <StatCard label="Check Out" value={formatTime(record?.check_out_at)} icon={LogOut} tone="violet" />
        <StatCard label="Working Time" value={worked} icon={Clock3} tone="notice" />
      </div>

      <section className="employee-hero mt-5 rounded-lg border border-white/80 p-4 shadow-sm sm:p-5">
        <div className="flex flex-col gap-5 md:flex-row md:items-center md:justify-between">
          <div className="min-w-0">
            <div className="flex flex-wrap gap-2"><StatusBadge value={record?.mode || "OFFICE"} />{record?.is_late && <StatusBadge value="LATE" />}</div>
            <h2 className="mt-3 text-xl font-black text-ink">{action === "check-in" ? "Ready to start your day?" : action === "check-out" ? "You are currently checked in" : "Attendance completed for today"}</h2>
            <p className="mt-2 text-sm font-semibold text-slate-600">GPS is requested only when you press the attendance button. Accuracy must meet your assigned policy.</p>
            {today.policy && <p className="mt-2 text-xs font-bold text-slate-500">Policy: {today.policy.name} - {today.policy.office_start_time}-{today.policy.office_end_time} - GPS accuracy &lt;= {today.policy.gps_accuracy_threshold_meters}m</p>}
          </div>
          {action !== "done" && (
            <button className="btn-primary min-w-44" disabled={Boolean(busy) || Boolean(today.policy_error)} onClick={() => markAttendance(action)}>
              <LocateFixed size={18} /> {busy === action ? "Reading location..." : action === "check-in" ? "Check In" : "Check Out"}
            </button>
          )}
          {action === "done" && <div className="grid h-16 w-16 place-items-center rounded-full bg-emerald-100 text-emerald-700"><CheckCircle2 size={32} /></div>}
        </div>
      </section>

      <div className="mt-5 grid gap-5 xl:grid-cols-[1.35fr_0.65fr]">
        <section className="panel overflow-hidden">
          <div className="border-b border-line p-4"><h2 className="font-black">Attendance history</h2></div>
          {history.length ? <>
            <div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead className="table-head"><tr><th className="p-3">Date</th><th>Mode</th><th>In</th><th>Out</th><th>Hours</th><th>Status</th></tr></thead><tbody>{history.map((item) => <tr className="table-row" key={item.id}><td className="p-3 font-bold">{item.date}</td><td><StatusBadge value={item.mode} /></td><td>{formatTime(item.check_in_at)}</td><td>{formatTime(item.check_out_at)}</td><td>{item.working_hours}</td><td><StatusBadge value={item.attendance_status} /></td></tr>)}</tbody></table></div>
            <PaginationControls page={page} onPrevious={() => loadHistory(page.previous)} onNext={() => loadHistory(page.next)} onPageChange={(nextPage) => loadHistory(getPageUrl(page, nextPage))} />
          </> : <EmptyState title="No attendance history" message="Your records will appear after your first check-in." />}
        </section>

        <form className="panel p-4" onSubmit={submitRegularization}>
          <div className="flex items-center gap-2"><CalendarDays className="text-brand" size={20} /><h2 className="font-black">Request correction</h2></div>
          <p className="mt-2 text-sm text-slate-500">Ask HR to correct a missing or inaccurate attendance record.</p>
          <label className="mt-4 block text-sm font-semibold">Date<input className="field mt-1" type="date" required value={regularization.date} onChange={(e) => setRegularization({ ...regularization, date: e.target.value })} /></label>
          <label className="mt-3 block text-sm font-semibold">Requested check-in<input className="field mt-1" type="datetime-local" value={regularization.requested_check_in} onChange={(e) => setRegularization({ ...regularization, requested_check_in: e.target.value })} /></label>
          <label className="mt-3 block text-sm font-semibold">Requested check-out<input className="field mt-1" type="datetime-local" value={regularization.requested_check_out} onChange={(e) => setRegularization({ ...regularization, requested_check_out: e.target.value })} /></label>
          <label className="mt-3 block text-sm font-semibold">Reason<textarea className="field mt-1 min-h-24" required minLength={3} value={regularization.reason} onChange={(e) => setRegularization({ ...regularization, reason: e.target.value })} /></label>
          <button className="btn-secondary mt-4 w-full" disabled={Boolean(busy)}>{busy === "regularization" ? "Submitting..." : "Submit request"}</button>
        </form>
      </div>
    </>
  );
}
