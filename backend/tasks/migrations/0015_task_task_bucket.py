from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("tasks", "0014_task_task_label"),
    ]

    operations = [
        migrations.AddField(
            model_name="task",
            name="task_bucket",
            field=models.CharField(
                choices=[
                    ("NORMAL", "Tasks"),
                    ("BACKLOG", "Backlog"),
                ],
                default="NORMAL",
                max_length=20,
            ),
        ),
    ]
