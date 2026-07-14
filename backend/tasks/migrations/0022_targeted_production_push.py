from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [("tasks", "0021_multi_labels_backend_reopen")]

    operations = [
        migrations.AddField(model_name="task", name="backend_production_requested_at", field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name="task", name="backend_production_requested_by", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="backend_production_requested_tasks", to="accounts.user")),
        migrations.AddField(model_name="task", name="backend_production_pushed_at", field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name="task", name="backend_production_pushed_by", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="backend_production_pushed_tasks", to="accounts.user")),
        migrations.AddField(model_name="task", name="frontend_production_requested_at", field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name="task", name="frontend_production_requested_by", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="frontend_production_requested_tasks", to="accounts.user")),
        migrations.AddField(model_name="task", name="frontend_production_pushed_at", field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name="task", name="frontend_production_pushed_by", field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="frontend_production_pushed_tasks", to="accounts.user")),
        migrations.AlterField(
            model_name="emaillog",
            name="email_type",
            field=models.CharField(
                choices=[
                    ("TASK_ASSIGNED", "Task Assigned"),
                    ("TASK_READY_FOR_TESTING", "Task Ready For Testing"),
                    ("TASK_PRODUCTION_REQUEST", "Task Production Request"),
                    ("TASK_PRODUCTION_PUSHED", "Task Production Pushed"),
                    ("TASK_FRONTEND_PRODUCTION_REQUEST", "Frontend Production Request"),
                    ("TASK_FRONTEND_PRODUCTION_PUSHED", "Frontend Production Pushed"),
                ],
                max_length=40,
            ),
        ),
    ]
