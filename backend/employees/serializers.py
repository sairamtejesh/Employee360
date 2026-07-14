from django.db import transaction
from rest_framework import serializers

from accounts.models import User
from accounts.serializers import EMPLOYEE_SCREEN_CHOICES, UserSerializer
from office_work_tracker.tenancy import get_allowed_departments
from .models import Department, Designation, EmployeeProfile, Policy


EMPLOYEE_TEAM_VALUES = {choice[0] for choice in EmployeeProfile.Team.choices}
DEFAULT_EMPLOYEE_SCREENS = [
    "dashboard",
    "copilot",
    "projects",
    "tasks",
    "work_updates",
    "attendance",
    "policies",
    "cafeteria",
    "leave_requests",
    "payslips",
    "assets",
    "holidays",
    "notifications",
    "profile",
]


class EmployeeProfileSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    profile_picture_url = serializers.SerializerMethodField()
    full_name = serializers.CharField(write_only=True)
    email = serializers.EmailField(write_only=True)
    mobile = serializers.CharField(write_only=True, required=False, allow_blank=True)
    permitted_screens = serializers.ListField(
        child=serializers.CharField(),
        required=False,
        allow_empty=False,
        write_only=True,
    )

    class Meta:
        model = EmployeeProfile
        fields = [
            "id",
            "user",
            "c_code",
            "team",
            "department",
            "designation",
            "joining_date",
            "probation_period_weeks",
            "probation_end_date",
            "is_employee_probation_completed",
            "is_intern",
            "profile_picture_url",
            "full_name",
            "email",
            "mobile",
            "permitted_screens",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]

    def validate_email(self, value):
        value = value.strip().lower()
        qs = User.objects.filter(email__iexact=value)
        if self.instance:
            qs = qs.exclude(id=self.instance.user_id)
        if qs.exists():
            raise serializers.ValidationError("Email already exists.")
        return value

    def validate_c_code(self, value):
        value = value.strip().upper()
        qs = EmployeeProfile.objects.filter(c_code__iexact=value)
        if self.instance:
            qs = qs.exclude(id=self.instance.id)
        if qs.exists():
            raise serializers.ValidationError("C-Code already exists.")
        return value

    def validate_team(self, value):
        if value not in EMPLOYEE_TEAM_VALUES:
            raise serializers.ValidationError("Select a valid team.")
        return value

    def get_profile_picture_url(self, obj):
        if not obj.profile_picture:
            return ""
        try:
            return obj.profile_picture.url
        except Exception:
            return ""

    def validate_full_name(self, value):
        value = value.strip()
        if len(value) < 2:
            raise serializers.ValidationError("Full name must be at least 2 characters.")
        return value

    def validate_mobile(self, value):
        value = (value or "").strip()
        if value and (len(value) < 7 or len(value) > 20):
            raise serializers.ValidationError("Enter a valid mobile number.")
        return value

    def validate_permitted_screens(self, value):
        if not isinstance(value, list):
            raise serializers.ValidationError("Select at least one employee menu.")
        cleaned = []
        for screen in value:
            if screen not in EMPLOYEE_SCREEN_CHOICES:
                raise serializers.ValidationError(f"Invalid employee menu: {screen}")
            if screen not in cleaned:
                cleaned.append(screen)
        if not cleaned:
            raise serializers.ValidationError("Select at least one employee menu.")
        return cleaned

    def validate(self, attrs):
        request = self.context.get("request")
        organization = getattr(getattr(request, "user", None), "organization", None)
        department = (attrs.get("department", getattr(self.instance, "department", "")) or "").strip()
        designation = (attrs.get("designation", getattr(self.instance, "designation", "")) or "").strip()
        if not department:
            raise serializers.ValidationError({"department": "Select a department."})
        if not designation:
            raise serializers.ValidationError({"designation": "Select a designation."})
        department_obj = Department.objects.filter(organization=organization, name__iexact=department, is_active=True).first()
        if not department_obj:
            raise serializers.ValidationError({"department": "Select an active department created by admin."})
        if request and getattr(request.user, "role", None) == User.Role.SUB_ADMIN:
            allowed = {item.lower() for item in get_allowed_departments(request.user)}
            if department_obj.name.lower() not in allowed:
                raise serializers.ValidationError({"department": "You do not have access to this department."})
        designation_obj = Designation.objects.filter(
            organization=organization,
            department=department_obj,
            name__iexact=designation,
            is_active=True,
        ).first()
        if not designation_obj:
            raise serializers.ValidationError({"designation": "Select an active designation for this department."})
        attrs["department"] = department_obj.name
        attrs["designation"] = designation_obj.name
        attrs["team"] = department_obj.team
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        permitted_screens = validated_data.pop("permitted_screens", DEFAULT_EMPLOYEE_SCREENS)
        user_data = {
            "full_name": validated_data.pop("full_name"),
            "email": validated_data.pop("email"),
            "mobile": validated_data.pop("mobile", ""),
            "role": User.Role.EMPLOYEE,
            "permitted_screens": permitted_screens,
            "is_active": True,
        }
        request = self.context.get("request")
        if request:
            user_data["organization"] = request.user.organization
        user = User.objects.create_user(**user_data)
        return EmployeeProfile.objects.create(
            user=user,
            created_by=request.user if request else None,
            **validated_data,
        )

    @transaction.atomic
    def update(self, instance, validated_data):
        user = instance.user
        if "permitted_screens" in validated_data:
            user.permitted_screens = validated_data.pop("permitted_screens")
        for attr in ["full_name", "email", "mobile"]:
            if attr in validated_data:
                setattr(user, attr, validated_data.pop(attr))
        user.save()
        return super().update(instance, validated_data)


class EmployeeListSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField()
    user_id = serializers.IntegerField(source="user.id")
    full_name = serializers.CharField(source="user.full_name")
    email = serializers.EmailField(source="user.email")
    mobile = serializers.CharField(source="user.mobile")
    is_active = serializers.BooleanField(source="user.is_active")
    permitted_screens = serializers.JSONField(source="user.permitted_screens")
    presence_status = serializers.CharField(source="effective_presence_status", read_only=True)
    last_active_at = serializers.DateTimeField(read_only=True)
    active_duration_seconds = serializers.IntegerField(read_only=True)
    profile_picture_url = serializers.SerializerMethodField()

    class Meta:
        model = EmployeeProfile
        fields = [
            "id",
            "user_id",
            "c_code",
            "team",
            "full_name",
            "email",
            "mobile",
            "department",
            "designation",
            "joining_date",
            "probation_period_weeks",
            "probation_end_date",
            "is_employee_probation_completed",
            "is_intern",
            "profile_picture_url",
            "is_active",
            "permitted_screens",
            "presence_status",
            "last_active_at",
            "active_duration_seconds",
            "created_at",
        ]

    def get_profile_picture_url(self, obj):
        if not obj.profile_picture:
            return ""
        try:
            return obj.profile_picture.url
        except Exception:
            return ""


class EmployeePresenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = EmployeeProfile
        fields = ["presence_status"]

    def validate_presence_status(self, value):
        allowed = {choice[0] for choice in EmployeeProfile.PresenceStatus.choices}
        if value not in allowed:
            raise serializers.ValidationError("Invalid presence status.")
        return value


class OTPRequestSerializer(serializers.Serializer):
    c_code = serializers.CharField(min_length=2, max_length=50, trim_whitespace=True)

    def validate_c_code(self, value):
        return value.upper()


class OTPVerifySerializer(serializers.Serializer):
    c_code = serializers.CharField(min_length=2, max_length=50, trim_whitespace=True)
    otp = serializers.RegexField(r"^\d{6}$", error_messages={"invalid": "Enter a valid 6-digit OTP."})

    def validate_c_code(self, value):
        return value.upper()


class DepartmentSerializer(serializers.ModelSerializer):
    designation_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Department
        fields = ["id", "name", "team", "is_active", "designation_count", "created_at", "updated_at"]
        read_only_fields = ["created_at", "updated_at", "designation_count"]

    def validate_name(self, value):
        value = value.strip()
        if len(value) < 2:
            raise serializers.ValidationError("Department name must be at least 2 characters.")
        return value

    def validate_team(self, value):
        if value not in EMPLOYEE_TEAM_VALUES:
            raise serializers.ValidationError("Select a valid team bucket.")
        return value


class DesignationSerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source="department.name", read_only=True)

    class Meta:
        model = Designation
        fields = ["id", "department", "department_name", "name", "is_active", "created_at", "updated_at"]
        read_only_fields = ["department_name", "created_at", "updated_at"]

    def validate_name(self, value):
        value = value.strip()
        if len(value) < 2:
            raise serializers.ValidationError("Designation name must be at least 2 characters.")
        return value

    def validate_department(self, value):
        request = self.context.get("request")
        if request and value.organization_id != request.user.organization_id:
            raise serializers.ValidationError("Select a department from your organization.")
        if not value.is_active:
            raise serializers.ValidationError("Select an active department.")
        return value


class PolicySerializer(serializers.ModelSerializer):
    category_label = serializers.CharField(source="get_category_display", read_only=True)
    attachment_url = serializers.SerializerMethodField()
    created_by_name = serializers.CharField(source="created_by.full_name", read_only=True)

    class Meta:
        model = Policy
        fields = [
            "id",
            "title",
            "category",
            "category_label",
            "summary",
            "content",
            "attachment",
            "attachment_url",
            "is_active",
            "published_on",
            "created_by_name",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["attachment_url", "created_by_name", "created_at", "updated_at"]
        extra_kwargs = {
            "attachment": {"required": False, "allow_empty_file": False},
            "published_on": {"required": False, "allow_null": True},
        }

    def get_attachment_url(self, obj):
        if not obj.attachment:
            return ""
        try:
            return obj.attachment.url
        except Exception:
            return ""

    def validate_title(self, value):
        value = value.strip()
        if len(value) < 2:
            raise serializers.ValidationError("Policy title must be at least 2 characters.")
        return value

    def validate_content(self, value):
        value = value.strip()
        if len(value) < 10:
            raise serializers.ValidationError("Policy content must be at least 10 characters.")
        return value

    def validate_attachment(self, value):
        if value.size > 10 * 1024 * 1024:
            raise serializers.ValidationError("Policy attachment must be 10 MB or smaller.")
        allowed = {
            "application/pdf",
            "image/jpeg",
            "image/png",
            "image/webp",
            "application/msword",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        }
        content_type = getattr(value, "content_type", "")
        if content_type and content_type not in allowed:
            raise serializers.ValidationError("Upload a PDF, Word document, JPG, PNG, or WebP file.")
        return value
