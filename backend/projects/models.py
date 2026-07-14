from django.db import models

from accounts.models import User
from employees.models import EmployeeProfile


class Project(models.Model):
    class Status(models.TextChoices):
        PLANNING = "PLANNING", "Planning"
        ACTIVE = "ACTIVE", "Active"
        ON_HOLD = "ON_HOLD", "On Hold"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    class Priority(models.TextChoices):
        LOW = "LOW", "Low"
        MEDIUM = "MEDIUM", "Medium"
        HIGH = "HIGH", "High"
        URGENT = "URGENT", "Urgent"

    name = models.CharField(max_length=180)
    code = models.CharField(max_length=40, unique=True)
    client_name = models.CharField(max_length=150, blank=True)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PLANNING)
    priority = models.CharField(max_length=20, choices=Priority.choices, default=Priority.MEDIUM)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    image = models.FileField(upload_to="project-images/", blank=True)
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="created_projects")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "-created_at"], name="project_status_created_idx"),
            models.Index(fields=["created_by", "status"], name="project_creator_status_idx"),
        ]

    def __str__(self):
        return f"{self.code} - {self.name}"


class Team(models.Model):
    class TeamType(models.TextChoices):
        DEVELOPMENT = "DEVELOPMENT", "Development"
        TESTING = "TESTING", "Testing"
        DEVOPS = "DEVOPS", "DevOps"
        DESIGN = "DESIGN", "Design"
        BUSINESS_ANALYSIS = "BUSINESS_ANALYSIS", "Business Analysis"
        OTHER = "OTHER", "Other"

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="teams")
    name = models.CharField(max_length=150)
    team_type = models.CharField(max_length=30, choices=TeamType.choices)
    team_size = models.PositiveIntegerField(default=1)
    description = models.TextField(blank=True)
    lead = models.ForeignKey(EmployeeProfile, null=True, blank=True, on_delete=models.SET_NULL, related_name="leading_teams")
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="created_teams")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["project__name", "team_type", "name"]
        unique_together = ["project", "name"]
        indexes = [
            models.Index(fields=["project", "team_type"], name="team_project_type_idx"),
        ]

    def __str__(self):
        return f"{self.project.code} - {self.name}"


class TeamMember(models.Model):
    class RoleType(models.TextChoices):
        DEVELOPER = "DEVELOPER", "Developer"
        TESTER = "TESTER", "Tester"
        QA_LEAD = "QA_LEAD", "QA Lead"
        DEVOPS = "DEVOPS", "DevOps"
        DESIGNER = "DESIGNER", "Designer"
        BUSINESS_ANALYST = "BUSINESS_ANALYST", "Business Analyst"
        TEAM_LEAD = "TEAM_LEAD", "Team Lead"
        OTHER = "OTHER", "Other"

    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="memberships")
    employee = models.ForeignKey(EmployeeProfile, on_delete=models.CASCADE, related_name="team_memberships")
    role_type = models.CharField(max_length=30, choices=RoleType.choices)
    allocation_percentage = models.PositiveIntegerField(default=100)
    joined_at = models.DateField(auto_now_add=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ["team", "employee"]
        ordering = ["team__project__name", "team__name", "employee__user__full_name"]
        indexes = [
            models.Index(fields=["employee", "team"], name="teammember_employee_team_idx"),
        ]

    def __str__(self):
        return f"{self.employee} in {self.team}"


class Notification(models.Model):
    class NotificationType(models.TextChoices):
        TASK_ASSIGNED = "TASK_ASSIGNED", "Task Assigned"
        TASK_UPDATED = "TASK_UPDATED", "Task Updated"
        TASK_REOPENED = "TASK_REOPENED", "Task Reopened"
        TASK_COMMENT = "TASK_COMMENT", "Task Comment"
        LEAVE_REQUEST_APPROVED = "LEAVE_REQUEST_APPROVED", "Leave Request Approved"
        LEAVE_REQUEST_REJECTED = "LEAVE_REQUEST_REJECTED", "Leave Request Rejected"
        PROJECT_ASSIGNED = "PROJECT_ASSIGNED", "Project Assigned"
        TEAM_ASSIGNED = "TEAM_ASSIGNED", "Team Assigned"
        TEAM_CHAT = "TEAM_CHAT", "Team Chat"
        GENERAL = "GENERAL", "General"

    employee = models.ForeignKey(EmployeeProfile, on_delete=models.CASCADE, related_name="notifications")
    title = models.CharField(max_length=180)
    message = models.TextField()
    notification_type = models.CharField(max_length=30, choices=NotificationType.choices, default=NotificationType.GENERAL)
    project = models.ForeignKey(Project, null=True, blank=True, on_delete=models.CASCADE, related_name="notifications")
    task = models.ForeignKey("tasks.Task", null=True, blank=True, on_delete=models.CASCADE, related_name="notifications")
    leave_request = models.ForeignKey("leave_requests.LeaveRequest", null=True, blank=True, on_delete=models.CASCADE, related_name="notifications")
    chat_conversation_id = models.PositiveBigIntegerField(null=True, blank=True)
    chat_message_id = models.PositiveBigIntegerField(null=True, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["employee", "is_read", "-created_at"], name="notif_emp_read_created_idx"),
        ]

    def __str__(self):
        return self.title


class AdminNotification(models.Model):
    class NotificationType(models.TextChoices):
        TASK_COMMENT = "TASK_COMMENT", "Task Comment"
        TASK_COMPLETED = "TASK_COMPLETED", "Task Completed"
        TASK_OVERDUE = "TASK_OVERDUE", "Task Overdue"
        TASK_UPDATED = "TASK_UPDATED", "Task Updated"
        LEAVE_REQUEST = "LEAVE_REQUEST", "Leave Request"
        ATTENDANCE_CORRECTION = "ATTENDANCE_CORRECTION", "Attendance Correction"
        EMPLOYEE_ACTIVITY = "EMPLOYEE_ACTIVITY", "Employee Activity"
        DAILY_WORK_UPDATE = "DAILY_WORK_UPDATE", "Daily Work Update"
        TEAM_CHAT = "TEAM_CHAT", "Team Chat"
        GENERAL = "GENERAL", "General"

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="admin_notifications")
    title = models.CharField(max_length=180)
    message = models.TextField()
    notification_type = models.CharField(max_length=30, choices=NotificationType.choices, default=NotificationType.GENERAL)
    project = models.ForeignKey(Project, null=True, blank=True, on_delete=models.CASCADE, related_name="admin_notifications")
    task = models.ForeignKey("tasks.Task", null=True, blank=True, on_delete=models.CASCADE, related_name="admin_notifications")
    leave_request = models.ForeignKey("leave_requests.LeaveRequest", null=True, blank=True, on_delete=models.CASCADE, related_name="admin_notifications")
    chat_conversation_id = models.PositiveBigIntegerField(null=True, blank=True)
    chat_message_id = models.PositiveBigIntegerField(null=True, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "is_read", "-created_at"], name="admnotif_user_read_idx"),
        ]

    def __str__(self):
        return self.title


class PushSubscription(models.Model):
    employee = models.ForeignKey(EmployeeProfile, null=True, blank=True, on_delete=models.CASCADE, related_name="push_subscriptions")
    user = models.ForeignKey(User, null=True, blank=True, on_delete=models.CASCADE, related_name="push_subscriptions")
    endpoint = models.TextField(unique=True)
    p256dh = models.TextField()
    auth = models.TextField()
    user_agent = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        indexes = [
            models.Index(fields=["user", "is_active"], name="push_user_active_idx"),
            models.Index(fields=["employee", "is_active"], name="push_employee_active_idx"),
        ]

    def __str__(self):
        return f"Push subscription for user {self.user_id or self.employee_id}"
