from django.db import migrations, models


def populate_workflow_fields(apps, schema_editor):
    Task = apps.get_model("tasks", "Task")
    through = Task.backend_developers.through
    through.objects.bulk_create(
        [through(task_id=task_id, employeeprofile_id=employee_id) for task_id, employee_id in Task.objects.values_list("id", "employee_id")],
        ignore_conflicts=True,
    )
    for task in Task.objects.exclude(task_label="").iterator():
        task.task_labels = [task.task_label]
        task.save(update_fields=["task_labels"])


class Migration(migrations.Migration):
    dependencies = [("tasks", "0020_frontend_workflow_assignments")]

    operations = [
        migrations.AddField(
            model_name="task",
            name="backend_developers",
            field=models.ManyToManyField(blank=True, related_name="backend_tasks", to="employees.employeeprofile"),
        ),
        migrations.AddField(
            model_name="task",
            name="task_labels",
            field=models.JSONField(blank=True, default=list),
        ),
        migrations.AlterField(
            model_name="task",
            name="status",
            field=models.CharField(choices=[
                ("PENDING", "Pending"), ("IN_PROGRESS", "In Progress"), ("PUSHED_TO_TESTING", "Pushed to Testing"),
                ("REOPENED", "Reopened"), ("BACKEND_REOPENED", "Backend Reopened"), ("FRONTEND_REOPENED", "Frontend Reopened"),
                ("TESTING_VERIFIED", "Testing Verified"), ("FRONTEND_PENDING", "Frontend Pending"),
                ("FRONTEND_IN_PROGRESS", "Frontend In Progress"), ("PRODUCTION_REQUESTED", "Production Requested"),
                ("PRODUCTION", "Production"), ("COMPLETED", "Completed"), ("BLOCKED", "Blocked"), ("CANCELLED", "Cancelled"),
            ], default="PENDING", max_length=20),
        ),
        migrations.AlterField(
            model_name="task",
            name="testing_status",
            field=models.CharField(blank=True, choices=[
                ("PENDING", "Pending"), ("IN_PROGRESS", "In Progress"), ("PUSHED_TO_TESTING", "Pushed to Testing"),
                ("REOPENED", "Reopened"), ("BACKEND_REOPENED", "Backend Reopened"), ("FRONTEND_REOPENED", "Frontend Reopened"),
                ("TESTING_VERIFIED", "Testing Verified"), ("FRONTEND_PENDING", "Frontend Pending"),
                ("FRONTEND_IN_PROGRESS", "Frontend In Progress"), ("PRODUCTION_REQUESTED", "Production Requested"),
                ("PRODUCTION", "Production"), ("COMPLETED", "Completed"), ("BLOCKED", "Blocked"), ("CANCELLED", "Cancelled"),
            ], max_length=20, null=True),
        ),
        migrations.RunPython(populate_workflow_fields, migrations.RunPython.noop),
    ]
