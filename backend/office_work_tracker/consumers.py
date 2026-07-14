import asyncio
import logging

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from django.core.cache import cache
from django.utils import timezone

from accounts.models import User
from employees.models import EmployeeProfile
from employees.serializers import EmployeeListSerializer
from tasks.models import Task, TaskComment
from tasks.presence import close_task_chat, open_task_chat, touch_task_chat
from team_chat.models import ChatConversation, ChatMessage, ChatParticipant
from team_chat.notifications import queue_chat_notification
from team_chat.presence import close_chat, open_chat, touch_chat
from team_chat.views import chat_message_packets


logger = logging.getLogger(__name__)


class RealtimeConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        self.user = self.scope.get("user")
        if not self.user or self.user.is_anonymous:
            await self.close(code=4401)
            return

        self.active_chat_conversation_id = None
        self.active_task_chat_id = None
        await self.channel_layer.group_add(f"user_{self.user.id}", self.channel_name)
        await self.add_connection()
        if self.user.role in {User.Role.ADMIN, User.Role.ORG_ADMIN, User.Role.SUB_ADMIN}:
            await self.channel_layer.group_add("admins", self.channel_name)
        if self.user.role == User.Role.EMPLOYEE:
            await self.channel_layer.group_add("employees", self.channel_name)
            payload = await self.set_presence(EmployeeProfile.PresenceStatus.ONLINE)
            await self.broadcast_presence(payload)
        if self.user.organization_id:
            await self.channel_layer.group_add(f"organization_{self.user.organization_id}", self.channel_name)
            await self.channel_layer.group_add(f"cafeteria_{self.user.organization_id}", self.channel_name)

        await self.accept()
        await self.send_json({"event": "connection.ready", "payload": {"user_id": self.user.id}})

    async def disconnect(self, close_code):
        if not getattr(self, "user", None) or self.user.is_anonymous:
            return
        await self.update_active_chat(None, close=True)
        await self.update_active_task_chat(None, close=True)
        if self.user.role == User.Role.EMPLOYEE:
            remaining = await self.remove_connection()
            if remaining <= 0:
                asyncio.create_task(self.mark_offline_after_grace())
        else:
            await self.remove_connection()
        await self.channel_layer.group_discard(f"user_{self.user.id}", self.channel_name)
        await self.channel_layer.group_discard("admins", self.channel_name)
        await self.channel_layer.group_discard("employees", self.channel_name)
        if self.user.organization_id:
            await self.channel_layer.group_discard(f"organization_{self.user.organization_id}", self.channel_name)
            await self.channel_layer.group_discard(f"cafeteria_{self.user.organization_id}", self.channel_name)

    async def receive_json(self, content, **kwargs):
        event = content.get("event")
        payload = content.get("payload") or {}
        try:
            await self.handle_event(event, payload)
        except Exception:
            logger.exception("Realtime action failed for user_id=%s event=%s.", self.user.id, event)
            await self.send_json({"event": "connection.error", "payload": {"event": event, "message": "Realtime action failed."}})

    async def handle_event(self, event, payload):
        if event == "connection.ping":
            await self.send_json({"event": "connection.pong", "payload": {"at": payload.get("at")}})
            return
        if event in {"presence.heartbeat", "presence.activity"} and self.user.role == User.Role.EMPLOYEE:
            data = await self.set_presence(EmployeeProfile.PresenceStatus.ONLINE)
            await self.broadcast_presence(data)
            await self.send_json({"event": "presence.saved", "payload": data})
        if event == "presence.set" and self.user.role == User.Role.EMPLOYEE:
            status = payload.get("presence_status")
            allowed = {
                EmployeeProfile.PresenceStatus.ONLINE,
                EmployeeProfile.PresenceStatus.AWAY,
                EmployeeProfile.PresenceStatus.OFFLINE,
            }
            if status in allowed:
                data = await self.set_presence(status)
                await self.broadcast_presence(data)
                await self.send_json({"event": "presence.saved", "payload": data})
        if event in {"comment.delivered", "comment.seen"}:
            task_id = payload.get("task_id")
            target_status = TaskComment.MessageStatus.SEEN if event == "comment.seen" else TaskComment.MessageStatus.DELIVERED
            data = await self.update_comment_status(task_id, target_status)
            if data:
                await self.broadcast_to_task(task_id, "task.update", {"action": "message_status", **data})
        if event in {"typing.start", "typing.stop"}:
            task_id = payload.get("task_id")
            if task_id:
                await self.broadcast_to_task(
                    task_id,
                    event,
                    {
                        "task_id": task_id,
                        "user_id": self.user.id,
                        "name": self.user.full_name,
                        "role": self.user.role,
                    },
                )
        if event in {"task.conversation.open", "task.conversation.heartbeat", "task.conversation.close"}:
            task_id = payload.get("task_id")
            await self.update_active_task_chat(
                task_id,
                close=event == "task.conversation.close",
                heartbeat=event == "task.conversation.heartbeat",
            )
        if event == "chat.message.send":
            result = await self.create_chat_message(payload)
            if result:
                for user_id, data in result["packets"]:
                    await self.channel_layer.group_send(
                        f"user_{user_id}",
                        {"type": "realtime.event", "event": "chat.message.new", "payload": data},
                    )
                await self.queue_chat_notifications(result["notifications"])
        if event in {"chat.conversation.open", "chat.conversation.heartbeat", "chat.conversation.close"}:
            conversation_id = payload.get("conversation_id")
            await self.update_active_chat(
                conversation_id,
                close=event == "chat.conversation.close",
                heartbeat=event == "chat.conversation.heartbeat",
            )
        if event in {"chat.typing.start", "chat.typing.stop"}:
            conversation_id = payload.get("conversation_id")
            if conversation_id and await self.can_access_chat(conversation_id):
                await self.broadcast_to_chat(
                    conversation_id,
                    event,
                    {
                        "conversation_id": conversation_id,
                        "user_id": self.user.id,
                        "name": self.user.full_name,
                    },
                )
        if event == "chat.message.seen":
            data = await self.mark_chat_seen(payload.get("conversation_id"))
            if data:
                await self.broadcast_to_chat(data["conversation_id"], "chat.message.seen", data)
        if event == "chat.message.delete":
            data = await self.delete_chat_message(payload.get("message_id"))
            if data:
                await self.broadcast_to_chat(data["conversation_id"], "chat.message.deleted", data)

    async def realtime_event(self, event):
        await self.send_json({"event": event["event"], "payload": event.get("payload") or {}})

    async def mark_offline_after_grace(self):
        await asyncio.sleep(6)
        if await self.connection_count() > 0:
            return
        payload = await self.set_presence(EmployeeProfile.PresenceStatus.OFFLINE)
        await self.broadcast_presence(payload)

    async def broadcast_presence(self, payload):
        if not self.user.organization_id:
            return
        await self.channel_layer.group_send(
            f"organization_{self.user.organization_id}",
            {"type": "realtime.event", "event": "presence.update", "payload": payload},
        )

    async def broadcast_to_task(self, task_id, event, payload):
        groups = await self.task_participant_groups(task_id)
        for group in groups:
            await self.channel_layer.group_send(
                group,
                {"type": "realtime.event", "event": event, "payload": payload},
            )

    async def broadcast_to_chat(self, conversation_id, event, payload):
        groups = await self.chat_participant_groups(conversation_id)
        for group in groups:
            await self.channel_layer.group_send(
                group,
                {"type": "realtime.event", "event": event, "payload": payload},
            )

    @database_sync_to_async
    def set_presence(self, status):
        employee = self.user.employee_profile
        now = timezone.now()
        employee.presence_status = status
        employee.last_active_at = now
        if status == EmployeeProfile.PresenceStatus.OFFLINE:
            employee.active_since = None
        elif not employee.active_since:
            employee.active_since = now
        employee.save(update_fields=["presence_status", "last_active_at", "active_since", "updated_at"])
        return EmployeeListSerializer(employee).data

    @database_sync_to_async
    def add_connection(self):
        key = f"presence_connections:{self.user.id}"
        if cache.add(key, 0, timeout=120):
            return cache.incr(key)
        try:
            count = cache.incr(key)
        except ValueError:
            cache.set(key, 1, timeout=120)
            count = 1
        cache.touch(key, timeout=120)
        return count

    @database_sync_to_async
    def remove_connection(self):
        key = f"presence_connections:{self.user.id}"
        try:
            count = max(cache.decr(key), 0)
        except ValueError:
            count = 0
        cache.set(key, count, timeout=120)
        return count

    @database_sync_to_async
    def connection_count(self):
        return cache.get(f"presence_connections:{self.user.id}", 0)

    @database_sync_to_async
    def task_participant_groups(self, task_id):
        try:
            task = Task.objects.select_related("employee__user", "tester__user", "assigned_by").prefetch_related(
                "backend_developers__user", "frontend_developers__user", "testers__user"
            ).get(id=task_id)
        except Task.DoesNotExist:
            return []
        if not self.can_access_task(task):
            return []
        groups = {f"user_{task.employee.user_id}", f"user_{task.assigned_by_id}"}
        if task.tester_id and task.testing_requested_at:
            groups.add(f"user_{task.tester.user_id}")
        groups.update(f"user_{item.user_id}" for item in task.backend_developers.all())
        groups.update(f"user_{item.user_id}" for item in task.frontend_developers.all())
        groups.update(f"user_{item.user_id}" for item in task.testers.all())
        return list(groups)

    @database_sync_to_async
    def update_active_task_chat(self, task_id, close=False, heartbeat=False):
        current = getattr(self, "active_task_chat_id", None)
        try:
            task_id = int(task_id) if task_id else None
        except (TypeError, ValueError):
            task_id = None
        if close:
            target = task_id or current
            if target and current == target:
                close_task_chat(self.user.id, target)
                self.active_task_chat_id = None
            return None
        if not task_id:
            return None
        try:
            task = Task.objects.select_related("employee__user", "tester__user", "assigned_by").prefetch_related(
                "backend_developers__user", "frontend_developers__user", "testers__user"
            ).get(id=task_id)
        except Task.DoesNotExist:
            return None
        if not self.can_access_task(task):
            return None
        if current == task_id:
            if not touch_task_chat(self.user.id, task_id):
                open_task_chat(self.user.id, task_id)
            return task_id
        if current:
            close_task_chat(self.user.id, current)
        open_task_chat(self.user.id, task_id)
        self.active_task_chat_id = task_id
        return task_id

    @database_sync_to_async
    def update_comment_status(self, task_id, target_status):
        try:
            task = Task.objects.select_related("employee__user", "tester__user", "assigned_by").prefetch_related("comments").get(id=task_id)
        except Task.DoesNotExist:
            return None
        if not self.can_access_task(task):
            return None
        now = timezone.now()
        comments = task.comments.filter(recipient=self.user).exclude(status=TaskComment.MessageStatus.SEEN)
        if target_status == TaskComment.MessageStatus.DELIVERED:
            comments = comments.filter(status=TaskComment.MessageStatus.SENT)
            update = {"status": TaskComment.MessageStatus.DELIVERED, "delivered_at": now}
        else:
            comments = comments.filter(is_read=False)
            update = {
                "status": TaskComment.MessageStatus.SEEN,
                "delivered_at": now,
                "seen_at": now,
                "is_read": True,
            }
        comment_ids = list(comments.values_list("id", flat=True))
        updated = comments.update(**update)
        if not updated:
            return None
        return {
            "task_id": task.id,
            "comment_ids": comment_ids,
            "status": target_status,
            "seen_at": now.isoformat() if target_status == TaskComment.MessageStatus.SEEN else None,
            "updated_count": updated,
        }

    @database_sync_to_async
    def can_access_chat(self, conversation_id):
        return ChatParticipant.objects.filter(conversation_id=conversation_id, user=self.user).exists()

    @database_sync_to_async
    def chat_participant_groups(self, conversation_id):
        if not ChatParticipant.objects.filter(conversation_id=conversation_id, user=self.user).exists():
            return []
        user_ids = ChatParticipant.objects.filter(conversation_id=conversation_id).values_list("user_id", flat=True)
        return [f"user_{user_id}" for user_id in user_ids]

    @database_sync_to_async
    def create_chat_message(self, payload):
        conversation_id = payload.get("conversation_id")
        content = (payload.get("content") or "").strip()
        client_message_id = (payload.get("client_message_id") or "").strip()
        metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
        if not conversation_id or not content or not client_message_id:
            return []
        try:
            conversation = ChatConversation.objects.prefetch_related("participants__user", "participants__user__employee_profile").get(id=conversation_id, participants__user=self.user)
        except ChatConversation.DoesNotExist:
            return []
        message, created = ChatMessage.objects.get_or_create(
            conversation=conversation,
            sender=self.user,
            client_message_id=client_message_id[:80],
            defaults={
                "content": content[:4000],
                "message_type": ChatMessage.MessageType.TEXT,
                "status": ChatMessage.DeliveryStatus.SENT,
                "metadata": metadata,
            },
        )
        if message.status == ChatMessage.DeliveryStatus.SENT:
            message.status = ChatMessage.DeliveryStatus.DELIVERED
            message.delivered_at = timezone.now()
            message.save(update_fields=["status", "delivered_at"])
        conversation.participants.filter(is_archived=True).update(is_archived=False, archived_at=None)
        conversation.updated_at = timezone.now()
        conversation.save(update_fields=["updated_at"])
        packets = chat_message_packets(conversation, message)
        notifications = [
            (participant.user_id, message.id, conversation.id)
            for participant in conversation.participants.all()
            if created and participant.user_id != self.user.id
        ]
        return {"packets": packets, "notifications": notifications}

    @database_sync_to_async
    def queue_chat_notifications(self, notifications):
        for user_id, message_id, conversation_id in notifications:
            queue_chat_notification(user_id, message_id, conversation_id)

    @database_sync_to_async
    def update_active_chat(self, conversation_id, close=False, heartbeat=False):
        current = getattr(self, "active_chat_conversation_id", None)
        try:
            conversation_id = int(conversation_id) if conversation_id else None
        except (TypeError, ValueError):
            conversation_id = None
        if close:
            target = conversation_id or current
            if target and current == target:
                close_chat(self.user.id, target)
                self.active_chat_conversation_id = None
            return None
        if not conversation_id or not ChatParticipant.objects.filter(conversation_id=conversation_id, user=self.user).exists():
            return None
        if current == conversation_id:
            if not touch_chat(self.user.id, conversation_id):
                open_chat(self.user.id, conversation_id)
            return conversation_id
        if current:
            close_chat(self.user.id, current)
        open_chat(self.user.id, conversation_id)
        self.active_chat_conversation_id = conversation_id
        return conversation_id

    @database_sync_to_async
    def mark_chat_seen(self, conversation_id):
        if not conversation_id:
            return None
        try:
            conversation = ChatConversation.objects.get(id=conversation_id, participants__user=self.user)
            participant = ChatParticipant.objects.get(conversation=conversation, user=self.user)
        except (ChatConversation.DoesNotExist, ChatParticipant.DoesNotExist):
            return None
        latest = conversation.messages.exclude(sender=self.user).exclude(visibility_overrides__user=self.user).order_by("-id").first()
        if not latest:
            return {"conversation_id": conversation.id, "user_id": self.user.id, "message_id": None}
        now = timezone.now()
        participant.last_read_message = latest
        participant.last_read_at = now
        participant.save(update_fields=["last_read_message", "last_read_at"])
        conversation.messages.exclude(sender=self.user).exclude(visibility_overrides__user=self.user).filter(id__lte=latest.id).exclude(status=ChatMessage.DeliveryStatus.SEEN).update(
            status=ChatMessage.DeliveryStatus.SEEN,
            seen_at=now,
        )
        return {"conversation_id": conversation.id, "user_id": self.user.id, "message_id": latest.id, "seen_at": now.isoformat()}

    @database_sync_to_async
    def delete_chat_message(self, message_id):
        if not message_id:
            return None
        try:
            message = ChatMessage.objects.select_related("conversation").get(id=message_id, conversation__participants__user=self.user)
        except (ChatMessage.DoesNotExist, ValueError):
            return None
        if message.sender_id != self.user.id and self.user.role not in {User.Role.ADMIN, User.Role.ORG_ADMIN}:
            return None
        conversation_id = message.conversation_id
        if message.attachment:
            message.attachment.delete(save=False)
        message.delete()
        return {"conversation_id": conversation_id, "message_id": int(message_id)}

    def can_access_task(self, task):
        if self.user.id in {task.employee.user_id, task.assigned_by_id}:
            return True
        if task.tester_id and task.testing_requested_at and self.user.id == task.tester.user_id:
            return True
        if task.backend_developers.filter(user=self.user).exists():
            return True
        if task.frontend_developers.filter(user=self.user).exists():
            return True
        if task.testers.filter(user=self.user).exists():
            return True
        if self.user.role in {User.Role.ADMIN, User.Role.ORG_ADMIN}:
            return self.user.organization_id == task.employee.user.organization_id
        if self.user.role == User.Role.SUB_ADMIN:
            return self.user.organization_id == task.employee.user.organization_id and "tasks" in (self.user.permitted_screens or [])
        return False
