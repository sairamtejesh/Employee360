from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("tasks", "0013_task_testing_status"),
    ]

    operations = [
        migrations.AddField(
            model_name="task",
            name="task_label",
            field=models.CharField(
                blank=True,
                choices=[
                    ("FRONTEND", "Frontend"),
                    ("BACKEND", "Backend"),
                    ("MOBILE_APP", "Mobile App"),
                ],
                default="",
                max_length=20,
            ),
        ),
    ]
