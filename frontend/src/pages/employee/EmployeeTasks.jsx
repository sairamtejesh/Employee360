import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ArrowLeft, CalendarDays, CheckCircle2, Clipboard, ClipboardCheck, ClipboardList, Clock3, Edit, Eye, FileText, FolderKanban, Loader2, MessageSquareText, OctagonAlert, PlayCircle, Plus, RotateCcw, Search, Send, Share2, Trash2, UserRound } from "lucide-react";
import api from "../../api/client.js";
import { getList, getPageInfo, getPageUrl } from "../../api/response.js";
import EmptyState from "../../components/EmptyState.jsx";
import PageHeader from "../../components/PageHeader.jsx";
import PaginationControls from "../../components/PaginationControls.jsx";
import StatusBadge from "../../components/StatusBadge.jsx";
import MarkdownContent from "../../components/MarkdownContent.jsx";
import TaskChatPanel from "../../components/TaskChatPanel.jsx";
import TaskWorkStatus from "../../components/TaskWorkStatus.jsx";
import { useSweetAlert } from "../../components/SweetAlertProvider.jsx";
import useNetworkStatus from "../../hooks/useNetworkStatus.js";
import { getUser } from "../../utils/auth.js";

const workflowStatusOptions = ["PENDING", "IN_PROGRESS", "PUSHED_TO_TESTING", "FRONTEND_PENDING", "FRONTEND_IN_PROGRESS", "BACKEND_REOPENED", "FRONTEND_REOPENED", "TESTING_VERIFIED", "PRODUCTION_REQUESTED", "PRODUCTION"];

function mergeTaskComment(task, comment) {
  if (!task || !comment) return task;
  const comments = Array.isArray(task.comments) ? task.comments : [];
  const existingIndex = comments.findIndex((item) => item.id && item.id === comment.id);
  const commentsCount = Number(task.comments_count || 0);
  if (existingIndex >= 0) {
    const nextComments = comments.map((item, index) => index === existingIndex ? { ...item, ...comment } : item);
    return { ...task, comments: nextComments, comments_count: Math.max(commentsCount, nextComments.length) };
  }
  const nextComments = [...comments, comment];
  return { ...task, comments: nextComments, comments_count: Math.max(commentsCount + 1, nextComments.length) };
}

function applyRealtimeComment(task, payload) {
  if (!task || !payload?.comment || String(task.id) !== String(payload.task_id)) return task;
  return mergeTaskComment(task, payload.comment);
}

function removeTaskComment(task, payload) {
  if (!task || !payload?.comment_id || String(task.id) !== String(payload.task_id)) return task;
  const comments = Array.isArray(task.comments) ? task.comments : [];
  const nextComments = comments.filter((item) => String(item.id) !== String(payload.comment_id));
  const removed = nextComments.length !== comments.length;
  return {
    ...task,
    comments: nextComments,
    comments_count: Math.max(0, Number(task.comments_count || 0) - (removed ? 1 : 0)),
  };
}

const workflowTabs = [
  {
    value: "my_work",
    label: "My Work",
    description: "Tasks ready for your action",
    icon: PlayCircle,
    activeClass: "task-tab-active task-tab-pending border-slate-200 bg-slate-50 text-slate-950 shadow-sm",
    idleClass: "border-slate-200 bg-white text-slate-600 hover:border-slate-300 hover:bg-slate-50",
    iconClass: "bg-slate-100 text-slate-600",
    cardClass: "border-l-slate-400",
  },
  {
    value: "testing",
    label: "Testing",
    description: "Work currently in verification",
    icon: ClipboardCheck,
    activeClass: "task-tab-active task-tab-progress border-violet-100 bg-violet-50 text-slate-950 shadow-sm",
    idleClass: "border-slate-200 bg-white text-slate-600 hover:border-violet-200 hover:bg-violet-50/40",
    iconClass: "bg-violet-50 text-violet-700",
    cardClass: "border-l-blue-500",
  },
  {
    value: "reopened",
    label: "Reopened",
    description: "Changes requested by testing",
    icon: OctagonAlert,
    activeClass: "task-tab-active task-tab-testing border-amber-100 bg-amber-50 text-slate-950 shadow-sm",
    idleClass: "border-slate-200 bg-white text-slate-600 hover:border-amber-200 hover:bg-amber-50/45",
    iconClass: "bg-amber-50 text-amber-700",
    cardClass: "border-l-amber-500",
  },
  {
    value: "waiting",
    label: "Waiting",
    description: "Approved and waiting for production",
    icon: Clock3,
    activeClass: "task-tab-active border-cyan-100 bg-cyan-50 text-slate-950 shadow-sm",
    idleClass: "border-slate-200 bg-white text-slate-600 hover:border-cyan-200 hover:bg-cyan-50/45",
    iconClass: "bg-cyan-50 text-cyan-700",
    cardClass: "border-l-cyan-500",
  },
  {
    value: "completed",
    label: "Completed",
    description: "Verified and production tasks",
    icon: CheckCircle2,
    countKey: "testing_verified_tasks",
    activeClass: "task-tab-active task-tab-verified border-emerald-100 bg-emerald-50 text-slate-950 shadow-sm",
    idleClass: "border-slate-200 bg-white text-slate-600 hover:border-emerald-200 hover:bg-emerald-50/45",
    iconClass: "bg-emerald-50 text-emerald-700",
    cardClass: "border-l-emerald-500",
  },
];

const workflowTabMap = Object.fromEntries(workflowTabs.map((tab) => [tab.value, tab]));
const reopenedFilters = [
  { value: "all", label: "All" },
  { value: "backend", label: "Backend" },
  { value: "frontend", label: "Frontend" },
];

function isBackendTask(task, user) {
  return task?.employee_detail?.user_id === user?.id || (task?.backend_developer_details || []).some((developer) => developer.user_id === user?.id);
}

function isTesterTask(task, user) {
  const testerDetails = task?.tester_details || [];
  return (task?.tester_detail?.user_id === user?.id || testerDetails.some((tester) => tester.user_id === user?.id)) && !isBackendTask(task, user);
}

function isFrontendTask(task, user) {
  return (task?.frontend_developer_details || []).some((developer) => developer.user_id === user?.id);
}

function hasProductionTeam(task, target) {
  return target === "FRONTEND"
    ? (task?.frontend_developer_details || []).length > 0
    : !!task?.employee_detail || (task?.backend_developer_details || []).length > 0;
}

function canRequestProduction(task, user, target) {
  const prefix = target.toLowerCase();
  return isTesterTask(task, user)
    && ["TESTING_VERIFIED", "PRODUCTION_REQUESTED", "PRODUCTION"].includes(task?.testing_status)
    && hasProductionTeam(task, target)
    && !task?.[`${prefix}_production_requested_at`]
    && !task?.[`${prefix}_production_pushed_at`];
}

function canPushProduction(task, user, target) {
  const prefix = target.toLowerCase();
  const assigned = target === "FRONTEND" ? isFrontendTask(task, user) : isBackendTask(task, user);
  return assigned && !!task?.[`${prefix}_production_requested_at`] && !task?.[`${prefix}_production_pushed_at`];
}

function hasProductionAction(task, user) {
  return ["BACKEND", "FRONTEND"].some((target) => canRequestProduction(task, user, target) || canPushProduction(task, user, target));
}

function taskStatusForViewer(task) {
  return task?.viewer_status || task?.status;
}

function statusToTab(status, task, user) {
  if (["PENDING", "IN_PROGRESS"].includes(status)) return "my_work";
  if (["FRONTEND_PENDING", "FRONTEND_IN_PROGRESS"].includes(status)) {
    return isFrontendTask(task, user) && !isBackendTask(task, user) ? "my_work" : "waiting";
  }
  if (status === "PUSHED_TO_TESTING") return "testing";
  if (["REOPENED", "BACKEND_REOPENED", "FRONTEND_REOPENED"].includes(status)) return "reopened";
  if (status === "PRODUCTION_REQUESTED") return "waiting";
  return "completed";
}

function taskMatchesReopenedFilter(task, filter) {
  if (filter === "backend") return ["REOPENED", "BACKEND_REOPENED"].includes(taskStatusForViewer(task));
  if (filter === "frontend") return taskStatusForViewer(task) === "FRONTEND_REOPENED";
  return true;
}

function formatDate(value, empty = "No due date") {
  if (!value) return empty;
  return new Date(value).toLocaleDateString([], { day: "2-digit", month: "short", year: "numeric" });
}

function formatDateTime(value) {
  if (!value) return "-";
  return new Date(value).toLocaleString([], { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
}

function priorityBorder(priority) {
  if (priority === "URGENT" || priority === "HIGH") return "task-dashboard-row-high";
  if (priority === "MEDIUM") return "task-dashboard-row-medium";
  return "task-dashboard-row-low";
}

function allowedStatusOptions(task, user) {
  const viewerStatus = taskStatusForViewer(task);
  const tester = isTesterTask(task, user);
  const frontend = isFrontendTask(task, user);
  if (tester) {
    if (viewerStatus === "PENDING") return ["PENDING", "IN_PROGRESS"];
    if (viewerStatus === "IN_PROGRESS") return ["IN_PROGRESS", "TESTING_VERIFIED", "FRONTEND_PENDING", "BACKEND_REOPENED", "FRONTEND_REOPENED"];
    return [viewerStatus];
  }
  if (frontend) {
    if (viewerStatus === "FRONTEND_PENDING") return ["FRONTEND_PENDING", "FRONTEND_IN_PROGRESS"];
    if (viewerStatus === "FRONTEND_IN_PROGRESS") return ["FRONTEND_IN_PROGRESS", "PUSHED_TO_TESTING"];
    if (["REOPENED", "FRONTEND_REOPENED"].includes(viewerStatus)) return [viewerStatus, "FRONTEND_IN_PROGRESS"];
    return [viewerStatus];
  }
  if (viewerStatus === "PENDING") return ["PENDING", "IN_PROGRESS"];
  if (viewerStatus === "IN_PROGRESS") return ["IN_PROGRESS", "PUSHED_TO_TESTING"];
  if (["REOPENED", "BACKEND_REOPENED"].includes(viewerStatus)) return [viewerStatus, "IN_PROGRESS"];
  if (viewerStatus === "PRODUCTION_REQUESTED") return ["PRODUCTION_REQUESTED"];
  return [viewerStatus];
}

function statusActionLabel(status) {
  return {
    IN_PROGRESS: "Start Work",
    PUSHED_TO_TESTING: "Send to Testing",
    TESTING_VERIFIED: "Verify Task",
    FRONTEND_PENDING: "Send to Frontend",
    FRONTEND_IN_PROGRESS: "Start Frontend Work",
    BACKEND_REOPENED: "Reopen Backend",
    FRONTEND_REOPENED: "Reopen Frontend",
    PRODUCTION: "Push Production",
  }[status] || String(status || "").replaceAll("_", " ");
}

function statusActionClass(status) {
  return {
    IN_PROGRESS: "task-action-start",
    PUSHED_TO_TESTING: "task-action-testing",
    TESTING_VERIFIED: "task-action-verify",
    FRONTEND_PENDING: "task-action-frontend",
    FRONTEND_IN_PROGRESS: "task-action-start",
    BACKEND_REOPENED: "task-action-reopen",
    FRONTEND_REOPENED: "task-action-reopen",
  }[status] || "";
}

function TaskNextAction({ task, user, saving, online, onChange }) {
  const viewerStatus = taskStatusForViewer(task);
  const actions = allowedStatusOptions(task, user).filter((status) => status !== viewerStatus);
  if (!actions.length) return null;
  if (actions.length === 1) {
    return (
      <button type="button" className={`btn-primary task-row-action-button ${statusActionClass(actions[0])}`} disabled={saving || !online} onClick={() => onChange(task.id, actions[0])}>
        {saving ? <Loader2 size={15} className="animate-spin" /> : <PlayCircle size={15} />}
        {statusActionLabel(actions[0])}
      </button>
    );
  }
  return (
    <select
      className="field task-next-action-select"
      aria-label={`Choose next action for ${task.title}`}
      value=""
      disabled={saving || !online}
      onChange={(event) => event.target.value && onChange(task.id, event.target.value)}
    >
      <option value="">Choose action...</option>
      {actions.map((status) => <option key={status} value={status}>{statusActionLabel(status)}</option>)}
    </select>
  );
}

function TaskDetailModal({ task, currentUser, typingUsers, onTyping, onClose, onStatusChange, onProductionRequest, onProductionPush, productionRequesting, productionPushing, onAddComment, savingComment, onCopyLink, onShareTask }) {
  if (!task) return null;
  const viewerStatus = taskStatusForViewer(task);
  const backendStage = !["FRONTEND_PENDING", "FRONTEND_IN_PROGRESS", "FRONTEND_REOPENED"].includes(task.status);
  const frontendStage = ["FRONTEND_PENDING", "FRONTEND_IN_PROGRESS", "FRONTEND_REOPENED", "REOPENED"].includes(task.status);
  const canUpdateStatus = isTesterTask(task, currentUser) || (isFrontendTask(task, currentUser) && frontendStage) || (isBackendTask(task, currentUser) && backendStage);
  const peerName = task?.assigned_by === currentUser?.id ? (task.employee_detail?.full_name || "Assignee") : (task.assigned_by_name || "Admin");

  return (
    <div className="fixed inset-0 z-50 overflow-y-auto bg-ink/60 p-3 backdrop-blur-sm md:p-5">
      <section className="task-detail-modal mx-auto grid min-h-[calc(100vh-1.5rem)] w-full max-w-[96rem] grid-rows-[auto_minmax(0,1fr)] overflow-hidden rounded-lg border border-line bg-slate-50 shadow-2xl md:min-h-0 md:max-h-[94vh]">
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-line bg-white px-4 py-3 md:flex-nowrap md:px-5">
          <div className="min-w-0 flex-1">
            <button type="button" className="task-modal-back-button" onClick={onClose} title="Back to tasks" aria-label="Back to tasks">
              <ArrowLeft size={17} />
            </button>
            <h2 className="mt-3 text-xl font-black leading-tight text-ink md:text-2xl">{task.title}</h2>
            <div className="mt-2 flex flex-wrap items-center gap-2 text-xs font-bold text-slate-500">
              <span>Task ID: TASK-{task.id}</span>
              <StatusBadge value={task.priority} />
              <StatusBadge value={viewerStatus} />
              <span>Created {task.created_at ? new Date(task.created_at).toLocaleDateString([], { day: "2-digit", month: "short", year: "numeric" }) : "-"}</span>
            </div>
          </div>
          <div className="task-detail-actions">
            <label className="task-status-control">
              <span className="mb-1 block text-xs font-bold uppercase text-slate-400">Update status</span>
              <select className="field" value={viewerStatus} disabled={!canUpdateStatus} onChange={(e) => onStatusChange(task.id, e.target.value)}>
                {allowedStatusOptions(task, currentUser).map((status) => <option key={status}>{status}</option>)}
              </select>
            </label>
            {["BACKEND", "FRONTEND"].map((target) => canRequestProduction(task, currentUser, target) && (
              <button key={`request-${target}`} type="button" className="btn-primary task-detail-action-button" disabled={productionRequesting === `${task.id}:${target}`} onClick={() => onProductionRequest(task.id, target)}>
                {productionRequesting === `${task.id}:${target}` ? <Loader2 size={16} className="animate-spin" /> : <Send size={16} />}
                Request {target === "BACKEND" ? "Backend" : "Frontend"} Prod
              </button>
            ))}
            {["BACKEND", "FRONTEND"].map((target) => canPushProduction(task, currentUser, target) && (
              <button key={`push-${target}`} type="button" className="btn-primary task-detail-action-button" disabled={productionPushing === `${task.id}:${target}`} onClick={() => onProductionPush(task.id, target)}>
                {productionPushing === `${task.id}:${target}` ? <Loader2 size={16} className="animate-spin" /> : <Send size={16} />}
                Push {target === "BACKEND" ? "Backend" : "Frontend"} Prod
              </button>
            ))}
            <button type="button" className="btn-secondary task-detail-action-button" onClick={() => onCopyLink(task)}>
              <Clipboard size={16} /> Copy Link
            </button>
            <button type="button" className="btn-secondary task-detail-action-button" onClick={() => onShareTask(task)}>
              <Share2 size={16} /> Share Task
            </button>
          </div>
        </div>

        <div className="task-detail-body grid min-h-0 gap-4 overflow-hidden p-3 md:p-4 xl:grid-cols-[minmax(0,0.82fr)_minmax(30rem,1.18fr)]">
          <main className="task-detail-info min-h-0 overflow-y-auto">
            <section className="task-detail-card">
              <div className="task-detail-card-title"><ClipboardList size={16} /> Task Information</div>
              <div className="task-info-grid">
                <InfoRow icon={FolderKanban} label="Project" value={task.project_name || "No project"} />
                <InfoRow icon={UserRound} label="Assignee" value={task.employee_detail?.full_name || "You"} />
                <InfoRow icon={ClipboardList} label="Labels" value={(task.task_labels || [task.task_label]).filter(Boolean).map((label) => String(label).replaceAll("_", " ")).join(", ") || "No labels"} />
                <InfoRow icon={ClipboardList} label="Task type" value={task.task_type || "New Implementation"} />
                <InfoRow icon={UserRound} label="Team" value={task.team_name || "No team"} />
                <InfoRow icon={CalendarDays} label="Due date" value={task.due_date || "No due date"} />
                <InfoRow icon={UserRound} label="Assigned by" value={task.assigned_by_name || "Admin"} />
                <InfoRow icon={UserRound} label="Testers" value={(task.tester_details || []).length ? task.tester_details.map((item) => item.full_name).join(", ") : task.tester_detail?.full_name || "No tester assigned"} />
                <InfoRow icon={UserRound} label="Backend" value={(task.backend_developer_details || []).length ? task.backend_developer_details.map((item) => item.full_name).join(", ") : task.employee_detail?.full_name || "No backend developer assigned"} />
                <InfoRow icon={UserRound} label="Frontend" value={(task.frontend_developer_details || []).length ? task.frontend_developer_details.map((item) => item.full_name).join(", ") : "No frontend developer assigned"} />
                <InfoRow icon={CalendarDays} label="Testing" value={task.testing_requested_at ? "Pushed to testing" : "Not pushed"} />
                <div className="rounded-md border border-line bg-white p-3">
                  <div className="text-xs font-bold uppercase text-slate-400">Priority</div>
                  <div className="mt-2"><StatusBadge value={task.priority} /></div>
                </div>
              </div>
            </section>

            <section className="task-detail-card">
              <div className="task-detail-card-title"><FileText size={16} /> Description</div>
              <MarkdownContent value={task.description || ""} />
            </section>

            <section className="task-detail-card">
              <TaskWorkStatus assignments={task.viewer_work_assignments || []} title="My work status" emptyMessage="You do not have a tracked role on this task." />
              <div className="mt-4 border-t border-line pt-4">
                <TaskWorkStatus assignments={task.work_assignments || []} title="Team role progress" />
              </div>
            </section>

            <section className="task-detail-card">
              <div className="task-detail-card-title"><Clock3 size={16} /> Timeline</div>
              <div className="grid gap-2">
                {(task.status_history || []).length ? task.status_history.map((item) => (
                  <div key={item.id} className="rounded-md border border-line bg-white p-3 text-sm">
                    <div className="font-bold text-ink">{String(item.previous_status || "Created").replaceAll("_", " ")} {"->"} {String(item.new_status).replaceAll("_", " ")}</div>
                    <div className="mt-1 text-xs font-semibold text-slate-500">
                      {item.changed_by_name || "System"} · {item.created_at ? new Date(item.created_at).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "-"}
                    </div>
                  </div>
                )) : <div className="text-sm font-semibold text-slate-500">No timeline entries yet.</div>}
              </div>
            </section>
          </main>

          <aside className="task-detail-chat min-h-0">
            <div className="task-detail-chat-title">
              <span><MessageSquareText size={16} /> Conversation</span>
              <b>{task.comments_count || 0}</b>
            </div>
            <TaskChatPanel
              task={task}
              endpoint={`/employee/tasks/${task.id}/comments/`}
              mineRole="EMPLOYEE"
              peerName={peerName}
              peerStatus="Online"
              placeholder="Write a comment..."
              submitLabel="Post reply"
              typingUsers={typingUsers}
              onTyping={() => onTyping?.(task.id)}
              onPosted={(comment) => onAddComment(task.id, { alreadyPosted: true, comment })}
              disabled={savingComment}
            />
          </aside>
        </div>
      </section>
    </div>
  );
}

function InfoRow({ icon: Icon, label, value }) {
  return (
    <div className="rounded-md border border-line bg-white p-3">
      <div className="flex items-center gap-2 text-xs font-bold uppercase text-slate-400">
        <Icon size={15} />
        {label}
      </div>
      <div className="mt-1 font-semibold text-ink">{value}</div>
    </div>
  );
}

export default function EmployeeTasks() {
  const alert = useSweetAlert();
  const currentUser = getUser();
  const [tasks, setTasks] = useState([]);
  const [taskSummary, setTaskSummary] = useState({});
  const [taskPage, setTaskPage] = useState({ count: 0, next: null, previous: null, hasNext: false, hasPrevious: false });
  const [selectedTask, setSelectedTask] = useState(null);
  const [activeStatus, setActiveStatus] = useState("my_work");
  const [myWorkFilter, setMyWorkFilter] = useState("PENDING");
  const [reopenedFilter, setReopenedFilter] = useState("all");
  const [projects, setProjects] = useState([]);
  const [projectTasksOpen, setProjectTasksOpen] = useState(false);
  const [projectTasks, setProjectTasks] = useState([]);
  const [createdTasksOpen, setCreatedTasksOpen] = useState(false);
  const [createdTasks, setCreatedTasks] = useState([]);
  const [expandedTaskTitles, setExpandedTaskTitles] = useState({});
  const [projectTaskPage, setProjectTaskPage] = useState({ count: 0, next: null, previous: null, hasNext: false, hasPrevious: false });
  const [projectTaskFilters, setProjectTaskFilters] = useState({ project: "", search: "", status: "", priority: "", employee: "", page_size: 10 });
  const [projectTaskMembers, setProjectTaskMembers] = useState([]);
  const [createdTaskPage, setCreatedTaskPage] = useState({ count: 0, next: null, previous: null, hasNext: false, hasPrevious: false });
  const [createdTaskFilters, setCreatedTaskFilters] = useState({ project: "", search: "", status: "", priority: "", employee: "", page_size: 10 });
  const [createdTaskMembers, setCreatedTaskMembers] = useState([]);
  const [loadingProjectTasks, setLoadingProjectTasks] = useState(false);
  const [projectTaskError, setProjectTaskError] = useState("");
  const [loadingCreatedTasks, setLoadingCreatedTasks] = useState(false);
  const [createdTaskError, setCreatedTaskError] = useState("");
  const [searchParams] = useSearchParams();
  const [taskSearch, setTaskSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [savingTaskId, setSavingTaskId] = useState(null);
  const [savingComment, setSavingComment] = useState(false);
  const [productionRequesting, setProductionRequesting] = useState(null);
  const [productionPushing, setProductionPushing] = useState(null);
  const [typingUsers, setTypingUsers] = useState([]);
  const typingTimerRef = useRef(null);
  const refreshTimerRef = useRef(null);
  const online = useNetworkStatus();
  const markTaskCommentsRead = async (taskId) => {
    window.employee360SendRealtime?.("comment.seen", { task_id: taskId });
    return api.patch(`/employee/tasks/${taskId}/comments/read/`, {}).catch(() => {});
  };
  function getTaskListUrl(status = activeStatus, workState = myWorkFilter) {
    const params = new URLSearchParams({ status_group: status });
    if (status === "my_work") params.set("work_state", workState);
    return `/employee/tasks/?${params.toString()}`;
  }

  const loadSummary = () => (
    api.get("/employee/tasks/", { params: { dashboard: "true" } })
      .then((res) => setTaskSummary(res?.data?.summary || {}))
      .catch(() => {})
  );

  const loadProjects = () => (
    api.get("/employee/task-projects/", { params: { page_size: 200 } })
      .then((res) => {
        const nextProjects = getList(res);
        setProjects(nextProjects);
        if (!projectTaskFilters.project && nextProjects.length) {
          setProjectTaskFilters((current) => current.project ? current : { ...current, project: String(nextProjects[0].id) });
        }
        return nextProjects;
      })
      .catch(() => [])
  );

  const loadProjectMembers = (projectId, target = "create") => {
    if (!projectId) {
      if (target === "createdTasks") setCreatedTaskMembers([]);
      else setProjectTaskMembers([]);
      return Promise.resolve([]);
    }
    return api.get(`/employee/task-projects/${projectId}/members/`, { params: { page_size: 200 } })
      .then((res) => {
        const members = getList(res);
        if (target === "createdTasks") setCreatedTaskMembers(members);
        else setProjectTaskMembers(members);
        return members;
      })
      .catch(() => {
        if (target === "createdTasks") setCreatedTaskMembers([]);
        else setProjectTaskMembers([]);
        return [];
      });
  };

  const load = (url = getTaskListUrl()) => {
    setLoading(true);
    setError("");
    return api.get(url)
      .then((res) => {
        const nextTasks = getList(res);
        setTasks(nextTasks);
        setTaskPage(getPageInfo(res));
        return nextTasks;
      })
      .catch((err) => setError(err.message || "Could not load tasks."))
      .finally(() => setLoading(false));
  };
  useEffect(() => { load(); loadSummary(); loadProjects(); }, []);
  useEffect(() => {
    const handleTaskEvent = (event) => {
      const payload = event.detail || {};
      if (payload.comment) {
        setTasks((current) => current.map((task) => applyRealtimeComment(task, payload)));
        setSelectedTask((current) => applyRealtimeComment(current, payload));
        loadSummary();
        return;
      }
      if (payload.action === "comment_deleted") {
        setTasks((current) => current.map((task) => removeTaskComment(task, payload)));
        setSelectedTask((current) => removeTaskComment(current, payload));
        loadSummary();
        return;
      }
      window.clearTimeout(refreshTimerRef.current);
      refreshTimerRef.current = window.setTimeout(async () => {
        const nextTasks = await load();
        loadSummary();
        setSelectedTask((current) => current ? (nextTasks.find((task) => task.id === current.id) || current) : current);
      }, 150);
    };
    window.addEventListener("employee360:task.update", handleTaskEvent);
    return () => {
      window.clearTimeout(refreshTimerRef.current);
      window.removeEventListener("employee360:task.update", handleTaskEvent);
    };
  }, [activeStatus, myWorkFilter]);
  useEffect(() => {
    const taskId = searchParams.get("task");
    if (!taskId) return;
    const matched = tasks.length ? tasks.find((task) => String(task.id) === String(taskId)) : null;
    if (matched) {
      setSelectedTask(matched);
      return;
    }
    api.get(`/employee/tasks/${taskId}/`)
      .then((res) => setSelectedTask(res?.data || null))
      .catch((err) => setError(err.message || "You do not have permission to view this task."));
  }, [searchParams, tasks]);

  useEffect(() => {
    if (searchParams.get("view") !== "created") return;
    setProjectTasksOpen(false);
    setCreatedTasksOpen(true);
    loadCreatedTasks("/employee/tasks/created/", createdTaskFilters);
    if (createdTaskFilters.project) loadProjectMembers(createdTaskFilters.project, "createdTasks");
  }, [searchParams]);

  useEffect(() => {
    if (!selectedTask?.id) return;
    markTaskCommentsRead(selectedTask.id);
  }, [selectedTask?.id, selectedTask?.comments_count]);

  useEffect(() => {
    const handleTypingStart = (event) => {
      const payload = event.detail || {};
      if (!selectedTask?.id || String(payload.task_id) !== String(selectedTask.id)) return;
      if (payload.role === "EMPLOYEE") return;
      setTypingUsers([payload.name || "Admin"]);
    };
    const handleTypingStop = () => setTypingUsers([]);
    window.addEventListener("employee360:typing.start", handleTypingStart);
    window.addEventListener("employee360:typing.stop", handleTypingStop);
    return () => {
      window.removeEventListener("employee360:typing.start", handleTypingStart);
      window.removeEventListener("employee360:typing.stop", handleTypingStop);
    };
  }, [selectedTask?.id]);

  function sendTyping(taskId) {
    window.employee360SendRealtime?.("typing.start", { task_id: taskId });
    window.clearTimeout(typingTimerRef.current);
    typingTimerRef.current = window.setTimeout(() => {
      window.employee360SendRealtime?.("typing.stop", { task_id: taskId });
    }, 1200);
  }

  async function updateStatus(id, status) {
    if (savingTaskId || !online) return;
      const actionLabels = {
      PRODUCTION: "push this task to production",
      FRONTEND_PENDING: "push this task to the frontend team",
      BACKEND_REOPENED: "reopen this task for backend changes",
      FRONTEND_REOPENED: "reopen this task for frontend changes",
      PUSHED_TO_TESTING: "push this task to testing",
    };
    if (actionLabels[status]) {
      const confirmed = await alert.confirm("Confirm task update?", `This will ${actionLabels[status]}.`, "Update Task");
      if (!confirmed) return;
    }
    setSavingTaskId(id);
    setError("");
    const previous = tasks;
    setTasks((current) => current.map((task) => task.id === id ? {
      ...task,
      status: isTesterTask(task, currentUser) && !["PRODUCTION", "FRONTEND_PENDING", "REOPENED", "BACKEND_REOPENED", "FRONTEND_REOPENED"].includes(status) ? task.status : status,
      testing_status: isTesterTask(task, currentUser) ? status : task.testing_status,
      viewer_status: status,
    } : task));
    try {
      const res = await api.put(`/employee/tasks/${id}/status/`, { status });
      const updatedTask = res.data;
      const nextStatus = statusToTab(taskStatusForViewer(updatedTask) || status, updatedTask, currentUser);
      const nextWorkState = ["IN_PROGRESS", "FRONTEND_IN_PROGRESS"].includes(status) ? "IN_PROGRESS" : myWorkFilter;
      setActiveStatus(nextStatus);
      if (nextStatus === "my_work") setMyWorkFilter(nextWorkState);
      setTasks((current) => current.map((task) => task.id === id ? updatedTask : task));
      const nextTasks = await load(getTaskListUrl(nextStatus, nextWorkState));
      loadSummary();
      setSelectedTask((current) => current?.id === id ? (nextTasks.find((task) => task.id === id) || updatedTask) : current);
    } catch (err) {
      setTasks(previous);
      setError(err.message || "Could not update task status.");
    } finally {
      setSavingTaskId(null);
    }
  }

  async function requestProductionPush(id, target) {
    if (productionRequesting || !online) return;
    const operation = `${id}:${target}`;
    setProductionRequesting(operation);
    setError("");
    try {
      const res = await api.post(`/employee/tasks/${id}/production-request/`, { target });
      const updatedTask = res.data;
      const nextStatus = "waiting";
      setActiveStatus(nextStatus);
      loadSummary();
      await load(getTaskListUrl(nextStatus));
      setSelectedTask((current) => current?.id === id ? updatedTask : current);
    } catch (err) {
      setError(err.message || "Could not request production push.");
    } finally {
      setProductionRequesting(null);
    }
  }

  async function pushProduction(id, target) {
    if (productionPushing || !online) return;
    const operation = `${id}:${target}`;
    setProductionPushing(operation);
    setError("");
    try {
      const res = await api.post(`/employee/tasks/${id}/production-push/`, { target });
      const updatedTask = res.data;
      const nextStatus = statusToTab(taskStatusForViewer(updatedTask), updatedTask, currentUser);
      setActiveStatus(nextStatus);
      loadSummary();
      await load(getTaskListUrl(nextStatus));
      setSelectedTask((current) => current?.id === id ? updatedTask : current);
    } catch (err) {
      setError(err.message || `Could not complete the ${target.toLowerCase()} production push.`);
    } finally {
      setProductionPushing(null);
    }
  }

  async function addComment(id, options = {}) {
    if (options.alreadyPosted) {
      const postedComment = options.comment || null;
      setSelectedTask((current) => current?.id === id ? mergeTaskComment(current, postedComment) : current);
      loadSummary();
      load(getTaskListUrl()).then((nextTasks) => {
        setSelectedTask((current) => {
          if (!current || current.id !== id) return current;
          return nextTasks.find((task) => task.id === id) || current;
        });
      }).catch(() => {});
      return;
    }
    if (savingComment || !online) return;
    setSavingComment(true);
    setError("");
    try {
      const nextTasks = await load();
      loadSummary();
      setSelectedTask(nextTasks.find((task) => task.id === id) || null);
    } catch (err) {
      setError(err.message || "Could not post comment.");
    } finally {
      setSavingComment(false);
    }
  }

  const activeTab = workflowTabMap[activeStatus] || workflowTabs[0];
  const taskSearchText = taskSearch.trim().toLowerCase();
  const searchedTasks = taskSearchText
    ? tasks.filter((task) => [
      task.title,
      task.description,
      task.project_name,
      task.task_type,
      task.assigned_by_name,
      task.employee_detail?.full_name,
    ].filter(Boolean).join(" ").toLowerCase().includes(taskSearchText))
    : tasks;
  const visibleTasks = activeStatus === "reopened"
    ? searchedTasks.filter((task) => taskMatchesReopenedFilter(task, reopenedFilter))
    : searchedTasks;

  function taskLink(task) {
    return `${window.location.origin}/employee/tasks?task=${task.id}`;
  }

  async function copyTaskLink(task) {
    if (!task?.id) return;
    try {
      await navigator.clipboard.writeText(taskLink(task));
      setError("");
    } catch {
      setError("Could not copy the link. Please use your browser share options.");
    }
  }

  async function shareTask(task) {
    if (!task?.id) return;
    const url = taskLink(task);
    if (navigator.share) {
      try {
        await navigator.share({ title: `Task: ${task.title}`, url });
        return;
      } catch (err) {
        if (err?.name === "AbortError") return;
      }
    }
    await copyTaskLink(task);
  }

  async function openTaskDetail(task) {
    if (!task?.id) return;
    setError("");
    try {
      const res = await api.get(`/employee/tasks/${task.id}/`);
      setSelectedTask(res?.data || task);
    } catch (err) {
      setError(err.message || "Could not open this task.");
      setSelectedTask(task);
    }
  }

  function changeStatusTab(status) {
    setActiveStatus(status);
    load(getTaskListUrl(status));
  }

  function changeMyWorkFilter(status) {
    if (status === myWorkFilter) return;
    setMyWorkFilter(status);
    load(getTaskListUrl("my_work", status));
  }

  function toggleTaskTitle(taskId) {
    setExpandedTaskTitles((current) => ({ ...current, [taskId]: !current[taskId] }));
  }

  async function deleteCreatedTask(task) {
    if (!task?.id) return;
    const confirmed = await alert.confirm("Delete task?", `"${task.title}" will be removed permanently.`, "Delete Task");
    if (!confirmed) return;
    setCreatedTaskError("");
    try {
      await api.delete(`/employee/tasks/created/${task.id}/`);
      await loadCreatedTasks();
      await loadSummary();
      setSelectedTask((current) => current?.id === task.id ? null : current);
    } catch (err) {
      setCreatedTaskError(err.message || "Could not delete task.");
    }
  }

  function openProjectTasks() {
    const project = projectTaskFilters.project || (projects[0]?.id ? String(projects[0].id) : "");
    setCreatedTasksOpen(false);
    setProjectTasksOpen(true);
    setProjectTaskFilters((current) => ({ ...current, project }));
    if (project) {
      loadProjectMembers(project, "projectTasks");
      loadProjectTasks("/employee/tasks/project/", { ...projectTaskFilters, project });
    }
  }

  function closeProjectTasks() {
    setProjectTasksOpen(false);
    setProjectTaskError("");
  }

  function openCreatedTasks() {
    setProjectTasksOpen(false);
    setCreatedTasksOpen(true);
    loadCreatedTasks("/employee/tasks/created/", createdTaskFilters);
    if (createdTaskFilters.project) loadProjectMembers(createdTaskFilters.project, "createdTasks");
  }

  function closeCreatedTasks() {
    setCreatedTasksOpen(false);
    setCreatedTaskError("");
  }

  const loadProjectTasks = (url = "/employee/tasks/project/", params = projectTaskFilters) => {
    if (!params.project) return Promise.resolve([]);
    setLoadingProjectTasks(true);
    setProjectTaskError("");
    return api.get(url, { params })
      .then((res) => {
        const nextTasks = getList(res);
        setProjectTasks(nextTasks);
        setProjectTaskPage(getPageInfo(res));
        return nextTasks;
      })
      .catch((err) => {
        setProjectTaskError(err.message || "Could not load project tasks.");
        return [];
      })
      .finally(() => setLoadingProjectTasks(false));
  };

  function updateProjectTaskFilters(next) {
    const updated = { ...projectTaskFilters, ...next };
    if (Object.prototype.hasOwnProperty.call(next, "project")) {
      updated.employee = "";
      loadProjectMembers(next.project, "projectTasks");
    }
    setProjectTaskFilters(updated);
    loadProjectTasks("/employee/tasks/project/", updated);
  }

  const loadCreatedTasks = (url = "/employee/tasks/created/", params = createdTaskFilters) => {
    setLoadingCreatedTasks(true);
    setCreatedTaskError("");
    return api.get(url, { params })
      .then((res) => {
        const nextTasks = getList(res);
        setCreatedTasks(nextTasks);
        setCreatedTaskPage(getPageInfo(res));
        return nextTasks;
      })
      .catch((err) => {
        setCreatedTaskError(err.message || "Could not load created tasks.");
        return [];
      })
      .finally(() => setLoadingCreatedTasks(false));
  };

  function updateCreatedTaskFilters(next) {
    const updated = { ...createdTaskFilters, ...next };
    if (Object.prototype.hasOwnProperty.call(next, "project")) {
      updated.employee = "";
      if (next.project) loadProjectMembers(next.project, "createdTasks");
      else setCreatedTaskMembers([]);
    }
    setCreatedTaskFilters(updated);
    loadCreatedTasks("/employee/tasks/created/", updated);
  }

  return (
    <>
      {projectTasksOpen ? (
        <PageHeader
          eyebrow="Assigned work"
          title="Project Tasks"
          description="Review tasks created across the selected project only."
          actions={<button type="button" className="btn-secondary !w-auto" onClick={closeProjectTasks}><ArrowLeft size={16} /> Back to My Tasks</button>}
        />
      ) : createdTasksOpen ? (
        <PageHeader
          eyebrow="Assigned work"
          title="Created Tasks"
          description="Review tasks you created for project members."
          actions={<button type="button" className="btn-secondary !w-auto" onClick={closeCreatedTasks}><ArrowLeft size={16} /> Back to My Tasks</button>}
        />
      ) : (
        <section className="task-page-toolbar mb-4">
          <div className="task-page-title">
            <h1>My Tasks</h1>
            <span>{visibleTasks.length} records</span>
          </div>
          <div className="task-dashboard-actions">
            <label className="task-dashboard-search">
              <Search size={17} />
              <input value={taskSearch} onChange={(event) => setTaskSearch(event.target.value)} placeholder="Search tasks..." />
            </label>
            <button type="button" className="btn-secondary !w-auto" onClick={openProjectTasks}>
              <ClipboardList size={16} /> View All Tasks
            </button>
            <button type="button" className="btn-secondary !w-auto" onClick={openCreatedTasks}>
              <ClipboardCheck size={16} /> Created Tasks
            </button>
            <Link to="/employee/tasks/create" className={`btn-primary !w-auto ${(!projects.length || !online) ? "pointer-events-none opacity-60" : ""}`} aria-disabled={!projects.length || !online}>
              <Plus size={16} /> Create Task
            </Link>
          </div>
        </section>
      )}
      {createdTasksOpen && (
        <section className="panel mb-5 overflow-hidden">
          <div className="flex flex-col gap-3 border-b border-line p-4 md:flex-row md:items-end md:justify-between">
            <div>
              <div className="text-xs font-black uppercase text-brand">Created tasks</div>
              <h2 className="mt-1 text-xl font-black text-ink">Tasks Created By Me</h2>
            </div>
            <button type="button" className="btn-secondary !w-auto" onClick={closeCreatedTasks}><ArrowLeft size={16} /> Back to My Tasks</button>
          </div>
          <div className="grid gap-3 border-b border-line p-4 md:grid-cols-3 xl:grid-cols-6">
            <select className="field xl:col-span-2" value={createdTaskFilters.project} onChange={(event) => updateCreatedTaskFilters({ project: event.target.value })}>
              <option value="">All projects</option>
              {projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}
            </select>
            <input className="field xl:col-span-2" value={createdTaskFilters.search} onChange={(event) => updateCreatedTaskFilters({ search: event.target.value })} placeholder="Search created tasks" />
            <select className="field" value={createdTaskFilters.employee} onChange={(event) => updateCreatedTaskFilters({ employee: event.target.value })} disabled={!createdTaskFilters.project}>
              <option value="">{createdTaskFilters.project ? "All assignees" : "Select project for assignees"}</option>
              {createdTaskMembers.map((member) => <option key={member.id} value={member.id}>{member.full_name}</option>)}
            </select>
            <button type="button" className="btn-secondary !w-auto" onClick={() => updateCreatedTaskFilters({ project: "", search: "", status: "", priority: "", employee: "" })} title="Reset created task filters"><RotateCcw size={16} /></button>
            <select className="field" value={createdTaskFilters.status} onChange={(event) => updateCreatedTaskFilters({ status: event.target.value })}>
              <option value="">All statuses</option>
              {workflowStatusOptions.map((status) => <option key={status}>{status}</option>)}
            </select>
            <select className="field" value={createdTaskFilters.priority} onChange={(event) => updateCreatedTaskFilters({ priority: event.target.value })}>
              <option value="">All priorities</option>
              <option>LOW</option><option>MEDIUM</option><option>HIGH</option><option>URGENT</option>
            </select>
          </div>
          {createdTaskError && <div className="m-4 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm font-semibold text-accent">{createdTaskError}</div>}
          {loadingCreatedTasks ? (
            <div className="grid gap-3 p-4">
              {[1, 2, 3].map((item) => <div key={item} className="h-20 animate-pulse rounded-md bg-slate-100" />)}
            </div>
          ) : createdTasks.length ? (
            <>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[64rem] text-left text-sm">
                  <thead className="table-head">
                    <tr>
                      <th className="px-4 py-3">Project</th>
                      <th className="px-4 py-3">Task</th>
                      <th className="px-4 py-3">Assignee</th>
                      <th className="px-4 py-3">Priority</th>
                      <th className="px-4 py-3">Status</th>
                      <th className="px-4 py-3">Due</th>
                      <th className="px-4 py-3">Created</th>
                      <th className="px-4 py-3">Updated</th>
                      <th className="px-4 py-3">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {createdTasks.map((task) => (
                      <tr key={task.id} className="table-row">
                        <td className="px-4 py-3 font-bold text-ink">{task.project_name || "-"}</td>
                        <td className="px-4 py-3">
                          <div className="font-black text-ink">{task.title}</div>
                          <div className="mt-1 text-xs font-bold text-slate-500">TASK-{task.id}</div>
                        </td>
                        <td className="px-4 py-3 font-semibold">{task.employee_detail?.full_name || "-"}</td>
                        <td className="px-4 py-3"><StatusBadge value={task.priority} /></td>
                        <td className="px-4 py-3"><StatusBadge value={task.status} /></td>
                        <td className="px-4 py-3 font-semibold">{task.due_date || "-"}</td>
                        <td className="px-4 py-3 text-slate-600">{task.created_at ? new Date(task.created_at).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "-"}</td>
                        <td className="px-4 py-3 text-slate-600">{task.updated_at ? new Date(task.updated_at).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "-"}</td>
                        <td className="px-4 py-3">
                          <div className="flex gap-2">
                          <button type="button" className="btn-secondary btn-icon-only" onClick={() => openTaskDetail(task)} title="View complete task" aria-label="View complete task">
                            <Eye size={16} />
                          </button>
                          <Link className="btn-secondary btn-icon-only" to={`/employee/tasks/created/${task.id}/edit`} title="Edit task" aria-label="Edit task">
                            <Edit size={16} />
                          </Link>
                          <button type="button" className="btn-danger btn-icon-only" onClick={() => deleteCreatedTask(task)} title="Delete task" aria-label="Delete task">
                            <Trash2 size={16} />
                          </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <PaginationControls page={createdTaskPage} onPrevious={() => loadCreatedTasks(createdTaskPage.previous, {})} onNext={() => loadCreatedTasks(createdTaskPage.next, {})} onPageChange={(nextPage) => loadCreatedTasks(getPageUrl(createdTaskPage, nextPage), {})} />
            </>
          ) : (
            <EmptyState title="No created tasks found" message="Tasks you create for project members will appear here." />
          )}
        </section>
      )}
      {projectTasksOpen && (
        <section className="panel mb-5 overflow-hidden">
          <div className="flex flex-col gap-3 border-b border-line p-4 md:flex-row md:items-end md:justify-between">
            <div>
              <div className="text-xs font-black uppercase text-brand">Project tasks</div>
              <h2 className="mt-1 text-xl font-black text-ink">All Tasks in Project</h2>
            </div>
            <button type="button" className="btn-secondary !w-auto" onClick={closeProjectTasks}><ArrowLeft size={16} /> Back to My Tasks</button>
          </div>
          <div className="grid gap-3 border-b border-line p-4 md:grid-cols-3 xl:grid-cols-6">
            <select className="field xl:col-span-2" value={projectTaskFilters.project} onChange={(event) => updateProjectTaskFilters({ project: event.target.value })}>
              <option value="">Select project</option>
              {projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}
            </select>
            <input className="field xl:col-span-2" value={projectTaskFilters.search} onChange={(event) => updateProjectTaskFilters({ search: event.target.value })} placeholder="Search project tasks" />
            <select className="field" value={projectTaskFilters.employee} onChange={(event) => updateProjectTaskFilters({ employee: event.target.value })}>
              <option value="">All assignees</option>
              {projectTaskMembers.map((member) => <option key={member.id} value={member.id}>{member.full_name}</option>)}
            </select>
            <button type="button" className="btn-secondary !w-auto" onClick={() => updateProjectTaskFilters({ search: "", status: "", priority: "", employee: "" })} title="Reset project filters"><RotateCcw size={16} /></button>
            <select className="field" value={projectTaskFilters.status} onChange={(event) => updateProjectTaskFilters({ status: event.target.value })}>
              <option value="">All statuses</option>
              {workflowStatusOptions.map((status) => <option key={status}>{status}</option>)}
            </select>
            <select className="field" value={projectTaskFilters.priority} onChange={(event) => updateProjectTaskFilters({ priority: event.target.value })}>
              <option value="">All priorities</option>
              <option>LOW</option><option>MEDIUM</option><option>HIGH</option><option>URGENT</option>
            </select>
          </div>
          {projectTaskError && <div className="m-4 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm font-semibold text-accent">{projectTaskError}</div>}
          {loadingProjectTasks ? (
            <div className="grid gap-3 p-4">
              {[1, 2, 3].map((item) => <div key={item} className="h-20 animate-pulse rounded-md bg-slate-100" />)}
            </div>
          ) : projectTasks.length ? (
            <>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[64rem] text-left text-sm">
                  <thead className="table-head">
                    <tr>
                      <th className="px-4 py-3">Project</th>
                      <th className="px-4 py-3">Task</th>
                      <th className="px-4 py-3">Assignee</th>
                      <th className="px-4 py-3">Creator</th>
                      <th className="px-4 py-3">Priority</th>
                      <th className="px-4 py-3">Status</th>
                      <th className="px-4 py-3">Due</th>
                      <th className="px-4 py-3">Created</th>
                      <th className="px-4 py-3">Updated</th>
                      <th className="px-4 py-3">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {projectTasks.map((task) => (
                      <tr key={task.id} className="table-row">
                        <td className="px-4 py-3 font-bold text-ink">{task.project_name || "-"}</td>
                        <td className="px-4 py-3">
                          <div className="font-black text-ink">{task.title}</div>
                          <div className="mt-1 text-xs font-bold text-slate-500">TASK-{task.id}</div>
                        </td>
                        <td className="px-4 py-3 font-semibold">{task.employee_detail?.full_name || "-"}</td>
                        <td className="px-4 py-3 font-semibold">{task.assigned_by_name || "-"}</td>
                        <td className="px-4 py-3"><StatusBadge value={task.priority} /></td>
                        <td className="px-4 py-3"><StatusBadge value={task.status} /></td>
                        <td className="px-4 py-3 font-semibold">{task.due_date || "-"}</td>
                        <td className="px-4 py-3 text-slate-600">{task.created_at ? new Date(task.created_at).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "-"}</td>
                        <td className="px-4 py-3 text-slate-600">{task.updated_at ? new Date(task.updated_at).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "-"}</td>
                        <td className="px-4 py-3">
                          <button type="button" className="btn-secondary btn-icon-only" onClick={() => openTaskDetail(task)} title="View complete task" aria-label="View complete task">
                            <Eye size={16} />
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <PaginationControls page={projectTaskPage} onPrevious={() => loadProjectTasks(projectTaskPage.previous, {})} onNext={() => loadProjectTasks(projectTaskPage.next, {})} onPageChange={(nextPage) => loadProjectTasks(getPageUrl(projectTaskPage, nextPage), {})} />
            </>
          ) : (
            <EmptyState title="No project tasks found" message={projectTaskFilters.project ? "This project has no tasks matching the current filters." : "Select a project to view its tasks."} />
          )}
        </section>
      )}
      {!projectTasksOpen && !createdTasksOpen && (
        <>
          <div className="task-workspace-tabs mb-5 rounded-lg border border-line bg-white p-2 shadow-sm">
            <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
              {workflowTabs.map((tab) => {
                const selected = activeStatus === tab.value;
                const count = taskSummary.workflow_groups?.[tab.value] ?? (selected ? taskPage.count : 0);
                const TabIcon = tab.icon;
                return (
                  <button
                    key={tab.value}
                    type="button"
                    className={`flex min-h-[4.5rem] items-center gap-3 rounded-md border px-3 py-2.5 text-left transition ${selected ? tab.activeClass : tab.idleClass}`}
                    onClick={() => changeStatusTab(tab.value)}
                  >
                    <span className={`grid h-9 w-9 shrink-0 place-items-center rounded-lg ${tab.iconClass}`}><TabIcon size={18} /></span>
                    <span className="min-w-0 flex-1">
                      <span className="block text-sm font-black">{tab.label}</span>
                      <span className="mt-0.5 block text-[11px] font-semibold leading-tight text-slate-500">{tab.description}</span>
                    </span>
                    <span className="rounded-md bg-white px-2 py-1 text-sm font-black text-slate-700 ring-1 ring-slate-200">
                      {count || 0}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
          {!online && <div className="mb-4 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm font-semibold text-accent">Offline. Task status changes are disabled until you reconnect.</div>}
          {error && <div className="mb-4 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm font-semibold text-accent">{error}</div>}
          <section className="task-dashboard-main panel">
              <div className="task-dashboard-section-head">
                <div>
                  <h2>{activeTab.label} <span>{taskSearch || (activeStatus === "reopened" && reopenedFilter !== "all") ? visibleTasks.length : taskPage.count}</span></h2>
                  <p>{taskSearch ? "Filtered by your search" : activeTab.description}</p>
                </div>
                {activeStatus === "reopened" && (
                  <div className="inline-flex rounded-lg border border-line bg-slate-50 p-1" aria-label="Filter reopened tasks">
                    {reopenedFilters.map((filter) => (
                      <button key={filter.value} type="button" className={`rounded-md px-3 py-2 text-xs font-black transition ${reopenedFilter === filter.value ? "bg-white text-brand shadow-sm" : "text-slate-500 hover:text-slate-900"}`} onClick={() => setReopenedFilter(filter.value)}>
                        {filter.label}
                      </button>
                    ))}
                  </div>
                )}
                {activeStatus === "my_work" && (
                  <div className="task-work-state-filter" aria-label="Filter My Work tasks">
                    {[{ value: "PENDING", label: "Pending" }, { value: "IN_PROGRESS", label: "In Progress" }].map((filter) => (
                      <button key={filter.value} type="button" className={myWorkFilter === filter.value ? "is-active" : ""} onClick={() => changeMyWorkFilter(filter.value)}>
                        {filter.label}
                      </button>
                    ))}
                  </div>
                )}
              </div>
              {loading ? (
                <div className="grid gap-3 p-4">
                  {[1, 2, 3, 4].map((item) => <div key={item} className="task-card-skeleton h-20 rounded-lg bg-white/80" />)}
                </div>
              ) : visibleTasks.length ? (
                <div className="task-dashboard-list">
                  {visibleTasks.map((task) => {
                  const viewerStatus = taskStatusForViewer(task);
                  const titleExpanded = !!expandedTaskTitles[task.id];
                  const canExpandTitle = String(task.title || "").length > 72;
                  const hasWorkflowAction = allowedStatusOptions(task, currentUser).some((status) => status !== viewerStatus);
                  const taskLabels = (task.task_labels || [task.task_label]).filter(Boolean);
                  return (
                    <article key={task.id} className={`task-dashboard-row ${priorityBorder(task.priority)} ${(hasWorkflowAction || hasProductionAction(task, currentUser)) ? "has-primary-action" : ""}`}>
                      <div className="task-dashboard-card-head">
                        <div className="task-dashboard-title">
                          <div className="task-dashboard-id">TASK-{task.id}</div>
                          <h3 className={titleExpanded ? "is-expanded" : ""}>{task.title}</h3>
                          {canExpandTitle && (
                            <button type="button" className="task-title-toggle" onClick={() => toggleTaskTitle(task.id)}>
                              {titleExpanded ? "Show less" : "Show full title"}
                            </button>
                          )}
                        </div>
                        <div className="task-dashboard-badges">
                          <StatusBadge value={task.priority} />
                          <StatusBadge value={viewerStatus} />
                          {savingTaskId === task.id && <Loader2 size={16} className="animate-spin text-brand" />}
                        </div>
                      </div>
                      <div className="task-dashboard-metadata">
                        <div className="task-dashboard-meta-item">
                          <span>Project</span>
                          <strong>{task.project_name || "No project"}</strong>
                        </div>
                        <div className="task-dashboard-meta-item">
                          <span>Assigned by</span>
                          <strong>{task.assigned_by_name || "Admin"}</strong>
                        </div>
                        <div className="task-dashboard-meta-item">
                          <span>Due date</span>
                          <strong>{formatDate(task.due_date)}</strong>
                        </div>
                        <div className="task-dashboard-meta-item">
                          <span>Last updated</span>
                          <strong>{formatDateTime(task.updated_at)}</strong>
                        </div>
                      </div>
                      <div className="task-dashboard-card-foot">
                        <div className="task-dashboard-labels" aria-label="Task labels and type">
                          <span className="task-type-chip">{task.task_type || "Task"}</span>
                          {(task.viewer_work_assignments || []).map((assignment) => (
                            <span key={assignment.id}>My {String(assignment.role).toLowerCase()}: {String(assignment.status).replaceAll("_", " ")} · {assignment.completion_count || 0} done</span>
                          ))}
                          {taskLabels.map((label) => <span key={label}>{String(label).replaceAll("_", " ")}</span>)}
                          {task.backend_production_requested_at && <span>Backend Prod: {task.backend_production_pushed_at ? "Pushed" : "Requested"}</span>}
                          {task.frontend_production_requested_at && <span>Frontend Prod: {task.frontend_production_pushed_at ? "Pushed" : "Requested"}</span>}
                        </div>
                        <div className="task-dashboard-row-actions">
                          <TaskNextAction task={task} user={currentUser} saving={savingTaskId === task.id} online={online} onChange={updateStatus} />
                          {["BACKEND", "FRONTEND"].map((target) => canRequestProduction(task, currentUser, target) && (
                            <button key={`request-${target}`} className="btn-primary task-row-action-button" disabled={productionRequesting === `${task.id}:${target}` || !online} onClick={() => requestProductionPush(task.id, target)}>
                              {productionRequesting === `${task.id}:${target}` ? <Loader2 size={16} className="animate-spin" /> : <Send size={16} />}
                              Request {target === "BACKEND" ? "Backend" : "Frontend"} Prod
                            </button>
                          ))}
                          {["BACKEND", "FRONTEND"].map((target) => canPushProduction(task, currentUser, target) && (
                            <button key={`push-${target}`} className="btn-primary task-row-action-button" disabled={productionPushing === `${task.id}:${target}` || !online} onClick={() => pushProduction(task.id, target)}>
                              {productionPushing === `${task.id}:${target}` ? <Loader2 size={16} className="animate-spin" /> : <Send size={16} />}
                              Push {target === "BACKEND" ? "Backend" : "Frontend"} Prod
                            </button>
                          ))}
                          <button className="btn-secondary task-view-button" onClick={() => openTaskDetail(task)} title="View complete task" aria-label="View complete task">
                            <Eye size={16} /> View Details
                          </button>
                        </div>
                      </div>
                    </article>
                  );
                })}
                </div>
              ) : (
                <EmptyState title={`No ${activeTab.label.toLowerCase()} tasks`} message={taskSearch ? "No tasks match your search in this view." : "You have no tasks in this workflow view."} />
              )}
              <PaginationControls page={taskPage} onPrevious={() => load(taskPage.previous)} onNext={() => load(taskPage.next)} onPageChange={(nextPage) => load(getPageUrl(taskPage, nextPage))} className="m-4 rounded-lg border border-line" />
          </section>
        </>
      )}
      <TaskDetailModal
        task={selectedTask}
        currentUser={currentUser}
        typingUsers={typingUsers}
        onTyping={sendTyping}
        onClose={() => setSelectedTask(null)}
        onStatusChange={updateStatus}
        onProductionRequest={requestProductionPush}
        onProductionPush={pushProduction}
        productionRequesting={productionRequesting}
        productionPushing={productionPushing}
        onAddComment={addComment}
        savingComment={savingComment}
        onCopyLink={copyTaskLink}
        onShareTask={shareTask}
      />
    </>
  );
}
