from django.db import models


class Conversation(models.Model):
    employee = models.ForeignKey("employees.EmployeeProfile", on_delete=models.CASCADE, related_name="copilot_conversations")
    title = models.CharField(max_length=120, default="New chat")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        indexes = [
            models.Index(fields=["employee", "-updated_at"], name="copilot_conv_emp_updated_idx"),
        ]

    def __str__(self):
        return f"{self.employee_id}: {self.title}"


class Message(models.Model):
    class Role(models.TextChoices):
        SYSTEM = "system", "System"
        USER = "user", "User"
        ASSISTANT = "assistant", "Assistant"

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=20, choices=Role.choices)
    content = models.TextField()
    token_usage = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [
            models.Index(fields=["conversation", "created_at"], name="copilot_msg_conv_created_idx"),
        ]

    def __str__(self):
        return f"{self.conversation_id} {self.role}"

