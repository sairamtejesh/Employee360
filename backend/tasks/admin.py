from django.contrib import admin

from .models import DailySummaryEmailLog, DailySummarySettings, Task, TaskAssignmentEmailLog, TaskComment


@admin.register(DailySummarySettings)
class DailySummarySettingsAdmin(admin.ModelAdmin):
    list_display = ["organization", "enabled", "send_time", "updated_by", "updated_at"]
    list_filter = ["enabled", "send_time"]
    search_fields = ["organization__name", "recipient_emails", "cc_emails"]


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ["title", "employee", "priority", "status", "due_date", "assigned_by"]
    list_filter = ["priority", "status", "due_date"]
    search_fields = ["title", "description", "employee__user__full_name"]


@admin.register(TaskComment)
class TaskCommentAdmin(admin.ModelAdmin):
    list_display = ["task", "commented_by", "recipient", "status", "is_read", "created_at"]
    list_filter = ["status", "is_read"]


@admin.register(TaskAssignmentEmailLog)
class TaskAssignmentEmailLogAdmin(admin.ModelAdmin):
    list_display = ["task", "recipient", "sender", "status", "attempts", "sent_at", "next_retry_at"]
    list_filter = ["status", "created_at"]
    search_fields = ["task__title", "recipient", "sender", "last_error"]


@admin.register(DailySummaryEmailLog)
class DailySummaryEmailLogAdmin(admin.ModelAdmin):
    list_display = ["summary_date", "recipient_email", "admin_user", "status", "attempts", "sent_at"]
    list_filter = ["status", "summary_date"]
    search_fields = ["recipient_email", "recipient_emails", "cc_emails", "subject", "admin_user__email"]
