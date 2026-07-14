from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.utils import timezone
from pywebpush import WebPushException
from rest_framework.test import APIClient

from accounts.models import User
from employees.models import EmployeeProfile
from organizations.models import Organization
from projects.models import AdminNotification, Notification, Project, PushSubscription
from projects.push import send_task_push
from projects.services import project_performance_score
from tasks.models import Task


class ProjectPerformanceScoreTests(TestCase):
    def setUp(self):
        self.organization = Organization.objects.create(name="Score Org", email="score@example.com")
        self.admin = User.objects.create_user(
            email="admin-score@example.com",
            full_name="Score Admin",
            role=User.Role.ORG_ADMIN,
            organization=self.organization,
        )
        self.employee_user = User.objects.create_user(
            email="employee-score@example.com",
            full_name="Score Employee",
            role=User.Role.EMPLOYEE,
            organization=self.organization,
        )
        self.employee = EmployeeProfile.objects.create(
            user=self.employee_user,
            c_code="SCORE001",
            team=EmployeeProfile.Team.IT,
            department="IT",
            designation="Developer",
        )
        self.client = APIClient()
        self.client.force_authenticate(self.admin)

    def project(self, status=Project.Status.ACTIVE):
        return Project.objects.create(
            name=f"Project {Project.objects.count() + 1}",
            code=f"PRJ{Project.objects.count() + 1}",
            status=status,
            created_by=self.admin,
        )

    def task(self, project, status, due_date=None):
        return Task.objects.create(
            project=project,
            employee=self.employee,
            assigned_by=self.admin,
            title=f"{status} task",
            description="Task for score coverage.",
            status=status,
            due_date=due_date,
        )

    def test_empty_active_project_scores_zero(self):
        project = self.project(Project.Status.ACTIVE)

        self.assertEqual(project_performance_score(project, {"delivery_tasks": 0}), 0)

    def test_empty_completed_project_scores_full(self):
        project = self.project(Project.Status.COMPLETED)

        self.assertEqual(project_performance_score(project, {"delivery_tasks": 0}), 100)

    def test_completed_delivery_scores_full(self):
        project = self.project()
        self.task(project, Task.Status.COMPLETED)
        self.task(project, Task.Status.COMPLETED)

        score = self.client.get(f"/api/admin/projects/{project.id}/performance/").data["data"]["summary"]["performance_score"]

        self.assertEqual(score, 100)

    def test_blocked_and_overdue_work_reduces_score(self):
        project = self.project()
        yesterday = timezone.localdate() - timedelta(days=1)
        self.task(project, Task.Status.COMPLETED)
        self.task(project, Task.Status.BLOCKED, due_date=yesterday)
        self.task(project, Task.Status.PENDING, due_date=yesterday)

        summary = self.client.get(f"/api/admin/projects/{project.id}/performance/").data["data"]["summary"]

        self.assertEqual(summary["total_tasks"], 3)
        self.assertEqual(summary["overdue_tasks"], 2)
        self.assertEqual(summary["blocked_tasks"], 1)
        self.assertLess(summary["performance_score"], summary["completion_rate"])
        self.assertEqual(summary["health_label"], "Critical")

    def test_cancelled_tasks_do_not_dilute_delivery_score(self):
        project = self.project()
        self.task(project, Task.Status.COMPLETED)
        self.task(project, Task.Status.CANCELLED)

        summary = self.client.get(f"/api/admin/projects/{project.id}/performance/").data["data"]["summary"]

        self.assertEqual(summary["total_tasks"], 1)
        self.assertEqual(summary["cancelled_tasks"], 1)
        self.assertEqual(summary["completion_rate"], 100)
        self.assertEqual(summary["performance_score"], 100)


@override_settings(
    WEB_PUSH_VAPID_PUBLIC_KEY="test-public-key",
    WEB_PUSH_VAPID_PRIVATE_KEY="test-private-key",
    WEB_PUSH_VAPID_SUBJECT="mailto:push@example.com",
)
class WebPushDeliveryTests(TestCase):
    def setUp(self):
        self.organization = Organization.objects.create(name="Push Org", email="push@example.com")
        self.admin = User.objects.create_user(
            email="push-admin@example.com",
            full_name="Push Admin",
            role=User.Role.ADMIN,
            organization=self.organization,
        )
        self.employee_user = User.objects.create_user(
            email="push-employee@example.com",
            full_name="Push Employee",
            role=User.Role.EMPLOYEE,
            organization=self.organization,
        )
        self.employee = EmployeeProfile.objects.create(
            user=self.employee_user,
            c_code="PUSH001",
            team=EmployeeProfile.Team.IT,
            department="IT",
            designation="Developer",
        )
        self.task = Task.objects.create(
            employee=self.employee,
            assigned_by=self.admin,
            title="Background push task",
            description="Task used for web push delivery tests.",
            priority=Task.Priority.HIGH,
        )

    def subscription(self):
        return PushSubscription.objects.create(
            user=self.employee_user,
            endpoint="https://example.push.apple.com/3/device/test",
            p256dh="p256dh-key",
            auth="auth-secret",
        )

    @patch("projects.push.webpush")
    def test_task_push_uses_user_owned_subscriptions(self, webpush_mock):
        self.subscription()

        send_task_push(self.task)

        self.assertEqual(webpush_mock.call_count, 1)
        kwargs = webpush_mock.call_args.kwargs
        self.assertEqual(kwargs["ttl"], 60 * 60 * 24 * 7)
        self.assertEqual(kwargs["headers"], {"Urgency": "high"})

    @patch("projects.push.webpush")
    def test_invalid_push_subscription_is_deactivated(self, webpush_mock):
        subscription = self.subscription()
        webpush_mock.side_effect = WebPushException("gone", response=SimpleNamespace(status_code=410))

        send_task_push(self.task)

        subscription.refresh_from_db()
        self.assertFalse(subscription.is_active)

    def test_employee_push_subscription_sync_is_idempotent(self):
        client = APIClient()
        client.force_authenticate(self.employee_user)
        endpoint = "https://example.push.apple.com/3/device/reusable"

        first = client.post(
            "/api/employee/push/subscriptions/",
            {"endpoint": endpoint, "keys": {"p256dh": "first-key", "auth": "first-auth"}},
            format="json",
        )
        second = client.post(
            "/api/employee/push/subscriptions/",
            {"endpoint": endpoint, "keys": {"p256dh": "updated-key", "auth": "updated-auth"}},
            format="json",
        )

        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 201)
        self.assertEqual(PushSubscription.objects.filter(endpoint=endpoint).count(), 1)
        subscription = PushSubscription.objects.get(endpoint=endpoint)
        self.assertEqual(subscription.user, self.employee_user)
        self.assertEqual(subscription.p256dh, "updated-key")
        self.assertTrue(subscription.is_active)


class NotificationDeletionTests(TestCase):
    def setUp(self):
        self.organization = Organization.objects.create(name="Delete Notifications Org", email="delete-notifications@example.com")
        self.employee_user = User.objects.create_user(
            email="delete-employee@example.com", full_name="Delete Employee", role=User.Role.EMPLOYEE, organization=self.organization,
        )
        self.other_employee_user = User.objects.create_user(
            email="other-delete-employee@example.com", full_name="Other Employee", role=User.Role.EMPLOYEE, organization=self.organization,
        )
        self.employee = EmployeeProfile.objects.create(
            user=self.employee_user, c_code="DEL001", team=EmployeeProfile.Team.IT, department="IT", designation="Developer",
        )
        self.other_employee = EmployeeProfile.objects.create(
            user=self.other_employee_user, c_code="DEL002", team=EmployeeProfile.Team.IT, department="IT", designation="Developer",
        )
        self.admin = User.objects.create_user(
            email="delete-admin@example.com", full_name="Delete Admin", role=User.Role.ADMIN, organization=self.organization,
        )
        self.other_admin = User.objects.create_user(
            email="other-delete-admin@example.com", full_name="Other Delete Admin", role=User.Role.ADMIN, organization=self.organization,
        )

    def test_employee_can_permanently_delete_only_own_notification(self):
        own = Notification.objects.create(employee=self.employee, title="Own", message="Own notification")
        other = Notification.objects.create(employee=self.other_employee, title="Other", message="Other notification")
        client = APIClient()
        client.force_authenticate(self.employee_user)

        self.assertEqual(client.delete(f"/api/employee/notifications/{own.id}/").status_code, 200)
        self.assertFalse(Notification.objects.filter(id=own.id).exists())
        self.assertEqual(client.delete(f"/api/employee/notifications/{other.id}/").status_code, 404)
        self.assertTrue(Notification.objects.filter(id=other.id).exists())

    def test_employee_delete_all_keeps_other_users_notifications(self):
        Notification.objects.bulk_create([
            Notification(employee=self.employee, title="One", message="One"),
            Notification(employee=self.employee, title="Two", message="Two"),
            Notification(employee=self.other_employee, title="Other", message="Other"),
        ])
        client = APIClient()
        client.force_authenticate(self.employee_user)

        response = client.delete("/api/employee/notifications/delete-all/")

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Notification.objects.filter(employee=self.employee).exists())
        self.assertEqual(Notification.objects.filter(employee=self.other_employee).count(), 1)

    def test_admin_delete_all_keeps_other_admin_notifications(self):
        AdminNotification.objects.bulk_create([
            AdminNotification(user=self.admin, title="One", message="One"),
            AdminNotification(user=self.admin, title="Two", message="Two"),
            AdminNotification(user=self.other_admin, title="Other", message="Other"),
        ])
        client = APIClient()
        client.force_authenticate(self.admin)

        response = client.delete("/api/admin/notifications/delete-all/")

        self.assertEqual(response.status_code, 200)
        self.assertFalse(AdminNotification.objects.filter(user=self.admin).exists())
        self.assertEqual(AdminNotification.objects.filter(user=self.other_admin).count(), 1)
