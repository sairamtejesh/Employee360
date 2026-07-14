import { useEffect, useMemo, useState } from "react";
import { Edit, Plus, Save, Trash2, UserPlus, X } from "lucide-react";
import api from "../../api/client.js";
import { getList, getPageInfo, getPageUrl } from "../../api/response.js";
import EmptyState from "../../components/EmptyState.jsx";
import PageHeader from "../../components/PageHeader.jsx";
import PaginationControls from "../../components/PaginationControls.jsx";
import StatusBadge from "../../components/StatusBadge.jsx";
import { useSweetAlert } from "../../components/SweetAlertProvider.jsx";

const teamEmpty = { project: "", name: "", team_type: "DEVELOPMENT", team_size: 1, lead: "", description: "" };
const memberEmpty = { team: "", employee: "", role_type: "DEVELOPER", allocation_percentage: 100 };

export default function Teams() {
  const alert = useSweetAlert();
  const [teams, setTeams] = useState([]);
  const [page, setPage] = useState({ count: 0, next: null, previous: null, hasNext: false, hasPrevious: false });
  const [projects, setProjects] = useState([]);
  const [employees, setEmployees] = useState([]);
  const [filters, setFilters] = useState({ project: "", team_type: "" });
  const [teamForm, setTeamForm] = useState(teamEmpty);
  const [memberForm, setMemberForm] = useState(memberEmpty);
  const [editingTeamId, setEditingTeamId] = useState(null);
  const [error, setError] = useState("");

  const filteredTeams = useMemo(() => teams, [teams]);
  const load = (url = "/admin/teams/", params = filters) => api.get(url, { params }).then((res) => {
    setTeams(getList(res));
    setPage(getPageInfo(res));
  });

  useEffect(() => {
    Promise.all([
      api.get("/admin/projects/", { params: { page_size: 200 } }),
      api.get("/admin/employees/", { params: { active: "true", page_size: 200 } }),
      api.get("/admin/teams/", { params: { page_size: 100 } })
    ]).then(([projectRes, employeeRes, teamRes]) => {
      setProjects(getList(projectRes));
      setEmployees(getList(employeeRes));
      setTeams(getList(teamRes));
      setPage(getPageInfo(teamRes));
    });
  }, []);

  async function saveTeam(e) {
    e.preventDefault();
    setError("");
    try {
      const payload = { ...teamForm, lead: teamForm.lead || null, team_size: Number(teamForm.team_size) };
      if (editingTeamId) await api.put(`/admin/teams/${editingTeamId}/`, payload);
      else await api.post("/admin/teams/", payload);
      setTeamForm(teamEmpty);
      setEditingTeamId(null);
      await alert.success(editingTeamId ? "Team updated" : "Team created", "Team details were saved successfully.");
      load();
    } catch (err) {
      const message = err.message || "Could not save team.";
      setError(message);
      alert.error("Team not saved", message);
    }
  }

  async function addMember(e) {
    e.preventDefault();
    setError("");
    try {
      await api.post("/admin/team-members/", { ...memberForm, allocation_percentage: Number(memberForm.allocation_percentage) });
      setMemberForm(memberEmpty);
      await alert.success("Member added", "The employee was added to the team.");
      load();
    } catch (err) {
      const message = err.message || "Could not add member.";
      setError(message);
      alert.error("Member not added", message);
    }
  }

  function editTeam(team) {
    setEditingTeamId(team.id);
    setTeamForm({
      project: team.project || "",
      name: team.name || "",
      team_type: team.team_type || "DEVELOPMENT",
      team_size: team.team_size || 1,
      lead: team.lead || "",
      description: team.description || "",
    });
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  async function deleteTeam(team) {
    const confirmed = await alert.confirm("Delete team?", `"${team.name}" and its memberships will be removed.`, "Delete Team");
    if (!confirmed) return;
    try {
      await api.delete(`/admin/teams/${team.id}/`);
      await alert.success("Team deleted", "The team was removed successfully.");
      load();
    } catch (err) {
      alert.error("Delete failed", err.message || "Could not delete team.");
    }
  }

  async function removeMember(member) {
    const name = member.employee_detail?.full_name || "This employee";
    const confirmed = await alert.confirm("Remove member?", `${name} will be removed from the team.`, "Remove Member");
    if (!confirmed) return;
    try {
      await api.delete(`/admin/team-members/${member.id}/`);
      await alert.success("Member removed", "The team member was removed successfully.");
      load();
    } catch (err) {
      alert.error("Remove failed", err.message || "Could not remove member.");
    }
  }

  return (
    <>
      <PageHeader
        eyebrow="Delivery organization"
        title="Teams"
        description="Create project teams for development, testing, DevOps, design, and analysis. Add members so task assignment and notifications follow the project structure."
      />

      <div className="grid gap-4 xl:grid-cols-2">
        <form onSubmit={saveTeam} className="panel p-5">
          <h2 className="mb-4 flex items-center gap-2 font-bold">
            {editingTeamId ? <Save size={18} /> : <Plus size={18} />}
            {editingTeamId ? "Edit Team" : "Create Team"}
          </h2>
          <div className="grid gap-3 md:grid-cols-2">
            <select className="field" value={teamForm.project} onChange={(e) => setTeamForm({ ...teamForm, project: e.target.value })} required>
              <option value="">Select project</option>
              {projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}
            </select>
            <input className="field" placeholder="Team name" value={teamForm.name} onChange={(e) => setTeamForm({ ...teamForm, name: e.target.value })} required />
            <select className="field" value={teamForm.team_type} onChange={(e) => setTeamForm({ ...teamForm, team_type: e.target.value })}>
              <option>DEVELOPMENT</option><option>TESTING</option><option>DEVOPS</option><option>DESIGN</option><option>BUSINESS_ANALYSIS</option><option>OTHER</option>
            </select>
            <input className="field" type="number" min="1" placeholder="Team size" value={teamForm.team_size} onChange={(e) => setTeamForm({ ...teamForm, team_size: e.target.value })} />
            <select className="field md:col-span-2" value={teamForm.lead} onChange={(e) => setTeamForm({ ...teamForm, lead: e.target.value })}>
              <option value="">No team lead</option>
              {employees.map((employee) => <option key={employee.id} value={employee.id}>{employee.full_name}</option>)}
            </select>
            <textarea className="field md:col-span-2" placeholder="Team purpose or scope" value={teamForm.description} onChange={(e) => setTeamForm({ ...teamForm, description: e.target.value })} />
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            <button className="btn-primary">{editingTeamId ? "Update Team" : "Create Team"}</button>
            {editingTeamId && (
              <button type="button" className="btn-secondary" onClick={() => { setEditingTeamId(null); setTeamForm(teamEmpty); }}>
                <X size={16} /> Cancel Edit
              </button>
            )}
          </div>
        </form>

        <form onSubmit={addMember} className="panel p-5">
          <h2 className="mb-4 flex items-center gap-2 font-bold"><UserPlus size={18} /> Add Member</h2>
          <div className="grid gap-3 md:grid-cols-2">
            <select className="field" value={memberForm.team} onChange={(e) => setMemberForm({ ...memberForm, team: e.target.value })} required>
              <option value="">Select team</option>
              {teams.map((team) => <option key={team.id} value={team.id}>{team.project_name} - {team.name}</option>)}
            </select>
            <select className="field" value={memberForm.employee} onChange={(e) => setMemberForm({ ...memberForm, employee: e.target.value })} required>
              <option value="">Select employee</option>
              {employees.map((employee) => <option key={employee.id} value={employee.id}>{employee.full_name}</option>)}
            </select>
            <select className="field" value={memberForm.role_type} onChange={(e) => setMemberForm({ ...memberForm, role_type: e.target.value })}>
              <option>DEVELOPER</option><option>TESTER</option><option>QA_LEAD</option><option>DEVOPS</option><option>DESIGNER</option><option>BUSINESS_ANALYST</option><option>TEAM_LEAD</option><option>OTHER</option>
            </select>
            <input className="field" type="number" min="1" max="100" value={memberForm.allocation_percentage} onChange={(e) => setMemberForm({ ...memberForm, allocation_percentage: e.target.value })} />
          </div>
          <button className="btn-primary mt-4">Add Member</button>
        </form>
      </div>

      {error && <div className="panel mt-4 border-accent/30 bg-red-50 p-4 text-sm text-accent">{error}</div>}

      <div className="panel my-5 grid gap-3 p-4 md:grid-cols-3">
        <select className="field" value={filters.project} onChange={(e) => setFilters({ ...filters, project: e.target.value })}>
          <option value="">All projects</option>
          {projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}
        </select>
        <select className="field" value={filters.team_type} onChange={(e) => setFilters({ ...filters, team_type: e.target.value })}>
          <option value="">All team types</option><option>DEVELOPMENT</option><option>TESTING</option><option>DEVOPS</option><option>DESIGN</option><option>BUSINESS_ANALYSIS</option><option>OTHER</option>
        </select>
        <button className="btn-secondary" onClick={load}>Apply Filters</button>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        {filteredTeams.map((team) => (
          <div key={team.id} className="panel p-5">
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="text-xs font-bold uppercase text-brand">{team.project_name}</div>
                <h2 className="mt-1 text-lg font-bold">{team.name}</h2>
                <p className="mt-1 text-sm text-slate-500">Lead: {team.lead_detail?.full_name || "Not assigned"}</p>
              </div>
              <StatusBadge value={team.team_type} />
            </div>
            <p className="mt-3 text-sm leading-6 text-slate-600">{team.description || "No team description."}</p>
            <div className="mt-4 text-sm font-semibold text-slate-600">{team.members_count || 0} / {team.team_size} members</div>
            <div className="mt-3 flex flex-wrap gap-2">
              {(team.memberships || []).map((member) => (
                <span key={member.id} className="inline-flex items-center gap-2 rounded-md bg-slate-100 px-2 py-1 text-xs font-semibold text-slate-700">
                  {member.employee_detail?.full_name} - {member.role_type.replaceAll("_", " ")}
                  <button type="button" className="text-accent hover:text-accent/80" onClick={() => removeMember(member)} title="Remove member">
                    <X size={13} />
                  </button>
                </span>
              ))}
            </div>
            <div className="mt-4 flex flex-wrap gap-2">
              <button className="btn-secondary" onClick={() => editTeam(team)}><Edit size={15} /> Edit</button>
              <button className="btn-danger" onClick={() => deleteTeam(team)}><Trash2 size={15} /> Delete</button>
            </div>
          </div>
        ))}
      </div>
      <PaginationControls page={page} onPrevious={() => load(page.previous, {})} onNext={() => load(page.next, {})} onPageChange={(nextPage) => load(getPageUrl(page, nextPage), {})} className="mt-4 rounded-lg border border-line" />
      {!teams.length && <EmptyState title="No teams created" message="Create development and testing teams after adding a project." />}
    </>
  );
}
