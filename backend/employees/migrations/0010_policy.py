from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("employees", "0009_employeeprofile_profile_picture"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("organizations", "0002_performance_indexes"),
    ]

    operations = [
        migrations.CreateModel(
            name="Policy",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=160)),
                ("category", models.CharField(choices=[("HR", "HR Policy"), ("ATTENDANCE", "Attendance"), ("LEAVE", "Leave & WFH"), ("SECURITY", "Security"), ("PAYROLL", "Payroll"), ("GENERAL", "General")], default="HR", max_length=30)),
                ("summary", models.CharField(blank=True, max_length=280)),
                ("content", models.TextField()),
                ("attachment", models.FileField(blank=True, upload_to="policies/%Y/%m/")),
                ("is_active", models.BooleanField(default=True)),
                ("published_on", models.DateField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="created_policies", to=settings.AUTH_USER_MODEL)),
                ("organization", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="policies", to="organizations.organization")),
            ],
            options={
                "ordering": ["-published_on", "-updated_at", "title"],
                "indexes": [
                    models.Index(fields=["organization", "is_active", "-published_on"], name="policy_org_active_pub_idx"),
                    models.Index(fields=["organization", "category"], name="policy_org_category_idx"),
                ],
            },
        ),
    ]
