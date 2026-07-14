from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("cafeteria", "0004_fixed_slot_booking"),
    ]

    operations = [
        migrations.AddField(
            model_name="cafeteriasettings",
            name="break_duration_minutes",
            field=models.PositiveSmallIntegerField(default=5),
        ),
        migrations.AddField(
            model_name="cafeteriasettings",
            name="slot_duration_minutes",
            field=models.PositiveSmallIntegerField(default=40),
        ),
    ]
