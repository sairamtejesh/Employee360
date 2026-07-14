from datetime import time

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("cafeteria", "0002_enterprise_cafeteria"),
        ("organizations", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="CafeteriaSettings",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("booking_unlock_time", models.TimeField(default=time(11, 0))),
                ("lunch_start_time", models.TimeField(default=time(12, 0))),
                ("lunch_end_time", models.TimeField(default=time(15, 0))),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("organization", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="cafeteria_settings", to="organizations.organization")),
                ("updated_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="updated_cafeteria_settings", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "verbose_name_plural": "cafeteria settings",
            },
        ),
    ]
