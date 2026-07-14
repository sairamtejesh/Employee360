from decimal import Decimal

from django.conf import settings
from django.db import models


class PayrollProfile(models.Model):
    employee = models.OneToOneField("employees.EmployeeProfile", on_delete=models.CASCADE, related_name="payroll_profile")
    pan = models.CharField(max_length=20, blank=True)
    uan_number = models.CharField(max_length=30, blank=True)
    bank_account = models.CharField(max_length=40, blank=True)
    ifsc_code = models.CharField(max_length=20, blank=True)
    basic = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    hra = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    conveyance = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    medical = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    cca = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    transport_allowance = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    special_allowance = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    other_allowance = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    tds = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    professional_tax = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("200.00"))
    advance_salary = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    pf = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    esi = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["employee__user__full_name"]

    def __str__(self):
        return f"Payroll profile - {self.employee}"

    @property
    def is_complete(self):
        return all([self.pan, self.uan_number, self.bank_account, self.ifsc_code])


class Payslip(models.Model):
    employee = models.ForeignKey("employees.EmployeeProfile", on_delete=models.CASCADE, related_name="payslips")
    payroll_profile = models.ForeignKey(PayrollProfile, null=True, on_delete=models.SET_NULL, related_name="payslips")
    year = models.PositiveIntegerField()
    month = models.PositiveSmallIntegerField()
    generated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="generated_payslips")
    generated_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    is_sent = models.BooleanField(default=False)
    days_present = models.DecimalField(max_digits=5, decimal_places=1, default=Decimal("0.0"))
    working_days = models.PositiveSmallIntegerField(default=0)
    outstanding_salary = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    gross_salary = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    total_deduction = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    net_salary = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))

    class Meta:
        ordering = ["-year", "-month", "employee__user__full_name"]
        constraints = [models.UniqueConstraint(fields=["employee", "year", "month"], name="unique_employee_payslip_month")]
        indexes = [
            models.Index(fields=["year", "month"], name="payslip_year_month_idx"),
            models.Index(fields=["employee", "-year", "-month"], name="payslip_employee_period_idx"),
        ]

    def __str__(self):
        return f"{self.employee} - {self.month:02d}/{self.year}"
