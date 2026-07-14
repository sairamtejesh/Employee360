import { useCallback, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Loader2, Plus, Save } from "lucide-react";
import api from "../../api/client.js";
import PageHeader from "../../components/PageHeader.jsx";
import { useSweetAlert } from "../../components/SweetAlertProvider.jsx";
import useAsyncAction from "../../hooks/useAsyncAction.js";
import { normalizeCCode, trimValue } from "../../utils/validation.js";
import { EMPLOYEE_COPILOT_ENABLED } from "../../config/features.js";

const employeeMenuOptions = [
  ["dashboard", "Dashboard"],
  ...(EMPLOYEE_COPILOT_ENABLED ? [["copilot", "Employee Copilot"]] : []),
  ["projects", "Projects"],
  ["tasks", "Tasks"],
  ["work_updates", "Work Updates"],
  ["attendance", "Attendance"],
  ["policies", "Policies"],
  ["cafeteria", "Cafeteria"],
  ["leave_requests", "Leave & WFH"],
  ["payslips", "Payslips"],
  ["assets", "My Assets"],
  ["holidays", "Holiday Calendar"],
  ["notifications", "Notifications"],
  ["profile", "Profile"],
];

const defaultEmployeeMenus = employeeMenuOptions.map(([value]) => value);

const empty = {
  c_code: "",
  full_name: "",
  email: "",
  mobile: "",
  department: "",
  designation: "",
  joining_date: "",
  probation_period_weeks: 0,
  probation_end_date: "",
  is_employee_probation_completed: false,
  is_intern: false,
  permitted_screens: defaultEmployeeMenus,
};

export default function EmployeeForm() {
  const { id } = useParams();
  const navigate = useNavigate();
  const alert = useSweetAlert();
  const [form, setForm] = useState(empty);
  const [departments, setDepartments] = useState([]);
  const [designations, setDesignations] = useState([]);
  const [newDepartment, setNewDepartment] = useState({ name: "", team: "IT" });
  const [newDesignation, setNewDesignation] = useState("");

  const loadLookups = useCallback(async () => {
    const [departmentsRes, designationsRes] = await Promise.all([
      api.get("/admin/employees/departments/", { params: { active: "true" } }),
      api.get("/admin/employees/designations/", { params: { active: "true" } }),
    ]);
    setDepartments(departmentsRes.data || []);
    setDesignations(designationsRes.data || []);
  }, []);

  useEffect(() => { loadLookups(); }, [loadLookups]);

  useEffect(() => {
    if (!id) return;
    api.get(`/admin/employees/${id}/`).then((res) => {
      const e = res.data;
      setForm({
        c_code: e.c_code,
        full_name: e.full_name,
        email: e.email,
        mobile: e.mobile || "",
        department: e.department || "",
        designation: e.designation || "",
        joining_date: e.joining_date || "",
        probation_period_weeks: e.probation_period_weeks || 0,
        probation_end_date: e.probation_end_date || "",
        is_employee_probation_completed: Boolean(e.is_employee_probation_completed),
        is_intern: Boolean(e.is_intern),
        permitted_screens: e.permitted_screens?.length ? e.permitted_screens : defaultEmployeeMenus,
      });
    });
  }, [id]);

  const saveEmployee = useCallback(async () => {
    const payload = {
      ...form,
      c_code: normalizeCCode(form.c_code),
      full_name: trimValue(form.full_name),
      email: trimValue(form.email).toLowerCase(),
      mobile: trimValue(form.mobile),
      department: trimValue(form.department),
      designation: trimValue(form.designation),
      probation_period_weeks: Number(form.probation_period_weeks || 0),
      permitted_screens: form.permitted_screens,
    };
    if (!payload.c_code || !payload.full_name || !payload.email || !payload.department || !payload.designation) {
      throw { message: "C-Code, name, email, department, and designation are required." };
    }
    if (!payload.permitted_screens?.length) {
      throw { message: "Select at least one employee menu." };
    }
    if (!payload.joining_date) delete payload.joining_date;
    if (!payload.probation_end_date) delete payload.probation_end_date;
    try {
      if (id) await api.put(`/admin/employees/${id}/`, payload);
      else await api.post("/admin/employees/", payload);
      await alert.success(id ? "Employee updated" : "Employee created", "Employee details were saved successfully.");
      navigate("/admin/employees");
    } catch (err) {
      const message = err.message || "Save failed.";
      alert.error("Employee not saved", message);
      throw err;
    }
  }, [alert, form, id, navigate]);

  const selectedDepartment = departments.find((department) => department.name === form.department);
  const designationOptions = designations.filter((designation) => designation.department === selectedDepartment?.id);

  function toggleEmployeeMenu(screen) {
    setForm((current) => {
      const selected = current.permitted_screens || [];
      return {
        ...current,
        permitted_screens: selected.includes(screen)
          ? selected.filter((item) => item !== screen)
          : [...selected, screen],
      };
    });
  }

  function setAllEmployeeMenus(checked) {
    setForm((current) => ({ ...current, permitted_screens: checked ? defaultEmployeeMenus : [] }));
  }

  async function createDepartment() {
    const name = trimValue(newDepartment.name);
    if (!name) {
      alert.error("Department required", "Enter a department name.");
      return;
    }
    try {
      const response = await api.post("/admin/employees/departments/", { name, team: newDepartment.team, is_active: true });
      await loadLookups();
      setForm((current) => ({ ...current, department: response.data?.name || name, designation: "" }));
      setNewDepartment({ name: "", team: "IT" });
      alert.success("Department created", "You can now add designations under it.");
    } catch (err) {
      alert.error("Could not create department", err.message || "Please try again.");
    }
  }

  async function createDesignation() {
    const name = trimValue(newDesignation);
    if (!selectedDepartment) {
      alert.error("Select department", "Choose or create a department first.");
      return;
    }
    if (!name) {
      alert.error("Designation required", "Enter a designation name.");
      return;
    }
    try {
      const response = await api.post("/admin/employees/designations/", { department: selectedDepartment.id, name, is_active: true });
      await loadLookups();
      setForm((current) => ({ ...current, designation: response.data?.name || name }));
      setNewDesignation("");
      alert.success("Designation created", "You can now assign it to employees.");
    } catch (err) {
      alert.error("Could not create designation", err.message || "Please try again.");
    }
  }

  const { run: runSave, loading: saving, error } = useAsyncAction(saveEmployee);

  async function submit(e) {
    e.preventDefault();
    runSave().catch(() => {});
  }

  return (
    <>
    <PageHeader eyebrow="People" title={id ? "Edit Employee" : "Create Employee"} description="Maintain employee identity, department, designation, and C-Code access." />
    <form onSubmit={submit} className="panel max-w-5xl p-5 sm:p-6">
      <div className="grid gap-4 md:grid-cols-2">
        <label className="block text-sm font-semibold text-slate-600">
          C-Code
          <input className="field mt-1" disabled={saving} placeholder="C-Code" value={form.c_code} onChange={(e) => setForm({ ...form, c_code: normalizeCCode(e.target.value) })} />
        </label>
        <label className="block text-sm font-semibold text-slate-600">
          Full name
          <input className="field mt-1" disabled={saving} placeholder="Full name" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
        </label>
        <label className="block text-sm font-semibold text-slate-600">
          Email
          <input className="field mt-1" disabled={saving} type="email" placeholder="Email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
        </label>
        <label className="block text-sm font-semibold text-slate-600">
          Mobile
          <input className="field mt-1" disabled={saving} placeholder="Mobile" value={form.mobile} onChange={(e) => setForm({ ...form, mobile: e.target.value })} />
        </label>
        <label className="block text-sm font-semibold text-slate-600">
          Department
          <select className="field mt-1" disabled={saving} value={form.department} onChange={(e) => setForm({ ...form, department: e.target.value, designation: "" })}>
            <option value="">Select department</option>
            {departments.map((department) => <option key={department.id} value={department.name}>{department.name}</option>)}
          </select>
        </label>
        <label className="block text-sm font-semibold text-slate-600">
          Designation
          <select className="field mt-1" disabled={saving || !selectedDepartment} value={form.designation} onChange={(e) => setForm({ ...form, designation: e.target.value })}>
            <option value="">Select designation</option>
            {designationOptions.map((designation) => <option key={designation.id} value={designation.name}>{designation.name}</option>)}
          </select>
        </label>
        <div className="rounded-md border border-line bg-slate-50 p-3 md:col-span-2">
          <div className="grid gap-3 md:grid-cols-[1fr_160px_auto]">
            <input className="field" disabled={saving} placeholder="New department, e.g. IT" value={newDepartment.name} onChange={(e) => setNewDepartment({ ...newDepartment, name: e.target.value })} />
            <select className="field" disabled={saving} value={newDepartment.team} onChange={(e) => setNewDepartment({ ...newDepartment, team: e.target.value })}>
              <option value="IT">IT</option>
              <option value="SALES">Sales</option>
              <option value="MARKETING">Marketing</option>
            </select>
            <button className="btn-secondary !w-auto" disabled={saving} type="button" onClick={createDepartment}><Plus size={16} /> Add department</button>
          </div>
          <div className="mt-3 grid gap-3 md:grid-cols-[1fr_auto]">
            <input className="field" disabled={saving || !selectedDepartment} placeholder={selectedDepartment ? `New designation under ${selectedDepartment.name}` : "Select department first"} value={newDesignation} onChange={(e) => setNewDesignation(e.target.value)} />
            <button className="btn-secondary !w-auto" disabled={saving || !selectedDepartment} type="button" onClick={createDesignation}><Plus size={16} /> Add designation</button>
          </div>
        </div>
        <label className="block text-sm font-semibold text-slate-600">
          Joining date
          <input className="field mt-1" disabled={saving} type="date" value={form.joining_date || ""} onChange={(e) => setForm({ ...form, joining_date: e.target.value })} />
        </label>
        <label className="block text-sm font-semibold text-slate-600">
          Probation period weeks
          <input className="field mt-1" disabled={saving} type="number" min="0" max="260" step="1" value={form.probation_period_weeks} onChange={(e) => setForm({ ...form, probation_period_weeks: e.target.value })} />
        </label>
        <label className="block text-sm font-semibold text-slate-600">
          Probation end date
          <input className="field mt-1" disabled={saving} type="date" value={form.probation_end_date || ""} onChange={(e) => setForm({ ...form, probation_end_date: e.target.value })} />
        </label>
        <label className="flex items-center gap-2 rounded-md border border-line p-3 text-sm font-semibold text-slate-600">
          <input type="checkbox" disabled={saving} checked={form.is_employee_probation_completed} onChange={(e) => setForm({ ...form, is_employee_probation_completed: e.target.checked })} />
          Probation completed
        </label>
        <label className="flex items-center gap-2 rounded-md border border-line p-3 text-sm font-semibold text-slate-600">
          <input type="checkbox" disabled={saving} checked={form.is_intern} onChange={(e) => setForm({ ...form, is_intern: e.target.checked })} />
          Is intern
        </label>
        <div className="rounded-md border border-line bg-white p-4 md:col-span-2">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="text-sm font-black text-ink">Employee menu access</div>
              <div className="text-xs font-semibold text-slate-500">Choose which menus this employee can open after login.</div>
            </div>
            <label className="flex items-center gap-2 text-sm font-semibold text-slate-600">
              <input
                type="checkbox"
                disabled={saving}
                checked={(form.permitted_screens || []).length === defaultEmployeeMenus.length}
                onChange={(e) => setAllEmployeeMenus(e.target.checked)}
              />
              Select all
            </label>
          </div>
          <div className="mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {employeeMenuOptions.map(([value, label]) => (
              <label key={value} className="flex items-center gap-2 rounded-md border border-line px-3 py-2 text-sm font-semibold text-slate-600">
                <input
                  type="checkbox"
                  disabled={saving}
                  checked={(form.permitted_screens || []).includes(value)}
                  onChange={() => toggleEmployeeMenu(value)}
                />
                {label}
              </label>
            ))}
          </div>
        </div>
      </div>
      {error && <p className="mt-3 text-sm text-accent">{error}</p>}
      <button className="btn-primary mt-4" disabled={saving}>
        {saving ? <Loader2 size={16} className="animate-spin" /> : <Save size={16} />}
        {saving ? "Saving..." : "Save Employee"}
      </button>
    </form>
    </>
  );
}
