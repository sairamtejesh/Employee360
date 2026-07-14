import { useEffect, useMemo, useState } from "react";
import { Download, FileText, Search } from "lucide-react";
import api from "../../api/client.js";
import { getList } from "../../api/response.js";
import EmptyState from "../../components/EmptyState.jsx";
import PageHeader from "../../components/PageHeader.jsx";
import StatusBadge from "../../components/StatusBadge.jsx";

const categories = [
  ["", "All categories"],
  ["HR", "HR Policy"],
  ["ATTENDANCE", "Attendance"],
  ["LEAVE", "Leave & WFH"],
  ["SECURITY", "Security"],
  ["PAYROLL", "Payroll"],
  ["GENERAL", "General"],
];

function formatDate(value) {
  if (!value) return "Latest policy";
  return new Date(`${value}T00:00:00`).toLocaleDateString(undefined, { day: "numeric", month: "long", year: "numeric" });
}

export default function EmployeePolicies() {
  const [policies, setPolicies] = useState([]);
  const [filters, setFilters] = useState({ search: "", category: "" });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const filtered = useMemo(() => policies, [policies]);

  async function load(params = filters) {
    setLoading(true);
    setError("");
    try {
      const response = await api.get("/employee/policies/", { params });
      setPolicies(getList(response));
    } catch (err) {
      setError(err.message || "Could not load policies.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { load(); }, []);

  return (
    <>
      <PageHeader
        eyebrow="Company policies"
        title="Policies"
        description="Read the latest HR, attendance, leave, security, payroll, and general company policies."
      />

      <div className="panel mb-4 grid gap-3 p-4 md:grid-cols-[minmax(0,1fr)_220px_auto]">
        <input className="field" placeholder="Search policies" value={filters.search} onChange={(event) => setFilters({ ...filters, search: event.target.value })} />
        <select className="field" value={filters.category} onChange={(event) => setFilters({ ...filters, category: event.target.value })}>
          {categories.map(([value, label]) => <option key={label} value={value}>{label}</option>)}
        </select>
        <button className="btn-secondary !w-auto" onClick={() => load(filters)}><Search size={16} /> Apply</button>
      </div>

      {error && <div className="mb-4 rounded-md border border-red-200 bg-red-50 p-3 text-sm font-semibold text-red-700">{error}</div>}

      {loading ? (
        <div className="grid gap-4 lg:grid-cols-2">
          {[1, 2, 3, 4].map((item) => <div key={item} className="h-56 animate-pulse rounded-lg bg-slate-100" />)}
        </div>
      ) : filtered.length ? (
        <div className="grid gap-4 lg:grid-cols-2">
          {filtered.map((policy) => (
            <article key={policy.id} className="rounded-lg border border-line bg-white p-5 shadow-sm">
              <div className="flex items-start gap-3">
                <div className="grid h-12 w-12 shrink-0 place-items-center rounded-md bg-emerald-50 text-brand ring-1 ring-emerald-100">
                  <FileText size={22} />
                </div>
                <div className="min-w-0">
                  <div className="flex flex-wrap gap-2">
                    <StatusBadge value={policy.category_label || policy.category} />
                    <span className="rounded-full bg-slate-100 px-2 py-1 text-xs font-black uppercase text-slate-500">{formatDate(policy.published_on)}</span>
                  </div>
                  <h2 className="mt-2 break-words text-xl font-black text-ink">{policy.title}</h2>
                  {policy.summary && <p className="mt-2 text-sm font-semibold leading-6 text-slate-600">{policy.summary}</p>}
                </div>
              </div>
              <div className="mt-5 whitespace-pre-line rounded-md border border-line bg-slate-50 p-4 text-sm leading-7 text-slate-700">
                {policy.content}
              </div>
              {policy.attachment_url && (
                <a className="btn-secondary mt-4 !w-auto" href={policy.attachment_url} target="_blank" rel="noreferrer">
                  <Download size={16} /> View Attachment
                </a>
              )}
            </article>
          ))}
        </div>
      ) : (
        <EmptyState title="No policies available" message="Published company policies will appear here." />
      )}
    </>
  );
}
