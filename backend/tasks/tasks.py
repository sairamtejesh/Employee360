from celery import shared_task
from django.utils import timezone

from .email_notifications import (
    MAX_TASK_EMAIL_ATTEMPTS,
    queue_daily_summary_emails as create_daily_summary_logs,
    queue_due_daily_summary_emails as create_due_daily_summary_logs,
    send_assignment_email_log,
    send_daily_summary_email_log,
    send_production_pushed_email_log,
    send_production_request_email_log,
    send_testing_email_log,
)
from .models import DailySummaryEmailLog, EmailLog


@shared_task
def send_task_assignment_email_async(log_id):
    log = EmailLog.objects.select_related(
        "task",
        "task__employee__user",
        "task__employee__user__organization",
        "task__assigned_by",
    ).get(id=log_id)
    delivered = send_assignment_email_log(log)
    if not delivered and log.attempts < MAX_TASK_EMAIL_ATTEMPTS:
        countdown = max(int((log.next_retry_at - timezone.now()).total_seconds()), 30) if log.next_retry_at else 60
        send_task_assignment_email_async.apply_async(args=[log.id], countdown=countdown)
    return delivered


@shared_task
def send_task_testing_email_async(log_id):
    log = EmailLog.objects.select_related(
        "task",
        "task__employee__user",
        "task__tester__user",
        "task__tester__user__organization",
    ).get(id=log_id)
    delivered = send_testing_email_log(log)
    if not delivered and log.attempts < MAX_TASK_EMAIL_ATTEMPTS:
        countdown = max(int((log.next_retry_at - timezone.now()).total_seconds()), 30) if log.next_retry_at else 60
        send_task_testing_email_async.apply_async(args=[log.id], countdown=countdown)
    return delivered


@shared_task
def send_task_production_request_email_async(log_id):
    log = EmailLog.objects.select_related(
        "task",
        "task__employee__user",
        "task__employee__user__organization",
        "task__tester__user",
    ).get(id=log_id)
    delivered = send_production_request_email_log(log)
    if not delivered and log.attempts < MAX_TASK_EMAIL_ATTEMPTS:
        countdown = max(int((log.next_retry_at - timezone.now()).total_seconds()), 30) if log.next_retry_at else 60
        send_task_production_request_email_async.apply_async(args=[log.id], countdown=countdown)
    return delivered


@shared_task
def send_task_production_pushed_email_async(log_id):
    log = EmailLog.objects.select_related(
        "task",
        "task__employee__user",
        "task__tester__user",
        "task__tester__user__organization",
    ).get(id=log_id)
    delivered = send_production_pushed_email_log(log)
    if not delivered and log.attempts < MAX_TASK_EMAIL_ATTEMPTS:
        countdown = max(int((log.next_retry_at - timezone.now()).total_seconds()), 30) if log.next_retry_at else 60
        send_task_production_pushed_email_async.apply_async(args=[log.id], countdown=countdown)
    return delivered


@shared_task
def retry_failed_task_assignment_emails():
    logs = EmailLog.objects.filter(
        status=EmailLog.Status.FAILED,
        attempts__lt=MAX_TASK_EMAIL_ATTEMPTS,
        next_retry_at__lte=timezone.now(),
    )
    count = 0
    for log in logs:
        send_task_assignment_email_async.delay(log.id)
        count += 1
    return count


@shared_task(name="tasks.tasks.queue_daily_summary_emails")
def queue_daily_summary_emails():
    return len(create_daily_summary_logs(timezone.localdate()))


@shared_task(name="tasks.tasks.queue_due_daily_summary_emails")
def queue_due_daily_summary_emails():
    return len(create_due_daily_summary_logs())


@shared_task
def send_daily_summary_email_async(log_id):
    log = DailySummaryEmailLog.objects.select_related("admin_user", "admin_user__organization").get(id=log_id)
    return send_daily_summary_email_log(log)
