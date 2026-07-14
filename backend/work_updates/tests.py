from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from unittest.mock import patch

from accounts.models import User
from employees.models import EmployeeProfile
from organizations.models import Organization
from projects.models import AdminNotification
from work_updates.models import DailyWorkUpdate


class WorkUpdateApiTests(TestCase):
    def setUp(self):
        self.organization = Organization.objects.create(name="Work Update Org", email="work-updates@example.com")
        self.other_organization = Organization.objects.create(name="Other Org", email="other-work-updates@example.com")
        self.admin = User.objects.create_user(
            email="work-update-admin@example.com",
            full_name="Work Update Admin",
            role=User.Role.ORG_ADMIN,
            organization=self.organization,
        )
        self.other_admin = User.objects.create_user(
            email="other-work-update-admin@example.com",
            full_name="Other Admin",
            role=User.Role.ORG_ADMIN,
            organization=self.other_organization,
        )
        self.employee_user = User.objects.create_user(
            email="work-update-employee@example.com",
            full_name="Work Update Employee",
            role=User.Role.EMPLOYEE,
            organization=self.organization,
        )
        self.other_employee_user = User.objects.create_user(
            email="other-work-update-employee@example.com",
            full_name="Other Work Update Employee",
            role=User.Role.EMPLOYEE,
            organization=self.other_organization,
        )
        self.employee = EmployeeProfile.objects.create(
            user=self.employee_user,
            c_code="WU001",
            department="IT",
            designation="Developer",
        )
        self.other_employee = EmployeeProfile.objects.create(
            user=self.other_employee_user,
            c_code="WU002",
            department="IT",
            designation="Developer",
        )

    def create_update(self, employee=None, title="Daily delivery update"):
        return DailyWorkUpdate.objects.create(
            employee=employee or self.employee,
            work_date=timezone.localdate(),
            title=title,
            description="Completed the planned development work for today.",
            status=DailyWorkUpdate.Status.COMPLETED,
            time_spent_minutes=120,
        )

    def test_employee_can_permanently_delete_own_update(self):
        update = self.create_update()
        client = APIClient()
        client.force_authenticate(self.employee_user)

        response = client.delete(f"/api/employee/work-updates/{update.id}/")

        self.assertEqual(response.status_code, 200)
        self.assertFalse(DailyWorkUpdate.objects.filter(id=update.id).exists())

    def test_employee_cannot_delete_another_employees_update(self):
        update = self.create_update(employee=self.other_employee)
        client = APIClient()
        client.force_authenticate(self.employee_user)

        response = client.delete(f"/api/employee/work-updates/{update.id}/")

        self.assertEqual(response.status_code, 404)
        self.assertTrue(DailyWorkUpdate.objects.filter(id=update.id).exists())

    def test_admin_can_delete_only_updates_in_own_organization(self):
        own_update = self.create_update()
        other_update = self.create_update(employee=self.other_employee, title="Other organization update")
        client = APIClient()
        client.force_authenticate(self.admin)

        own_response = client.delete(f"/api/admin/work-updates/{own_update.id}/")
        other_response = client.delete(f"/api/admin/work-updates/{other_update.id}/")

        self.assertEqual(own_response.status_code, 200)
        self.assertEqual(other_response.status_code, 404)
        self.assertFalse(DailyWorkUpdate.objects.filter(id=own_update.id).exists())
        self.assertTrue(DailyWorkUpdate.objects.filter(id=other_update.id).exists())

    @patch("work_updates.views.send_admin_notification_push_async.delay")
    def test_create_queues_one_admin_push_after_commit(self, push_delay):
        client = APIClient()
        client.force_authenticate(self.employee_user)
        payload = {
            "work_date": str(timezone.localdate()),
            "title": "Completed API response fixes",
            "description": "Completed API response fixes and verified the employee screens.",
            "status": DailyWorkUpdate.Status.COMPLETED,
            "time_spent_minutes": 180,
        }

        with self.captureOnCommitCallbacks(execute=True):
            response = client.post("/api/employee/work-updates/", payload, format="json")

        self.assertEqual(response.status_code, 201)
        notification = AdminNotification.objects.get(user=self.admin)
        push_delay.assert_called_once_with(notification.id)

