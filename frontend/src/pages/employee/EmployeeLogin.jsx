import { useCallback, useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { Building2, Loader2 } from "lucide-react";
import api from "../../api/client.js";
import BrandMark from "../../components/BrandMark.jsx";
import useAsyncAction from "../../hooks/useAsyncAction.js";
import useNetworkStatus from "../../hooks/useNetworkStatus.js";
import { getUser, isAuthenticated } from "../../utils/auth.js";
import { apiMessage, normalizeCCode } from "../../utils/validation.js";

export default function EmployeeLogin() {
  const navigate = useNavigate();
  const [cCode, setCCode] = useState("");
  const user = getUser();
  const online = useNetworkStatus();

  if (isAuthenticated()) {
    return <Navigate to={user?.role === "ADMIN" ? "/admin/dashboard" : "/employee/dashboard"} replace />;
  }

  const requestOtp = useCallback(async () => {
    const normalized = normalizeCCode(cCode);
    if (!normalized) {
      throw { message: "Enter your company C-Code." };
    }
    if (!online) {
      throw { message: "No internet connection. Please reconnect and try again." };
    }
    const response = await api.post("/auth/employee/request-otp/", { c_code: normalized }, { skipAuth: true });
    navigate("/employee/verify-otp", {
      state: {
        cCode: normalized,
        resendAfterSeconds: response.data?.resend_after_seconds || 60,
        email: response.data?.email,
      },
    });
  }, [cCode, navigate, online]);

  const { run: sendOtp, loading, error } = useAsyncAction(requestOtp);

  async function submit(e) {
    e.preventDefault();
    try {
      await sendOtp();
    } catch {
      // The hook exposes a user-facing error.
    }
  }

  return (
    <div className="page-band flex min-h-screen items-center justify-center p-4">
      <form onSubmit={submit} className="login-shell">
        <div className="login-hero">
          <BrandMark size="lg" />
          <h1 className="text-2xl font-bold">MyHub Login</h1>
          <p className="mt-2 text-sm leading-6 text-white/70">Enter your company C-Code to receive an OTP.</p>
        </div>
        <div className="space-y-3 p-6">
          <label className="block">
            <span className="mb-1 flex items-center gap-2 text-sm font-semibold text-slate-600"><Building2 size={15} /> Company C-Code</span>
            <input
              className="field"
              placeholder="EMP001"
              autoCapitalize="characters"
              autoComplete="off"
              value={cCode}
              onChange={(e) => setCCode(normalizeCCode(e.target.value))}
              disabled={loading}
            />
          </label>
          {!online && <p className="text-sm font-semibold text-accent">You are offline. Connect to internet to request OTP.</p>}
          {error && <p className="text-sm text-accent">{apiMessage(error, error)}</p>}
          <button className="btn-primary w-full" disabled={loading || !online || !normalizeCCode(cCode)}>
            {loading ? <Loader2 size={16} className="animate-spin" /> : null}
            {loading ? "Sending OTP..." : "Send OTP"}
          </button>
        </div>
      </form>
    </div>
  );
}
