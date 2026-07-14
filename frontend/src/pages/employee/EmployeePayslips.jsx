import { useEffect, useMemo, useState } from "react";
import { Download, FileText, RefreshCw } from "lucide-react";
import api from "../../api/client.js";
import { getList, getPageInfo, getPageUrl } from "../../api/response.js";
import EmptyState from "../../components/EmptyState.jsx";
import PageHeader from "../../components/PageHeader.jsx";
import PaginationControls from "../../components/PaginationControls.jsx";
import StatusBadge from "../../components/StatusBadge.jsx";

const currentYear = new Date().getFullYear();
const PAGE_SIZE = 10;

function monthName(month) {
  return new Date(2026, Number(month) - 1, 1).toLocaleString(undefined, { month: "long" });
}

function formatMoney(value) {
  return Number(value || 0).toLocaleString(undefined, { maximumFractionDigits: 2 });
}

export default function EmployeePayslips() {
  const [year, setYear] = useState(currentYear);
  const [payslips, setPayslips] = useState([]);
  const [page, setPage] = useState({ count: 0, next: null, previous: null, hasNext: false, hasPrevious: false });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const totalNet = useMemo(() => payslips.reduce((sum, payslip) => sum + Number(payslip.net_salary || 0), 0), [payslips]);

  async function load(url = "/employee/payslips/", params = { year, page_size: PAGE_SIZE }) {
    setLoading(true);
    setError("");
    try {
      const response = await api.get(url, { params: url.includes("?") ? {} : params });
      setPayslips(getList(response));
      setPage(getPageInfo(response));
    } catch (err) {
      setError(err.message || "Could not load payslips.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { load(); }, []);

  async function downloadPayslip(payslip) {
    const blob = await api.get(`/employee/payslips/${payslip.id}/download/`, { responseType: "blob" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `Payslip_${monthName(payslip.month)}_${payslip.year}.pdf`;
    anchor.click();
    URL.revokeObjectURL(url);
  }

  return (
    <>
      <PageHeader
        eyebrow="Payroll"
        title="Payslips"
        description="Download the payslips shared by HR."
        actions={
          <div className="flex flex-wrap gap-2">
            <input className="field h-10 w-28" type="number" min="2020" max="2100" value={year} onChange={(event) => setYear(event.target.value)} />
            <button className="btn-secondary !w-auto" onClick={() => load("/employee/payslips/", { year, page_size: PAGE_SIZE })}><RefreshCw size={16} /> Refresh</button>
          </div>
        }
      />

      <div className="mb-4 grid gap-3 md:grid-cols-3">
        <div className="panel p-4">
          <div className="text-2xl font-black text-ink">{payslips.length}</div>
          <div className="text-sm font-semibold text-slate-500">Payslips on this page</div>
        </div>
        <div className="panel p-4">
          <div className="text-2xl font-black text-ink">{formatMoney(totalNet)}</div>
          <div className="text-sm font-semibold text-slate-500">Total net pay shown</div>
        </div>
        <div className="panel p-4">
          <div className="text-2xl font-black text-ink">{year}</div>
          <div className="text-sm font-semibold text-slate-500">Selected year</div>
        </div>
      </div>

      {error && <div className="mb-4 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm font-semibold text-accent">{error}</div>}

      {loading ? (
        <div className="grid gap-3">
          {[1, 2, 3].map((item) => <div key={item} className="panel h-28 animate-pulse bg-white/70" />)}
        </div>
      ) : payslips.length ? (
        <section className="panel overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-left text-sm">
              <thead className="table-head">
                <tr>
                  <th className="p-3">Month</th>
                  <th>Attendance</th>
                  <th>Gross</th>
                  <th>Deductions</th>
                  <th>Net</th>
                  <th>Status</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {payslips.map((payslip) => (
                  <tr key={payslip.id} className="table-row">
                    <td className="p-3 font-bold text-ink">
                      <div className="flex items-center gap-2"><FileText size={16} /> {monthName(payslip.month)} {payslip.year}</div>
                    </td>
                    <td>{payslip.days_present}/{payslip.working_days}</td>
                    <td>{formatMoney(payslip.gross_salary)}</td>
                    <td>{formatMoney(payslip.total_deduction)}</td>
                    <td className="font-black text-ink">{formatMoney(payslip.net_salary)}</td>
                    <td><StatusBadge value="AVAILABLE" /></td>
                    <td>
                      <button className="btn-primary !w-auto" type="button" onClick={() => downloadPayslip(payslip)}>
                        <Download size={16} /> Download
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <PaginationControls
            page={page}
            onPrevious={() => load(page.previous)}
            onNext={() => load(page.next)}
            onPageChange={(nextPage) => load(getPageUrl(page, nextPage))}
          />
        </section>
      ) : (
        <EmptyState title="No payslips shared" message="Payslips appear here after HR sends them from payroll." />
      )}
    </>
  );
}
