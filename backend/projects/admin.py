from django.contrib import admin

from .models import AdminNotification, Notification, Project, Team, TeamMember


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ["code", "name", "client_name", "status", "priority", "start_date", "end_date"]
    list_filter = ["status", "priority"]
    search_fields = ["code", "name", "client_name"]


@admin.register(Team)
class TeamAdmin(admin.ModelAdmin):
    list_display = ["name", "project", "team_type", "team_size", "lead"]
    list_filter = ["team_type"]
    search_fields = ["name", "project__name", "project__code"]


@admin.register(TeamMember)
class TeamMemberAdmin(admin.ModelAdmin):
    list_display = ["team", "employee", "role_type", "allocation_percentage"]
    list_filter = ["role_type"]
    search_fields = ["team__name", "employee__user__full_name"]


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ["title", "employee", "notification_type", "is_read", "created_at"]
    list_filter = ["notification_type", "is_read"]
    search_fields = ["title", "employee__user__full_name"]


@admin.register(AdminNotification)
class AdminNotificationAdmin(admin.ModelAdmin):
    list_display = ["title", "user", "notification_type", "is_read", "created_at"]
    list_filter = ["notification_type", "is_read"]
    search_fields = ["title", "user__email", "user__full_name"]
