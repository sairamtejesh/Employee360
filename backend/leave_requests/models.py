from django.db import models
from django.utils import timezone

from accounts.models import User
from employees.models import EmployeeProfile


class LeaveRequest(models.Model):
    class RequestType(models.TextChoices):
        LEAVE = "LEAVE", "Leave"
        WORK_FROM_HOME = "WORK_FROM_HOME", "Work From Home"

    class LeaveCategory(models.TextChoices):
        CASUAL = "CASUAL", "Casual"
        SICK = "SICK", "Sick"
        EARNED = "EARNED", "Earned"
        UNPAID = "UNPAID", "Unpaid"
        OTHER = "OTHER", "Other"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        CANCELLED = "CANCELLED", "Cancelled"

    employee = models.ForeignKey(EmployeeProfile, on_delete=models.CASCADE, related_name="leave_requests")
    request_type = models.CharField(max_length=20, choices=RequestType.choices)
    leave_category = models.CharField(max_length=20, choices=LeaveCategory.choices, blank=True)
    start_date = models.DateField()
    end_date = models.DateField()
    reason = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    paid_leave_days = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    lop_days = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    reviewed_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_leave_requests",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-start_date", "-created_at"]
        indexes = [
            models.Index(fields=["employee", "status", "start_date", "end_date"], name="leave_emp_status_dates_idx"),
            models.Index(fields=["status", "request_type", "-created_at"], name="leave_status_type_created_idx"),
            models.Index(fields=["employee", "start_date"], name="leave_emp_start_idx", condition=models.Q(status="PENDING")),
        ]

    @property
    def total_days(self):
        return max((self.end_date - self.start_date).days + 1, 0)

    def mark_decision(self, status, reviewer, note=""):
        self.status = status
        self.reviewed_by = reviewer
        self.reviewed_at = timezone.now()
        self.decision_note = note or ""
        self.save(update_fields=["status", "reviewed_by", "reviewed_at", "decision_note", "paid_leave_days", "lop_days", "updated_at"])

    def __str__(self):
        return f"{self.employee} {self.request_type} {self.start_date} - {self.end_date}"


class EmployeeLeaveBalance(models.Model):
    employee = models.ForeignKey(EmployeeProfile, on_delete=models.CASCADE, related_name="leave_balances")
    year = models.PositiveSmallIntegerField()
    annual_leave_days = models.PositiveSmallIntegerField(default=24)
    updated_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="updated_leave_balances",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-year", "employee_id"]
        constraints = [
            models.UniqueConstraint(fields=["employee", "year"], name="unique_employee_leave_balance_year"),
        ]

    def __str__(self):
        return f"{self.employee} - {self.year}: {self.annual_leave_days} days"


class MonthlyLeaveLedger(models.Model):
    employee = models.ForeignKey(EmployeeProfile, on_delete=models.CASCADE, related_name="monthly_leave_ledgers")
    leave_year_start = models.PositiveSmallIntegerField()
    month = models.PositiveSmallIntegerField()
    month_start = models.DateField()
    monthly_credit = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    monthly_credit_override = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    carry_forward = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    carry_forward_override = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    paid_used = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    paid_used_adjustment = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    lop_days = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    lop_adjustment = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    closing_balance = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    closing_balance_override = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    eligible_for_credit = models.BooleanField(default=False)
    updated_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="updated_monthly_leave_ledgers",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["leave_year_start", "month_start"]
        constraints = [
            models.UniqueConstraint(fields=["employee", "leave_year_start", "month"], name="unique_employee_leave_ledger_month"),
        ]
        indexes = [
            models.Index(fields=["employee", "leave_year_start", "month"], name="lv_ledger_emp_yr_mo_idx"),
            models.Index(fields=["leave_year_start", "month"], name="lv_ledger_yr_mo_idx"),
        ]

    @property
    def effective_monthly_credit(self):
        return self.monthly_credit_override if self.monthly_credit_override is not None else self.monthly_credit

    def __str__(self):
        return f"{self.employee} {self.month_start:%b %Y}"


class LeaveBalanceAuditLog(models.Model):
    employee = models.ForeignKey(EmployeeProfile, on_delete=models.CASCADE, related_name="leave_balance_audit_logs")
    ledger = models.ForeignKey(MonthlyLeaveLedger, null=True, blank=True, on_delete=models.SET_NULL, related_name="audit_logs")
    actor = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="leave_balance_audit_logs")
    action = models.CharField(max_length=50)
    before = models.JSONField(default=dict, blank=True)
    after = models.JSONField(default=dict, blank=True)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["employee", "-created_at"], name="lv_audit_emp_created_idx"),
        ]

    def __str__(self):
        return f"{self.employee_id} {self.action}"
