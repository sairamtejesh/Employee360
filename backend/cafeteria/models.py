from datetime import datetime, time, timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone


LUNCH_START = time(12, 0)
LUNCH_END = time(15, 30)
BOOKING_UNLOCK = time(11, 0)
BOOKING_DURATION_MINUTES = 40
CLEANING_DURATION_MINUTES = 5


class CafeteriaSettings(models.Model):
    organization = models.OneToOneField("organizations.Organization", on_delete=models.CASCADE, related_name="cafeteria_settings")
    booking_unlock_time = models.TimeField(default=BOOKING_UNLOCK)
    lunch_start_time = models.TimeField(default=LUNCH_START)
    lunch_end_time = models.TimeField(default=LUNCH_END)
    slot_duration_minutes = models.PositiveSmallIntegerField(default=BOOKING_DURATION_MINUTES)
    break_duration_minutes = models.PositiveSmallIntegerField(default=CLEANING_DURATION_MINUTES)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="updated_cafeteria_settings",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "cafeteria settings"

    def clean(self):
        super().clean()
        if self.lunch_start_time >= self.lunch_end_time:
            raise ValidationError({"lunch_end_time": "Lunch end time must be after lunch start time."})
        if self.slot_duration_minutes < 5:
            raise ValidationError({"slot_duration_minutes": "Slot time must be at least 5 minutes."})
        if self.slot_duration_minutes > 180:
            raise ValidationError({"slot_duration_minutes": "Slot time cannot be more than 180 minutes."})
        if self.break_duration_minutes > 60:
            raise ValidationError({"break_duration_minutes": "Break time cannot be more than 60 minutes."})
        lunch_window = datetime.combine(timezone.localdate(), self.lunch_end_time) - datetime.combine(timezone.localdate(), self.lunch_start_time)
        if timedelta(minutes=self.slot_duration_minutes) > lunch_window:
            raise ValidationError({"slot_duration_minutes": "Slot time must fit inside the lunch window."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"Cafeteria settings for {self.organization}"


def get_cafeteria_settings(organization):
    if not organization:
        return CafeteriaSettings(
            booking_unlock_time=BOOKING_UNLOCK,
            lunch_start_time=LUNCH_START,
            lunch_end_time=LUNCH_END,
            slot_duration_minutes=BOOKING_DURATION_MINUTES,
            break_duration_minutes=CLEANING_DURATION_MINUTES,
        )
    settings_obj, _ = CafeteriaSettings.objects.get_or_create(organization=organization)
    return settings_obj


class CafeteriaTable(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        INACTIVE = "INACTIVE", "Inactive"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="cafeteria_tables")
    table_number = models.PositiveIntegerField()
    table_name = models.CharField(max_length=120)
    total_seats = models.PositiveIntegerField()
    floor = models.CharField(max_length=80)
    zone = models.CharField(max_length=80, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    position_x = models.PositiveSmallIntegerField(default=0)
    position_y = models.PositiveSmallIntegerField(default=0)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_cafeteria_tables",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["floor", "zone", "table_number"]
        constraints = [
            models.UniqueConstraint(fields=["organization", "table_number"], name="cafeteria_table_org_number_unique"),
        ]
        indexes = [
            models.Index(fields=["organization", "status"], name="cafe_table_org_status_idx"),
            models.Index(fields=["organization", "floor", "zone"], name="cafe_table_floor_zone_idx"),
        ]

    def clean(self):
        super().clean()
        if self.total_seats < 1:
            raise ValidationError({"total_seats": "Table must have at least one seat."})
        self.table_name = (self.table_name or "").strip()
        self.floor = (self.floor or "").strip()
        self.zone = (self.zone or "").strip()

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"Table {self.table_number} ({self.total_seats})"


class CafeteriaBooking(models.Model):
    class Status(models.TextChoices):
        BOOKED = "BOOKED", "Booked"
        CANCELLED = "CANCELLED", "Cancelled"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="cafeteria_bookings")
    table = models.ForeignKey(CafeteriaTable, on_delete=models.PROTECT, related_name="bookings")
    booked_by = models.ForeignKey("employees.EmployeeProfile", on_delete=models.CASCADE, related_name="cafeteria_bookings")
    booking_date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    seats_reserved = models.PositiveIntegerField()
    booking_status = models.CharField(max_length=20, choices=Status.choices, default=Status.BOOKED)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="cancelled_cafeteria_bookings",
    )
    cancelled_at = models.DateTimeField(null=True, blank=True)
    employee_deleted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-booking_date", "-start_time", "-created_at"]
        indexes = [
            models.Index(fields=["organization", "booking_date", "booking_status"], name="cafe_booking_org_date_idx"),
            models.Index(fields=["table", "booking_date", "start_time", "end_time"], name="cafe_booking_table_time_idx"),
            models.Index(fields=["booked_by", "booking_date", "booking_status"], name="cafe_booking_emp_date_idx"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["booked_by", "table", "booking_date", "start_time"],
                condition=Q(booking_status="BOOKED"),
                name="cafe_booking_unique_user_table_slot",
            ),
        ]

    @staticmethod
    def overlaps(start_time, end_time):
        return Q(start_time__lt=end_time, end_time__gt=start_time)

    @property
    def starts_at(self):
        return timezone.make_aware(timezone.datetime.combine(self.booking_date, self.start_time))

    def clean(self):
        super().clean()
        if self.seats_reserved < 1:
            raise ValidationError({"seats_reserved": "Booking must reserve at least one seat."})
        valid_slots = {slot["start_time"]: slot["end_time"] for slot in generate_lunch_slots(organization=self.organization)}
        if valid_slots.get(self.start_time) != self.end_time:
            raise ValidationError({"start_time": "Select one of today's fixed cafeteria slots."})
        if self.booking_date != timezone.localdate():
            raise ValidationError({"booking_date": "Only today's cafeteria bookings are allowed."})
        if self.table_id and self.organization_id and self.table.organization_id != self.organization_id:
            raise ValidationError({"table": "Table must belong to the same organization."})
        if self.table_id and self.seats_reserved > self.table.total_seats:
            raise ValidationError({"seats_reserved": "Seats requested cannot exceed table capacity."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.table_id} {self.booking_date} {self.start_time}-{self.end_time}"


def generate_lunch_slots(booking_date=None, organization=None, settings_obj=None):
    booking_date = booking_date or timezone.localdate()
    settings_obj = settings_obj or get_cafeteria_settings(organization)
    slot_duration = int(getattr(settings_obj, "slot_duration_minutes", BOOKING_DURATION_MINUTES) or BOOKING_DURATION_MINUTES)
    break_duration = int(getattr(settings_obj, "break_duration_minutes", CLEANING_DURATION_MINUTES) or 0)
    cursor = datetime.combine(booking_date, settings_obj.lunch_start_time)
    closing = datetime.combine(booking_date, settings_obj.lunch_end_time)
    slots = []
    index = 1
    while cursor + timedelta(minutes=slot_duration) <= closing:
        end_at = cursor + timedelta(minutes=slot_duration)
        cleaning_end = end_at + timedelta(minutes=break_duration)
        slots.append({
            "id": cursor.strftime("%H:%M"),
            "label": f"{cursor.strftime('%I:%M %p').lstrip('0')} - {end_at.strftime('%I:%M %p').lstrip('0')}",
            "slot_number": index,
            "booking_date": booking_date,
            "start_time": cursor.time(),
            "end_time": end_at.time(),
            "cleaning_start_time": end_at.time(),
            "cleaning_end_time": min(cleaning_end, closing).time(),
        })
        cursor = cleaning_end
        index += 1
    return slots


class CafeteriaBookingParticipant(models.Model):
    booking = models.ForeignKey(CafeteriaBooking, on_delete=models.CASCADE, related_name="participants")
    employee = models.ForeignKey("employees.EmployeeProfile", on_delete=models.CASCADE, related_name="cafeteria_participations")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["employee__user__full_name"]
        constraints = [
            models.UniqueConstraint(fields=["booking", "employee"], name="cafe_booking_participant_unique"),
        ]
        indexes = [
            models.Index(fields=["employee"], name="cafe_participant_employee_idx"),
        ]

    def clean(self):
        super().clean()
        if self.booking_id and self.employee_id and self.employee.user.organization_id != self.booking.organization_id:
            raise ValidationError({"employee": "Participant must belong to the same organization."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)


class CafeteriaActivityLog(models.Model):
    class Action(models.TextChoices):
        TABLE_CREATED = "TABLE_CREATED", "Table Created"
        TABLE_UPDATED = "TABLE_UPDATED", "Table Updated"
        TABLE_DELETED = "TABLE_DELETED", "Table Deleted"
        BOOKED = "BOOKED", "Booked"
        CANCELLED = "CANCELLED", "Cancelled"
        HISTORY_DELETED = "HISTORY_DELETED", "History Deleted"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="cafeteria_activity_logs")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="cafeteria_activity")
    booking = models.ForeignKey(CafeteriaBooking, null=True, blank=True, on_delete=models.SET_NULL, related_name="activity_logs")
    table = models.ForeignKey(CafeteriaTable, null=True, blank=True, on_delete=models.SET_NULL, related_name="activity_logs")
    action = models.CharField(max_length=30, choices=Action.choices)
    message = models.CharField(max_length=255)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["organization", "-created_at"], name="cafe_activity_org_created_idx"),
            models.Index(fields=["action", "-created_at"], name="cafe_activity_action_idx"),
        ]
