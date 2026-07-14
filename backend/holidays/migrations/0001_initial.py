import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = [
        ("organizations", "0002_performance_indexes"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.CreateModel(
            name="Holiday",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=150)),
                ("date", models.DateField()),
                ("holiday_type", models.CharField(choices=[("NATIONAL", "National Holiday"), ("FESTIVAL", "Festival"), ("COMPANY", "Company Holiday"), ("OPTIONAL", "Optional Holiday"), ("OTHER", "Other")], default="COMPANY", max_length=20)),
                ("color", models.CharField(choices=[("EMERALD", "Emerald"), ("BLUE", "Blue"), ("VIOLET", "Violet"), ("AMBER", "Amber"), ("ROSE", "Rose"), ("CYAN", "Cyan")], default="EMERALD", max_length=20)),
                ("description", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="created_holidays", to=settings.AUTH_USER_MODEL)),
                ("organization", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="holidays", to="organizations.organization")),
            ],
            options={
                "ordering": ["date", "title"],
                "constraints": [models.UniqueConstraint(fields=("organization", "date", "title"), name="unique_org_holiday_date_title")],
                "indexes": [models.Index(fields=["organization", "date"], name="holiday_org_date_idx")],
            },
        ),
    ]
