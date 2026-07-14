import json
import logging

from django.conf import settings
from django.db.models import Q
from pywebpush import WebPushException, webpush

from .models import PushSubscription

logger = logging.getLogger(__name__)
INVALID_PUSH_STATUS_CODES = {400, 404, 410}
DEFAULT_PUSH_TTL_SECONDS = 60 * 60 * 24 * 7


def push_is_configured():
    return bool(settings.WEB_PUSH_VAPID_PUBLIC_KEY and settings.WEB_PUSH_VAPID_PRIVATE_KEY)


def task_push_payload(task):
    urgent = task.priority in {"HIGH", "URGENT"}
    timestamp = int(task.created_at.timestamp() * 1000) if task.created_at else None
    title = "MyHub urgent task" if urgent else "MyHub task assigned"
    body = f"{task.title}\nPriority: {task.priority.replace('_', ' ').title()}"
    return {
        "title": title,
        "body": body,
        "url": f"/employee/tasks?task={task.id}",
        "tag": f"{'urgent' if urgent else 'task'}-task-{task.id}",
        "task_id": str(task.id),
        "priority": task.priority,
        "due_date": task.due_date.isoformat() if task.due_date else "",
        "alert_style": "incoming_task" if urgent else "standard_task",
        "timestamp": timestamp,
    }


def notification_push_payload(notification, admin=False):
    url = "/admin/notifications" if admin else "/employee/notifications"
    tag = f"{'admin' if admin else 'employee'}-notification-{notification.id}"
    actions = [{"action": "open", "title": "View"}]
    if getattr(notification, "leave_request_id", None):
        if admin:
            url = f"/admin/leave-requests?request={notification.leave_request_id}"
            tag = f"leave-request-{notification.leave_request_id}"
            actions = [
                {"action": "open", "title": "View Request"},
                {"action": "dismiss", "title": "Dismiss"},
            ]
        else:
            url = "/employee/leave-requests"
            tag = f"leave-decision-{notification.leave_request_id}-{notification.id}"
    elif getattr(notification, "task_id", None):
        url = f"/admin/tasks?task={notification.task_id}" if admin else f"/employee/tasks?task={notification.task_id}"
        tag = f"task-notification-{notification.task_id}-{notification.id}"
    elif notification.notification_type == "TEAM_CHAT":
        url = "/admin/chat" if admin else "/employee/chat"
        tag = f"team-chat-{notification.id}"
    elif admin and notification.notification_type == "ATTENDANCE_CORRECTION":
        url = "/admin/attendance"
        tag = f"attendance-correction-{notification.id}"
    elif not admin and notification.title.startswith("Payslip available"):
        url = "/employee/payslips"
        tag = f"payslip-available-{notification.id}"

    return {
        "title": notification.title,
        "body": notification.message,
        "url": url,
        "tag": tag,
        "notification_id": str(notification.id),
        "notification_type": notification.notification_type,
        "leave_request_id": str(notification.leave_request_id or ""),
        "task_id": str(notification.task_id or ""),
        "timestamp": int(notification.created_at.timestamp() * 1000) if notification.created_at else None,
        "actions": actions,
    }


def active_subscriptions_for_user(user):
    employee = getattr(user, "employee_profile", None)
    query = Q(user=user)
    if employee:
        query |= Q(employee=employee)
    return PushSubscription.objects.filter(query, is_active=True).distinct()


def send_push_payload_to_subscriptions(subscriptions, payload, urgent=False):
    if not push_is_configured():
        logger.info("Web push skipped: VAPID keys are not configured.")
        return

    for subscription in subscriptions:
        subscription_info = {
            "endpoint": subscription.endpoint,
            "keys": {
                "p256dh": subscription.p256dh,
                "auth": subscription.auth,
            },
        }
        try:
            webpush(
                subscription_info=subscription_info,
                data=json.dumps(payload),
                vapid_private_key=settings.WEB_PUSH_VAPID_PRIVATE_KEY,
                vapid_claims={"sub": settings.WEB_PUSH_VAPID_SUBJECT},
                ttl=DEFAULT_PUSH_TTL_SECONDS,
                headers={"Urgency": "high" if urgent else "normal"},
                timeout=10,
            )
        except WebPushException as exc:
            logger.exception("Web push failed for push_subscription_id=%s.", subscription.id)
            if getattr(exc.response, "status_code", None) in INVALID_PUSH_STATUS_CODES:
                subscription.is_active = False
                subscription.save(update_fields=["is_active", "updated_at"])


def send_push_to_user(user, payload, urgent=False):
    send_push_payload_to_subscriptions(active_subscriptions_for_user(user), payload, urgent=urgent)


def send_notification_push(notification, admin=False):
    send_push_to_user(notification.user if admin else notification.employee.user, notification_push_payload(notification, admin=admin))


def send_task_push(task):
    payload = task_push_payload(task)
    send_push_to_user(task.employee.user, payload, urgent=task.priority in {"HIGH", "URGENT"})


def send_urgent_task_push(task):
    send_task_push(task)
