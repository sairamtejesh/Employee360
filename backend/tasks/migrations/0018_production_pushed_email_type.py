from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("tasks", "0017_production_workflow"),
    ]

    operations = [
        migrations.AlterField(
            model_name="emaillog",
            name="email_type",
            field=models.CharField(
                choices=[
                    ("TASK_ASSIGNED", "Task Assigned"),
                    ("TASK_READY_FOR_TESTING", "Task Ready For Testing"),
                    ("TASK_PRODUCTION_REQUEST", "Task Production Request"),
                    ("TASK_PRODUCTION_PUSHED", "Task Production Pushed"),
                ],
                max_length=30,
            ),
        ),
    ]
