from rest_framework import serializers
import re

from accounts.models import User
from employees.models import EmployeeProfile

from .models import ChatConversation, ChatMessage, ChatParticipant


LEGACY_ENCRYPTED_RE = re.compile(r"^(?=.*[A-Z])(?=.*[a-z])(?=.*\d)[A-Za-z0-9+/=_-]{20,}$")


def looks_like_legacy_encrypted_payload(value):
    return bool(value and LEGACY_ENCRYPTED_RE.match(str(value).strip()))


def profile_picture_url(user):
    employee = getattr(user, "employee_profile", None)
    if not employee or not employee.profile_picture:
        return ""
    try:
        return employee.profile_picture.url
    except Exception:
        return ""


def role_label(user):
    return "Employee" if user.role == User.Role.EMPLOYEE else user.get_role_display()


def user_payload(user):
    employee = getattr(user, "employee_profile", None)
    last_active_at = getattr(employee, "last_active_at", None)
    return {
        "id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "role": user.role,
        "role_label": role_label(user),
        "c_code": getattr(employee, "c_code", ""),
        "department": getattr(employee, "department", ""),
        "designation": getattr(employee, "designation", role_label(user)),
        "profile_picture_url": profile_picture_url(user),
        "presence_status": getattr(employee, "effective_presence_status", "ONLINE" if user.role != User.Role.EMPLOYEE else "OFFLINE"),
        "last_active_at": last_active_at.isoformat() if last_active_at else None,
    }


class ChatUserSerializer(serializers.ModelSerializer):
    c_code = serializers.SerializerMethodField()
    designation = serializers.SerializerMethodField()
    department = serializers.SerializerMethodField()
    role_label = serializers.SerializerMethodField()
    profile_picture_url = serializers.SerializerMethodField()
    presence_status = serializers.SerializerMethodField()
    last_active_at = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "full_name",
            "email",
            "role",
            "role_label",
            "c_code",
            "designation",
            "department",
            "profile_picture_url",
            "presence_status",
            "last_active_at",
        ]

    def get_c_code(self, obj):
        return getattr(getattr(obj, "employee_profile", None), "c_code", "")

    def get_designation(self, obj):
        return getattr(getattr(obj, "employee_profile", None), "designation", role_label(obj))

    def get_department(self, obj):
        return getattr(getattr(obj, "employee_profile", None), "department", "")

    def get_role_label(self, obj):
        return role_label(obj)

    def get_profile_picture_url(self, obj):
        return profile_picture_url(obj)

    def get_presence_status(self, obj):
        employee = getattr(obj, "employee_profile", None)
        return getattr(employee, "effective_presence_status", "ONLINE" if obj.role != User.Role.EMPLOYEE else "OFFLINE")

    def get_last_active_at(self, obj):
        return getattr(getattr(obj, "employee_profile", None), "last_active_at", None)


class ChatMessageSerializer(serializers.ModelSerializer):
    sender = serializers.SerializerMethodField()
    sender_id = serializers.IntegerField(source="sender.id", read_only=True)
    attachment_url = serializers.SerializerMethodField()

    class Meta:
        model = ChatMessage
        fields = [
            "id",
            "conversation",
            "sender",
            "sender_id",
            "message_type",
            "content",
            "attachment",
            "attachment_url",
            "attachment_name",
            "attachment_content_type",
            "attachment_size",
            "client_message_id",
            "status",
            "delivered_at",
            "seen_at",
            "metadata",
            "created_at",
        ]
        read_only_fields = ["attachment_url", "sender", "sender_id", "status", "delivered_at", "seen_at", "metadata", "created_at"]

    def get_sender(self, obj):
        return user_payload(obj.sender)

    def get_attachment_url(self, obj):
        if not obj.attachment:
            return ""
        try:
            return obj.attachment.url
        except Exception:
            return ""

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if looks_like_legacy_encrypted_payload(data.get("content")):
            data["content"] = ""
            data["metadata"] = {**(data.get("metadata") or {}), "legacy_encrypted": True}
        return data

    def validate_attachment(self, value):
        if not value:
            return value
        max_size = 25 * 1024 * 1024
        if value.size > max_size:
            raise serializers.ValidationError("Attachment must be 25 MB or smaller.")
        allowed = {
            "image/jpeg", "image/png", "image/webp", "image/gif",
            "application/pdf",
            "application/msword",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "application/vnd.ms-excel",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "application/zip", "application/x-zip-compressed",
            "text/plain", "text/csv",
        }
        content_type = getattr(value, "content_type", "") or "application/octet-stream"
        if content_type not in allowed:
            raise serializers.ValidationError("Upload an image, PDF, document, spreadsheet, ZIP, text, or CSV file.")
        return value

    def validate(self, attrs):
        content = (attrs.get("content") or "").strip()
        attachment = attrs.get("attachment")
        if not content and not attachment:
            raise serializers.ValidationError({"content": "Type a message or attach a file."})
        attrs["content"] = content
        if attachment:
            attrs["message_type"] = ChatMessage.MessageType.ATTACHMENT
            attrs["attachment_name"] = attachment.name
            attrs["attachment_content_type"] = getattr(attachment, "content_type", "") or "application/octet-stream"
            attrs["attachment_size"] = attachment.size or 0
        return attrs


class ChatConversationSerializer(serializers.ModelSerializer):
    participants = serializers.SerializerMethodField()
    other_user = serializers.SerializerMethodField()
    last_message = serializers.SerializerMethodField()
    unread_count = serializers.SerializerMethodField()

    class Meta:
        model = ChatConversation
        fields = ["id", "conversation_type", "title", "participants", "other_user", "last_message", "unread_count", "updated_at", "created_at"]

    def get_participants(self, obj):
        users = [participant.user for participant in obj.participants.all()]
        return [user_payload(user) for user in users]

    def get_other_user(self, obj):
        request = self.context.get("request")
        users = [participant.user for participant in obj.participants.all()]
        other = next((user for user in users if user.id != getattr(request.user, "id", None)), users[0] if users else None)
        return user_payload(other) if other else None

    def get_last_message(self, obj):
        request = self.context.get("request")
        message = getattr(obj, "latest_message", None)
        if isinstance(message, list):
            message = message[0] if message else None
        if not message:
            messages = obj.messages.order_by("-created_at", "-id").select_related("sender", "sender__employee_profile")
            if request and getattr(request, "user", None):
                participant = next((item for item in obj.participants.all() if item.user_id == request.user.id), None)
                if participant and participant.cleared_at:
                    messages = messages.filter(created_at__gt=participant.cleared_at)
                messages = messages.exclude(visibility_overrides__user=request.user)
            message = messages.first()
        return ChatMessageSerializer(message).data if message else None

    def get_unread_count(self, obj):
        annotated = getattr(obj, "unread_count_value", None)
        if annotated is not None:
            return annotated
        request = self.context.get("request")
        participant = next((item for item in obj.participants.all() if item.user_id == request.user.id), None)
        messages = obj.messages.exclude(sender=request.user).exclude(visibility_overrides__user=request.user)
        if participant and participant.cleared_at:
            messages = messages.filter(created_at__gt=participant.cleared_at)
        if participant and participant.last_read_message_id:
            messages = messages.filter(id__gt=participant.last_read_message_id)
        return messages.count()
