from datetime import date, time, timedelta
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient, APIRequestFactory

from accounts.models import User
from employees.models import EmployeeProfile
from leave_requests.models import LeaveRequest
from organizations.models import Organization

from .models import AttendancePolicy, AttendanceRecord, AttendanceRegularization, OfficeLocation
from .services import AttendanceError, check_in, haversine_distance_meters, resolve_policy
from .views import attendance_export_data


class AttendanceServiceTests(TestCase):
    def setUp(self):
        self.organization = Organization.objects.create(name="Demo", email="demo-attendance@example.com")
        self.admin = User.objects.create_user(
            email="admin-attendance@example.com", full_name="Admin", role=User.Role.ORG_ADMIN,
            organization=self.organization,
        )
        self.employee_user = User.objects.create_user(
            email="employee-attendance@example.com", full_name="Employee", role=User.Role.EMPLOYEE,
            organization=self.organization,
        )
        self.employee = EmployeeProfile.objects.create(
            user=self.employee_user, c_code="ATT001", department="Engineering", designation="Developer",
        )
        self.policy = AttendancePolicy.objects.create(
            organization=self.organization, name="Default", office_start_time=time(9, 30), office_end_time=time(18, 0),
            grace_minutes=15, minimum_work_minutes=480, half_day_minutes=240, allow_weekend_wfh=True, created_by=self.admin,
        )
        self.office = OfficeLocation.objects.create(
            organization=self.organization, name="Hyderabad", latitude="17.3850000", longitude="78.4867000",
            allowed_radius_meters=100, created_by=self.admin,
        )
        self.factory = APIRequestFactory()

    def request(self, data):
        request = self.factory.post("/api/employee/attendance/check-in/", data, format="json")
        request.user = self.employee_user
        return request

    def test_haversine_distance_is_zero_for_same_point(self):
        self.assertAlmostEqual(haversine_distance_meters(17.385, 78.4867, 17.385, 78.4867), 0, places=2)

    def test_gps_accuracy_threshold_is_enforced(self):
        with self.assertRaisesMessage(AttendanceError, "GPS accuracy"):
            check_in(
                self.employee,
                {"latitude": "17.385", "longitude": "78.4867", "accuracy": "150"},
                self.request({"latitude": 17.385, "longitude": 78.4867, "accuracy": 150}),
            )

    def test_check_in_sets_late_flag_from_policy(self):
        self.policy.office_start_time = time(0, 0)
        self.policy.grace_minutes = 0
        self.policy.save()
        record = check_in(
            self.employee,
            {"latitude": "17.385", "longitude": "78.4867", "accuracy": "10"},
            self.request({"latitude": 17.385, "longitude": 78.4867, "accuracy": 10}),
        )
        self.assertTrue(record.is_late)
        self.assertGreater(record.late_minutes, 0)
        self.assertEqual(record.mode, AttendanceRecord.Mode.OFFICE)

    def test_approved_wfh_bypasses_office_radius(self):
        today = timezone.localdate()
        LeaveRequest.objects.create(
            employee=self.employee, request_type=LeaveRequest.RequestType.WORK_FROM_HOME,
            start_date=today, end_date=today, reason="Remote work", status=LeaveRequest.Status.APPROVED,
        )
        record = check_in(
            self.employee,
            {"latitude": "12.9716", "longitude": "77.5946", "accuracy": "10"},
            self.request({"latitude": 12.9716, "longitude": 77.5946, "accuracy": 10}),
        )
        self.assertEqual(record.mode, AttendanceRecord.Mode.WORK_FROM_HOME)
        self.assertIsNone(record.office)

    def test_employee_policy_overrides_organization_policy(self):
        employee_policy = AttendancePolicy.objects.create(
            organization=self.organization, name="Employee policy",
            assignment_scope=AttendancePolicy.AssignmentScope.EMPLOYEE, employee=self.employee, priority=10,
            office_start_time=time(10, 0), office_end_time=time(19, 0), created_by=self.admin,
        )
        self.assertEqual(resolve_policy(self.employee), employee_policy)


class AttendanceApiTests(TestCase):
    def setUp(self):
        organization = Organization.objects.create(name="API Demo", email="api-attendance@example.com")
        self.admin = User.objects.create_user(email="api-admin@example.com", full_name="Admin", role=User.Role.ORG_ADMIN, organization=organization)
        employee_user = User.objects.create_user(email="api-employee@example.com", full_name="Employee", role=User.Role.EMPLOYEE, organization=organization)
        self.employee = EmployeeProfile.objects.create(user=employee_user, c_code="ATTAPI", department="QA", designation="Tester")
        AttendancePolicy.objects.create(organization=organization, name="Default", office_start_time=time(9), office_end_time=time(18), created_by=self.admin)
        OfficeLocation.objects.create(organization=organization, name="Office", latitude="17.385", longitude="78.4867", created_by=self.admin)
        self.client = APIClient()
        self.client.force_authenticate(employee_user)

    def test_employee_check_in_endpoint(self):
        response = self.client.post(
            "/api/employee/attendance/check-in/",
            {"latitude": 17.3850123456789, "longitude": 78.4867123456789, "accuracy": 10.987654},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.data["success"])
        record = AttendanceRecord.objects.get(employee=self.employee)
        self.assertEqual(str(record.check_in_latitude), "17.3850123")
        self.assertEqual(str(record.check_in_longitude), "78.4867123")
        self.assertEqual(str(record.check_in_accuracy_meters), "10.99")

    def test_invalid_coordinate_has_a_clear_message(self):
        response = self.client.post(
            "/api/employee/attendance/check-in/",
            {"latitude": 91.123456789, "longitude": 78.486712345, "accuracy": 10},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("Latitude", response.data["message"])
        self.assertNotEqual(response.data["message"], "Request failed.")

    def test_office_location_accepts_high_precision_sample_data(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            "/api/admin/attendance/locations/",
            {
                "name": "Precise Sample Office",
                "latitude": 17.448583123456789,
                "longitude": 78.390803987654321,
                "allowed_radius_meters": 150,
                "is_active": True,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        location = OfficeLocation.objects.get(name="Precise Sample Office")
        self.assertEqual(str(location.latitude), "17.4485831")
        self.assertEqual(str(location.longitude), "78.3908040")

    def test_attendance_export_summary_includes_daywise_lop_for_probation_leave(self):
        LeaveRequest.objects.create(
            employee=self.employee,
            request_type=LeaveRequest.RequestType.LEAVE,
            leave_category=LeaveRequest.LeaveCategory.CASUAL,
            start_date=date(2024, 6, 3),
            end_date=date(2024, 6, 3),
            reason="Personal",
            status=LeaveRequest.Status.APPROVED,
            lop_days=1,
        )
        request = APIRequestFactory().get(
            "/api/admin/attendance/export/csv/",
            {"start_date": "2024-06-01", "end_date": "2024-06-03"},
        )
        request.user = self.admin
        request.query_params = request.GET

        summary_headers, summary_values, *_ = attendance_export_data(request, [])

        self.assertIn("01-06-2024", summary_headers)
        self.assertIn("02-06-2024", summary_headers)
        self.assertIn("03-06-2024", summary_headers)
        row = summary_values[0]
        self.assertEqual(row[summary_headers.index("No. of LOP")], 1)
        self.assertEqual(row[summary_headers.index("01-06-2024")], "Week Off")
        self.assertEqual(row[summary_headers.index("03-06-2024")], "LOP")

    @patch("attendance.views.send_admin_notification_push_async.delay")
    def test_regularization_submit_queues_admin_push_and_blocks_duplicate_pending(self, push_delay):
        correction_date = timezone.localdate()
        payload = {
            "date": correction_date.isoformat(),
            "requested_check_in": timezone.now().isoformat(),
            "reason": "Missed punch correction",
        }

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post("/api/employee/attendance/regularizations/", payload, format="json")

        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.data["success"])
        self.assertEqual(AttendanceRegularization.objects.filter(employee=self.employee).count(), 1)
        push_delay.assert_called()

        duplicate = self.client.post("/api/employee/attendance/regularizations/", payload, format="json")

        self.assertEqual(duplicate.status_code, 400)
        self.assertIn("already pending", duplicate.data["message"])

    @patch("attendance.views.send_employee_notification_push_async.delay")
    def test_regularization_decision_queues_employee_push(self, push_delay):
        regularization = AttendanceRegularization.objects.create(
            employee=self.employee,
            date=timezone.localdate(),
            requested_check_in=timezone.now(),
            reason="Create missing attendance",
        )
        self.client.force_authenticate(self.admin)

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                f"/api/admin/attendance/regularizations/{regularization.id}/decision/",
                {"status": AttendanceRegularization.Status.APPROVED, "decision_note": "Approved"},
                format="json",
            )

        self.assertEqual(response.status_code, 200)
        regularization.refresh_from_db()
        self.assertEqual(regularization.status, AttendanceRegularization.Status.APPROVED)
        self.assertTrue(AttendanceRecord.objects.filter(employee=self.employee, date=regularization.date).exists())
        push_delay.assert_called()

    @patch("attendance.views.send_employee_notification_push_async.delay")
    def test_regularization_decision_supports_existing_nullable_attendance_join(self, push_delay):
        regularization = AttendanceRegularization.objects.create(
            employee=self.employee,
            date=timezone.localdate(),
            requested_check_in=timezone.now(),
            reason="Nullable attendance relation",
        )
        self.client.force_authenticate(self.admin)

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                f"/api/admin/attendance/regularizations/{regularization.id}/decision/",
                {"status": AttendanceRegularization.Status.REJECTED, "decision_note": "Insufficient details"},
                format="json",
            )

        self.assertEqual(response.status_code, 200)
        regularization.refresh_from_db()
        self.assertEqual(regularization.status, AttendanceRegularization.Status.REJECTED)
        push_delay.assert_called_once()
