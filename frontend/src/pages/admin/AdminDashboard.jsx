import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, CheckCircle2, ClipboardList, Clock3, Radio, UserRoundCheck, UsersRound } from "lucide-react";
import api from "../../api/client.js";
import DataState from "../../components/DataState.jsx";
import DonutChart from "../../components/DonutChart.jsx";
import PageHeader from "../../components/PageHeader.jsx";
import SimpleBarChart from "../../components/SimpleBarChart.jsx";
import StatCard from "../../components/StatCard.jsx";

export default function AdminDashboard() {
  const [data, setData] = useState({});
  const [performance, setPerformance] = useState({ daily_submissions: [] });
  const [taskAnalytics, setTaskAnalytics] = useState({ by_status: [] });
  const [presence, setPresence] = useState({ online_count: 0, away_count: 0, offline_count: 0, employees: [] });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const refreshTimerRef = useRef(null);

  const loadDashboard = useCallback(() => {
    const end = new Date();
    const start = new Date();
    start.setDate(end.getDate() - 6);
    const params = { start_date: start.toISOString().slice(0, 10), end_date: end.toISOString().slice(0, 10) };
    Promise.allSettled([
      api.get("/admin/reports/dashboard/"),
      api.get("/admin/reports/performance/", { params }),
      api.get("/admin/reports/tasks/", { params }),
      api.get("/admin/employees/presence/")
    ])
      .then(([dashboardRes, performanceRes, taskRes, presenceRes]) => {
        if (dashboardRes.status === "fulfilled") setData(dashboardRes.value.data || {});
        if (performanceRes.status === "fulfilled") setPerformance(performanceRes.value.data || { daily_submissions: [] });
        if (taskRes.status === "fulfilled") setTaskAnalytics(taskRes.value.data || { by_status: [] });
        if (presenceRes.status === "fulfilled") setPresence(presenceRes.value.data || { online_count: 0, away_count: 0, offline_count: 0, employees: [] });
        const failed = [dashboardRes, performanceRes, taskRes, presenceRes].find((result) => result.status === "rejected");
        setError(failed?.reason?.message || "");
      })
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    loadDashboard();
    const handlePresence = (event) => {
      const employee = event.detail;
      setPresence((current) => {
        const employees = (current.employees || []).map((item) => item.id === employee.id ? { ...item, ...employee } : item);
        if (!employees.some((item) => item.id === employee.id)) employees.unshift(employee);
        const online_count = employees.filter((item) => item.presence_status === "ONLINE").length;
        const away_count = employees.filter((item) => item.presence_status === "AWAY").length;
        const offline_count = employees.filter((item) => item.presence_status === "OFFLINE").length;
        return { ...current, employees, online_count, away_count, offline_count };
      });
    };
    const handleDashboard = () => {
      window.clearTimeout(refreshTimerRef.current);
      refreshTimerRef.current = window.setTimeout(loadDashboard, 300);
    };
    window.addEventListener("employee360:presence.update", handlePresence);
    window.addEventListener("employee360:dashboard.update", handleDashboard);
    window.addEventListener("employee360:task.update", handleDashboard);
    return () => {
      window.removeEventListener("employee360:presence.update", handlePresence);
      window.removeEventListener("employee360:dashboard.update", handleDashboard);
      window.removeEventListener("employee360:task.update", handleDashboard);
      window.clearTimeout(refreshTimerRef.current);
    };
  }, [loadDashboard]);

  return (
    <DataState loading={loading} error={error}>
      <PageHeader
        eyebrow="Control center"
        title="Admin Dashboard"
        description="Track daily submissions, task health, and employee activity from one focused workspace."
        actions={
          <>
            <Link className="btn-primary" to="/admin/tasks/create">Assign Task</Link>
            <Link className="btn-secondary" to="/admin/employees/create">Add Employee</Link>
          </>
        }
      />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Total Employees" value={data.total_employees} icon={UsersRound} hint="Active team members" />
        <StatCard label="Online Now" value={presence.online_count} icon={Radio} tone="brand" hint="Live presence" />
        <StatCard label="Submitted Today" value={data.submitted_today} icon={UserRoundCheck} tone="brand" hint="Daily update received" />
        <StatCard label="Not Submitted Today" value={data.not_submitted_today} icon={Clock3} tone="notice" hint="Needs follow up" />
        <StatCard label="Pending Tasks" value={data.pending_tasks} icon={ClipboardList} tone="slate" />
        <StatCard label="Testing Verified" value={data.completed_tasks} icon={CheckCircle2} tone="brand" />
        <StatCard label="Reopened Tasks" value={data.blocked_tasks} icon={AlertTriangle} tone="accent" />
      </div>
      <div className="mt-5 grid gap-4 lg:grid-cols-3">
        <div className="panel p-5 lg:col-span-2">
          <h2 className="text-lg font-bold">Today at a glance</h2>
          <div className="mt-4 h-3 overflow-hidden rounded-full bg-slate-100">
            <div
              className="h-full rounded-full bg-brand"
              style={{ width: `${data.total_employees ? Math.min((data.submitted_today / data.total_employees) * 100, 100) : 0}%` }}
            />
          </div>
          <div className="mt-3 text-sm text-slate-600">
            {data.submitted_today || 0} of {data.total_employees || 0} employees submitted their daily update.
          </div>
        </div>
        <div className="panel p-5">
          <h2 className="text-lg font-bold">Quick actions</h2>
          <div className="mt-4 grid gap-2">
            <Link className="btn-secondary justify-start" to="/admin/work-updates">Review work updates</Link>
            <Link className="btn-secondary justify-start" to="/admin/reports">Open reports</Link>
            <Link className="btn-secondary justify-start" to="/admin/notifications">View notifications</Link>
          </div>
        </div>
      </div>
      <div className="mt-5 panel p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-lg font-bold">Employee presence</h2>
          <div className="text-sm font-semibold text-slate-500">{presence.online_count || 0} online / {presence.away_count || 0} away / {presence.offline_count || 0} offline</div>
        </div>
        <div className="mt-4 grid gap-2 md:grid-cols-2 xl:grid-cols-3">
          {(presence.employees || []).slice(0, 6).map((employee) => (
            <div key={employee.id} className="rounded-md border border-line p-3">
              <div className="flex items-center justify-between gap-3">
                <div>
                  <div className="font-bold text-ink">{employee.full_name}</div>
                  <div className="text-xs font-semibold text-slate-400">{employee.designation || employee.department}</div>
                </div>
                <span className={`rounded-full px-2 py-1 text-xs font-bold ${employee.presence_status === "ONLINE" ? "bg-emerald-100 text-emerald-700" : employee.presence_status === "BUSY" ? "bg-red-100 text-red-700" : employee.presence_status === "AWAY" ? "bg-amber-100 text-amber-700" : "bg-slate-100 text-slate-500"}`}>{employee.presence_status}</span>
              </div>
              <div className="mt-2 text-xs font-semibold text-slate-500">Last active: {employee.last_active_at ? new Date(employee.last_active_at).toLocaleString() : "Not available"}</div>
            </div>
          ))}
        </div>
      </div>
      <div className="mt-5 grid gap-4 xl:grid-cols-2">
        <div className="panel p-5">
          <SimpleBarChart
            title="7-day submission trend"
            data={performance.daily_submissions || []}
            labelKey={(item) => item.work_date}
            valueKey="updates"
          />
        </div>
        <div className="panel p-5">
          <DonutChart title="7-day task status" data={taskAnalytics.by_status || []} labelKey="status" />
        </div>
      </div>
    </DataState>
  );
}
