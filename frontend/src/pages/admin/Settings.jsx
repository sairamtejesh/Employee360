import { useEffect, useMemo, useState } from "react";
import { Check, Clock3, Mail, Plus, Settings as SettingsIcon, Trash2 } from "lucide-react";
import api from "../../api/client.js";
import { useSweetAlert } from "../../components/SweetAlertProvider.jsx";

const emptySettings = {
  enabled: false,
  send_time: "18:30",
  recipient_emails: [],
  cc_emails: [],
};

function normalizeTime(value) {
  return String(value || "18:30").slice(0, 5);
}

export default function Settings() {
  const alert = useSweetAlert();
  const [settings, setSettings] = useState(emptySettings);
  const [email, setEmail] = useState("");
  const [ccEmail, setCcEmail] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const recipients = useMemo(() => settings.recipient_emails || [], [settings.recipient_emails]);
  const ccRecipients = useMemo(() => settings.cc_emails || [], [settings.cc_emails]);

  const load = async () => {
    setError("");
    try {
      const response = await api.get("/admin/report-summary-settings/");
      setSettings({
        ...emptySettings,
        ...(response.data || {}),
        send_time: normalizeTime(response.data?.send_time),
      });
    } catch (err) {
      setError(err.message || "Could not load settings.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const addEmail = (value, currentList, fieldName, clear) => {
    const normalized = value.trim().toLowerCase();
    if (!normalized) return;
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(normalized)) {
      alert.error("Invalid email", "Enter a valid recipient email address.");
      return;
    }
    if (currentList.includes(normalized)) {
      clear("");
      return;
    }
    setSettings((current) => ({ ...current, [fieldName]: [...(current[fieldName] || []), normalized] }));
    clear("");
  };

  const removeEmail = (fieldName, recipient) => {
    setSettings((current) => ({
      ...current,
      [fieldName]: (current[fieldName] || []).filter((item) => item !== recipient),
    }));
  };

  const save = async (event) => {
    event.preventDefault();
    setSaving(true);
    setError("");
    try {
      const response = await api.put("/admin/report-summary-settings/", {
        enabled: settings.enabled,
        send_time: normalizeTime(settings.send_time),
        recipient_emails: recipients,
        cc_emails: ccRecipients,
      });
      setSettings({
        ...emptySettings,
        ...(response.data || {}),
        send_time: normalizeTime(response.data?.send_time),
      });
      await alert.success("Settings saved", "Report summary delivery was updated.");
    } catch (err) {
      alert.error("Could not save settings", err.message || "Please check the report settings.");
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
            <h1 className="mt-2 text-2xl font-black text-ink md:text-4xl">Email Settings</h1>
          </div>
          <div className="rounded-md border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-black text-emerald-800">
            <SettingsIcon className="mr-2 inline" size={16} /> Email delivery
          </div>
        </div>
      </div>

      {error && <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm font-semibold text-accent">{error}</div>}

      <form className="panel p-4 md:p-5" onSubmit={save}>
        <div className="flex flex-col gap-3 border-b border-line pb-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-3">
            <div className="grid h-11 w-11 place-items-center rounded-md bg-emerald-50 text-brand">
              <Mail size={21} />
            </div>
            <div>
              <h2 className="font-black text-ink">Email delivery settings</h2>
              <div className="text-sm font-semibold text-slate-500">
                {recipients.length} summary recipient{recipients.length === 1 ? "" : "s"} / {ccRecipients.length} task cc
              </div>
            </div>
          </div>
          <label className="inline-flex cursor-pointer items-center gap-3 rounded-md border border-line bg-white px-3 py-2 text-sm font-black text-ink">
            <input
              className="h-5 w-5 accent-emerald-600"
              type="checkbox"
              checked={settings.enabled}
              onChange={(event) => setSettings({ ...settings, enabled: event.target.checked })}
            />
            Enabled
          </label>
        </div>

        <div className="mt-5 grid gap-5 lg:grid-cols-[18rem_minmax(0,1fr)] lg:items-start">
          <div className="rounded-md border border-line bg-slate-50 p-4">
            <div className="flex items-center gap-2 text-sm font-black text-ink">
              <Clock3 size={18} className="text-brand" />
              Schedule
            </div>
            <label className="mt-4 block text-sm font-bold text-slate-600">
              Send time
              <input
                className="field mt-2"
                type="time"
                value={normalizeTime(settings.send_time)}
                onChange={(event) => setSettings({ ...settings, send_time: event.target.value })}
                disabled={loading}
                required
              />
            </label>
            <div className="mt-4 rounded-md border border-emerald-100 bg-white px-3 py-2 text-xs font-semibold text-slate-500">
              Summary emails are sent once to the summary recipients. Task assignment emails copy the task CC list.
            </div>
          </div>

          <div className="space-y-5">
            <EmailListEditor
              title="Recipients"
              countLabel={`${recipients.length} to`}
              value={email}
              items={recipients}
              onChange={setEmail}
              onAdd={() => addEmail(email, recipients, "recipient_emails", setEmail)}
              onRemove={(recipient) => removeEmail("recipient_emails", recipient)}
              emptyMessage="No recipients added."
              removeTitle="Remove recipient"
            />

            <EmailListEditor
              title="Task CC recipients"
              countLabel={`${ccRecipients.length} task cc`}
              value={ccEmail}
              items={ccRecipients}
              onChange={setCcEmail}
              onAdd={() => addEmail(ccEmail, ccRecipients, "cc_emails", setCcEmail)}
              onRemove={(recipient) => removeEmail("cc_emails", recipient)}
              emptyMessage="No task CC recipients added."
              removeTitle="Remove task CC recipient"
            />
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

function EmailListEditor({ title, countLabel, value, items, onChange, onAdd, onRemove, emptyMessage, removeTitle }) {
  return (
    <div className="rounded-md border border-line bg-white p-4">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h3 className="font-black text-ink">{title}</h3>
          <div className="text-xs font-semibold text-slate-500">{countLabel}</div>
        </div>
      </div>

      <label className="mt-4 block text-sm font-bold text-slate-600">
        Email address
        <div className="mt-2 flex flex-col gap-2 sm:flex-row">
          <input
            className="field"
            type="email"
            value={value}
            onChange={(event) => onChange(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter") {
                event.preventDefault();
                onAdd();
              }
            }}
            placeholder="name@company.com"
          />
          <button className="btn-secondary !w-auto justify-center" type="button" onClick={onAdd}>
            <Plus size={16} /> Add
          </button>
        </div>
      </label>

      <div className="mt-4 overflow-hidden rounded-md border border-line">
        <table className="w-full text-left text-sm">
          <thead className="table-head">
            <tr><th className="p-3">Email</th><th className="w-24 text-center">Action</th></tr>
          </thead>
          <tbody>
            {items.map((recipient) => (
              <tr key={recipient} className="table-row">
                <td className="break-all p-3 font-semibold">{recipient}</td>
                <td className="text-center">
                  <button className="btn-secondary !w-auto justify-center" type="button" onClick={() => onRemove(recipient)} title={removeTitle}>
                    <Trash2 size={15} />
                  </button>
                </td>
              </tr>
            ))}
            {!items.length && <tr><td className="p-4 text-sm font-semibold text-slate-500" colSpan="2">{emptyMessage}</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  );
}
