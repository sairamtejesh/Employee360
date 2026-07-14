from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import AdminOTPVerification, GlobalSettings, User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    ordering = ["email"]
    list_display = ["email", "full_name", "role", "is_active", "is_staff"]
    search_fields = ["email", "full_name", "mobile"]
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Personal info", {"fields": ("full_name", "mobile", "role", "organization", "permitted_screens", "team_access", "must_reset_password")}),
        ("Permissions", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Dates", {"fields": ("last_login", "created_at", "updated_at")}),
    )
    readonly_fields = ["created_at", "updated_at", "last_login"]
    add_fieldsets = (
        (None, {
            "classes": ("wide",),
            "fields": ("email", "full_name", "mobile", "role", "organization", "password1", "password2"),
        }),
    )


@admin.register(AdminOTPVerification)
class AdminOTPVerificationAdmin(admin.ModelAdmin):
    list_display = ["email", "user", "is_used", "expires_at", "created_at"]
    search_fields = ["email", "user__email"]
    list_filter = ["is_used", "created_at"]
    readonly_fields = ["created_at"]


@admin.register(GlobalSettings)
class GlobalSettingsAdmin(admin.ModelAdmin):
    list_display = ["otp_login_enabled", "updated_by", "updated_at"]
    readonly_fields = ["updated_at"]
