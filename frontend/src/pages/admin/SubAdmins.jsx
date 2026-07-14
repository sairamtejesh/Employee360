import { useEffect, useMemo, useState } from "react";
import { Edit, Plus, Search, ShieldCheck, Trash2, X } from "lucide-react";
import api from "../../api/client.js";
import { getList, getPageInfo, getPageUrl } from "../../api/response.js";
import EmptyState from "../../components/EmptyState.jsx";
import PageHeader from "../../components/PageHeader.jsx";
import PaginationControls from "../../components/PaginationControls.jsx";
import StatusBadge from "../../components/StatusBadge.jsx";
import { useSweetAlert } from "../../components/SweetAlertProvider.jsx";

const screenOptions = [
  ["dashboard", "Dashboard"],
  ["projects", "Projects"],
  ["teams", "Teams"],
  {
    label: "HRM",
    options: [
      ["employees", "Employees"],
      ["attendance", "Attendance"],
      ["policies", "Policies"],
      ["holidays", "Holiday Calendar"],
      ["leave_requests", "Leave & WFH"],
      ["payroll", "Payroll"],
      ["assets", "Assets"],
      ["cafeteria", "Cafeteria"],
    ],
  },
  ["tasks", "Tasks"],
  ["work_updates", "Work Updates"],
  ["reports", "Reports"],
  {
    label: "Settings",
    options: [
      ["email_settings", "Email Settings"],
      ["cafeteria_settings", "Cafeteria Settings"],
      ["global_settings", "Global Settings"],
    ],
  },
  ["sub_admins", "Sub Admins"],
];

const emptyForm = { full_name: "", email: "", mobile: "", role: "SUB_ADMIN", permitted_screens: ["dashboard"], team_access: [], is_active: true };

export default function SubAdmins() {
  const alert = useSweetAlert();
  const [subAdmins, setSubAdmins] = useState([]);
  const [page, setPage] = useState({ count: 0, next: null, previous: null, hasNext: false, hasPrevious: false });
  const [search, setSearch] = useState("");
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(emptyForm);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [departments, setDepartments] = useState([]);

  const selectedScreens = useMemo(() => new Set(form.permitted_screens), [form.permitted_screens]);
  const selectedDepartments = useMemo(() => new Set(form.team_access || []), [form.team_access]);
  const departmentNames = useMemo(() => departments.map((item) => item.name).filter(Boolean), [departments]);
  const load = (url = "/admin/sub-admins/", params = { search }) => api.get(url, { params }).then((res) => {
    setSubAdmins(getList(res));
    setPage(getPageInfo(res));
  });

  useEffect(() => {
    load();
    api.get("/admin/employees/departments/", { params: { active: true } }).then((res) => setDepartments(res.data || [])).catch(() => setDepartments([]));
  }, []);

  function freshEmptyForm() {
    return { ...emptyForm, team_access: departmentNames };
  }

  function openForm(subAdmin = null) {
    setModalOpen(true);
    setEditing(subAdmin);
    setError("");
    setForm(subAdmin ? {
      full_name: subAdmin.full_name || "",
      email: subAdmin.email || "",
      mobile: subAdmin.mobile || "",
      role: subAdmin.role || "SUB_ADMIN",
      permitted_screens: subAdmin.permitted_screens?.length ? subAdmin.permitted_screens : ["dashboard"],
      team_access: subAdmin.team_access?.length ? subAdmin.team_access : departmentNames,
      is_active: Boolean(subAdmin.is_active),
    } : freshEmptyForm());
  }

  function toggleScreen(screen) {
    const next = selectedScreens.has(screen)
      ? form.permitted_screens.filter((item) => item !== screen)
      : [...form.permitted_screens, screen];
    setForm({ ...form, permitted_screens: next });
  }

  function toggleDepartment(department) {
    const next = selectedDepartments.has(department)
      ? (form.team_access || []).filter((item) => item !== department)
      : [...(form.team_access || []), department];
    setForm({ ...form, team_access: next });
  }

  async function save(e) {
    e.preventDefault();
    setSaving(true);
    setError("");
    try {
      if (editing) {
        await api.put(`/admin/sub-admins/${editing.id}/`, form);
      } else {
        await api.post("/admin/sub-admins/", form);
      }
      await alert.success(editing ? "Admin access updated" : "Admin access created", "Login access has been saved.");
      setModalOpen(false);
      setEditing(null);
      setForm(freshEmptyForm());
      load();
    } catch (err) {
      setError(err.message || "Could not save sub admin.");
    } finally {
      setSaving(false);
    }
  }

  async function deleteSubAdmin(subAdmin) {
    const confirmed = await alert.confirm("Delete admin access permanently?", `${subAdmin.full_name} and related admin data will be permanently deleted.`, "Delete");
    if (!confirmed) return;
    try {
      await api.delete(`/admin/sub-admins/${subAdmin.id}/`);
      await alert.success("Admin access deleted", "The account and related data were permanently removed.");
      load();
    } catch (err) {
      alert.error("Delete failed", err.message || "Could not delete sub admin.");
    }
  }

  return (
    <>
      <PageHeader
        eyebrow="Access"
        title="Admin Access"
        description="Create full admins or limited subadmins for the admin panel."
        actions={<button className="btn-primary" onClick={() => openForm()}><Plus size={16} /> Create Admin</button>}
      />

      <div className="panel mb-4 grid gap-3 p-4 md:grid-cols-[1fr_auto]">
        <input className="field" placeholder="Search name or email" value={search} onChange={(e) => setSearch(e.target.value)} />
        <button className="btn-secondary" onClick={load}><Search size={16} /> Search</button>
      </div>

      <div className="panel overflow-hidden">
        {subAdmins.length ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="table-head">
                <tr><th className="p-3">Name</th><th>Email</th><th>Role</th><th>Status</th><th>Actions</th></tr>
              </thead>
              <tbody>
                {subAdmins.map((subAdmin) => (
                  <tr key={subAdmin.id} className="table-row">
                    <td className="p-3 font-medium">{subAdmin.full_name}</td>
                    <td>{subAdmin.email}</td>
                    <td><StatusBadge value={subAdmin.role === "ADMIN" ? "FULL ADMIN" : "SUB ADMIN"} /></td>
                    <td><StatusBadge value={subAdmin.is_active ? "ACTIVE" : "INACTIVE"} /></td>
                    <td>
                      <div className="flex gap-2">
                        <button className="btn-secondary" onClick={() => openForm(subAdmin)} title="Edit sub admin"><Edit size={15} /></button>
                        <button className="btn-danger" onClick={() => deleteSubAdmin(subAdmin)} disabled={!subAdmin.is_active} title="Delete sub admin permanently"><Trash2 size={15} /></button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <PaginationControls page={page} onPrevious={() => load(page.previous, {})} onNext={() => load(page.next, {})} onPageChange={(nextPage) => load(getPageUrl(page, nextPage), {})} />
          </div>
        ) : (
          <EmptyState title="No admin access found" message="Create a full admin or a limited subadmin." action={<button className="btn-primary" onClick={() => openForm()}>Create Admin</button>} />
        )}
      </div>

      {modalOpen && (
        <div className="modal-backdrop bg-ink/60">
          <form onSubmit={save} className="modal-card max-w-3xl">
            <div className="flex items-start justify-between gap-3 border-b border-line p-4">
              <div>
                <div className="flex items-center gap-2 text-xs font-bold uppercase text-brand"><ShieldCheck size={16} /> Access control</div>
                <h2 className="mt-1 text-xl font-black text-ink">{editing ? "Edit Admin Access" : "Create Admin Access"}</h2>
              </div>
              <button type="button" className="btn-secondary !w-auto" onClick={() => { setModalOpen(false); setEditing(null); setForm(freshEmptyForm()); }}><X size={18} /></button>
            </div>
            <div className="modal-body grid gap-4 p-4 md:grid-cols-2">
              <label className="block">
                <span className="mb-1 block text-sm font-semibold text-slate-600">Full Name</span>
                <input className="field" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} required />
              </label>
              <label className="block">
                <span className="mb-1 block text-sm font-semibold text-slate-600">Email</span>
                <input className="field" type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} required />
              </label>
              <label className="block">
                <span className="mb-1 block text-sm font-semibold text-slate-600">Mobile</span>
                <input className="field" value={form.mobile} onChange={(e) => setForm({ ...form, mobile: e.target.value })} />
              </label>
              <label className="block">
                <span className="mb-1 block text-sm font-semibold text-slate-600">Access Type</span>
                <select className="field" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
                  <option value="ADMIN">Admin - full control</option>
                  <option value="SUB_ADMIN">Sub Admin - selected screens</option>
                </select>
              </label>
              <label className="flex items-center gap-2 pt-7 text-sm font-semibold text-slate-600">
                <input type="checkbox" checked={form.is_active} onChange={(e) => setForm({ ...form, is_active: e.target.checked })} />
                Active login
              </label>
              {form.role === "SUB_ADMIN" && <div className="md:col-span-2">
                <div className="mb-2 text-sm font-semibold text-slate-600">Menu Access</div>
                <div className="grid gap-2 sm:grid-cols-2 md:grid-cols-4">
                  {screenOptions.map((option) => Array.isArray(option) ? (
                    <label key={option[0]} className="flex items-center gap-2 rounded-md border border-line p-3 text-sm font-semibold text-slate-600">
                      <input type="checkbox" checked={selectedScreens.has(option[0])} onChange={() => toggleScreen(option[0])} />
                      {option[1]}
                    </label>
                  ) : (
                    <div key={option.label} className="rounded-md border border-line p-3 sm:col-span-2 md:col-span-4">
                      <div className="mb-3 text-xs font-black uppercase text-slate-400">{option.label}</div>
                      <div className="grid gap-2 sm:grid-cols-2 md:grid-cols-4">
                        {option.options.map(([key, label]) => (
                          <label key={key} className="flex items-center gap-2 rounded-md border border-line bg-slate-50 p-3 text-sm font-semibold text-slate-600">
                            <input type="checkbox" checked={selectedScreens.has(key)} onChange={() => toggleScreen(key)} />
                            {label}
                          </label>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              </div>}
              {form.role === "SUB_ADMIN" && <div className="md:col-span-2">
                <div className="mb-2 text-sm font-semibold text-slate-600">Department Access</div>
                <div className="grid gap-2 sm:grid-cols-3">
                  {departmentNames.map((department) => (
                    <label key={department} className="flex items-center gap-2 rounded-md border border-line p-3 text-sm font-semibold text-slate-600">
                      <input type="checkbox" checked={selectedDepartments.has(department)} onChange={() => toggleDepartment(department)} />
                      {department}
                    </label>
                  ))}
                  {!departmentNames.length && <div className="rounded-md border border-dashed border-line p-3 text-sm font-semibold text-slate-500 sm:col-span-3">Create departments in HRM before assigning subadmin access.</div>}
                </div>
              </div>}
              {error && <p className="md:col-span-2 text-sm font-semibold text-accent">{error}</p>}
            </div>
            <div className="modal-actions">
              <button type="button" className="btn-secondary" onClick={() => { setModalOpen(false); setEditing(null); setForm(freshEmptyForm()); }}>Cancel</button>
              <button className="btn-primary" disabled={saving}>{saving ? "Saving..." : "Save Admin Access"}</button>
            </div>
          </form>
        </div>
      )}
    </>
  );
}
