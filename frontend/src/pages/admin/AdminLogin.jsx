import { useCallback, useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { Loader2, Mail, ShieldCheck } from "lucide-react";
import api from "../../api/client.js";
import BrandMark from "../../components/BrandMark.jsx";
import useAsyncAction from "../../hooks/useAsyncAction.js";
import { getUser, isAuthenticated, saveSession } from "../../utils/auth.js";
import { trimValue } from "../../utils/validation.js";

export default function AdminLogin() {
  const navigate = useNavigate();
  const [form, setForm] = useState({ email: "", otp: "" });
  const [otpSent, setOtpSent] = useState(false);
  const [sentEmail, setSentEmail] = useState("");
  const user = getUser();

  if (isAuthenticated()) {
    const target = user?.role === "SUPER_ADMIN" ? "/super-admin/dashboard" : ["ADMIN", "ORG_ADMIN", "SUB_ADMIN"].includes(user?.role) ? "/admin/dashboard" : "/employee/dashboard";
    return <Navigate to={target} replace />;
  }

  const requestOtp = useCallback(async () => {
    const payload = { email: trimValue(form.email).toLowerCase() };
    if (!payload.email) throw { message: "Enter admin email." };
    const res = await api.post("/auth/admin/login/", payload, { skipAuth: true });
    setSentEmail(res.data?.email || payload.email);
    setOtpSent(true);
  }, [form.email]);

  const verifyOtp = useCallback(async () => {
    const payload = { email: sentEmail || trimValue(form.email).toLowerCase(), otp: trimValue(form.otp) };
    if (!payload.email || !payload.otp) throw { message: "Enter the 6-digit OTP." };
    const res = await api.post("/auth/admin/verify-otp/", payload, { skipAuth: true });
    await saveSession(res.data);
    const loggedInUser = res.data?.user;
    const targets = {
      dashboard: "/admin/dashboard",
      projects: "/admin/projects",
      teams: "/admin/teams",
      employees: "/admin/employees",
      tasks: "/admin/tasks",
      work_updates: "/admin/work-updates",
      attendance: "/admin/attendance",
      policies: "/admin/policies",
      leave_requests: "/admin/leave-requests",
      payroll: "/admin/payroll",
      holidays: "/admin/holidays",
      assets: "/admin/assets",
      asset_management: "/admin/assets",
      company_assets: "/admin/assets",
      cafeteria: "/admin/cafeteria",
      reports: "/admin/reports",
      email_settings: "/admin/settings/email",
      cafeteria_settings: "/admin/settings/cafeteria",
      global_settings: "/admin/settings/global",
      sub_admins: "/admin/sub-admins",
    };
    navigate(loggedInUser?.must_reset_password ? "/password/change-required" : loggedInUser?.role === "SUB_ADMIN" ? targets[loggedInUser?.permitted_screens?.[0]] || "/admin/dashboard" : "/admin/dashboard", { replace: true });
  }, [form.email, form.otp, navigate, sentEmail]);

  const action = otpSent ? verifyOtp : requestOtp;
  const { run, loading, error } = useAsyncAction(action);

  async function submit(e) {
    e.preventDefault();
    run().catch(() => {});
  }

  return (
    <div className="page-band flex min-h-screen items-center justify-center p-4">
      <form onSubmit={submit} className="login-shell">
        <div className="login-hero">
          <BrandMark size="lg" />
          <h1 className="text-2xl font-bold">MyHub Admin</h1>
          <p className="mt-2 text-sm leading-6 text-white/70">Sign in with your admin email and one-time password.</p>
        </div>
        <div className="space-y-3 p-6">
          <label className="block">
            <span className="mb-1 flex items-center gap-2 text-sm font-semibold text-slate-600"><Mail size={15} /> Email</span>
            <input className="field" placeholder="admin@example.com" type="email" value={form.email} disabled={loading || otpSent} onChange={(e) => setForm({ ...form, email: e.target.value })} />
          </label>
          {otpSent && (
            <label className="block">
              <span className="mb-1 flex items-center gap-2 text-sm font-semibold text-slate-600"><ShieldCheck size={15} /> OTP</span>
              <input className="field" placeholder="6-digit OTP" inputMode="numeric" maxLength={6} value={form.otp} disabled={loading} onChange={(e) => setForm({ ...form, otp: e.target.value.replace(/\D/g, "").slice(0, 6) })} />
            </label>
          )}
          {error && <p className="text-sm text-accent">{error}</p>}
          <button className="btn-primary w-full" disabled={loading}>
            {loading ? <Loader2 size={16} className="animate-spin" /> : null}
            {loading ? (otpSent ? "Verifying..." : "Sending OTP...") : (otpSent ? "Verify OTP" : "Send OTP")}
          </button>
          {otpSent && (
            <button type="button" className="btn-secondary w-full" disabled={loading} onClick={() => { setOtpSent(false); setForm({ ...form, otp: "" }); }}>
              Change Email
            </button>
          )}
          <Link className="btn-secondary w-full" to="/password/forgot">Forgot password?</Link>
        </div>
      </form>
    </div>
  );
}
