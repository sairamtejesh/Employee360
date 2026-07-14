import { useEffect, useState } from "react";
import api from "../../api/client.js";
import { getList, getPageInfo, getPageUrl } from "../../api/response.js";
import EmptyState from "../../components/EmptyState.jsx";
import PageHeader from "../../components/PageHeader.jsx";
import PaginationControls from "../../components/PaginationControls.jsx";
import ProjectIcon from "../../components/ProjectIcon.jsx";
import StatusBadge from "../../components/StatusBadge.jsx";

export default function EmployeeProjects() {
  const [projects, setProjects] = useState([]);
  const [page, setPage] = useState({ count: 0, next: null, previous: null, hasNext: false, hasPrevious: false });
  const load = (url = "/employee/projects/") => api.get(url).then((res) => {
    setProjects(getList(res));
    setPage(getPageInfo(res));
  });
  useEffect(() => { load(); }, []);

  return (
    <>
      <PageHeader
        eyebrow="Assigned projects"
        title="My Projects"
        description="Projects appear here when admin adds you to a project team."
      />
      <div className="grid gap-4 lg:grid-cols-2">
        {projects.map((project) => {
          const completion = project.tasks_count ? Math.round((project.completed_tasks / project.tasks_count) * 100) : 0;
          return (
            <div key={project.id} className="panel p-5">
              <div className="flex items-start justify-between gap-3">
                <div className="flex min-w-0 items-start gap-3">
                  <ProjectIcon project={project} />
                  <div className="min-w-0">
                    <div className="text-xs font-bold uppercase text-brand">{project.code}</div>
                    <h2 className="mt-1 truncate text-lg font-bold">{project.name}</h2>
                    <p className="mt-1 truncate text-sm text-slate-500">{project.client_name || "Internal project"}</p>
                  </div>
                </div>
                <StatusBadge value={project.status} />
              </div>
              <p className="mt-3 text-sm leading-6 text-slate-600">{project.description || "No project description."}</p>
              <div className="mt-4 h-2 rounded-full bg-slate-100"><div className="h-full rounded-full bg-brand" style={{ width: `${completion}%` }} /></div>
              <div className="mt-2 text-xs font-semibold text-slate-500">{completion}% task completion</div>
            </div>
          );
        })}
      </div>
      <PaginationControls page={page} onPrevious={() => load(page.previous)} onNext={() => load(page.next)} onPageChange={(nextPage) => load(getPageUrl(page, nextPage))} className="mt-4 rounded-lg border border-line" />
      {!projects.length && <EmptyState title="No assigned projects" message="Ask your admin to add you to a project team." />}
    </>
  );
}
