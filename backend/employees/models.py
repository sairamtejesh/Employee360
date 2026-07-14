from datetime import timedelta

from django.db import models
from django.utils import timezone

from accounts.models import User
from .storage import EmployeeProfilePictureStorage


class EmployeeProfile(models.Model):
    class Team(models.TextChoices):
        IT = "IT", "IT"
        SALES = "SALES", "Sales"
        MARKETING = "MARKETING", "Marketing"

    class PresenceStatus(models.TextChoices):
        ONLINE = "ONLINE", "Online"
        AWAY = "AWAY", "Away"
        BUSY = "BUSY", "Busy"
        OFFLINE = "OFFLINE", "Offline"

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="employee_profile")
    c_code = models.CharField(max_length=50, unique=True)
    team = models.CharField(max_length=20, choices=Team.choices, default=Team.IT)
    department = models.CharField(max_length=100)
    designation = models.CharField(max_length=100)
    joining_date = models.DateField(null=True, blank=True)
    probation_period_weeks = models.PositiveSmallIntegerField(default=0)
    probation_end_date = models.DateField(null=True, blank=True)
    is_employee_probation_completed = models.BooleanField(default=False)
    is_intern = models.BooleanField(default=False)
    profile_picture = models.FileField(upload_to="employee-profile-pictures/%Y/%m/", storage=EmployeeProfilePictureStorage(), blank=True)
    presence_status = models.CharField(max_length=20, choices=PresenceStatus.choices, default=PresenceStatus.OFFLINE)
    last_active_at = models.DateTimeField(null=True, blank=True)
    active_since = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_employees",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=["team", "-created_at"], name="employee_team_created_idx"),
            models.Index(fields=["department", "-created_at"], name="employee_dept_created_idx"),
            models.Index(fields=["presence_status", "last_active_at"], name="employee_presence_seen_idx"),
        ]

    def __str__(self):
        return f"{self.c_code} - {self.user.full_name}"

    @property
    def effective_presence_status(self):
        if not self.user.is_active:
            return self.PresenceStatus.OFFLINE
        if self.presence_status == self.PresenceStatus.OFFLINE:
            return self.PresenceStatus.OFFLINE
        if not self.last_active_at:
            return self.PresenceStatus.OFFLINE
        if timezone.now() - self.last_active_at > timedelta(minutes=5):
            return self.PresenceStatus.OFFLINE
        return self.presence_status

    @property
    def active_duration_seconds(self):
        if self.effective_presence_status == self.PresenceStatus.OFFLINE or not self.active_since:
            return 0
        return max(int((timezone.now() - self.active_since).total_seconds()), 0)


class OTPVerification(models.Model):
    employee = models.ForeignKey(EmployeeProfile, on_delete=models.CASCADE, related_name="otps")
    email = models.EmailField()
    otp = models.CharField(max_length=6)
    expires_at = models.DateTimeField()
    is_used = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["employee", "is_used", "-created_at"], name="empotp_employee_used_idx"),
        ]

    @classmethod
    def expiry_time(cls):
        return timezone.now() + timedelta(minutes=10)

    @property
    def is_expired(self):
        return timezone.now() >= self.expires_at


class EmployeeActivityLog(models.Model):
    class Action(models.TextChoices):
        LOGIN = "LOGIN", "Logged in"
        LOGOUT = "LOGOUT", "Logged out"
        PRESENCE = "PRESENCE", "Presence updated"
        TASK_CREATED = "TASK_CREATED", "Task created"
        TASK_ASSIGNED = "TASK_ASSIGNED", "Task assigned"
        TASK_UPDATED = "TASK_UPDATED", "Task updated"
        TASK_COMPLETED = "TASK_COMPLETED", "Task completed"
        COMMENT_ADDED = "COMMENT_ADDED", "Comment added"

    employee = models.ForeignKey(EmployeeProfile, on_delete=models.CASCADE, related_name="activity_logs")
    actor = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="employee_activity_events")
    task = models.ForeignKey("tasks.Task", null=True, blank=True, on_delete=models.SET_NULL, related_name="activity_logs")
    action = models.CharField(max_length=30, choices=Action.choices)
    description = models.CharField(max_length=255)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.employee_id} {self.action}"


class EmployeeSessionLog(models.Model):
    employee = models.ForeignKey(EmployeeProfile, on_delete=models.CASCADE, related_name="session_logs")
    login_at = models.DateTimeField()
    logout_at = models.DateTimeField(null=True, blank=True)
    last_seen_at = models.DateTimeField(null=True, blank=True)
    user_agent = models.TextField(blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-login_at"]
        indexes = [
            models.Index(fields=["employee", "is_active"], name="empsession_emp_active_idx", condition=models.Q(is_active=True)),
            models.Index(fields=["employee", "-login_at"], name="empsession_emp_login_idx"),
        ]

    @property
    def duration_seconds(self):
        end = self.logout_at or self.last_seen_at or timezone.now()
        return max(int((end - self.login_at).total_seconds()), 0)

    def __str__(self):
        return f"Session {self.employee_id} at {self.login_at}"


class Department(models.Model):
    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="employee_departments")
    name = models.CharField(max_length=100)
    team = models.CharField(max_length=20, choices=EmployeeProfile.Team.choices, default=EmployeeProfile.Team.IT)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="created_employee_departments")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["organization", "name"], name="employee_department_org_name_unique"),
        ]

    def clean(self):
        super().clean()
        self.name = (self.name or "").strip()

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Designation(models.Model):
    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="employee_designations")
    department = models.ForeignKey(Department, on_delete=models.CASCADE, related_name="designations")
    name = models.CharField(max_length=100)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="created_employee_designations")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["department__name", "name"]
        constraints = [
            models.UniqueConstraint(fields=["organization", "department", "name"], name="employee_designation_org_dept_name_unique"),
        ]

    def clean(self):
        super().clean()
        self.name = (self.name or "").strip()
        if self.department_id and self.organization_id and self.department.organization_id != self.organization_id:
            from django.core.exceptions import ValidationError

            raise ValidationError({"department": "Department must belong to the same organization."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Policy(models.Model):
    class Category(models.TextChoices):
        HR = "HR", "HR Policy"
        ATTENDANCE = "ATTENDANCE", "Attendance"
        LEAVE = "LEAVE", "Leave & WFH"
        SECURITY = "SECURITY", "Security"
        PAYROLL = "PAYROLL", "Payroll"
        GENERAL = "GENERAL", "General"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="policies")
    title = models.CharField(max_length=160)
    category = models.CharField(max_length=30, choices=Category.choices, default=Category.HR)
    summary = models.CharField(max_length=280, blank=True)
    content = models.TextField()
    attachment = models.FileField(upload_to="policies/%Y/%m/", blank=True)
    is_active = models.BooleanField(default=True)
    published_on = models.DateField(null=True, blank=True)
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="created_policies")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-published_on", "-updated_at", "title"]
        indexes = [
            models.Index(fields=["organization", "is_active", "-published_on"], name="policy_org_active_pub_idx"),
            models.Index(fields=["organization", "category"], name="policy_org_category_idx"),
        ]

    def clean(self):
        super().clean()
        self.title = (self.title or "").strip()
        self.summary = (self.summary or "").strip()

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return self.title
