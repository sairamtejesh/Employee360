import { useEffect, useState } from "react";
import { Building2, Plus, Search, ShieldOff } from "lucide-react";
import api from "../../api/client.js";
import { getList, getPageInfo, getPageUrl } from "../../api/response.js";
import DataState from "../../components/DataState.jsx";
import PageHeader from "../../components/PageHeader.jsx";
import PaginationControls from "../../components/PaginationControls.jsx";
import { useSweetAlert } from "../../components/SweetAlertProvider.jsx";

const emptyForm = {
  name: "",
  email: "",
  phone: "",
  address: "",
  plan: "STARTER",
  subscription_expiry: "",
  max_employees: 50,
  status: "TRIAL",
};

export default function SuperAdminOrganizations() {
  const alert = useSweetAlert();
  const [organizations, setOrganizations] = useState([]);
  const [page, setPage] = useState({ count: 0, next: null, previous: null, hasNext: false, hasPrevious: false });
  const [form, setForm] = useState(emptyForm);
  const [filters, setFilters] = useState({ search: "", status: "" });
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const load = (url = "/super-admin/organizations/", params = filters) => {
    setLoading(true);
    api.get(url, { params })
      .then((res) => {
        setOrganizations(getList(res));
        setPage(getPageInfo(res));
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  async function submit(e) {
    e.preventDefault();
    setSaving(true);
    try {
      const payload = { ...form, subscription_expiry: form.subscription_expiry || null };
      await api.post("/super-admin/organizations/", payload);
      setForm(emptyForm);
      await alert.success("Organization created", "Login credentials were generated and sent to the organization email.");
      load();
    } catch (err) {
      alert.error("Organization not created", err.message || "Please check the organization details.");
    } finally {
      setSaving(false);
    }
  }

  async function suspend(org) {
    const confirmed = await alert.confirm("Suspend organization?", `${org.name} users will be deactivated.`);
    if (!confirmed) return;
    await api.delete(`/super-admin/organizations/${org.id}/`);
    await alert.success("Organization suspended", `${org.name} is no longer active.`);
    load();
  }

  return (
    <DataState loading={loading} error={error}>
      <PageHeader
        eyebrow="Tenant management"
        title="Organizations"
        description="Create tenants, send admin credentials, monitor usage, and suspend organizations when needed."
      />
      <div className="grid gap-5 xl:grid-cols-[0.85fr_1.15fr]">
        <form onSubmit={submit} className="panel p-5">
          <h2 className="mb-4 flex items-center gap-2 text-lg font-bold"><Plus size={18} /> Create Organization</h2>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="sm:col-span-2"><span className="mb-1 block text-sm font-semibold text-slate-600">Organization Name</span><input required className="field" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></label>
            <label><span className="mb-1 block text-sm font-semibold text-slate-600">Organization Email</span><input required className="field" type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></label>
            <label><span className="mb-1 block text-sm font-semibold text-slate-600">Phone</span><input className="field" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} /></label>
            <label><span className="mb-1 block text-sm font-semibold text-slate-600">Plan</span><select className="field" value={form.plan} onChange={(e) => setForm({ ...form, plan: e.target.value })}><option value="STARTER">Starter</option><option value="BUSINESS">Business</option><option value="ENTERPRISE">Enterprise</option></select></label>
            <label><span className="mb-1 block text-sm font-semibold text-slate-600">Status</span><select className="field" value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })}><option value="TRIAL">Trial</option><option value="ACTIVE">Active</option><option value="SUSPENDED">Suspended</option><option value="EXPIRED">Expired</option></select></label>
            <label><span className="mb-1 block text-sm font-semibold text-slate-600">Max Employees</span><input className="field" type="number" min="1" value={form.max_employees} onChange={(e) => setForm({ ...form, max_employees: e.target.value })} /></label>
            <label><span className="mb-1 block text-sm font-semibold text-slate-600">Subscription Expiry</span><input className="field" type="date" value={form.subscription_expiry} onChange={(e) => setForm({ ...form, subscription_expiry: e.target.value })} /></label>
            <label className="sm:col-span-2"><span className="mb-1 block text-sm font-semibold text-slate-600">Address</span><textarea className="field min-h-24" value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} /></label>
          </div>
          <button className="btn-primary mt-4 w-full" disabled={saving}>{saving ? "Creating..." : "Create and Send Credentials"}</button>
        </form>

        <section className="panel p-5">
          <div className="mb-4 flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
            <h2 className="flex items-center gap-2 text-lg font-bold"><Building2 size={18} /> Tenant Directory</h2>
            <div className="flex gap-2">
              <input className="field" placeholder="Search" value={filters.search} onChange={(e) => setFilters({ ...filters, search: e.target.value })} />
              <select className="field" value={filters.status} onChange={(e) => setFilters({ ...filters, status: e.target.value })}>
                <option value="">All</option>
                <option value="TRIAL">Trial</option>
                <option value="ACTIVE">Active</option>
                <option value="SUSPENDED">Suspended</option>
                <option value="EXPIRED">Expired</option>
              </select>
              <button className="btn-secondary" onClick={load} type="button"><Search size={16} /></button>
            </div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="table-head"><tr><th className="p-3">Company</th><th>Email</th><th>Plan</th><th>Status</th><th>Limit</th><th>Admin</th><th></th></tr></thead>
              <tbody>
                {organizations.map((org) => (
                  <tr className="table-row" key={org.id}>
                    <td className="p-3 font-bold">{org.name}</td>
                    <td>{org.email}</td>
                    <td>{org.plan}</td>
                    <td>{org.status}</td>
                    <td>{org.usage?.employees ?? 0}/{org.max_employees}</td>
                    <td>{org.admin_user?.email || "-"}</td>
                    <td><button className="btn-danger" type="button" onClick={() => suspend(org)} disabled={org.status === "SUSPENDED"} title="Suspend organization"><ShieldOff size={15} /></button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <PaginationControls page={page} onPrevious={() => load(page.previous, {})} onNext={() => load(page.next, {})} onPageChange={(nextPage) => load(getPageUrl(page, nextPage), {})} />
        </section>
      </div>
    </DataState>
  );
}
