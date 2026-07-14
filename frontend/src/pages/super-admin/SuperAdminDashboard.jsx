import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, Building2, CircleDollarSign, Crown, KeyRound, ShieldCheck, UsersRound } from "lucide-react";
import api from "../../api/client.js";
import { getList } from "../../api/response.js";
import DataState from "../../components/DataState.jsx";
import PageHeader from "../../components/PageHeader.jsx";
import StatCard from "../../components/StatCard.jsx";

export default function SuperAdminDashboard() {
  const [data, setData] = useState({});
  const [organizations, setOrganizations] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([
      api.get("/super-admin/dashboard/"),
      api.get("/super-admin/organizations/"),
    ])
      .then(([dashboardRes, organizationsRes]) => {
        setData(dashboardRes.data);
        setOrganizations(getList(organizationsRes).slice(0, 5));
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  return (
    <DataState loading={loading} error={error}>
      <PageHeader
        eyebrow="Platform owner"
        title="Super Admin Dashboard"
        description="Monitor organizations, subscriptions, users, support signals, and platform health from one control center."
        actions={<Link className="btn-primary" to="/super-admin/organizations">Create Organization</Link>}
      />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
        <StatCard label="Organizations" value={data.total_organizations} icon={Building2} />
        <StatCard label="Active" value={data.active_organizations} icon={ShieldCheck} tone="brand" />
        <StatCard label="Trials" value={data.trial_organizations} icon={Crown} tone="notice" />
        <StatCard label="Suspended" value={data.suspended_organizations} icon={CircleDollarSign} tone="accent" />
        <StatCard label="Users" value={data.total_users} icon={UsersRound} tone="slate" />
      </div>
      <div className="mt-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
        <StatCard label="Login Success Today" value={data.security?.login_success_today || 0} icon={ShieldCheck} tone="brand" />
        <StatCard label="Failed Logins Today" value={data.security?.failed_logins_today || 0} icon={AlertTriangle} tone="accent" />
        <StatCard label="Password Resets Today" value={data.security?.password_resets_today || 0} icon={KeyRound} tone="notice" />
        <StatCard label="Root Active" value={data.security?.root_super_admin?.is_active ? "Yes" : "No"} icon={Crown} tone="brand" />
        <StatCard label="Root OTP" value={data.security?.root_super_admin?.otp_login_enabled ? "Enabled" : "Off"} icon={ShieldCheck} tone="slate" />
      </div>
      <div className="mt-5 grid gap-4 lg:grid-cols-3">
        <section className="panel p-5 lg:col-span-2">
          <div className="flex items-center justify-between gap-3">
            <h2 className="text-lg font-bold">Recent organizations</h2>
            <Link className="btn-secondary" to="/super-admin/organizations">View all</Link>
          </div>
          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="table-head"><tr><th className="p-3">Organization</th><th>Email</th><th>Plan</th><th>Status</th><th>Users</th></tr></thead>
              <tbody>
                {organizations.map((org) => (
                  <tr className="table-row" key={org.id}>
                    <td className="p-3 font-bold">{org.name}</td>
                    <td>{org.email}</td>
                    <td>{org.plan}</td>
                    <td>{org.status}</td>
                    <td>{org.usage?.users ?? 0}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
        <section className="panel p-5">
          <h2 className="text-lg font-bold">SaaS readiness</h2>
          <div className="mt-4 grid gap-3 text-sm font-semibold text-slate-600">
            <div className="rounded-md bg-blue-50 p-3 text-blue-800">Organization provisioning enabled</div>
            <div className="rounded-md bg-cyan-50 p-3 text-cyan-800">Credential email flow enabled</div>
            <div className="rounded-md bg-slate-50 p-3 text-slate-700">Tenant model ready for data isolation rollout</div>
          </div>
        </section>
      </div>
      <div className="mt-5 grid gap-4 lg:grid-cols-2">
        <section className="panel p-5">
          <div className="flex items-center justify-between gap-3">
            <h2 className="text-lg font-bold">Recent failed logins</h2>
          </div>
          <div className="mt-4 grid gap-2">
            {(data.security?.recent_failed_logins || []).map((item, index) => (
              <div key={`${item.email}-${index}`} className="rounded-md border border-line p-3 text-sm">
                <div className="font-bold text-ink">{item.email || "Unknown"}</div>
                <div className="mt-1 text-xs font-semibold text-slate-500">{item.method} - {item.failure_reason || "Failed"} - {item.ip_address || "No IP"}</div>
              </div>
            ))}
            {!data.security?.recent_failed_logins?.length && <div className="rounded-md border border-dashed border-line p-4 text-sm font-semibold text-slate-500">No recent failed logins.</div>}
          </div>
        </section>
        <section className="panel p-5">
          <h2 className="text-lg font-bold">Root super admin</h2>
          <div className="mt-4 rounded-md border border-line p-4 text-sm font-semibold text-slate-600">
            <div className="text-ink">{data.security?.root_super_admin?.email || "superadmin@example.com"}</div>
            <div className="mt-2">Last login: {data.security?.root_super_admin?.last_login ? new Date(data.security.root_super_admin.last_login).toLocaleString() : "Not available"}</div>
            <div className="mt-2">OTP login: {data.security?.root_super_admin?.otp_login_enabled ? "Enabled" : "Disabled"}</div>
          </div>
        </section>
      </div>
    </DataState>
  );
}
