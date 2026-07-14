import { useEffect, useState } from "react";
import { Download, Edit, FileText, Plus, Save, Search, Trash2, X } from "lucide-react";
import api from "../../api/client.js";
import { getList, getPageInfo, getPageUrl } from "../../api/response.js";
import EmptyState from "../../components/EmptyState.jsx";
import PageHeader from "../../components/PageHeader.jsx";
import PaginationControls from "../../components/PaginationControls.jsx";
import StatusBadge from "../../components/StatusBadge.jsx";
import { useSweetAlert } from "../../components/SweetAlertProvider.jsx";

const PAGE_SIZE = 10;
const categories = [
  ["", "All categories"],
  ["HR", "HR Policy"],
  ["ATTENDANCE", "Attendance"],
  ["LEAVE", "Leave & WFH"],
  ["SECURITY", "Security"],
  ["PAYROLL", "Payroll"],
  ["GENERAL", "General"],
];
const emptyForm = { title: "", category: "HR", summary: "", content: "", published_on: "", is_active: true, remove_attachment: false };

function formDataFrom(form, attachment) {
  const data = new FormData();
  data.append("title", form.title);
  data.append("category", form.category);
  data.append("summary", form.summary);
  data.append("content", form.content);
  data.append("is_active", String(Boolean(form.is_active)));
  if (form.published_on) data.append("published_on", form.published_on);
  if (form.remove_attachment) data.append("remove_attachment", "true");
  if (attachment) data.append("attachment", attachment);
  return data;
}

function formatDate(value) {
  if (!value) return "Not dated";
  return new Date(`${value}T00:00:00`).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}

export default function Policies() {
  const alert = useSweetAlert();
  const [policies, setPolicies] = useState([]);
  const [page, setPage] = useState({ count: 0, next: null, previous: null, hasNext: false, hasPrevious: false });
  const [filters, setFilters] = useState({ search: "", category: "", active: "", page_size: PAGE_SIZE });
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(emptyForm);
  const [attachment, setAttachment] = useState(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const load = (url = "/admin/policies/", params = filters) => api.get(url, { params }).then((response) => {
    setPolicies(getList(response));
    setPage(getPageInfo(response));
  });

  useEffect(() => { load(); }, []);

  function openEditor(policy = null) {
    setEditing(policy);
    setForm(policy ? {
      title: policy.title || "",
      category: policy.category || "HR",
      summary: policy.summary || "",
      content: policy.content || "",
      published_on: policy.published_on || "",
      is_active: Boolean(policy.is_active),
      remove_attachment: false,
    } : emptyForm);
    setAttachment(null);
    setError("");
    setModalOpen(true);
  }

  async function savePolicy(event) {
    event.preventDefault();
    setSaving(true);
    setError("");
    try {
      const data = formDataFrom(form, attachment);
      if (editing) await api.patch(`/admin/policies/${editing.id}/`, data);
      else await api.post("/admin/policies/", data);
      setModalOpen(false);
      setEditing(null);
      setForm(emptyForm);
      setAttachment(null);
      await load();
      await alert.success(editing ? "Policy updated" : "Policy created", "Employees can view the active policy.");
    } catch (err) {
      setError(err.message || "Could not save policy.");
    } finally {
      setSaving(false);
    }
  }

  async function deletePolicy(policy) {
    const confirmed = await alert.confirm("Delete policy?", `${policy.title} will be removed for employees.`, "Delete");
    if (!confirmed) return;
    try {
      await api.delete(`/admin/policies/${policy.id}/`);
      await load();
      await alert.success("Policy deleted", "The policy was removed.");
    } catch (err) {
      alert.error("Delete failed", err.message || "Could not delete policy.");
    }
  }

  return (
    <>
      <PageHeader
        eyebrow="HRM"
        title="Policies"
        description="Publish clear workplace policies for employees, with optional official attachments."
        actions={<button className="btn-primary" onClick={() => openEditor()}><Plus size={16} /> Add Policy</button>}
      />

      <div className="panel mb-4 grid gap-3 p-4 md:grid-cols-[minmax(0,1fr)_220px_160px_auto]">
        <input className="field" placeholder="Search policy title or content" value={filters.search} onChange={(event) => setFilters({ ...filters, search: event.target.value })} />
        <select className="field" value={filters.category} onChange={(event) => setFilters({ ...filters, category: event.target.value })}>
          {categories.map(([value, label]) => <option key={label} value={value}>{label}</option>)}
        </select>
        <select className="field" value={filters.active} onChange={(event) => setFilters({ ...filters, active: event.target.value })}>
          <option value="">All statuses</option>
          <option value="true">Active</option>
          <option value="false">Inactive</option>
        </select>
        <button className="btn-secondary !w-auto" onClick={() => load()}><Search size={16} /> Apply</button>
      </div>

      {policies.length ? (
        <div className="grid gap-4 lg:grid-cols-2">
          {policies.map((policy) => (
            <article key={policy.id} className="rounded-lg border border-line bg-white p-5 shadow-sm">
              <div className="flex items-start justify-between gap-4">
                <div className="flex min-w-0 items-start gap-3">
                  <div className="grid h-12 w-12 shrink-0 place-items-center rounded-md bg-emerald-50 text-brand ring-1 ring-emerald-100">
                    <FileText size={22} />
                  </div>
                  <div className="min-w-0">
                    <div className="flex flex-wrap gap-2">
                      <StatusBadge value={policy.category_label || policy.category} />
                      <StatusBadge value={policy.is_active ? "ACTIVE" : "INACTIVE"} />
                    </div>
                    <h2 className="mt-2 break-words text-xl font-black text-ink">{policy.title}</h2>
                    <div className="mt-1 text-xs font-bold uppercase text-slate-400">{formatDate(policy.published_on)}</div>
                  </div>
                </div>
                <div className="flex shrink-0 gap-1">
                  <button className="btn-secondary !min-h-9 !w-9 !p-2" onClick={() => openEditor(policy)} title="Edit policy"><Edit size={15} /></button>
                  <button className="btn-danger !min-h-9 !w-9 !p-2" onClick={() => deletePolicy(policy)} title="Delete policy"><Trash2 size={15} /></button>
                </div>
              </div>
              {policy.summary && <p className="mt-4 text-sm font-semibold leading-6 text-slate-600">{policy.summary}</p>}
              <div className="mt-4 max-h-40 overflow-hidden whitespace-pre-line rounded-md border border-line bg-slate-50 p-4 text-sm leading-6 text-slate-700">
                {policy.content}
              </div>
              {policy.attachment_url && (
                <a className="btn-secondary mt-4 !w-auto" href={policy.attachment_url} target="_blank" rel="noreferrer">
                  <Download size={16} /> View Attachment
                </a>
              )}
            </article>
          ))}
        </div>
      ) : (
        <EmptyState title="No policies published" message="Create the first HR policy and make it visible to employees." action={<button className="btn-primary" onClick={() => openEditor()}>Add Policy</button>} />
      )}
      <PaginationControls page={page} onPrevious={() => load(page.previous, {})} onNext={() => load(page.next, {})} onPageChange={(nextPage) => load(getPageUrl(page, nextPage), {})} className="mt-4 rounded-lg border border-line" />

      {modalOpen && (
        <div className="modal-backdrop">
          <form onSubmit={savePolicy} className="modal-card max-w-3xl">
            <div className="flex items-start justify-between gap-3 border-b border-line p-4">
              <div>
                <div className="text-xs font-black uppercase text-brand">Policy</div>
                <h2 className="mt-1 text-xl font-black text-ink">{editing ? "Edit Policy" : "Add Policy"}</h2>
              </div>
              <button type="button" className="btn-secondary !w-auto" onClick={() => setModalOpen(false)} aria-label="Close policy editor"><X size={18} /></button>
            </div>
            <div className="modal-body grid gap-4 p-4 sm:grid-cols-2">
              <label className="block sm:col-span-2"><span className="mb-1 block text-sm font-semibold text-slate-600">Policy title</span><input className="field" value={form.title} onChange={(event) => setForm({ ...form, title: event.target.value })} required /></label>
              <label className="block"><span className="mb-1 block text-sm font-semibold text-slate-600">Category</span><select className="field" value={form.category} onChange={(event) => setForm({ ...form, category: event.target.value })}>{categories.filter(([value]) => value).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
              <label className="block"><span className="mb-1 block text-sm font-semibold text-slate-600">Published on</span><input className="field" type="date" value={form.published_on} onChange={(event) => setForm({ ...form, published_on: event.target.value })} /></label>
              <label className="block sm:col-span-2"><span className="mb-1 block text-sm font-semibold text-slate-600">Summary</span><input className="field" value={form.summary} onChange={(event) => setForm({ ...form, summary: event.target.value })} maxLength={280} /></label>
              <label className="block sm:col-span-2"><span className="mb-1 block text-sm font-semibold text-slate-600">Policy details</span><textarea className="field min-h-52 resize-y leading-6" value={form.content} onChange={(event) => setForm({ ...form, content: event.target.value })} required /></label>
              <label className="block sm:col-span-2"><span className="mb-1 block text-sm font-semibold text-slate-600">Attachment</span><input className="field" type="file" accept=".pdf,.doc,.docx,image/jpeg,image/png,image/webp" onChange={(event) => setAttachment(event.target.files?.[0] || null)} /></label>
              {editing?.attachment_url && <label className="flex items-center gap-2 text-sm font-semibold text-slate-600 sm:col-span-2"><input type="checkbox" checked={form.remove_attachment} onChange={(event) => setForm({ ...form, remove_attachment: event.target.checked })} /> Remove current attachment</label>}
              <label className="flex items-center gap-2 text-sm font-semibold text-slate-600"><input type="checkbox" checked={form.is_active} onChange={(event) => setForm({ ...form, is_active: event.target.checked })} /> Visible to employees</label>
              {error && <div className="rounded-md bg-red-50 p-3 text-sm font-semibold text-red-700 sm:col-span-2">{error}</div>}
            </div>
            <div className="modal-actions">
              <button type="button" className="btn-secondary !w-auto" onClick={() => setModalOpen(false)}>Cancel</button>
              <button type="submit" className="btn-primary !w-auto" disabled={saving}><Save size={16} /> {saving ? "Saving" : "Save Policy"}</button>
            </div>
          </form>
        </div>
      )}
    </>
  );
}
