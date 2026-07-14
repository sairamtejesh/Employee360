import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Edit, Eye, Plus, Search, SlidersHorizontal, Trash2 } from "lucide-react";
import api from "../../api/client.js";
import { getList, getPageInfo, getPageUrl } from "../../api/response.js";
import EmptyState from "../../components/EmptyState.jsx";
import PageHeader from "../../components/PageHeader.jsx";
import PaginationControls from "../../components/PaginationControls.jsx";
import ProjectIcon from "../../components/ProjectIcon.jsx";
import StatusBadge from "../../components/StatusBadge.jsx";
import { useSweetAlert } from "../../components/SweetAlertProvider.jsx";

export default function Projects() {
  const alert = useSweetAlert();
  const [projects, setProjects] = useState([]);
  const [page, setPage] = useState({ count: 0, next: null, previous: null, hasNext: false, hasPrevious: false });
  const [filters, setFilters] = useState({ search: "", status: "", priority: "" });

  const load = (url = "/admin/projects/", params = filters) => api.get(url, { params }).then((res) => {
    setProjects(getList(res));
    setPage(getPageInfo(res));
  });
  useEffect(() => { load(); }, []);

  async function cancelProject(project) {
    const confirmed = await alert.confirm("Cancel project?", `"${project.name}" will be marked as cancelled.`, "Cancel Project");
    if (!confirmed) return;
    try {
      await api.delete(`/admin/projects/${project.id}/`);
      await alert.success("Project cancelled", "The project status was updated.");
      load();
    } catch (err) {
      alert.error("Cancel failed", err.message || "Could not cancel the project.");
    }
  }

  return (
    <>
      <PageHeader
        eyebrow="Software delivery"
        title="Projects"
        description="Create software projects, track ownership, status, teams, task volume, and delivery progress."
        actions={<Link className="btn-primary" to="/admin/projects/create"><Plus size={16} /> Create Project</Link>}
      />
      <div className="panel mb-4 grid gap-3 p-4 md:grid-cols-4">
        <input className="field md:col-span-2" placeholder="Search project, code, client" value={filters.search} onChange={(e) => setFilters({ ...filters, search: e.target.value })} />
        <select className="field" value={filters.status} onChange={(e) => setFilters({ ...filters, status: e.target.value })}>
          <option value="">All statuses</option><option>PLANNING</option><option>ACTIVE</option><option>ON_HOLD</option><option>COMPLETED</option><option>CANCELLED</option>
        </select>
        <select className="field" value={filters.priority} onChange={(e) => setFilters({ ...filters, priority: e.target.value })}>
          <option value="">All priorities</option><option>LOW</option><option>MEDIUM</option><option>HIGH</option><option>URGENT</option>
        </select>
        <div className="flex gap-2 md:col-span-4">
          <button className="btn-secondary" onClick={load}><Search size={16} /> Apply</button>
          <button className="btn-secondary" onClick={() => { const next = { search: "", status: "", priority: "" }; setFilters(next); load("/admin/projects/", next); }}><SlidersHorizontal size={16} /> Reset</button>
        </div>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        {projects.map((project) => {
          const completion = project.tasks_count ? Math.round((project.completed_tasks / project.tasks_count) * 100) : 0;
          return (
            <div key={project.id} className="panel p-5 transition hover:-translate-y-0.5 hover:shadow-md">
              <div className="flex items-start justify-between gap-3">
                <div className="flex min-w-0 items-start gap-3">
                  <ProjectIcon project={project} />
                  <div className="min-w-0">
                    <div className="text-xs font-bold uppercase text-brand">{project.code}</div>
                    <h2 className="mt-1 truncate text-lg font-bold">{project.name}</h2>
                    <p className="mt-1 truncate text-sm text-slate-500">{project.client_name || "Internal project"}</p>
                  </div>
                </div>
                <div className="flex flex-wrap justify-end gap-2"><StatusBadge value={project.status} /><StatusBadge value={project.priority} /></div>
              </div>
              <p className="mt-4 line-clamp-2 text-sm leading-6 text-slate-600">{project.description || "No description added."}</p>
              <div className="mt-4 grid grid-cols-3 gap-3 text-sm">
                <div className="rounded-md bg-slate-50 p-3"><div className="text-slate-500">Teams</div><div className="text-lg font-bold">{project.teams_count}</div></div>
                <div className="rounded-md bg-slate-50 p-3"><div className="text-slate-500">Tasks</div><div className="text-lg font-bold">{project.tasks_count}</div></div>
                <div className="rounded-md bg-slate-50 p-3"><div className="text-slate-500">Done</div><div className="text-lg font-bold">{completion}%</div></div>
              </div>
              <div className="mt-4 h-2 rounded-full bg-slate-100"><div className="h-full rounded-full bg-brand" style={{ width: `${completion}%` }} /></div>
              <div className="mt-4 flex flex-wrap gap-2">
                <Link className="btn-secondary" to={`/admin/projects/${project.id}`}><Eye size={15} /> View</Link>
                <Link className="btn-secondary" to={`/admin/projects/${project.id}/edit`}><Edit size={15} /> Edit</Link>
                <button className="btn-danger" onClick={() => cancelProject(project)} disabled={project.status === "CANCELLED"}><Trash2 size={15} /> Cancel</button>
              </div>
            </div>
          );
        })}
      </div>
      <PaginationControls page={page} onPrevious={() => load(page.previous, {})} onNext={() => load(page.next, {})} onPageChange={(nextPage) => load(getPageUrl(page, nextPage), {})} className="mt-4 rounded-lg border border-line" />
      {!projects.length && <EmptyState title="No projects found" message="Create your first software project to start planning teams and tasks." action={<Link className="btn-primary" to="/admin/projects/create">Create Project</Link>} />}
    </>
  );
}
