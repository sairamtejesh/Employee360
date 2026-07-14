from django.core.management.base import BaseCommand
from django.core.management import call_command
from django.conf import settings
from django.test import Client
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import User
from employees.models import EmployeeProfile
from projects.models import Project, Team
from tasks.models import Task


class Command(BaseCommand):
    help = "Smoke-test admin and employee APIs with JWTs and optional seeded QA data."

    def add_arguments(self, parser):
        parser.add_argument("--email", default="qa.admin@example.com")
        parser.add_argument("--employee-email", default="qa.asha@example.com")
        parser.add_argument("--host", default="")
        parser.add_argument("--seed", action="store_true", help="Create QA seed data before running API checks.")

    def handle(self, *args, **options):
        if options["seed"]:
            call_command("seed_api_test_data")

        admin_user = User.objects.get(email__iexact=options["email"])
        admin_token = str(RefreshToken.for_user(admin_user).access_token)
        host = options["host"] or settings.FRONTEND_BASE_URL.replace("https://", "").replace("http://", "").strip("/")
        admin_client = Client(HTTP_AUTHORIZATION=f"Bearer {admin_token}", HTTP_HOST=host)

        employee_user = User.objects.get(email__iexact=options["employee_email"])
        employee_token = str(RefreshToken.for_user(employee_user).access_token)
        employee_client = Client(HTTP_AUTHORIZATION=f"Bearer {employee_token}", HTTP_HOST=host)

        employee = EmployeeProfile.objects.filter(user=employee_user).first()
        project = Project.objects.first()
        team = Team.objects.first()
        task = Task.objects.filter(employee=employee).first()

        admin_paths = [
            "/api/auth/profile/",
            "/api/admin/reports/project-dashboard/",
            "/api/admin/reports/dashboard/",
            "/api/admin/reports/daily/",
            "/api/admin/reports/monthly/",
            "/api/admin/reports/performance/",
            "/api/admin/reports/tasks/",
            "/api/admin/employees/",
            "/api/admin/employees/presence/",
            "/api/admin/projects/",
            "/api/admin/teams/",
            "/api/admin/team-members/",
            "/api/admin/tasks/",
            "/api/admin/work-updates/",
            "/api/admin/work-updates/today/",
            "/api/admin/work-updates/not-submitted/",
            "/api/admin/notifications/",
            "/api/admin/sub-admins/",
            "/api/admin/push/public-key/",
        ]
        if employee:
            admin_paths.extend([
                f"/api/admin/employees/{employee.id}/",
                f"/api/admin/employees/{employee.id}/analytics/",
            ])
        if project:
            admin_paths.append(f"/api/admin/projects/{project.id}/performance/")
        if team:
            admin_paths.append(f"/api/admin/team-members/?team={team.id}")

        employee_paths = [
            "/api/auth/profile/",
            "/api/employee/projects/",
            "/api/employee/tasks/",
            "/api/employee/work-updates/",
            "/api/employee/work-updates/today/",
            "/api/employee/notifications/",
            "/api/employee/push/public-key/",
        ]

        failed = []
        for label, client, paths in [("admin", admin_client, admin_paths), ("employee", employee_client, employee_paths)]:
            for path in paths:
                self._check_get(client, path, label, failed)

        if task:
            response = employee_client.put(
                f"/api/employee/tasks/{task.id}/status/",
                data={"status": Task.Status.IN_PROGRESS},
                content_type="application/json",
            )
            self._record_response("employee", "PUT", f"/api/employee/tasks/{task.id}/status/", response, failed)

        if failed:
            raise SystemExit(f"API smoke test failed: {failed}")
        self.stdout.write(self.style.SUCCESS("All API smoke tests passed."))

    def _check_get(self, client, path, label, failed):
        response = client.get(path)
        self._record_response(label, "GET", path, response, failed)

    def _record_response(self, label, method, path, response, failed):
            ok = 200 <= response.status_code < 300
            payload = response.json() if response.headers.get("content-type", "").startswith("application/json") else {}
            data = payload.get("data")
            if isinstance(data, list):
                shape = f"list[{len(data)}]"
            elif isinstance(data, dict):
                shape = "object{" + ",".join(list(data.keys())[:5]) + "}"
            else:
                shape = type(data).__name__
            self.stdout.write(f"{response.status_code} {label} {method} {path} {shape}")
            if not ok:
                failed.append((path, response.status_code, payload))
