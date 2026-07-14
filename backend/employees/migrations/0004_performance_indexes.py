from django.db import migrations, models
from django.db.models import Q


class Migration(migrations.Migration):
    dependencies = [
        ("employees", "0003_employeeactivitylog_employeesessionlog"),
    ]

    operations = [
        migrations.AddIndex(
            model_name="employeeprofile",
            index=models.Index(fields=["department", "-created_at"], name="employee_dept_created_idx"),
        ),
        migrations.AddIndex(
            model_name="employeeprofile",
            index=models.Index(fields=["presence_status", "last_active_at"], name="employee_presence_seen_idx"),
        ),
        migrations.AddIndex(
            model_name="otpverification",
            index=models.Index(fields=["employee", "is_used", "-created_at"], name="empotp_employee_used_idx"),
        ),
        migrations.AddIndex(
            model_name="employeesessionlog",
            index=models.Index(fields=["employee", "is_active"], name="empsession_emp_active_idx", condition=Q(is_active=True)),
        ),
        migrations.AddIndex(
            model_name="employeesessionlog",
            index=models.Index(fields=["employee", "-login_at"], name="empsession_emp_login_idx"),
        ),
    ]
