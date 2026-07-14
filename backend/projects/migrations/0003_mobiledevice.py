from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("employees", "0001_initial"),
        ("projects", "0002_pushsubscription"),
    ]

    operations = [
        migrations.CreateModel(
            name="MobileDevice",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("token", models.TextField(unique=True)),
                ("platform", models.CharField(choices=[("ANDROID", "Android")], default="ANDROID", max_length=20)),
                ("device_name", models.CharField(blank=True, max_length=180)),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "employee",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="mobile_devices",
                        to="employees.employeeprofile",
                    ),
                ),
            ],
            options={"ordering": ["-updated_at"]},
        ),
    ]
