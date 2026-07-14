import logging
import time

from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from .context_builder import build_employee_context
from .models import Conversation, Message
from .prompts import build_system_prompt
from .providers import get_ai_provider
from .providers.base_provider import AIProviderUnavailable
from .providers.offline_provider import OfflineProvider
from .utils import OFF_TOPIC_RESPONSE, asks_for_private_data, is_work_related

logger = logging.getLogger(__name__)


def employee_conversations(employee):
    return Conversation.objects.filter(employee=employee).prefetch_related("messages")


def create_conversation(employee, title="New chat"):
    return Conversation.objects.create(employee=employee, title=title[:120] or "New chat")


def title_from_message(message):
    text = " ".join((message or "").split())
    return (text[:54] + "...") if len(text) > 57 else (text or "New chat")


def rate_limit_employee(employee_id):
    key = f"employee-copilot-rate:{employee_id}"
    count = cache.get(key, 0)
    if count >= 20:
        return False
    cache.set(key, count + 1, 60)
    return True


def build_messages(employee, conversation, user_message):
    context = build_employee_context(employee, user_message)
    system_prompt = build_system_prompt(context)
    history = conversation.messages.exclude(role=Message.Role.SYSTEM).order_by("-created_at", "-id")[:12]
    ordered_history = reversed(list(history))
    messages = [{"role": "system", "content": system_prompt}]
    messages.extend({"role": item.role, "content": item.content} for item in ordered_history)
    messages.append({"role": "user", "content": user_message})
    return messages


@transaction.atomic
def prepare_chat(employee, user_message, conversation_id=None):
    if conversation_id:
        conversation = Conversation.objects.select_for_update().get(id=conversation_id, employee=employee)
    else:
        conversation = create_conversation(employee, title_from_message(user_message))
    user = Message.objects.create(conversation=conversation, role=Message.Role.USER, content=user_message)
    if conversation.title == "New chat":
        conversation.title = title_from_message(user_message)
        conversation.save(update_fields=["title", "updated_at"])
    return conversation, user


def save_assistant_message(conversation, content, token_usage=None):
    message = Message.objects.create(
        conversation=conversation,
        role=Message.Role.ASSISTANT,
        content=content,
        token_usage=token_usage or {},
    )
    conversation.updated_at = timezone.now()
    conversation.save(update_fields=["updated_at"])
    return message


def stream_chat_response(employee, conversation, user_message):
    start = time.monotonic()
    provider_name = "guardrail"
    model = ""
    if not is_work_related(user_message):
        save_assistant_message(conversation, OFF_TOPIC_RESPONSE, {"provider": provider_name})
        yield OFF_TOPIC_RESPONSE
        return
    if asks_for_private_data(user_message):
        response = "I can't share passwords, keys, OTPs, secrets, or another employee's confidential salary or payslip data. I can help with your own Employee360 information or guide you to the right section."
        save_assistant_message(conversation, response, {"provider": provider_name})
        yield response
        return

    messages = build_messages(employee, conversation, user_message)
    try:
        provider = get_ai_provider()
        provider_name = provider.provider_name
        model = getattr(provider, "model", "")
        chunks = []
        for chunk in provider.stream(messages):
            chunks.append(chunk)
            yield chunk
        content = "".join(chunks).strip() or "I couldn't find that information."
        save_assistant_message(conversation, content, {"provider": provider_name, "model": model})
    except AIProviderUnavailable as exc:
        logger.warning("Employee Copilot provider unavailable", extra={"employee_id": employee.id, "conversation_id": conversation.id, "provider": provider_name, "model": model, "error": str(exc)})
        fallback_provider = OfflineProvider()
        provider_name = fallback_provider.provider_name
        model = fallback_provider.model
        response = fallback_provider.complete(messages).content
        save_assistant_message(conversation, response, {"provider": provider_name, "model": model, "fallback_from": str(exc)})
        yield response
    except Exception as exc:
        logger.exception("Employee Copilot failed", extra={"employee_id": employee.id, "conversation_id": conversation.id, "provider": provider_name, "model": model})
        fallback = "Employee Copilot is temporarily unavailable. Please try again in a moment."
        save_assistant_message(conversation, fallback, {"provider": provider_name, "model": model, "error": str(exc)})
        yield fallback
    finally:
        latency_ms = int((time.monotonic() - start) * 1000)
        logger.info("Employee Copilot response", extra={"employee_id": employee.id, "conversation_id": conversation.id, "latency_ms": latency_ms, "provider": provider_name, "model": model})
