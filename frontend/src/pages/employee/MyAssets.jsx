import { useEffect, useState } from "react";
import { CheckCircle2, ClipboardCheck, Laptop, Monitor, Mouse, PackageCheck, RotateCcw, Smartphone, Wifi } from "lucide-react";
import api from "../../api/client.js";
import StatusBadge from "../../components/StatusBadge.jsx";
import { useSweetAlert } from "../../components/SweetAlertProvider.jsx";

function assetIcon(category = "", name = "") {
  const text = `${category} ${name}`.toLowerCase();
  if (text.includes("mobile") || text.includes("sim")) return Smartphone;
  if (text.includes("monitor") || text.includes("desktop")) return Monitor;
  if (text.includes("keyboard") || text.includes("mouse")) return Mouse;
  if (text.includes("access") || text.includes("id card")) return Wifi;
  return Laptop;
}

function assetCategoryLabel(asset = {}) {
  const subCategories = Array.isArray(asset.sub_categories) && asset.sub_categories.length
    ? asset.sub_categories
    : String(asset.sub_category || "").split(",").map((item) => item.trim()).filter(Boolean);
  return [asset.main_category || asset.category_name, subCategories.join(", ")].filter(Boolean).join(" / ") || "Asset";
}

export function AssetVisual({ asset }) {
  const Icon = assetIcon(asset?.main_category || asset?.category_name, asset?.asset_name);
  return (
    <div className="relative grid min-h-32 place-items-center overflow-hidden rounded-md border border-slate-100 bg-[linear-gradient(135deg,#f0fdfa_0%,#f8fafc_48%,#eff6ff_100%)]">
      <div className="absolute left-3 top-3 max-w-[calc(100%-1.5rem)] truncate rounded-full bg-white/80 px-2 py-1 text-[10px] font-black uppercase text-slate-500 shadow-sm">{assetCategoryLabel(asset)}</div>
      <div className="rounded-full bg-white p-5 text-emerald-700 shadow-xl shadow-emerald-900/10">
        <Icon size={48} strokeWidth={1.8} />
      </div>
    </div>
  );
}

export function EmployeeAssetCard({ assignment, onAcknowledge, onReturnRequest }) {
  const asset = assignment.asset || {};
  return (
    <div className="rounded-md border border-line bg-white p-3 shadow-sm transition hover:border-emerald-200 hover:shadow-md">
      <AssetVisual asset={asset} />
      <div className="mt-4 flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="text-xs font-black uppercase text-brand">{asset.asset_code}</div>
          <h3 className="mt-1 truncate text-lg font-black text-ink">{asset.asset_name}</h3>
          <p className="mt-1 text-sm font-semibold text-slate-500">{[asset.brand, asset.model].filter(Boolean).join(" / ") || asset.serial_number || "Company issued asset"}</p>
        </div>
        <StatusBadge value={assignment.assignment_status} />
      </div>
      <div className="mt-4 grid gap-2 text-sm sm:grid-cols-2">
        <div className="rounded-md bg-slate-50 p-3">
          <div className="text-xs font-bold uppercase text-slate-400">Assigned</div>
          <div className="mt-1 font-black text-ink">{assignment.assigned_date || "-"}</div>
        </div>
        <div className="rounded-md bg-slate-50 p-3">
          <div className="text-xs font-bold uppercase text-slate-400">Expected return</div>
          <div className="mt-1 font-black text-ink">{assignment.expected_return_date || "Not set"}</div>
        </div>
        <div className="rounded-md bg-slate-50 p-3">
          <div className="text-xs font-bold uppercase text-slate-400">Condition</div>
          <div className="mt-1 font-black text-ink">{assignment.issue_condition}</div>
        </div>
        <div className="rounded-md bg-slate-50 p-3">
          <div className="text-xs font-bold uppercase text-slate-400">Acknowledgement</div>
          <div className="mt-1 font-black text-ink">{assignment.employee_acknowledged ? "Received" : "Pending"}</div>
        </div>
      </div>
      {assignment.issue_notes && <p className="mt-3 rounded-md border border-line bg-white px-3 py-2 text-sm leading-6 text-slate-600">{assignment.issue_notes}</p>}
      <div className="mt-4 flex flex-col gap-2 sm:flex-row">
        <button className="btn-primary flex-1" disabled={assignment.employee_acknowledged} onClick={() => onAcknowledge?.(assignment)}>
          <CheckCircle2 size={16} /> {assignment.employee_acknowledged ? "Acknowledged" : "Acknowledge"}
        </button>
        <button className="btn-secondary flex-1" disabled={assignment.assignment_status === "RETURN_REQUESTED"} onClick={() => onReturnRequest?.(assignment)}>
          <RotateCcw size={16} /> {assignment.assignment_status === "RETURN_REQUESTED" ? "Return Requested" : "Request Return"}
        </button>
      </div>
    </div>
  );
}

export default function MyAssets({ compact = false }) {
  const alert = useSweetAlert();
  const [data, setData] = useState({ profile: {}, current_assets: [], history: [] });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = async () => {
    setLoading(true);
    setError("");
    try {
      const response = await api.get("/employee/assets/");
      setData(response.data || { profile: {}, current_assets: [], history: [] });
    } catch (err) {
      setError(err.message || "Could not load assets.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  const currentAssets = data.current_assets || [];
  const history = data.history || [];
  const acknowledgedCount = currentAssets.filter((assignment) => assignment.employee_acknowledged).length;
  const returnRequestedCount = currentAssets.filter((assignment) => assignment.assignment_status === "RETURN_REQUESTED").length;

  async function acknowledge(assignment) {
    try {
      await api.post(`/employee/assets/${assignment.id}/acknowledge/`, {});
      await alert.success("Asset acknowledged", "Your received status is updated.");
      load();
    } catch (err) {
      alert.error("Could not acknowledge", err.message || "Please try again.");
    }
  }

  async function requestReturn(assignment) {
    const confirmed = await alert.confirm("Request asset return?", "Admin will be notified for collection.", "Request return");
    if (!confirmed) return;
    try {
      await api.post(`/employee/assets/${assignment.id}/return-request/`, {});
      await alert.success("Return requested", "Admin has been notified.");
      load();
    } catch (err) {
      alert.error("Could not request return", err.message || "Please try again.");
    }
  }

  return (
    <div className={compact ? "" : "space-y-5"}>
      {!compact && (
        <div className="employee-hero overflow-hidden rounded-lg border border-white/80 p-5 shadow-sm md:p-6">
          <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
            <div>
              <div className="text-xs font-bold uppercase text-brand">My assets</div>
              <h1 className="mt-2 text-2xl font-black text-ink md:text-4xl">Company assets assigned to you</h1>
              <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-600">Review issued equipment, confirm receipt, and request returns from one focused workspace.</p>
            </div>
            <div className="rounded-md border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-black text-emerald-800">
              <Laptop className="mr-2 inline" size={16} /> {currentAssets.length} active asset{currentAssets.length === 1 ? "" : "s"}
            </div>
          </div>
        </div>
      )}

      <div className="grid gap-3 md:grid-cols-3">
        <div className="rounded-md border border-emerald-100 bg-emerald-50 px-4 py-3 text-emerald-900">
          <div className="flex items-center gap-2 text-xs font-black uppercase"><PackageCheck size={15} /> Active custody</div>
          <div className="mt-2 text-2xl font-black">{currentAssets.length}</div>
          <div className="mt-1 text-xs font-semibold opacity-80">Assets currently assigned</div>
        </div>
        <div className="rounded-md border border-blue-100 bg-blue-50 px-4 py-3 text-blue-900">
          <div className="flex items-center gap-2 text-xs font-black uppercase"><ClipboardCheck size={15} /> Acknowledged</div>
          <div className="mt-2 text-2xl font-black">{acknowledgedCount}</div>
          <div className="mt-1 text-xs font-semibold opacity-80">Receipt confirmed</div>
        </div>
        <div className="rounded-md border border-amber-100 bg-amber-50 px-4 py-3 text-amber-900">
          <div className="flex items-center gap-2 text-xs font-black uppercase"><RotateCcw size={15} /> Return requests</div>
          <div className="mt-2 text-2xl font-black">{returnRequestedCount}</div>
          <div className="mt-1 text-xs font-semibold opacity-80">Awaiting admin action</div>
        </div>
      </div>

      {error && <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm font-semibold text-accent">{error}</div>}
      {loading ? (
        <div className="grid gap-4 lg:grid-cols-2">
          {[1, 2].map((item) => <div key={item} className="h-80 animate-pulse rounded-md bg-slate-100" />)}
        </div>
      ) : currentAssets.length ? (
        <div className="grid gap-4 lg:grid-cols-2">
          {currentAssets.map((assignment) => <EmployeeAssetCard key={assignment.id} assignment={assignment} onAcknowledge={acknowledge} onReturnRequest={requestReturn} />)}
        </div>
      ) : (
        <div className="rounded-md border border-dashed border-line bg-white p-6 text-center">
          <div className="mx-auto grid h-14 w-14 place-items-center rounded-full bg-slate-100 text-slate-500"><PackageCheck size={24} /></div>
          <h2 className="mt-3 text-lg font-black text-ink">No company assets assigned</h2>
          <p className="mt-1 text-sm text-slate-500">Assigned laptops, mobiles, cards, and accessories will appear here.</p>
        </div>
      )}

      {!compact && history.length > 0 && (
        <div className="panel overflow-hidden">
          <div className="border-b border-line p-4">
            <h2 className="font-black text-ink">Asset history</h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="table-head"><tr><th className="p-3">Asset</th><th>Code</th><th>Status</th><th>Assigned</th><th>Returned</th></tr></thead>
              <tbody>
                {history.map((assignment) => (
                  <tr key={assignment.id} className="table-row">
                    <td className="p-3 font-semibold">{assignment.asset?.asset_name}</td>
                    <td>{assignment.asset?.asset_code}</td>
                    <td><StatusBadge value={assignment.assignment_status} /></td>
                    <td>{assignment.assigned_date || "-"}</td>
                    <td>{assignment.returned_date || "-"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
