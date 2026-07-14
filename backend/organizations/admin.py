from django.contrib import admin

from .models import Organization


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ["name", "email", "plan", "status", "max_employees", "subscription_expiry"]
    list_filter = ["plan", "status"]
    search_fields = ["name", "email", "phone"]
