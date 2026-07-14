from django.db import migrations, models
from django.db.models import Q


class Migration(migrations.Migration):
    dependencies = [
        ("leave_requests", "0001_initial"),
    ]

    operations = [
        migrations.AddIndex(
            model_name="leaverequest",
            index=models.Index(fields=["employee", "status", "start_date", "end_date"], name="leave_emp_status_dates_idx"),
        ),
        migrations.AddIndex(
            model_name="leaverequest",
            index=models.Index(fields=["status", "request_type", "-created_at"], name="leave_status_type_created_idx"),
        ),
        migrations.AddIndex(
            model_name="leaverequest",
            index=models.Index(fields=["employee", "start_date"], name="leave_emp_start_idx", condition=Q(status="PENDING")),
        ),
    ]
