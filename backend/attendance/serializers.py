from decimal import Decimal, InvalidOperation

from rest_framework import serializers

from employees.serializers import EmployeeListSerializer

from .models import AttendanceAuditLog, AttendanceEvent, AttendancePolicy, AttendanceRecord, AttendanceRegularization, OfficeLocation


COORDINATE_PLACES = Decimal("0.0000001")
ACCURACY_PLACES = Decimal("0.01")


def normalized_decimal(value, places, label):
    try:
        return Decimal(str(value)).quantize(places)
    except (InvalidOperation, TypeError, ValueError):
        raise serializers.ValidationError(f"{label} must be a valid number.")


class OfficeLocationSerializer(serializers.ModelSerializer):
    latitude = serializers.FloatField(min_value=-90, max_value=90)
    longitude = serializers.FloatField(min_value=-180, max_value=180)

    class Meta:
        model = OfficeLocation
        fields = ["id", "name", "latitude", "longitude", "allowed_radius_meters", "is_active", "created_at", "updated_at"]
        read_only_fields = ["created_at", "updated_at"]

    def validate_allowed_radius_meters(self, value):
        if value < 10 or value > 10000:
            raise serializers.ValidationError("Radius must be between 10 and 10,000 meters.")
        return value

    def validate_latitude(self, value):
        return normalized_decimal(value, COORDINATE_PLACES, "Latitude")

    def validate_longitude(self, value):
        return normalized_decimal(value, COORDINATE_PLACES, "Longitude")


class AttendancePolicySerializer(serializers.ModelSerializer):
    team_name = serializers.CharField(source="team.name", read_only=True)
    employee_detail = EmployeeListSerializer(source="employee", read_only=True)

    class Meta:
        model = AttendancePolicy
        fields = [
            "id", "name", "assignment_scope", "department", "team", "team_name", "employee", "employee_detail", "priority",
            "office_start_time", "office_end_time", "grace_minutes", "minimum_work_minutes", "half_day_minutes",
            "maximum_early_checkout_minutes", "require_checkout", "auto_checkout_time", "allowed_late_count_per_month",
            "notify_hr_on_late_limit", "notify_manager_on_late_limit", "require_gps", "gps_accuracy_threshold_meters",
            "office_radius_meters", "allow_multiple_office_locations", "allow_gps_override", "require_approved_wfh",
            "allow_wfh_before_start_date", "allow_wfh_after_end_date", "allow_weekend_wfh", "allow_holiday_wfh",
            "is_active", "created_at", "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]

    def validate(self, attrs):
        instance = self.instance
        scope = attrs.get("assignment_scope", getattr(instance, "assignment_scope", None))
        department = attrs.get("department", getattr(instance, "department", ""))
        team = attrs.get("team", getattr(instance, "team", None))
        employee = attrs.get("employee", getattr(instance, "employee", None))
        start = attrs.get("office_start_time", getattr(instance, "office_start_time", None))
        end = attrs.get("office_end_time", getattr(instance, "office_end_time", None))
        minimum = attrs.get("minimum_work_minutes", getattr(instance, "minimum_work_minutes", 0))
        half_day = attrs.get("half_day_minutes", getattr(instance, "half_day_minutes", 0))
        if start and end and start == end:
            raise serializers.ValidationError({"office_end_time": "Office start and end time cannot be the same."})
        if half_day > minimum:
            raise serializers.ValidationError({"half_day_minutes": "Half-day minutes cannot exceed minimum working minutes."})
        if scope == AttendancePolicy.AssignmentScope.DEPARTMENT and not department:
            raise serializers.ValidationError({"department": "Department is required for this assignment."})
        if scope == AttendancePolicy.AssignmentScope.TEAM and not team:
            raise serializers.ValidationError({"team": "Team is required for this assignment."})
        if scope == AttendancePolicy.AssignmentScope.EMPLOYEE and not employee:
            raise serializers.ValidationError({"employee": "Employee is required for this assignment."})
        request = self.context.get("request")
        if request and team and getattr(team.project.created_by, "organization_id", None) != request.user.organization_id:
            raise serializers.ValidationError({"team": "Team does not belong to your organization."})
        if request and employee and employee.user.organization_id != request.user.organization_id:
            raise serializers.ValidationError({"employee": "Employee does not belong to your organization."})
        attrs["department"] = department if scope == AttendancePolicy.AssignmentScope.DEPARTMENT else ""
        attrs["team"] = team if scope == AttendancePolicy.AssignmentScope.TEAM else None
        attrs["employee"] = employee if scope == AttendancePolicy.AssignmentScope.EMPLOYEE else None
        return attrs


class AttendanceRecordSerializer(serializers.ModelSerializer):
    employee_detail = EmployeeListSerializer(source="employee", read_only=True)
    policy_name = serializers.CharField(source="policy.name", read_only=True)
    office_name = serializers.CharField(source="office.name", read_only=True)
    working_hours = serializers.SerializerMethodField()

    class Meta:
        model = AttendanceRecord
        fields = [
            "id", "employee", "employee_detail", "date", "mode", "attendance_status", "verification_method",
            "policy", "policy_name", "office", "office_name", "check_in_at", "check_out_at", "login_time", "logout_time",
            "check_in_latitude", "check_in_longitude", "check_in_accuracy_meters", "check_in_distance_meters",
            "check_out_latitude", "check_out_longitude", "check_out_accuracy_meters", "check_out_distance_meters",
            "ip_address", "browser", "operating_system", "session_id", "gross_work_minutes", "net_work_minutes",
            "working_hours", "is_late", "late_minutes", "gps_overridden", "override_reason", "created_at", "updated_at",
        ]
        read_only_fields = fields

    def get_working_hours(self, obj):
        return f"{obj.net_work_minutes // 60:02d}:{obj.net_work_minutes % 60:02d}"


class AttendanceCoordinatesSerializer(serializers.Serializer):
    latitude = serializers.FloatField(required=False, min_value=-90, max_value=90)
    longitude = serializers.FloatField(required=False, min_value=-180, max_value=180)
    accuracy = serializers.FloatField(required=False, min_value=0, max_value=100000)
    session_id = serializers.CharField(required=False, allow_blank=True, max_length=255)

    def validate_latitude(self, value):
        return normalized_decimal(value, COORDINATE_PLACES, "Latitude")

    def validate_longitude(self, value):
        return normalized_decimal(value, COORDINATE_PLACES, "Longitude")

    def validate_accuracy(self, value):
        return normalized_decimal(value, ACCURACY_PLACES, "Accuracy")


class AttendanceAdminUpdateSerializer(serializers.ModelSerializer):
    reason = serializers.CharField(write_only=True, min_length=3, max_length=1000)

    class Meta:
        model = AttendanceRecord
        fields = ["check_in_at", "check_out_at", "attendance_status", "mode", "gps_overridden", "override_reason", "reason"]
        extra_kwargs = {field: {"required": False} for field in ["check_in_at", "check_out_at", "attendance_status", "mode", "gps_overridden", "override_reason"]}

    def validate(self, attrs):
        check_in = attrs.get("check_in_at", getattr(self.instance, "check_in_at", None))
        check_out = attrs.get("check_out_at", getattr(self.instance, "check_out_at", None))
        if check_in and check_out and check_out <= check_in:
            raise serializers.ValidationError({"check_out_at": "Check-out must be after check-in."})
        return attrs


class AttendanceEventSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.user.full_name", read_only=True)

    class Meta:
        model = AttendanceEvent
        fields = "__all__"


class AttendanceRegularizationSerializer(serializers.ModelSerializer):
    employee_detail = EmployeeListSerializer(source="employee", read_only=True)
    reviewed_by_name = serializers.CharField(source="reviewed_by.full_name", read_only=True)

    class Meta:
        model = AttendanceRegularization
        fields = [
            "id", "employee", "employee_detail", "attendance", "date", "requested_check_in", "requested_check_out",
            "reason", "status", "reviewed_by", "reviewed_by_name", "reviewed_at", "decision_note", "created_at", "updated_at",
        ]
        read_only_fields = ["employee", "attendance", "status", "reviewed_by", "reviewed_at", "decision_note", "created_at", "updated_at"]

    def validate(self, attrs):
        check_in = attrs.get("requested_check_in")
        check_out = attrs.get("requested_check_out")
        if not check_in and not check_out:
            raise serializers.ValidationError("Enter at least one requested check-in or check-out time.")
        if check_in and check_out and check_out <= check_in:
            raise serializers.ValidationError({"requested_check_out": "Requested check-out must be after check-in."})
        return attrs


class RegularizationDecisionSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=[AttendanceRegularization.Status.APPROVED, AttendanceRegularization.Status.REJECTED])
    decision_note = serializers.CharField(required=False, allow_blank=True, max_length=1000)


class AttendanceAuditLogSerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.full_name", read_only=True)

    class Meta:
        model = AttendanceAuditLog
        fields = ["id", "attendance", "actor", "actor_name", "action", "old_value", "new_value", "reason", "metadata", "created_at"]
