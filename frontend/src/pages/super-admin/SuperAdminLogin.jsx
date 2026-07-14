import { useCallback, useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { Crown, Loader2, LockKeyhole, Mail } from "lucide-react";
import api from "../../api/client.js";
import BrandMark from "../../components/BrandMark.jsx";
import useAsyncAction from "../../hooks/useAsyncAction.js";
import { getUser, isAuthenticated, saveSession } from "../../utils/auth.js";
import { trimValue } from "../../utils/validation.js";

export default function SuperAdminLogin() {
  const navigate = useNavigate();
  const rootEmail = import.meta.env.VITE_ROOT_SUPER_ADMIN_EMAIL || "superadmin@example.com";
  const [mode, setMode] = useState("password");
  const [form, setForm] = useState({ email: "", password: "", otp: "" });
  const [otpSent, setOtpSent] = useState(false);
  const user = getUser();

  if (isAuthenticated()) {
    const target = user?.role === "SUPER_ADMIN" ? "/super-admin/dashboard" : ["ADMIN", "ORG_ADMIN"].includes(user?.role) ? "/admin/dashboard" : "/employee/dashboard";
    return <Navigate to={target} replace />;
  }

  const login = useCallback(async () => {
    const payload = { email: trimValue(form.email).toLowerCase(), password: form.password };
    if (!payload.email || !payload.password) throw { message: "Enter email and password." };
    const res = await api.post("/auth/super-admin/login/", payload, { skipAuth: true });
    await saveSession(res.data);
    navigate(res.data.user?.must_reset_password ? "/password/change-required" : "/super-admin/dashboard", { replace: true });
  }, [form, navigate]);

  const { run, loading, error } = useAsyncAction(login);

  const requestOtp = useCallback(async () => {
    await api.post("/auth/super-admin/request-otp/", { email: rootEmail }, { skipAuth: true });
    setOtpSent(true);
  }, [rootEmail]);

  const verifyOtp = useCallback(async () => {
    if (form.otp.length !== 6) throw { message: "Enter the 6-digit OTP." };
    const res = await api.post("/auth/super-admin/verify-otp/", { email: rootEmail, otp: form.otp }, { skipAuth: true });
    await saveSession(res.data);
    navigate(res.data.user?.must_reset_password ? "/password/change-required" : "/super-admin/dashboard", { replace: true });
  }, [form.otp, navigate, rootEmail]);

  const { run: runOtpRequest, loading: requestingOtp, error: requestOtpError } = useAsyncAction(requestOtp);
  const { run: runOtpVerify, loading: verifyingOtp, error: verifyOtpError } = useAsyncAction(verifyOtp);

  async function submit(e) {
    e.preventDefault();
    if (mode === "password") run().catch(() => {});
    else if (otpSent) runOtpVerify().catch(() => {});
    else runOtpRequest().catch(() => {});
  }

  return (
    <div className="super-login-shell">
      <form onSubmit={submit} className="login-shell super-login-card">
        <div className="login-hero super-login-hero">
          <BrandMark size="lg" />
          <div className="mt-5 inline-flex items-center gap-2 rounded-full bg-white/10 px-3 py-1 text-xs font-bold uppercase text-cyan-100">
            <Crown size={15} /> Platform owner access
          </div>
          <h1 className="mt-4 text-3xl font-black">HR360 Super Admin</h1>
          <p className="mt-2 text-sm leading-6 text-white/72">Create organizations, manage subscriptions, and monitor SaaS platform health.</p>
        </div>
        <div className="space-y-3 p-6">
          <div className="grid grid-cols-2 gap-2 rounded-lg border border-line bg-slate-50 p-1">
            <button type="button" className={mode === "password" ? "btn-primary" : "btn-secondary"} onClick={() => setMode("password")}>Password</button>
            <button type="button" className={mode === "otp" ? "btn-primary" : "btn-secondary"} onClick={() => { setMode("otp"); setForm({ ...form, email: rootEmail }); }}>OTP</button>
          </div>
          {mode === "password" ? (
            <>
              <label className="block">
                <span className="mb-1 flex items-center gap-2 text-sm font-semibold text-slate-600"><Mail size={15} /> Email</span>
                <input className="field" placeholder="owner@hr360.com" type="email" value={form.email} disabled={loading} onChange={(e) => setForm({ ...form, email: e.target.value })} />
              </label>
              <label className="block">
                <span className="mb-1 flex items-center gap-2 text-sm font-semibold text-slate-600"><LockKeyhole size={15} /> Password</span>
                <input className="field" placeholder="Password" type="password" value={form.password} disabled={loading} onChange={(e) => setForm({ ...form, password: e.target.value })} />
              </label>
            </>
          ) : (
            <>
              <div className="rounded-md border border-line bg-slate-50 p-3 text-sm font-semibold text-slate-600">{rootEmail}</div>
              {otpSent && <label className="block"><span className="mb-1 text-sm font-semibold text-slate-600">OTP</span><input className="field" inputMode="numeric" maxLength={6} value={form.otp} disabled={verifyingOtp} onChange={(e) => setForm({ ...form, otp: e.target.value.replace(/\D/g, "").slice(0, 6) })} /></label>}
            </>
          )}
          {(error || requestOtpError || verifyOtpError) && <p className="text-sm text-accent">{error || requestOtpError || verifyOtpError}</p>}
          <button className="btn-primary w-full" disabled={loading || requestingOtp || verifyingOtp}>
            {(loading || requestingOtp || verifyingOtp) ? <Loader2 size={16} className="animate-spin" /> : null}
            {mode === "password" ? (loading ? "Logging in..." : "Login as Super Admin") : otpSent ? (verifyingOtp ? "Verifying..." : "Verify OTP") : (requestingOtp ? "Sending OTP..." : "Send OTP")}
          </button>
          <button type="button" className="btn-secondary w-full" onClick={() => navigate("/password/forgot")}>Forgot password?</button>
        </div>
      </form>
    </div>
  );
}
