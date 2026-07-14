import django.db.models.deletion
from django.db import migrations, models


def seed_work_assignments(apps, schema_editor):
    Task = apps.get_model("tasks", "Task")
    TaskWorkAssignment = apps.get_model("tasks", "TaskWorkAssignment")
    rows = []
    for task in Task.objects.all().iterator():
        backend_ids = set(task.backend_developers.values_list("id", flat=True))
        if task.employee_id:
            backend_ids.add(task.employee_id)
        frontend_ids = set(task.frontend_developers.values_list("id", flat=True))
        tester_ids = set(task.testers.values_list("id", flat=True))
        if task.tester_id:
            tester_ids.add(task.tester_id)
        completed = task.status in {"TESTING_VERIFIED", "COMPLETED", "PRODUCTION_REQUESTED", "PRODUCTION"}
        backend_status = "COMPLETED" if task.testing_requested_at or completed else ("IN_PROGRESS" if task.status == "IN_PROGRESS" else "PENDING")
        frontend_started = task.status in {"FRONTEND_PENDING", "FRONTEND_IN_PROGRESS", "FRONTEND_REOPENED", "PUSHED_TO_TESTING", "TESTING_VERIFIED", "PRODUCTION_REQUESTED", "PRODUCTION"}
        frontend_status = "COMPLETED" if frontend_ids and task.status in {"PUSHED_TO_TESTING", "TESTING_VERIFIED", "PRODUCTION_REQUESTED", "PRODUCTION"} else ("IN_PROGRESS" if frontend_started else "PENDING")
        tester_status = "COMPLETED" if task.testing_status in {"TESTING_VERIFIED", "REOPENED", "BACKEND_REOPENED", "FRONTEND_REOPENED", "FRONTEND_PENDING", "PRODUCTION_REQUESTED", "PRODUCTION"} else ("IN_PROGRESS" if task.testing_status == "IN_PROGRESS" else "PENDING")
        for employee_id in backend_ids:
            rows.append(TaskWorkAssignment(task_id=task.id, employee_id=employee_id, role="BACKEND", status=backend_status, completion_count=1 if backend_status == "COMPLETED" else 0, last_outcome="PUSHED_TO_TESTING" if backend_status == "COMPLETED" else ""))
        for employee_id in frontend_ids:
            rows.append(TaskWorkAssignment(task_id=task.id, employee_id=employee_id, role="FRONTEND", status=frontend_status, completion_count=1 if frontend_status == "COMPLETED" else 0, last_outcome="PUSHED_TO_TESTING" if frontend_status == "COMPLETED" else ""))
        for employee_id in tester_ids:
            rows.append(TaskWorkAssignment(task_id=task.id, employee_id=employee_id, role="TESTER", status=tester_status, completion_count=1 if tester_status == "COMPLETED" else 0, last_outcome=task.testing_status or ""))
    TaskWorkAssignment.objects.bulk_create(rows, ignore_conflicts=True, batch_size=500)


class Migration(migrations.Migration):
    dependencies = [("tasks", "0023_task_comment_chat_rules")]

    operations = [
        migrations.CreateModel(
            name="TaskWorkAssignment",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("role", models.CharField(choices=[("BACKEND", "Backend"), ("FRONTEND", "Frontend"), ("TESTER", "Tester")], max_length=20)),
                ("status", models.CharField(choices=[("PENDING", "Pending"), ("IN_PROGRESS", "In Progress"), ("COMPLETED", "Completed"), ("REOPENED", "Reopened")], default="PENDING", max_length=20)),
                ("completion_count", models.PositiveIntegerField(default=0)),
                ("reopen_count", models.PositiveIntegerField(default=0)),
                ("last_outcome", models.CharField(blank=True, default="", max_length=30)),
                ("started_at", models.DateTimeField(blank=True, null=True)),
                ("completed_at", models.DateTimeField(blank=True, null=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("employee", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="task_work_assignments", to="employees.employeeprofile")),
                ("task", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="work_assignments", to="tasks.task")),
            ],
            options={"ordering": ["role", "employee__user__full_name", "id"]},
        ),
        migrations.CreateModel(
            name="TaskWorkEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("status", models.CharField(choices=[("PENDING", "Pending"), ("IN_PROGRESS", "In Progress"), ("COMPLETED", "Completed"), ("REOPENED", "Reopened")], max_length=20)),
                ("outcome", models.CharField(blank=True, default="", max_length=30)),
                ("cycle_number", models.PositiveIntegerField(default=0)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("assignment", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="events", to="tasks.taskworkassignment")),
                ("changed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="task_work_events", to="accounts.user")),
            ],
            options={"ordering": ["created_at", "id"]},
        ),
        migrations.AddConstraint(model_name="taskworkassignment", constraint=models.UniqueConstraint(fields=("task", "employee", "role"), name="unique_task_employee_work_role")),
        migrations.AddIndex(model_name="taskworkassignment", index=models.Index(fields=["employee", "role", "status"], name="taskwork_emp_role_status_idx")),
        migrations.AddIndex(model_name="taskworkassignment", index=models.Index(fields=["task", "role"], name="taskwork_task_role_idx")),
        migrations.AddIndex(model_name="taskworkevent", index=models.Index(fields=["assignment", "created_at"], name="taskworkevent_assign_time_idx")),
        migrations.RunPython(seed_work_assignments, migrations.RunPython.noop),
    ]
