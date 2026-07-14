import { useCallback, useEffect, useState } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { Loader2, RotateCcw } from "lucide-react";
import api from "../../api/client.js";
import BrandMark from "../../components/BrandMark.jsx";
import useAsyncAction from "../../hooks/useAsyncAction.js";
import useNetworkStatus from "../../hooks/useNetworkStatus.js";
import { getUser, isAuthenticated, saveSession } from "../../utils/auth.js";
import { normalizeCCode, normalizeOtp } from "../../utils/validation.js";

export default function VerifyOtp() {
  const navigate = useNavigate();
  const location = useLocation();
  const [form, setForm] = useState({ c_code: normalizeCCode(location.state?.cCode || ""), otp: "" });
  const [resendIn, setResendIn] = useState(location.state?.resendAfterSeconds || 60);
  const [notice, setNotice] = useState(location.state?.email ? `OTP sent to ${location.state.email}` : "");
  const user = getUser();
  const online = useNetworkStatus();

  useEffect(() => {
    if (resendIn <= 0) return undefined;
    const timer = window.setInterval(() => setResendIn((value) => Math.max(value - 1, 0)), 1000);
    return () => window.clearInterval(timer);
  }, [resendIn]);

  if (isAuthenticated()) {
    return <Navigate to={user?.role === "ADMIN" ? "/admin/dashboard" : "/employee/dashboard"} replace />;
  }

  const verifyOtp = useCallback(async () => {
    const payload = { c_code: normalizeCCode(form.c_code), otp: normalizeOtp(form.otp) };
    if (!payload.c_code) throw { message: "Enter your company C-Code." };
    if (payload.otp.length !== 6) throw { message: "Enter the 6-digit OTP." };
    if (!online) throw { message: "No internet connection. Please reconnect and try again." };
    const res = await api.post("/auth/employee/verify-otp/", payload, { skipAuth: true });
    await saveSession(res.data);
    navigate("/employee/dashboard", { replace: true });
  }, [form, navigate, online]);

  const resendOtp = useCallback(async () => {
    const cCode = normalizeCCode(form.c_code);
    if (!cCode) throw { message: "Enter your company C-Code first." };
    if (!online) throw { message: "No internet connection. Please reconnect and try again." };
    const response = await api.post("/auth/employee/request-otp/", { c_code: cCode }, { skipAuth: true });
    setForm((current) => ({ ...current, otp: "" }));
    setNotice(`New OTP sent to ${response.data?.email || "your registered email"}.`);
    setResendIn(response.data?.resend_after_seconds || 60);
  }, [form.c_code, online]);

  const { run: runVerify, loading: verifying, error: verifyError } = useAsyncAction(verifyOtp);
  const { run: runResend, loading: resending, error: resendError } = useAsyncAction(resendOtp);

  async function submit(e) {
    e.preventDefault();
    try {
      await runVerify();
    } catch {
      // The hook exposes a user-facing error.
    }
  }

  return (
    <div className="page-band flex min-h-screen items-center justify-center p-4">
      <form onSubmit={submit} className="login-shell">
        <div className="login-hero">
          <BrandMark size="lg" />
          <h1 className="text-2xl font-bold">Verify OTP</h1>
          <p className="mt-2 text-sm leading-6 text-white/70">Enter the OTP sent to your registered email.</p>
        </div>
        <div className="space-y-3 p-6">
          <input
            className="field"
            placeholder="Company C-Code"
            autoCapitalize="characters"
            autoComplete="off"
            value={form.c_code}
            onChange={(e) => setForm({ ...form, c_code: normalizeCCode(e.target.value) })}
            disabled={verifying}
          />
          <input
            className="field text-center text-xl font-black tracking-[0.35em]"
            placeholder="000000"
            inputMode="numeric"
            autoComplete="one-time-code"
            maxLength={6}
            value={form.otp}
            onChange={(e) => setForm({ ...form, otp: normalizeOtp(e.target.value) })}
            disabled={verifying}
          />
          {notice && <p className="text-sm font-semibold text-brand">{notice}</p>}
          {!online && <p className="text-sm font-semibold text-accent">You are offline. Connect to internet to verify OTP.</p>}
          {(verifyError || resendError) && <p className="text-sm text-accent">{verifyError || resendError}</p>}
          <button className="btn-primary w-full" disabled={verifying || form.otp.length !== 6 || !online}>
            {verifying ? <Loader2 size={16} className="animate-spin" /> : null}
            {verifying ? "Verifying..." : "Verify & Login"}
          </button>
          <button
            type="button"
            className="btn-secondary w-full"
            disabled={resending || resendIn > 0 || verifying || !online}
            onClick={() => runResend().catch(() => {})}
          >
            {resending ? <Loader2 size={16} className="animate-spin" /> : <RotateCcw size={16} />}
            {resendIn > 0 ? `Resend OTP in ${resendIn}s` : "Resend OTP"}
          </button>
        </div>
      </form>
    </div>
  );
}
