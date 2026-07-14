from django.contrib import admin

from .models import PayrollProfile, Payslip


@admin.register(PayrollProfile)
class PayrollProfileAdmin(admin.ModelAdmin):
    list_display = ["employee", "pan", "uan_number", "bank_account", "updated_at"]
    search_fields = ["employee__user__full_name", "employee__c_code", "pan", "uan_number", "bank_account"]


@admin.register(Payslip)
class PayslipAdmin(admin.ModelAdmin):
    list_display = ["employee", "month", "year", "net_salary", "is_sent", "generated_at"]
    list_filter = ["year", "month", "is_sent"]
    search_fields = ["employee__user__full_name", "employee__c_code"]
