import logging

from celery import shared_task

from tasks.models import Task
from .models import AdminNotification, Notification
from .push import send_notification_push, send_task_push

logger = logging.getLogger(__name__)


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=True, retry_kwargs={"max_retries": 3})
def send_task_push_async(self, task_id):
    task = Task.objects.select_related("employee", "project").get(pk=task_id)
    send_task_push(task)
    logger.info("Queued web push delivered for task_id=%s.", task_id)


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=True, retry_kwargs={"max_retries": 3})
def send_admin_notification_push_async(self, notification_id):
    notification = AdminNotification.objects.select_related("user", "leave_request", "task").get(pk=notification_id)
    send_notification_push(notification, admin=True)
    logger.info("Queued admin web push delivered for notification_id=%s.", notification_id)


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=True, retry_kwargs={"max_retries": 3})
def send_employee_notification_push_async(self, notification_id):
    notification = Notification.objects.select_related("employee__user", "leave_request", "task").get(pk=notification_id)
    send_notification_push(notification, admin=False)
    logger.info("Queued employee web push delivered for notification_id=%s.", notification_id)
