import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Activity, ArrowLeft, BarChart3, BriefcaseBusiness, Building2, CalendarClock, CheckCircle2, Clock3, ClipboardList, Code2, Gauge, Hash, ShieldCheck, Target, UserRound, Zap } from "lucide-react";
import api from "../../api/client.js";
import DataState from "../../components/DataState.jsx";
import DonutChart from "../../components/DonutChart.jsx";
import PageHeader from "../../components/PageHeader.jsx";
import SimpleBarChart from "../../components/SimpleBarChart.jsx";
import StatCard from "../../components/StatCard.jsx";
import StatusBadge from "../../components/StatusBadge.jsx";

export default function EmployeeAnalytics() {
  const { id } = useParams();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    setLoading(true);
    api.get(`/admin/employees/${id}/analytics/`)
      .then((res) => setData(res.data))
      .catch((err) => setError(err.message || "Could not load employee analytics."))
      .finally(() => setLoading(false));
  }, [id]);

  const overview = data?.overview || {};
  const summary = data?.task_summary || {};
  const performance = data?.performance || {};
  const work = data?.work_analytics || {};
  const attendance = data?.attendance || {};
  const availability = overview.availability || attendance.availability || { status: "OFFICE", label: "Office" };
  const initials = (overview.full_name || "Employee")
    .split(" ")
    .map((part) => part[0])
    .slice(0, 2)
    .join("")
    .toUpperCase();
  const lastActive = overview.last_active_at ? new Date(overview.last_active_at).toLocaleString() : "Not available";
  const role = overview.role?.replace("_", " ") || "-";
  const presence = overview.presence_status || "OFFLINE";

  const taskSummaryCards = [
    { label: "Total Tasks", value: summary.total_tasks, icon: ClipboardList, tone: "slate" },
    { label: "Active Tasks", value: summary.active_tasks, icon: Activity, tone: "brand" },
    { label: "Pending Tasks", value: summary.pending_tasks, icon: Clock3, tone: "notice" },
    { label: "Completed Tasks", value: summary.completed_tasks, icon: CheckCircle2, tone: "sky" },
    { label: "Overdue Tasks", value: summary.overdue_tasks, icon: CalendarClock, tone: "accent" }
  ];

  const performanceCards = [
    { icon: Target, label: "Completion Rate", value: `${summary.completion_rate || 0}%`, caption: "Completed against assigned work" },
    { icon: Zap, label: "Productivity Score", value: `${performance.productivity_score || work.productivity_score || 0}%`, caption: "Weighted task progress signal" },
    { icon: Gauge, label: "Efficiency Score", value: `${performance.efficiency_score || 0}%`, caption: "Delivery consistency and speed" },
    { icon: BarChart3, label: "Task Success Rate", value: `${work.task_success_rate || 0}%`, caption: "Resolved work without overdue drag" }
  ];
  const roleWork = summary.role_work || {};
  const visibleRoleWork = [
    { key: "BACKEND", label: "Backend work", icon: Code2 },
    { key: "FRONTEND", label: "Frontend work", icon: Code2 },
    { key: "TESTER", label: "Testing reviews", icon: ShieldCheck },
  ].filter((item) => Number(roleWork[item.key]?.assigned || 0) > 0);

  return (
    <DataState loading={loading} error={error}>
      <PageHeader
        eyebrow="Employee analytics"
        title={overview.full_name || "Employee Profile"}
        description="Task performance, productivity trends, and current work status in one focused view."
        actions={<><Link className="btn-secondary" to="/admin/employees"><ArrowLeft size={16} /> Employees</Link><Link className="btn-primary" to={`/admin/employees/${id}/edit`}>Edit Profile</Link></>}
      />

      <section className="employee-analytics-hero mb-4 rounded-lg border p-4">
        <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_280px] xl:items-stretch">
          <div className="flex min-w-0 flex-col gap-3 sm:flex-row sm:items-start">
            <div className="grid h-16 w-16 shrink-0 place-items-center rounded-full bg-brand text-xl font-black text-white shadow-md shadow-brand/20">
              {initials}
            </div>
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="max-w-full break-words text-2xl font-black leading-tight text-theme-primary">
                  {overview.full_name || "Employee Profile"}
                </h2>
                <StatusBadge value={overview.is_active === false ? "INACTIVE" : "ACTIVE"} />
              </div>
              <p className="mt-1 break-words text-sm font-semibold text-theme-secondary">{overview.email || "No email available"}</p>

              <div className="mt-3 grid gap-2 sm:grid-cols-2 2xl:grid-cols-4">
                <EmployeeFact icon={Hash} label="Employee ID" value={overview.c_code || "-"} />
                <EmployeeFact icon={BriefcaseBusiness} label="Designation" value={overview.designation || "-"} />
                <EmployeeFact icon={UserRound} label="Role" value={role} />
              </div>
            </div>
          </div>

          <aside className="status-card grid content-start gap-3 rounded-lg border p-3">
            <div className="flex items-center justify-between gap-3 rounded-md bg-theme-soft p-3">
              <div>
                <div className="text-xs font-black uppercase tracking-wide text-theme-muted">Current availability</div>
                <div className="mt-1 text-base font-black text-theme-primary">{availability.label || "Office"}</div>
              </div>
              <StatusBadge value={availability.status || "OFFICE"} />
            </div>
            <div className="flex items-center justify-between gap-3 rounded-md border border-line p-3">
              <div>
                <div className="text-xs font-black uppercase tracking-wide text-theme-muted">Presence status</div>
                <PresenceIndicator value={presence} />
              </div>
              <StatusBadge value={presence} />
            </div>
            <div className="text-sm font-semibold text-theme-secondary">
              <span className="text-xs font-black uppercase text-theme-muted">Last active</span>
              <div className="mt-1 break-words">{lastActive}</div>
            </div>
          </aside>
        </div>
      </section>

      <section className="analytics-section">
        <SectionTitle title="Task summary" description="Assigned workload, current movement, and delivery state." />
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-5">
          {taskSummaryCards.map((card) => (
            <StatCard key={card.label} {...card} />
          ))}
        </div>
      </section>

      {!!visibleRoleWork.length && <section className="analytics-section mt-4">
        <SectionTitle title="Role work completion" description="Completion is credited when this employee finishes their own backend, frontend, or testing stage—not only when the full task reaches production." />
        <div className="grid gap-3 md:grid-cols-3">
          {visibleRoleWork.map((item) => <RoleMetric key={item.key} label={item.label} icon={item.icon} data={roleWork[item.key]} />)}
        </div>
      </section>}

      <section className="analytics-section mt-4">
        <SectionTitle title="Performance" description="Focused indicators for completion quality and productivity." />
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          {performanceCards.map((card) => (
            <MetricCard key={card.label} {...card} />
          ))}
        </div>
      </section>

      <div className="mt-4 grid gap-3 xl:grid-cols-3">
        <div className="panel p-4">
          <SimpleBarChart
            title="Weekly productivity"
            data={work.weekly || []}
            labelKey={(item) => String(item.week || "").slice(5, 10) || "Week"}
            valueKey="minutes"
          />
        </div>
        <div className="panel p-4">
          <SimpleBarChart
            title="Monthly productivity"
            data={work.monthly || []}
            labelKey={(item) => String(item.month || "").slice(0, 7) || "Month"}
            valueKey="minutes"
          />
        </div>
        <div className="panel p-4">
          <DonutChart title="Task completion trends" data={data?.charts?.by_status || []} labelKey="status" />
        </div>
      </div>

      <section className="panel mt-4 p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-black text-theme-primary">Current work</h2>
            <p className="mt-1 text-sm font-semibold text-theme-secondary">Active tasks with priority, progress, due date, and status.</p>
          </div>
          <span className="rounded-full bg-brand/10 px-3 py-1 text-xs font-black uppercase text-brand">{summary.active_tasks || 0} active</span>
        </div>
          <div className="mt-4 grid gap-3 xl:grid-cols-2">
            {(data?.current_active_tasks || []).map((task) => (
              <div key={task.id} className="surface-card rounded-lg border p-4">
                <div>
                  <div className="break-words font-bold text-theme-primary">{task.title}</div>
                  <div className="mt-1 text-xs font-semibold text-theme-secondary">Due {task.due_date || "-"} - Started {task.created_at ? new Date(task.created_at).toLocaleDateString() : "-"}</div>
                </div>
                <div className="mt-3 flex flex-wrap items-center gap-2">
                  <StatusBadge value={task.priority} />
                  <StatusBadge value={task.status} />
                  <span className="rounded-full bg-brand/10 px-2 py-1 text-xs font-black text-brand">{task.progress_percentage}% progress</span>
                </div>
                <div className="mt-3 h-2 overflow-hidden rounded-full bg-theme-soft">
                  <div className="h-full rounded-full bg-brand" style={{ width: `${task.progress_percentage || 0}%` }} />
                </div>
              </div>
            ))}
            {!data?.current_active_tasks?.length && <div className="rounded-md border border-dashed border-line p-4 text-sm text-theme-secondary">No active tasks right now.</div>}
          </div>
      </section>
    </DataState>
  );
}

function RoleMetric({ label, icon: Icon, data = {} }) {
  return (
    <article className="panel p-4">
      <div className="flex items-start justify-between gap-3">
        <div>
          <div className="text-sm font-black text-theme-primary">{label}</div>
          <div className="mt-2 text-3xl font-black text-theme-primary">{data.completion_cycles || 0}</div>
          <div className="mt-1 text-xs font-bold text-theme-secondary">completion cycles</div>
        </div>
        <span className="grid h-10 w-10 place-items-center rounded-lg bg-brand/10 text-brand"><Icon size={19} /></span>
      </div>
      <div className="mt-3 flex flex-wrap gap-2 text-xs font-black">
        <span className="rounded-full bg-emerald-50 px-2.5 py-1 text-emerald-700">{data.completed || 0}/{data.assigned || 0} tasks contributed</span>
        {!!data.reopen_cycles && <span className="rounded-full bg-amber-50 px-2.5 py-1 text-amber-700">{data.reopen_cycles} reopened</span>}
      </div>
    </article>
  );
}

function SectionTitle({ title, description }) {
  return (
    <div className="mb-3">
      <h2 className="text-base font-black text-theme-primary">{title}</h2>
      <p className="mt-1 text-sm font-semibold text-theme-secondary">{description}</p>
    </div>
  );
}

function EmployeeFact({ icon: Icon, label, value }) {
  return (
    <div className="surface-card min-w-0 rounded-md border p-2.5">
      <div className="flex items-center gap-2 text-xs font-black uppercase tracking-wide text-theme-muted">
        <Icon size={15} className="text-brand" />
        {label}
      </div>
      <div className="mt-1 min-w-0 break-words text-sm font-bold text-theme-primary">{value}</div>
    </div>
  );
}

function MetricCard({ icon: Icon, label, value, caption }) {
  return (
    <div className="panel flex flex-col justify-between p-4">
      <div className="flex items-start justify-between gap-4">
        <div>
          <div className="text-xs font-bold uppercase text-theme-muted">{label}</div>
          <div className="mt-2 text-3xl font-black text-theme-primary">{value}</div>
        </div>
        <div className="grid h-10 w-10 shrink-0 place-items-center rounded-md bg-brand/10 text-brand"><Icon size={20} /></div>
      </div>
      <p className="mt-2 text-sm font-semibold leading-5 text-theme-secondary">{caption}</p>
    </div>
  );
}

function PresenceIndicator({ value }) {
  const states = {
    ONLINE: { label: "Online", text: "text-emerald-700", dot: "bg-emerald-500" },
    AWAY: { label: "Away", text: "text-amber-700", dot: "bg-amber-500" },
    BUSY: { label: "Busy", text: "text-red-700", dot: "bg-red-500" },
    OFFLINE: { label: "Offline", text: "text-red-700", dot: "bg-red-500" },
  };
  const state = states[value] || states.OFFLINE;
  return (
    <div className={`mt-1 flex items-center gap-2 text-base font-black ${state.text}`}>
      <span className={`h-2.5 w-2.5 rounded-full ${state.dot}`} />
      {state.label}
    </div>
  );
}
