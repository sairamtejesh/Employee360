# Generated for leave request notification actions.

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("leave_requests", "0001_initial"),
        ("projects", "0009_alter_adminnotification_notification_type_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="notification",
            name="leave_request",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="notifications", to="leave_requests.leaverequest"),
        ),
        migrations.AddField(
            model_name="adminnotification",
            name="leave_request",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="admin_notifications", to="leave_requests.leaverequest"),
        ),
        migrations.AlterField(
            model_name="notification",
            name="notification_type",
            field=models.CharField(choices=[("TASK_ASSIGNED", "Task Assigned"), ("TASK_UPDATED", "Task Updated"), ("TASK_REOPENED", "Task Reopened"), ("TASK_COMMENT", "Task Comment"), ("LEAVE_REQUEST_APPROVED", "Leave Request Approved"), ("LEAVE_REQUEST_REJECTED", "Leave Request Rejected"), ("PROJECT_ASSIGNED", "Project Assigned"), ("TEAM_ASSIGNED", "Team Assigned"), ("GENERAL", "General")], default="GENERAL", max_length=30),
        ),
        migrations.AlterField(
            model_name="adminnotification",
            name="notification_type",
            field=models.CharField(choices=[("TASK_COMMENT", "Task Comment"), ("TASK_COMPLETED", "Task Completed"), ("TASK_OVERDUE", "Task Overdue"), ("TASK_UPDATED", "Task Updated"), ("LEAVE_REQUEST", "Leave Request"), ("EMPLOYEE_ACTIVITY", "Employee Activity"), ("DAILY_WORK_UPDATE", "Daily Work Update"), ("GENERAL", "General")], default="GENERAL", max_length=30),
        ),
    ]
