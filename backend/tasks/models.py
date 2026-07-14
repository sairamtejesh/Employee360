from django.db import models

from accounts.models import User
from employees.models import EmployeeProfile
from .storage import TaskCommentAttachmentStorage


class DailySummarySettings(models.Model):
    organization = models.OneToOneField(
        "organizations.Organization",
        on_delete=models.CASCADE,
        related_name="daily_summary_settings",
    )
    enabled = models.BooleanField(default=False)
    send_time = models.TimeField(default="18:30")
    recipient_emails = models.JSONField(default=list, blank=True)
    cc_emails = models.JSONField(default=list, blank=True)
    updated_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="updated_daily_summary_settings",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "daily summary settings"

    def __str__(self):
        return f"Daily summary settings for {self.organization}"


class Task(models.Model):
    class Priority(models.TextChoices):
        LOW = "LOW", "Low"
        MEDIUM = "MEDIUM", "Medium"
        HIGH = "HIGH", "High"
        URGENT = "URGENT", "Urgent"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        IN_PROGRESS = "IN_PROGRESS", "In Progress"
        PUSHED_TO_TESTING = "PUSHED_TO_TESTING", "Pushed to Testing"
        REOPENED = "REOPENED", "Reopened"
        BACKEND_REOPENED = "BACKEND_REOPENED", "Backend Reopened"
        FRONTEND_REOPENED = "FRONTEND_REOPENED", "Frontend Reopened"
        TESTING_VERIFIED = "TESTING_VERIFIED", "Testing Verified"
        FRONTEND_PENDING = "FRONTEND_PENDING", "Frontend Pending"
        FRONTEND_IN_PROGRESS = "FRONTEND_IN_PROGRESS", "Frontend In Progress"
        PRODUCTION_REQUESTED = "PRODUCTION_REQUESTED", "Production Requested"
        PRODUCTION = "PRODUCTION", "Production"
        # Legacy statuses are kept so existing rows and older API clients remain readable.
        COMPLETED = "COMPLETED", "Completed"
        BLOCKED = "BLOCKED", "Blocked"
        CANCELLED = "CANCELLED", "Cancelled"

    class TaskLabel(models.TextChoices):
        FRONTEND = "FRONTEND", "Frontend"
        BACKEND = "BACKEND", "Backend"
        MOBILE_APP = "MOBILE_APP", "Mobile App"

    class TaskBucket(models.TextChoices):
        NORMAL = "NORMAL", "Tasks"
        BACKLOG = "BACKLOG", "Backlog"

    employee = models.ForeignKey(EmployeeProfile, on_delete=models.CASCADE, related_name="tasks")
    tester = models.ForeignKey(EmployeeProfile, null=True, blank=True, on_delete=models.SET_NULL, related_name="testing_tasks")
    testers = models.ManyToManyField(EmployeeProfile, blank=True, related_name="multi_testing_tasks")
    backend_developers = models.ManyToManyField(EmployeeProfile, blank=True, related_name="backend_tasks")
    frontend_developers = models.ManyToManyField(EmployeeProfile, blank=True, related_name="frontend_tasks")
    project = models.ForeignKey("projects.Project", null=True, blank=True, on_delete=models.SET_NULL, related_name="tasks")
    team = models.ForeignKey("projects.Team", null=True, blank=True, on_delete=models.SET_NULL, related_name="tasks")
    title = models.CharField(max_length=200)
    task_type = models.CharField(max_length=80, default="New Implementation")
    task_label = models.CharField(max_length=20, choices=TaskLabel.choices, blank=True, default="")
    task_labels = models.JSONField(default=list, blank=True)
    task_bucket = models.CharField(max_length=20, choices=TaskBucket.choices, default=TaskBucket.NORMAL)
    description = models.TextField()
    priority = models.CharField(max_length=20, choices=Priority.choices, default=Priority.MEDIUM)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    due_date = models.DateField(null=True, blank=True)
    assigned_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name="assigned_tasks")
    testing_requested_at = models.DateTimeField(null=True, blank=True)
    testing_requested_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="testing_requested_tasks")
    testing_status = models.CharField(max_length=20, choices=Status.choices, null=True, blank=True)
    backend_production_requested_at = models.DateTimeField(null=True, blank=True)
    backend_production_requested_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="backend_production_requested_tasks")
    backend_production_pushed_at = models.DateTimeField(null=True, blank=True)
    backend_production_pushed_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="backend_production_pushed_tasks")
    frontend_production_requested_at = models.DateTimeField(null=True, blank=True)
    frontend_production_requested_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="frontend_production_requested_tasks")
    frontend_production_pushed_at = models.DateTimeField(null=True, blank=True)
    frontend_production_pushed_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="frontend_production_pushed_tasks")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=["employee", "-created_at"], name="task_emp_created_idx"),
            models.Index(fields=["project", "status", "due_date"], name="task_project_status_due_idx"),
            models.Index(fields=["status", "-created_at"], name="task_status_created_idx"),
            models.Index(fields=["assigned_by", "-created_at"], name="task_assigned_created_idx"),
            models.Index(fields=["tester", "testing_requested_at"], name="task_tester_requested_idx"),
        ]

    def __str__(self):
        return self.title


class TaskStatusHistory(models.Model):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="status_history")
    previous_status = models.CharField(max_length=30, blank=True, default="")
    new_status = models.CharField(max_length=30)
    changed_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="task_status_changes")
    note = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [
            models.Index(fields=["task", "created_at"], name="taskhist_task_created_idx"),
        ]

    def __str__(self):
        return f"Task {self.task_id}: {self.previous_status} -> {self.new_status}"


class TaskWorkAssignment(models.Model):
    class Role(models.TextChoices):
        BACKEND = "BACKEND", "Backend"
        FRONTEND = "FRONTEND", "Frontend"
        TESTER = "TESTER", "Tester"

    class WorkStatus(models.TextChoices):
        PENDING = "PENDING", "Pending"
        IN_PROGRESS = "IN_PROGRESS", "In Progress"
        COMPLETED = "COMPLETED", "Completed"
        REOPENED = "REOPENED", "Reopened"

    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="work_assignments")
    employee = models.ForeignKey(EmployeeProfile, on_delete=models.CASCADE, related_name="task_work_assignments")
    role = models.CharField(max_length=20, choices=Role.choices)
    status = models.CharField(max_length=20, choices=WorkStatus.choices, default=WorkStatus.PENDING)
    completion_count = models.PositiveIntegerField(default=0)
    reopen_count = models.PositiveIntegerField(default=0)
    last_outcome = models.CharField(max_length=30, blank=True, default="")
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["task", "employee", "role"], name="unique_task_employee_work_role")]
        indexes = [
            models.Index(fields=["employee", "role", "status"], name="taskwork_emp_role_status_idx"),
            models.Index(fields=["task", "role"], name="taskwork_task_role_idx"),
        ]
        ordering = ["role", "employee__user__full_name", "id"]

    def __str__(self):
        return f"{self.task_id} {self.role}: {self.employee_id} ({self.status})"


class TaskWorkEvent(models.Model):
    assignment = models.ForeignKey(TaskWorkAssignment, on_delete=models.CASCADE, related_name="events")
    status = models.CharField(max_length=20, choices=TaskWorkAssignment.WorkStatus.choices)
    outcome = models.CharField(max_length=30, blank=True, default="")
    cycle_number = models.PositiveIntegerField(default=0)
    changed_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="task_work_events")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [models.Index(fields=["assignment", "created_at"], name="taskworkevent_assign_time_idx")]


class TaskComment(models.Model):
    class MessageStatus(models.TextChoices):
        SENT = "SENT", "Sent"
        DELIVERED = "DELIVERED", "Delivered"
        SEEN = "SEEN", "Seen"

    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="comments")
    commented_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name="task_comments")
    recipient = models.ForeignKey(User, null=True, blank=True, on_delete=models.CASCADE, related_name="received_task_comments")
    comment = models.TextField(blank=True, default="")
    client_message_id = models.CharField(max_length=80, null=True, blank=True)
    attachment = models.FileField(upload_to="task-comments/%Y/%m/%d/", storage=TaskCommentAttachmentStorage(), blank=True)
    attachment_name = models.CharField(max_length=255, blank=True)
    attachment_content_type = models.CharField(max_length=120, blank=True)
    attachment_size = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=20, choices=MessageStatus.choices, default=MessageStatus.SENT)
    delivered_at = models.DateTimeField(null=True, blank=True)
    seen_at = models.DateTimeField(null=True, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["task", "commented_by", "client_message_id"],
                condition=models.Q(client_message_id__isnull=False),
                name="unique_task_comment_client_message",
            ),
        ]
        indexes = [
            models.Index(fields=["recipient", "is_read", "status"], name="comment_rec_read_status_idx"),
            models.Index(fields=["task", "created_at"], name="comment_task_created_idx"),
        ]

    def __str__(self):
        return f"Comment on {self.task_id}"


class TaskCommentVisibility(models.Model):
    comment = models.ForeignKey(TaskComment, on_delete=models.CASCADE, related_name="visibility_overrides")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="hidden_task_comments")
    hidden_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["comment", "user"], name="unique_task_comment_visibility")]
        indexes = [models.Index(fields=["user", "comment"], name="taskcomment_vis_user_idx")]


class TaskAssignmentEmailLog(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        SENT = "SENT", "Sent"
        FAILED = "FAILED", "Failed"

    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="email_logs")
    recipient = models.EmailField()
    sender = models.EmailField()
    subject = models.CharField(max_length=255)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    attempts = models.PositiveSmallIntegerField(default=0)
    last_error = models.TextField(blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    next_retry_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Task {self.task_id} email to {self.recipient}"


class EmailLog(models.Model):
    class EmailType(models.TextChoices):
        TASK_ASSIGNED = "TASK_ASSIGNED", "Task Assigned"
        TASK_READY_FOR_TESTING = "TASK_READY_FOR_TESTING", "Task Ready For Testing"
        TASK_PRODUCTION_REQUEST = "TASK_PRODUCTION_REQUEST", "Task Production Request"
        TASK_PRODUCTION_PUSHED = "TASK_PRODUCTION_PUSHED", "Task Production Pushed"
        TASK_FRONTEND_PRODUCTION_REQUEST = "TASK_FRONTEND_PRODUCTION_REQUEST", "Frontend Production Request"
        TASK_FRONTEND_PRODUCTION_PUSHED = "TASK_FRONTEND_PRODUCTION_PUSHED", "Frontend Production Pushed"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        SENT = "SENT", "Sent"
        FAILED = "FAILED", "Failed"

    recipient_email = models.EmailField()
    subject = models.CharField(max_length=255)
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="notification_email_logs")
    email_type = models.CharField(max_length=40, choices=EmailType.choices)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    attempts = models.PositiveSmallIntegerField(default=0)
    sent_at = models.DateTimeField(null=True, blank=True)
    failure_reason = models.TextField(blank=True)
    next_retry_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["task", "email_type", "recipient_email"],
                name="unique_task_email_notification",
            )
        ]
        indexes = [
            models.Index(fields=["status", "next_retry_at"], name="email_status_retry_idx", condition=models.Q(status="FAILED")),
        ]

    def __str__(self):
        return f"{self.email_type} email for task {self.task_id} to {self.recipient_email}"


class DailySummaryEmailLog(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        SENT = "SENT", "Sent"
        FAILED = "FAILED", "Failed"

    admin_user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="daily_summary_email_logs")
    summary_date = models.DateField()
    summary_time = models.TimeField(null=True, blank=True)
    recipient_email = models.EmailField()
    recipient_emails = models.JSONField(default=list, blank=True)
    cc_emails = models.JSONField(default=list, blank=True)
    subject = models.CharField(max_length=255)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    attempts = models.PositiveSmallIntegerField(default=0)
    sent_at = models.DateTimeField(null=True, blank=True)
    failure_reason = models.TextField(blank=True)
    next_retry_at = models.DateTimeField(null=True, blank=True)
    payload = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-summary_date", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["admin_user", "summary_date", "summary_time"],
                name="unique_daily_summary_email",
            )
        ]

    def __str__(self):
        return f"Daily summary for {self.recipient_email} on {self.summary_date}"
