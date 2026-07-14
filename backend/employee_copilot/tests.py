from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import User
from employees.models import EmployeeProfile
from organizations.models import Organization


class DisabledEmployeeCopilotTests(TestCase):
    def test_copilot_api_is_not_exposed_while_feature_is_disabled(self):
        organization = Organization.objects.create(name="Copilot Disabled", email="copilot-disabled@example.com")
        user = User.objects.create_user(
            email="copilot-user@example.com",
            full_name="Copilot User",
            role=User.Role.EMPLOYEE,
            organization=organization,
        )
        EmployeeProfile.objects.create(user=user, c_code="COPILOT001", department="IT", designation="Developer")
        client = APIClient()
        client.force_authenticate(user)

        self.assertEqual(client.get("/api/employee-copilot/history").status_code, 404)
        self.assertEqual(client.post("/api/employee-copilot/chat", {"message": "Hello"}, format="json").status_code, 404)
