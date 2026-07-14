import { useCallback, useEffect, useMemo, useState } from "react";
import { Building2, CalendarCheck2, Clock3, Download, FileClock, LocateFixed, Pencil, Plus, RefreshCw, ShieldCheck, Trash2, UsersRound } from "lucide-react";
import { useLocation, useNavigate } from "react-router-dom";
import api from "../../api/client.js";
import { getList, getPageInfo, getPageUrl } from "../../api/response.js";
import EmptyState from "../../components/EmptyState.jsx";
import PageHeader from "../../components/PageHeader.jsx";
import PaginationControls from "../../components/PaginationControls.jsx";
import StatCard from "../../components/StatCard.jsx";
import StatusBadge from "../../components/StatusBadge.jsx";
import { useSweetAlert } from "../../components/SweetAlertProvider.jsx";

const PAGE_SIZE = 10;
const emptyPage = { count: 0, pageCount: 0, page: 1, pageSize: PAGE_SIZE, totalPages: 1, next: null, previous: null, hasNext: false, hasPrevious: false };
const recordPageSizes = [10, 20, 50, 100];
const defaultRecordFilters = {
  month: new Date().toISOString().slice(0, 7),
  start_date: "",
  end_date: "",
  employee: "",
  department: "",
  status: "",
  mode: "",
  late: "",
  page: 1,
  page_size: PAGE_SIZE,
};
const defaultPolicy = {
  name: "", assignment_scope: "ORGANIZATION", department: "", team: "", employee: "", priority: 0,
  office_start_time: "09:30", office_end_time: "18:30", grace_minutes: 15, minimum_work_minutes: 480,
  half_day_minutes: 240, maximum_early_checkout_minutes: 0, require_checkout: true, auto_checkout_time: "",
  allowed_late_count_per_month: 4, notify_hr_on_late_limit: true, notify_manager_on_late_limit: true,
  require_gps: true, gps_accuracy_threshold_meters: 100, office_radius_meters: 100,
  allow_multiple_office_locations: true, allow_gps_override: true, require_approved_wfh: true,
  allow_wfh_before_start_date: false, allow_wfh_after_end_date: false, allow_weekend_wfh: false,
  allow_holiday_wfh: false, is_active: true,
};
const defaultLocation = { name: "", latitude: "", longitude: "", allowed_radius_meters: 100, is_active: true };

function formatTime(value) {
  return value ? new Date(value).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "—";
}
function Toggle({ label, checked, onChange }) {
  return <label className="flex items-center gap-2 rounded-md border border-line bg-slate-50 px-3 py-2 text-sm font-semibold"><input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} />{label}</label>;
}

function cleanParams(params) {
  return Object.fromEntries(Object.entries(params).filter(([, value]) => value !== "" && value !== null && value !== undefined));
}

export default function AttendanceManagement() {
  const navigate = useNavigate();
  const routeState = useLocation().state;
  const alert = useSweetAlert();
  const [tab, setTab] = useState(routeState?.tab === "logs" ? "records" : routeState?.tab || "records");
  const [dashboard, setDashboard] = useState({});
  const [records, setRecords] = useState([]);
  const [recordPage, setRecordPage] = useState(emptyPage);
  const [filters, setFilters] = useState(defaultRecordFilters);
  const [policies, setPolicies] = useState([]);
  const [policyPage, setPolicyPage] = useState(emptyPage);
  const [policyForm, setPolicyForm] = useState(defaultPolicy);
  const [editingPolicy, setEditingPolicy] = useState(null);
  const [locations, setLocations] = useState([]);
  const [locationForm, setLocationForm] = useState(defaultLocation);
  const [editingLocation, setEditingLocation] = useState(null);
  const [regularizations, setRegularizations] = useState([]);
  const [regularizationPage, setRegularizationPage] = useState(emptyPage);
  const [employees, setEmployees] = useState([]);
  const [teams, setTeams] = useState([]);
  const [message, setMessage] = useState({ type: "", text: "" });
  const [busy, setBusy] = useState(false);
  const [decisionBusyId, setDecisionBusyId] = useState(null);

  const notify = (type, text) => setMessage({ type, text });
  const loadDashboard = useCallback(() => api.get("/admin/attendance/dashboard/").then((res) => setDashboard(res.data || {})), []);
  const loadRecords = useCallback((url = "/admin/attendance/records/", params = filters) => api.get(url, { params: url.includes("?") ? {} : cleanParams(params) }).then((res) => { setRecords(getList(res)); setRecordPage(getPageInfo(res)); }), [filters]);
  const loadPolicies = useCallback((url = "/admin/attendance/policies/") => api.get(url, { params: { page_size: PAGE_SIZE } }).then((res) => { setPolicies(getList(res)); setPolicyPage(getPageInfo(res)); }), []);
  const loadLocations = useCallback(() => api.get("/admin/attendance/locations/", { params: { page_size: 100 } }).then((res) => setLocations(getList(res))), []);
  const loadRegularizations = useCallback((url = "/admin/attendance/regularizations/", params = { page_size: PAGE_SIZE }) => api.get(url, { params: url.includes("?") ? {} : params }).then((res) => { setRegularizations(getList(res)); setRegularizationPage(getPageInfo(res)); }), []);
  useEffect(() => {
    Promise.all([
      loadDashboard(), loadRecords(), loadPolicies(), loadLocations(), loadRegularizations(),
      api.get("/admin/attendance/lookups/").then((res) => {
        setEmployees(res.data?.employees || []);
        setTeams(res.data?.teams || []);
      }),
    ]).catch((error) => notify("error", error.message || "Could not load attendance workspace."));
  }, []);

  const departments = useMemo(() => [...new Set(employees.map((item) => item.designation || item.department).filter(Boolean))].sort(), [employees]);
  const filteredEmployees = useMemo(() => employees.filter((item) => !filters.department || item.department === filters.department || item.designation === filters.department), [employees, filters.department]);

  function updateRecordFilter(key, value) {
    setFilters((current) => ({ ...current, [key]: value, page: 1 }));
  }

  function applyRecordFilters(overrides = {}) {
    const next = { ...filters, ...overrides };
    setFilters(next);
    return loadRecords("/admin/attendance/records/", next);
  }

  function resetRecordFilters() {
    setFilters(defaultRecordFilters);
    return loadRecords("/admin/attendance/records/", defaultRecordFilters);
  }

  function loadTabData(nextTab = tab) {
    const loaders = [loadDashboard];
    if (nextTab === "records") loaders.push(loadRecords);
    if (nextTab === "policies") loaders.push(loadPolicies);
    if (nextTab === "locations") loaders.push(loadLocations);
    if (nextTab === "regularizations") loaders.push(loadRegularizations);
    return Promise.all(loaders.map((loader) => loader())).catch((error) => notify("error", error.message || "Could not refresh attendance data."));
  }

  function changeTab(nextTab) {
    setTab(nextTab);
    loadTabData(nextTab);
  }

  async function savePolicy(event) {
    event.preventDefault(); setBusy(true);
    const payload = { ...policyForm, team: policyForm.team || null, employee: policyForm.employee || null, auto_checkout_time: policyForm.auto_checkout_time || null };
    try {
      const res = editingPolicy ? await api.patch(`/admin/attendance/policies/${editingPolicy}/`, payload) : await api.post("/admin/attendance/policies/", payload);
      notify("success", res.message); setPolicyForm(defaultPolicy); setEditingPolicy(null); await loadPolicies();
    } catch (error) { notify("error", error.message || "Could not save policy."); } finally { setBusy(false); }
  }

  function editPolicy(policy) {
    const values = {}; Object.keys(defaultPolicy).forEach((key) => { values[key] = policy[key] ?? defaultPolicy[key]; });
    setPolicyForm(values); setEditingPolicy(policy.id); window.scrollTo({ top: 0, behavior: "smooth" });
  }

  async function deletePolicy(id) {
    const confirmed = await alert.confirm("Delete attendance policy?", "Existing records keep their policy snapshot.", "Delete Policy");
    if (!confirmed) return;
    try { await api.delete(`/admin/attendance/policies/${id}/`, { data: { reason: "Policy removed by administrator" } }); await loadPolicies(); notify("success", "Policy deleted."); } catch (error) { notify("error", error.message); }
  }

  async function saveLocation(event) {
    event.preventDefault(); setBusy(true);
    try {
      const res = editingLocation ? await api.patch(`/admin/attendance/locations/${editingLocation}/`, locationForm) : await api.post("/admin/attendance/locations/", locationForm);
      notify("success", res.message); setLocationForm(defaultLocation); setEditingLocation(null); await loadLocations();
      if (res.data?.id) navigate(`/admin/attendance/locations/${res.data.id}`, { state: { location: res.data } });
    } catch (error) { notify("error", error.message || "Could not save office location."); } finally { setBusy(false); }
  }

  async function decideRegularization(id, status) {
    const note = await alert.prompt(`${status === "APPROVED" ? "Approval" : "Rejection"} note`, "Add a short decision note for the employee.", "Reviewed by HR", status === "APPROVED" ? "Approve" : "Reject");
    if (note === false) return;
    setDecisionBusyId(id);
    try { await api.post(`/admin/attendance/regularizations/${id}/decision/`, { status, decision_note: note }); await Promise.all([loadRegularizations(), loadDashboard()]); notify("success", "Regularization reviewed."); } catch (error) { notify("error", error.message); } finally { setDecisionBusyId(null); }
  }

  async function deleteRegularization(item) {
    const confirmed = await alert.confirm("Delete correction permanently?", `${item.employee_detail?.full_name || "This employee"}'s correction request for ${item.date} will be permanently removed.`, "Delete");
    if (!confirmed) return;
    try {
      await api.delete(`/admin/attendance/regularizations/${item.id}/`, { data: { reason: "Correction request permanently deleted by administrator" } });
      await Promise.all([loadRegularizations(), loadDashboard()]);
      notify("success", "Correction request deleted.");
    } catch (error) {
      notify("error", error.message || "Could not delete correction request.");
    }
  }

  async function editRecord(record) {
    const status = await alert.prompt("Attendance status", "Use CHECKED_IN, PRESENT, LATE, HALF_DAY, ABSENT, or INCOMPLETE.", record.attendance_status, "Update");
    if (!status) return;
    const reason = await alert.prompt("Audit reason", "This reason will be saved in the audit log.", "Corrected by administrator", "Save");
    if (!reason) return;
    try { await api.patch(`/admin/attendance/records/${record.id}/`, { attendance_status: status.toUpperCase(), reason }); await Promise.all([loadRecords(), loadDashboard()]); notify("success", "Attendance corrected with audit log."); } catch (error) { notify("error", error.message); }
  }

  async function deleteRecord(record) {
    const reason = await alert.prompt("Deletion reason", "This reason will be saved in the audit log.", "", "Delete");
    if (!reason) return;
    try { await api.delete(`/admin/attendance/records/${record.id}/`, { data: { reason } }); await Promise.all([loadRecords(), loadDashboard()]); notify("success", "Record deleted with audit log."); } catch (error) { notify("error", error.message); }
  }

  async function download(format) {
    try {
      const blob = await api.get(`/admin/attendance/export/${format}/`, { params: filters, responseType: "blob" });
      const url = URL.createObjectURL(blob); const anchor = document.createElement("a"); anchor.href = url; anchor.download = `attendance.${format}`; anchor.click(); URL.revokeObjectURL(url);
    } catch (error) { notify("error", error.message || "Export failed."); }
  }

  return <>
    <PageHeader eyebrow="Attendance control center" title="Attendance Management" description="Configure policies and office geofences, monitor live attendance, approve corrections, and export reports." actions={<button className="btn-secondary" onClick={() => loadTabData()}><RefreshCw size={16} /> Refresh</button>} />
    {message.text && <div className={`mb-4 rounded-md border p-3 text-sm font-semibold ${message.type === "error" ? "border-red-200 bg-red-50 text-red-700" : "border-emerald-200 bg-emerald-50 text-emerald-700"}`}>{message.text}</div>}
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
      <StatCard label="Present Today" value={dashboard.present_today} icon={CalendarCheck2} />
      <StatCard label="Absent Today" value={dashboard.absent_today} icon={UsersRound} tone="accent" />
      <StatCard label="Late Today" value={dashboard.late_today} icon={Clock3} tone="notice" />
      <StatCard label="WFH Today" value={dashboard.wfh_today} icon={Building2} tone="sky" />
      <StatCard label="Still Working" value={dashboard.still_working} icon={FileClock} tone="violet" />
    </div>
    <div className="my-5 flex flex-wrap gap-2 rounded-lg border border-line bg-white p-2">
      {[["records", "Records"], ["policies", "Policies"], ["locations", "Office Locations"], ["regularizations", "Corrections"]].map(([key, label]) => {
        const pendingCount = key === "regularizations" ? Number(dashboard.pending_corrections || 0) : 0;
        return (
          <button key={key} className={`${tab === key ? "btn-primary" : "btn-secondary"} relative`} onClick={() => changeTab(key)}>
            {label}
            {pendingCount > 0 && (
              <span className="ml-2 inline-flex min-w-5 items-center justify-center rounded-full bg-accent px-1.5 py-0.5 text-[11px] font-black text-white">
                {pendingCount}
              </span>
            )}
          </button>
        );
      })}
    </div>

    {tab === "records" && <section className="panel overflow-hidden">
      <div className="grid gap-3 border-b border-line p-4 md:grid-cols-2 xl:grid-cols-6">
        <label className="text-xs font-black uppercase tracking-wide text-slate-400">Month<input className="field mt-1" type="month" value={filters.month} onChange={(e) => updateRecordFilter("month", e.target.value)} /></label>
        <label className="text-xs font-black uppercase tracking-wide text-slate-400">From<input className="field mt-1" type="date" value={filters.start_date} onChange={(e) => updateRecordFilter("start_date", e.target.value)} /></label>
        <label className="text-xs font-black uppercase tracking-wide text-slate-400">To<input className="field mt-1" type="date" value={filters.end_date} onChange={(e) => updateRecordFilter("end_date", e.target.value)} /></label>
        <label className="text-xs font-black uppercase tracking-wide text-slate-400">Designation<select className="field mt-1" value={filters.department} onChange={(e) => setFilters((current) => ({ ...current, department: e.target.value, employee: "", page: 1 }))}><option value="">All designations</option>{departments.map((v) => <option key={v} value={v}>{v}</option>)}</select></label>
        <label className="text-xs font-black uppercase tracking-wide text-slate-400">Employee<select className="field mt-1" value={filters.employee} onChange={(e) => updateRecordFilter("employee", e.target.value)}><option value="">All employees</option>{filteredEmployees.map((v) => <option key={v.id} value={v.id}>{v.full_name}</option>)}</select></label>
        <label className="text-xs font-black uppercase tracking-wide text-slate-400">Status<select className="field mt-1" value={filters.status} onChange={(e) => updateRecordFilter("status", e.target.value)}><option value="">All statuses</option>{["CHECKED_IN", "PRESENT", "LATE", "HALF_DAY", "ABSENT", "INCOMPLETE"].map((v) => <option key={v}>{v}</option>)}</select></label>
        <label className="text-xs font-black uppercase tracking-wide text-slate-400">Mode<select className="field mt-1" value={filters.mode} onChange={(e) => updateRecordFilter("mode", e.target.value)}><option value="">Office + WFH</option><option>OFFICE</option><option>WORK_FROM_HOME</option></select></label>
        <label className="text-xs font-black uppercase tracking-wide text-slate-400">Late<select className="field mt-1" value={filters.late} onChange={(e) => updateRecordFilter("late", e.target.value)}><option value="">All</option><option value="true">Late only</option><option value="false">Not late</option></select></label>
        <div className="flex items-end gap-2 xl:col-span-2"><button className="btn-secondary flex-1" onClick={() => applyRecordFilters({ page: 1 })}><ShieldCheck size={16} /> Apply</button><button className="btn-secondary flex-1" onClick={resetRecordFilters}>Reset</button></div>
        <div className="flex items-end gap-2 xl:col-span-2"><button className="btn-secondary flex-1" onClick={() => download("csv")}><Download size={15} /> CSV</button><button className="btn-secondary flex-1" onClick={() => download("xlsx")}><Download size={15} /> Excel</button></div>
      </div>
      {records.length ? <><div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead className="table-head"><tr><th className="p-3">Employee</th><th>Date</th><th>Mode</th><th>In / Out</th><th>Hours</th><th>Status</th><th>GPS</th><th>Actions</th></tr></thead><tbody>{records.map((item) => <tr className="table-row" key={item.id}><td className="p-3"><div className="font-bold">{item.employee_detail?.full_name}</div><div className="text-xs text-slate-500">{item.employee_detail?.designation || item.employee_detail?.department}</div></td><td>{item.date}</td><td><StatusBadge value={item.mode} /></td><td>{formatTime(item.check_in_at)} / {formatTime(item.check_out_at)}</td><td>{item.working_hours}</td><td><StatusBadge value={item.attendance_status} /></td><td className="text-xs">±{item.check_in_accuracy_meters || "—"}m<br />{item.office_name || "Remote"}</td><td><div className="flex gap-1"><button className="btn-secondary !w-auto" onClick={() => editRecord(item)}><Pencil size={14} /></button><button className="btn-danger !w-auto" onClick={() => deleteRecord(item)}><Trash2 size={14} /></button></div></td></tr>)}</tbody></table></div><PaginationControls page={recordPage} onPrevious={() => loadRecords(recordPage.previous, {})} onNext={() => loadRecords(recordPage.next, {})} onPageChange={(page) => applyRecordFilters({ page })} onPageSizeChange={(page_size) => applyRecordFilters({ page: 1, page_size })} pageSizeOptions={recordPageSizes} /></> : <EmptyState title="No attendance records" message="Adjust filters or wait for employees to check in." />}
    </section>}

    {tab === "policies" && <div className="grid gap-5 xl:grid-cols-[0.85fr_1.15fr]">
      <form className="panel p-4" onSubmit={savePolicy}><h2 className="font-black">{editingPolicy ? "Edit policy" : "Create policy"}</h2><div className="mt-4 grid gap-3 sm:grid-cols-2">
        <label className="text-sm font-semibold sm:col-span-2">Policy name<input className="field mt-1" required value={policyForm.name} onChange={(e) => setPolicyForm({ ...policyForm, name: e.target.value })} /></label>
        <label className="text-sm font-semibold">Assignment<select className="field mt-1" value={policyForm.assignment_scope} onChange={(e) => setPolicyForm({ ...policyForm, assignment_scope: e.target.value })}>{["ORGANIZATION", "DEPARTMENT", "TEAM", "EMPLOYEE"].map((v) => <option key={v}>{v}</option>)}</select></label>
        {policyForm.assignment_scope === "DEPARTMENT" && <label className="text-sm font-semibold">Designation<select className="field mt-1" required value={policyForm.department} onChange={(e) => setPolicyForm({ ...policyForm, department: e.target.value })}><option value="">Select</option>{departments.map((v) => <option key={v}>{v}</option>)}</select></label>}
        {policyForm.assignment_scope === "TEAM" && <label className="text-sm font-semibold">Team<select className="field mt-1" required value={policyForm.team || ""} onChange={(e) => setPolicyForm({ ...policyForm, team: e.target.value })}><option value="">Select</option>{teams.map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}</select></label>}
        {policyForm.assignment_scope === "EMPLOYEE" && <label className="text-sm font-semibold">Employee<select className="field mt-1" required value={policyForm.employee || ""} onChange={(e) => setPolicyForm({ ...policyForm, employee: e.target.value })}><option value="">Select</option>{employees.map((v) => <option key={v.id} value={v.id}>{v.full_name}</option>)}</select></label>}
        {[['office_start_time','Start time','time'],['office_end_time','End time','time'],['grace_minutes','Grace minutes','number'],['minimum_work_minutes','Minimum work minutes','number'],['half_day_minutes','Half-day minutes','number'],['allowed_late_count_per_month','Allowed late/month','number'],['gps_accuracy_threshold_meters','GPS accuracy threshold','number'],['office_radius_meters','Default office radius','number']].map(([key,label,type]) => <label key={key} className="text-sm font-semibold">{label}<input className="field mt-1" type={type} min={type === "number" ? 0 : undefined} required value={policyForm[key]} onChange={(e) => setPolicyForm({ ...policyForm, [key]: e.target.value })} /></label>)}
      </div><div className="mt-4 grid gap-2 sm:grid-cols-2">{[["require_checkout","Require checkout"],["require_gps","Require GPS"],["allow_multiple_office_locations","Multiple offices"],["allow_gps_override","Admin GPS override"],["require_approved_wfh","Approved WFH required"],["allow_weekend_wfh","Allow weekend WFH"],["allow_holiday_wfh","Allow holiday WFH"],["is_active","Active policy"]].map(([key,label]) => <Toggle key={key} label={label} checked={Boolean(policyForm[key])} onChange={(value) => setPolicyForm({ ...policyForm, [key]: value })} />)}</div><div className="mt-4 flex gap-2"><button className="btn-primary flex-1" disabled={busy}><Plus size={16} /> {editingPolicy ? "Update" : "Create"}</button>{editingPolicy && <button type="button" className="btn-secondary" onClick={() => { setEditingPolicy(null); setPolicyForm(defaultPolicy); }}>Cancel</button>}</div></form>
      <section className="panel overflow-hidden">{policies.length ? <><div className="divide-y divide-line">{policies.map((policy) => <div className="p-4" key={policy.id}><div className="flex items-start justify-between gap-3"><div><div className="font-black">{policy.name}</div><div className="mt-1 flex flex-wrap gap-2"><StatusBadge value={policy.assignment_scope} /><StatusBadge value={policy.is_active ? "ACTIVE" : "INACTIVE"} /></div><div className="mt-2 text-sm text-slate-500">{policy.office_start_time}–{policy.office_end_time} · {policy.minimum_work_minutes} min · GPS ±{policy.gps_accuracy_threshold_meters}m</div></div><div className="flex gap-1"><button className="btn-secondary !w-auto" onClick={() => editPolicy(policy)}><Pencil size={14} /></button><button className="btn-danger !w-auto" onClick={() => deletePolicy(policy.id)}><Trash2 size={14} /></button></div></div></div>)}</div><PaginationControls page={policyPage} onPrevious={() => loadPolicies(policyPage.previous)} onNext={() => loadPolicies(policyPage.next)} onPageChange={(nextPage) => loadPolicies(getPageUrl(policyPage, nextPage))} /></> : <EmptyState title="No attendance policy" message="Create an organization policy before employees check in." />}</section>
    </div>}

    {tab === "locations" && <div className="grid gap-5 lg:grid-cols-[0.75fr_1.25fr]"><form className="panel p-4" onSubmit={saveLocation}><h2 className="font-black">{editingLocation ? "Edit location" : "Add office location"}</h2><p className="mt-1 text-xs font-semibold text-slate-500">Paste coordinates from Google Maps or a GPS reading; extra precision is normalized safely.</p>{[["name","Office name","text"],["latitude","Latitude (-90 to 90)","number"],["longitude","Longitude (-180 to 180)","number"],["allowed_radius_meters","Allowed radius (meters)","number"]].map(([key,label,type]) => <label key={key} className="mt-3 block text-sm font-semibold">{label}<input className="field mt-1" type={type} step={key.includes("itude") ? "any" : "1"} min={key === "latitude" ? -90 : key === "longitude" ? -180 : undefined} max={key === "latitude" ? 90 : key === "longitude" ? 180 : undefined} required value={locationForm[key]} onChange={(e) => setLocationForm({ ...locationForm, [key]: e.target.value })} /></label>)}<div className="mt-3"><Toggle label="Active location" checked={locationForm.is_active} onChange={(value) => setLocationForm({ ...locationForm, is_active: value })} /></div><button className="btn-primary mt-4 w-full" disabled={busy}><LocateFixed size={16} /> Save location</button></form><section className="panel overflow-hidden">{locations.length ? <div className="divide-y divide-line">{locations.map((location) => <div className="flex items-center justify-between gap-3 p-4" key={location.id}><div><div className="font-black">{location.name}</div><div className="mt-1 text-sm text-slate-500">{location.latitude}, {location.longitude} · {location.allowed_radius_meters}m radius</div></div><button className="btn-secondary !w-auto" onClick={() => { setEditingLocation(location.id); setLocationForm({ name: location.name, latitude: location.latitude, longitude: location.longitude, allowed_radius_meters: location.allowed_radius_meters, is_active: location.is_active }); }}><Pencil size={14} /></button></div>)}</div> : <EmptyState title="No office locations" message="Add coordinates before office check-in can work." />}</section></div>}

    {tab === "regularizations" && <section className="panel overflow-hidden">{regularizations.length ? <><div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead className="table-head"><tr><th className="p-3">Employee</th><th>Date</th><th>Requested times</th><th>Reason</th><th>Status</th><th>Decision</th><th>Actions</th></tr></thead><tbody>{regularizations.map((item) => <tr className="table-row" key={item.id}><td className="p-3 font-bold">{item.employee_detail?.full_name}</td><td>{item.date}</td><td>{formatTime(item.requested_check_in)}–{formatTime(item.requested_check_out)}</td><td className="max-w-xs">{item.reason}</td><td><StatusBadge value={item.status} /></td><td>{item.status === "PENDING" && <div className="flex gap-1"><button className="btn-primary !w-auto" disabled={decisionBusyId === item.id} onClick={() => decideRegularization(item.id, "APPROVED")}>{decisionBusyId === item.id ? "Saving..." : "Approve"}</button><button className="btn-danger !w-auto" disabled={decisionBusyId === item.id} onClick={() => decideRegularization(item.id, "REJECTED")}>Reject</button></div>}</td><td><button className="btn-danger !w-auto" onClick={() => deleteRegularization(item)} title="Delete correction permanently"><Trash2 size={14} /></button></td></tr>)}</tbody></table></div><PaginationControls page={regularizationPage} onPrevious={() => loadRegularizations(regularizationPage.previous, {})} onNext={() => loadRegularizations(regularizationPage.next, {})} onPageChange={(page) => loadRegularizations("/admin/attendance/regularizations/", { page, page_size: regularizationPage.pageSize || PAGE_SIZE })} onPageSizeChange={(page_size) => loadRegularizations("/admin/attendance/regularizations/", { page: 1, page_size })} pageSizeOptions={recordPageSizes} /></> : <EmptyState title="No correction requests" message="Employee regularization requests will appear here." />}</section>}

  </>;
}

