from datetime import time

from django.db import migrations, models


def clear_old_cafeteria_bookings(apps, schema_editor):
    CafeteriaBookingParticipant = apps.get_model("cafeteria", "CafeteriaBookingParticipant")
    CafeteriaBooking = apps.get_model("cafeteria", "CafeteriaBooking")
    CafeteriaSettings = apps.get_model("cafeteria", "CafeteriaSettings")
    CafeteriaBookingParticipant.objects.all().delete()
    CafeteriaBooking.objects.all().delete()
    CafeteriaSettings.objects.all().delete()


class Migration(migrations.Migration):
    atomic = False

    dependencies = [
        ("cafeteria", "0003_cafeteria_settings"),
    ]

    operations = [
        migrations.RunPython(clear_old_cafeteria_bookings, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="cafeteriasettings",
            name="lunch_end_time",
            field=models.TimeField(default=time(15, 30)),
        ),
        migrations.AlterField(
            model_name="cafeteriatable",
            name="status",
            field=models.CharField(choices=[("ACTIVE", "Active"), ("INACTIVE", "Inactive")], default="ACTIVE", max_length=20),
        ),
        migrations.AddConstraint(
            model_name="cafeteriabooking",
            constraint=models.UniqueConstraint(
                condition=models.Q(booking_status="BOOKED"),
                fields=("booked_by", "table", "booking_date", "start_time"),
                name="cafe_booking_unique_user_table_slot",
            ),
        ),
    ]
