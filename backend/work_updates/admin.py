from django.contrib import admin

from .models import DailyWorkUpdate


@admin.register(DailyWorkUpdate)
class DailyWorkUpdateAdmin(admin.ModelAdmin):
    list_display = ["employee", "work_date", "title", "status", "time_spent_minutes"]
    list_filter = ["work_date", "status", "employee__department"]
    search_fields = ["title", "description", "employee__user__full_name"]
