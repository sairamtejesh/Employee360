import { useEffect, useState } from "react";
import { Check, KeyRound, Settings as SettingsIcon, ShieldCheck } from "lucide-react";
import api from "../../api/client.js";
import { useSweetAlert } from "../../components/SweetAlertProvider.jsx";

const defaultSettings = {
  otp_login_enabled: true,
};

export default function GlobalSettings() {
  const alert = useSweetAlert();
  const [settings, setSettings] = useState(defaultSettings);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const load = async () => {
    setError("");
    try {
      const response = await api.get("/admin/global-settings/");
      setSettings({ ...defaultSettings, ...(response.data || {}) });
    } catch (err) {
      setError(err.message || "Could not load global settings.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const save = async (event) => {
    event.preventDefault();
    setSaving(true);
    setError("");
    try {
      const response = await api.put("/admin/global-settings/", {
        otp_login_enabled: settings.otp_login_enabled,
      });
      setSettings({ ...defaultSettings, ...(response.data || {}) });
      await alert.success("Settings saved", "Global OTP login behavior was updated.");
    } catch (err) {
      alert.error("Could not save settings", err.message || "Please check the global settings.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="employee-hero overflow-hidden rounded-lg border border-white/80 p-5 shadow-sm md:p-6">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
          <div>
            <div className="text-xs font-bold uppercase text-brand">Settings</div>
            <h1 className="mt-2 text-2xl font-black text-ink md:text-4xl">Global Settings</h1>
          </div>
          <div className="rounded-md border border-blue-200 bg-blue-50 px-4 py-3 text-sm font-black text-blue-800">
            <SettingsIcon className="mr-2 inline" size={16} /> Platform controls
          </div>
        </div>
      </div>

      {error && <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm font-semibold text-accent">{error}</div>}

      <form className="panel p-4 md:p-5" onSubmit={save}>
        <div className="flex flex-col gap-4 border-b border-line pb-5 md:flex-row md:items-center md:justify-between">
          <div className="flex items-center gap-3">
            <div className="grid h-11 w-11 place-items-center rounded-md bg-blue-50 text-brand">
              <KeyRound size={21} />
            </div>
            <div>
              <h2 className="font-black text-ink">Login OTP</h2>
              <div className="text-sm font-semibold text-slate-500">
                {settings.otp_login_enabled ? "Real OTP is active" : "Default OTP is active"}
              </div>
            </div>
          </div>
          <label className="inline-flex cursor-pointer items-center gap-3 rounded-md border border-line bg-white px-3 py-2 text-sm font-black text-ink">
            <input
              className="h-5 w-5 accent-blue-600"
              type="checkbox"
              checked={settings.otp_login_enabled}
              onChange={(event) => setSettings({ ...settings, otp_login_enabled: event.target.checked })}
              disabled={loading}
            />
            Enable OTP
          </label>
        </div>

        <div className="mt-5 rounded-md border border-line bg-slate-50 p-4">
          <div className="flex items-start gap-3">
            <div className={`mt-0.5 grid h-9 w-9 shrink-0 place-items-center rounded-md ${settings.otp_login_enabled ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-700"}`}>
              <ShieldCheck size={18} />
            </div>
            <div>
              <div className="font-black text-ink">{settings.otp_login_enabled ? "Real OTP login" : "Default OTP login"}</div>
              <p className="mt-1 text-sm font-semibold leading-6 text-slate-500">
                {settings.otp_login_enabled
                  ? "Admin and employee login requests generate a fresh OTP and send it by email."
                  : "Admin and employee login requests use the default OTP value configured on the server."}
              </p>
            </div>
          </div>
        </div>

        <div className="mt-5 flex justify-end">
          <button className="btn-primary !w-auto min-w-36 justify-center" disabled={saving || loading}>
            <Check size={16} /> {saving ? "Saving..." : "Save settings"}
          </button>
        </div>
      </form>
    </div>
  );
}
