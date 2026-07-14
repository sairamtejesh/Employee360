import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, BellRing, CheckCircle2, ChevronDown, Loader2, Search, X } from "lucide-react";
import { useLocation, useNavigate, useParams } from "react-router-dom";
import api from "../../api/client.js";
import { getList } from "../../api/response.js";
import { useSweetAlert } from "../../components/SweetAlertProvider.jsx";
import MarkdownEditor from "../../components/MarkdownEditor.jsx";
import PageHeader from "../../components/PageHeader.jsx";
import { getUser } from "../../utils/auth.js";

const TASK_TYPE_OPTIONS = ["New Implementation", "Existing Changes", "Bug", "Enhancement", "Documentation", "Testing", "Support"];
const TASK_LABEL_OPTIONS = [
  { value: "FRONTEND", label: "Frontend" },
  { value: "BACKEND", label: "Backend" },
  { value: "MOBILE_APP", label: "Mobile App" },
];
const CUSTOM_TASK_TYPE = "__CUSTOM__";
const emptyTask = { employee: "", tester: "", testers: [], backend_developers: [], frontend_developers: [], project: "", team: "", title: "", task_type: "New Implementation", task_label: "BACKEND", task_labels: ["BACKEND"], description: "", priority: "MEDIUM", status: "PENDING", due_date: "" };
const TASK_STATUS_OPTIONS = ["PENDING", "IN_PROGRESS", "PUSHED_TO_TESTING", "FRONTEND_PENDING", "FRONTEND_IN_PROGRESS", "BACKEND_REOPENED", "FRONTEND_REOPENED", "TESTING_VERIFIED", "PRODUCTION_REQUESTED", "PRODUCTION"];
const TESTER_ROLES = new Set(["TESTER", "QA_LEAD"]);
const TESTER_TEXT = /(tester|testing|qa|quality)/i;

function isTesterEmployee(employee, teams) {
  if (!employee) return false;
  if (TESTER_TEXT.test(`${employee.designation || ""} ${employee.department || ""}`)) return true;
  return teams.some((team) => {
    const isTestingTeam = team.team_type === "TESTING";
    if (isTestingTeam && String(team.lead) === String(employee.id)) return true;
    return (team.memberships || []).some((membership) => (
      String(membership.employee) === String(employee.id)
      && (TESTER_ROLES.has(membership.role_type) || isTestingTeam)
    ));
  });
}

function MultiEmployeeDropdown({ label, hint, options, value, onChange, disabled, emptyText }) {
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");
  const selected = options.filter((employee) => (value || []).map(String).includes(String(employee.id)));
  const filtered = options.filter((employee) => {
    const haystack = `${employee.full_name || ""} ${employee.c_code || ""} ${employee.team || ""} ${employee.designation || ""}`.toLowerCase();
    return haystack.includes(search.trim().toLowerCase());
  });

  function toggleEmployee(id) {
    const normalized = String(id);
    const current = (value || []).map(String);
    onChange(current.includes(normalized) ? current.filter((item) => item !== normalized) : [...current, normalized]);
  }

  return (
    <div className="relative grid gap-2 text-sm font-semibold text-slate-700">
      <div className="flex min-h-5 items-center justify-between gap-2">
        <span>{label}</span>
        {hint && <span className="text-xs font-bold text-slate-400">{hint}</span>}
      </div>
      <button
        type="button"
        className={`field flex min-h-12 items-center justify-between gap-3 text-left ${disabled ? "cursor-not-allowed opacity-70" : ""}`}
        onClick={() => !disabled && setOpen((current) => !current)}
        disabled={disabled}
      >
        <span className="flex min-w-0 flex-1 flex-wrap gap-1.5">
          {selected.length ? selected.slice(0, 2).map((employee) => (
            <span key={employee.id} className="max-w-full truncate rounded-md bg-brand/10 px-2 py-1 text-xs font-black text-brand">
              {employee.full_name}
            </span>
          )) : (
            <span className="text-slate-400">{disabled ? "Select project first" : "Select employees"}</span>
          )}
          {selected.length > 2 && <span className="rounded-md bg-slate-100 px-2 py-1 text-xs font-black text-slate-600">+{selected.length - 2}</span>}
        </span>
        <ChevronDown size={17} className={`shrink-0 text-slate-400 transition ${open ? "rotate-180" : ""}`} />
      </button>
      {open && (
        <div className="absolute left-0 right-0 top-full z-30 mt-2 overflow-hidden rounded-lg border border-line bg-white shadow-xl">
          <div className="flex items-center gap-2 border-b border-line px-3 py-2">
            <Search size={16} className="text-slate-400" />
            <input
              className="min-w-0 flex-1 bg-transparent text-sm outline-none"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search employee"
            />
            {!!selected.length && (
              <button type="button" className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-ink" onClick={() => onChange([])} title="Clear selected">
                <X size={15} />
              </button>
            )}
          </div>
          <div className="max-h-64 overflow-y-auto p-2">
            {filtered.length ? filtered.map((employee) => {
              const checked = (value || []).map(String).includes(String(employee.id));
              return (
                <label key={employee.id} className={`flex cursor-pointer items-center gap-3 rounded-md px-3 py-2 text-sm transition ${checked ? "bg-emerald-50 text-ink" : "hover:bg-slate-50"}`}>
                  <input
                    type="checkbox"
                    className="h-4 w-4 rounded border-slate-300 text-brand focus:ring-brand"
                    checked={checked}
                    onChange={() => toggleEmployee(employee.id)}
                  />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate font-black">{employee.full_name}</span>
                    <span className="block truncate text-xs font-semibold text-slate-500">{employee.c_code} - {employee.team || employee.designation || "Employee"}</span>
                  </span>
                </label>
              );
            }) : (
              <div className="px-3 py-6 text-center text-sm font-semibold text-slate-500">{emptyText || "No employees found"}</div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

function MultiTaskLabelInput({ value, onChange }) {
  const [customLabel, setCustomLabel] = useState("");
  const labels = value || [];

  function toggle(label) {
    onChange(labels.includes(label) ? labels.filter((item) => item !== label) : [...labels, label]);
  }

  function addCustom() {
    const next = customLabel.trim().replace(/\s+/g, " ");
    if (!next || labels.some((item) => item.toLowerCase() === next.toLowerCase())) return;
    onChange([...labels, next]);
    setCustomLabel("");
  }

  return (
    <div className="grid gap-2 text-sm font-semibold text-slate-700">
      <span>Task labels <small className="ml-1 font-bold text-slate-400">Multiple and custom</small></span>
      <div className="rounded-md border border-line bg-white p-3">
        <div className="flex flex-wrap gap-2">
          {TASK_LABEL_OPTIONS.map((option) => (
            <label key={option.value} className={`cursor-pointer rounded-md border px-3 py-2 text-xs font-black ${labels.includes(option.value) ? "border-brand bg-brand/10 text-brand" : "border-line text-slate-500"}`}>
              <input className="sr-only" type="checkbox" checked={labels.includes(option.value)} onChange={() => toggle(option.value)} />
              {option.label}
            </label>
          ))}
          {labels.filter((label) => !TASK_LABEL_OPTIONS.some((option) => option.value === label)).map((label) => (
            <button key={label} type="button" className="rounded-md border border-violet-200 bg-violet-50 px-3 py-2 text-xs font-black text-violet-700" onClick={() => toggle(label)} title="Remove custom label">
              {label} ×
            </button>
          ))}
        </div>
        <div className="mt-3 flex gap-2">
          <input className="field" value={customLabel} maxLength={40} placeholder="Add custom label" onChange={(event) => setCustomLabel(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter") { event.preventDefault(); addCustom(); } }} />
          <button type="button" className="btn-secondary !w-auto" onClick={addCustom}>Add</button>
        </div>
      </div>
    </div>
  );
}

export default function TaskForm() {
  const navigate = useNavigate();
  const location = useLocation();
  const { id } = useParams();
  const alert = useSweetAlert();
  const isBacklogRoute = location.pathname.includes("/backlog");
  const currentUser = getUser();
  const isEmployeeRoute = location.pathname.startsWith("/employee/");
  const [employees, setEmployees] = useState([]);
  const [projects, setProjects] = useState([]);
  const [teams, setTeams] = useState([]);
  const [form, setForm] = useState(emptyTask);
  const [customTaskType, setCustomTaskType] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    const employeeData = isEmployeeRoute
      ? Promise.resolve({ data: [] })
      : api.get("/admin/employees/", { params: { active: "true", page_size: 200 } });
    const projectData = isEmployeeRoute
      ? api.get("/employee/task-projects/", { params: { page_size: 200 } })
      : api.get("/admin/projects/", { params: { page_size: 200 } });
    const teamData = isEmployeeRoute
      ? Promise.resolve({ data: [] })
      : api.get("/admin/teams/", { params: { page_size: 200 } });
    const taskData = id
      ? api.get(isEmployeeRoute ? `/employee/tasks/${id}/` : `/admin/tasks/${id}/`)
      : Promise.resolve(null);
    Promise.all([employeeData, projectData, teamData, taskData]).then(([employeeRes, projectRes, teamRes, taskRes]) => {
      setEmployees(getList(employeeRes));
      setProjects(getList(projectRes));
      setTeams(getList(teamRes));
      if (taskRes?.data) {
        const task = taskRes.data;
        setForm({
          employee: task.employee || "",
          tester: task.tester || "",
          testers: (task.testers || (task.tester ? [task.tester] : [])).map(String),
          backend_developers: (task.backend_developers || [task.employee]).map(String),
          frontend_developers: (task.frontend_developers || []).map(String),
          project: task.project || "",
          team: task.team || "",
          title: task.title || "",
          task_type: TASK_TYPE_OPTIONS.includes(task.task_type) ? task.task_type : CUSTOM_TASK_TYPE,
          task_label: task.task_label || "FRONTEND",
          task_labels: task.task_labels?.length ? task.task_labels : [task.task_label || "BACKEND"],
          task_bucket: task.task_bucket || (isBacklogRoute ? "BACKLOG" : "NORMAL"),
          description: task.description || "",
          priority: task.priority || "MEDIUM",
          status: task.status || "PENDING",
          due_date: task.due_date || "",
        });
        if (task.task_type && !TASK_TYPE_OPTIONS.includes(task.task_type)) {
          setCustomTaskType(task.task_type);
        }
      }
    });
  }, [id, isBacklogRoute, isEmployeeRoute]);

  useEffect(() => {
    if (!isEmployeeRoute) return;
    if (!form.project) {
      setEmployees([]);
      setTeams([]);
      return;
    }
    Promise.all([
      api.get(`/employee/task-projects/${form.project}/members/`, { params: { page_size: 200 } }),
      api.get(`/employee/task-projects/${form.project}/teams/`, { params: { page_size: 200 } }),
    ]).then(([memberRes, teamRes]) => {
      setEmployees(getList(memberRes));
      setTeams(getList(teamRes));
    }).catch(() => {
      setEmployees([]);
      setTeams([]);
    });
  }, [form.project, isEmployeeRoute]);

  const selectedProject = projects.find((project) => String(project.id) === String(form.project));
  const selectedTeam = teams.find((team) => String(team.id) === String(form.team));
  const baseEmployees = useMemo(() => {
    if (isEmployeeRoute) return employees;
    const allowedDepartments = currentUser?.role === "SUB_ADMIN" ? currentUser.team_access || [] : [];
    if (!allowedDepartments.length) return employees;
    const allowed = new Set(allowedDepartments.map((item) => String(item).toLowerCase()));
    return employees.filter((employee) => allowed.has(String(employee.department || "").toLowerCase()));
  }, [currentUser?.role, currentUser?.team_access, employees, isEmployeeRoute]);
  const selectableEmployees = useMemo(() => {
    const allowedIds = new Set();
    const addTeamEmployees = (team) => {
      if (!team) return;
      if (team.lead) allowedIds.add(String(team.lead));
      (team.memberships || []).forEach((membership) => {
        if (membership.employee) allowedIds.add(String(membership.employee));
      });
    };
    if (selectedTeam) {
      addTeamEmployees(selectedTeam);
    } else if (selectedProject) {
      teams.filter((team) => String(team.project) === String(selectedProject.id)).forEach(addTeamEmployees);
    }
    if (!allowedIds.size) return baseEmployees;
    return baseEmployees.filter((employee) => allowedIds.has(String(employee.id)));
  }, [baseEmployees, selectedProject, selectedTeam, teams, isEmployeeRoute]);
  const visibleTeams = useMemo(() => {
    const allowedEmployeeIds = new Set(baseEmployees.map((employee) => String(employee.id)));
    return teams
      .filter((team) => !form.project || String(team.project) === String(form.project))
      .filter((team) => {
        if (isEmployeeRoute) return true;
        if (currentUser?.role !== "SUB_ADMIN" || !allowedEmployeeIds.size) return true;
        const memberIds = [team.lead, ...(team.memberships || []).map((membership) => membership.employee)]
          .filter(Boolean)
          .map(String);
        return !memberIds.length || memberIds.some((employeeId) => allowedEmployeeIds.has(employeeId));
      });
  }, [baseEmployees, currentUser?.role, form.project, isEmployeeRoute, teams]);
  useEffect(() => {
    if (form.employee && !selectableEmployees.some((employee) => String(employee.id) === String(form.employee))) {
      setForm((current) => ({ ...current, employee: "" }));
    }
  }, [form.employee, selectableEmployees]);
  const selectableFrontendDevelopers = useMemo(() => {
    const developerId = String(form.employee || "");
    return selectableEmployees.filter((employee) => !developerId || String(employee.id) !== developerId);
  }, [form.employee, selectableEmployees]);
  const selectableTesters = useMemo(() => {
    const developerId = String(form.employee || "");
    const projectTeamIds = new Set();
    if (selectedProject) {
      teams.filter((team) => String(team.project) === String(selectedProject.id)).forEach((team) => {
        if (team.lead) projectTeamIds.add(String(team.lead));
        (team.memberships || []).forEach((membership) => {
          if (membership.employee) projectTeamIds.add(String(membership.employee));
        });
      });
    }
    return baseEmployees.filter((employee) => {
      if (developerId && String(employee.id) === developerId) return false;
      if (!isTesterEmployee(employee, teams)) return false;
      if (projectTeamIds.size) return projectTeamIds.has(String(employee.id));
      return true;
    });
  }, [baseEmployees, form.employee, selectedProject, teams]);
  useEffect(() => {
    if ((form.backend_developers || []).some((developerId) => !selectableEmployees.some((employee) => String(employee.id) === String(developerId)))) {
      setForm((current) => ({
        ...current,
        backend_developers: (current.backend_developers || []).filter((developerId) => selectableEmployees.some((employee) => String(employee.id) === String(developerId))),
      }));
    }
  }, [form.backend_developers, selectableEmployees]);
  useEffect(() => {
    if ((form.testers || []).some((testerId) => !selectableTesters.some((employee) => String(employee.id) === String(testerId)))) {
      setForm((current) => {
        const testers = (current.testers || []).filter((testerId) => selectableTesters.some((employee) => String(employee.id) === String(testerId)));
        return { ...current, testers, tester: testers[0] || "" };
      });
    }
  }, [form.testers, selectableTesters]);
  useEffect(() => {
    if ((form.frontend_developers || []).some((developerId) => !selectableFrontendDevelopers.some((employee) => String(employee.id) === String(developerId)))) {
      setForm((current) => ({
        ...current,
        frontend_developers: (current.frontend_developers || []).filter((developerId) => selectableFrontendDevelopers.some((employee) => String(employee.id) === String(developerId))),
      }));
    }
  }, [form.frontend_developers, selectableFrontendDevelopers]);
  const isUrgent = form.priority === "HIGH" || form.priority === "URGENT";
  const employeeStartingStatuses = ["PENDING", "IN_PROGRESS"];
  const statusOptions = isEmployeeRoute
    ? (id && !employeeStartingStatuses.includes(form.status) ? [form.status] : employeeStartingStatuses)
    : TASK_STATUS_OPTIONS;
  const statusLocked = Boolean(isEmployeeRoute && id && !employeeStartingStatuses.includes(form.status));

  async function submit(e) {
    e.preventDefault();
    setError("");
    setSaving(true);
    try {
      const taskType = form.task_type === CUSTOM_TASK_TYPE ? customTaskType.trim() : form.task_type;
      const taskBucket = id ? form.task_bucket || (isBacklogRoute ? "BACKLOG" : "NORMAL") : (isBacklogRoute ? "BACKLOG" : "NORMAL");
      const payload = {
        ...form,
        task_type: taskType,
        task_bucket: taskBucket,
        project: form.project || null,
        team: form.team || null,
        tester: (form.testers || [])[0] || form.tester || null,
        testers: form.testers || [],
        backend_developers: Array.from(new Set([form.employee, ...(form.backend_developers || [])].filter(Boolean))),
        frontend_developers: form.frontend_developers || [],
        task_labels: form.task_labels || [],
        due_date: form.due_date || null,
      };
      let res;
      if (id) res = await api.put(isEmployeeRoute ? `/employee/tasks/created/${id}/` : `/admin/tasks/${id}/`, payload);
      else res = await api.post(isEmployeeRoute ? "/employee/tasks/" : "/admin/tasks/", payload);
      await alert.success(
        id ? "Task updated" : isBacklogRoute ? "Backlog task created" : "Task created",
        isBacklogRoute ? "This task is saved in backlog and will not appear for the employee until you send it." : isUrgent ? "The employee alert has been sent with notification sound enabled." : "The task was saved successfully."
      );
      navigate(isEmployeeRoute ? "/employee/tasks?view=created" : taskBucket === "BACKLOG" ? "/admin/tasks/backlog" : "/admin/tasks");
    } catch (err) {
      const message = err?.message || "Could not save the task. Please check the details and try again.";
      setError(message);
      alert.error("Task not saved", message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <PageHeader
        eyebrow={isEmployeeRoute ? "Project task" : isBacklogRoute ? "Task backlog" : "Operations"}
        title={id ? "Edit Task" : isBacklogRoute ? "Create Backlog Task" : "Assign Task"}
        description={isEmployeeRoute ? "Create a project task using the same workflow and validation as the admin task form." : isBacklogRoute ? "Plan future implementation work without sending it to the employee bucket yet." : "Create a clear assignment with priority, due date, and automatic employee alerts."}
      />
      <div className="w-full">
        <form onSubmit={submit} className="panel p-5 lg:p-6">
          <div className="mb-5 rounded-md border border-brand/20 bg-brand/5 p-4">
            <div className="flex items-start gap-3">
              <div className="rounded-md bg-white p-2 text-brand shadow-sm"><BellRing size={18} /></div>
              <div>
                <h2 className="font-bold text-ink">{isBacklogRoute ? "Backlog tasks stay internal" : "Employee alert is automatic"}</h2>
                <p className="mt-1 text-sm leading-6 text-slate-600">
                  {isBacklogRoute
                    ? "Create future work here first. The assigned employee will not see it until you send it from Backlog."
                    : "Once this task is created, the assigned employee receives an in-app notification. If Chrome alerts are enabled on their device, they also get a browser notification."}
                </p>
              </div>
            </div>
          </div>

          {error && (
            <div className="mb-4 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm font-semibold text-accent">
              {error}
            </div>
          )}

          <div className="grid gap-4">
            <div className="grid gap-4 md:grid-cols-2">
              <label className="grid gap-2 text-sm font-semibold text-slate-700">
                Project
                <select className="field" value={form.project} onChange={(e) => setForm({ ...form, project: e.target.value, team: "", employee: "", tester: "", testers: [], backend_developers: [], frontend_developers: [] })} required>
                  <option value="">Select project</option>
                  {projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}
                </select>
              </label>
              <label className="grid gap-2 text-sm font-semibold text-slate-700">
                Team
                <select className="field" value={form.team} onChange={(e) => setForm({ ...form, team: e.target.value, employee: "", tester: "", testers: [], backend_developers: [], frontend_developers: [] })} disabled={!form.project}>
                  <option value="">{form.project ? "Select team" : "Select project first"}</option>
                  {visibleTeams.map((team) => <option key={team.id} value={team.id}>{team.name} ({team.team_type})</option>)}
                </select>
              </label>
            </div>
            <div className="grid gap-4 lg:grid-cols-4">
              <label className="grid gap-2 text-sm font-semibold text-slate-700">
                Backend lead
                <select className="field" value={form.employee} onChange={(e) => setForm({ ...form, employee: e.target.value, testers: (form.testers || []).filter((id) => id !== e.target.value), frontend_developers: (form.frontend_developers || []).filter((id) => id !== e.target.value) })} required disabled={!form.project}>
                  <option value="">{form.project ? "Select employee" : "Select project first"}</option>
                  {selectableEmployees.map((e) => <option key={e.id} value={e.id}>{e.full_name} ({e.c_code}) - {e.team}</option>)}
                  {form.project && !selectableEmployees.length && <option value="" disabled>No employees available for this team/project</option>}
                </select>
              </label>
              <MultiEmployeeDropdown
                label="Backend Developers"
                hint="Multiple"
                options={selectableEmployees}
                value={form.backend_developers || []}
                onChange={(backend_developers) => setForm({ ...form, backend_developers })}
                disabled={!form.project}
                emptyText={form.project ? "No backend developers available" : "Select project first"}
              />
              <MultiEmployeeDropdown
                label="Testers"
                hint="Optional, multiple"
                options={selectableTesters}
                value={form.testers || []}
                onChange={(testers) => setForm({ ...form, testers, tester: testers[0] || "" })}
                disabled={!form.project}
                emptyText={form.project ? "No testers available for this project" : "Select project first"}
              />
              <MultiEmployeeDropdown
                label="Frontend Developers"
                hint="Optional, multiple"
                options={selectableFrontendDevelopers}
                value={form.frontend_developers || []}
                onChange={(frontend_developers) => setForm({ ...form, frontend_developers })}
                disabled={!form.project}
                emptyText={form.project ? "No frontend developers available for this project" : "Select project first"}
              />
            </div>
            <label className="grid gap-2 text-sm font-semibold text-slate-700">
              Task title
              <input className="field" placeholder="Example: Finish client status report" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} required />
            </label>
            <div className="grid gap-4 md:grid-cols-2">
              <MultiTaskLabelInput value={form.task_labels || []} onChange={(task_labels) => setForm({ ...form, task_labels })} />
              <label className="grid gap-2 text-sm font-semibold text-slate-700">
                Type of task
                <select className="field" value={form.task_type} onChange={(e) => setForm({ ...form, task_type: e.target.value })} required>
                  {TASK_TYPE_OPTIONS.map((type) => <option key={type} value={type}>{type}</option>)}
                  <option value={CUSTOM_TASK_TYPE}>Other / Manual</option>
                </select>
              </label>
              {form.task_type === CUSTOM_TASK_TYPE && (
                <label className="grid gap-2 text-sm font-semibold text-slate-700">
                  Custom task type
                  <input className="field" placeholder="Example: API Refactor" value={customTaskType} onChange={(e) => setCustomTaskType(e.target.value)} required maxLength={80} />
                </label>
              )}
            </div>
            <label className="grid gap-2 text-sm font-semibold text-slate-700">
              Description
              <MarkdownEditor
                value={form.description}
                onChange={(description) => setForm({ ...form, description })}
                placeholder="Write the expected output, important context, bullet points, and references."
              />
            </label>
            <div className="grid gap-4 md:grid-cols-3">
              <label className="grid gap-2 text-sm font-semibold text-slate-700">
                Priority
                <select className={`field ${isUrgent ? "border-accent bg-red-50/70 text-accent focus:border-accent focus:ring-accent/20" : ""}`} value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value })}>
                  <option>LOW</option><option>MEDIUM</option><option>HIGH</option><option>URGENT</option>
                </select>
              </label>
              <label className="grid gap-2 text-sm font-semibold text-slate-700">
                Starting status
                <select className="field" value={form.status} disabled={statusLocked} onChange={(e) => setForm({ ...form, status: e.target.value })}>
                  {statusOptions.map((status) => <option key={status}>{status}</option>)}
                </select>
                {statusLocked && <span className="text-xs font-bold text-slate-500">Status is managed from the task workflow.</span>}
              </label>
              <label className="grid gap-2 text-sm font-semibold text-slate-700">
                Due date
                <input className="field" type="date" value={form.due_date} onChange={(e) => setForm({ ...form, due_date: e.target.value })} />
              </label>
            </div>
            {isUrgent && (
              <div className="rounded-md border border-red-200 bg-red-50 p-4">
                <div className="flex gap-3">
                  <div className="rounded-md bg-red-100 p-2 text-accent"><AlertTriangle size={18} /></div>
                  <div>
                    <h3 className="font-bold text-accent">Urgent employee alert</h3>
                    <p className="mt-1 text-sm leading-6 text-slate-600">The assigned employee will receive the urgent task popup and notification after creation.</p>
                  </div>
                </div>
              </div>
            )}
          </div>
          <button className="btn-primary mt-5 min-w-36" disabled={saving}>
            {saving ? <Loader2 size={16} className="animate-spin" /> : <CheckCircle2 size={16} />}
            {saving ? "Saving..." : id ? "Update Task" : isBacklogRoute ? "Save to Backlog" : "Create Task"}
          </button>
        </form>
      </div>
    </>
  );
}
