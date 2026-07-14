import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Activity, Edit, ShieldAlert, Target, UsersRound } from "lucide-react";
import api from "../../api/client.js";
import DataState from "../../components/DataState.jsx";
import DonutChart from "../../components/DonutChart.jsx";
import PageHeader from "../../components/PageHeader.jsx";
import ProjectIcon from "../../components/ProjectIcon.jsx";
import SimpleBarChart from "../../components/SimpleBarChart.jsx";
import StatCard from "../../components/StatCard.jsx";
import StatusBadge from "../../components/StatusBadge.jsx";

export default function ProjectDetail() {
  const { id } = useParams();
  const [data, setData] = useState({ project: {}, summary: {}, by_status: [], by_priority: [], team_workload: [] });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    api.get(`/admin/projects/${id}/performance/`)
      .then((res) => setData(res.data))
      .catch((err) => setError(err.message || "Could not load project."))
      .finally(() => setLoading(false));
  }, [id]);

  const project = data.project || {};
  return (
    <DataState loading={loading} error={error}>
      <PageHeader
        eyebrow={project.code}
        title={<span className="inline-flex items-center gap-3"><ProjectIcon project={project} size="sm" /> {project.name}</span>}
        description={project.description || "Project performance, team workload, and task delivery summary."}
        actions={<Link className="btn-primary" to={`/admin/projects/${id}/edit`}><Edit size={16} /> Edit Project</Link>}
      />
      <div className="mb-4 flex flex-wrap gap-2"><StatusBadge value={project.status} /><StatusBadge value={project.priority} /></div>
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-5">
        <StatCard label="Performance Score" value={`${data.summary?.performance_score || 0}%`} icon={Activity} hint={data.summary?.health_label || "No score"} />
        <StatCard label="Completion Rate" value={`${data.summary?.completion_rate || 0}%`} icon={Target} />
        <StatCard label="Total Tasks" value={data.summary?.total_tasks} icon={Target} tone="slate" />
        <StatCard label="Reopened Tasks" value={data.summary?.blocked_tasks} icon={ShieldAlert} tone="accent" />
        <StatCard label="Members" value={data.summary?.members_count} icon={UsersRound} />
      </div>
      <div className="mt-5 grid gap-4 xl:grid-cols-2">
        <div className="panel p-5"><DonutChart title="Task status" data={data.by_status || []} labelKey="status" /></div>
        <div className="panel p-5"><DonutChart title="Priority split" data={data.by_priority || []} labelKey="priority" /></div>
        <div className="panel p-5 xl:col-span-2"><SimpleBarChart title="Team workload" data={data.team_workload || []} labelKey={(item) => `${item.team__name || "Unassigned"} (${item.team__team_type || "No team"})`} valueKey="total" /></div>
      </div>
    </DataState>
  );
}
