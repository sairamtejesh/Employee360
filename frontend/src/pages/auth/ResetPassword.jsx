import { useCallback, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Loader2, LockKeyhole, Mail } from "lucide-react";
import api from "../../api/client.js";
import BrandMark from "../../components/BrandMark.jsx";
import useAsyncAction from "../../hooks/useAsyncAction.js";
import { trimValue } from "../../utils/validation.js";

export default function ResetPassword() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [form, setForm] = useState({ email: searchParams.get("email") || "", otp: "", new_password: "", confirm_password: "" });

  const reset = useCallback(async () => {
    const payload = { ...form, email: trimValue(form.email).toLowerCase() };
    if (!payload.email || payload.otp.length !== 6 || !payload.new_password) throw { message: "Enter email, OTP, and new password." };
    await api.post("/auth/password/reset/", payload, { skipAuth: true });
    navigate("/admin/login", { replace: true });
  }, [form, navigate]);

  const { run, loading, error } = useAsyncAction(reset);

  return (
    <div className="super-login-shell">
      <form onSubmit={(event) => { event.preventDefault(); run().catch(() => {}); }} className="login-shell super-login-card">
        <div className="login-hero">
          <BrandMark size="lg" />
          <h1 className="mt-4 text-3xl font-black">Reset Password</h1>
          <p className="mt-2 text-sm leading-6 text-white/72">Enter the OTP sent to your email and choose a strong password.</p>
        </div>
        <div className="space-y-3 p-6">
          <label className="block"><span className="mb-1 flex items-center gap-2 text-sm font-semibold text-slate-600"><Mail size={15} /> Email</span><input className="field" type="email" value={form.email} disabled={loading} onChange={(event) => setForm({ ...form, email: event.target.value })} /></label>
          <label className="block"><span className="mb-1 text-sm font-semibold text-slate-600">OTP</span><input className="field" inputMode="numeric" maxLength={6} value={form.otp} disabled={loading} onChange={(event) => setForm({ ...form, otp: event.target.value.replace(/\D/g, "").slice(0, 6) })} /></label>
          <label className="block"><span className="mb-1 flex items-center gap-2 text-sm font-semibold text-slate-600"><LockKeyhole size={15} /> New password</span><input className="field" type="password" value={form.new_password} disabled={loading} onChange={(event) => setForm({ ...form, new_password: event.target.value })} /></label>
          <label className="block"><span className="mb-1 text-sm font-semibold text-slate-600">Confirm password</span><input className="field" type="password" value={form.confirm_password} disabled={loading} onChange={(event) => setForm({ ...form, confirm_password: event.target.value })} /></label>
          {error && <p className="text-sm text-accent">{error}</p>}
          <button className="btn-primary w-full" disabled={loading}>{loading && <Loader2 size={16} className="animate-spin" />} Reset Password</button>
          <Link className="btn-secondary w-full" to="/password/forgot">Request new OTP</Link>
        </div>
      </form>
    </div>
  );
}
