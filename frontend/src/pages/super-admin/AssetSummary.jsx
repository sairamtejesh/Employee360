import { useEffect, useState } from "react";
import { Building2, Laptop, PackageCheck, Plus, ShieldAlert, Wrench } from "lucide-react";
import api from "../../api/client.js";
import PageHeader from "../../components/PageHeader.jsx";
import StatCard from "../../components/StatCard.jsx";
import { useSweetAlert } from "../../components/SweetAlertProvider.jsx";

export default function AssetSummary() {
  const alert = useSweetAlert();
  const [summary, setSummary] = useState({ totals: {}, organizations: [] });
  const [categories, setCategories] = useState([]);
  const [name, setName] = useState("");

  const load = async () => {
    const [summaryRes, categoryRes] = await Promise.all([
      api.get("/super-admin/assets/summary/"),
      api.get("/super-admin/assets/categories/"),
    ]);
    setSummary(summaryRes.data || { totals: {}, organizations: [] });
    setCategories(categoryRes.data || []);
  };

  useEffect(() => { load(); }, []);

  async function createCategory(event) {
    event.preventDefault();
    if (!name.trim()) return;
    try {
      await api.post("/super-admin/assets/categories/", { name });
      setName("");
      await alert.success("Category created", "Global asset category is available to organizations.");
      load();
    } catch (err) {
      alert.error("Category failed", err.message || "Could not create category.");
    }
  }

  const totals = summary.totals || {};
  const organizations = summary.organizations || [];

  return (
    <>
      <PageHeader eyebrow="Platform inventory" title="Asset Summary" description="Organization-wise company asset counts and global asset category management." />
      <div className="mb-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        <StatCard label="Total Assets" value={totals.total_assets || 0} icon={Laptop} tone="brand" hint="Across organizations" />
        <StatCard label="Assigned" value={totals.assigned || 0} icon={PackageCheck} tone="violet" hint="With employees" />
        <StatCard label="Available" value={totals.available || 0} icon={PackageCheck} tone="sky" hint="Ready assets" />
        <StatCard label="Under Repair" value={totals.under_repair || 0} icon={Wrench} tone="notice" hint="Maintenance" />
        <StatCard label="Lost/Damaged" value={(totals.lost || 0) + (totals.damaged || 0)} icon={ShieldAlert} tone="accent" hint="Risk items" />
      </div>
      <div className="grid gap-5 xl:grid-cols-[1fr_22rem]">
        <div className="panel overflow-hidden">
          <div className="border-b border-line p-4"><h2 className="font-black text-ink">Organization assets</h2></div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="table-head"><tr><th className="p-3">Organization</th><th>Total</th><th>Assigned</th><th>Available</th><th>Damaged</th><th>Lost</th><th>Under Repair</th><th>Asset Value</th></tr></thead>
              <tbody>
                {organizations.map((org) => (
                  <tr key={org.organization_id} className="table-row">
                    <td className="p-3 font-black text-ink"><Building2 className="mr-2 inline" size={15} />{org.organization__name || "Unknown"}</td>
                    <td>{org.total_assets}</td><td>{org.assigned}</td><td>{org.available}</td><td>{org.damaged}</td><td>{org.lost}</td><td>{org.under_repair}</td><td>{org.total_asset_value || 0}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
        <div className="panel p-4">
          <h2 className="font-black text-ink">Global categories</h2>
          <form onSubmit={createCategory} className="mt-4 flex gap-2">
            <input className="field" placeholder="Category name" value={name} onChange={(e) => setName(e.target.value)} />
            <button className="btn-primary !w-auto"><Plus size={16} /></button>
          </form>
          <div className="mt-4 flex flex-wrap gap-2">
            {categories.map((category) => <span key={category.id} className="rounded-full border border-line bg-slate-50 px-3 py-1 text-xs font-black text-slate-600">{category.name}</span>)}
          </div>
        </div>
      </div>
    </>
  );
}
