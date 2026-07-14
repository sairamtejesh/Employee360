import { useEffect, useState } from "react";
import { CalendarCheck2, Check, Download, HelpCircle, Home, Landmark, Plus, RotateCcw, ShieldCheck, TrendingUp, WalletCards, XCircle } from "lucide-react";
import api from "../../api/client.js";
import { getList, getPageInfo, getPageUrl } from "../../api/response.js";
import EmptyState from "../../components/EmptyState.jsx";
import PaginationControls from "../../components/PaginationControls.jsx";
import StatusBadge from "../../components/StatusBadge.jsx";
import { useSweetAlert } from "../../components/SweetAlertProvider.jsx";

const emptyForm = {
  request_type: "LEAVE",
  leave_category: "CASUAL",
  start_date: "",
  end_date: "",
  reason: "",
};
const PAGE_SIZE = 10;

function days(value) {
  const number = Number(value || 0);
  return Number.isInteger(number) ? number : number.toFixed(1);
}

function formatDate(value) {
  return value ? new Date(value).toLocaleDateString([], { day: "2-digit", month: "short", year: "numeric" }) : "-";
}

function leaveUnit(value, singular = "Leave", plural = "Leaves") {
  return Number(value || 0) === 1 ? singular : plural;
}

export default function EmployeeLeaveRequests() {
  const alert = useSweetAlert();
  const [activeTab, setActiveTab] = useState("balance");
  const [requests, setRequests] = useState([]);
  const [requestPage, setRequestPage] = useState(null);
  const [balance, setBalance] = useState(null);
  const [history, setHistory] = useState([]);
  const [form, setForm] = useState(emptyForm);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const load = async (url = "/employee/leave-requests/", params = { page_size: PAGE_SIZE }) => {
    const [requestRes, balanceRes, historyRes] = await Promise.all([
      api.get(url, { params }),
      api.get("/employee/leave-balance/"),
      api.get("/employee/leave-history/"),
    ]);
    setRequests(getList(requestRes.data));
    setRequestPage(getPageInfo(requestRes.data));
    setBalance(balanceRes.data || null);
    setHistory(historyRes.data || balanceRes.data?.history || []);
  };

  useEffect(() => { load(); }, []);

  async function submit(e) {
    e.preventDefault();
    setSaving(true);
    setError("");
    try {
      const payload = {
        ...form,
        leave_category: form.request_type === "LEAVE" ? form.leave_category : "",
      };
      await api.post("/employee/leave-requests/", payload);
      await alert.success("Request submitted", "Your request is waiting for admin approval.");
      setForm(emptyForm);
      load();
    } catch (err) {
      setError(err.message || "Could not submit request.");
    } finally {
      setSaving(false);
    }
  }

  async function cancelRequest(request) {
    const confirmed = await alert.confirm("Cancel request?", "This pending request will be cancelled.", "Cancel request");
    if (!confirmed) return;
    try {
      await api.post(`/employee/leave-requests/${request.id}/cancel/`, {});
      await alert.success("Request cancelled", "The request has been cancelled.");
      load();
    } catch (err) {
      alert.error("Cancel failed", err.message || "Could not cancel request.");
    }
  }

  function downloadBalanceReport() {
    const headers = ["Month", "Monthly Credit", "Carry Forward", "Used", "LOP", "Closing Balance", "Eligibility"];
    const rows = history.map((row) => [
      row.month_label,
      days(row.monthly_credit),
      days(row.carry_forward),
      days(row.used),
      days(row.lop),
      days(row.closing_balance),
      row.eligible_for_credit ? "Eligible" : "Probation",
    ]);
    const csv = [headers, ...rows].map((row) => row.map((cell) => `"${String(cell ?? "").replaceAll('"', '""')}"`).join(",")).join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `leave-balance-${balance?.leave_year_label || "report"}.csv`;
    anchor.click();
    URL.revokeObjectURL(url);
  }

  return (
    <>
      <section className="mb-4 overflow-hidden rounded-lg border border-white/80 bg-gradient-to-r from-white via-emerald-50/80 to-emerald-100/60 px-4 py-5 shadow-sm sm:px-5 lg:px-6">
        <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
          <div className="min-w-0">
            <div className="flex items-start gap-4">
              <div className="grid h-12 w-12 shrink-0 place-items-center rounded-lg bg-emerald-100 text-emerald-700 shadow-sm">
                <CalendarCheck2 size={27} />
              </div>
              <div>
                <h1 className="text-2xl font-black leading-tight text-theme-primary sm:text-3xl">Leave & WFH Dashboard</h1>
                <p className="mt-2 text-sm font-semibold text-theme-secondary">Track your leave balance, requests and work from home status</p>
              </div>
            </div>
            <div className="mt-5 flex flex-wrap gap-2">
              <DashboardTab active={activeTab === "requests"} onClick={() => setActiveTab("requests")} icon={CalendarCheck2}>
                Requests
              </DashboardTab>
              <DashboardTab active={activeTab === "balance"} onClick={() => setActiveTab("balance")} icon={WalletCards}>
                Leave Ledger
              </DashboardTab>
            </div>
          </div>
          <div className="hidden h-32 w-72 shrink-0 items-end justify-center md:flex">
            <div className="relative h-28 w-48">
              <div className="absolute bottom-0 left-2 h-24 w-24 rounded-t-lg border border-emerald-100 bg-white shadow-lg">
                <div className="flex h-7 items-center justify-center gap-3 rounded-t-lg bg-emerald-500">
                  <span className="h-5 w-2 rounded-full bg-slate-600" />
                  <span className="h-5 w-2 rounded-full bg-slate-600" />
                  <span className="h-5 w-2 rounded-full bg-slate-600" />
                </div>
                <div className="grid grid-cols-4 gap-2 p-3">
                  {Array.from({ length: 12 }).map((_, index) => (
                    <span key={index} className={`h-3 rounded-sm ${[0, 7, 11].includes(index) ? "bg-emerald-100 text-emerald-600" : "bg-slate-100"}`}>
                      {[0, 7, 11].includes(index) && <Check size={12} />}
                    </span>
                  ))}
                </div>
              </div>
              <div className="absolute bottom-0 right-2 h-14 w-10 rounded-b-lg rounded-t-sm bg-emerald-100" />
              <div className="absolute bottom-10 right-7 h-12 w-4 rotate-12 rounded-full bg-emerald-500" />
              <div className="absolute bottom-10 right-1 h-10 w-4 -rotate-12 rounded-full bg-emerald-400" />
            </div>
          </div>
        </div>
      </section>

      {activeTab === "requests" && <div className="grid gap-4 xl:grid-cols-[360px_minmax(0,1fr)]">
        <section className="panel p-5">
          <div className="mb-4 flex items-center gap-2">
            <div className="grid h-10 w-10 place-items-center rounded-md bg-brand/10 text-brand"><Plus size={20} /></div>
            <div>
              <h2 className="font-black text-theme-primary">New request</h2>
              <p className="text-sm font-semibold text-theme-secondary">Extra days become LOP automatically after approval.</p>
            </div>
          </div>
          <form className="space-y-4" onSubmit={submit}>
            <label className="block">
              <span className="mb-1 block text-sm font-semibold text-slate-600">Request Type</span>
              <select className="field" value={form.request_type} onChange={(e) => setForm({ ...form, request_type: e.target.value })}>
                <option value="LEAVE">Leave</option>
                <option value="WORK_FROM_HOME">Work From Home</option>
              </select>
            </label>
            {form.request_type === "LEAVE" && (
              <label className="block">
                <span className="mb-1 block text-sm font-semibold text-slate-600">Leave Type</span>
                <select className="field" value={form.leave_category} onChange={(e) => setForm({ ...form, leave_category: e.target.value })}>
                  <option value="CASUAL">Casual</option>
                  <option value="SICK">Sick</option>
                  <option value="EARNED">Earned</option>
                  <option value="UNPAID">Unpaid</option>
                  <option value="OTHER">Other</option>
                </select>
              </label>
            )}
            <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-1">
              <label className="block">
                <span className="mb-1 block text-sm font-semibold text-slate-600">Start Date</span>
                <input className="field" type="date" value={form.start_date} onChange={(e) => setForm({ ...form, start_date: e.target.value })} required />
              </label>
              <label className="block">
                <span className="mb-1 block text-sm font-semibold text-slate-600">End Date</span>
                <input className="field" type="date" value={form.end_date} onChange={(e) => setForm({ ...form, end_date: e.target.value })} required />
              </label>
            </div>
            <label className="block">
              <span className="mb-1 block text-sm font-semibold text-slate-600">Reason</span>
              <textarea className="field min-h-28" value={form.reason} onChange={(e) => setForm({ ...form, reason: e.target.value })} required />
            </label>
            {error && <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm font-semibold text-accent">{error}</div>}
            <button className="btn-primary w-full justify-center" disabled={saving}>{saving ? "Submitting..." : "Submit Request"}</button>
          </form>
        </section>

        <div className="space-y-4">
          <section className="panel overflow-hidden">
            <div className="border-b border-line p-4">
              <h2 className="font-black text-theme-primary">My Requests</h2>
              <p className="mt-1 text-sm font-semibold text-theme-secondary">Track submitted leave and work from home requests.</p>
            </div>
            {requests.length ? (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[760px] text-left text-sm">
                  <thead className="table-head">
                    <tr><th className="p-3">Type</th><th>Dates</th><th>Days</th><th>Paid</th><th>LOP</th><th>Status</th><th>Action</th></tr>
                  </thead>
                  <tbody>
                    {requests.map((request) => (
                      <tr key={request.id} className="table-row">
                        <td className="p-3 font-bold">{request.request_type === "WORK_FROM_HOME" ? "Work From Home" : `${request.leave_category} Leave`}</td>
                        <td>{request.start_date} to {request.end_date}</td>
                        <td>{days(request.total_days)}</td>
                        <td>{days(request.paid_leave_days)}</td>
                        <td>{days(request.lop_days)}</td>
                        <td><StatusBadge value={request.status} /></td>
                        <td>
                          <button className="btn-secondary" onClick={() => cancelRequest(request)} disabled={request.status !== "PENDING"} title="Cancel request">
                            <XCircle size={15} />
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <PaginationControls page={requestPage} onPrevious={() => load(requestPage.previous, {})} onNext={() => load(requestPage.next, {})} onPageChange={(nextPage) => load(getPageUrl(requestPage, nextPage), {})} />
              </div>
            ) : (
              <EmptyState title="No requests yet" message="Submit leave or work from home requests from the form." />
            )}
          </section>
        </div>
      </div>}

      {activeTab === "balance" && (
        <div className="space-y-4">
          <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <BalanceCard icon={WalletCards} label="Available Balance" value={days(balance?.available_leave_balance)} unit={leaveUnit(balance?.available_leave_balance)} caption="Total available" title="Current usable paid leave balance after credits, carry-forward, and approved paid leave." tone="green" strong />
            <BalanceCard icon={CalendarCheck2} label="Current Month Credit" value={days(balance?.current_month_credit)} unit={leaveUnit(balance?.current_month_credit)} caption="Credited this month" title="2 paid leaves are credited every eligible month after probation." tone="blue" />
            <BalanceCard icon={RotateCcw} label="Carry Forward" value={days(balance?.carry_forward)} unit={leaveUnit(balance?.carry_forward)} caption="Brought forward" title="Unused paid leaves automatically move to the next month inside the April to March leave year." tone="violet" />
            <BalanceCard icon={XCircle} label="LOP Days" value={days(balance?.lop_days)} unit={leaveUnit(balance?.lop_days, "Day", "Days")} caption="Loss of Pay" title="Leave days beyond available balance are tracked as Loss of Pay." tone="red" />
            <BalanceCard icon={TrendingUp} label="Used This Month" value={days(balance?.leaves_used_this_month)} unit={leaveUnit(balance?.leaves_used_this_month)} caption="Taken this month" title="Paid leave consumed in the current calendar month." tone="cyan" />
            <BalanceCard icon={Landmark} label="Used This Leave Year" value={days(balance?.total_leaves_used_leave_year)} unit={leaveUnit(balance?.total_leaves_used_leave_year)} caption="Taken this leave year" title="Total paid leave consumed from April to March." tone="amber" />
            <BalanceCard icon={ShieldCheck} label="Probation Status" value={balance?.probation_status || "-"} caption={balance?.eligible_from ? `Eligible from ${formatDate(balance.eligible_from)}` : "Not eligible yet"} title="Monthly credit starts from the month where probation end date falls." tone="green" />
            <BalanceCard icon={Home} label="Leave Year" value={balance?.leave_year_label || "-"} caption={`${history.length || 12} months remaining`} title="The leave year runs from April to March." tone="blue" valueSize="text-lg sm:text-xl" />
          </section>

          <section className="panel overflow-hidden">
            <div className="flex flex-col gap-3 border-b border-line p-4 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h2 className="font-black text-theme-primary">Monthly Leave Ledger</h2>
                <p className="mt-1 text-sm font-semibold text-theme-secondary">View your monthly leave entitlement, usage, LOP and closing balance</p>
              </div>
              <button className="btn-secondary !w-auto" onClick={downloadBalanceReport} disabled={!history.length}>
                <Download size={16} /> Download Report
              </button>
            </div>
            {history.length ? (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[760px] text-left text-sm">
                  <thead className="table-head">
                    <tr><th className="p-3">Month</th><th>Monthly Credit</th><th>Carry Forward</th><th>Used</th><th>LOP</th><th>Closing Balance</th><th>Eligibility</th></tr>
                  </thead>
                  <tbody>
                    {history.map((row) => (
                      <tr key={`${row.leave_year_start}-${row.month}`} className="table-row">
                        <td className="p-3 font-bold">{row.month_label}</td>
                        <td>{days(row.monthly_credit)}</td>
                        <td>{days(row.carry_forward)}</td>
                        <td>{days(row.used)}</td>
                        <td>{days(row.lop)}</td>
                        <td className="font-black text-emerald-700">{days(row.closing_balance)}</td>
                        <td><span className={`inline-flex rounded-full px-2 py-1 text-[11px] font-black uppercase ${row.eligible_for_credit ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-700"}`}>{row.eligible_for_credit ? "Eligible" : "Probation"}</span></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <div className="flex items-center gap-2 border-t border-line px-4 py-3 text-xs font-semibold text-theme-secondary">
                  <HelpCircle size={14} className="text-slate-400" />
                  <span>LOP (Loss of Pay) days will be deducted from your closing balance.</span>
                </div>
              </div>
            ) : (
              <EmptyState title="No leave history" message="Monthly leave ledger rows will appear after policy calculation runs." />
            )}
          </section>
        </div>
      )}
    </>
  );
}

function DashboardTab({ active, onClick, icon: Icon, children }) {
  return (
    <button
      type="button"
      className={`inline-flex h-10 items-center gap-2 rounded-md px-4 text-sm font-black transition ${
        active
          ? "bg-brand text-white shadow-md shadow-emerald-900/15"
          : "border border-line bg-white text-theme-secondary shadow-sm hover:border-brand/30 hover:text-theme-primary"
      }`}
      onClick={onClick}
    >
      <Icon size={16} />
      {children}
    </button>
  );
}

function BalanceCard({ icon: Icon, label, value, unit, caption, title, strong = false, tone = "brand", valueSize = "text-2xl" }) {
  const tones = {
    green: "bg-emerald-50 text-emerald-600",
    blue: "bg-sky-50 text-blue-600",
    violet: "bg-violet-50 text-violet-600",
    red: "bg-red-50 text-red-600",
    cyan: "bg-cyan-50 text-cyan-600",
    amber: "bg-amber-50 text-amber-600",
    brand: "bg-brand/10 text-brand",
  };
  const valueTone = {
    green: "text-emerald-700",
    blue: "text-blue-600",
    violet: "text-violet-600",
    red: "text-red-600",
    cyan: "text-cyan-600",
    amber: "text-amber-600",
    brand: "text-theme-primary",
  };
  return (
    <div className="panel min-h-[112px] p-4 shadow-sm shadow-slate-200/60 transition hover:-translate-y-0.5 hover:border-brand/20 hover:shadow-md">
      <div className="flex items-start gap-3">
        <div className={`grid h-11 w-11 shrink-0 place-items-center rounded-md ${tones[tone] || tones.brand}`}><Icon size={21} /></div>
        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-2">
            <div className="text-[11px] font-black uppercase tracking-wide text-theme-muted">{label}</div>
            {title && <HelpCircle size={14} className="mt-0.5 shrink-0 text-slate-400" title={title} />}
          </div>
          <div className={`mt-2 flex flex-wrap items-baseline gap-2 font-black leading-tight ${valueSize} ${strong ? "text-emerald-700" : valueTone[tone] || "text-theme-primary"}`}>
            <span>{value}</span>
            {unit && <span className="text-xs font-black">{unit}</span>}
          </div>
          {caption && <div className="mt-2 text-xs font-semibold text-theme-secondary">{caption}</div>}
        </div>
      </div>
    </div>
  );
}
