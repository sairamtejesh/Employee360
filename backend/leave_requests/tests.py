from datetime import date

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from employees.models import EmployeeProfile
from leave_requests.models import LeaveBalanceAuditLog
from leave_requests.services import leave_balance_for_employee, leave_year_start_for_date
from organizations.models import Organization


class LeaveBalanceUpdateTests(TestCase):
    def setUp(self):
        organization = Organization.objects.create(name="MyHub", email="myhub@example.com")
        self.admin = User.objects.create_user(
            email="admin@example.com",
            full_name="Admin",
            role=User.Role.ORG_ADMIN,
            organization=organization,
        )
        employee_user = User.objects.create_user(
            email="employee@example.com",
            full_name="Employee",
            role=User.Role.EMPLOYEE,
            organization=organization,
        )
        self.employee = EmployeeProfile.objects.create(
            user=employee_user,
            c_code="EMP001",
            department="IT",
            designation="Developer",
            probation_end_date=date(2026, 4, 1),
            is_employee_probation_completed=True,
        )
        self.client = APIClient()
        self.client.force_authenticate(self.admin)

    def test_admin_can_update_and_read_monthly_leave_ledger(self):
        current_date = timezone.localdate()
        leave_year_start = leave_year_start_for_date(current_date)
        response = self.client.patch(
            f"/api/admin/leave-requests/balances/{self.employee.id}/",
            {
                "leave_year_start": leave_year_start,
                "month": current_date.month,
                "monthly_credit": "3.00",
                "carry_forward": "1.00",
                "leave_balance": "4.00",
                "lop_days": "0.50",
                "note": "Opening correction",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        updated_month = next(row for row in response.data["data"]["history"] if row["month"] == current_date.month)
        self.assertEqual(updated_month["monthly_credit"], 3.0)
        self.assertEqual(updated_month["carry_forward"], 1.0)
        self.assertEqual(updated_month["closing_balance"], 4.0)
        self.assertEqual(updated_month["lop"], 0.5)
        self.assertEqual(LeaveBalanceAuditLog.objects.filter(employee=self.employee).count(), 1)

        response = self.client.get(f"/api/admin/leave-requests/balances/?year={leave_year_start}")
        self.assertEqual(response.status_code, 200)
        row = response.data["data"]["employees"]["results"][0]
        self.assertEqual(row["available_leave_balance"], 4.0)
        current_history = next(item for item in row["history"] if item["month"] == current_date.month)
        self.assertEqual(current_history["monthly_credit"], 3.0)

    def test_balance_rows_are_paginated_by_the_backend(self):
        second_user = User.objects.create_user(
            email="employee2@example.com",
            full_name="Employee Two",
            role=User.Role.EMPLOYEE,
            organization=self.admin.organization,
        )
        EmployeeProfile.objects.create(
            user=second_user,
            c_code="EMP002",
            department="IT",
            designation="Developer",
        )

        response = self.client.get("/api/admin/leave-requests/balances/?page_size=1")

        self.assertEqual(response.status_code, 200)
        employees = response.data["data"]["employees"]
        self.assertEqual(len(employees["results"]), 1)
        self.assertIsNotNone(employees["next"])

    def test_probation_employee_receives_credit_from_probation_end_month(self):
        self.employee.is_employee_probation_completed = False
        self.employee.probation_end_date = date(2026, 7, 15)
        self.employee.save(update_fields=["is_employee_probation_completed", "probation_end_date"])

        balance = leave_balance_for_employee(self.employee, 2026)
        by_month = {row["month"]: row for row in balance["history"]}

        self.assertEqual(by_month[4]["monthly_credit"], 0.0)
        self.assertEqual(by_month[5]["monthly_credit"], 0.0)
        self.assertEqual(by_month[6]["monthly_credit"], 0.0)
        self.assertEqual(by_month[7]["monthly_credit"], 2.0)
