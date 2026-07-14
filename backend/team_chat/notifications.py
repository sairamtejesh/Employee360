import logging

from django.db import transaction

from accounts.models import User
from office_work_tracker.realtime import broadcast_to_user
from projects.models import AdminNotification, Notification
from projects.serializers import AdminNotificationSerializer, NotificationSerializer
from projects.tasks import send_admin_notification_push_async, send_employee_notification_push_async

from .presence import is_chat_active


logger = logging.getLogger(__name__)


def message_preview(message):
    if message.content:
        return message.content[:160]
    if message.attachment_name:
        return f"Sent {message.attachment_name}"
    return "Sent an attachment."


def create_chat_notification(user, message):
    if is_chat_active(user.id, message.conversation_id):
        return None
    title = f"New message from {message.sender.full_name}"
    body = message_preview(message)
    if user.role == User.Role.EMPLOYEE and hasattr(user, "employee_profile"):
        notification = Notification.objects.create(
            employee=user.employee_profile,
            title=title,
            message=body,
            notification_type=Notification.NotificationType.TEAM_CHAT,
            chat_conversation_id=message.conversation_id,
            chat_message_id=message.id,
        )
        broadcast_to_user(user.id, "notification.new", NotificationSerializer(notification).data)
        send_employee_notification_push_async.delay(notification.id)
        return notification
    if user.role in {User.Role.ORG_ADMIN, User.Role.ADMIN, User.Role.SUB_ADMIN}:
        notification = AdminNotification.objects.create(
            user=user,
            title=title,
            message=body,
            notification_type=AdminNotification.NotificationType.TEAM_CHAT,
            chat_conversation_id=message.conversation_id,
            chat_message_id=message.id,
        )
        broadcast_to_user(user.id, "notification.new", AdminNotificationSerializer(notification).data)
        send_admin_notification_push_async.delay(notification.id)
        return notification
    return None


def queue_chat_notification(user_id, message_id, conversation_id):
    if is_chat_active(user_id, conversation_id):
        return False
    from .tasks import create_chat_notification_async

    transaction.on_commit(lambda: create_chat_notification_async.delay(user_id, message_id))
    return True
