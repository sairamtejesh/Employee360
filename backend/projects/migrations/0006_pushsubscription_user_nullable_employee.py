# Generated for admin and employee web push subscriptions.

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def backfill_push_users(apps, schema_editor):
    PushSubscription = apps.get_model("projects", "PushSubscription")
    for subscription in PushSubscription.objects.select_related("employee__user"):
        if subscription.employee_id and subscription.employee.user_id:
            subscription.user_id = subscription.employee.user_id
            subscription.save(update_fields=["user"])


class Migration(migrations.Migration):

    dependencies = [
        ("projects", "0005_adminnotification"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AlterField(
            model_name="pushsubscription",
            name="employee",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="push_subscriptions", to="employees.employeeprofile"),
        ),
        migrations.AddField(
            model_name="pushsubscription",
            name="user",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="push_subscriptions", to=settings.AUTH_USER_MODEL),
        ),
        migrations.RunPython(backfill_push_users, migrations.RunPython.noop),
    ]
