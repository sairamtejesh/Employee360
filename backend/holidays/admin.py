from django.contrib import admin

from .models import Holiday


@admin.register(Holiday)
class HolidayAdmin(admin.ModelAdmin):
    list_display = ("title", "date", "organization", "holiday_type", "color")
    list_filter = ("holiday_type", "color", "date")
    search_fields = ("title", "organization__name")
