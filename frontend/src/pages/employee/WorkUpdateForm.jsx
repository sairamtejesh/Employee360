import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Loader2, Save } from "lucide-react";
import api from "../../api/client.js";
import { getList } from "../../api/response.js";
import PageHeader from "../../components/PageHeader.jsx";
import useAsyncAction from "../../hooks/useAsyncAction.js";
import useNetworkStatus from "../../hooks/useNetworkStatus.js";
import { compactText, trimValue } from "../../utils/validation.js";

const DRAFT_KEY = "employee360_work_update_draft";

export default function WorkUpdateForm() {
  const navigate = useNavigate();
  const [tasks, setTasks] = useState([]);
  const [loadError, setLoadError] = useState("");
  const [form, setForm] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem(DRAFT_KEY) || "null") || {
        task: "",
        work_date: new Date().toISOString().slice(0, 10),
        title: "",
        description: "",
        status: "IN_PROGRESS",
        time_spent_minutes: 0,
        remarks: "",
      };
    } catch {
      return { task: "", work_date: new Date().toISOString().slice(0, 10), title: "", description: "", status: "IN_PROGRESS", time_spent_minutes: 0, remarks: "" };
    }
  });
  const online = useNetworkStatus();

  useEffect(() => {
    api.get("/employee/tasks/", { params: { page_size: 200 } })
      .then((res) => setTasks(getList(res)))
      .catch((err) => setLoadError(err.message || "Could not load tasks."));
  }, []);

  useEffect(() => {
    localStorage.setItem(DRAFT_KEY, JSON.stringify(form));
  }, [form]);

  const validationError = useMemo(() => {
    if (!trimValue(form.work_date)) return "Select a work date.";
    if (!trimValue(form.title)) return "Enter a title.";
    if (trimValue(form.title).length < 3) return "Title must be at least 3 characters.";
    if (!trimValue(form.description)) return "Enter a description.";
    if (trimValue(form.description).length < 10) return "Description must be at least 10 characters.";
    if (Number(form.time_spent_minutes) < 0) return "Time spent cannot be negative.";
    if (Number(form.time_spent_minutes) > 1440) return "Time spent cannot exceed 1440 minutes.";
    return "";
  }, [form]);

  const saveUpdate = useCallback(async () => {
    if (validationError) throw { message: validationError };
    if (!online) throw { message: "No internet connection. Your draft is saved on this device." };
    const payload = {
      ...form,
      task: form.task || null,
      title: compactText(form.title, 160),
      description: trimValue(form.description).slice(0, 5000),
      remarks: trimValue(form.remarks).slice(0, 1000),
      time_spent_minutes: Number(form.time_spent_minutes || 0),
    };
    await api.post("/employee/work-updates/", payload);
    localStorage.removeItem(DRAFT_KEY);
    navigate("/employee/work-updates");
  }, [form, navigate, online, validationError]);

  const { run: submitUpdate, loading, error } = useAsyncAction(saveUpdate);

  async function submit(e) {
    e.preventDefault();
    submitUpdate().catch(() => {});
  }

  return (
    <>
    <PageHeader eyebrow="Daily log" title="Create Work Update" description="Summarize what you worked on, connect it to a task if needed, and record time spent." />
    <form onSubmit={submit} className="panel max-w-3xl p-5">
      <div className="grid gap-3">
        {loadError && <div className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm font-semibold text-amber-700">{loadError}</div>}
        {!online && <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm font-semibold text-accent">Offline. Your draft is saved locally and can be submitted after reconnecting.</div>}
        <select className="field" value={form.task} onChange={(e) => setForm({ ...form, task: e.target.value })}>
          <option value="">No linked task</option>
          {tasks.map((t) => <option key={t.id} value={t.id}>{t.title}</option>)}
        </select>
        <input className="field" type="date" value={form.work_date} onChange={(e) => setForm({ ...form, work_date: e.target.value })} required />
        <input className="field" placeholder="Title" maxLength={160} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} required />
        <textarea className="field min-h-32" placeholder="Description" maxLength={5000} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} required />
        <div className="grid gap-3 md:grid-cols-2">
          <select className="field" value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })}><option>PENDING</option><option>IN_PROGRESS</option><option>COMPLETED</option><option>BLOCKED</option></select>
          <input className="field" type="number" min="0" max="1440" value={form.time_spent_minutes} onChange={(e) => setForm({ ...form, time_spent_minutes: Number(e.target.value) })} />
        </div>
        <textarea className="field" placeholder="Remarks" maxLength={1000} value={form.remarks} onChange={(e) => setForm({ ...form, remarks: e.target.value })} />
      </div>
      {(validationError || error) && <p className="mt-3 text-sm font-semibold text-accent">{error || validationError}</p>}
      <button className="btn-primary mt-4" disabled={loading || Boolean(validationError) || !online}>
        {loading ? <Loader2 size={16} className="animate-spin" /> : <Save size={16} />}
        {loading ? "Submitting..." : "Submit Update"}
      </button>
    </form>
    </>
  );
}
