from django.conf import settings
from django.db import transaction
from django.db.models import Count, IntegerField, Max, OuterRef, Prefetch, Q, Subquery, Value
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.views import APIView

from accounts.models import User
from accounts.permissions import IsAdminUserRole, IsEmployeeUserRole
from office_work_tracker.realtime import broadcast_to_user
from office_work_tracker.responses import api_response
from office_work_tracker.privacy import exclude_hidden_control_users, is_hidden_control_user
from .models import ChatConversation, ChatMessage, ChatMessageVisibility, ChatParticipant
from .notifications import queue_chat_notification
from .serializers import ChatConversationSerializer, ChatMessageSerializer, ChatUserSerializer, user_payload


class IsChatUser(IsAdminUserRole):
    def has_permission(self, request, view):
        if is_hidden_control_user(getattr(request, "user", None)):
            return False
        return IsAdminUserRole().has_permission(request, view) or IsEmployeeUserRole().has_permission(request, view)


def scoped_users(request):
    users = User.objects.select_related("employee_profile").filter(
        organization=request.user.organization,
        is_active=True,
        role__in=[User.Role.ORG_ADMIN, User.Role.ADMIN, User.Role.SUB_ADMIN, User.Role.EMPLOYEE],
    )
    return exclude_hidden_control_users(users)


def conversation_queryset(request):
    latest_messages = ChatMessage.objects.filter(conversation=OuterRef("pk")).order_by("-created_at", "-id")
    participant_state = ChatParticipant.objects.filter(conversation=OuterRef("pk"), user=request.user)
    unread_messages = ChatMessage.objects.filter(conversation=OuterRef("pk")).exclude(sender=request.user).exclude(
        visibility_overrides__user=request.user
    ).filter(
        id__gt=Coalesce(OuterRef("current_user_last_read_id"), Value(0)),
    ).values("conversation").annotate(total=Count("id")).values("total")
    return ChatConversation.objects.filter(participants__user=request.user, participants__is_archived=False).exclude(
        participants__user__email__iexact=settings.BUILTIN_MYHUB_ADMIN_EMAIL
    ).select_related("organization").annotate(
        last_message_at=Max("messages__created_at"),
        latest_message_id=Subquery(latest_messages.values("id")[:1]),
        current_user_last_read_id=Subquery(participant_state.values("last_read_message_id")[:1]),
        unread_count_value=Coalesce(Subquery(unread_messages[:1]), Value(0), output_field=IntegerField()),
    ).prefetch_related(
        Prefetch("participants", queryset=ChatParticipant.objects.select_related("user", "user__employee_profile")),
    ).distinct()


class ChatUserSearchView(APIView):
    permission_classes = [IsChatUser]

    def get(self, request):
        query = (request.query_params.get("q") or "").strip()
        users = scoped_users(request).exclude(id=request.user.id)
        if query:
            users = users.filter(
                Q(full_name__icontains=query)
                | Q(email__icontains=query)
                | Q(employee_profile__c_code__icontains=query)
                | Q(employee_profile__designation__icontains=query)
                | Q(employee_profile__department__icontains=query)
            )
        users = users.order_by("full_name", "email")[:30]
        return api_response(True, "Chat users fetched.", ChatUserSerializer(users, many=True).data)


class ChatConversationListCreateView(APIView):
    permission_classes = [IsChatUser]

    def get(self, request):
        conversations = list(conversation_queryset(request).order_by("-last_message_at", "-updated_at")[:60])
        latest_by_id = {
            message.id: message
            for message in ChatMessage.objects.filter(id__in=[item.latest_message_id for item in conversations if item.latest_message_id]).select_related(
                "sender", "sender__employee_profile"
            )
        }
        for conversation in conversations:
            conversation.latest_message = [latest_by_id[conversation.latest_message_id]] if conversation.latest_message_id in latest_by_id else []
        return api_response(True, "Conversations fetched.", ChatConversationSerializer(conversations, many=True, context={"request": request}).data)

    @transaction.atomic
    def post(self, request):
        target = get_object_or_404(scoped_users(request), id=request.data.get("user_id"))
        existing = ChatConversation.objects.filter(
            conversation_type=ChatConversation.ConversationType.DIRECT,
            participants__user=request.user,
        ).filter(participants__user=target).distinct().first()
        if existing:
            conversation = existing
            ChatParticipant.objects.filter(conversation=conversation, user=request.user).update(is_archived=False, archived_at=None)
        else:
            conversation = ChatConversation.objects.create(organization=request.user.organization, created_by=request.user)
            ChatParticipant.objects.bulk_create([
                ChatParticipant(conversation=conversation, user=request.user),
                ChatParticipant(conversation=conversation, user=target),
            ])
        conversation = conversation_queryset(request).get(id=conversation.id)
        return api_response(True, "Conversation ready.", ChatConversationSerializer(conversation, context={"request": request}).data, 201)


class ChatUnreadCountView(APIView):
    permission_classes = [IsChatUser]

    def get(self, request):
        unread_count = sum(conversation_queryset(request).values_list("unread_count_value", flat=True))
        return api_response(True, "Unread chat count fetched.", {"unread_count": unread_count})


class ChatConversationDetailView(APIView):
    permission_classes = [IsChatUser]

    def get(self, request, pk):
        conversation = get_object_or_404(conversation_queryset(request), pk=pk)
        return api_response(True, "Conversation fetched.", ChatConversationSerializer(conversation, context={"request": request}).data)


class ChatMessageHistoryView(APIView):
    permission_classes = [IsChatUser]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get(self, request, pk):
        conversation = get_object_or_404(conversation_queryset(request), pk=pk)
        participant = ChatParticipant.objects.get(conversation=conversation, user=request.user)
        messages = visible_messages_for_user(conversation, request.user, participant).order_by("-created_at", "-id")
        after = request.query_params.get("after")
        before = request.query_params.get("before")
        try:
            after = int(after) if after else None
            before = int(before) if before else None
            if (after is not None and after < 1) or (before is not None and before < 1):
                raise ValueError
        except (TypeError, ValueError):
            return api_response(False, "Invalid message cursor.", None, 400)
        if after:
            messages = visible_messages_for_user(conversation, request.user, participant).filter(id__gt=after).order_by("created_at", "id")
            data = ChatMessageSerializer(messages[:100], many=True).data
            return api_response(True, "Messages fetched.", {
                "messages": data,
                "has_more": False,
                "next_before": None,
            })
        if before:
            messages = messages.filter(id__lt=before)
        page = list(messages[:21])
        has_more = len(page) > 20
        page = page[:20]
        data = ChatMessageSerializer(list(reversed(page)), many=True).data
        return api_response(True, "Messages fetched.", {
            "messages": data,
            "has_more": has_more,
            "next_before": data[0]["id"] if has_more and data else None,
        })

    @transaction.atomic
    def post(self, request, pk):
        conversation = get_object_or_404(conversation_queryset(request), pk=pk)
        ChatParticipant.objects.filter(conversation=conversation, user=request.user).update(is_archived=False, archived_at=None)
        data = request.data.copy()
        data["conversation"] = conversation.id
        data["client_message_id"] = data.get("client_message_id") or f"server-{timezone.now().timestamp()}"
        existing = ChatMessage.objects.filter(conversation=conversation, sender=request.user, client_message_id=data["client_message_id"]).first()
        if existing:
            broadcast_chat_message(conversation.id, existing)
            return api_response(True, "Message already sent.", ChatMessageSerializer(existing).data, 200)
        serializer = ChatMessageSerializer(data=data)
        serializer.is_valid(raise_exception=True)
        message = serializer.save(conversation=conversation, sender=request.user, status=ChatMessage.DeliveryStatus.DELIVERED, delivered_at=timezone.now())
        conversation.participants.filter(is_archived=True).update(is_archived=False, archived_at=None)
        conversation.updated_at = timezone.now()
        conversation.save(update_fields=["updated_at"])
        broadcast_chat_message(conversation.id, message, notify=True)
        return api_response(True, "Message sent.", ChatMessageSerializer(message).data, 201)


class ChatMarkReadView(APIView):
    permission_classes = [IsChatUser]

    @transaction.atomic
    def post(self, request, pk):
        conversation = get_object_or_404(conversation_queryset(request), pk=pk)
        participant = ChatParticipant.objects.select_for_update().get(conversation=conversation, user=request.user)
        latest = visible_messages_for_user(conversation, request.user, participant).exclude(sender=request.user).order_by("-id").first()
        if latest:
            participant.last_read_message = latest
            participant.last_read_at = timezone.now()
            participant.save(update_fields=["last_read_message", "last_read_at"])
            visible_messages_for_user(conversation, request.user, participant).exclude(sender=request.user).filter(id__lte=latest.id).exclude(status=ChatMessage.DeliveryStatus.SEEN).update(
                status=ChatMessage.DeliveryStatus.SEEN,
                seen_at=timezone.now(),
            )
        payload = {"conversation_id": conversation.id, "user_id": request.user.id, "message_id": latest.id if latest else None, "seen_at": participant.last_read_at.isoformat() if participant.last_read_at else None}
        for user_id in conversation.participants.values_list("user_id", flat=True):
            broadcast_to_user(user_id, "chat.message.seen", payload)
        return api_response(True, "Conversation marked read.", payload)


class ChatMessageDeleteView(APIView):
    permission_classes = [IsChatUser]

    @transaction.atomic
    def delete(self, request, pk):
        message = get_object_or_404(
            ChatMessage.objects.select_related("conversation").prefetch_related("conversation__participants"),
            pk=pk,
            conversation__participants__user=request.user,
        )
        scope = (request.query_params.get("scope") or request.data.get("scope") or "everyone").strip().lower()
        conversation = message.conversation
        message_id = message.id
        if scope in {"me", "self"}:
            ChatMessageVisibility.objects.get_or_create(message=message, user=request.user)
            payload = {"conversation_id": conversation.id, "message_id": message_id, "scope": "me", "user_id": request.user.id}
            broadcast_to_user(request.user.id, "chat.message.deleted", payload)
            return api_response(True, "Message deleted for you.", payload)
        if message.sender_id != request.user.id and request.user.role not in {User.Role.ADMIN, User.Role.ORG_ADMIN}:
            return api_response(False, "Only the sender or an organization admin can delete this message for everyone.", None, 403)
        if message.attachment:
            message.attachment.delete(save=False)
        message.delete()
        payload = {"conversation_id": conversation.id, "message_id": message_id, "scope": "everyone"}
        for user_id in conversation.participants.values_list("user_id", flat=True):
            broadcast_to_user(user_id, "chat.message.deleted", payload)
        return api_response(True, "Message permanently deleted.", payload)


class ChatConversationClearView(APIView):
    permission_classes = [IsChatUser]

    @transaction.atomic
    def post(self, request, pk):
        conversation = get_object_or_404(ChatConversation.objects.filter(participants__user=request.user), pk=pk)
        participant = ChatParticipant.objects.select_for_update().get(conversation=conversation, user=request.user)
        participant.cleared_at = timezone.now()
        participant.last_read_message = conversation.messages.order_by("-id").first()
        participant.last_read_at = participant.cleared_at
        participant.save(update_fields=["cleared_at", "last_read_message", "last_read_at"])
        payload = {"conversation_id": conversation.id, "user_id": request.user.id, "cleared_at": participant.cleared_at.isoformat()}
        broadcast_to_user(request.user.id, "chat.conversation.cleared", payload)
        return api_response(True, "Chat cleared for you.", payload)


class ChatConversationDeleteView(APIView):
    permission_classes = [IsChatUser]

    @transaction.atomic
    def delete(self, request, pk):
        conversation = get_object_or_404(ChatConversation.objects.filter(participants__user=request.user), pk=pk)
        participant = ChatParticipant.objects.select_for_update().get(conversation=conversation, user=request.user)
        now = timezone.now()
        participant.is_archived = True
        participant.archived_at = now
        participant.cleared_at = now
        participant.last_read_message = conversation.messages.order_by("-id").first()
        participant.last_read_at = now
        participant.save(update_fields=["is_archived", "archived_at", "cleared_at", "last_read_message", "last_read_at"])
        payload = {"conversation_id": conversation.id, "user_id": request.user.id, "deleted_at": now.isoformat()}
        broadcast_to_user(request.user.id, "chat.conversation.deleted", payload)
        return api_response(True, "Chat deleted for you.", payload)


def visible_messages_for_user(conversation, user, participant=None):
    messages = conversation.messages.select_related("sender", "sender__employee_profile").exclude(visibility_overrides__user=user)
    if participant and participant.cleared_at:
        messages = messages.filter(created_at__gt=participant.cleared_at)
    return messages


def chat_message_packets(conversation, message):
    participants = list(conversation.participants.all())
    participant_users = [participant.user for participant in participants]
    participant_payloads = [user_payload(user) for user in participant_users]
    message_data = ChatMessageSerializer(message).data
    packets = []
    for participant in participants:
        other = next((user for user in participant_users if user.id != participant.user_id), participant.user)
        unread = conversation.messages.exclude(sender=participant.user).exclude(visibility_overrides__user=participant.user)
        if participant.cleared_at:
            unread = unread.filter(created_at__gt=participant.cleared_at)
        if participant.last_read_message_id:
            unread = unread.filter(id__gt=participant.last_read_message_id)
        conversation_data = {
            "id": conversation.id,
            "conversation_type": conversation.conversation_type,
            "title": conversation.title,
            "participants": participant_payloads,
            "other_user": user_payload(other),
            "last_message": message_data,
            "unread_count": unread.count(),
            "updated_at": conversation.updated_at.isoformat(),
            "created_at": conversation.created_at.isoformat(),
        }
        packets.append((participant.user_id, {
            "conversation_id": conversation.id,
            "message": message_data,
            "conversation": conversation_data,
        }))
    return packets


def broadcast_chat_message(conversation_id, message, notify=False):
    conversation = ChatConversation.objects.prefetch_related(
        "participants__user", "participants__user__employee_profile"
    ).get(id=conversation_id)
    for user_id, payload in chat_message_packets(conversation, message):
        broadcast_to_user(user_id, "chat.message.new", payload)
        if notify and user_id != message.sender_id:
            queue_chat_notification(user_id, message.id, conversation.id)
