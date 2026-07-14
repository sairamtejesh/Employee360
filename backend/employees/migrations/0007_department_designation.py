import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def seed_default_departments(apps, schema_editor):
    Organization = apps.get_model("organizations", "Organization")
    Department = apps.get_model("employees", "Department")
    Designation = apps.get_model("employees", "Designation")
    defaults = [("IT", "IT"), ("Sales", "SALES"), ("Marketing", "MARKETING")]
    for organization in Organization.objects.all():
        for name, team in defaults:
            department, _ = Department.objects.get_or_create(
                organization=organization,
                name=name,
                defaults={"team": team, "is_active": True},
            )
            Designation.objects.get_or_create(
                organization=organization,
                department=department,
                name=name,
                defaults={"is_active": True},
            )


class Migration(migrations.Migration):
    dependencies = [
        ("employees", "0006_employeeprofile_probation_period_weeks"),
        ("organizations", "0002_performance_indexes"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Department",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=100)),
                ("team", models.CharField(choices=[("IT", "IT"), ("SALES", "Sales"), ("MARKETING", "Marketing")], default="IT", max_length=20)),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="created_employee_departments", to=settings.AUTH_USER_MODEL)),
                ("organization", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="employee_departments", to="organizations.organization")),
            ],
            options={"ordering": ["name"]},
        ),
        migrations.CreateModel(
            name="Designation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=100)),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="created_employee_designations", to=settings.AUTH_USER_MODEL)),
                ("department", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="designations", to="employees.department")),
                ("organization", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="employee_designations", to="organizations.organization")),
            ],
            options={"ordering": ["department__name", "name"]},
        ),
        migrations.AddConstraint(
            model_name="department",
            constraint=models.UniqueConstraint(fields=("organization", "name"), name="employee_department_org_name_unique"),
        ),
        migrations.AddConstraint(
            model_name="designation",
            constraint=models.UniqueConstraint(fields=("organization", "department", "name"), name="employee_designation_org_dept_name_unique"),
        ),
        migrations.RunPython(seed_default_departments, migrations.RunPython.noop),
    ]
