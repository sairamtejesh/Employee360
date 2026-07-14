import { useCallback, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Loader2, Save } from "lucide-react";
import api from "../../api/client.js";
import PageHeader from "../../components/PageHeader.jsx";
import ProjectIcon from "../../components/ProjectIcon.jsx";
import { useSweetAlert } from "../../components/SweetAlertProvider.jsx";
import useAsyncAction from "../../hooks/useAsyncAction.js";
import { compactText, trimValue } from "../../utils/validation.js";

const empty = { name: "", code: "", client_name: "", description: "", status: "PLANNING", priority: "MEDIUM", start_date: "", end_date: "", image_url: "" };

export default function ProjectForm() {
  const { id } = useParams();
  const navigate = useNavigate();
  const alert = useSweetAlert();
  const [form, setForm] = useState(empty);
  const [iconFile, setIconFile] = useState(null);
  const [iconPreview, setIconPreview] = useState("");

  useEffect(() => {
    if (!id) return;
    api.get(`/admin/projects/${id}/`).then((res) => setForm({
      name: res.data.name || "",
      code: res.data.code || "",
      client_name: res.data.client_name || "",
      description: res.data.description || "",
      status: res.data.status || "PLANNING",
      priority: res.data.priority || "MEDIUM",
      start_date: res.data.start_date || "",
      end_date: res.data.end_date || "",
      image_url: res.data.image_url || ""
    }));
  }, [id]);

  useEffect(() => {
    if (!iconFile) {
      setIconPreview("");
      return undefined;
    }
    const nextPreview = URL.createObjectURL(iconFile);
    setIconPreview(nextPreview);
    return () => URL.revokeObjectURL(nextPreview);
  }, [iconFile]);

  const saveProject = useCallback(async () => {
    const payload = {
      ...form,
      name: compactText(form.name, 180),
      code: trimValue(form.code).toUpperCase(),
      client_name: compactText(form.client_name, 150),
      description: trimValue(form.description).slice(0, 5000),
      start_date: form.start_date || null,
      end_date: form.end_date || null,
    };
    if (!payload.name || !payload.code) throw { message: "Project name and code are required." };
    if (payload.start_date && payload.end_date && payload.end_date < payload.start_date) {
      throw { message: "End date cannot be before start date." };
    }
    const data = new FormData();
    Object.entries(payload).forEach(([key, value]) => {
      if (key === "image_url") return;
      data.append(key, value ?? "");
    });
    if (iconFile) data.append("image", iconFile);
    try {
      const config = { headers: { "Content-Type": "multipart/form-data" } };
      if (id) await api.put(`/admin/projects/${id}/`, data, config);
      else await api.post("/admin/projects/", data, config);
      await alert.success(id ? "Project updated" : "Project created", "Project details were saved successfully.");
      navigate("/admin/projects");
    } catch (err) {
      const message = err.message || "Could not save project.";
      alert.error("Project not saved", message);
      throw err;
    }
  }, [alert, form, iconFile, id, navigate]);

  const { run: runSave, loading: saving, error } = useAsyncAction(saveProject);

  async function submit(e) {
    e.preventDefault();
    runSave().catch(() => {});
  }

  return (
    <>
      <PageHeader eyebrow="Software delivery" title={id ? "Edit Project" : "Create Project"} description="Define the project, client, target dates, priority, and delivery status." />
      <form onSubmit={submit} className="panel max-w-4xl p-5">
        <div className="mb-5 flex flex-wrap items-center gap-4 rounded-md border border-line bg-slate-50 p-4">
          <ProjectIcon project={{ ...form, image_url: iconPreview || form.image_url }} size="lg" />
          <div className="min-w-0 flex-1">
            <label className="block text-sm font-semibold text-slate-700">
              Project icon <span className="text-xs font-bold text-slate-400">Optional</span>
              <input
                className="field mt-2"
                disabled={saving}
                type="file"
                accept="image/png,image/jpeg,image/webp,image/svg+xml"
                onChange={(event) => setIconFile(event.target.files?.[0] || null)}
              />
            </label>
            <p className="mt-2 text-xs font-semibold text-slate-500">Use a square PNG, JPG, WebP, or SVG up to 2 MB.</p>
          </div>
          {iconFile && (
            <button className="btn-secondary !w-auto" type="button" disabled={saving} onClick={() => setIconFile(null)}>
              Remove selected icon
            </button>
          )}
        </div>
        <div className="grid gap-3 md:grid-cols-2">
          <input className="field" disabled={saving} placeholder="Project name" maxLength={180} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
          <input className="field" disabled={saving} placeholder="Project code" maxLength={40} value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value.toUpperCase() })} required />
          <input className="field" disabled={saving} placeholder="Client name" maxLength={150} value={form.client_name} onChange={(e) => setForm({ ...form, client_name: e.target.value })} />
          <select className="field" disabled={saving} value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })}><option>PLANNING</option><option>ACTIVE</option><option>ON_HOLD</option><option>COMPLETED</option><option>CANCELLED</option></select>
          <select className="field" disabled={saving} value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value })}><option>LOW</option><option>MEDIUM</option><option>HIGH</option><option>URGENT</option></select>
          <input className="field" disabled={saving} type="date" value={form.start_date} onChange={(e) => setForm({ ...form, start_date: e.target.value })} />
          <input className="field" disabled={saving} type="date" value={form.end_date} onChange={(e) => setForm({ ...form, end_date: e.target.value })} />
          <textarea className="field min-h-32 md:col-span-2" disabled={saving} maxLength={5000} placeholder="Project description" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
        </div>
        {error && <p className="mt-3 text-sm text-accent">{error}</p>}
        <button className="btn-primary mt-4" disabled={saving}>
          {saving ? <Loader2 size={16} className="animate-spin" /> : <Save size={16} />}
          {saving ? "Saving..." : "Save Project"}
        </button>
      </form>
    </>
  );
}
