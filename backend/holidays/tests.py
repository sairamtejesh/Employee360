from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import User
from organizations.models import Organization
from .models import Holiday


class HolidayCalendarTests(TestCase):
    def setUp(self):
        self.organization = Organization.objects.create(name="MyHub", email="myhub@example.com")
        other_organization = Organization.objects.create(name="Other", email="other@example.com")
        self.admin = User.objects.create_user(
            email="admin@example.com",
            full_name="Admin",
            role=User.Role.ORG_ADMIN,
            organization=self.organization,
        )
        self.employee = User.objects.create_user(
            email="employee@example.com",
            full_name="Employee",
            role=User.Role.EMPLOYEE,
            organization=self.organization,
        )
        self.other_employee = User.objects.create_user(
            email="other-employee@example.com",
            full_name="Other Employee",
            role=User.Role.EMPLOYEE,
            organization=other_organization,
        )

    def test_admin_can_create_update_and_delete_holiday(self):
        client = APIClient()
        client.force_authenticate(self.admin)
        response = client.post(
            "/api/admin/holidays/",
            {
                "title": "Foundation Day",
                "date": "2026-08-12",
                "holiday_type": Holiday.HolidayType.COMPANY,
                "color": Holiday.Color.BLUE,
                "description": "Company anniversary",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        holiday = Holiday.objects.get()
        self.assertEqual(holiday.organization, self.organization)

        response = client.put(
            f"/api/admin/holidays/{holiday.id}/",
            {"title": "MyHub Foundation Day", "color": Holiday.Color.VIOLET},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        holiday.refresh_from_db()
        self.assertEqual(holiday.title, "MyHub Foundation Day")

        response = client.delete(f"/api/admin/holidays/{holiday.id}/")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Holiday.objects.exists())

    def test_employee_calendar_is_scoped_to_organization(self):
        Holiday.objects.create(
            organization=self.organization,
            title="Diwali",
            date="2026-11-08",
            holiday_type=Holiday.HolidayType.FESTIVAL,
            color=Holiday.Color.AMBER,
            created_by=self.admin,
        )
        client = APIClient()
        client.force_authenticate(self.employee)
        response = client.get("/api/employee/holidays/?year=2026")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["title"] for row in response.data["data"]], ["Diwali"])

        client.force_authenticate(self.other_employee)
        response = client.get("/api/employee/holidays/?year=2026")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"], [])
