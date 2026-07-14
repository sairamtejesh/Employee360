from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("work_updates", "0001_initial"),
    ]

    operations = [
        migrations.AddIndex(
            model_name="dailyworkupdate",
            index=models.Index(fields=["employee", "-work_date", "-created_at"], name="workupd_emp_date_created_idx"),
        ),
        migrations.AddIndex(
            model_name="dailyworkupdate",
            index=models.Index(fields=["work_date", "status"], name="workupd_date_status_idx"),
        ),
        migrations.AddIndex(
            model_name="dailyworkupdate",
            index=models.Index(fields=["task", "work_date"], name="workupd_task_date_idx"),
        ),
    ]
