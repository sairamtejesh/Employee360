import { useEffect, useMemo, useState } from "react";
import { Clock3, Download, FileBarChart2, RefreshCw, ShieldAlert, Target } from "lucide-react";
import api from "../../api/client.js";
import { getList } from "../../api/response.js";
import DataState from "../../components/DataState.jsx";
import DonutChart from "../../components/DonutChart.jsx";
import EmptyState from "../../components/EmptyState.jsx";
import PageHeader from "../../components/PageHeader.jsx";
import SimpleBarChart from "../../components/SimpleBarChart.jsx";
import StatCard from "../../components/StatCard.jsx";
import StatusBadge from "../../components/StatusBadge.jsx";

const toInputDate = (date) => date.toISOString().slice(0, 10);
const today = new Date();
const start = new Date();
start.setDate(today.getDate() - 29);

const initialFilters = {
  start_date: toInputDate(start),
  end_date: toInputDate(today),
  project: "",
  department: "",
  employee: "",
  status: "",
  priority: ""
};

const cleanParams = (filters) =>
  Object.fromEntries(Object.entries(filters).filter(([, value]) => value !== ""));

export default function Reports() {
  const [filters, setFilters] = useState(initialFilters);
  const [employees, setEmployees] = useState([]);
  const [projects, setProjects] = useState([]);
  const [daily, setDaily] = useState({});
  const [monthly, setMonthly] = useState({});
  const [performance, setPerformance] = useState({ summary: {}, employees: [], daily_submissions: [], department_workload: [] });
  const [taskAnalytics, setTaskAnalytics] = useState({ summary: {}, by_status: [], by_priority: [], workload_by_employee: [] });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const designations = useMemo(
    () => [...new Set(employees.map((employee) => employee.designation || employee.department).filter(Boolean))],
    [employees]
  );

  const loadReports = async () => {
    setLoading(true);
    setError("");
    try {
      const params = cleanParams(filters);
      const monthDate = new Date(filters.end_date || toInputDate(today));
      const [dailyRes, monthlyRes, performanceRes, tasksRes] = await Promise.all([
        api.get("/admin/reports/daily/", { params: { date: filters.end_date || toInputDate(today) } }),
        api.get("/admin/reports/monthly/", { params: { year: monthDate.getFullYear(), month: monthDate.getMonth() + 1 } }),
        api.get("/admin/reports/performance/", { params }),
        api.get("/admin/reports/tasks/", { params })
      ]);
      setDaily(dailyRes.data);
      setMonthly(monthlyRes.data);
      setPerformance(performanceRes.data);
      setTaskAnalytics(tasksRes.data);
    } catch (err) {
      setError(err.message || "Could not load reports.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    api.get("/admin/employees/", { params: { active: "true", page_size: 200 } }).then((res) => setEmployees(getList(res)));
    api.get("/admin/projects/", { params: { page_size: 200 } }).then((res) => setProjects(getList(res)));
    loadReports();
  }, []);

  const exportCsv = () => {
    const rows = performance.employees || [];
    const header = ["C-Code", "Employee", "Designation", "Updates", "Submitted Days", "Minutes", "Tasks", "Completed", "Blocked", "Submission %", "Completion %", "Score"];
    const body = rows.map((row) => [
      row.c_code,
      row.full_name,
      row.designation || row.department,
      row.updates_count,
      row.submitted_days,
      row.time_spent_minutes,
      row.total_tasks,
      row.completed_tasks,
      row.blocked_tasks,
      row.submission_rate,
      row.completion_rate,
      row.performance_score
    ]);
    const csv = [header, ...body].map((line) => line.map((cell) => `"${String(cell ?? "").replaceAll('"', '""')}"`).join(",")).join("\n");
    const url = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = "employee-performance.csv";
    link.click();
    URL.revokeObjectURL(url);
  };

  return (
    <>
      <PageHeader
        eyebrow="Insights"
        title="Performance Analytics"
        description="Compare employee submissions, work time, task completion, blockers, and designation workload with admin-ready charts."
        actions={
          <>
            <button className="btn-secondary" onClick={loadReports}><RefreshCw size={16} /> Refresh</button>
            <button className="btn-primary" onClick={exportCsv}><Download size={16} /> Export CSV</button>
          </>
        }
      />

      <div className="panel mb-5 p-3 sm:p-4">
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-7">
        <label className="text-sm font-semibold text-slate-600">
          Start date
          <input className="field mt-1" type="date" value={filters.start_date} onChange={(e) => setFilters({ ...filters, start_date: e.target.value })} />
        </label>
        <label className="text-sm font-semibold text-slate-600">
          End date
          <input className="field mt-1" type="date" value={filters.end_date} onChange={(e) => setFilters({ ...filters, end_date: e.target.value })} />
        </label>
        <label className="text-sm font-semibold text-slate-600">
          Project
          <select className="field mt-1" value={filters.project} onChange={(e) => setFilters({ ...filters, project: e.target.value })}>
            <option value="">All projects</option>
            {projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}
          </select>
        </label>
        <label className="text-sm font-semibold text-slate-600">
          Designation
          <select className="field mt-1" value={filters.department} onChange={(e) => setFilters({ ...filters, department: e.target.value, employee: "" })}>
            <option value="">All designations</option>
            {designations.map((designation) => <option key={designation} value={designation}>{designation}</option>)}
          </select>
        </label>
        <label className="text-sm font-semibold text-slate-600">
          Employee
          <select className="field mt-1" value={filters.employee} onChange={(e) => setFilters({ ...filters, employee: e.target.value })}>
            <option value="">All employees</option>
            {employees
              .filter((employee) => !filters.department || employee.department === filters.department || employee.designation === filters.department)
              .map((employee) => <option key={employee.id} value={employee.id}>{employee.full_name}</option>)}
          </select>
        </label>
        <label className="text-sm font-semibold text-slate-600">
          Task status
          <select className="field mt-1" value={filters.status} onChange={(e) => setFilters({ ...filters, status: e.target.value })}>
            <option value="">All statuses</option><option>PENDING</option><option>IN_PROGRESS</option><option>PUSHED_TO_TESTING</option><option>REOPENED</option><option>TESTING_VERIFIED</option><option>PRODUCTION_REQUESTED</option><option>PRODUCTION</option>
          </select>
        </label>
        <label className="text-sm font-semibold text-slate-600">
          Priority
          <select className="field mt-1" value={filters.priority} onChange={(e) => setFilters({ ...filters, priority: e.target.value })}>
            <option value="">All priorities</option><option>LOW</option><option>MEDIUM</option><option>HIGH</option><option>URGENT</option>
          </select>
        </label>
        </div>
        <div className="mt-3 flex flex-col gap-2 sm:flex-row sm:flex-wrap">
          <button className="btn-primary sm:!w-auto" onClick={loadReports}>Apply Filters</button>
          <button className="btn-secondary sm:!w-auto" onClick={() => setFilters(initialFilters)}>Reset</button>
        </div>
      </div>

      <DataState loading={loading} error={error}>
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
          <StatCard label="Average Score" value={`${performance.summary?.average_score || 0}%`} icon={Target} />
          <StatCard label="Total Work Minutes" value={performance.summary?.total_time_spent_minutes || daily.total_time_spent_minutes || 0} icon={Clock3} tone="notice" />
          <StatCard label="Completed Tasks" value={taskAnalytics.summary?.completed_tasks || monthly.completed_tasks || 0} icon={FileBarChart2} tone="brand" />
          <StatCard label="Reopened Tasks" value={taskAnalytics.summary?.blocked_tasks || 0} icon={ShieldAlert} tone="accent" />
        </div>

        <div className="mt-5 grid gap-4 xl:grid-cols-2">
          <div className="panel min-h-72 p-4 sm:p-5">
            <SimpleBarChart
              title="Daily submissions"
              data={performance.daily_submissions || []}
              labelKey={(item) => item.work_date}
              valueKey="updates"
            />
          </div>
          <div className="panel min-h-72 p-4 sm:p-5">
            <DonutChart title="Task status split" data={taskAnalytics.by_status || []} labelKey="status" />
          </div>
          <div className="panel min-h-72 p-4 sm:p-5">
            <SimpleBarChart
              title="Designation workload"
              data={performance.department_workload || []}
              labelKey={(item) => item.employee__department || "Unassigned"}
              valueKey="minutes"
              formatter={(value) => `${value} min`}
            />
          </div>
          <div className="panel min-h-72 p-4 sm:p-5">
            <DonutChart title="Priority split" data={taskAnalytics.by_priority || []} labelKey="priority" />
          </div>
        </div>

        <div className="mt-5 panel overflow-hidden">
          <div className="border-b border-line p-4 sm:p-5">
            <h2 className="font-bold">Employee performance ranking</h2>
            <p className="mt-1 text-sm text-slate-500">Score combines update consistency, task completion, and blockers for the selected period.</p>
          </div>
          {(performance.employees || []).length ? (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="table-head">
                  <tr>
                    <th className="p-3">Employee</th><th>Designation</th><th>Updates</th><th>Time</th><th>Tasks</th><th>Status</th><th>Score</th>
                  </tr>
                </thead>
                <tbody>
                  {performance.employees.slice(0, 500).map((employee) => (
                    <tr key={employee.employee_id} className="table-row">
                      <td className="p-3">
                        <div className="font-semibold">{employee.full_name}</div>
                        <div className="text-xs text-slate-500">{employee.c_code} - {employee.designation}</div>
                      </td>
                      <td>{employee.designation || employee.department}</td>
                      <td>{employee.updates_count} / {employee.submitted_days} days</td>
                      <td>{employee.time_spent_minutes} min</td>
                      <td>{employee.completed_tasks}/{employee.total_tasks} completed</td>
                      <td><StatusBadge value={employee.blocked_tasks ? "REOPENED" : "ACTIVE"} /></td>
                      <td className="min-w-44">
                        <div className="mb-1 flex justify-between text-xs font-bold text-slate-500">
                          <span>{employee.performance_score}%</span>
                          <span>{employee.completion_rate}% tasks</span>
                        </div>
                        <div className="h-2 rounded-full bg-slate-100">
                          <div className="h-full rounded-full bg-brand" style={{ width: `${employee.performance_score}%` }} />
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyState title="No performance records" message="No employee activity matches the selected filters." />
          )}
          {(performance.employees || []).length > 500 && (
            <div className="border-t border-line bg-amber-50 px-4 py-3 text-sm font-semibold text-amber-800">
              Showing first 500 rows. Export CSV for the full report.
            </div>
          )}
        </div>

        <div className="mt-5 panel p-4 sm:p-5">
          <SimpleBarChart
            title="Top employee task workload"
            data={taskAnalytics.workload_by_employee || []}
            labelKey={(item) => item.employee__user__full_name}
            valueKey="total"
          />
        </div>
      </DataState>
    </>
  );
}
