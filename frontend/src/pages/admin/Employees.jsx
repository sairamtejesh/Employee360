import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Edit, Plus, SlidersHorizontal, Trash2, UserRound, UsersRound } from "lucide-react";
import api from "../../api/client.js";
import { getList, getPageInfo, getPageUrl } from "../../api/response.js";
import EmptyState from "../../components/EmptyState.jsx";
import PageHeader from "../../components/PageHeader.jsx";
import PaginationControls from "../../components/PaginationControls.jsx";
import StatusBadge from "../../components/StatusBadge.jsx";
import { useSweetAlert } from "../../components/SweetAlertProvider.jsx";

const PAGE_SIZE = 10;

function employeeQueryParams(filters) {
  const search = filters.search.trim();
  return {
    page_size: PAGE_SIZE,
    department: filters.department,
    designation: filters.designation,
    search: search.length >= 3 ? search : "",
  };
}

export default function Employees() {
  const alert = useSweetAlert();
  const [employees, setEmployees] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [designations, setDesignations] = useState([]);
  const [page, setPage] = useState({ count: 0, next: null, previous: null, hasNext: false, hasPrevious: false });
  const [totalEmployees, setTotalEmployees] = useState(0);
  const [filters, setFilters] = useState({ search: "", department: "", designation: "", page_size: PAGE_SIZE });
  const queryParams = useMemo(() => employeeQueryParams(filters), [filters]);

  const load = (url = "/admin/employees/", params = queryParams) => api.get(url, { params }).then((res) => {
    setEmployees(getList(res));
    setPage(getPageInfo(res));
  });
  const loadTotalEmployees = () => api.get("/admin/employees/", { params: { page_size: 1 } })
    .then((res) => setTotalEmployees(getPageInfo(res).count))
    .catch(() => {});
  useEffect(() => {
    loadTotalEmployees();
    Promise.all([
      api.get("/admin/employees/departments/", { params: { active: "true" } }),
      api.get("/admin/employees/designations/", { params: { active: "true" } }),
    ]).then(([departmentRes, designationRes]) => {
      setDepartments(getList(departmentRes));
      setDesignations(getList(designationRes));
    }).catch(() => {});
  }, []);
  useEffect(() => {
    const timer = window.setTimeout(() => load("/admin/employees/", queryParams), 350);
    return () => window.clearTimeout(timer);
  }, [queryParams]);

  const selectedDepartment = departments.find((department) => department.name === filters.department);
  const designationOptions = selectedDepartment
    ? designations.filter((designation) => designation.department === selectedDepartment.id)
    : designations;

  async function deleteEmployee(employee) {
    const confirmed = await alert.confirm("Delete employee permanently?", `${employee.full_name} and related employee data will be permanently deleted.`, "Delete");
    if (!confirmed) return;
    try {
      await api.delete(`/admin/employees/${employee.id}/`);
      await alert.success("Employee deleted", "The employee and related data were permanently removed.");
      load("/admin/employees/", queryParams);
      loadTotalEmployees();
    } catch (err) {
      alert.error("Delete failed", err.message || "Could not delete employee.");
    }
  }

  return (
    <>
      <PageHeader
        eyebrow="People"
        title="Employees"
        description="Search, filter, and manage employees with C-Code based access."
        actions={(
          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex min-h-11 items-center gap-2 rounded-md border border-line bg-white px-3 text-sm font-black text-ink shadow-sm">
              <UsersRound size={16} className="text-brand" />
              <span>Total Employees</span>
              <b className="rounded-full bg-emerald-50 px-2 py-1 text-brand">{totalEmployees}</b>
            </div>
            <Link className="btn-primary" to="/admin/employees/create"><Plus size={16} /> Create Employee</Link>
          </div>
        )}
      />
      <div className="panel mb-4 grid gap-3 p-4 md:grid-cols-[1fr_200px_220px_auto]">
        <input className="field" placeholder="Search name, email, C-Code" value={filters.search} onChange={(e) => setFilters({ ...filters, search: e.target.value })} />
        <select className="field" value={filters.department} onChange={(e) => setFilters({ ...filters, department: e.target.value, designation: "" })}>
          <option value="">All departments</option>
          {departments.map((department) => <option key={department.id} value={department.name}>{department.name}</option>)}
        </select>
        <select className="field" value={filters.designation} onChange={(e) => setFilters({ ...filters, designation: e.target.value })}>
          <option value="">All designations</option>
          {designationOptions.map((designation) => <option key={designation.id} value={designation.name}>{designation.name}</option>)}
        </select>
        <button className="btn-secondary" onClick={() => setFilters({ search: "", department: "", designation: "", page_size: PAGE_SIZE })}><SlidersHorizontal size={16} /> Reset</button>
      </div>
      <div className="panel overflow-hidden">
        {employees.length ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="table-head">
                <tr><th className="p-3">C-Code</th><th>Photo</th><th>Name</th><th>Email</th><th>Department</th><th>Designation</th><th>Status</th><th>Actions</th></tr>
              </thead>
              <tbody>
                {employees.map((e) => (
                  <tr key={e.id} className="table-row align-middle">
                    <td className="p-4"><Link className="font-semibold text-brand" to={`/admin/employees/${e.id}`}>{e.c_code}</Link></td>
                    <td className="p-4"><EmployeePhoto employee={e} /></td>
                    <td className="p-4 font-medium">{e.full_name}</td><td className="p-4">{e.email}</td><td className="p-4">{e.department}</td><td className="p-4">{e.designation}</td><td className="p-4"><StatusBadge value={e.is_active ? "ACTIVE" : "INACTIVE"} /></td><td className="p-4"><div className="flex gap-2"><Link className="btn-secondary" to={`/admin/employees/${e.id}/edit`} title="Edit employee"><Edit size={15} /></Link><button className="btn-danger" onClick={() => deleteEmployee(e)} disabled={!e.is_active} title="Delete employee permanently"><Trash2 size={15} /></button></div></td>
                  </tr>
                ))}
              </tbody>
            </table>
            <PaginationControls page={page} onPrevious={() => load(page.previous, {})} onNext={() => load(page.next, {})} onPageChange={(nextPage) => load(getPageUrl(page, nextPage), {})} />
          </div>
        ) : (
          <EmptyState title="No employees found" message="Create the first employee or clear your filters." action={<Link className="btn-primary" to="/admin/employees/create">Create Employee</Link>} />
        )}
      </div>
    </>
  );
}

function EmployeePhoto({ employee }) {
  const initials = String(employee?.full_name || employee?.email || "")
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join("");

  if (employee?.profile_picture_url) {
    return <img className="h-12 w-12 rounded-md object-cover shadow-sm ring-1 ring-line" src={employee.profile_picture_url} alt={employee.full_name || "Employee"} />;
  }

  return (
    <div className="grid h-12 w-12 place-items-center rounded-md bg-emerald-50 text-sm font-black text-brand ring-1 ring-emerald-100">
      {initials || <UserRound size={18} />}
    </div>
  );
}
