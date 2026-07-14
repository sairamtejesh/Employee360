from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("projects", "0010_leave_request_notifications"),
    ]

    operations = [
        migrations.AddIndex(
            model_name="project",
            index=models.Index(fields=["status", "-created_at"], name="project_status_created_idx"),
        ),
        migrations.AddIndex(
            model_name="project",
            index=models.Index(fields=["created_by", "status"], name="project_creator_status_idx"),
        ),
        migrations.AddIndex(
            model_name="team",
            index=models.Index(fields=["project", "team_type"], name="team_project_type_idx"),
        ),
        migrations.AddIndex(
            model_name="teammember",
            index=models.Index(fields=["employee", "team"], name="teammember_employee_team_idx"),
        ),
        migrations.AddIndex(
            model_name="notification",
            index=models.Index(fields=["employee", "is_read", "-created_at"], name="notif_emp_read_created_idx"),
        ),
        migrations.AddIndex(
            model_name="adminnotification",
            index=models.Index(fields=["user", "is_read", "-created_at"], name="admnotif_user_read_idx"),
        ),
        migrations.AddIndex(
            model_name="pushsubscription",
            index=models.Index(fields=["user", "is_active"], name="push_user_active_idx"),
        ),
        migrations.AddIndex(
            model_name="pushsubscription",
            index=models.Index(fields=["employee", "is_active"], name="push_employee_active_idx"),
        ),
    ]
