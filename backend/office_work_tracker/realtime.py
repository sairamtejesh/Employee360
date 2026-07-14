import logging

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

logger = logging.getLogger(__name__)


def user_group(user_id):
    return f"user_{user_id}"


def broadcast(group, event_type, payload):
    channel_layer = get_channel_layer()
    if not channel_layer:
        logger.warning("Realtime event skipped because the channel layer is unavailable.")
        return
    try:
        async_to_sync(channel_layer.group_send)(
            group,
            {
                "type": "realtime.event",
                "event": event_type,
                "payload": payload,
            },
        )
    except Exception:
        logger.exception("Realtime broadcast failed for group=%s event=%s.", group, event_type)


def broadcast_to_user(user_id, event_type, payload):
    broadcast(user_group(user_id), event_type, payload)


def broadcast_to_admins(event_type, payload):
    broadcast("admins", event_type, payload)


def broadcast_presence(payload):
    broadcast_to_admins("presence.update", payload)
    broadcast("employees", "presence.update", payload)


def broadcast_dashboard(payload=None):
    broadcast_to_admins("dashboard.update", payload or {})


def broadcast_task_event(task, action, payload):
    task_payload = {"action": action, **payload}
    if task.employee_id:
        broadcast_to_user(task.employee.user_id, "task.update", task_payload)
    broadcast_to_admins("task.update", task_payload)
    broadcast_dashboard({"source": "task", "task_id": task.id, "action": action})
