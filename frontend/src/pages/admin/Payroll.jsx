import { useEffect, useMemo, useState } from "react";
import { Check, Download, Loader2, Mail, ReceiptText, RefreshCw, Save, Search, Send, SlidersHorizontal, Trash2, UserRound } from "lucide-react";
import api from "../../api/client.js";
import { getList, getPageInfo, getPageUrl } from "../../api/response.js";
import EmptyState from "../../components/EmptyState.jsx";
import PageHeader from "../../components/PageHeader.jsx";
import PaginationControls from "../../components/PaginationControls.jsx";
import StatusBadge from "../../components/StatusBadge.jsx";
import { useSweetAlert } from "../../components/SweetAlertProvider.jsx";

const current = new Date();
const PAGE_SIZE = 10;
const moneyFields = [
  ["basic", "Basic"],
  ["hra", "HRA"],
  ["conveyance", "Conveyance"],
  ["medical", "Medical"],
  ["cca", "CCA"],
  ["transport_allowance", "Transport"],
  ["special_allowance", "Special"],
  ["other_allowance", "Other"],
  ["tds", "TDS"],
  ["professional_tax", "Profession Tax"],
  ["advance_salary", "Advance"],
  ["pf", "PF"],
  ["esi", "ESI"],
];

function payloadFromProfile(profile) {
  const payload = {
    pan: profile.pan || "",
    uan_number: profile.uan_number || "",
    bank_account: profile.bank_account || "",
    ifsc_code: profile.ifsc_code || "",
  };
  moneyFields.forEach(([key]) => { payload[key] = Number(profile[key] || 0); });
  return payload;
}

function formatMoney(value) {
  return Number(value || 0).toLocaleString(undefined, { maximumFractionDigits: 2 });
}

function monthLabel(month) {
  return new Date(2026, Number(month) - 1, 1).toLocaleString(undefined, { month: "long" });
}

export default function Payroll() {
  const alert = useSweetAlert();
  const [profiles, setProfiles] = useState([]);
  const [payslips, setPayslips] = useState([]);
  const [profilePage, setProfilePage] = useState({ count: 0, next: null, previous: null, hasNext: false, hasPrevious: false });
  const [payslipPage, setPayslipPage] = useState({ count: 0, next: null, previous: null, hasNext: false, hasPrevious: false });
  const [selected, setSelected] = useState(null);
  const [form, setForm] = useState({});
  const [filters, setFilters] = useState({ search: "", year: current.getFullYear(), month: current.getMonth() + 1, working_days: "" });
  const [activeTab, setActiveTab] = useState("profiles");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [adjustingId, setAdjustingId] = useState(null);
  const [sendingId, setSendingId] = useState(null);
  const [deletingId, setDeletingId] = useState(null);
  const [error, setError] = useState("");

  const readyCount = useMemo(() => profiles.filter((profile) => profile.is_complete).length, [profiles]);
  const selectedEmployeeName = selected?.employee_detail?.full_name || "Select employee";

  async function loadProfiles(url = "/admin/payroll/profiles/", params = { search: filters.search, page_size: PAGE_SIZE }) {
    const response = await api.get(url, { params: url.includes("?") ? {} : params });
    const nextProfiles = getList(response);
    setProfiles(nextProfiles);
    setProfilePage(getPageInfo(response));
    if (!selected && nextProfiles[0]) {
      setSelected(nextProfiles[0]);
      setForm(payloadFromProfile(nextProfiles[0]));
    }
    return nextProfiles;
  }

  async function loadPayslips(url = "/admin/payroll/payslips/", params = { year: filters.year, month: filters.month, page_size: PAGE_SIZE }) {
    const response = await api.get(url, { params: url.includes("?") ? {} : params });
    setPayslips(getList(response));
    setPayslipPage(getPageInfo(response));
  }

  async function load() {
    setLoading(true);
    setError("");
    try {
      await Promise.all([loadProfiles(), loadPayslips()]);
    } catch (err) {
      setError(err.message || "Could not load payroll.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { load(); }, []);

  function selectProfile(profile) {
    setSelected(profile);
    setForm(payloadFromProfile(profile));
  }

  async function saveProfile(event) {
    event?.preventDefault();
    if (!selected?.employee || saving) return;
    setSaving(true);
    setError("");
    try {
      const response = await api.put(`/admin/payroll/profiles/${selected.employee}/`, form);
      const updated = response.data;
      setProfiles((items) => items.map((item) => item.id === updated.id ? updated : item));
      setSelected(updated);
      setForm(payloadFromProfile(updated));
      await alert.success("Payroll details saved", "Future payslips will use the updated employee details.");
    } catch (err) {
      setError(err.message || "Could not save payroll profile.");
    } finally {
      setSaving(false);
    }
  }

  async function generate(sendEmail = false) {
    setGenerating(true);
    setError("");
    try {
      const payload = {
        year: Number(filters.year),
        month: Number(filters.month),
        send_email: sendEmail,
      };
      if (filters.working_days) payload.working_days = Number(filters.working_days);
      const response = await api.post("/admin/payroll/payslips/generate/", payload);
      await loadPayslips();
      setActiveTab("payslips");
      const skipped = response.data?.skipped?.length || 0;
      await alert.success(sendEmail ? "Payslips generated and sent" : "Payslips generated", skipped ? `${skipped} employee profile(s) need missing details.` : "All complete employee profiles were processed.");
    } catch (err) {
      setError(err.message || "Could not generate payslips.");
    } finally {
      setGenerating(false);
    }
  }

  async function sendPayslip(payslip, sendEmail = true) {
    setSendingId(payslip.id);
    try {
      await api.post(`/admin/payroll/payslips/${payslip.id}/send/`, { send_email: sendEmail });
      await loadPayslips();
      await alert.success(sendEmail ? "Payslip sent" : "Payslip published", sendEmail ? "Employee can download it and has received an email." : "Employee can download it and has received a notification.");
    } catch (err) {
      alert.error("Send failed", err.message || "Could not send payslip.");
    } finally {
      setSendingId(null);
    }
  }

  function adjustPayslip(payslip, field, value) {
    const next = { [field]: field === "working_days" ? Number(value) : value };
    setPayslips((items) => items.map((item) => item.id === payslip.id ? { ...item, ...next } : item));
  }

  async function saveAdjustment(payslip) {
    setAdjustingId(payslip.id);
    try {
      await api.patch(`/admin/payroll/payslips/${payslip.id}/adjust/`, {
        days_present: payslip.days_present,
        working_days: payslip.working_days,
      });
      await loadPayslips();
      await alert.success("Days updated", "The payslip PDF was regenerated.");
    } catch (err) {
      alert.error("Update failed", err.message || "Could not update days.");
    } finally {
      setAdjustingId(null);
    }
  }

  async function deletePayslip(payslip) {
    const ok = await alert.confirm(
      "Delete payslip?",
      `${payslip.employee_detail?.full_name || "This employee"}'s ${monthLabel(payslip.month)} ${payslip.year} payslip will be removed.`,
      "Delete payslip",
    );
    if (!ok) return;
    setDeletingId(payslip.id);
    try {
      await api.delete(`/admin/payroll/payslips/${payslip.id}/delete/`);
      setPayslips((items) => items.filter((item) => item.id !== payslip.id));
      await alert.success("Payslip deleted", "The generated payslip was removed.");
    } catch (err) {
      alert.error("Delete failed", err.message || "Could not delete payslip.");
    } finally {
      setDeletingId(null);
    }
  }

  async function downloadPayslip(payslip) {
    const blob = await api.get(`/admin/payroll/payslips/${payslip.id}/download/`, { responseType: "blob" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `Payslip_${payslip.employee_detail?.c_code || payslip.id}_${payslip.month}_${payslip.year}.pdf`;
    anchor.click();
    URL.revokeObjectURL(url);
  }

  return (
    <>
      <PageHeader
        eyebrow="HR payroll"
        title="Payroll"
        description="Maintain salary profiles, generate payslips, then review and send them from the Payslips tab."
      />

      <section className="mb-4 rounded-md border border-line bg-white p-4">
        <div className="grid gap-3 lg:grid-cols-[minmax(220px,1fr)_110px_150px_auto]">
          <label className="block">
            <span className="mb-1 block text-xs font-black uppercase text-slate-500">Search employee</span>
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" size={16} />
              <input className="field pl-9" placeholder="Name, code, PAN" value={filters.search} onChange={(event) => setFilters({ ...filters, search: event.target.value })} />
            </div>
          </label>
          <label className="block">
            <span className="mb-1 block text-xs font-black uppercase text-slate-500">Year</span>
            <input className="field" type="number" min="2020" max="2100" value={filters.year} onChange={(event) => setFilters({ ...filters, year: event.target.value })} />
          </label>
          <label className="block">
            <span className="mb-1 block text-xs font-black uppercase text-slate-500">Month</span>
            <select className="field" value={filters.month} onChange={(event) => setFilters({ ...filters, month: event.target.value })}>
              {Array.from({ length: 12 }, (_, index) => <option key={index + 1} value={index + 1}>{monthLabel(index + 1)}</option>)}
            </select>
          </label>
          <div className="flex items-end">
            <button className="btn-secondary !w-auto" onClick={load}><Search size={16} /> Apply</button>
          </div>
        </div>
        <div className="mt-4 grid gap-3 text-sm md:grid-cols-3">
          <div className="rounded-md border border-line px-3 py-2"><span className="font-black text-ink">{profilePage.count || profiles.length}</span> employees</div>
          <div className="rounded-md border border-line px-3 py-2"><span className="font-black text-ink">{readyCount}</span> ready profiles</div>
          <div className="rounded-md border border-line px-3 py-2"><span className="font-black text-ink">{payslipPage.count || payslips.length}</span> payslips for {monthLabel(filters.month)}</div>
        </div>
      </section>

      {error && <div className="mb-4 rounded-md border border-red-200 bg-red-50 p-4 text-sm font-semibold text-red-700">{error}</div>}

      <div className="mb-4 flex flex-wrap gap-2 rounded-md border border-line bg-white p-2">
        <button className={activeTab === "profiles" ? "btn-primary !w-auto" : "btn-secondary !w-auto"} onClick={() => setActiveTab("profiles")}>
          <UserRound size={16} /> Profile Setup
        </button>
        <button className={activeTab === "payslips" ? "btn-primary !w-auto" : "btn-secondary !w-auto"} onClick={() => setActiveTab("payslips")}>
          <ReceiptText size={16} /> Payslips
        </button>
      </div>

      {activeTab === "profiles" ? (
        <div className="grid gap-4 xl:grid-cols-[320px_minmax(0,1fr)]">
          <section className="rounded-md border border-line bg-white">
            <div className="border-b border-line p-4">
              <h2 className="font-black text-ink">Employees</h2>
              <p className="mt-1 text-sm text-slate-500">Choose a profile to edit payroll values.</p>
            </div>
            {loading ? (
              <div className="p-4 text-sm font-semibold text-slate-500">Loading payroll...</div>
            ) : profiles.length ? (
              <div className="max-h-[660px] overflow-y-auto">
                {profiles.map((profile) => (
                  <button key={profile.id} className={`flex w-full items-center justify-between gap-3 border-b border-line p-4 text-left hover:bg-slate-50 ${selected?.id === profile.id ? "bg-brand/5" : ""}`} onClick={() => selectProfile(profile)}>
                    <div className="min-w-0">
                      <div className="truncate font-bold text-ink">{profile.employee_detail?.full_name}</div>
                      <div className="truncate text-xs font-semibold text-slate-500">{profile.employee_detail?.c_code} - {profile.employee_detail?.designation}</div>
                    </div>
                    <StatusBadge value={profile.is_complete ? "READY" : "MISSING"} />
                  </button>
                ))}
              </div>
            ) : (
              <EmptyState title="No employees found" message="Create active employees before generating payslips." />
            )}
            <PaginationControls page={profilePage} onPrevious={() => loadProfiles(profilePage.previous)} onNext={() => loadProfiles(profilePage.next)} onPageChange={(nextPage) => loadProfiles(getPageUrl(profilePage, nextPage))} />
          </section>

          {selected ? (
            <form onSubmit={saveProfile} className="rounded-md border border-line bg-white p-5">
              <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2 text-xs font-black uppercase text-brand"><ReceiptText size={16} /> Payroll profile</div>
                  <h2 className="mt-1 text-xl font-black text-ink">{selectedEmployeeName}</h2>
                  <p className="mt-1 text-sm text-slate-500">{selected.employee_detail?.c_code} - {selected.employee_detail?.designation || selected.employee_detail?.department || "Designation not set"}</p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <button type="submit" className="btn-primary !w-auto" disabled={saving}>
                    {saving ? <Loader2 size={16} className="animate-spin" /> : <Save size={16} />} Save
                  </button>
                  <button type="button" className="btn-secondary !w-auto" onClick={() => generate(false)} disabled={generating}>
                    {generating ? <Loader2 size={16} className="animate-spin" /> : <RefreshCw size={16} />} Generate
                  </button>
                  <button type="button" className="btn-primary !w-auto" onClick={() => generate(true)} disabled={generating}>
                    {generating ? <Loader2 size={16} className="animate-spin" /> : <Send size={16} />} Generate & Send
                  </button>
                </div>
              </div>

              <div className="grid gap-3 md:grid-cols-4">
                {["pan", "uan_number", "bank_account", "ifsc_code"].map((key) => (
                  <label key={key} className="block">
                    <span className="mb-1 block text-sm font-semibold text-slate-600">{key.replaceAll("_", " ").toUpperCase()}</span>
                    <input className="field" value={form[key] || ""} onChange={(event) => setForm({ ...form, [key]: event.target.value })} />
                  </label>
                ))}
              </div>

              <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                {moneyFields.map(([key, label]) => (
                  <label key={key} className="block">
                    <span className="mb-1 block text-sm font-semibold text-slate-600">{label}</span>
                    <input className="field" type="number" step="0.01" value={form[key] ?? 0} onChange={(event) => setForm({ ...form, [key]: event.target.value })} />
                  </label>
                ))}
                <label className="block">
                  <span className="mb-1 block text-sm font-semibold text-slate-600">No. of Working Days</span>
                  <input className="field" type="number" min="1" max="31" placeholder="Auto" value={filters.working_days} onChange={(event) => setFilters({ ...filters, working_days: event.target.value })} />
                </label>
              </div>
            </form>
          ) : (
            <EmptyState title="Select an employee" message="Choose an employee to add payroll details." />
          )}
        </div>
      ) : (
        <section className="rounded-md border border-line bg-white">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line p-4">
            <div>
              <h2 className="font-black text-ink">Generated Payslips</h2>
              <p className="mt-1 text-sm text-slate-500">Review days, download, publish, email, or delete generated payslips.</p>
            </div>
            <button className="btn-secondary !w-auto" onClick={() => generate(false)} disabled={generating}>
              {generating ? <Loader2 size={16} className="animate-spin" /> : <RefreshCw size={16} />} Generate
            </button>
          </div>
          {loading ? (
            <div className="p-4 text-sm font-semibold text-slate-500">Loading payslips...</div>
          ) : payslips.length ? (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[1060px] text-left text-sm">
                <thead className="table-head">
                  <tr>
                    <th className="p-3">Employee</th>
                    <th>Period</th>
                    <th className="w-32">Present</th>
                    <th className="w-32">Working</th>
                    <th>Gross</th>
                    <th>Deductions</th>
                    <th>Net</th>
                    <th>Status</th>
                    <th className="w-72">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {payslips.map((payslip) => (
                    <tr key={payslip.id} className="table-row align-middle">
                      <td className="p-3 font-semibold">
                        <div>{payslip.employee_detail?.full_name}</div>
                        <div className="text-xs text-slate-500">{payslip.employee_detail?.c_code}</div>
                      </td>
                      <td>{monthLabel(payslip.month)} {payslip.year}</td>
                      <td>
                        <input className="field h-10" type="number" min="0" max="31" step="0.5" value={payslip.days_present} onChange={(event) => adjustPayslip(payslip, "days_present", event.target.value)} />
                      </td>
                      <td>
                        <input className="field h-10" type="number" min="1" max="31" value={payslip.working_days} onChange={(event) => adjustPayslip(payslip, "working_days", event.target.value)} />
                      </td>
                      <td>{formatMoney(payslip.gross_salary)}</td>
                      <td>{formatMoney(payslip.total_deduction)}</td>
                      <td className="font-bold text-ink">{formatMoney(payslip.net_salary)}</td>
                      <td><StatusBadge value={payslip.is_sent ? "SENT" : "GENERATED"} /></td>
                      <td>
                        <div className="flex flex-wrap gap-2">
                          <button className="btn-secondary !w-auto" type="button" onClick={() => saveAdjustment(payslip)} disabled={adjustingId === payslip.id} title="Save day changes">
                            {adjustingId === payslip.id ? <Loader2 size={15} className="animate-spin" /> : <SlidersHorizontal size={15} />}
                          </button>
                          <button className="btn-secondary !w-auto" type="button" onClick={() => downloadPayslip(payslip)} title="Download payslip"><Download size={15} /></button>
                          <button className="btn-secondary !w-auto" type="button" onClick={() => sendPayslip(payslip, false)} disabled={sendingId === payslip.id} title="Publish to employee panel">
                            {sendingId === payslip.id ? <Loader2 size={15} className="animate-spin" /> : <Check size={15} />}
                          </button>
                          <button className="btn-primary !w-auto" type="button" onClick={() => sendPayslip(payslip, true)} disabled={sendingId === payslip.id} title="Publish and email">
                            {sendingId === payslip.id ? <Loader2 size={15} className="animate-spin" /> : <Mail size={15} />}
                          </button>
                          <button className="btn-danger !w-auto" type="button" onClick={() => deletePayslip(payslip)} disabled={deletingId === payslip.id} title="Delete generated payslip">
                            {deletingId === payslip.id ? <Loader2 size={15} className="animate-spin" /> : <Trash2 size={15} />}
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyState title="No payslips generated" message="Generate payslips after completing payroll profiles." />
          )}
          <PaginationControls page={payslipPage} onPrevious={() => loadPayslips(payslipPage.previous)} onNext={() => loadPayslips(payslipPage.next)} onPageChange={(nextPage) => loadPayslips(getPageUrl(payslipPage, nextPage))} />
        </section>
      )}
    </>
  );
}
