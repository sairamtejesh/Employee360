from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("organizations", "0001_initial"),
    ]

    operations = [
        migrations.AddIndex(
            model_name="organization",
            index=models.Index(fields=["status", "-created_at"], name="org_status_created_idx"),
        ),
        migrations.AddIndex(
            model_name="organization",
            index=models.Index(fields=["plan", "status"], name="org_plan_status_idx"),
        ),
    ]
