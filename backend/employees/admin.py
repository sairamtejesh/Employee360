from django.contrib import admin

from .models import Department, Designation, EmployeeProfile, OTPVerification, Policy


@admin.register(EmployeeProfile)
class EmployeeProfileAdmin(admin.ModelAdmin):
    list_display = ["c_code", "user", "department", "designation", "created_at"]
    search_fields = ["c_code", "user__email", "user__full_name"]
    list_filter = ["department"]


@admin.register(OTPVerification)
class OTPVerificationAdmin(admin.ModelAdmin):
    list_display = ["employee", "email", "expires_at", "is_used", "created_at"]
    list_filter = ["is_used"]


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ["name", "team", "organization", "is_active", "created_at"]
    list_filter = ["team", "is_active", "organization"]
    search_fields = ["name"]


@admin.register(Designation)
class DesignationAdmin(admin.ModelAdmin):
    list_display = ["name", "department", "organization", "is_active", "created_at"]
    list_filter = ["department", "is_active", "organization"]
    search_fields = ["name", "department__name"]


@admin.register(Policy)
class PolicyAdmin(admin.ModelAdmin):
    list_display = ["title", "category", "organization", "is_active", "published_on", "updated_at"]
    list_filter = ["category", "is_active", "organization"]
    search_fields = ["title", "summary", "content"]
