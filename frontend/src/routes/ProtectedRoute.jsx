import { Navigate } from "react-router-dom";
import { getUser, isAuthenticated } from "../utils/auth.js";
import { EMPLOYEE_COPILOT_ENABLED } from "../config/features.js";

export default function ProtectedRoute({ role, screen, children }) {
  const user = getUser();
  const roles = Array.isArray(role) ? role : [role];
  if (!isAuthenticated()) {
    const loginPath = roles.includes("SUPER_ADMIN") ? "/super-admin/login" : roles.includes("ADMIN") ? "/admin/login" : "/employee/login";
    return <Navigate to={loginPath} replace />;
  }
  if (!roles.includes(user?.role)) {
    const target = user?.role === "SUPER_ADMIN" ? "/super-admin/dashboard" : ["ADMIN", "ORG_ADMIN", "SUB_ADMIN"].includes(user?.role) ? "/admin/dashboard" : "/employee/dashboard";
    return <Navigate to={target} replace />;
  }
  if (user?.must_reset_password) {
    return <Navigate to="/password/change-required" replace />;
  }
  if (user?.role === "SUB_ADMIN" && screen && !user?.permitted_screens?.includes(screen)) {
    const fallback = user?.permitted_screens?.[0] || "dashboard";
    const targets = {
      dashboard: "/admin/dashboard",
      projects: "/admin/projects",
      teams: "/admin/teams",
      employees: "/admin/employees",
      tasks: "/admin/tasks",
      work_updates: "/admin/work-updates",
      attendance: "/admin/attendance",
      policies: "/admin/policies",
      leave_requests: "/admin/leave-requests",
      payroll: "/admin/payroll",
      holidays: "/admin/holidays",
      assets: "/admin/assets",
      asset_management: "/admin/assets",
      company_assets: "/admin/assets",
      cafeteria: "/admin/cafeteria",
      reports: "/admin/reports",
      email_settings: "/admin/settings/email",
      cafeteria_settings: "/admin/settings/cafeteria",
      sub_admins: "/admin/sub-admins",
    };
    const target = targets[fallback] || "/admin/dashboard";
    return <Navigate to={target} replace />;
  }
  if (user?.role === "EMPLOYEE" && screen && user?.permitted_screens?.length && !user.permitted_screens.includes(screen)) {
    const fallback = user.permitted_screens[0] || "dashboard";
    const targets = {
      dashboard: "/employee/dashboard",
      ...(EMPLOYEE_COPILOT_ENABLED ? { copilot: "/employee/copilot" } : {}),
      projects: "/employee/projects",
      tasks: "/employee/tasks",
      work_updates: "/employee/work-updates",
      attendance: "/employee/attendance",
      policies: "/employee/policies",
      cafeteria: "/employee/cafeteria",
      leave_requests: "/employee/leave-requests",
      payslips: "/employee/payslips",
      assets: "/employee/assets",
      holidays: "/employee/holidays",
      notifications: "/employee/notifications",
      profile: "/employee/profile",
    };
    return <Navigate to={targets[fallback] || "/employee/dashboard"} replace />;
  }
  return children;
}
