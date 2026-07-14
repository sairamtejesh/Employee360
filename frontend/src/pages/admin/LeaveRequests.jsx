import { useEffect, useState } from "react";
import { CheckCircle2, Eye, Home, Pencil, RotateCcw, Save, Search, X, XCircle } from "lucide-react";
import { useSearchParams } from "react-router-dom";
import api from "../../api/client.js";
import { getList, getPageInfo, getPageLink, getPageUrl } from "../../api/response.js";
import EmptyState from "../../components/EmptyState.jsx";
import PageHeader from "../../components/PageHeader.jsx";
import PaginationControls from "../../components/PaginationControls.jsx";
import StatCard from "../../components/StatCard.jsx";
import StatusBadge from "../../components/StatusBadge.jsx";
import { useSweetAlert } from "../../components/SweetAlertProvider.jsx";

const PAGE_SIZE = 10;
const emptyFilters = { status: "", request_type: "", employee: "", department: "", date: "", page_size: PAGE_SIZE };
const currentLeaveYear = new Date().getMonth() >= 3 ? new Date().getFullYear() : new Date().getFullYear() - 1;
const emptyBalanceFilters = { search: "", employee: "", department: "", team: "", year: currentLeaveYear, page: 1, page_size: PAGE_SIZE };

export default function LeaveRequests() {
  const alert = useSweetAlert();
  const [searchParams] = useSearchParams();
  const focusedRequestId = searchParams.get("request");
  const [requests, setRequests] = useState([]);
  const [page, setPage] = useState({ count: 0, next: null, previous: null, hasNext: false, hasPrevious: false });
  const [employees, setEmployees] = useState([]);
  const [balances, setBalances] = useState({ summary: {}, employees: [] });
  const [balancePage, setBalancePage] = useState({ count: 0, next: null, previous: null, hasNext: false, hasPrevious: false });
  const [filters, setFilters] = useState(emptyFilters);
  const [balanceFilters, setBalanceFilters] = useState(emptyBalanceFilters);
  const [activeTab, setActiveTab] = useState("requests");
  const [reviewModal, setReviewModal] = useState({ open: false, request: null });
  const [savingDecision, setSavingDecision] = useState(false);
  const [editingBalance, setEditingBalance] = useState(null);
  const [balanceEdit, setBalanceEdit] = useState({ month: "", monthly_credit: "", carry_forward: "", leave_balance: "", lop_days: "", paid_used: "", probation_end_date: "", note: "" });
  const [savingBalance, setSavingBalance] = useState(false);

  const loadRequests = (url = "/admin/leave-requests/", params = filters) => api.get(url, { params }).then((res) => {
    setRequests(getList(res));
    setPage(getPageInfo(res));
  });
  const loadBalances = (url = "/admin/leave-requests/balances/", params = balanceFilters) => api.get(url, { params }).then((res) => {
    const payload = res.data || { summary: {}, employees: [] };
    setBalances({ summary: payload.summary || {}, employees: getList({ data: payload.employees }) });
    setBalancePage(getPageInfo(res, "employees"));
  });

  useEffect(() => {
    api.get("/admin/employees/", { params: { active: "true", page_size: 200 } }).then((res) => setEmployees(getList(res)));
    loadRequests();
    loadBalances();
  }, []);

  function openReview(request, status = "") {
    if (status) {
      confirmDecision(request, status);
      return;
    }
    setReviewModal({ open: true, request });
  }

  async function confirmDecision(request, status) {
    if (!request || request.status !== "PENDING" || !status || savingDecision) return;
    const confirmed = await alert.confirm(
      `${status === "APPROVED" ? "Approve" : "Reject"} request?`,
      `${request.employee_detail?.full_name || "Employee"}'s ${request.request_type === "WORK_FROM_HOME" ? "WFH" : "leave"} request will be ${status.toLowerCase()}.`,
      status === "APPROVED" ? "Approve" : "Reject"
    );
    if (!confirmed) return;
    setSavingDecision(true);
    try {
      await api.post(`/admin/leave-requests/${request.id}/decision/`, { status, decision_note: "" });
      await alert.success("Request reviewed", `The request was ${status.toLowerCase()}.`);
      setReviewModal({ open: false, request: null });
      loadRequests();
      loadBalances();
    } catch (err) {
      alert.error("Review failed", err.message || "Could not review request.");
    } finally {
      setSavingDecision(false);
    }
  }

  function resetFilters() {
    const next = emptyFilters;
    setFilters(next);
    loadRequests("/admin/leave-requests/", next);
  }

  function applyBalanceFilters(overrides = {}) {
    const next = { ...balanceFilters, ...overrides };
    setBalanceFilters(next);
    return loadBalances("/admin/leave-requests/balances/", next);
  }

  function resetBalanceFilters() {
    setBalanceFilters(emptyBalanceFilters);
    return loadBalances("/admin/leave-requests/balances/", emptyBalanceFilters);
  }

  function openBalanceEditor(employee) {
    setEditingBalance(employee);
    const month = new Date().getMonth() + 1;
    const ledger = employee.history?.find((row) => row.month === month) || employee.history?.[0] || {};
    setBalanceEdit({
      month: String(ledger.month || month),
      monthly_credit: String(ledger.monthly_credit ?? ""),
      carry_forward: String(ledger.carry_forward ?? ""),
      leave_balance: String(ledger.closing_balance ?? employee.available_leave_balance ?? ""),
      lop_days: String(ledger.lop ?? ""),
      paid_used: String(ledger.used ?? ""),
      probation_end_date: employee.probation_end_date || "",
      note: "",
    });
  }

  function updateEditorMonth(monthValue) {
    const ledger = editingBalance?.history?.find((row) => String(row.month) === String(monthValue)) || {};
    setBalanceEdit((current) => ({
      ...current,
      month: monthValue,
      monthly_credit: String(ledger.monthly_credit ?? ""),
      carry_forward: String(ledger.carry_forward ?? ""),
      leave_balance: String(ledger.closing_balance ?? ""),
      lop_days: String(ledger.lop ?? ""),
      paid_used: String(ledger.used ?? ""),
    }));
  }

  async function updateBalance(event) {
    event.preventDefault();
    if (!editingBalance || !balanceEdit.month) return;
    setSavingBalance(true);
    try {
      await api.patch(`/admin/leave-requests/balances/${editingBalance.employee_id}/`, {
        leave_year_start: editingBalance.leave_year_start || editingBalance.year,
        month: Number(balanceEdit.month),
        monthly_credit: balanceEdit.monthly_credit === "" ? undefined : balanceEdit.monthly_credit,
        carry_forward: balanceEdit.carry_forward === "" ? undefined : balanceEdit.carry_forward,
        leave_balance: balanceEdit.leave_balance === "" ? undefined : balanceEdit.leave_balance,
        lop_days: balanceEdit.lop_days === "" ? undefined : balanceEdit.lop_days,
        paid_used: balanceEdit.paid_used === "" ? undefined : balanceEdit.paid_used,
        probation_end_date: balanceEdit.probation_end_date || null,
        note: balanceEdit.note,
      });
      await loadBalances("/admin/leave-requests/balances/", balanceFilters);
      setEditingBalance(null);
      await alert.success("Leave balance updated", `${editingBalance.full_name}'s leave ledger was updated.`);
    } catch (err) {
      alert.error("Update failed", err.message || "Could not update the leave balance.");
    } finally {
      setSavingBalance(false);
    }
  }

  const summary = balances.summary || {};
  const balanceRows = balances.employees || [];

  return (
    <>
      <PageHeader
        eyebrow="Availability"
        title="Leave & Work From Home"
        description="Review employee requests and monitor leave balance, office, leave, and WFH status."
      />

      <section className="mb-4 grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
        <StatCard label="On Leave Today" value={summary.on_leave_today || 0} icon={XCircle} tone="accent" />
        <StatCard label="WFH Today" value={summary.wfh_today || 0} icon={Home} tone="brand" />
        <StatCard label="Used Leave Days" value={summary.used_leave_days || 0} icon={CheckCircle2} tone="sky" />
        <StatCard label="LOP Days" value={summary.lop_leave_days || 0} icon={XCircle} tone="accent" />
        <StatCard label="Pending Leave Days" value={summary.pending_leave_days || 0} icon={RotateCcw} tone="notice" />
      </section>

      <div className="mb-4 flex flex-wrap gap-2 rounded-lg border border-line bg-white p-2">
        <button className={activeTab === "requests" ? "btn-primary" : "btn-secondary"} onClick={() => setActiveTab("requests")}>Leave & WFH Requests</button>
        <button className={activeTab === "balances" ? "btn-primary" : "btn-secondary"} onClick={() => setActiveTab("balances")}>Employee Leave Balance</button>
      </div>

      {activeTab === "requests" && (
      <>
      <div className="panel mb-4 grid gap-3 p-4 md:grid-cols-3 xl:grid-cols-6">
        <select className="field" value={filters.status} onChange={(e) => setFilters({ ...filters, status: e.target.value })}>
          <option value="">All statuses</option>
          <option value="PENDING">Pending</option>
          <option value="APPROVED">Approved</option>
          <option value="REJECTED">Rejected</option>
          <option value="CANCELLED">Cancelled</option>
        </select>
        <select className="field" value={filters.request_type} onChange={(e) => setFilters({ ...filters, request_type: e.target.value })}>
          <option value="">All types</option>
          <option value="LEAVE">Leave</option>
          <option value="WORK_FROM_HOME">Work From Home</option>
        </select>
        <select className="field" value={filters.employee} onChange={(e) => setFilters({ ...filters, employee: e.target.value })}>
          <option value="">All employees</option>
          {employees.map((employee) => <option key={employee.id} value={employee.id}>{employee.full_name}</option>)}
        </select>
        <input className="field" placeholder="Designation" value={filters.department} onChange={(e) => setFilters({ ...filters, department: e.target.value })} />
        <input className="field" type="date" value={filters.date} onChange={(e) => setFilters({ ...filters, date: e.target.value })} />
        <div className="flex gap-2">
          <button className="btn-secondary flex-1" onClick={() => loadRequests()}><Search size={16} /> Apply</button>
          <button className="btn-secondary" onClick={resetFilters} title="Reset filters"><RotateCcw size={16} /></button>
        </div>
      </div>

      <section className="panel overflow-hidden">
        {requests.length ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="table-head">
                <tr><th className="p-3">Employee</th><th>Type</th><th>Dates</th><th>Days</th><th>Status</th><th>Decision</th><th>Actions</th></tr>
              </thead>
              <tbody>
                {requests.map((request) => (
                  <tr key={request.id} className={`table-row ${String(request.id) === focusedRequestId ? "bg-blue-50/80" : ""}`}>
                    <td className="p-3">
                      <div className="font-bold">{request.employee_detail?.full_name}</div>
                      <div className="text-xs font-semibold text-slate-500">{request.employee_detail?.designation || request.employee_detail?.department}</div>
                    </td>
                    <td>{request.request_type === "WORK_FROM_HOME" ? "Work From Home" : `${request.leave_category} Leave`}</td>
                    <td>{request.start_date} to {request.end_date}</td>
                    <td>{request.total_days}</td>
                    <td><StatusBadge value={request.status} /></td>
                    <td className="max-w-xs text-slate-600">{request.decision_note || "-"}</td>
                    <td>
                      <div className="flex gap-2">
                        <button className="btn-secondary" onClick={() => openReview(request)} title="View request">
                          <Eye size={15} />
                        </button>
                        <button className="btn-secondary" onClick={() => openReview(request, "APPROVED")} disabled={request.status !== "PENDING"} title="Approve">
                          <CheckCircle2 size={15} />
                        </button>
                        <button className="btn-danger" onClick={() => openReview(request, "REJECTED")} disabled={request.status !== "PENDING"} title="Reject">
                          <XCircle size={15} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <PaginationControls page={page} onPrevious={() => loadRequests(getPageLink(page.previous), {})} onNext={() => loadRequests(getPageLink(page.next), {})} onPageChange={(nextPage) => loadRequests(getPageUrl(page, nextPage), {})} />
          </div>
        ) : (
          <EmptyState title="No requests found" message="Try changing status, employee, designation, or date filters." />
        )}
      </section>
      </>
      )}

      {reviewModal.open && (
        <RequestReviewModal
          request={reviewModal.request}
          saving={savingDecision}
          onClose={() => setReviewModal({ open: false, request: null })}
          onDecide={(status) => confirmDecision(reviewModal.request, status)}
        />
      )}

      {activeTab === "balances" && (
      <section className="panel overflow-hidden">
        <div className="border-b border-line p-4">
          <h2 className="font-black text-theme-primary">Leave ledger report</h2>
          <p className="mt-1 text-sm font-semibold text-theme-secondary">Monthly credits, carry-forward, paid leave, LOP, and probation eligibility for the April to March leave year.</p>
        </div>
        <div className="grid gap-3 border-b border-line p-4 md:grid-cols-3 xl:grid-cols-6">
          <input className="field xl:col-span-2" placeholder="Search name, email, C-Code, role" value={balanceFilters.search} onChange={(event) => setBalanceFilters({ ...balanceFilters, search: event.target.value })} />
          <select className="field" value={balanceFilters.employee} onChange={(event) => setBalanceFilters({ ...balanceFilters, employee: event.target.value })}>
            <option value="">All employees</option>
            {employees.map((employee) => <option key={employee.id} value={employee.id}>{employee.full_name}</option>)}
          </select>
          <input className="field" placeholder="Department" value={balanceFilters.department} onChange={(event) => setBalanceFilters({ ...balanceFilters, department: event.target.value })} />
          <input className="field" placeholder="Team" value={balanceFilters.team} onChange={(event) => setBalanceFilters({ ...balanceFilters, team: event.target.value })} />
          <input className="field" type="number" min="2000" max="2100" value={balanceFilters.year} onChange={(event) => setBalanceFilters({ ...balanceFilters, year: event.target.value })} />
          <div className="flex gap-2 xl:col-span-6">
            <button className="btn-secondary !w-auto" onClick={() => applyBalanceFilters({ page: 1 })}><Search size={16} /> Apply</button>
            <button className="btn-secondary !w-auto" onClick={resetBalanceFilters} title="Reset balance filters"><RotateCcw size={16} /> Reset</button>
          </div>
        </div>
        {balanceRows.length ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="table-head">
                <tr><th className="p-3">Employee</th><th>Availability</th><th>Probation</th><th>Current Credit</th><th>Carry Forward</th><th>Available</th><th>Paid Used</th><th>LOP</th><th>Pending</th><th>WFH</th><th>Action</th></tr>
              </thead>
              <tbody>
                {balanceRows.map((employee) => (
                  <tr key={employee.employee_id} className="table-row">
                    <td className="p-3">
                      <div className="font-bold">{employee.full_name}</div>
                      <div className="text-xs font-semibold text-slate-500">{employee.c_code} - {employee.designation || employee.department}</div>
                    </td>
                    <td><StatusBadge value={employee.availability?.status} /></td>
                    <td>
                      <div className="font-semibold">{employee.probation_status || (employee.is_employee_probation_completed ? "Completed" : "Active")}</div>
                      <div className="text-xs text-slate-500">{employee.probation_end_date || employee.eligible_from || "-"}</div>
                    </td>
                    <td>{employee.current_month_credit}</td>
                    <td>{employee.carry_forward}</td>
                    <td className="font-black text-emerald-700">{employee.available_leave_balance ?? employee.remaining_leave_days}</td>
                    <td>{employee.used_leave_days}</td>
                    <td>{employee.lop_leave_days}</td>
                    <td>{employee.pending_leave_days}</td>
                    <td>{employee.approved_wfh_days}</td>
                    <td>
                      <button className="btn-secondary !w-auto" onClick={() => openBalanceEditor(employee)} title="Update leave balance">
                        <Pencil size={15} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <PaginationControls
              page={balancePage}
              onPrevious={() => applyBalanceFilters({ page: Math.max((balancePage.page || 1) - 1, 1) })}
              onNext={() => applyBalanceFilters({ page: (balancePage.page || 1) + 1 })}
              onPageChange={(nextPage) => applyBalanceFilters({ page: nextPage })}
              onPageSizeChange={(page_size) => applyBalanceFilters({ page: 1, page_size })}
            />
          </div>
        ) : (
          <EmptyState title="No balance rows" message="Active employees will appear here." />
        )}
      </section>
      )}

      {editingBalance && (
        <div className="modal-backdrop">
          <form onSubmit={updateBalance} className="modal-card max-w-md">
            <div className="flex items-start justify-between gap-3 border-b border-line p-4">
              <div>
                <div className="text-xs font-black uppercase text-brand">Leave ledger override</div>
                <h2 className="mt-1 text-xl font-black text-ink">{editingBalance.full_name}</h2>
                <p className="mt-1 text-sm font-semibold text-slate-500">Update monthly credit, carry-forward, balance, LOP, and probation details.</p>
              </div>
              <button type="button" className="btn-secondary !w-auto" onClick={() => setEditingBalance(null)} aria-label="Close leave balance editor">
                <X size={18} />
              </button>
            </div>
            <div className="modal-body grid gap-3 p-4 sm:grid-cols-2">
              <label className="block">
                <span className="mb-1 block text-sm font-semibold text-slate-600">Month</span>
                <select className="field" value={balanceEdit.month} onChange={(event) => updateEditorMonth(event.target.value)} required>
                  {(editingBalance.history || []).map((row) => <option key={row.month} value={row.month}>{row.month_label}</option>)}
                </select>
              </label>
              <label className="block">
                <span className="mb-1 block text-sm font-semibold text-slate-600">Monthly credit</span>
                <input className="field" type="number" min="0" max="31" step="0.5" value={balanceEdit.monthly_credit} onChange={(event) => setBalanceEdit({ ...balanceEdit, monthly_credit: event.target.value })} />
              </label>
              <label className="block">
                <span className="mb-1 block text-sm font-semibold text-slate-600">Carry forward</span>
                <input className="field" type="number" min="0" max="365" step="0.5" value={balanceEdit.carry_forward} onChange={(event) => setBalanceEdit({ ...balanceEdit, carry_forward: event.target.value })} />
              </label>
              <label className="block">
                <span className="mb-1 block text-sm font-semibold text-slate-600">Leave balance</span>
                <input className="field" type="number" min="0" max="365" step="0.5" value={balanceEdit.leave_balance} onChange={(event) => setBalanceEdit({ ...balanceEdit, leave_balance: event.target.value })} />
              </label>
              <label className="block">
                <span className="mb-1 block text-sm font-semibold text-slate-600">Paid leaves used</span>
                <input className="field" type="number" min="0" max="365" step="0.5" value={balanceEdit.paid_used} onChange={(event) => setBalanceEdit({ ...balanceEdit, paid_used: event.target.value })} />
              </label>
              <label className="block">
                <span className="mb-1 block text-sm font-semibold text-slate-600">LOP days</span>
                <input className="field" type="number" min="0" max="365" step="0.5" value={balanceEdit.lop_days} onChange={(event) => setBalanceEdit({ ...balanceEdit, lop_days: event.target.value })} />
              </label>
              <label className="block sm:col-span-2">
                <span className="mb-1 block text-sm font-semibold text-slate-600">Probation end date</span>
                <input className="field" type="date" value={balanceEdit.probation_end_date || ""} onChange={(event) => setBalanceEdit({ ...balanceEdit, probation_end_date: event.target.value })} />
              </label>
              <label className="block sm:col-span-2">
                <span className="mb-1 block text-sm font-semibold text-slate-600">Audit note</span>
                <textarea className="field min-h-20" value={balanceEdit.note} onChange={(event) => setBalanceEdit({ ...balanceEdit, note: event.target.value })} placeholder="Reason for manual change" />
              </label>
              <p className="text-sm font-semibold text-slate-500 sm:col-span-2">Every change is logged for audit. Blank fields keep the calculated policy value.</p>
            </div>
            <div className="modal-actions">
              <button type="button" className="btn-secondary !w-auto" onClick={() => setEditingBalance(null)}>Cancel</button>
              <button type="submit" className="btn-primary !w-auto" disabled={savingBalance}>
                <Save size={16} /> {savingBalance ? "Saving" : "Save"}
              </button>
            </div>
          </form>
        </div>
      )}
    </>
  );
}

function RequestReviewModal({ request, saving, onClose, onDecide }) {
  if (!request) return null;
  const pending = request.status === "PENDING";
  const typeLabel = request.request_type === "WORK_FROM_HOME" ? "Work From Home" : `${request.leave_category} Leave`;

  return (
    <div className="modal-backdrop">
      <div className="modal-card max-w-2xl">
        <div className="flex items-start justify-between gap-3 border-b border-line p-5">
          <div>
            <div className="text-xs font-black uppercase text-brand">Request review</div>
            <h2 className="mt-1 text-xl font-black text-ink">{request.employee_detail?.full_name || "Employee"}</h2>
            <p className="mt-1 text-sm font-semibold text-slate-500">{typeLabel}</p>
          </div>
          <button type="button" className="btn-secondary !w-auto" onClick={onClose} aria-label="Close request review">
            <X size={18} />
          </button>
        </div>

        <div className="modal-body grid gap-4 p-5 sm:grid-cols-2">
          <ReviewFact label="Designation" value={request.employee_detail?.designation || request.employee_detail?.department || "-"} />
          <ReviewFact label="Status" value={<StatusBadge value={request.status} />} />
          <ReviewFact label="Dates" value={`${request.start_date} to ${request.end_date}`} />
          <ReviewFact label="Days" value={request.total_days} />
          <div className="sm:col-span-2">
            <div className="text-xs font-black uppercase text-slate-400">Reason</div>
            <div className="mt-2 rounded-md bg-slate-50 p-3 text-sm font-semibold leading-6 text-slate-700">{request.reason || "-"}</div>
          </div>
        </div>

        <div className="modal-actions">
          <button type="button" className="btn-secondary" onClick={onClose}>Close</button>
          {pending && (
            <>
              <button
                type="button"
                className="btn-primary"
                onClick={() => onDecide("APPROVED")}
                disabled={saving}
              >
                <CheckCircle2 size={16} /> Approve
              </button>
              <button
                type="button"
                className="btn-danger"
                onClick={() => onDecide("REJECTED")}
                disabled={saving}
              >
                <XCircle size={16} /> Reject
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}

function ReviewFact({ label, value }) {
  return (
    <div className="rounded-md border border-line p-3">
      <div className="text-xs font-black uppercase text-slate-400">{label}</div>
      <div className="mt-2 break-words text-sm font-bold text-ink">{value}</div>
    </div>
  );
}
