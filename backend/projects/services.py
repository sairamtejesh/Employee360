from tasks.models import Task


OPEN_TASK_STATUSES = [Task.Status.PENDING, Task.Status.IN_PROGRESS, Task.Status.PUSHED_TO_TESTING, Task.Status.REOPENED, Task.Status.BLOCKED]
DELIVERY_TASK_STATUSES = [
    Task.Status.PENDING,
    Task.Status.IN_PROGRESS,
    Task.Status.PUSHED_TO_TESTING,
    Task.Status.REOPENED,
    Task.Status.BLOCKED,
    Task.Status.TESTING_VERIFIED,
    Task.Status.COMPLETED,
]


def clamp_score(value):
    return max(0, min(100, round(value, 1)))


def project_performance_score(project, counts):
    total = counts.get("delivery_tasks", 0)
    if total <= 0:
        return 100 if project.status == project.Status.COMPLETED else 0

    completed = counts.get("completed_tasks", 0)
    pending = counts.get("pending_tasks", 0)
    in_progress = counts.get("in_progress_tasks", 0)
    blocked = counts.get("blocked_tasks", 0)
    overdue = counts.get("overdue_tasks", 0)

    completion_rate = (completed / total) * 100
    progress_rate = ((completed * 100) + (in_progress * 55) + (pending * 20)) / total
    overdue_rate = (overdue / total) * 100
    blocked_rate = (blocked / total) * 100
    on_time_score = max(0, 100 - overdue_rate)

    status_adjustment = {
        project.Status.COMPLETED: 5,
        project.Status.ON_HOLD: -10,
        project.Status.CANCELLED: -100,
    }.get(project.status, 0)

    score = (
        completion_rate * 0.65
        + progress_rate * 0.25
        + on_time_score * 0.10
        - blocked_rate * 0.20
        - overdue_rate * 0.20
        + status_adjustment
    )
    return clamp_score(score)


def project_health_label(score):
    if score >= 75:
        return "Healthy"
    if score >= 45:
        return "At Risk"
    return "Critical"
