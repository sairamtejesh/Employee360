from django.db import migrations, models


def seed_existing_cc_emails(apps, schema_editor):
    from django.conf import settings

    DailySummarySettings = apps.get_model("tasks", "DailySummarySettings")
    cc_emails = [email for email in getattr(settings, "DEFAULT_NOTIFICATION_CC", []) if email]
    if cc_emails:
        DailySummarySettings.objects.filter(cc_emails=[]).update(cc_emails=cc_emails)


class Migration(migrations.Migration):

    dependencies = [
        ("tasks", "0007_dailysummarysettings"),
    ]

    operations = [
        migrations.AddField(
            model_name="dailysummarysettings",
            name="cc_emails",
            field=models.JSONField(blank=True, default=list),
        ),
        migrations.AddField(
            model_name="dailysummaryemaillog",
            name="cc_emails",
            field=models.JSONField(blank=True, default=list),
        ),
        migrations.AddField(
            model_name="dailysummaryemaillog",
            name="recipient_emails",
            field=models.JSONField(blank=True, default=list),
        ),
        migrations.RunPython(seed_existing_cc_emails, migrations.RunPython.noop),
    ]
