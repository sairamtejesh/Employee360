from django.contrib import admin

from .models import CafeteriaActivityLog, CafeteriaBooking, CafeteriaBookingParticipant, CafeteriaSettings, CafeteriaTable


class CafeteriaBookingParticipantInline(admin.TabularInline):
    model = CafeteriaBookingParticipant
    extra = 0


@admin.register(CafeteriaTable)
class CafeteriaTableAdmin(admin.ModelAdmin):
    list_display = ("table_number", "table_name", "organization", "total_seats", "floor", "zone", "status")
    list_filter = ("status", "floor", "zone", "organization")
    search_fields = ("table_name", "table_number")


@admin.register(CafeteriaSettings)
class CafeteriaSettingsAdmin(admin.ModelAdmin):
    list_display = ("organization", "booking_unlock_time", "lunch_start_time", "lunch_end_time", "slot_duration_minutes", "break_duration_minutes", "updated_at")
    list_filter = ("organization",)


@admin.register(CafeteriaBooking)
class CafeteriaBookingAdmin(admin.ModelAdmin):
    list_display = ("table", "booked_by", "booking_date", "start_time", "end_time", "seats_reserved", "booking_status")
    list_filter = ("booking_status", "booking_date", "organization")
    search_fields = ("table__table_name", "booked_by__user__full_name", "booked_by__c_code")
    inlines = [CafeteriaBookingParticipantInline]


@admin.register(CafeteriaActivityLog)
class CafeteriaActivityLogAdmin(admin.ModelAdmin):
    list_display = ("action", "organization", "actor", "table", "message", "created_at")
    list_filter = ("action", "organization", "created_at")
    search_fields = ("message", "actor__email", "actor__full_name", "table__table_name")
