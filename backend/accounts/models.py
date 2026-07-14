from django.conf import settings
from django.core.exceptions import ValidationError
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.utils import timezone
from datetime import timedelta


class UserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("Email is required.")
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password, **extra_fields):
        extra_fields.setdefault("role", User.Role.ADMIN)
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        return self.create_user(email, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    class Role(models.TextChoices):
        SUPER_ADMIN = "SUPER_ADMIN", "Super Admin"
        ORG_ADMIN = "ORG_ADMIN", "Organization Admin"
        ADMIN = "ADMIN", "Admin"
        SUB_ADMIN = "SUB_ADMIN", "Sub Admin"
        EMPLOYEE = "EMPLOYEE", "Employee"

    organization = models.ForeignKey(
        "organizations.Organization",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="users",
    )
    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=150)
    mobile = models.CharField(max_length=20, blank=True)
    role = models.CharField(max_length=20, choices=Role.choices)
    permitted_screens = models.JSONField(default=list, blank=True)
    team_access = models.JSONField(default=list, blank=True)
    must_reset_password = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    class Meta:
        indexes = [
            models.Index(fields=["organization", "role", "is_active"], name="user_org_role_active_idx"),
            models.Index(fields=["role", "-created_at"], name="user_role_created_idx"),
        ]

    def __str__(self):
        return self.email

    @property
    def is_root_super_admin(self):
        return self.email.lower() == settings.ROOT_SUPER_ADMIN_EMAIL

    @property
    def is_builtin_myhub_admin(self):
        return self.email.lower() == settings.BUILTIN_MYHUB_ADMIN_EMAIL

    def clean(self):
        super().clean()
        if self.pk:
            original = type(self).objects.filter(pk=self.pk).first()
            if original and original.email.lower() == settings.ROOT_SUPER_ADMIN_EMAIL:
                if self.email.lower() != settings.ROOT_SUPER_ADMIN_EMAIL:
                    raise ValidationError("Root super admin email cannot be changed.")
                if self.role != self.Role.SUPER_ADMIN:
                    raise ValidationError("Root super admin role cannot be changed.")
                if not self.is_active:
                    raise ValidationError("Root super admin cannot be deactivated.")
                if self.organization_id:
                    raise ValidationError("Root super admin cannot belong to an organization.")
        if self.email.lower() == settings.ROOT_SUPER_ADMIN_EMAIL:
            self.role = self.Role.SUPER_ADMIN
            self.organization = None
            self.is_active = True
            self.is_staff = True
            self.is_superuser = True
        if self.email.lower() == settings.BUILTIN_MYHUB_ADMIN_EMAIL:
            self.role = self.Role.ORG_ADMIN
            self.is_active = True
            self.is_staff = True
            self.is_superuser = False
            self.must_reset_password = False
            self.permitted_screens = []
            self.team_access = []

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.email.lower() == settings.ROOT_SUPER_ADMIN_EMAIL:
            raise ValidationError("Root super admin cannot be deleted.")
        if self.email.lower() == settings.BUILTIN_MYHUB_ADMIN_EMAIL:
            raise ValidationError("Built-in MyHub admin cannot be deleted.")
        return super().delete(*args, **kwargs)


class AdminOTPVerification(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="admin_otps")
    email = models.EmailField()
    otp = models.CharField(max_length=6)
    expires_at = models.DateTimeField()
    is_used = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["user", "is_used", "-created_at"], name="adminotp_user_used_idx"),
            models.Index(fields=["user", "otp", "-created_at"], name="adminotp_verify_idx", condition=models.Q(is_used=False)),
        ]

    @classmethod
    def expiry_time(cls):
        return timezone.now() + timedelta(minutes=10)

    @property
    def is_expired(self):
        return timezone.now() >= self.expires_at


class GlobalSettings(models.Model):
    otp_login_enabled = models.BooleanField(default=True)
    updated_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="updated_global_settings",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "global settings"

    @classmethod
    def get_solo(cls):
        settings_obj, _ = cls.objects.get_or_create(pk=1)
        return settings_obj

    @classmethod
    def real_otp_enabled(cls):
        return cls.get_solo().otp_login_enabled

    def save(self, *args, **kwargs):
        self.pk = 1
        return super().save(*args, **kwargs)

    def __str__(self):
        return "Global settings"


class PasswordResetOTP(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="password_reset_otps")
    email = models.EmailField()
    otp = models.CharField(max_length=6)
    purpose = models.CharField(max_length=30, default="PASSWORD_RESET")
    expires_at = models.DateTimeField()
    is_used = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["user", "is_used", "-created_at"], name="pwreset_user_used_idx"),
            models.Index(fields=["email", "is_used", "-created_at"], name="pwreset_email_used_idx"),
        ]

    @classmethod
    def expiry_time(cls):
        return timezone.now() + timedelta(minutes=10)

    @property
    def is_expired(self):
        return timezone.now() >= self.expires_at


class LoginAuditLog(models.Model):
    class Method(models.TextChoices):
        PASSWORD = "PASSWORD", "Password"
        OTP = "OTP", "OTP"
        PASSWORD_RESET = "PASSWORD_RESET", "Password Reset"
        FORCE_PASSWORD_RESET = "FORCE_PASSWORD_RESET", "Force Password Reset"
        TOKEN_REFRESH = "TOKEN_REFRESH", "Token Refresh"

    class Status(models.TextChoices):
        SUCCESS = "SUCCESS", "Success"
        FAILED = "FAILED", "Failed"

    user = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="login_audit_logs")
    email = models.EmailField(blank=True)
    role = models.CharField(max_length=20, blank=True)
    method = models.CharField(max_length=30, choices=Method.choices)
    status = models.CharField(max_length=20, choices=Status.choices)
    failure_reason = models.CharField(max_length=255, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["-created_at"], name="loginaudit_created_idx"),
            models.Index(fields=["email"], name="loginaudit_email_idx"),
            models.Index(fields=["status"], name="loginaudit_status_idx"),
            models.Index(fields=["method"], name="loginaudit_method_idx"),
            models.Index(fields=["user", "-created_at"], name="loginaudit_user_created_idx"),
        ]


class AdminActivityLog(models.Model):
    class Action(models.TextChoices):
        CREATE = "CREATE", "Create"
        UPDATE = "UPDATE", "Update"
        DELETE = "DELETE", "Delete"
        DEACTIVATE = "DEACTIVATE", "Deactivate"
        SUSPEND = "SUSPEND", "Suspend"
        ACTIVATE = "ACTIVATE", "Activate"
        APPROVE = "APPROVE", "Approve"
        REJECT = "REJECT", "Reject"
        EXPORT = "EXPORT", "Export"
        PASSWORD_RESET = "PASSWORD_RESET", "Password Reset"
        LOGIN = "LOGIN", "Login"
        LOGOUT = "LOGOUT", "Logout"

    actor = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="admin_activity_logs")
    actor_email = models.EmailField(blank=True)
    actor_role = models.CharField(max_length=20, blank=True)
    organization = models.ForeignKey("organizations.Organization", null=True, blank=True, on_delete=models.SET_NULL, related_name="admin_activity_logs")
    action = models.CharField(max_length=30, choices=Action.choices)
    module = models.CharField(max_length=60)
    target_model = models.CharField(max_length=120, blank=True)
    target_id = models.CharField(max_length=64, blank=True)
    target_label = models.CharField(max_length=255, blank=True)
    description = models.TextField(blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["-created_at"], name="activity_created_idx"),
            models.Index(fields=["actor", "-created_at"], name="activity_actor_created_idx"),
            models.Index(fields=["organization", "-created_at"], name="activity_org_created_idx"),
            models.Index(fields=["module", "-created_at"], name="activity_module_created_idx"),
            models.Index(fields=["action", "-created_at"], name="activity_action_created_idx"),
        ]
