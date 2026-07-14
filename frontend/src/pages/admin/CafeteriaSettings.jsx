import { useEffect, useState } from "react";
import { Check, Clock3, Coffee, Timer, Utensils } from "lucide-react";
import api from "../../api/client.js";
import { useSweetAlert } from "../../components/SweetAlertProvider.jsx";

const defaultSettings = {
  booking_unlock_time: "11:00",
  lunch_start_time: "12:00",
  lunch_end_time: "15:30",
  slot_duration_minutes: 40,
  break_duration_minutes: 5,
};

function normalizeTime(value, fallback) {
  return String(value || fallback).slice(0, 5);
}

function normalizeSettings(data = {}) {
  return {
    ...defaultSettings,
    ...data,
    booking_unlock_time: normalizeTime(data.booking_unlock_time, defaultSettings.booking_unlock_time),
    lunch_start_time: normalizeTime(data.lunch_start_time, defaultSettings.lunch_start_time),
    lunch_end_time: normalizeTime(data.lunch_end_time, defaultSettings.lunch_end_time),
    slot_duration_minutes: Number(data.slot_duration_minutes || defaultSettings.slot_duration_minutes),
    break_duration_minutes: Number(data.break_duration_minutes ?? defaultSettings.break_duration_minutes),
  };
}

export default function CafeteriaSettings() {
  const alert = useSweetAlert();
  const [settings, setSettings] = useState(defaultSettings);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const load = async () => {
    setError("");
    try {
      const response = await api.get("/admin/cafeteria/settings/");
      setSettings(normalizeSettings(response.data || {}));
    } catch (err) {
      setError(err.message || "Could not load cafeteria settings.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const updateField = (field, value) => {
    setSettings((current) => ({ ...current, [field]: value }));
  };

  const save = async (event) => {
    event.preventDefault();
    setSaving(true);
    setError("");
    try {
      const response = await api.put("/admin/cafeteria/settings/", {
        booking_unlock_time: settings.booking_unlock_time,
        lunch_start_time: settings.lunch_start_time,
        lunch_end_time: settings.lunch_end_time,
        slot_duration_minutes: Number(settings.slot_duration_minutes),
        break_duration_minutes: Number(settings.break_duration_minutes),
      });
      setSettings(normalizeSettings(response.data || {}));
      await alert.success("Settings saved", "Cafeteria lunch slots were updated.");
    } catch (err) {
      alert.error("Could not save settings", err.message || "Please check the cafeteria settings.");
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
            <h1 className="mt-2 text-2xl font-black text-ink md:text-4xl">Cafeteria Settings</h1>
          </div>
          <div className="rounded-md border border-blue-200 bg-blue-50 px-4 py-3 text-sm font-black text-blue-800">
            <Utensils className="mr-2 inline" size={16} /> Lunch window
          </div>
        </div>
      </div>

      {error && <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm font-semibold text-accent">{error}</div>}

      <form className="panel p-4 md:p-5" onSubmit={save}>
        <div className="grid gap-4 md:grid-cols-2">
          <label className="rounded-md border border-line bg-slate-50 p-4 text-sm font-bold text-slate-600">
            <span className="flex items-center gap-2"><Clock3 size={18} className="text-brand" /> Booking open time</span>
            <input
              className="field mt-2"
              type="time"
              value={normalizeTime(settings.booking_unlock_time, defaultSettings.booking_unlock_time)}
              onChange={(event) => updateField("booking_unlock_time", event.target.value)}
              disabled={loading}
              required
            />
          </label>

          <label className="rounded-md border border-line bg-slate-50 p-4 text-sm font-bold text-slate-600">
            <span className="flex items-center gap-2"><Coffee size={18} className="text-brand" /> Lunch open time</span>
            <input
              className="field mt-2"
              type="time"
              value={normalizeTime(settings.lunch_start_time, defaultSettings.lunch_start_time)}
              onChange={(event) => updateField("lunch_start_time", event.target.value)}
              disabled={loading}
              required
            />
          </label>

          <label className="rounded-md border border-line bg-slate-50 p-4 text-sm font-bold text-slate-600">
            <span className="flex items-center gap-2"><Coffee size={18} className="text-brand" /> Lunch close time</span>
            <input
              className="field mt-2"
              type="time"
              value={normalizeTime(settings.lunch_end_time, defaultSettings.lunch_end_time)}
              onChange={(event) => updateField("lunch_end_time", event.target.value)}
              disabled={loading}
              required
            />
          </label>

          <label className="rounded-md border border-line bg-white p-4 text-sm font-bold text-slate-600">
            <span className="flex items-center gap-2"><Timer size={18} className="text-brand" /> Slot time in minutes</span>
            <input
              className="field mt-2"
              type="number"
              min="5"
              max="180"
              step="5"
              value={settings.slot_duration_minutes}
              onChange={(event) => updateField("slot_duration_minutes", event.target.value)}
              disabled={loading}
              required
            />
          </label>

          <label className="rounded-md border border-line bg-white p-4 text-sm font-bold text-slate-600 md:col-span-2">
            <span className="flex items-center gap-2"><Timer size={18} className="text-brand" /> Break time between slots in minutes</span>
            <input
              className="field mt-2"
              type="number"
              min="0"
              max="60"
              step="1"
              value={settings.break_duration_minutes}
              onChange={(event) => updateField("break_duration_minutes", event.target.value)}
              disabled={loading}
              required
            />
          </label>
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
