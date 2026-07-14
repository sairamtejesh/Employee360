import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, CheckCircle2, ChevronDown, Eye, Laptop, PackagePlus, Plus, Search, Settings, ShieldAlert, UserMinus, X } from "lucide-react";
import api from "../../../api/client.js";
import { getList, getPageInfo, getPageUrl } from "../../../api/response.js";
import EmptyState from "../../../components/EmptyState.jsx";
import PageHeader from "../../../components/PageHeader.jsx";
import PaginationControls from "../../../components/PaginationControls.jsx";
import StatCard from "../../../components/StatCard.jsx";
import StatusBadge from "../../../components/StatusBadge.jsx";
import { useSweetAlert } from "../../../components/SweetAlertProvider.jsx";

const PAGE_SIZE = 10;
const STATUSES = ["AVAILABLE", "ASSIGNED", "RETURNED", "UNDER_REPAIR", "LOST", "SCRAPPED"];
const CONDITIONS = ["NEW", "GOOD", "FAIR", "DAMAGED", "LOST", "SCRAP"];
const MAIN_CATEGORIES = ["Laptop", "Desktop", "Tab"];
const SUB_CATEGORIES = ["Mouse", "Keyboard", "Headset", "Access card", "SIM card", "Mobile", "Laptop charger"];

const emptyForm = {
  asset_name: "",
  asset_code: "",
  main_category: "",
  custom_main_category: "",
  sub_categories: [],
  condition: "GOOD",
  status: "AVAILABLE",
  notes: "",
  employee_id: "",
  expected_return_date: "",
  issue_notes: "",
  acknowledgement_required: true,
};

function assetSubCategories(asset = {}) {
  if (Array.isArray(asset.sub_categories) && asset.sub_categories.length) return asset.sub_categories;
  return String(asset.sub_category || "").split(",").map((item) => item.trim()).filter(Boolean);
}

function categoryLabel(asset = {}) {
  const main = asset.main_category || asset.category_name || "";
  const subs = assetSubCategories(asset);
  return [main, subs.join(", ")].filter(Boolean).join(" / ") || "-";
}

export default function AssetsList() {
  const alert = useSweetAlert();
  const [assets, setAssets] = useState([]);
  const [summary, setSummary] = useState({});
  const [employees, setEmployees] = useState([]);
  const [page, setPage] = useState({ count: 0, next: null, previous: null });
  const [filters, setFilters] = useState({ search: "", status: "", main_category: "", condition: "", page_size: PAGE_SIZE });
  const [modal, setModal] = useState(null);
  const [form, setForm] = useState(emptyForm);
  const [assignForm, setAssignForm] = useState({ employee_id: "", expected_return_date: "", issue_condition: "GOOD", issue_notes: "", acknowledgement_required: true });
  const [returnForm, setReturnForm] = useState({ returned_date: "", return_condition: "GOOD", return_notes: "" });
  const [maintenanceForm, setMaintenanceForm] = useState({ maintenance_type: "SERVICE", description: "", cost: "", vendor_name: "", start_date: "", end_date: "", status: "OPEN" });
  const [saving, setSaving] = useState(false);

  const load = async (url = "/admin/assets/", params = filters) => {
    // The employee list is supporting data for assignment. Never let a problem
    // with that optional request hide assets, categories, or the summary.
    const employeeRequest = api.get("/admin/employees/", { params: { active: true, page_size: 200 } }).catch(() => null);
    const [assetRes, summaryRes, employeeRes] = await Promise.all([
      api.get(url, { params }),
      api.get("/admin/assets/summary/"),
      employeeRequest,
    ]);
    setAssets(getList(assetRes));
    setPage(getPageInfo(assetRes));
    setSummary(summaryRes.data || {});
    setEmployees(employeeRes ? getList(employeeRes) : []);
  };

  useEffect(() => { load(); }, []);

  const selectedAsset = modal?.asset || null;
  const availableEmployees = useMemo(() => employees.filter((employee) => employee.is_active), [employees]);

  function openCreate() {
    setForm(emptyForm);
    setModal({ type: "asset" });
  }

  function openEdit(asset) {
    const existingMainCategory = asset.main_category || asset.category_name || "";
    setForm({
      ...emptyForm,
      asset_name: asset.asset_name || "",
      asset_code: asset.asset_code || "",
      main_category: MAIN_CATEGORIES.includes(existingMainCategory) ? existingMainCategory : (existingMainCategory ? "OTHER" : ""),
      custom_main_category: MAIN_CATEGORIES.includes(existingMainCategory) ? "" : existingMainCategory,
      sub_categories: assetSubCategories(asset),
      condition: asset.condition || "GOOD",
      status: asset.status || "AVAILABLE",
      notes: asset.notes || "",
    });
    setModal({ type: "asset", asset });
  }

  async function saveAsset(event) {
    event.preventDefault();
    setSaving(true);
    const payload = {
      ...form,
      main_category: form.main_category === "OTHER" ? form.custom_main_category.trim() : form.main_category,
      sub_category: form.sub_categories.join(", ").slice(0, 80),
    };
    delete payload.custom_main_category;
    if (selectedAsset) {
      delete payload.employee_id;
      delete payload.expected_return_date;
      delete payload.issue_notes;
      delete payload.acknowledgement_required;
    }
    try {
      if (selectedAsset) {
        await api.patch(`/admin/assets/${selectedAsset.id}/`, payload);
      } else {
        await api.post("/admin/assets/", payload);
      }
      setModal(null);
      await alert.success(
        selectedAsset ? "Asset updated" : (form.employee_id ? "Asset created and assigned" : "Asset created"),
        form.employee_id ? "The employee can now see this asset." : "Asset inventory is up to date.",
      );
      load();
    } catch (err) {
      alert.error("Save failed", err.message || "Could not save asset.");
    } finally {
      setSaving(false);
    }
  }

  async function assignAsset(event) {
    event.preventDefault();
    setSaving(true);
    const payload = Object.fromEntries(Object.entries(assignForm).filter(([, value]) => value !== ""));
    try {
      await api.post(`/admin/assets/${selectedAsset.id}/assign/`, payload);
      setModal(null);
      await alert.success("Asset assigned", "Employee has been notified.");
      load();
    } catch (err) {
      alert.error("Assign failed", err.message || "Could not assign asset.");
    } finally {
      setSaving(false);
    }
  }

  async function returnAsset(event) {
    event.preventDefault();
    setSaving(true);
    try {
      await api.post(`/admin/assets/${selectedAsset.id}/return/`, returnForm);
      setModal(null);
      await alert.success("Asset returned", "Inventory status has been updated.");
      load();
    } catch (err) {
      alert.error("Return failed", err.message || "Could not return asset.");
    } finally {
      setSaving(false);
    }
  }

  async function unassignAsset(asset) {
    const employeeName = asset.assigned_to?.full_name || "this employee";
    const confirmed = await alert.confirm(
      "Unassign this asset?",
      `${asset.asset_code} will be removed from ${employeeName}'s active assets and become available again.`,
      "Unassign",
    );
    if (!confirmed) return;
    try {
      await api.post(`/admin/assets/${asset.id}/unassign/`, {});
      setModal(null);
      await alert.success("Asset unassigned", "It is no longer visible in the employee's active assets.");
      load();
    } catch (err) {
      alert.error("Unassign failed", err.message || "Could not unassign asset.");
    }
  }

  async function openView(asset) {
    setModal({ type: "view", asset, loading: true });
    try {
      const response = await api.get(`/admin/assets/${asset.id}/`);
      setModal({ type: "view", asset: response.data || asset, loading: false });
    } catch (err) {
      setModal(null);
      alert.error("View failed", err.message || "Could not load asset details.");
    }
  }

  async function viewEmployeeAssets(employee) {
    setModal({ type: "employee-assets", employee, assets: [], loading: true });
    try {
      const response = await api.get("/admin/assets/", { params: { assigned_to: employee.employee_id, page_size: 200 } });
      setModal({ type: "employee-assets", employee, assets: getList(response), loading: false });
    } catch (err) {
      setModal(null);
      alert.error("View failed", err.message || "Could not load employee assets.");
    }
  }

  async function mark(asset, action) {
    const label = action === "mark-lost" ? "lost" : "damaged";
    const confirmed = await alert.confirm(`Mark asset ${label}?`, `${asset.asset_code} will be updated immediately.`, `Mark ${label}`);
    if (!confirmed) return;
    try {
      await api.post(`/admin/assets/${asset.id}/${action}/`, {});
      await alert.success("Asset updated", `${asset.asset_name} is marked ${label}.`);
      load();
    } catch (err) {
      alert.error("Update failed", err.message || "Could not update asset.");
    }
  }

  async function deleteAsset(asset) {
    const confirmed = await alert.confirm("Delete asset permanently?", "This asset, assignments, maintenance history, and invoice file will be permanently deleted.", "Delete");
    if (!confirmed) return;
    try {
      await api.delete(`/admin/assets/${asset.id}/`);
      await alert.success("Asset deleted", "The asset and related data were permanently removed.");
      load();
    } catch (err) {
      alert.error("Delete failed", err.message || "Could not delete asset.");
    }
  }

  async function saveMaintenance(event) {
    event.preventDefault();
    setSaving(true);
    try {
      await api.post(`/admin/assets/${selectedAsset.id}/maintenance/`, maintenanceForm);
      setModal(null);
      await alert.success("Maintenance saved", "Asset maintenance history is updated.");
      load();
    } catch (err) {
      alert.error("Maintenance failed", err.message || "Could not save maintenance log.");
    } finally {
      setSaving(false);
    }
  }

  function handleAssetAction(asset, action) {
    if (!action) return;
    if (action === "view") openView(asset);
    if (action === "edit") openEdit(asset);
    if (action === "assign") {
      setAssignForm({ employee_id: "", expected_return_date: "", issue_condition: asset.condition || "GOOD", issue_notes: "", acknowledgement_required: true });
      setModal({ type: "assign", asset });
    }
    if (action === "return") {
      setReturnForm({ returned_date: "", return_condition: "GOOD", return_notes: "" });
      setModal({ type: "return", asset });
    }
    if (action === "unassign") unassignAsset(asset);
    if (action === "maintenance") {
      setMaintenanceForm({ maintenance_type: "SERVICE", description: "", cost: "", vendor_name: "", start_date: "", end_date: "", status: "OPEN" });
      setModal({ type: "maintenance", asset });
    }
    if (action === "damaged") mark(asset, "mark-damaged");
    if (action === "lost") mark(asset, "mark-lost");
    if (action === "delete") deleteAsset(asset);
  }

  return (
    <>
      <PageHeader
        eyebrow="Company assets"
        title="Asset Management"
        description="Track inventory, assignments, returns, condition, and maintenance history."
        actions={<button className="btn-primary" onClick={openCreate}><Plus size={16} /> Add Asset</button>}
      />
      <div className="mb-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-6">
        <StatCard label="Total" value={summary.total_assets || 0} icon={Laptop} tone="brand" hint="Active assets" />
        <StatCard label="Available" value={summary.available_assets || 0} icon={CheckCircle2} tone="sky" hint="Ready to assign" />
        <StatCard label="Assigned" value={summary.assigned_assets || 0} icon={PackagePlus} tone="violet" hint="With employees" />
        <StatCard label="Under Repair" value={summary.under_repair || 0} icon={Settings} tone="notice" hint="Needs service" />
        <StatCard label="Lost" value={summary.lost || 0} icon={ShieldAlert} tone="accent" hint="Reported lost" />
        <StatCard label="Needs Attention" value={(summary.under_repair || 0) + (summary.damaged || 0)} icon={AlertTriangle} tone="notice" hint="Repair or damaged" />
      </div>

      <div className="panel mb-4 grid gap-3 p-4 md:grid-cols-[1fr_180px_180px_180px_auto_auto]">
        <input className="field" placeholder="Search asset code or name" value={filters.search} onChange={(e) => setFilters({ ...filters, search: e.target.value })} />
        <select className="field" value={filters.main_category} onChange={(e) => setFilters({ ...filters, main_category: e.target.value })}>
          <option value="">All main categories</option>
          {MAIN_CATEGORIES.map((category) => <option key={category} value={category}>{category}</option>)}
        </select>
        <select className="field" value={filters.status} onChange={(e) => setFilters({ ...filters, status: e.target.value })}>
          <option value="">All statuses</option>
          {STATUSES.map((status) => <option key={status} value={status}>{status}</option>)}
        </select>
        <select className="field" value={filters.condition} onChange={(e) => setFilters({ ...filters, condition: e.target.value })}>
          <option value="">All conditions</option>
          {CONDITIONS.map((condition) => <option key={condition} value={condition}>{condition}</option>)}
        </select>
        <button className="btn-secondary" onClick={() => load()}><Search size={16} /> Search</button>
        <button className="btn-secondary" onClick={() => { const next = { search: "", status: "", main_category: "", condition: "", page_size: PAGE_SIZE }; setFilters(next); load("/admin/assets/", next); }}>Reset</button>
      </div>

      <div className="panel overflow-hidden">
        {assets.length ? (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[960px] table-fixed text-left text-sm">
              <colgroup><col className="w-[12%]" /><col className="w-[20%]" /><col className="w-[17%]" /><col className="w-[11%]" /><col className="w-[11%]" /><col className="w-[18%]" /><col className="w-[11%]" /></colgroup>
              <thead className="table-head"><tr><th className="p-3">Asset Code</th><th className="px-3">Asset Name</th><th className="px-3">Category</th><th className="px-3">Status</th><th className="px-3">Condition</th><th className="px-3">Assigned To</th><th className="px-3">Actions</th></tr></thead>
              <tbody>
                {assets.map((asset) => (
                  <tr key={asset.id} className="table-row align-middle">
                    <td className="p-3 font-black text-brand break-words">{asset.asset_code}</td>
                    <td className="px-3 py-3 font-semibold text-ink break-words">{asset.asset_name}</td>
                    <td className="px-3 py-3 break-words">
                      <div className="font-semibold text-ink">{asset.main_category || asset.category_name || "-"}</div>
                      {!!assetSubCategories(asset).length && <div className="mt-0.5 text-xs text-slate-500">{assetSubCategories(asset).join(", ")}</div>}
                    </td>
                    <td className="px-3 py-3"><StatusBadge value={asset.status} /></td>
                    <td className="px-3 py-3"><StatusBadge value={asset.condition} /></td>
                    <td className="px-3 py-3 break-words">
                      {asset.assigned_to ? (
                        <button type="button" className="text-left font-bold text-brand hover:underline" onClick={() => viewEmployeeAssets(asset.assigned_to)}>
                          {asset.assigned_to.full_name}
                          <span className="mt-0.5 block text-[11px] font-semibold text-slate-500">View assigned assets</span>
                        </button>
                      ) : "-"}
                    </td>
                    <td className="px-3 py-3">
                      <select
                        className="field !h-10 !min-w-0 !py-1.5 text-sm font-bold"
                        aria-label={`Actions for ${asset.asset_code}`}
                        value=""
                        onChange={(event) => handleAssetAction(asset, event.target.value)}
                      >
                        <option value="">Select</option>
                        <option value="view">View</option>
                        <option value="edit">Edit</option>
                        <option value="assign" disabled={asset.status !== "AVAILABLE"}>Assign</option>
                        <option value="unassign" disabled={asset.status !== "ASSIGNED"}>Unassign</option>
                        <option value="return" disabled={asset.status !== "ASSIGNED"}>Return with condition</option>
                        <option value="maintenance">Maintenance</option>
                        <option value="damaged">Mark damaged</option>
                        <option value="lost">Mark lost</option>
                        <option value="delete">Delete permanently</option>
                      </select>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <PaginationControls page={page} onPrevious={() => load(page.previous, {})} onNext={() => load(page.next, {})} onPageChange={(nextPage) => load(getPageUrl(page, nextPage), {})} />
          </div>
        ) : (
          <EmptyState title="No assets found" message="Create a laptop, mobile, access card, or other company asset to begin tracking." action={<button className="btn-primary" onClick={openCreate}>Add Asset</button>} />
        )}
      </div>

      {modal?.type === "asset" && (
        <Modal title={selectedAsset ? "Edit Asset" : "Create Asset"} onClose={() => setModal(null)}>
          <form onSubmit={saveAsset} className="grid gap-3 md:grid-cols-2">
            <label className="grid gap-1 text-sm font-bold text-slate-600">
              Main category
              <select className="field" required value={form.main_category || ""} onChange={(e) => setForm({ ...form, main_category: e.target.value, custom_main_category: e.target.value === "OTHER" ? form.custom_main_category : "" })}>
                <option value="">Select main category</option>
                {MAIN_CATEGORIES.map((item) => <option key={item} value={item}>{item}</option>)}
                <option value="OTHER">Other</option>
              </select>
              {form.main_category === "OTHER" && <input className="field mt-1" required maxLength="80" placeholder="Enter custom main category" value={form.custom_main_category} onChange={(e) => setForm({ ...form, custom_main_category: e.target.value })} />}
            </label>
            <MultiSelectDropdown
              label="Sub categories"
              options={SUB_CATEGORIES}
              values={form.sub_categories}
              onChange={(sub_categories) => setForm({ ...form, sub_categories })}
            />
            <label className="grid gap-1 text-sm font-bold text-slate-600">Asset code<input className="field" required placeholder="Example: LAP-001" value={form.asset_code || ""} onChange={(e) => setForm({ ...form, asset_code: e.target.value })} /></label>
            <label className="grid gap-1 text-sm font-bold text-slate-600">Asset name<input className="field" required placeholder="Asset name" value={form.asset_name || ""} onChange={(e) => setForm({ ...form, asset_name: e.target.value })} /></label>
            <label className="grid gap-1 text-sm font-bold text-slate-600">Condition<select className="field" value={form.condition || "GOOD"} onChange={(e) => setForm({ ...form, condition: e.target.value })}>{CONDITIONS.map((item) => <option key={item} value={item}>{item}</option>)}</select></label>
            <label className="grid gap-1 text-sm font-bold text-slate-600">Status<select className="field" value={form.status || "AVAILABLE"} disabled={!selectedAsset && !!form.employee_id} onChange={(e) => setForm({ ...form, status: e.target.value })}>{STATUSES.map((item) => <option key={item} value={item}>{item}</option>)}</select></label>
            {!selectedAsset && (
              <div className="md:col-span-2 grid gap-3 rounded-lg border border-emerald-100 bg-emerald-50/50 p-4 md:grid-cols-2">
                <div className="md:col-span-2">
                  <div className="font-black text-ink">Assign now (optional)</div>
                  <p className="mt-1 text-xs font-semibold text-slate-500">Select an employee to assign this asset immediately. One employee can have multiple assets.</p>
                </div>
                <label className="grid gap-1 text-sm font-bold text-slate-600">Employee<select className="field bg-white" value={form.employee_id || ""} onChange={(e) => setForm({ ...form, employee_id: e.target.value, status: e.target.value ? "AVAILABLE" : form.status })}><option value="">Keep unassigned</option>{availableEmployees.map((employee) => <option key={employee.id} value={employee.id}>{employee.full_name} - {employee.c_code}</option>)}</select></label>
                <label className="grid gap-1 text-sm font-bold text-slate-600">Expected return date<input className="field bg-white" type="date" disabled={!form.employee_id} value={form.expected_return_date || ""} onChange={(e) => setForm({ ...form, expected_return_date: e.target.value })} /></label>
                <textarea className="field bg-white md:col-span-2" rows="2" disabled={!form.employee_id} placeholder="Assignment notes" value={form.issue_notes || ""} onChange={(e) => setForm({ ...form, issue_notes: e.target.value })} />
                <label className="md:col-span-2 flex items-center gap-2 text-sm font-semibold text-slate-600"><input type="checkbox" disabled={!form.employee_id} checked={form.acknowledgement_required} onChange={(e) => setForm({ ...form, acknowledgement_required: e.target.checked })} /> Employee acknowledgement required</label>
              </div>
            )}
            <textarea className="field md:col-span-2" rows="3" placeholder="Notes" value={form.notes || ""} onChange={(e) => setForm({ ...form, notes: e.target.value })} />
            <div className="md:col-span-2 flex gap-2"><button className="btn-primary" disabled={saving}>{saving ? "Saving..." : "Save Asset"}</button><button type="button" className="btn-secondary" onClick={() => setModal(null)}>Cancel</button></div>
          </form>
        </Modal>
      )}

      {modal?.type === "view" && (
        <Modal title={`Asset details · ${selectedAsset.asset_code}`} onClose={() => setModal(null)}>
          {modal.loading ? <div className="py-8 text-center font-semibold text-slate-500">Loading asset details...</div> : (
            <div className="grid gap-5">
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <Detail label="Asset" value={selectedAsset.asset_name} />
                <Detail label="Category" value={categoryLabel(selectedAsset)} />
                <Detail label="Status" value={selectedAsset.status} badge />
                <Detail label="Condition" value={selectedAsset.condition} badge />
              </div>
              <section>
                <h3 className="mb-3 flex items-center gap-2 font-black text-ink"><Eye size={17} /> Assignment history</h3>
                {(selectedAsset.assignments || []).length ? (
                  <div className="overflow-x-auto rounded-lg border border-line">
                    <table className="w-full min-w-[620px] text-left text-sm">
                      <thead className="table-head"><tr><th className="p-3">Employee</th><th>Status</th><th>Assigned</th><th>Returned</th><th>Condition</th></tr></thead>
                      <tbody>{selectedAsset.assignments.map((assignment) => (
                        <tr key={assignment.id} className="table-row">
                          <td className="p-3 font-bold text-ink">{assignment.employee?.full_name || "-"}<div className="text-xs font-semibold text-slate-500">{assignment.employee?.c_code || ""}</div></td>
                          <td><StatusBadge value={assignment.assignment_status} /></td>
                          <td>{assignment.assigned_date || "-"}</td>
                          <td>{assignment.returned_date || "-"}</td>
                          <td>{assignment.return_condition || assignment.issue_condition || "-"}</td>
                        </tr>
                      ))}</tbody>
                    </table>
                  </div>
                ) : <div className="rounded-lg border border-dashed border-line p-5 text-sm font-semibold text-slate-500">This asset has not been assigned yet.</div>}
              </section>
            </div>
          )}
        </Modal>
      )}

      {modal?.type === "employee-assets" && (
        <Modal title={`${modal.employee.full_name}'s assigned assets`} onClose={() => setModal(null)}>
          {modal.loading ? <div className="py-8 text-center font-semibold text-slate-500">Loading assigned assets...</div> : modal.assets.length ? (
            <div className="grid gap-3">
              {modal.assets.map((asset) => (
                <div key={asset.id} className="flex flex-col gap-3 rounded-lg border border-line bg-slate-50 p-4 sm:flex-row sm:items-center sm:justify-between">
                  <div>
                    <div className="font-black text-ink">{asset.asset_name}</div>
                    <div className="mt-1 text-xs font-semibold text-slate-500">{asset.asset_code} · {categoryLabel(asset) === "-" ? "Uncategorised" : categoryLabel(asset)}</div>
                  </div>
                  <div className="flex items-center gap-2"><StatusBadge value={asset.condition} /><button type="button" className="btn-secondary" onClick={() => openView(asset)}><Eye size={15} /> View</button><button type="button" className="btn-danger" onClick={() => unassignAsset(asset)}><UserMinus size={15} /> Unassign</button></div>
                </div>
              ))}
            </div>
          ) : <div className="rounded-lg border border-dashed border-line p-5 text-sm font-semibold text-slate-500">No assets are currently assigned to this employee.</div>}
        </Modal>
      )}

      {modal?.type === "assign" && (
        <Modal title={`Assign ${selectedAsset.asset_code}`} onClose={() => setModal(null)}>
          <form onSubmit={assignAsset} className="grid gap-3">
            <select className="field" required value={assignForm.employee_id} onChange={(e) => setAssignForm({ ...assignForm, employee_id: e.target.value })}><option value="">Select employee</option>{availableEmployees.map((employee) => <option key={employee.id} value={employee.id}>{employee.full_name} - {employee.c_code}</option>)}</select>
            <label className="grid gap-1 text-sm font-bold text-slate-600">
              Expected return date
              <input className="field" type="date" value={assignForm.expected_return_date} onChange={(e) => setAssignForm({ ...assignForm, expected_return_date: e.target.value })} />
            </label>
            <select className="field" value={assignForm.issue_condition} onChange={(e) => setAssignForm({ ...assignForm, issue_condition: e.target.value })}>{["NEW", "GOOD", "FAIR", "DAMAGED"].map((item) => <option key={item} value={item}>{item}</option>)}</select>
            <textarea className="field" rows="3" placeholder="Issue notes" value={assignForm.issue_notes} onChange={(e) => setAssignForm({ ...assignForm, issue_notes: e.target.value })} />
            <label className="flex items-center gap-2 rounded-md border border-line p-3 font-semibold"><input type="checkbox" checked={assignForm.acknowledgement_required} onChange={(e) => setAssignForm({ ...assignForm, acknowledgement_required: e.target.checked })} /> Acknowledgement required</label>
            <div className="flex gap-2"><button className="btn-primary" disabled={saving}>Assign Asset</button><button type="button" className="btn-secondary" onClick={() => setModal(null)}>Cancel</button></div>
          </form>
        </Modal>
      )}

      {modal?.type === "return" && (
        <Modal title={`Return ${selectedAsset.asset_code}`} onClose={() => setModal(null)}>
          <form onSubmit={returnAsset} className="grid gap-3">
            <input className="field" type="date" value={returnForm.returned_date} onChange={(e) => setReturnForm({ ...returnForm, returned_date: e.target.value })} />
            <select className="field" value={returnForm.return_condition} onChange={(e) => setReturnForm({ ...returnForm, return_condition: e.target.value })}>{["GOOD", "FAIR", "DAMAGED", "LOST"].map((item) => <option key={item} value={item}>{item}</option>)}</select>
            <textarea className="field" rows="3" placeholder="Return notes" value={returnForm.return_notes} onChange={(e) => setReturnForm({ ...returnForm, return_notes: e.target.value })} />
            <div className="flex gap-2"><button className="btn-primary" disabled={saving}>Complete Return</button><button type="button" className="btn-secondary" onClick={() => setModal(null)}>Cancel</button></div>
          </form>
        </Modal>
      )}

      {modal?.type === "maintenance" && (
        <Modal title={`Maintenance for ${selectedAsset.asset_code}`} onClose={() => setModal(null)}>
          <form onSubmit={saveMaintenance} className="grid gap-3">
            <select className="field" value={maintenanceForm.maintenance_type} onChange={(e) => setMaintenanceForm({ ...maintenanceForm, maintenance_type: e.target.value })}>{["REPAIR", "SERVICE", "WARRANTY_CLAIM", "UPGRADE", "OTHER"].map((item) => <option key={item} value={item}>{item}</option>)}</select>
            <textarea className="field" required rows="3" placeholder="Description" value={maintenanceForm.description} onChange={(e) => setMaintenanceForm({ ...maintenanceForm, description: e.target.value })} />
            <div className="grid gap-3 sm:grid-cols-2"><input className="field" type="number" min="0" step="0.01" placeholder="Cost" value={maintenanceForm.cost} onChange={(e) => setMaintenanceForm({ ...maintenanceForm, cost: e.target.value })} /><input className="field" placeholder="Vendor" value={maintenanceForm.vendor_name} onChange={(e) => setMaintenanceForm({ ...maintenanceForm, vendor_name: e.target.value })} /></div>
            <div className="grid gap-3 sm:grid-cols-2"><input className="field" type="date" value={maintenanceForm.start_date} onChange={(e) => setMaintenanceForm({ ...maintenanceForm, start_date: e.target.value })} /><input className="field" type="date" value={maintenanceForm.end_date} onChange={(e) => setMaintenanceForm({ ...maintenanceForm, end_date: e.target.value })} /></div>
            <select className="field" value={maintenanceForm.status} onChange={(e) => setMaintenanceForm({ ...maintenanceForm, status: e.target.value })}>{["OPEN", "IN_PROGRESS", "COMPLETED", "CANCELLED"].map((item) => <option key={item} value={item}>{item}</option>)}</select>
            <div className="flex gap-2"><button className="btn-primary" disabled={saving}>Save Maintenance</button><button type="button" className="btn-secondary" onClick={() => setModal(null)}>Cancel</button></div>
          </form>
        </Modal>
      )}
    </>
  );
}

function Modal({ title, children, onClose }) {
  return (
    <div className="modal-backdrop">
      <div className="max-h-[90vh] w-full max-w-3xl overflow-y-auto rounded-lg border border-line bg-white p-5 shadow-2xl">
        <div className="mb-4 flex items-center justify-between gap-3">
          <h2 className="text-xl font-black text-ink">{title}</h2>
          <button className="btn-secondary !w-auto" onClick={onClose}>Close</button>
        </div>
        {children}
      </div>
    </div>
  );
}

function Detail({ label, value, badge = false }) {
  return (
    <div className="rounded-lg border border-line bg-slate-50 p-3">
      <div className="text-[11px] font-black uppercase text-slate-400">{label}</div>
      <div className="mt-2 font-bold text-ink">{badge ? <StatusBadge value={value} /> : (value || "-")}</div>
    </div>
  );
}

function MultiSelectDropdown({ label, options, values, onChange }) {
  const [customValue, setCustomValue] = useState("");

  function toggleValue(value) {
    onChange(values.includes(value) ? values.filter((item) => item !== value) : [...values, value]);
  }

  function addCustomValue() {
    const value = customValue.trim();
    if (!value || values.some((item) => item.toLowerCase() === value.toLowerCase())) return;
    onChange([...values, value]);
    setCustomValue("");
  }

  return (
    <div className="grid content-start gap-1 text-sm font-bold text-slate-600">
      <span>{label}</span>
      <details className="group relative">
        <summary className="field flex cursor-pointer list-none items-center justify-between gap-3 [&::-webkit-details-marker]:hidden">
          <span className={values.length ? "truncate text-ink" : "truncate text-slate-400"}>{values.length ? `${values.length} selected` : "Select one or more"}</span>
          <ChevronDown size={17} className="shrink-0 transition-transform group-open:rotate-180" />
        </summary>
        <div className="absolute left-0 right-0 z-50 mt-1 overflow-hidden rounded-lg border border-line bg-white shadow-xl">
          <div className="max-h-56 overflow-y-auto p-2">
            {options.map((option) => (
              <label key={option} className="flex cursor-pointer items-center gap-3 rounded-md px-3 py-2.5 font-semibold text-ink hover:bg-emerald-50">
                <input type="checkbox" checked={values.includes(option)} onChange={() => toggleValue(option)} />
                {option}
              </label>
            ))}
          </div>
          <div className="border-t border-line bg-slate-50 p-2">
            <div className="flex gap-2">
              <input className="field !h-10 bg-white" maxLength="80" placeholder="Add other sub category" value={customValue} onChange={(e) => setCustomValue(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); addCustomValue(); } }} />
              <button type="button" className="btn-secondary !h-10 !w-auto" onClick={addCustomValue}>Add</button>
            </div>
          </div>
        </div>
      </details>
      {!!values.length && (
        <div className="mt-1 flex flex-wrap gap-1.5">
          {values.map((value) => (
            <span key={value} className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-bold text-brand">
              {value}
              <button type="button" aria-label={`Remove ${value}`} className="rounded-full hover:bg-emerald-100" onClick={() => toggleValue(value)}><X size={13} /></button>
            </span>
          ))}
        </div>
      )}
    </div>
  );
}
