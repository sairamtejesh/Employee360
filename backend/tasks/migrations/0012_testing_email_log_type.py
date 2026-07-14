# Generated for task testing notification emails.

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("tasks", "0011_task_task_type"),
    ]

    operations = [
        migrations.AlterField(
            model_name="emaillog",
            name="email_type",
            field=models.CharField(
                choices=[
                    ("TASK_ASSIGNED", "Task Assigned"),
                    ("TASK_READY_FOR_TESTING", "Task Ready For Testing"),
                ],
                max_length=30,
            ),
        ),
    ]
