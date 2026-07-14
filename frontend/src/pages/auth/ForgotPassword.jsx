import { useCallback, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Loader2, Mail } from "lucide-react";
import api from "../../api/client.js";
import BrandMark from "../../components/BrandMark.jsx";
import useAsyncAction from "../../hooks/useAsyncAction.js";
import { trimValue } from "../../utils/validation.js";

export default function ForgotPassword() {
  const navigate = useNavigate();
  const [email, setEmail] = useState("");

  const requestOtp = useCallback(async () => {
    const cleanEmail = trimValue(email).toLowerCase();
    if (!cleanEmail) throw { message: "Enter your email." };
    await api.post("/auth/password/forgot/", { email: cleanEmail }, { skipAuth: true });
    navigate(`/password/reset?email=${encodeURIComponent(cleanEmail)}`);
  }, [email, navigate]);

  const { run, loading, error } = useAsyncAction(requestOtp);

  return (
    <div className="super-login-shell">
      <form onSubmit={(event) => { event.preventDefault(); run().catch(() => {}); }} className="login-shell super-login-card">
        <div className="login-hero">
          <BrandMark size="lg" />
          <h1 className="mt-4 text-3xl font-black">Forgot Password</h1>
          <p className="mt-2 text-sm leading-6 text-white/72">Request a reset OTP for your account email.</p>
        </div>
        <div className="space-y-3 p-6">
          <label className="block">
            <span className="mb-1 flex items-center gap-2 text-sm font-semibold text-slate-600"><Mail size={15} /> Email</span>
            <input className="field" type="email" value={email} disabled={loading} onChange={(event) => setEmail(event.target.value)} />
          </label>
          {error && <p className="text-sm text-accent">{error}</p>}
          <button className="btn-primary w-full" disabled={loading}>{loading && <Loader2 size={16} className="animate-spin" />} Send OTP</button>
          <Link className="btn-secondary w-full" to="/admin/login">Back to login</Link>
        </div>
      </form>
    </div>
  );
}
