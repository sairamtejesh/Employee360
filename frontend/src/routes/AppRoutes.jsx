import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import AppLayout from "../layouts/AppLayout.jsx";
import { getUser, isAuthenticated } from "../utils/auth.js";
import ProtectedRoute from "./ProtectedRoute.jsx";
import { EMPLOYEE_COPILOT_ENABLED } from "../config/features.js";

const LoginChoice = lazy(() => import("../pages/LoginChoice.jsx"));
const ForgotPassword = lazy(() => import("../pages/auth/ForgotPassword.jsx"));
const ResetPassword = lazy(() => import("../pages/auth/ResetPassword.jsx"));
const ChangeRequiredPassword = lazy(() => import("../pages/auth/ChangeRequiredPassword.jsx"));
const SuperAdminDashboard = lazy(() => import("../pages/super-admin/SuperAdminDashboard.jsx"));
const SuperAdminLogin = lazy(() => import("../pages/super-admin/SuperAdminLogin.jsx"));
const SuperAdminOrganizations = lazy(() => import("../pages/super-admin/SuperAdminOrganizations.jsx"));
const AssetSummary = lazy(() => import("../pages/super-admin/AssetSummary.jsx"));
const AdminDashboard = lazy(() => import("../pages/admin/AdminDashboard.jsx"));
const AdminLogin = lazy(() => import("../pages/admin/AdminLogin.jsx"));
const AdminNotifications = lazy(() => import("../pages/admin/AdminNotifications.jsx"));
const AssetsList = lazy(() => import("../pages/admin/assets/AssetsList.jsx"));
const AdminWorkUpdates = lazy(() => import("../pages/admin/AdminWorkUpdates.jsx"));
const AdminCafeteria = lazy(() => import("../pages/admin/AdminCafeteria.jsx"));
const AttendanceManagement = lazy(() => import("../pages/admin/AttendanceManagement.jsx"));
const EmployeeAnalytics = lazy(() => import("../pages/admin/EmployeeAnalytics.jsx"));
const EmployeeForm = lazy(() => import("../pages/admin/EmployeeForm.jsx"));
const Employees = lazy(() => import("../pages/admin/Employees.jsx"));
const Policies = lazy(() => import("../pages/admin/Policies.jsx"));
const LeaveRequests = lazy(() => import("../pages/admin/LeaveRequests.jsx"));
const Payroll = lazy(() => import("../pages/admin/Payroll.jsx"));
const OfficeLocationDetail = lazy(() => import("../pages/admin/OfficeLocationDetail.jsx"));
const Holidays = lazy(() => import("../pages/admin/Holidays.jsx"));
const ProjectDetail = lazy(() => import("../pages/admin/ProjectDetail.jsx"));
const ProjectForm = lazy(() => import("../pages/admin/ProjectForm.jsx"));
const Projects = lazy(() => import("../pages/admin/Projects.jsx"));
const Reports = lazy(() => import("../pages/admin/Reports.jsx"));
const Settings = lazy(() => import("../pages/admin/Settings.jsx"));
const CafeteriaSettings = lazy(() => import("../pages/admin/CafeteriaSettings.jsx"));
const GlobalSettings = lazy(() => import("../pages/admin/GlobalSettings.jsx"));
const SubAdmins = lazy(() => import("../pages/admin/SubAdmins.jsx"));
const TaskForm = lazy(() => import("../pages/admin/TaskForm.jsx"));
const Tasks = lazy(() => import("../pages/admin/Tasks.jsx"));
const Teams = lazy(() => import("../pages/admin/Teams.jsx"));
const TeamChat = lazy(() => import("../pages/TeamChat.jsx"));
const EmployeeDashboard = lazy(() => import("../pages/employee/EmployeeDashboard.jsx"));
const EmployeeCopilot = lazy(() => import("../pages/employee/EmployeeCopilot.jsx"));
const EmployeeLeaveRequests = lazy(() => import("../pages/employee/EmployeeLeaveRequests.jsx"));
const EmployeePayslips = lazy(() => import("../pages/employee/EmployeePayslips.jsx"));
const HolidayCalendar = lazy(() => import("../pages/employee/HolidayCalendar.jsx"));
const EmployeeLogin = lazy(() => import("../pages/employee/EmployeeLogin.jsx"));
const EmployeeProjects = lazy(() => import("../pages/employee/EmployeeProjects.jsx"));
const EmployeeTasks = lazy(() => import("../pages/employee/EmployeeTasks.jsx"));
const EmployeeWorkUpdates = lazy(() => import("../pages/employee/EmployeeWorkUpdates.jsx"));
const EmployeeAttendance = lazy(() => import("../pages/employee/EmployeeAttendance.jsx"));
const EmployeeCafeteria = lazy(() => import("../pages/employee/EmployeeCafeteria.jsx"));
const EmployeePolicies = lazy(() => import("../pages/employee/EmployeePolicies.jsx"));
const Notifications = lazy(() => import("../pages/employee/Notifications.jsx"));
const Profile = lazy(() => import("../pages/employee/Profile.jsx"));
const MyAssets = lazy(() => import("../pages/employee/MyAssets.jsx"));
const VerifyOtp = lazy(() => import("../pages/employee/VerifyOtp.jsx"));
const WorkUpdateForm = lazy(() => import("../pages/employee/WorkUpdateForm.jsx"));

const fallback = <div className="panel m-4 p-6 text-sm font-semibold text-slate-600">Loading workspace...</div>;
const withSuspense = (page) => <Suspense fallback={fallback}>{page}</Suspense>;
const admin = (page, screen) => <ProtectedRoute role={["ADMIN", "ORG_ADMIN", "SUB_ADMIN"]} screen={screen}><AppLayout role="ADMIN">{withSuspense(page)}</AppLayout></ProtectedRoute>;
const employee = (page, screen) => <ProtectedRoute role="EMPLOYEE" screen={screen}><AppLayout role="EMPLOYEE">{withSuspense(page)}</AppLayout></ProtectedRoute>;
const superAdmin = (page) => <ProtectedRoute role="SUPER_ADMIN"><AppLayout role="SUPER_ADMIN">{withSuspense(page)}</AppLayout></ProtectedRoute>;

export default function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={withSuspense(<LoginChoice />)} />
      <Route path="/app" element={<StartRedirect />} />
      <Route path="/admin/login" element={withSuspense(<AdminLogin />)} />
      <Route path="/super-admin/login" element={withSuspense(<SuperAdminLogin />)} />
      <Route path="/password/forgot" element={withSuspense(<ForgotPassword />)} />
      <Route path="/password/reset" element={withSuspense(<ResetPassword />)} />
      <Route path="/password/change-required" element={withSuspense(<ChangeRequiredPassword />)} />
      <Route path="/super-admin/dashboard" element={superAdmin(<SuperAdminDashboard />)} />
      <Route path="/super-admin/organizations" element={superAdmin(<SuperAdminOrganizations />)} />
      <Route path="/super-admin/assets" element={superAdmin(<AssetSummary />)} />
      <Route path="/employee/login" element={withSuspense(<EmployeeLogin />)} />
      <Route path="/employee/verify-otp" element={withSuspense(<VerifyOtp />)} />
      <Route path="/admin/dashboard" element={admin(<AdminDashboard />, "dashboard")} />
      <Route path="/admin/projects" element={admin(<Projects />, "projects")} />
      <Route path="/admin/projects/create" element={admin(<ProjectForm />, "projects")} />
      <Route path="/admin/projects/:id" element={admin(<ProjectDetail />, "projects")} />
      <Route path="/admin/projects/:id/edit" element={admin(<ProjectForm />, "projects")} />
      <Route path="/admin/teams" element={admin(<Teams />, "teams")} />
      <Route path="/admin/employees" element={admin(<Employees />, "employees")} />
      <Route path="/admin/employees/create" element={admin(<EmployeeForm />, "employees")} />
      <Route path="/admin/employees/:id" element={admin(<EmployeeAnalytics />, "employees")} />
      <Route path="/admin/employees/:id/edit" element={admin(<EmployeeForm />, "employees")} />
      <Route path="/admin/tasks" element={admin(<Tasks />, "tasks")} />
      <Route path="/admin/tasks/backlog" element={admin(<Tasks />, "tasks")} />
      <Route path="/admin/tasks/create" element={admin(<TaskForm />, "tasks")} />
      <Route path="/admin/tasks/backlog/create" element={admin(<TaskForm />, "tasks")} />
      <Route path="/admin/tasks/:id/edit" element={admin(<TaskForm />, "tasks")} />
      <Route path="/admin/work-updates" element={admin(<AdminWorkUpdates />, "work_updates")} />
      <Route path="/admin/cafeteria" element={admin(<AdminCafeteria />, "cafeteria")} />
      <Route path="/admin/attendance" element={admin(<AttendanceManagement />, "attendance")} />
      <Route path="/admin/attendance/locations/:id" element={admin(<OfficeLocationDetail />, "attendance")} />
      <Route path="/admin/policies" element={admin(<Policies />, "policies")} />
      <Route path="/admin/leave-requests" element={admin(<LeaveRequests />, "leave_requests")} />
      <Route path="/admin/payroll" element={admin(<Payroll />, "payroll")} />
      <Route path="/admin/holidays" element={admin(<Holidays />, "holidays")} />
      <Route path="/admin/reports" element={admin(<Reports />, "reports")} />
      <Route path="/admin/settings" element={<Navigate to="/admin/settings/email" replace />} />
      <Route path="/admin/settings/email" element={admin(<Settings />, "email_settings")} />
      <Route path="/admin/settings/cafeteria" element={admin(<CafeteriaSettings />, "cafeteria_settings")} />
      <Route path="/admin/settings/global" element={admin(<GlobalSettings />, "global_settings")} />
      <Route path="/admin/assets" element={admin(<AssetsList />, "assets")} />
      <Route path="/admin/sub-admins" element={admin(<SubAdmins />, "sub_admins")} />
      <Route path="/admin/notifications" element={admin(<AdminNotifications />)} />
      <Route path="/admin/chat" element={admin(<TeamChat />)} />
      <Route path="/employee/dashboard" element={employee(<EmployeeDashboard />, "dashboard")} />
      <Route path="/employee/chat" element={employee(<TeamChat />)} />
      {EMPLOYEE_COPILOT_ENABLED && <Route path="/employee/copilot" element={employee(<EmployeeCopilot />, "copilot")} />}
      <Route path="/employee/projects" element={employee(<EmployeeProjects />, "projects")} />
      <Route path="/employee/tasks" element={employee(<EmployeeTasks />, "tasks")} />
      <Route path="/employee/tasks/create" element={employee(<TaskForm />, "tasks")} />
      <Route path="/employee/tasks/created/:id/edit" element={employee(<TaskForm />, "tasks")} />
      <Route path="/employee/work-updates" element={employee(<EmployeeWorkUpdates />, "work_updates")} />
      <Route path="/employee/attendance" element={employee(<EmployeeAttendance />, "attendance")} />
        <Route path="/employee/policies" element={employee(<EmployeePolicies />, "policies")} />
      <Route path="/employee/cafeteria" element={employee(<EmployeeCafeteria />, "cafeteria")} />
      <Route path="/employee/work-updates/create" element={employee(<WorkUpdateForm />, "work_updates")} />
      <Route path="/employee/leave-requests" element={employee(<EmployeeLeaveRequests />, "leave_requests")} />
      <Route path="/employee/payslips" element={employee(<EmployeePayslips />, "payslips")} />
      <Route path="/employee/assets" element={employee(<MyAssets />, "assets")} />
      <Route path="/employee/holidays" element={employee(<HolidayCalendar />, "holidays")} />
      <Route path="/employee/notifications" element={employee(<Notifications />, "notifications")} />
      <Route path="/employee/profile" element={employee(<Profile />, "profile")} />
      <Route path="*" element={<StartRedirect />} />
    </Routes>
  );
}

function StartRedirect() {
  const user = getUser();
  if (isAuthenticated()) {
    const adminTargets = {
      dashboard: "/admin/dashboard",
      projects: "/admin/projects",
      teams: "/admin/teams",
      employees: "/admin/employees",
      tasks: "/admin/tasks",
      work_updates: "/admin/work-updates",
      cafeteria: "/admin/cafeteria",
      attendance: "/admin/attendance",
      policies: "/admin/policies",
      leave_requests: "/admin/leave-requests",
      payroll: "/admin/payroll",
      holidays: "/admin/holidays",
      reports: "/admin/reports",
      settings: "/admin/settings/email",
      email_settings: "/admin/settings/email",
      cafeteria_settings: "/admin/settings/cafeteria",
      global_settings: "/admin/settings/global",
      assets: "/admin/assets",
      asset_management: "/admin/assets",
      company_assets: "/admin/assets",
      sub_admins: "/admin/sub-admins",
      chat: "/admin/chat",
    };
    const employeeTargets = {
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
      chat: "/employee/chat",
      profile: "/employee/profile",
    };
    const target = user?.role === "SUPER_ADMIN"
      ? "/super-admin/dashboard"
      : ["ADMIN", "ORG_ADMIN", "SUB_ADMIN"].includes(user?.role)
        ? (user?.role === "SUB_ADMIN" ? adminTargets[user?.permitted_screens?.[0]] || "/admin/dashboard" : "/admin/dashboard")
        : employeeTargets[user?.permitted_screens?.[0]] || "/employee/dashboard";
    return <Navigate to={target} replace />;
  }
  return <Navigate to="/admin/login" replace />;
}
