from datetime import datetime, time, timedelta
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from employees.models import EmployeeProfile
from organizations.models import Organization
from projects.models import Notification
from .models import CafeteriaBooking, CafeteriaSettings, CafeteriaTable, generate_lunch_slots


@override_settings(CELERY_TASK_ALWAYS_EAGER=True, CHANNEL_LAYER_BACKEND="memory")
class CafeteriaFixedSlotApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.org = Organization.objects.create(name="Acme", email="hr@example.com")
        self.user = User.objects.create_user(email="sai@example.com", full_name="Sai Ram", role=User.Role.EMPLOYEE, organization=self.org, is_active=True)
        self.employee = EmployeeProfile.objects.create(user=self.user, c_code="E001", department=EmployeeProfile.Team.IT, designation=EmployeeProfile.Team.IT, team=EmployeeProfile.Team.IT)
        self.team_user = User.objects.create_user(email="rahul@example.com", full_name="Rahul Kumar", role=User.Role.EMPLOYEE, organization=self.org, is_active=True)
        self.team_employee = EmployeeProfile.objects.create(user=self.team_user, c_code="E002", department=EmployeeProfile.Team.IT, designation=EmployeeProfile.Team.IT, team=EmployeeProfile.Team.IT)
        self.other_user = User.objects.create_user(email="other@example.com", full_name="Other Employee", role=User.Role.EMPLOYEE, organization=self.org, is_active=True)
        self.other_employee = EmployeeProfile.objects.create(user=self.other_user, c_code="E003", department=EmployeeProfile.Team.IT, designation=EmployeeProfile.Team.IT, team=EmployeeProfile.Team.IT)
        self.admin_user = User.objects.create_user(email="admin@example.com", full_name="Admin User", role=User.Role.ADMIN, organization=self.org, is_active=True)
        self.table = CafeteriaTable.objects.create(organization=self.org, table_number=1, table_name="Table 1", total_seats=8, floor="Ground", zone="North")
        self.small_table = CafeteriaTable.objects.create(organization=self.org, table_number=2, table_name="Table 2", total_seats=4, floor="Ground", zone="East")
        self.client.force_authenticate(self.user)
        self.slot = generate_lunch_slots(organization=self.org)[0]
        self.after_unlock = timezone.make_aware(datetime.combine(timezone.localdate(), time(11, 30)))

    def post_booking(self, user, table, seats, participants=None):
        self.client.force_authenticate(user)
        with patch("cafeteria.serializers.timezone.localtime", return_value=self.after_unlock):
            return self.client.post(
                "/api/employee/cafeteria/book/",
                {
                    "booking_date": timezone.localdate().isoformat(),
                    "slot_id": self.slot["id"],
                    "table_id": table.id,
                    "seats_reserved": seats,
                    "participant_ids": participants or [],
                },
                format="json",
            )

    def test_slots_are_generated_for_lunch_window_with_table_availability(self):
        before_lunch = timezone.make_aware(datetime.combine(timezone.localdate(), time(10, 30)))
        with patch("cafeteria.views.timezone.now", return_value=before_lunch):
            response = self.client.get("/api/employee/cafeteria/slots/", {"booking_date": timezone.localdate().isoformat()})

        self.assertEqual(response.status_code, 200)
        slots = response.data["data"]
        self.assertEqual([slot["start_time"] for slot in slots], ["12:00", "12:45", "13:30", "14:15"])
        self.assertEqual(slots[0]["end_time"], "12:40")
        table = next(item for item in slots[0]["tables"] if item["table_id"] == self.table.id)
        self.assertEqual(table["capacity"], 8)
        self.assertEqual(table["available_seats"], 8)

    def test_admin_can_update_dynamic_lunch_slot_settings(self):
        self.client.force_authenticate(self.admin_user)

        response = self.client.put(
            "/api/admin/cafeteria/settings/",
            {
                "booking_unlock_time": "10:30",
                "lunch_start_time": "12:15",
                "lunch_end_time": "14:15",
                "slot_duration_minutes": 30,
                "break_duration_minutes": 10,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        settings_obj = CafeteriaSettings.objects.get(organization=self.org)
        self.assertEqual(settings_obj.slot_duration_minutes, 30)
        self.assertEqual(settings_obj.break_duration_minutes, 10)

        self.client.force_authenticate(self.user)
        slots_response = self.client.get("/api/employee/cafeteria/slots/", {"booking_date": timezone.localdate().isoformat()})
        slots = slots_response.data["data"]
        self.assertEqual([slot["start_time"] for slot in slots], ["12:15", "12:55", "13:35"])
        self.assertEqual(slots[0]["end_time"], "12:45")
        self.assertEqual(slots[0]["cleaning_end_time"], "12:55")

    def test_booking_open_time_controls_employee_availability(self):
        CafeteriaSettings.objects.update_or_create(
            organization=self.org,
            defaults={
                "booking_unlock_time": time(23, 0),
                "lunch_start_time": time(12, 0),
                "lunch_end_time": time(13, 0),
                "slot_duration_minutes": 30,
                "break_duration_minutes": 0,
            },
        )

        before_lunch = timezone.make_aware(datetime.combine(timezone.localdate(), time(10, 30)))
        with patch("cafeteria.views.timezone.now", return_value=before_lunch):
            response = self.client.get("/api/employee/cafeteria/slots/", {"booking_date": timezone.localdate().isoformat()})

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["data"][0]["booking_open"])
        table = next(item for item in response.data["data"][0]["tables"] if item["table_id"] == self.table.id)
        self.assertEqual(table["status"], "WAITING")

        with patch("cafeteria.serializers.timezone.localtime", return_value=self.after_unlock):
            booking_response = self.client.post(
                "/api/employee/cafeteria/book/",
                {
                    "booking_date": timezone.localdate().isoformat(),
                    "slot_id": "12:00",
                    "table_id": self.table.id,
                    "seats_reserved": 1,
                    "participant_ids": [],
                },
                format="json",
            )
        self.assertEqual(booking_response.status_code, 400)
        self.assertIn("opens at", str(booking_response.data))

    def test_partial_seat_booking_keeps_remaining_seats_available(self):
        first = self.post_booking(self.user, self.table, 6)
        self.assertEqual(first.status_code, 201)

        second = self.post_booking(self.other_user, self.table, 2)
        self.assertEqual(second.status_code, 201)

        response = self.client.get("/api/employee/cafeteria/slots/", {"booking_date": timezone.localdate().isoformat()})
        table = next(item for item in response.data["data"][0]["tables"] if item["table_id"] == self.table.id)
        self.assertEqual(table["booked_seats"], 8)
        self.assertEqual(table["available_seats"], 0)
        self.assertEqual(table["status"], "FULL")

    def test_overbooking_same_table_slot_is_rejected(self):
        first = self.post_booking(self.user, self.small_table, 3)
        self.assertEqual(first.status_code, 201)

        second = self.post_booking(self.other_user, self.small_table, 2)
        self.assertEqual(second.status_code, 400)
        self.assertIn("Only 1 seat", second.data["message"])

    def test_duplicate_booking_by_same_user_table_slot_is_rejected(self):
        first = self.post_booking(self.user, self.table, 1)
        self.assertEqual(first.status_code, 201)

        second = self.post_booking(self.user, self.table, 1)
        self.assertEqual(second.status_code, 400)
        self.assertIn("already has a cafeteria booking", second.data["message"])

    def test_inactive_table_cannot_be_booked(self):
        self.table.status = CafeteriaTable.Status.INACTIVE
        self.table.save()

        response = self.post_booking(self.user, self.table, 1)

        self.assertEqual(response.status_code, 400)
        self.assertIn("Inactive tables", str(response.data))

    def test_booking_notifies_only_owner_and_selected_participants(self):
        response = self.post_booking(self.user, self.table, 2, participants=[self.team_employee.id])

        self.assertEqual(response.status_code, 201)
        notified_employee_ids = set(Notification.objects.values_list("employee_id", flat=True))
        self.assertEqual(notified_employee_ids, {self.employee.id, self.team_employee.id})
        self.assertFalse(Notification.objects.filter(employee=self.other_employee).exists())

    def test_future_booking_date_is_rejected(self):
        response = self.client.get("/api/employee/cafeteria/slots/", {"booking_date": (timezone.localdate() + timedelta(days=1)).isoformat()})

        self.assertEqual(response.status_code, 400)
        self.assertIn("Only today's cafeteria bookings", str(response.data))

    def test_cancelled_booking_releases_seats(self):
        booking_response = self.post_booking(self.user, self.table, 3)
        self.assertEqual(booking_response.status_code, 201)
        booking_id = booking_response.data["data"]["id"]

        with patch("cafeteria.views.timezone.now", return_value=self.after_unlock):
            cancel_response = self.client.delete(f"/api/employee/cafeteria/book/{booking_id}/")

        self.assertEqual(cancel_response.status_code, 200)
        response = self.client.get("/api/employee/cafeteria/slots/", {"booking_date": timezone.localdate().isoformat()})
        table = next(item for item in response.data["data"][0]["tables"] if item["table_id"] == self.table.id)
        self.assertEqual(table["available_seats"], 8)

    def test_admin_delete_table_with_booking_history_disables_table(self):
        response = self.post_booking(self.user, self.table, 1)
        self.assertEqual(response.status_code, 201)
        self.client.force_authenticate(self.admin_user)

        response = self.client.delete(f"/api/admin/cafeteria/tables/{self.table.id}/")

        self.assertEqual(response.status_code, 200)
        self.table.refresh_from_db()
        self.assertEqual(self.table.status, CafeteriaTable.Status.INACTIVE)
        self.assertTrue(CafeteriaBooking.objects.filter(table=self.table).exists())
