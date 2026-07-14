import asyncio

from asgiref.sync import async_to_sync
from channels.testing import WebsocketCommunicator
from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.test import TestCase, TransactionTestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient
from unittest.mock import patch

from accounts.models import User
from employees.models import EmployeeProfile
from organizations.models import Organization
from projects.models import Notification

from .models import ChatConversation, ChatMessage, ChatParticipant
from .presence import close_chat, is_chat_active, open_chat
from .tasks import create_chat_notification_async
from office_work_tracker.consumers import RealtimeConsumer


class TeamChatApiTests(TestCase):
    def setUp(self):
        cache.clear()
        self.organization = Organization.objects.create(name="Chat Org", email="chat@example.com")
        self.other_organization = Organization.objects.create(name="Other Chat Org", email="other-chat@example.com")
        self.user_one = User.objects.create_user(
            email="chat-one@example.com", full_name="Chat One", role=User.Role.EMPLOYEE, organization=self.organization,
        )
        self.user_two = User.objects.create_user(
            email="chat-two@example.com", full_name="Chat Two", role=User.Role.EMPLOYEE, organization=self.organization,
        )
        self.outsider = User.objects.create_user(
            email="chat-outsider@example.com", full_name="Outsider", role=User.Role.EMPLOYEE, organization=self.other_organization,
        )
        self.hidden_admin = User.objects.create_user(
            email=settings.BUILTIN_MYHUB_ADMIN_EMAIL,
            full_name="Hidden Organization Admin",
            role=User.Role.ORG_ADMIN,
            organization=self.organization,
        )
        EmployeeProfile.objects.create(user=self.user_one, c_code="CHAT001", department="IT", designation="Developer")
        EmployeeProfile.objects.create(user=self.user_two, c_code="CHAT002", department="IT", designation="Developer")
        EmployeeProfile.objects.create(user=self.outsider, c_code="CHAT003", department="IT", designation="Developer")
        self.conversation = ChatConversation.objects.create(organization=self.organization, created_by=self.user_one)
        ChatParticipant.objects.bulk_create([
            ChatParticipant(conversation=self.conversation, user=self.user_one),
            ChatParticipant(conversation=self.conversation, user=self.user_two),
        ])
        self.client = APIClient()
        self.client.force_authenticate(self.user_one)

    def tearDown(self):
        cache.clear()

    def message_payload(self, client_message_id="client-1", content="Hello from user one"):
        return {"content": content, "client_message_id": client_message_id}

    def test_hidden_control_account_is_not_discoverable_or_chat_targetable(self):
        for query in [settings.BUILTIN_MYHUB_ADMIN_EMAIL, "Hidden Organization Admin", "sairamtejesh"]:
            response = self.client.get("/api/chat/users/", {"q": query})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.data["data"], [])

        response = self.client.post("/api/chat/conversations/", {"user_id": self.hidden_admin.id}, format="json")
        self.assertEqual(response.status_code, 404)

    def test_conversations_with_hidden_control_account_are_not_returned(self):
        hidden_conversation = ChatConversation.objects.create(organization=self.organization, created_by=self.user_one)
        ChatParticipant.objects.bulk_create([
            ChatParticipant(conversation=hidden_conversation, user=self.user_one),
            ChatParticipant(conversation=hidden_conversation, user=self.hidden_admin),
        ])

        listing = self.client.get("/api/chat/conversations/")
        detail = self.client.get(f"/api/chat/conversations/{hidden_conversation.id}/")
        messages = self.client.get(f"/api/chat/conversations/{hidden_conversation.id}/messages/")

        listed_ids = {item["id"] for item in listing.data["data"]}
        self.assertNotIn(hidden_conversation.id, listed_ids)
        self.assertEqual(detail.status_code, 404)
        self.assertEqual(messages.status_code, 404)

    def test_hidden_control_account_cannot_use_chat(self):
        self.client.force_authenticate(self.hidden_admin)
        self.assertEqual(self.client.get("/api/chat/users/").status_code, 403)
        self.assertEqual(self.client.get("/api/chat/conversations/").status_code, 403)

    @patch("team_chat.tasks.create_chat_notification_async.delay")
    def test_message_is_saved_and_notification_is_queued_after_commit(self, notification_delay):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                f"/api/chat/conversations/{self.conversation.id}/messages/",
                self.message_payload(),
                format="json",
            )

        self.assertEqual(response.status_code, 201)
        message = ChatMessage.objects.get(conversation=self.conversation)
        notification_delay.assert_called_once_with(self.user_two.id, message.id)

    @patch("team_chat.tasks.create_chat_notification_async.delay")
    def test_active_recipient_chat_suppresses_notification(self, notification_delay):
        open_chat(self.user_two.id, self.conversation.id)
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                f"/api/chat/conversations/{self.conversation.id}/messages/",
                self.message_payload(),
                format="json",
            )

        self.assertEqual(response.status_code, 201)
        notification_delay.assert_not_called()
        self.assertFalse(Notification.objects.filter(employee__user=self.user_two).exists())

    @patch("team_chat.notifications.send_employee_notification_push_async.delay")
    @patch("team_chat.notifications.broadcast_to_user")
    def test_background_notification_is_created_once(self, broadcast, push_delay):
        message = ChatMessage.objects.create(
            conversation=self.conversation,
            sender=self.user_one,
            client_message_id="task-message",
            content="Background message",
        )

        result = create_chat_notification_async.run(self.user_two.id, message.id)

        self.assertEqual(result, "created")
        notification = Notification.objects.get(employee__user=self.user_two)
        self.assertEqual(notification.chat_conversation_id, self.conversation.id)
        self.assertEqual(notification.chat_message_id, message.id)
        push_delay.assert_called_once_with(notification.id)
        broadcast.assert_called_once()

    def test_unread_count_endpoint_returns_total_and_clears_after_read(self):
        ChatMessage.objects.bulk_create([
            ChatMessage(conversation=self.conversation, sender=self.user_one, client_message_id="unread-1", content="One"),
            ChatMessage(conversation=self.conversation, sender=self.user_one, client_message_id="unread-2", content="Two"),
        ])
        self.client.force_authenticate(self.user_two)

        unread = self.client.get("/api/chat/unread-count/")
        self.assertEqual(unread.status_code, 200)
        self.assertEqual(unread.data["data"]["unread_count"], 2)

        self.client.post(f"/api/chat/conversations/{self.conversation.id}/read/", {})
        cleared = self.client.get("/api/chat/unread-count/")
        self.assertEqual(cleared.data["data"]["unread_count"], 0)

    @patch("team_chat.tasks.create_chat_notification_async.delay")
    def test_retry_with_same_client_id_is_idempotent(self, notification_delay):
        with self.captureOnCommitCallbacks(execute=True):
            first = self.client.post(
                f"/api/chat/conversations/{self.conversation.id}/messages/",
                self.message_payload("stable-id"),
                format="json",
            )
        with self.captureOnCommitCallbacks(execute=True):
            second = self.client.post(
                f"/api/chat/conversations/{self.conversation.id}/messages/",
                self.message_payload("stable-id"),
                format="json",
            )

        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(ChatMessage.objects.filter(client_message_id="stable-id").count(), 1)
        self.assertEqual(notification_delay.call_count, 1)

    def test_outsider_cannot_read_or_send_to_conversation(self):
        self.client.force_authenticate(self.outsider)
        history = self.client.get(f"/api/chat/conversations/{self.conversation.id}/messages/")
        send = self.client.post(
            f"/api/chat/conversations/{self.conversation.id}/messages/",
            self.message_payload(),
            format="json",
        )
        self.assertEqual(history.status_code, 404)
        self.assertEqual(send.status_code, 404)

    def test_mark_read_updates_unread_count_and_seen_status(self):
        message = ChatMessage.objects.create(
            conversation=self.conversation,
            sender=self.user_one,
            client_message_id="read-me",
            content="Please read",
        )
        self.client.force_authenticate(self.user_two)

        response = self.client.post(f"/api/chat/conversations/{self.conversation.id}/read/", {})

        self.assertEqual(response.status_code, 200)
        message.refresh_from_db()
        participant = ChatParticipant.objects.get(conversation=self.conversation, user=self.user_two)
        self.assertEqual(participant.last_read_message_id, message.id)
        self.assertEqual(message.status, ChatMessage.DeliveryStatus.SEEN)

    def test_conversation_list_avoids_per_conversation_query_growth(self):
        second = ChatConversation.objects.create(organization=self.organization, created_by=self.user_one)
        ChatParticipant.objects.bulk_create([
            ChatParticipant(conversation=second, user=self.user_one),
            ChatParticipant(conversation=second, user=self.user_two),
        ])
        ChatMessage.objects.create(conversation=self.conversation, sender=self.user_two, client_message_id="one", content="One")
        ChatMessage.objects.create(conversation=second, sender=self.user_two, client_message_id="two", content="Two")

        with CaptureQueriesContext(connection) as queries:
            response = self.client.get("/api/chat/conversations/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["data"]), 2)
        self.assertLessEqual(len(queries), 8)

    def test_active_chat_count_handles_multiple_tabs(self):
        open_chat(self.user_two.id, self.conversation.id)
        open_chat(self.user_two.id, self.conversation.id)
        self.assertTrue(is_chat_active(self.user_two.id, self.conversation.id))
        close_chat(self.user_two.id, self.conversation.id)
        self.assertTrue(is_chat_active(self.user_two.id, self.conversation.id))
        close_chat(self.user_two.id, self.conversation.id)
        self.assertFalse(is_chat_active(self.user_two.id, self.conversation.id))

    def test_message_history_uses_twenty_message_cursor_pages(self):
        ChatMessage.objects.bulk_create([
            ChatMessage(
                conversation=self.conversation,
                sender=self.user_two,
                client_message_id=f"history-{index}",
                content=f"Message {index}",
            )
            for index in range(1, 46)
        ])

        latest = self.client.get(f"/api/chat/conversations/{self.conversation.id}/messages/")
        latest_data = latest.data["data"]
        self.assertEqual(len(latest_data["messages"]), 20)
        self.assertTrue(latest_data["has_more"])
        self.assertEqual(latest_data["messages"][0]["content"], "Message 26")

        middle = self.client.get(
            f"/api/chat/conversations/{self.conversation.id}/messages/",
            {"before": latest_data["next_before"]},
        ).data["data"]
        self.assertEqual(len(middle["messages"]), 20)
        self.assertTrue(middle["has_more"])
        self.assertEqual(middle["messages"][0]["content"], "Message 6")
        self.assertFalse(set(item["id"] for item in latest_data["messages"]) & set(item["id"] for item in middle["messages"]))

        oldest = self.client.get(
            f"/api/chat/conversations/{self.conversation.id}/messages/",
            {"before": middle["next_before"]},
        ).data["data"]
        self.assertEqual(len(oldest["messages"]), 5)
        self.assertFalse(oldest["has_more"])
        self.assertIsNone(oldest["next_before"])

        invalid = self.client.get(
            f"/api/chat/conversations/{self.conversation.id}/messages/",
            {"before": "not-a-cursor"},
        )
        self.assertEqual(invalid.status_code, 400)


class TeamChatWebsocketTests(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        cache.clear()
        organization = Organization.objects.create(name="Socket Chat Org", email="socket-chat@example.com")
        self.sender = User.objects.create_user(
            email="socket-sender@example.com", full_name="Socket Sender", role=User.Role.EMPLOYEE, organization=organization,
        )
        self.recipient = User.objects.create_user(
            email="socket-recipient@example.com", full_name="Socket Recipient", role=User.Role.EMPLOYEE, organization=organization,
        )
        EmployeeProfile.objects.create(user=self.sender, c_code="SOCKET001", department="IT", designation="Developer")
        EmployeeProfile.objects.create(user=self.recipient, c_code="SOCKET002", department="IT", designation="Developer")
        self.conversation = ChatConversation.objects.create(organization=organization, created_by=self.sender)
        ChatParticipant.objects.bulk_create([
            ChatParticipant(conversation=self.conversation, user=self.sender),
            ChatParticipant(conversation=self.conversation, user=self.recipient),
        ])

    async def receive_event(self, communicator, event_name):
        for _ in range(12):
            packet = await communicator.receive_json_from(timeout=2)
            if packet.get("event") == event_name:
                return packet
        self.fail(f"WebSocket event {event_name} was not received.")

    async def websocket_scenario(self):
        sender_socket = WebsocketCommunicator(RealtimeConsumer.as_asgi(), "/api/ws/realtime/")
        recipient_socket = WebsocketCommunicator(RealtimeConsumer.as_asgi(), "/api/ws/realtime/")
        sender_socket.scope["user"] = self.sender
        recipient_socket.scope["user"] = self.recipient
        sender_connected, _ = await sender_socket.connect()
        recipient_connected, _ = await recipient_socket.connect()
        self.assertTrue(sender_connected)
        self.assertTrue(recipient_connected)
        await self.receive_event(sender_socket, "connection.ready")
        await self.receive_event(recipient_socket, "connection.ready")

        await recipient_socket.send_json_to({
            "event": "chat.conversation.open",
            "payload": {"conversation_id": self.conversation.id},
        })
        await asyncio.sleep(0.02)
        await sender_socket.send_json_to({
            "event": "chat.message.send",
            "payload": {
                "conversation_id": self.conversation.id,
                "content": "Instant socket message",
                "client_message_id": "socket-client-1",
            },
        })

        recipient_packet = await self.receive_event(recipient_socket, "chat.message.new")
        sender_packet = await self.receive_event(sender_socket, "chat.message.new")
        self.assertEqual(recipient_packet["payload"]["message"]["content"], "Instant socket message")
        self.assertEqual(sender_packet["payload"]["message"]["client_message_id"], "socket-client-1")
        await sender_socket.disconnect()
        await recipient_socket.disconnect()

    @patch("team_chat.tasks.create_chat_notification_async.delay")
    def test_socket_delivers_immediately_and_suppresses_active_chat_notification(self, notification_delay):
        async_to_sync(self.websocket_scenario)()
        self.assertEqual(ChatMessage.objects.filter(conversation=self.conversation).count(), 1)
        notification_delay.assert_not_called()
