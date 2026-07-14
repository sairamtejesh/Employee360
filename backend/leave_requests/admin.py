from django.contrib import admin

from .models import LeaveBalanceAuditLog, LeaveRequest, MonthlyLeaveLedger


@admin.register(LeaveRequest)
class LeaveRequestAdmin(admin.ModelAdmin):
    list_display = ("employee", "request_type", "leave_category", "start_date", "end_date", "status", "paid_leave_days", "lop_days", "reviewed_by")
    list_filter = ("request_type", "leave_category", "status", "start_date")
    search_fields = ("employee__user__full_name", "employee__c_code", "reason")


@admin.register(MonthlyLeaveLedger)
class MonthlyLeaveLedgerAdmin(admin.ModelAdmin):
    list_display = ("employee", "leave_year_start", "month", "monthly_credit", "carry_forward", "paid_used", "lop_days", "closing_balance")
    list_filter = ("leave_year_start", "month", "eligible_for_credit")
    search_fields = ("employee__user__full_name", "employee__c_code")


@admin.register(LeaveBalanceAuditLog)
class LeaveBalanceAuditLogAdmin(admin.ModelAdmin):
    list_display = ("employee", "actor", "action", "created_at")
    list_filter = ("action", "created_at")
    search_fields = ("employee__user__full_name", "employee__c_code", "actor__full_name", "note")
