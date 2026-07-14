from unittest.mock import patch

from django.conf import settings
from django.contrib.sessions.models import Session
from django.core import mail
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import AdminActivityLog, AdminOTPVerification, GlobalSettings, LoginAuditLog, PasswordResetOTP, User
from accounts.security import ensure_builtin_myhub_admin, ensure_root_super_admin
from employees.models import Department, Designation, EmployeeProfile, OTPVerification
from organizations.models import Organization
from projects.models import Project, Team
from tasks.models import Task


class OrganizationScopedCreationTests(TestCase):
    def setUp(self):
        self.organization = Organization.objects.create(
            name="MyHub Technologies",
            email="company@example.com",
        )
        self.admin = User.objects.create_user(
            email="admin@example.com",
            full_name="Organization Admin",
            role=User.Role.ORG_ADMIN,
            organization=self.organization,
        )
        self.department = Department.objects.create(organization=self.organization, name="IT", team=EmployeeProfile.Team.IT)
        self.designation = Designation.objects.create(organization=self.organization, department=self.department, name="IT")
        self.client = APIClient()
        self.client.force_authenticate(self.admin)

    def test_created_admin_is_visible_to_its_organization(self):
        response = self.client.post(
            "/api/admin/sub-admins/",
            {
                "email": "subadmin@example.com",
                "full_name": "Sub Admin",
                "mobile": "",
                "role": User.Role.SUB_ADMIN,
                "permitted_screens": ["dashboard"],
                "is_active": True,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        created = User.objects.get(email="subadmin@example.com")
        self.assertEqual(created.organization, self.organization)

        response = self.client.get("/api/admin/sub-admins/")
        emails = [item["email"] for item in response.data["data"]["results"]]
        self.assertIn(created.email, emails)

    def test_leave_request_screen_can_be_assigned_to_sub_admin(self):
        response = self.client.post(
            "/api/admin/sub-admins/",
            {
                "email": "leave-admin@example.com",
                "full_name": "Leave Admin",
                "mobile": "",
                "role": User.Role.SUB_ADMIN,
                "permitted_screens": ["leave_requests"],
                "is_active": True,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        created = User.objects.get(email="leave-admin@example.com")
        self.assertEqual(created.permitted_screens, ["leave_requests"])

    def test_hrm_asset_cafeteria_and_attendance_access_can_be_assigned(self):
        response = self.client.post(
            "/api/admin/sub-admins/",
            {
                "email": "hrm-admin@example.com",
                "full_name": "HRM Admin",
                "mobile": "",
                "role": User.Role.SUB_ADMIN,
                "permitted_screens": ["attendance", "assets", "cafeteria"],
                "team_access": ["IT"],
                "is_active": True,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        created = User.objects.get(email="hrm-admin@example.com")
        self.assertEqual(created.permitted_screens, ["attendance", "assets", "cafeteria"])

        self.client.force_authenticate(created)
        self.assertEqual(self.client.get("/api/admin/attendance/dashboard/").status_code, 200)
        self.assertEqual(self.client.get("/api/admin/assets/summary/").status_code, 200)
        self.assertEqual(self.client.get("/api/admin/cafeteria/dashboard/").status_code, 200)

    def test_settings_submenus_can_be_assigned_to_sub_admin(self):
        response = self.client.post(
            "/api/admin/sub-admins/",
            {
                "email": "settings-admin@example.com",
                "full_name": "Settings Admin",
                "mobile": "",
                "role": User.Role.SUB_ADMIN,
                "permitted_screens": ["email_settings", "cafeteria_settings", "global_settings"],
                "team_access": ["IT"],
                "is_active": True,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        created = User.objects.get(email="settings-admin@example.com")
        self.assertEqual(created.permitted_screens, ["email_settings", "cafeteria_settings", "global_settings"])

        self.client.force_authenticate(created)
        self.assertEqual(self.client.get("/api/admin/report-summary-settings/").status_code, 200)
        self.assertEqual(self.client.get("/api/admin/cafeteria/settings/").status_code, 200)
        self.assertEqual(self.client.get("/api/admin/global-settings/").status_code, 200)
        self.assertEqual(self.client.get("/api/admin/reports/dashboard/").status_code, 403)

    def test_created_employee_is_visible_to_its_organization(self):
        response = self.client.post(
            "/api/admin/employees/",
            {
                "full_name": "New Employee",
                "email": "employee@example.com",
                "mobile": "",
                "c_code": "EMP001",
                "department": "IT",
                "designation": "IT",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        employee = EmployeeProfile.objects.get(c_code="EMP001")
        self.assertEqual(employee.user.organization, self.organization)

        response = self.client.get("/api/admin/employees/")
        emails = [item["email"] for item in response.data["data"]["results"]]
        self.assertIn(employee.user.email, emails)

    def test_delete_employee_permanently_removes_profile_user_and_related_tasks(self):
        employee_user = User.objects.create_user(
            email="delete-employee@example.com",
            full_name="Delete Employee",
            role=User.Role.EMPLOYEE,
            organization=self.organization,
        )
        employee = EmployeeProfile.objects.create(
            user=employee_user,
            c_code="EMP-DEL",
            department="IT",
            designation="IT",
        )
        task = Task.objects.create(
            employee=employee,
            title="Employee task",
            description="Delete with employee",
            assigned_by=self.admin,
        )

        response = self.client.delete(f"/api/admin/employees/{employee.id}/")

        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(id=employee_user.id).exists())
        self.assertFalse(EmployeeProfile.objects.filter(id=employee.id).exists())
        self.assertFalse(Task.objects.filter(id=task.id).exists())

    def test_delete_sub_admin_permanently_removes_assigned_tasks_and_user(self):
        employee_user = User.objects.create_user(
            email="task-owner@example.com",
            full_name="Task Owner",
            role=User.Role.EMPLOYEE,
            organization=self.organization,
        )
        employee = EmployeeProfile.objects.create(
            user=employee_user,
            c_code="EMP-SUBDEL",
            department="IT",
            designation="IT",
        )
        sub_admin = User.objects.create_user(
            email="delete-sub@example.com",
            full_name="Delete Sub",
            role=User.Role.SUB_ADMIN,
            organization=self.organization,
            permitted_screens=["tasks"],
        )
        task = Task.objects.create(
            employee=employee,
            title="Assigned by sub admin",
            description="Protected relation should not block delete",
            assigned_by=sub_admin,
        )

        response = self.client.delete(f"/api/admin/sub-admins/{sub_admin.id}/")

        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(id=sub_admin.id).exists())
        self.assertFalse(Task.objects.filter(id=task.id).exists())

    def test_task_sub_admin_can_fetch_task_creation_lookups(self):
        employee_user = User.objects.create_user(
            email="employee@example.com",
            full_name="Employee One",
            role=User.Role.EMPLOYEE,
            organization=self.organization,
        )
        employee = EmployeeProfile.objects.create(
            user=employee_user,
            c_code="EMP-TASK",
            department="Engineering",
            designation="Developer",
        )
        project = Project.objects.create(
            name="Task Project",
            code="TASK-PROJ",
            created_by=self.admin,
        )
        Team.objects.create(
            project=project,
            name="Backend",
            team_type=Team.TeamType.DEVELOPMENT,
            lead=employee,
            created_by=self.admin,
        )
        task_sub_admin = User.objects.create_user(
            email="task-subadmin@example.com",
            full_name="Task Sub Admin",
            role=User.Role.SUB_ADMIN,
            organization=self.organization,
            permitted_screens=["tasks"],
        )
        self.client.force_authenticate(task_sub_admin)

        self.assertEqual(self.client.get("/api/admin/employees/?active=true").status_code, 200)
        self.assertEqual(self.client.get("/api/admin/projects/").status_code, 200)
        self.assertEqual(self.client.get("/api/admin/teams/").status_code, 200)
        self.assertEqual(
            self.client.post(
                "/api/admin/employees/",
                {
                    "full_name": "Blocked Employee",
                    "email": "blocked@example.com",
                    "mobile": "",
                    "c_code": "EMP-BLOCKED",
                    "department": "IT",
                    "designation": "IT",
                },
                format="json",
            ).status_code,
            403,
        )


class SecurityAuthFlowTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        cache.clear()
        self.organization = Organization.objects.create(name="Secure Org", email="secure@example.com")
        self.admin = User.objects.create_user(email="secure-admin@example.com", full_name="Secure Admin", role=User.Role.ORG_ADMIN, organization=self.organization)

    def test_root_super_admin_is_protected(self):
        root, _ = ensure_root_super_admin()
        self.assertEqual(root.email, settings.ROOT_SUPER_ADMIN_EMAIL)
        self.assertEqual(root.role, User.Role.SUPER_ADMIN)
        root.is_active = False
        with self.assertRaises(ValidationError):
            root.save()

    def test_builtin_myhub_admin_is_repaired_and_protected(self):
        myhub = Organization.objects.create(name="MyHub", email="myhub@example.com")

        user, created = ensure_builtin_myhub_admin()

        self.assertTrue(created)
        self.assertEqual(user.email, settings.BUILTIN_MYHUB_ADMIN_EMAIL)
        self.assertEqual(user.organization, myhub)
        self.assertEqual(user.role, User.Role.ORG_ADMIN)
        self.assertTrue(user.is_active)
        self.assertTrue(user.is_staff)
        self.assertFalse(user.is_superuser)
        with self.assertRaises(ValidationError):
            user.delete()

    def test_super_admin_otp_only_allows_root_email(self):
        User.objects.create_user(email="other-super@example.com", full_name="Other", role=User.Role.SUPER_ADMIN, is_active=True)
        response = self.client.post("/api/auth/super-admin/request-otp/", {"email": "other-super@example.com"}, format="json")
        self.assertEqual(response.status_code, 403)

    def test_invalid_super_admin_otp_fails(self):
        ensure_root_super_admin()
        response = self.client.post("/api/auth/super-admin/verify-otp/", {"email": settings.ROOT_SUPER_ADMIN_EMAIL, "otp": "000000"}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_valid_super_admin_otp_returns_jwt(self):
        root, _ = ensure_root_super_admin()
        AdminOTPVerification.objects.create(user=root, email=root.email, otp="123456", expires_at=AdminOTPVerification.expiry_time())
        response = self.client.post("/api/auth/super-admin/verify-otp/", {"email": root.email, "otp": "123456"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertIn("access", response.data["data"])
        self.assertEqual(Session.objects.count(), 1)
        self.assertEqual(self.client.session["_auth_user_id"], str(root.id))
        self.assertTrue(LoginAuditLog.objects.filter(user=root, status=LoginAuditLog.Status.SUCCESS).exists())

    def test_admin_otp_request_updates_existing_record_after_use(self):
        with patch("accounts.views.generate_admin_otp", side_effect=["111111", "222222", "333333"]):
            response = self.client.post("/api/auth/admin/login/", {"email": self.admin.email}, format="json")
            self.assertEqual(response.status_code, 200)
            first_otp = AdminOTPVerification.objects.get(user=self.admin)

            cache.clear()
            response = self.client.post("/api/auth/admin/login/", {"email": self.admin.email}, format="json")
            self.assertEqual(response.status_code, 200)
            first_otp.refresh_from_db()

            response = self.client.post("/api/auth/admin/verify-otp/", {"email": self.admin.email, "otp": first_otp.otp}, format="json")
            self.assertEqual(response.status_code, 200)
            first_otp.refresh_from_db()
            self.assertTrue(first_otp.is_used)

            cache.clear()
            response = self.client.post("/api/auth/admin/login/", {"email": self.admin.email}, format="json")
            self.assertEqual(response.status_code, 200)
            first_otp.refresh_from_db()

        self.assertEqual(AdminOTPVerification.objects.filter(user=self.admin).count(), 1)
        self.assertEqual(first_otp.otp, "333333")
        self.assertFalse(first_otp.is_used)

    def test_global_settings_can_disable_real_login_otp(self):
        self.client.force_authenticate(self.admin)
        response = self.client.put("/api/admin/global-settings/", {"otp_login_enabled": False}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["data"]["otp_login_enabled"])
        self.assertFalse(GlobalSettings.get_solo().otp_login_enabled)

        self.client.force_authenticate(None)
        mail.outbox = []
        response = self.client.post("/api/auth/admin/login/", {"email": self.admin.email}, format="json")
        self.assertEqual(response.status_code, 200)
        otp = AdminOTPVerification.objects.get(user=self.admin)
        self.assertEqual(otp.otp, settings.DEFAULT_LOGIN_OTP)
        self.assertEqual(len(mail.outbox), 0)

    def test_employee_otp_request_updates_existing_record_after_use_and_login_creates_session(self):
        employee_user = User.objects.create_user(
            email="employee-auth@example.com",
            full_name="Employee Auth",
            role=User.Role.EMPLOYEE,
            organization=self.organization,
        )
        employee = EmployeeProfile.objects.create(
            user=employee_user,
            c_code="EMP-AUTH",
            department="IT",
            designation="IT",
        )

        with patch("employees.views.generate_employee_otp", side_effect=["111111", "222222", "333333"]):
            response = self.client.post("/api/auth/employee/request-otp/", {"c_code": employee.c_code}, format="json")
            self.assertEqual(response.status_code, 200)
            first_otp = OTPVerification.objects.get(employee=employee)

            cache.clear()
            response = self.client.post("/api/auth/employee/request-otp/", {"c_code": employee.c_code}, format="json")
            self.assertEqual(response.status_code, 200)
            first_otp.refresh_from_db()

            self.assertEqual(OTPVerification.objects.filter(employee=employee).count(), 1)
            self.assertEqual(first_otp.otp, "222222")
            self.assertFalse(first_otp.is_used)

            response = self.client.post("/api/auth/employee/verify-otp/", {"c_code": employee.c_code, "otp": first_otp.otp}, format="json")
            self.assertEqual(response.status_code, 200)
            self.assertIn("access", response.data["data"])
            self.assertEqual(Session.objects.count(), 1)
            self.assertEqual(self.client.session["_auth_user_id"], str(employee_user.id))
            first_otp.refresh_from_db()
            self.assertTrue(first_otp.is_used)

            cache.clear()
            response = self.client.post("/api/auth/employee/request-otp/", {"c_code": employee.c_code}, format="json")
            self.assertEqual(response.status_code, 200)
            first_otp.refresh_from_db()

        self.assertEqual(OTPVerification.objects.filter(employee=employee).count(), 1)
        self.assertEqual(first_otp.otp, "333333")
        self.assertFalse(first_otp.is_used)

    def test_employee_otp_uses_default_when_real_otp_is_disabled(self):
        GlobalSettings.objects.create(otp_login_enabled=False)
        employee_user = User.objects.create_user(
            email="employee-default-otp@example.com",
            full_name="Employee Default OTP",
            role=User.Role.EMPLOYEE,
            organization=self.organization,
        )
        employee = EmployeeProfile.objects.create(
            user=employee_user,
            c_code="EMP-DEFAULT",
            department="IT",
            designation="IT",
        )

        response = self.client.post("/api/auth/employee/request-otp/", {"c_code": employee.c_code}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(OTPVerification.objects.get(employee=employee).otp, settings.DEFAULT_LOGIN_OTP)
        self.assertEqual(len(mail.outbox), 0)

    def test_forgot_password_generic_response_and_reset(self):
        self.admin.set_password("OldPassword@123")
        self.admin.save(update_fields=["password"])
        response = self.client.post("/api/auth/password/forgot/", {"email": self.admin.email}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["message"], "If the email exists, a reset OTP has been sent.")
        otp = PasswordResetOTP.objects.get(user=self.admin)
        response = self.client.post(
            "/api/auth/password/reset/",
            {"email": self.admin.email, "otp": otp.otp, "new_password": "NewPassword@123", "confirm_password": "NewPassword@123"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.check_password("NewPassword@123"))
        self.assertFalse(self.admin.must_reset_password)

    def test_force_reset_clears_must_reset_password(self):
        self.admin.set_password("TempPassword@123")
        self.admin.must_reset_password = True
        self.admin.save(update_fields=["password", "must_reset_password"])
        self.client.force_authenticate(self.admin)
        response = self.client.post("/api/auth/password/change-required/", {"new_password": "ForcedNew@123", "confirm_password": "ForcedNew@123"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.admin.refresh_from_db()
        self.assertFalse(self.admin.must_reset_password)

    def test_admin_activity_log_is_created_and_scoped(self):
        other_org = Organization.objects.create(name="Other", email="other@example.com")
        other_admin = User.objects.create_user(email="other-admin@example.com", full_name="Other Admin", role=User.Role.ORG_ADMIN, organization=other_org)
        AdminActivityLog.objects.create(actor=self.admin, actor_email=self.admin.email, actor_role=self.admin.role, organization=self.organization, action=AdminActivityLog.Action.CREATE, module="employees")
        AdminActivityLog.objects.create(actor=other_admin, actor_email=other_admin.email, actor_role=other_admin.role, organization=other_org, action=AdminActivityLog.Action.CREATE, module="employees")
        self.client.force_authenticate(self.admin)
        response = self.client.get("/api/admin/security/activity-logs/")
        self.assertEqual(response.status_code, 200)
        emails = [row["actor_email"] for row in response.data["data"]["results"]]
        self.assertIn(self.admin.email, emails)
        self.assertNotIn(other_admin.email, emails)
