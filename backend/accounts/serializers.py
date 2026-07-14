import re

from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from .models import AdminActivityLog, GlobalSettings, LoginAuditLog, User

ADMIN_SCREEN_CHOICES = {
    "dashboard",
    "copilot",
    "projects",
    "teams",
    "employees",
    "tasks",
    "work_updates",
    "leave_requests",
    "reports",
    "email_settings",
    "cafeteria_settings",
    "global_settings",
    "sub_admins",
    "holidays",
    "attendance",
    "policies",
    "payroll",
    "security",
    "activity_logs",
    "assets",
    "asset_management",
    "company_assets",
    "cafeteria",
}

EMPLOYEE_SCREEN_CHOICES = {
    "dashboard",
    "projects",
    "tasks",
    "work_updates",
    "attendance",
    "cafeteria",
    "leave_requests",
    "payslips",
    "assets",
    "holidays",
    "policies",
    "notifications",
    "profile",
}


class UserSerializer(serializers.ModelSerializer):
    organization_name = serializers.CharField(source="organization.name", read_only=True)

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "full_name",
            "mobile",
            "role",
            "organization",
            "organization_name",
            "permitted_screens",
            "team_access",
            "must_reset_password",
            "is_active",
            "created_at",
        ]


class LoginAuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = LoginAuditLog
        fields = [
            "id",
            "email",
            "role",
            "method",
            "status",
            "failure_reason",
            "ip_address",
            "user_agent",
            "metadata",
            "created_at",
        ]


class AdminActivityLogSerializer(serializers.ModelSerializer):
    organization_name = serializers.CharField(source="organization.name", read_only=True)

    class Meta:
        model = AdminActivityLog
        fields = [
            "id",
            "actor_email",
            "actor_role",
            "organization",
            "organization_name",
            "action",
            "module",
            "target_model",
            "target_id",
            "target_label",
            "description",
            "ip_address",
            "user_agent",
            "metadata",
            "created_at",
        ]


class GlobalSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = GlobalSettings
        fields = ["otp_login_enabled", "updated_at"]
        read_only_fields = ["updated_at"]


class AdminLoginSerializer(serializers.Serializer):
    email = serializers.EmailField()


class SuperAdminLoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)


class AdminOTPVerifySerializer(serializers.Serializer):
    email = serializers.EmailField()
    otp = serializers.RegexField(r"^\d{6}$", error_messages={"invalid": "Enter a valid 6-digit OTP."})


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetSerializer(serializers.Serializer):
    email = serializers.EmailField()
    otp = serializers.RegexField(r"^\d{6}$", error_messages={"invalid": "Enter a valid 6-digit OTP."})
    new_password = serializers.CharField(write_only=True)
    confirm_password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        validate_strong_password(attrs["new_password"], attrs["confirm_password"], attrs["email"])
        return attrs


class ChangeRequiredPasswordSerializer(serializers.Serializer):
    new_password = serializers.CharField(write_only=True)
    confirm_password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        email = getattr(self.context.get("request").user, "email", "")
        validate_strong_password(attrs["new_password"], attrs["confirm_password"], email, self.context.get("request").user)
        return attrs


def validate_strong_password(password, confirm_password, email="", user=None):
    if password != confirm_password:
        raise serializers.ValidationError("Passwords do not match.")
    if len(password) < 8:
        raise serializers.ValidationError("Password must be at least 8 characters.")
    if not re.search(r"[A-Z]", password):
        raise serializers.ValidationError("Password must include an uppercase letter.")
    if not re.search(r"[a-z]", password):
        raise serializers.ValidationError("Password must include a lowercase letter.")
    if not re.search(r"\d", password):
        raise serializers.ValidationError("Password must include a number.")
    if not re.search(r"[^A-Za-z0-9]", password):
        raise serializers.ValidationError("Password must include a special character.")
    prefix = (email or "").split("@", 1)[0].lower()
    if prefix and prefix in password.lower():
        raise serializers.ValidationError("Password cannot contain the email prefix.")
    if user and user.check_password(password):
        raise serializers.ValidationError("New password cannot be the same as the old password.")
    validate_password(password, user=user)


class SubAdminSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "email", "full_name", "mobile", "role", "permitted_screens", "team_access", "is_active", "created_at"]
        read_only_fields = ["created_at"]

    def validate_email(self, value):
        value = value.strip().lower()
        qs = User.objects.filter(email__iexact=value)
        if self.instance:
            qs = qs.exclude(id=self.instance.id)
        if qs.exists():
            raise serializers.ValidationError("Email already exists.")
        return value

    def validate_full_name(self, value):
        value = value.strip()
        if len(value) < 2:
            raise serializers.ValidationError("Full name must be at least 2 characters.")
        return value

    def validate_permitted_screens(self, value):
        role = self.initial_data.get("role") or getattr(self.instance, "role", User.Role.SUB_ADMIN)
        if role == User.Role.ADMIN:
            return []
        if not isinstance(value, list):
            raise serializers.ValidationError("Select at least one screen.")
        cleaned = []
        for screen in value:
            if screen not in ADMIN_SCREEN_CHOICES:
                raise serializers.ValidationError(f"Invalid screen: {screen}")
            if screen not in cleaned:
                cleaned.append(screen)
        if not cleaned:
            raise serializers.ValidationError("Select at least one screen.")
        return cleaned

    def validate_team_access(self, value):
        role = self.initial_data.get("role") or getattr(self.instance, "role", User.Role.SUB_ADMIN)
        if role == User.Role.ADMIN:
            return []
        if not isinstance(value, list):
            raise serializers.ValidationError("Select at least one department.")
        request = self.context.get("request")
        organization = getattr(getattr(request, "user", None), "organization", None)
        from employees.models import Department

        departments = Department.objects.filter(organization=organization, is_active=True)
        department_names = {department.name.lower(): department.name for department in departments}
        cleaned = []
        for department in value:
            key = str(department or "").strip().lower()
            if key not in department_names:
                raise serializers.ValidationError(f"Invalid department: {department}")
            canonical = department_names[key]
            if canonical not in cleaned:
                cleaned.append(canonical)
        if not cleaned:
            raise serializers.ValidationError("Select at least one department.")
        return cleaned

    def validate_role(self, value):
        if value not in {User.Role.ADMIN, User.Role.SUB_ADMIN}:
            raise serializers.ValidationError("Role must be admin or sub admin.")
        return value

    def create(self, validated_data):
        role = validated_data.pop("role", User.Role.SUB_ADMIN)
        is_active = validated_data.pop("is_active", True)
        if role == User.Role.ADMIN:
            validated_data["permitted_screens"] = []
            validated_data["team_access"] = []
        request = self.context.get("request")
        return User.objects.create_user(
            role=role,
            is_active=is_active,
            is_staff=role == User.Role.ADMIN,
            is_superuser=role == User.Role.ADMIN,
            organization=request.user.organization if request else None,
            **validated_data,
        )

    def update(self, instance, validated_data):
        role = validated_data.get("role", instance.role)
        if role == User.Role.ADMIN:
            validated_data["permitted_screens"] = []
            validated_data["team_access"] = []
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.is_staff = role == User.Role.ADMIN
        instance.is_superuser = role == User.Role.ADMIN
        instance.save()
        return instance
