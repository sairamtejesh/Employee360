from rest_framework import serializers
from django.utils import timezone

from employees.serializers import EmployeeListSerializer
from tasks.models import Task
from .models import DailyWorkUpdate


class WorkUpdateTaskSerializer(serializers.ModelSerializer):
    project_name = serializers.CharField(source="project.name", read_only=True)

    class Meta:
        model = Task
        fields = ["id", "title", "status", "priority", "due_date", "project", "project_name"]


class DailyWorkUpdateSerializer(serializers.ModelSerializer):
    employee_detail = EmployeeListSerializer(source="employee", read_only=True)
    task_detail = WorkUpdateTaskSerializer(source="task", read_only=True)

    class Meta:
        model = DailyWorkUpdate
        fields = [
            "id",
            "employee",
            "employee_detail",
            "task",
            "task_detail",
            "work_date",
            "title",
            "description",
            "status",
            "time_spent_minutes",
            "remarks",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["employee", "created_at", "updated_at"]

    def validate_task(self, task):
        request = self.context.get("request")
        if request and request.user.role == "EMPLOYEE":
            if task and task.employee.user_id != request.user.id:
                raise serializers.ValidationError("You can only attach your own tasks.")
        return task

    def validate_title(self, value):
        value = value.strip()
        if len(value) < 3:
            raise serializers.ValidationError("Title must be at least 3 characters.")
        return value

    def validate_description(self, value):
        value = value.strip()
        if len(value) < 10:
            raise serializers.ValidationError("Description must be at least 10 characters.")
        return value

    def validate_time_spent_minutes(self, value):
        if value > 1440:
            raise serializers.ValidationError("Time spent cannot exceed 1440 minutes.")
        return value

    def validate(self, attrs):
        if attrs.get("task") and attrs["task"].status == Task.Status.CANCELLED:
            raise serializers.ValidationError({"task": "Cannot add updates to cancelled tasks."})
        work_date = attrs.get("work_date", getattr(self.instance, "work_date", None))
        if work_date and work_date > timezone.localdate():
            raise serializers.ValidationError({"work_date": "Work date cannot be in the future."})
        return attrs
