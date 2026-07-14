from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from rest_framework.test import APIClient
from uuid import uuid4

from accounts.models import User
from employees.models import EmployeeProfile
from attendance.models import AttendancePolicy, AttendanceRecord, OfficeLocation


class Command(BaseCommand):
    help = "Run read-only authenticated smoke checks for attendance APIs."

    def handle(self, *args, **options):
        admin = User.objects.filter(role__in=[User.Role.ADMIN, User.Role.ORG_ADMIN], is_active=True).first()
        employee = User.objects.filter(role=User.Role.EMPLOYEE, is_active=True).first()
        if not admin or not employee:
            raise CommandError("An active admin and employee are required for attendance smoke checks.")
        client = APIClient()
        client.force_authenticate(admin)
        admin_response = client.get("/api/admin/attendance/dashboard/", HTTP_HOST="localhost")
        client.force_authenticate(employee)
        employee_response = client.get("/api/employee/attendance/today/", HTTP_HOST="localhost")
        self.stdout.write(
            f"admin={admin_response.status_code} employee={employee_response.status_code} "
            f"policies={AttendancePolicy.objects.count()} locations={OfficeLocation.objects.count()} "
            f"records={AttendanceRecord.objects.count()}"
        )
        if admin_response.status_code != 200 or employee_response.status_code != 200:
            raise CommandError("Attendance API smoke check failed.")
        with transaction.atomic():
            marker = uuid4().hex[:8]
            sample_user = User.objects.create_user(
                email=f"gps-smoke-{marker}@example.com",
                full_name="GPS Precision Smoke Test",
                role=User.Role.EMPLOYEE,
                organization=admin.organization,
                is_active=True,
            )
            EmployeeProfile.objects.create(
                user=sample_user,
                c_code=f"GPS{marker.upper()}",
                department="QA",
                designation="Smoke Test",
            )
            AttendancePolicy.objects.create(
                organization=admin.organization,
                name=f"GPS Smoke Policy {marker}",
                assignment_scope=AttendancePolicy.AssignmentScope.EMPLOYEE,
                employee=sample_user.employee_profile,
                office_start_time="09:30",
                office_end_time="18:30",
                gps_accuracy_threshold_meters=100,
                created_by=admin,
            )
            OfficeLocation.objects.create(
                organization=admin.organization,
                name=f"GPS Smoke Office {marker}",
                latitude="17.4485831",
                longitude="78.3908040",
                allowed_radius_meters=150,
                created_by=admin,
            )
            client.force_authenticate(sample_user)
            invalid_response = client.post(
                "/api/employee/attendance/check-in/",
                {"latitude": 91.123456789, "longitude": 78.390803987654321, "accuracy": 12.3456},
                format="json",
                HTTP_HOST="localhost",
            )
            sample_response = client.post(
                "/api/employee/attendance/check-in/",
                {"latitude": 17.448583123456789, "longitude": 78.390803987654321, "accuracy": 12.3456},
                format="json",
                HTTP_HOST="localhost",
            )
            if invalid_response.status_code != 400 or "Latitude" not in invalid_response.data.get("message", ""):
                raise CommandError(f"Coordinate range validation failed: {invalid_response.data}")
            if sample_response.status_code != 201:
                raise CommandError(f"High-precision GPS check-in failed: {sample_response.data}")
            sample_record = AttendanceRecord.objects.get(employee=sample_user.employee_profile)
            self.stdout.write(
                f"gps_sample={sample_response.status_code} latitude={sample_record.check_in_latitude} "
                f"longitude={sample_record.check_in_longitude} accuracy={sample_record.check_in_accuracy_meters}"
            )
            transaction.set_rollback(True)
        self.stdout.write(self.style.SUCCESS("Attendance API smoke checks passed."))
