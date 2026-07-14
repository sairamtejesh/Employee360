from pathlib import Path

from rest_framework import serializers

from employees.serializers import EmployeeListSerializer
from .models import AdminNotification, Notification, Project, PushSubscription, Team, TeamMember


ALLOWED_PROJECT_ICON_TYPES = {"image/jpeg", "image/png", "image/webp", "image/svg+xml"}
ALLOWED_PROJECT_ICON_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".svg"}
PROJECT_ICON_MAX_SIZE_MB = 2


class ProjectSerializer(serializers.ModelSerializer):
    teams_count = serializers.SerializerMethodField()
    tasks_count = serializers.SerializerMethodField()
    completed_tasks = serializers.SerializerMethodField()
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = Project
        fields = [
            "id",
            "name",
            "code",
            "client_name",
            "description",
            "status",
            "priority",
            "start_date",
            "end_date",
            "image",
            "image_url",
            "teams_count",
            "tasks_count",
            "completed_tasks",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["image_url", "created_at", "updated_at"]
        extra_kwargs = {
            "image": {"required": False, "allow_empty_file": False},
        }

    def get_image_url(self, obj):
        if not obj.image:
            return ""
        request = self.context.get("request")
        try:
            url = obj.image.url
        except Exception:
            return ""
        return request.build_absolute_uri(url) if request else url

    def validate_code(self, value):
        value = value.strip().upper()
        qs = Project.objects.filter(code__iexact=value)
        if self.instance:
            qs = qs.exclude(id=self.instance.id)
        if qs.exists():
            raise serializers.ValidationError("Project code already exists.")
        return value

    def validate_name(self, value):
        value = value.strip()
        if len(value) < 2:
            raise serializers.ValidationError("Project name must be at least 2 characters.")
        return value

    def validate_image(self, value):
        if not value:
            return value
        if value.size > PROJECT_ICON_MAX_SIZE_MB * 1024 * 1024:
            raise serializers.ValidationError(f"Project icon must be {PROJECT_ICON_MAX_SIZE_MB} MB or smaller.")
        content_type = getattr(value, "content_type", "")
        if content_type not in ALLOWED_PROJECT_ICON_TYPES:
            raise serializers.ValidationError("Project icon must be a JPG, PNG, WebP, or SVG file.")
        extension = Path(value.name or "").suffix.lower()
        if extension not in ALLOWED_PROJECT_ICON_EXTENSIONS:
            raise serializers.ValidationError("Project icon extension must be JPG, PNG, WebP, or SVG.")
        return value

    def validate(self, attrs):
        start_date = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end_date = attrs.get("end_date", getattr(self.instance, "end_date", None))
        if start_date and end_date and end_date < start_date:
            raise serializers.ValidationError({"end_date": "End date cannot be before start date."})
        return attrs

    def get_teams_count(self, obj):
        value = getattr(obj, "teams_count", None)
        return value if value is not None else obj.teams.count()

    def get_tasks_count(self, obj):
        value = getattr(obj, "tasks_count", None)
        return value if value is not None else obj.tasks.count()

    def get_completed_tasks(self, obj):
        value = getattr(obj, "completed_tasks", None)
        return value if value is not None else obj.tasks.filter(status__in=["TESTING_VERIFIED", "COMPLETED"]).count()


class TeamMemberSerializer(serializers.ModelSerializer):
    employee_detail = EmployeeListSerializer(source="employee", read_only=True)

    class Meta:
        model = TeamMember
        fields = ["id", "team", "employee", "employee_detail", "role_type", "allocation_percentage", "joined_at", "created_at"]
        read_only_fields = ["joined_at", "created_at"]

    def validate_allocation_percentage(self, value):
        if value < 1 or value > 100:
            raise serializers.ValidationError("Allocation must be between 1 and 100.")
        return value


class TeamSerializer(serializers.ModelSerializer):
    project_name = serializers.CharField(source="project.name", read_only=True)
    lead_detail = EmployeeListSerializer(source="lead", read_only=True)
    members_count = serializers.IntegerField(read_only=True)
    memberships = TeamMemberSerializer(many=True, read_only=True)

    class Meta:
        model = Team
        fields = [
            "id",
            "project",
            "project_name",
            "name",
            "team_type",
            "team_size",
            "description",
            "lead",
            "lead_detail",
            "members_count",
            "memberships",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]


class NotificationSerializer(serializers.ModelSerializer):
    project_name = serializers.CharField(source="project.name", read_only=True)
    task_title = serializers.CharField(source="task.title", read_only=True)
    task_priority = serializers.SerializerMethodField()
    task_status = serializers.CharField(source="task.status", read_only=True)
    task_due_date = serializers.DateField(source="task.due_date", read_only=True)
    leave_request_status = serializers.CharField(source="leave_request.status", read_only=True)
    leave_request_type = serializers.CharField(source="leave_request.request_type", read_only=True)
    leave_start_date = serializers.DateField(source="leave_request.start_date", read_only=True)
    leave_end_date = serializers.DateField(source="leave_request.end_date", read_only=True)

    class Meta:
        model = Notification
        fields = [
            "id",
            "title",
            "message",
            "notification_type",
            "project",
            "project_name",
            "task",
            "task_title",
            "task_priority",
            "task_status",
            "task_due_date",
            "leave_request",
            "leave_request_status",
            "leave_request_type",
            "leave_start_date",
            "leave_end_date",
            "chat_conversation_id",
            "chat_message_id",
            "is_read",
            "created_at",
        ]

    def get_task_priority(self, obj):
        if obj.title.startswith("Production push requested:"):
            return "URGENT"
        return obj.task.priority if obj.task_id else None


class AdminNotificationSerializer(serializers.ModelSerializer):
    project_name = serializers.CharField(source="project.name", read_only=True)
    task_title = serializers.CharField(source="task.title", read_only=True)
    task_priority = serializers.CharField(source="task.priority", read_only=True)
    task_status = serializers.CharField(source="task.status", read_only=True)
    task_due_date = serializers.DateField(source="task.due_date", read_only=True)
    employee_name = serializers.CharField(source="task.employee.user.full_name", read_only=True)
    leave_employee_name = serializers.CharField(source="leave_request.employee.user.full_name", read_only=True)
    leave_employee_department = serializers.CharField(source="leave_request.employee.department", read_only=True)
    leave_request_status = serializers.CharField(source="leave_request.status", read_only=True)
    leave_request_type = serializers.CharField(source="leave_request.request_type", read_only=True)
    leave_category = serializers.CharField(source="leave_request.leave_category", read_only=True)
    leave_start_date = serializers.DateField(source="leave_request.start_date", read_only=True)
    leave_end_date = serializers.DateField(source="leave_request.end_date", read_only=True)
    leave_total_days = serializers.IntegerField(source="leave_request.total_days", read_only=True)

    class Meta:
        model = AdminNotification
        fields = [
            "id",
            "title",
            "message",
            "notification_type",
            "project",
            "project_name",
            "task",
            "task_title",
            "task_priority",
            "task_status",
            "task_due_date",
            "employee_name",
            "leave_request",
            "leave_employee_name",
            "leave_employee_department",
            "leave_request_status",
            "leave_request_type",
            "leave_category",
            "leave_start_date",
            "leave_end_date",
            "leave_total_days",
            "chat_conversation_id",
            "chat_message_id",
            "is_read",
            "created_at",
        ]


class PushSubscriptionSerializer(serializers.ModelSerializer):
    keys = serializers.DictField(write_only=True)

    class Meta:
        model = PushSubscription
        fields = ["endpoint", "keys"]
        # Existing browser endpoints are deliberately refreshed by
        # `update_or_create` below. The model-level uniqueness validator would
        # otherwise reject the request before that idempotent update can run.
        extra_kwargs = {"endpoint": {"validators": []}}

    def validate_keys(self, value):
        if not value.get("p256dh") or not value.get("auth"):
            raise serializers.ValidationError("Subscription keys are incomplete.")
        return value

    def create(self, validated_data):
        keys = validated_data.pop("keys")
        user = self.context["request"].user
        employee = getattr(user, "employee_profile", None)
        subscription, _ = PushSubscription.objects.update_or_create(
            endpoint=validated_data["endpoint"],
            defaults={
                "employee": employee,
                "user": user,
                "p256dh": keys["p256dh"],
                "auth": keys["auth"],
                "user_agent": self.context["request"].META.get("HTTP_USER_AGENT", ""),
                "is_active": True,
            },
        )
        return subscription
