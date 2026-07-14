from django.db.models import Q
from django.utils import timezone
from rest_framework import serializers

from employees.models import EmployeeProfile
from employees.serializers import EmployeeListSerializer
from .models import (
    CafeteriaActivityLog,
    CafeteriaBooking,
    CafeteriaBookingParticipant,
    CafeteriaSettings,
    CafeteriaTable,
    generate_lunch_slots,
    get_cafeteria_settings,
)


class CafeteriaTableSerializer(serializers.ModelSerializer):
    capacity = serializers.IntegerField(source="total_seats", read_only=True)

    class Meta:
        model = CafeteriaTable
        fields = [
            "id",
            "organization",
            "table_number",
            "table_name",
            "total_seats",
            "capacity",
            "floor",
            "zone",
            "status",
            "position_x",
            "position_y",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["organization", "created_at", "updated_at"]

    def validate_table_name(self, value):
        value = value.strip()
        if len(value) < 2:
            raise serializers.ValidationError("Table name must be at least 2 characters.")
        return value

    def validate_total_seats(self, value):
        if value < 1:
            raise serializers.ValidationError("Table must have at least one seat.")
        return value


class CafeteriaSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = CafeteriaSettings
        fields = [
            "id",
            "booking_unlock_time",
            "lunch_start_time",
            "lunch_end_time",
            "slot_duration_minutes",
            "break_duration_minutes",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_slot_duration_minutes(self, value):
        if value < 5:
            raise serializers.ValidationError("Slot time must be at least 5 minutes.")
        if value > 180:
            raise serializers.ValidationError("Slot time cannot be more than 180 minutes.")
        return value

    def validate_break_duration_minutes(self, value):
        if value > 60:
            raise serializers.ValidationError("Break time cannot be more than 60 minutes.")
        return value

    def validate(self, attrs):
        lunch_start = attrs.get("lunch_start_time", getattr(self.instance, "lunch_start_time", None))
        lunch_end = attrs.get("lunch_end_time", getattr(self.instance, "lunch_end_time", None))
        slot_duration = attrs.get("slot_duration_minutes", getattr(self.instance, "slot_duration_minutes", None))
        if lunch_start and lunch_end and lunch_start >= lunch_end:
            raise serializers.ValidationError({"lunch_end_time": "Lunch close time must be after lunch open time."})
        if lunch_start and lunch_end and slot_duration:
            start_at = timezone.datetime.combine(timezone.localdate(), lunch_start)
            end_at = timezone.datetime.combine(timezone.localdate(), lunch_end)
            if timezone.timedelta(minutes=slot_duration) > end_at - start_at:
                raise serializers.ValidationError({"slot_duration_minutes": "Slot time must fit inside the lunch window."})
        return attrs


class CafeteriaParticipantSerializer(serializers.ModelSerializer):
    employee = EmployeeListSerializer(read_only=True)

    class Meta:
        model = CafeteriaBookingParticipant
        fields = ["id", "employee"]


class CafeteriaBookingSerializer(serializers.ModelSerializer):
    table = CafeteriaTableSerializer(read_only=True)
    booked_by = EmployeeListSerializer(read_only=True)
    participants = CafeteriaParticipantSerializer(many=True, read_only=True)
    can_cancel = serializers.SerializerMethodField()
    can_delete = serializers.SerializerMethodField()
    slot_id = serializers.SerializerMethodField()

    class Meta:
        model = CafeteriaBooking
        fields = [
            "id",
            "slot_id",
            "table",
            "booked_by",
            "booking_date",
            "start_time",
            "end_time",
            "seats_reserved",
            "booking_status",
            "participants",
            "can_cancel",
            "can_delete",
            "created_at",
            "updated_at",
        ]

    def get_slot_id(self, obj):
        return obj.start_time.strftime("%H:%M")

    def get_can_cancel(self, obj):
        return obj.booking_status == CafeteriaBooking.Status.BOOKED and timezone.now() < obj.starts_at

    def get_can_delete(self, obj):
        return obj.booking_status == CafeteriaBooking.Status.CANCELLED and obj.employee_deleted_at is None


class CafeteriaSlotAvailabilitySerializer(serializers.Serializer):
    booking_date = serializers.DateField(required=False)

    def validate(self, attrs):
        attrs["booking_date"] = attrs.get("booking_date") or timezone.localdate()
        if attrs["booking_date"] != timezone.localdate():
            raise serializers.ValidationError({"booking_date": "Only today's cafeteria bookings are allowed."})
        return attrs


class CafeteriaBookingCreateSerializer(CafeteriaSlotAvailabilitySerializer):
    slot_id = serializers.CharField()
    table_id = serializers.IntegerField()
    seats_reserved = serializers.IntegerField(min_value=1)
    participant_ids = serializers.ListField(child=serializers.IntegerField(), required=False, allow_empty=True)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        request = self.context["request"]
        organization = request.user.organization
        settings_obj = get_cafeteria_settings(organization)
        slot = next((item for item in generate_lunch_slots(attrs["booking_date"], settings_obj=settings_obj) if item["id"] == attrs["slot_id"]), None)
        if not slot:
            raise serializers.ValidationError({"slot_id": "Select a valid cafeteria time slot."})
        if timezone.localtime().time() < settings_obj.booking_unlock_time:
            raise serializers.ValidationError({"slot_id": f"Cafeteria booking opens at {settings_obj.booking_unlock_time.strftime('%I:%M %p').lstrip('0')}."})
        if timezone.localtime() >= timezone.make_aware(timezone.datetime.combine(attrs["booking_date"], slot["start_time"])):
            raise serializers.ValidationError({"slot_id": "Past slots cannot be booked."})
        try:
            table = CafeteriaTable.objects.get(id=attrs["table_id"], organization=organization)
        except CafeteriaTable.DoesNotExist:
            raise serializers.ValidationError({"table_id": "Select a cafeteria table."})
        if table.status != CafeteriaTable.Status.ACTIVE:
            raise serializers.ValidationError({"table_id": "Inactive tables cannot be booked."})
        if attrs["seats_reserved"] > table.total_seats:
            raise serializers.ValidationError({"seats_reserved": "Seats requested cannot exceed selected table capacity."})

        participant_ids = list(dict.fromkeys(attrs.get("participant_ids") or []))
        if getattr(request.user, "employee_profile", None) and request.user.employee_profile.id in participant_ids:
            raise serializers.ValidationError({"participant_ids": "You are already included as the booking owner."})
        employees = list(
            EmployeeProfile.objects.select_related("user").filter(
                id__in=participant_ids,
                user__organization=organization,
                user__is_active=True,
            )
        )
        if len(employees) != len(participant_ids):
            raise serializers.ValidationError({"participant_ids": "Select active employees from your organization."})
        attrs["slot"] = slot
        attrs["table"] = table
        attrs["participants"] = employees
        return attrs


def employee_has_slot_booking(employee, booking_date, start_time):
    return CafeteriaBooking.objects.filter(
        Q(booked_by=employee) | Q(participants__employee=employee),
        organization=employee.user.organization,
        booking_date=booking_date,
        start_time=start_time,
        booking_status=CafeteriaBooking.Status.BOOKED,
    ).exists()


class CafeteriaActivitySerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.full_name", read_only=True)
    table_name = serializers.CharField(source="table.table_name", read_only=True)
    table_number = serializers.IntegerField(source="table.table_number", read_only=True)

    class Meta:
        model = CafeteriaActivityLog
        fields = ["id", "actor_name", "table_name", "table_number", "action", "message", "metadata", "created_at"]
