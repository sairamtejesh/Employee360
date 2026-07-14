from django.utils import timezone

from .models import TaskWorkAssignment, TaskWorkEvent


ROLE_RELATIONS = {
    TaskWorkAssignment.Role.BACKEND: "backend_developers",
    TaskWorkAssignment.Role.FRONTEND: "frontend_developers",
    TaskWorkAssignment.Role.TESTER: "testers",
}


def initial_work_status(task, role):
    if role == TaskWorkAssignment.Role.BACKEND:
        if task.status in {"REOPENED", "BACKEND_REOPENED"}:
            return TaskWorkAssignment.WorkStatus.REOPENED
        if task.status == "IN_PROGRESS":
            return TaskWorkAssignment.WorkStatus.IN_PROGRESS
    elif role == TaskWorkAssignment.Role.FRONTEND:
        if task.status == "FRONTEND_REOPENED":
            return TaskWorkAssignment.WorkStatus.REOPENED
        if task.status == "FRONTEND_IN_PROGRESS":
            return TaskWorkAssignment.WorkStatus.IN_PROGRESS
    elif role == TaskWorkAssignment.Role.TESTER and task.testing_status == "IN_PROGRESS":
        return TaskWorkAssignment.WorkStatus.IN_PROGRESS
    return TaskWorkAssignment.WorkStatus.PENDING


def sync_task_work_assignments(task):
    for role, relation in ROLE_RELATIONS.items():
        employee_ids = set(getattr(task, relation).values_list("id", flat=True))
        if role == TaskWorkAssignment.Role.BACKEND and task.employee_id:
            employee_ids.add(task.employee_id)
        if role == TaskWorkAssignment.Role.TESTER and task.tester_id:
            employee_ids.add(task.tester_id)
        for employee_id in employee_ids:
            TaskWorkAssignment.objects.get_or_create(
                task=task,
                employee_id=employee_id,
                role=role,
                defaults={"status": initial_work_status(task, role)},
            )
        TaskWorkAssignment.objects.filter(task=task, role=role).exclude(employee_id__in=employee_ids).delete()


def update_role_work(task, role, status, changed_by, outcome="", employee_ids=None, increment_completion=False, increment_reopen=False):
    sync_task_work_assignments(task)
    assignments = TaskWorkAssignment.objects.filter(task=task, role=role)
    if employee_ids is not None:
        assignments = assignments.filter(employee_id__in=employee_ids)
    now = timezone.now()
    for assignment in assignments:
        assignment.status = status
        assignment.last_outcome = outcome
        fields = ["status", "last_outcome", "updated_at"]
        if status == TaskWorkAssignment.WorkStatus.IN_PROGRESS and not assignment.started_at:
            assignment.started_at = now
            fields.append("started_at")
        if increment_completion:
            assignment.completion_count += 1
            assignment.completed_at = now
            fields.extend(["completion_count", "completed_at"])
        if increment_reopen:
            assignment.reopen_count += 1
            fields.append("reopen_count")
        assignment.save(update_fields=fields)
        TaskWorkEvent.objects.create(
            assignment=assignment,
            status=status,
            outcome=outcome,
            cycle_number=assignment.completion_count,
            changed_by=changed_by,
        )
    return assignments
