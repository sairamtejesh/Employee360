import logging

from celery import shared_task

from accounts.models import User

from .models import ChatMessage
from .notifications import create_chat_notification
from .presence import is_chat_active


logger = logging.getLogger(__name__)


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=True, retry_kwargs={"max_retries": 3})
def create_chat_notification_async(self, user_id, message_id):
    message = ChatMessage.objects.select_related("sender", "conversation").get(pk=message_id)
    if is_chat_active(user_id, message.conversation_id):
        logger.info("Chat notification suppressed for active conversation user_id=%s conversation_id=%s.", user_id, message.conversation_id)
        return "suppressed"
    user = User.objects.select_related("employee_profile").get(pk=user_id)
    create_chat_notification(user, message)
    return "created"
