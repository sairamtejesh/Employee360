from django.db import migrations, models


TASK_STATUS_CHOICES = [
    ("PENDING", "Pending"),
    ("IN_PROGRESS", "In Progress"),
    ("PUSHED_TO_TESTING", "Pushed to Testing"),
    ("REOPENED", "Reopened"),
    ("TESTING_VERIFIED", "Testing Verified"),
    ("PRODUCTION_REQUESTED", "Production Requested"),
    ("PRODUCTION", "Production"),
    ("COMPLETED", "Completed"),
    ("BLOCKED", "Blocked"),
    ("CANCELLED", "Cancelled"),
]


class Migration(migrations.Migration):
    dependencies = [
        ("tasks", "0016_jira_task_workflow"),
    ]

    operations = [
        migrations.AlterField(
            model_name="task",
            name="status",
            field=models.CharField(choices=TASK_STATUS_CHOICES, default="PENDING", max_length=20),
        ),
        migrations.AlterField(
            model_name="task",
            name="testing_status",
            field=models.CharField(blank=True, choices=TASK_STATUS_CHOICES, max_length=20, null=True),
        ),
        migrations.AlterField(
            model_name="emaillog",
            name="email_type",
            field=models.CharField(
                choices=[
                    ("TASK_ASSIGNED", "Task Assigned"),
                    ("TASK_READY_FOR_TESTING", "Task Ready For Testing"),
                    ("TASK_PRODUCTION_REQUEST", "Task Production Request"),
                ],
                max_length=30,
            ),
        ),
    ]
