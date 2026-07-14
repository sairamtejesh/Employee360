import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, ArrowRight, CheckCircle2, ClipboardList, Clock3, Code2, Flame, Plus, ShieldCheck, TimerReset, Utensils } from "lucide-react";
import api from "../../api/client.js";
import EmptyState from "../../components/EmptyState.jsx";
import StatusBadge from "../../components/StatusBadge.jsx";
import StatCard from "../../components/StatCard.jsx";
import { getUser } from "../../utils/auth.js";

export default function EmployeeDashboard() {
  const [taskDashboard, setTaskDashboard] = useState({ summary: {}, priority_tasks: [] });
  const [today, setToday] = useState({ submitted: false, updates: [] });
  const [cafeteria, setCafeteria] = useState(null);
  const user = getUser();
  const canAccess = (screen) => !user?.permitted_screens?.length || user.permitted_screens.includes(screen);
  const canUseTasks = canAccess("tasks");
  const canUseWorkUpdates = canAccess("work_updates");
  const canUseCafeteria = canAccess("cafeteria");

  useEffect(() => {
    let active = true;
    if (canUseTasks) {
      api.get("/employee/tasks/", { params: { dashboard: "true" } })
        .then((res) => { if (active) setTaskDashboard(res.data || { summary: {}, priority_tasks: [] }); })
        .catch(() => {});
    } else {
      setTaskDashboard({ summary: {}, priority_tasks: [] });
    }
    if (canUseWorkUpdates) {
      api.get("/employee/work-updates/today/")
        .then((res) => { if (active) setToday(res.data || { submitted: false, updates: [] }); })
        .catch(() => {});
    } else {
      setToday({ submitted: false, updates: [] });
    }
    if (canUseCafeteria) {
      api.get("/employee/cafeteria/dashboard/")
        .then((res) => { if (active) setCafeteria(res.data || null); })
        .catch(() => {});
    } else {
      setCafeteria(null);
    }
    return () => { active = false; };
  }, [canUseCafeteria, canUseTasks, canUseWorkUpdates]);

  const summary = taskDashboard.summary || {};
  const priorityTasks = taskDashboard.priority_tasks || [];
  const roleWork = summary.role_work || {};
  const visibleRoleWork = [
    { key: "BACKEND", label: "Backend work", icon: Code2, tone: "violet" },
    { key: "FRONTEND", label: "Frontend work", icon: Code2, tone: "sky" },
    { key: "TESTER", label: "Testing reviews", icon: ShieldCheck, tone: "amber" },
  ].filter((item) => Number(roleWork[item.key]?.assigned || 0) > 0);

  return (
    <>
      <div className="mb-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        <StatCard label="Open Tasks" value={summary.open_tasks || 0} icon={ClipboardList} tone="brand" hint="Tasks needing action" />
        <StatCard label="Testing Verified" value={summary.testing_verified_tasks || summary.completed_tasks || 0} icon={CheckCircle2} tone="sky" hint="Verified by tester" />
        <StatCard label="High Priority" value={summary.high_priority_tasks || 0} icon={Flame} tone="accent" hint="High or urgent" />
        <StatCard label="Reopened" value={summary.reopened_tasks || summary.blocked_tasks || 0} icon={AlertTriangle} tone="notice" hint="Needs rework" />
        <StatCard label="Today Update" value={today.submitted ? "Done" : "Due"} icon={today.submitted ? CheckCircle2 : Clock3} tone={today.submitted ? "brand" : "violet"} hint={`${today.updates?.length || 0} updates today`} />
      </div>

      {!!visibleRoleWork.length && (
        <section className="panel mb-5 p-4">
          <div className="mb-3">
            <h2 className="font-black text-ink">My work progress</h2>
            <p className="mt-0.5 text-xs font-semibold text-slate-500">Role-based task contribution at a glance.</p>
          </div>
          <div className="grid gap-3 [grid-template-columns:repeat(auto-fit,minmax(240px,1fr))]">
            {visibleRoleWork.map((item) => <RoleWorkCard key={item.key} label={item.label} icon={item.icon} data={roleWork[item.key]} tone={item.tone} />)}
          </div>
        </section>
      )}

      <div className="employee-hero mb-5 overflow-hidden rounded-lg border border-white/80 p-5 shadow-sm md:p-6">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
          <div>
            <div className="text-xs font-bold uppercase text-brand">My day</div>
            <h1 className="mt-2 text-2xl font-black text-ink md:text-4xl">Welcome back, {user?.full_name || "team member"}</h1>
            <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-600">
              Your most important tasks, daily update status, and blockers are organized here so you can start with clarity.
            </p>
          </div>
          <div className="flex flex-col gap-2 sm:flex-row">
            {canUseWorkUpdates && <Link className="btn-primary" to="/employee/work-updates/create"><Plus size={16} /> Submit Update</Link>}
            {canUseTasks && <Link className="btn-secondary" to="/employee/tasks">View Tasks <ArrowRight size={16} /></Link>}
          </div>
        </div>
      </div>

      <div className="employee-dashboard-grid grid gap-5 xl:grid-cols-[minmax(0,1.35fr)_minmax(21rem,0.65fr)]">
        <div className="employee-priority-panel panel min-w-0 p-4 md:p-5">
          <div className="mb-4 flex items-center justify-between gap-3">
            <div>
              <h2 className="text-lg font-black text-ink">Priority work</h2>
              <p className="text-sm text-slate-500">Sorted by urgency and ready for action.</p>
            </div>
            {canUseTasks && <Link className="text-sm font-bold text-brand" to="/employee/tasks">View all</Link>}
          </div>
          {priorityTasks.length ? (
            <div className="grid gap-3">
              {priorityTasks.map((task) => (
                <Link key={task.id} to={`/employee/tasks?task=${task.id}`} className="employee-task-preview task-preview-row group">
                  <div className="min-w-0">
                    <div className="flex min-w-0 flex-wrap items-start gap-2">
                      <span className="employee-task-title font-bold text-ink group-hover:text-brand">{task.title}</span>
                      <StatusBadge value={task.priority} />
                    </div>
                    <div className="mt-1 flex flex-wrap gap-2 text-xs font-semibold text-slate-500">
                      <span>{task.project_name || "No project"}</span>
                      <span>{task.due_date ? `Due ${task.due_date}` : "No due date"}</span>
                    </div>
                  </div>
                  <div className="employee-task-status"><StatusBadge value={task.status} /></div>
                </Link>
              ))}
            </div>
          ) : (
            <EmptyState title="No open tasks" message="You are clear for now. Submit your daily update when your work is done." />
          )}
        </div>

        <div className="grid gap-5">
          <div className="panel p-4 md:p-5">
            <div className="mb-4 flex items-center gap-3">
              <div className="rounded-lg bg-violet-100 p-2.5 text-violet-700"><TimerReset size={20} /></div>
              <div>
                <h2 className="font-black text-ink">Overdue watch</h2>
                <p className="text-sm text-slate-500">Tasks past due date.</p>
              </div>
            </div>
            <div className="text-4xl font-black text-ink">{summary.overdue_tasks || 0}</div>
            <p className="mt-2 text-sm leading-6 text-slate-600">
              {summary.overdue_tasks ? "Open the task list and move these forward first." : "Nothing overdue. Nice and clean."}
            </p>
          </div>

          <div className="panel p-4 md:p-5">
            <div className="mb-4 flex items-center gap-3">
              <div className="rounded-lg bg-emerald-100 p-2.5 text-emerald-700"><Utensils size={20} /></div>
              <div>
                <h2 className="font-black text-ink">Today&apos;s booking</h2>
                <p className="text-sm text-slate-500">Upcoming reservation</p>
              </div>
            </div>
            {cafeteria ? (
              <>
                <div className="text-xl font-black text-ink">{cafeteria.table?.table_name}</div>
                <div className="mt-2 text-sm font-semibold text-slate-600">
                  {String(cafeteria.start_time).slice(0, 5)} - {String(cafeteria.end_time).slice(0, 5)} · {cafeteria.participants?.length + 1 || cafeteria.seats_reserved} participants
                </div>
                {canUseCafeteria && <Link className="btn-secondary mt-4" to="/employee/cafeteria">Open cafeteria <ArrowRight size={16} /></Link>}
              </>
            ) : (
              <>
                <p className="text-sm leading-6 text-slate-600">No lunch table reserved for today.</p>
                {canUseCafeteria && <Link className="btn-secondary mt-4" to="/employee/cafeteria">Book a table <ArrowRight size={16} /></Link>}
              </>
            )}
          </div>

          <div className="panel p-4 md:p-5">
            <h2 className="font-black text-ink">Daily update</h2>
            <p className="mt-2 text-sm leading-6 text-slate-600">
              {today.submitted ? "Your update is submitted for today." : "Submit today's work update before you sign off."}
            </p>
            {canUseWorkUpdates && (
              <Link className="btn-secondary mt-4" to="/employee/work-updates/create">
                {today.submitted ? "Add another update" : "Submit update"} <ArrowRight size={16} />
              </Link>
            )}
          </div>
        </div>
      </div>
    </>
  );
}

function RoleWorkCard({ label, icon: Icon, data = {}, tone }) {
  const tones = {
    violet: "bg-violet-100 text-violet-700",
    sky: "bg-sky-100 text-sky-700",
    amber: "bg-amber-100 text-amber-700",
  };
  return (
    <div className="flex items-center gap-3 rounded-lg border border-line bg-slate-50/80 p-3.5">
      <span className={`grid h-11 w-11 shrink-0 place-items-center rounded-lg ${tones[tone]}`}><Icon size={20} /></span>
      <div className="min-w-0 flex-1">
        <div className="flex items-baseline justify-between gap-2"><div className="text-sm font-black text-ink">{label}</div><div className="text-2xl font-black text-ink">{data.completion_cycles || 0}</div></div>
        <div className="mt-1 text-xs font-semibold text-slate-500">Completions · {data.completed || 0} of {data.assigned || 0} tasks contributed</div>
      </div>
      {!!data.reopen_cycles && <span className="rounded-full bg-amber-50 px-2 py-1 text-xs font-black text-amber-700">{data.reopen_cycles} reopened</span>}
    </div>
  );
}
