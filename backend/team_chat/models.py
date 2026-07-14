from django.conf import settings
from django.db import models
from tasks.storage import TaskCommentAttachmentStorage


class ChatConversation(models.Model):
    class ConversationType(models.TextChoices):
        DIRECT = "DIRECT", "Direct"
        GROUP = "GROUP", "Group"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="chat_conversations")
    conversation_type = models.CharField(max_length=20, choices=ConversationType.choices, default=ConversationType.DIRECT)
    title = models.CharField(max_length=180, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="created_chat_conversations")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        indexes = [
            models.Index(fields=["organization", "-updated_at"], name="chat_conv_org_updated_idx"),
        ]

    def __str__(self):
        return self.title or f"Conversation {self.id}"


class ChatParticipant(models.Model):
    conversation = models.ForeignKey(ChatConversation, on_delete=models.CASCADE, related_name="participants")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="chat_participations")
    is_archived = models.BooleanField(default=False)
    is_pinned = models.BooleanField(default=False)
    last_read_message = models.ForeignKey("ChatMessage", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    last_read_at = models.DateTimeField(null=True, blank=True)
    cleared_at = models.DateTimeField(null=True, blank=True)
    archived_at = models.DateTimeField(null=True, blank=True)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("conversation", "user")]
        indexes = [
            models.Index(fields=["user", "is_archived"], name="chat_part_user_arch_idx"),
            models.Index(fields=["conversation", "user"], name="chat_part_conv_user_idx"),
        ]


class ChatMessage(models.Model):
    class MessageType(models.TextChoices):
        TEXT = "TEXT", "Text"
        ATTACHMENT = "ATTACHMENT", "Attachment"

    class DeliveryStatus(models.TextChoices):
        SENT = "SENT", "Sent"
        DELIVERED = "DELIVERED", "Delivered"
        SEEN = "SEEN", "Seen"

    conversation = models.ForeignKey(ChatConversation, on_delete=models.CASCADE, related_name="messages")
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="sent_chat_messages")
    message_type = models.CharField(max_length=20, choices=MessageType.choices, default=MessageType.TEXT)
    content = models.TextField(blank=True, default="")
    attachment = models.FileField(upload_to="team-chat/%Y/%m/%d/", storage=TaskCommentAttachmentStorage(), blank=True)
    attachment_name = models.CharField(max_length=255, blank=True)
    attachment_content_type = models.CharField(max_length=120, blank=True)
    attachment_size = models.PositiveIntegerField(default=0)
    client_message_id = models.CharField(max_length=80)
    status = models.CharField(max_length=20, choices=DeliveryStatus.choices, default=DeliveryStatus.SENT)
    delivered_at = models.DateTimeField(null=True, blank=True)
    seen_at = models.DateTimeField(null=True, blank=True)
    edited_at = models.DateTimeField(null=True, blank=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
        unique_together = [("conversation", "sender", "client_message_id")]
        indexes = [
            models.Index(fields=["conversation", "-created_at"], name="chat_msg_conv_created_idx"),
            models.Index(fields=["sender", "-created_at"], name="chat_msg_sender_created_idx"),
        ]


class ChatMessageVisibility(models.Model):
    message = models.ForeignKey(ChatMessage, on_delete=models.CASCADE, related_name="visibility_overrides")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="hidden_chat_messages")
    hidden_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("message", "user")]
        indexes = [
            models.Index(fields=["user", "message"], name="chat_msg_vis_user_msg_idx"),
        ]
