import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useSearchParams } from "react-router-dom";
import { Archive, ArrowLeft, CalendarDays, Clipboard, ClipboardList, Clock3, Edit, Eye, FileText, FolderKanban, MessageSquareText, Plus, RotateCcw, Send, Share2, Trash2, UserRound } from "lucide-react";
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

const PAGE_SIZE = 10;
const TASK_STATUS_OPTIONS = ["PENDING", "IN_PROGRESS", "PUSHED_TO_TESTING", "FRONTEND_PENDING", "FRONTEND_IN_PROGRESS", "BACKEND_REOPENED", "FRONTEND_REOPENED", "TESTING_VERIFIED", "PRODUCTION_REQUESTED", "PRODUCTION"];
const TITLE_PREVIEW_LIMIT = 110;
const taskLabelTone = {
  FRONTEND: "bg-blue-50 text-blue-700 ring-1 ring-blue-100",
  BACKEND: "bg-violet-50 text-violet-700 ring-1 ring-violet-100",
  MOBILE_APP: "bg-orange-50 text-orange-700 ring-1 ring-orange-100",
};

function taskLabelTexts(task) {
  const labels = task.task_labels?.length ? task.task_labels : [task.task_label_display || task.task_label].filter(Boolean);
  return labels.map((label) => String(label).replaceAll("_", " "));
}

function shortTitle(title = "") {
  if (title.length <= TITLE_PREVIEW_LIMIT) return title;
  return `${title.slice(0, TITLE_PREVIEW_LIMIT).trim()}...`;
}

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

function TaskDiscussionModal({ task, saving, typingUsers, onTyping, onClose, onSubmit, onCopyLink, onShareTask }) {
  if (!task) return null;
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
              <StatusBadge value={task.status} />
              <span>Created {task.created_at ? new Date(task.created_at).toLocaleDateString([], { day: "2-digit", month: "short", year: "numeric" }) : "-"}</span>
            </div>
          </div>
          <div className="task-detail-actions">
            <button type="button" className="btn-secondary task-detail-action-button" onClick={() => onCopyLink(task)}><Clipboard size={15} /> Copy Link</button>
            <button type="button" className="btn-secondary task-detail-action-button" onClick={() => onShareTask(task)}><Share2 size={15} /> Share Task</button>
            <Link className="btn-secondary task-detail-action-button" to={`/admin/tasks/${task.id}/edit`}><Edit size={15} /> Edit Task</Link>
          </div>
        </div>

        <div className="task-detail-body grid min-h-0 gap-4 overflow-hidden p-3 md:p-4 xl:grid-cols-[minmax(0,0.82fr)_minmax(30rem,1.18fr)]">
          <main className="task-detail-info min-h-0 overflow-y-auto">
            <section className="task-detail-card">
              <div className="task-detail-card-title"><ClipboardList size={16} /> Task Information</div>
              <div className="task-info-grid">
                <InfoRow icon={FolderKanban} label="Project" value={task.project_name || "No project"} />
                <InfoRow icon={UserRound} label="Assignee" value={task.employee_detail?.full_name || "-"} />
                <InfoRow icon={ClipboardList} label="Labels" value={taskLabelTexts(task).join(", ") || "No labels"} />
                <InfoRow icon={UserRound} label="Backend" value={(task.backend_developer_details || []).length ? task.backend_developer_details.map((item) => item.full_name).join(", ") : task.employee_detail?.full_name || "No backend developer assigned"} />
                <InfoRow icon={ClipboardList} label="Task type" value={task.task_type || "New Implementation"} />
                <InfoRow icon={UserRound} label="Team" value={task.team_name || "No team"} />
                <InfoRow icon={CalendarDays} label="Due date" value={task.due_date || "No due date"} />
                <InfoRow icon={UserRound} label="Assigned by" value={task.assigned_by_name || "Admin"} />
                <InfoRow icon={UserRound} label="Testers" value={(task.tester_details || []).length ? task.tester_details.map((item) => item.full_name).join(", ") : task.tester_detail?.full_name || "No tester assigned"} />
                <InfoRow icon={UserRound} label="Frontend" value={(task.frontend_developer_details || []).length ? task.frontend_developer_details.map((item) => item.full_name).join(", ") : "No frontend developer assigned"} />
                <InfoRow icon={CalendarDays} label="Testing" value={task.testing_requested_at ? "Pushed to testing" : "Not pushed"} />
                <div className="rounded-md border border-line bg-white p-3">
                  <div className="text-xs font-bold uppercase text-slate-400">Priority</div>
                  <div className="mt-2"><StatusBadge value={task.priority} /></div>
                </div>
              </div>
            </section>

            <section className="task-detail-card">
              <TaskWorkStatus assignments={task.work_assignments || []} title="Role work tracking" />
            </section>

            <section className="task-detail-card">
              <div className="task-detail-card-title"><FileText size={16} /> Description</div>
              <MarkdownContent value={task.description || ""} />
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
              endpoint={`/admin/tasks/${task.id}/comments/`}
              mineRole="ADMIN"
              peerName={task.employee_detail?.full_name || "Employee"}
              peerStatus={task.employee_detail?.presence_status === "ONLINE" ? "Online" : "Offline"}
              placeholder="Write a comment..."
              submitLabel="Post reply"
              typingUsers={typingUsers}
              onTyping={() => onTyping?.(task.id)}
              onPosted={(comment) => onSubmit(task.id, { alreadyPosted: true, comment })}
              disabled={saving}
            />
          </aside>
        </div>
      </section>
    </div>
  );
}

function InfoRow({ icon: Icon, label, value }) {
  return (
    <div className="rounded-md border border-line p-3">
      <div className="flex items-center gap-2 text-xs font-bold uppercase text-slate-400"><Icon size={15} /> {label}</div>
      <div className="mt-1 font-semibold text-ink">{value}</div>
    </div>
  );
}

export default function Tasks() {
  const alert = useSweetAlert();
  const location = useLocation();
  const [searchParams] = useSearchParams();
  const isBacklog = location.pathname.includes("/backlog");
  const taskBucket = isBacklog ? "BACKLOG" : "NORMAL";
  const [tasks, setTasks] = useState([]);
  const [taskPage, setTaskPage] = useState({ count: 0, next: null, previous: null, hasNext: false, hasPrevious: false });
  const [employees, setEmployees] = useState([]);
  const [projects, setProjects] = useState([]);
  const [teams, setTeams] = useState([]);
  const [filters, setFilters] = useState({ search: "", employee: "", project: "", team: "", status: "", priority: "", page_size: PAGE_SIZE });
  const [selectedTask, setSelectedTask] = useState(null);
  const [comment, setComment] = useState("");
  const [savingComment, setSavingComment] = useState(false);
  const [typingUsers, setTypingUsers] = useState([]);
  const [expandedTitles, setExpandedTitles] = useState({});
  const typingTimerRef = useRef(null);
  const refreshTimerRef = useRef(null);
  const filterTimerRef = useRef(null);
  const didInitialLoadRef = useRef(false);
  const load = (url = "/admin/tasks/", params = filters) => api.get(url, { params: { ...params, bucket: taskBucket } }).then((res) => {
    const nextTasks = getList(res);
    setTasks(nextTasks);
    setTaskPage(getPageInfo(res));
    return nextTasks;
  });
  const markTaskCommentsRead = async (taskId) => {
    window.employee360SendRealtime?.("comment.seen", { task_id: taskId });
    return api.patch(`/admin/tasks/${taskId}/comments/read/`, {}).catch(() => {});
  };
  useEffect(() => {
    api.get("/admin/employees/", { params: { active: "true", page_size: 200 } }).then((res) => setEmployees(getList(res)));
    api.get("/admin/projects/", { params: { page_size: 200 } }).then((res) => setProjects(getList(res)));
    api.get("/admin/teams/", { params: { page_size: 200 } }).then((res) => setTeams(getList(res)));
    load("/admin/tasks/", filters).finally(() => { didInitialLoadRef.current = true; });
  }, [taskBucket]);

  useEffect(() => {
    if (!didInitialLoadRef.current) return;
    window.clearTimeout(filterTimerRef.current);
    filterTimerRef.current = window.setTimeout(() => {
      load("/admin/tasks/", filters);
    }, filters.search ? 350 : 0);
    return () => window.clearTimeout(filterTimerRef.current);
  }, [filters, taskBucket]);

  useEffect(() => {
    const handleTaskEvent = (event) => {
      const payload = event.detail || {};
      if (payload.comment) {
        setTasks((current) => current.map((task) => applyRealtimeComment(task, payload)));
        setSelectedTask((current) => applyRealtimeComment(current, payload));
        setComment("");
        return;
      }
      if (payload.action === "comment_deleted") {
        setTasks((current) => current.map((task) => removeTaskComment(task, payload)));
        setSelectedTask((current) => removeTaskComment(current, payload));
        setComment("");
        return;
      }
      window.clearTimeout(refreshTimerRef.current);
      refreshTimerRef.current = window.setTimeout(async () => {
        const nextTasks = await load();
        setSelectedTask((current) => {
          if (!current) return current;
          return nextTasks.find((task) => task.id === current.id) || current;
        });
      }, 150);
    };
    window.addEventListener("employee360:task.update", handleTaskEvent);
    return () => {
      window.clearTimeout(refreshTimerRef.current);
      window.removeEventListener("employee360:task.update", handleTaskEvent);
    };
  }, [filters]);

  useEffect(() => {
    const taskId = searchParams.get("task");
    if (!taskId) return;
    const matched = tasks.length ? tasks.find((task) => String(task.id) === String(taskId)) : null;
    if (matched) {
      setSelectedTask(matched);
      setComment("");
      return;
    }
    api.get(`/admin/tasks/${taskId}/`)
      .then((res) => {
        setSelectedTask(res?.data || null);
        setComment("");
      })
      .catch((err) => alert.error("Task unavailable", err.message || "You do not have permission to view this task."));
  }, [searchParams, tasks]);

  useEffect(() => {
    if (!selectedTask?.id) return;
    markTaskCommentsRead(selectedTask.id);
  }, [selectedTask?.id, selectedTask?.comments_count]);

  useEffect(() => {
    const handleTypingStart = (event) => {
      const payload = event.detail || {};
      if (!selectedTask?.id || String(payload.task_id) !== String(selectedTask.id)) return;
      if (payload.role !== "EMPLOYEE") return;
      setTypingUsers([payload.name || "Employee"]);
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

  async function deleteTask(task) {
    const confirmed = await alert.confirm("Delete task?", `"${task.title}" will be removed permanently.`, "Delete Task");
    if (!confirmed) return;
    try {
      await api.delete(`/admin/tasks/${task.id}/`);
      await alert.success("Task deleted", "The task was removed successfully.");
      load();
    } catch (err) {
      alert.error("Delete failed", err.message || "Could not delete the task.");
    }
  }

  async function sendBacklogTask(task) {
    const confirmed = await alert.confirm("Send task?", `"${task.title}" will move to active tasks and notify the assigned employee.`, "Send Task");
    if (!confirmed) return;
    try {
      await api.post(`/admin/tasks/${task.id}/send/`, {});
      await alert.success("Task sent", "The task is now visible in the employee task bucket.");
      load();
    } catch (err) {
      alert.error("Send failed", err.message || "Could not send this task.");
    }
  }

  async function moveTaskToBacklog(task) {
    const confirmed = await alert.confirm("Move to backlog?", `"${task.title}" will be removed from the employee task bucket and the employee will be notified.`, "Move to Backlog");
    if (!confirmed) return;
    try {
      await api.post(`/admin/tasks/${task.id}/move-backlog/`, {});
      await alert.success("Moved to backlog", "The task was removed from active employee tasks.");
      load();
    } catch (err) {
      alert.error("Move failed", err.message || "Could not move this task to backlog.");
    }
  }

  async function postComment(id, options = {}) {
    if (options.alreadyPosted) {
      const postedComment = options.comment || null;
      setSelectedTask((current) => current?.id === id ? mergeTaskComment(current, postedComment) : current);
      load().then((nextTasks) => {
        setSelectedTask((current) => {
          if (!current || current.id !== id) return current;
          return nextTasks.find((task) => task.id === id) || current;
        });
      }).catch(() => {});
      return;
    }
    if (savingComment || !comment.trim()) return;
    setSavingComment(true);
    try {
      await api.post(`/admin/tasks/${id}/comments/`, { comment: comment.trim() });
      setComment("");
      const nextTasks = await load();
      setSelectedTask(nextTasks.find((task) => task.id === id) || null);
    } catch (err) {
      alert.error("Reply failed", err.message || "Could not post reply.");
    } finally {
      setSavingComment(false);
    }
  }

  function taskLink(task) {
    return `${window.location.origin}/admin/tasks?task=${task.id}`;
  }

  async function copyTaskLink(task) {
    if (!task?.id) return;
    try {
      await navigator.clipboard.writeText(taskLink(task));
      alert.success("Task link copied", "The direct task link is ready to paste.");
    } catch {
      alert.error("Copy failed", "Your browser blocked clipboard access.");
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
    try {
      const res = await api.get(`/admin/tasks/${task.id}/`);
      setSelectedTask(res?.data || task);
      setComment("");
    } catch (err) {
      alert.error("Task unavailable", err.message || "Could not open this task.");
      setSelectedTask(task);
      setComment("");
    }
  }

  return (
    <>
      <PageHeader
        eyebrow="Operations"
        title={isBacklog ? "Backlog" : "Tasks"}
        description={isBacklog ? "Plan future implementation work and send it to employees only when it is ready." : "Assign work, follow status changes, and spot blockers quickly."}
        actions={<Link className="btn-primary" to={isBacklog ? "/admin/tasks/backlog/create" : "/admin/tasks/create"}><Plus size={16} /> {isBacklog ? "Create Backlog Task" : "Assign Task"}</Link>}
      />
      <div className="panel mb-4 grid gap-3 p-4 md:grid-cols-3 xl:grid-cols-7">
        <input className="field xl:col-span-2" placeholder="Search title or description" value={filters.search} onChange={(e) => setFilters({ ...filters, search: e.target.value })} />
        <select className="field" value={filters.employee} onChange={(e) => setFilters({ ...filters, employee: e.target.value })}>
          <option value="">All Employees</option>
          {employees.map((employee) => <option key={employee.id} value={employee.id}>{employee.full_name}</option>)}
        </select>
        <select className="field" value={filters.project} onChange={(e) => setFilters({ ...filters, project: e.target.value, team: "" })}>
          <option value="">All Projects</option>
          {projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}
        </select>
        <select className="field" value={filters.team} onChange={(e) => setFilters({ ...filters, team: e.target.value })}>
          <option value="">All Teams</option>
          {teams.filter((team) => !filters.project || String(team.project) === String(filters.project)).map((team) => <option key={team.id} value={team.id}>{team.name}</option>)}
        </select>
        <select className="field" value={filters.status} onChange={(e) => setFilters({ ...filters, status: e.target.value })}>
          <option value="">All Statuses</option>{TASK_STATUS_OPTIONS.map((status) => <option key={status}>{status}</option>)}
        </select>
        <select className="field" value={filters.priority} onChange={(e) => setFilters({ ...filters, priority: e.target.value })}>
          <option value="">All Priorities</option><option>LOW</option><option>MEDIUM</option><option>HIGH</option><option>URGENT</option>
        </select>
        <div className="flex gap-2">
          <button className="btn-secondary" onClick={() => { const next = { search: "", employee: "", project: "", team: "", status: "", priority: "", page_size: PAGE_SIZE }; setFilters(next); }} title="Reset filters"><RotateCcw size={16} /></button>
        </div>
      </div>
      <div className="panel overflow-hidden">
        {tasks.length ? (
          <div>
            <div className="task-list-header">
              <span>Task</span>
              <span>Assignment</span>
              <span>Status</span>
              <span>Actions</span>
            </div>
            <div className="task-list">
              {tasks.map((t) => {
                const isExpanded = Boolean(expandedTitles[t.id]);
                const isLongTitle = (t.title || "").length > TITLE_PREVIEW_LIMIT;
                    const labelTexts = taskLabelTexts(t);
                return (
                  <article key={t.id} className="task-list-item">
                    <div className="task-list-title">
                      <div className="mb-2 flex flex-wrap items-center gap-2 text-xs font-black text-slate-500">
                        <span>TASK-{t.id}</span>
                        {labelTexts.map((labelText) => <span key={labelText} className={`task-label-badge ${taskLabelTone[labelText.replaceAll(" ", "_").toUpperCase()] || "bg-slate-100 text-slate-700 ring-1 ring-slate-200"}`}>{labelText}</span>)}
                      </div>
                      <h3>{isExpanded ? t.title : shortTitle(t.title)}</h3>
                      {isLongTitle && (
                        <button
                          type="button"
                          className="task-read-more"
                          onClick={() => setExpandedTitles((current) => ({ ...current, [t.id]: !current[t.id] }))}
                        >
                          {isExpanded ? "Show less" : "Read more"}
                        </button>
                      )}
                    </div>

                    <div className="task-list-meta">
                      <div>
                        <span>Project</span>
                        <strong>{t.project_name || "No project"}</strong>
                      </div>
                      <div>
                        <span>Employee</span>
                        <strong>{t.employee_detail?.full_name || "-"}</strong>
                      </div>
                    </div>

                    <div className="task-list-status">
                      <div className="flex flex-wrap gap-2">
                        <StatusBadge value={t.priority} />
                        <StatusBadge value={t.status} />
                      </div>
                      <div className="task-list-small">
                        <span>Due: {t.due_date || "-"}</span>
                        <span>
                          Comments: {t.comments_count || 0}
                          {t.unread_comments_count > 0 && <b>{t.unread_comments_count}</b>}
                        </span>
                      </div>
                    </div>

                    <div className="task-list-actions">
                      <button className="btn-secondary" onClick={() => openTaskDetail(t)} title="View task and comments"><Eye size={15} /></button>
                      <Link className="btn-secondary" to={`/admin/tasks/${t.id}/edit`} title="Edit task"><Edit size={15} /></Link>
                      {isBacklog ? (
                        <button className="btn-primary" onClick={() => sendBacklogTask(t)} title="Send to employee tasks"><Send size={15} /></button>
                      ) : (
                        <button className="btn-secondary" onClick={() => moveTaskToBacklog(t)} title="Move to backlog"><Archive size={15} /></button>
                      )}
                      <button className="btn-danger" onClick={() => deleteTask(t)} title="Delete task"><Trash2 size={15} /></button>
                    </div>
                  </article>
                );
              })}
            </div>
            <PaginationControls page={taskPage} onPrevious={() => load(taskPage.previous, {})} onNext={() => load(taskPage.next, {})} onPageChange={(nextPage) => load(getPageUrl(taskPage, nextPage), {})} />
          </div>
        ) : (
          <EmptyState title={isBacklog ? "No backlog tasks found" : "No tasks found"} message={isBacklog ? "Create future implementation work here before sending it to employees." : "Assign a task or select a different status filter."} action={<Link className="btn-primary" to={isBacklog ? "/admin/tasks/backlog/create" : "/admin/tasks/create"}>{isBacklog ? "Create Backlog Task" : "Assign Task"}</Link>} />
        )}
      </div>
      <TaskDiscussionModal
        task={selectedTask}
        saving={savingComment}
        typingUsers={typingUsers}
        onTyping={sendTyping}
        onClose={() => setSelectedTask(null)}
        onSubmit={postComment}
        onCopyLink={copyTaskLink}
        onShareTask={shareTask}
      />
    </>
  );
}
