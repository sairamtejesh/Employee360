import { useCallback, useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { Loader2, LockKeyhole } from "lucide-react";
import api from "../../api/client.js";
import BrandMark from "../../components/BrandMark.jsx";
import useAsyncAction from "../../hooks/useAsyncAction.js";
import { getUser, isAuthenticated, saveSession } from "../../utils/auth.js";

function dashboardFor(user) {
  if (user?.role === "SUPER_ADMIN") return "/super-admin/dashboard";
  if (["ADMIN", "ORG_ADMIN", "SUB_ADMIN"].includes(user?.role)) return "/admin/dashboard";
  return "/employee/dashboard";
}

export default function ChangeRequiredPassword() {
  const navigate = useNavigate();
  const user = getUser();
  const [form, setForm] = useState({ new_password: "", confirm_password: "" });

  if (!isAuthenticated()) return <Navigate to="/admin/login" replace />;
  if (!user?.must_reset_password) return <Navigate to={dashboardFor(user)} replace />;

  const change = useCallback(async () => {
    if (!form.new_password) throw { message: "Enter a new password." };
    const res = await api.post("/auth/password/change-required/", form);
    await saveSession(res.data);
    navigate(dashboardFor(res.data.user), { replace: true });
  }, [form, navigate]);

  const { run, loading, error } = useAsyncAction(change);

  return (
    <div className="super-login-shell">
      <form onSubmit={(event) => { event.preventDefault(); run().catch(() => {}); }} className="login-shell super-login-card">
        <div className="login-hero">
          <BrandMark size="lg" />
          <h1 className="mt-4 text-3xl font-black">Set New Password</h1>
          <p className="mt-2 text-sm leading-6 text-white/72">You must change your temporary password before opening the dashboard.</p>
        </div>
        <div className="space-y-3 p-6">
          <label className="block"><span className="mb-1 flex items-center gap-2 text-sm font-semibold text-slate-600"><LockKeyhole size={15} /> New password</span><input className="field" type="password" value={form.new_password} disabled={loading} onChange={(event) => setForm({ ...form, new_password: event.target.value })} /></label>
          <label className="block"><span className="mb-1 text-sm font-semibold text-slate-600">Confirm password</span><input className="field" type="password" value={form.confirm_password} disabled={loading} onChange={(event) => setForm({ ...form, confirm_password: event.target.value })} /></label>
          {error && <p className="text-sm text-accent">{error}</p>}
          <button className="btn-primary w-full" disabled={loading}>{loading && <Loader2 size={16} className="animate-spin" />} Save Password</button>
        </div>
      </form>
    </div>
  );
}
