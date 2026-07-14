from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("tasks", "0008_summary_cc_and_grouped_recipients"),
    ]

    operations = [
        migrations.AddField(
            model_name="dailysummaryemaillog",
            name="summary_time",
            field=models.TimeField(blank=True, null=True),
        ),
        migrations.RemoveConstraint(
            model_name="dailysummaryemaillog",
            name="unique_daily_summary_email",
        ),
        migrations.AddConstraint(
            model_name="dailysummaryemaillog",
            constraint=models.UniqueConstraint(
                fields=("admin_user", "summary_date", "summary_time"),
                name="unique_daily_summary_email",
            ),
        ),
    ]
