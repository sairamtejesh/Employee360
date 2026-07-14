from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("tasks", "0012_testing_email_log_type"),
    ]

    operations = [
        migrations.AddField(
            model_name="task",
            name="testing_status",
            field=models.CharField(
                blank=True,
                choices=[
                    ("PENDING", "Pending"),
                    ("IN_PROGRESS", "In Progress"),
                    ("COMPLETED", "Completed"),
                    ("BLOCKED", "Blocked"),
                    ("CANCELLED", "Cancelled"),
                ],
                max_length=20,
                null=True,
            ),
        ),
    ]
