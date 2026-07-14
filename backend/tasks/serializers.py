from django.db.models import Q
from django.conf import settings
from rest_framework import serializers

from employees.models import EmployeeProfile
from employees.serializers import EmployeeListSerializer
from office_work_tracker.tenancy import scope_employees_for_admin
from projects.models import Team, TeamMember
from .models import DailySummarySettings, Task, TaskComment, TaskStatusHistory, TaskWorkAssignment


TESTER_DESIGNATION_KEYWORDS = ("tester", "testing", "qa", "quality")
FRONTEND_DESIGNATION_KEYWORDS = ("frontend", "front-end", "front end", "ui", "react", "angular", "vue")
TESTER_PROJECT_ROLES = {TeamMember.RoleType.TESTER, TeamMember.RoleType.QA_LEAD}
PREDEFINED_TASK_LABELS = {choice.value for choice in Task.TaskLabel}


def normalize_task_labels(value):
    if not isinstance(value, list):
        raise serializers.ValidationError("Task labels must be a list.")
    cleaned = []
    seen = set()
    for label in value:
        label = " ".join(str(label or "").strip().split())
        key = label.lower()
        if not label or key in seen:
            continue
        if len(label) > 40:
            raise serializers.ValidationError("Each task label must be 40 characters or fewer.")
        cleaned.append(label)
        seen.add(key)
    if not cleaned:
        raise serializers.ValidationError("Select or add at least one task label.")
    if len(cleaned) > 10:
        raise serializers.ValidationError("A task can have at most 10 labels.")
    return cleaned


def employee_belongs_to_project(employee, project):
    if not employee or not project:
        return False
    return Team.objects.filter(project=project).filter(Q(lead=employee) | Q(memberships__employee=employee)).distinct().exists()


def is_tester_employee(employee):
    designation = (employee.designation or "").strip().lower()
    department = (employee.department or "").strip().lower()
    text = f"{designation} {department}"
    if any(keyword in text for keyword in TESTER_DESIGNATION_KEYWORDS):
        return True
    return TeamMember.objects.filter(
        employee=employee,
    ).filter(
        Q(role_type__in=TESTER_PROJECT_ROLES) | Q(team__team_type=Team.TeamType.TESTING)
    ).exists()


def is_frontend_employee(employee):
    designation = (employee.designation or "").strip().lower()
    department = (employee.department or "").strip().lower()
    text = f"{designation} {department}"
    if any(keyword in text for keyword in FRONTEND_DESIGNATION_KEYWORDS):
        return True
    return TeamMember.objects.filter(
        employee=employee,
    ).filter(
        Q(role_type__in=[TeamMember.RoleType.DEVELOPER, TeamMember.RoleType.DESIGNER])
        | Q(team__team_type__in=[Team.TeamType.DEVELOPMENT, Team.TeamType.DESIGN])
    ).exists()


class DailySummarySettingsSerializer(serializers.ModelSerializer):
    recipient_emails = serializers.ListField(
        child=serializers.EmailField(),
        allow_empty=True,
        required=False,
    )
    cc_emails = serializers.ListField(
        child=serializers.EmailField(),
        allow_empty=True,
        required=False,
    )

    class Meta:
        model = DailySummarySettings
        fields = ["id", "enabled", "send_time", "recipient_emails", "cc_emails", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]

    def normalize_email_list(self, value):
        cleaned = []
        seen = set()
        for email in value:
            normalized = email.strip().lower()
            if normalized and normalized not in seen:
                cleaned.append(normalized)
                seen.add(normalized)
        return cleaned

    def validate_recipient_emails(self, value):
        return self.normalize_email_list(value)

    def validate_cc_emails(self, value):
        return self.normalize_email_list(value)

    def validate(self, attrs):
        enabled = attrs.get("enabled", getattr(self.instance, "enabled", False))
        recipients = attrs.get("recipient_emails", getattr(self.instance, "recipient_emails", []))
        if enabled and not recipients:
            raise serializers.ValidationError({"recipient_emails": "Add at least one recipient before enabling report emails."})
        return attrs


class TaskCommentSerializer(serializers.ModelSerializer):
    commented_by_name = serializers.CharField(source="commented_by.full_name", read_only=True)
    commented_by_role = serializers.CharField(source="commented_by.role", read_only=True)
    commented_by_profile_picture_url = serializers.SerializerMethodField()
    recipient_name = serializers.CharField(source="recipient.full_name", read_only=True)
    attachment_url = serializers.SerializerMethodField()

    class Meta:
        model = TaskComment
        fields = [
            "id",
            "task",
            "commented_by",
            "commented_by_name",
            "commented_by_role",
            "commented_by_profile_picture_url",
            "recipient",
            "recipient_name",
            "comment",
            "client_message_id",
            "attachment",
            "attachment_url",
            "attachment_name",
            "attachment_content_type",
            "attachment_size",
            "status",
            "delivered_at",
            "seen_at",
            "is_read",
            "created_at",
        ]
        read_only_fields = [
            "commented_by",
            "recipient",
            "attachment_url",
            "attachment_name",
            "attachment_content_type",
            "attachment_size",
            "status",
            "delivered_at",
            "seen_at",
            "is_read",
            "created_at",
        ]

    def get_attachment_url(self, obj):
        if not obj.attachment:
            return ""
        try:
            return obj.attachment.url
        except Exception:
            return ""

    def get_commented_by_profile_picture_url(self, obj):
        profile = getattr(obj.commented_by, "employee_profile", None)
        picture = getattr(profile, "profile_picture", None)
        if not picture:
            return ""
        try:
            return picture.url
        except Exception:
            return ""

    def validate_attachment(self, value):
        max_bytes = settings.TASK_COMMENT_ATTACHMENT_MAX_SIZE_MB * 1024 * 1024
        if value and value.size > max_bytes:
            raise serializers.ValidationError(f"Attachment must be {settings.TASK_COMMENT_ATTACHMENT_MAX_SIZE_MB} MB or smaller.")
        return value

    def validate(self, attrs):
        comment = (attrs.get("comment") or "").strip()
        attachment = attrs.get("attachment")
        if not comment and not attachment:
            raise serializers.ValidationError({"comment": "Type a message or attach a file."})
        attrs["comment"] = comment
        return attrs

    def create(self, validated_data):
        attachment = validated_data.get("attachment")
        if attachment:
            validated_data["attachment_name"] = attachment.name
            validated_data["attachment_content_type"] = getattr(attachment, "content_type", "") or "application/octet-stream"
            validated_data["attachment_size"] = attachment.size or 0
        return super().create(validated_data)


class TaskStatusHistorySerializer(serializers.ModelSerializer):
    changed_by_name = serializers.CharField(source="changed_by.full_name", read_only=True)

    class Meta:
        model = TaskStatusHistory
        fields = ["id", "previous_status", "new_status", "changed_by", "changed_by_name", "note", "created_at"]
        read_only_fields = fields


class TaskWorkAssignmentSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.user.full_name", read_only=True)
    employee_code = serializers.CharField(source="employee.c_code", read_only=True)

    class Meta:
        model = TaskWorkAssignment
        fields = [
            "id", "employee", "employee_name", "employee_code", "role", "status",
            "completion_count", "reopen_count", "last_outcome", "started_at", "completed_at", "updated_at",
        ]
        read_only_fields = fields


class TaskSerializer(serializers.ModelSerializer):
    employee_detail = EmployeeListSerializer(source="employee", read_only=True)
    tester_detail = EmployeeListSerializer(source="tester", read_only=True)
    testers = serializers.PrimaryKeyRelatedField(queryset=EmployeeProfile.objects.all(), many=True, required=False)
    tester_details = EmployeeListSerializer(source="testers", many=True, read_only=True)
    backend_developers = serializers.PrimaryKeyRelatedField(queryset=EmployeeProfile.objects.all(), many=True, required=False)
    backend_developer_details = EmployeeListSerializer(source="backend_developers", many=True, read_only=True)
    frontend_developers = serializers.PrimaryKeyRelatedField(queryset=EmployeeProfile.objects.all(), many=True, required=False)
    frontend_developer_details = EmployeeListSerializer(source="frontend_developers", many=True, read_only=True)
    assigned_by_name = serializers.CharField(source="assigned_by.full_name", read_only=True)
    assigned_by_role = serializers.CharField(source="assigned_by.role", read_only=True)
    project_name = serializers.CharField(source="project.name", read_only=True)
    team_name = serializers.CharField(source="team.name", read_only=True)
    task_label_display = serializers.CharField(source="get_task_label_display", read_only=True)
    task_bucket_display = serializers.CharField(source="get_task_bucket_display", read_only=True)
    comments = serializers.SerializerMethodField()
    status_history = serializers.SerializerMethodField()
    comments_count = serializers.SerializerMethodField()
    unread_comments_count = serializers.SerializerMethodField()
    viewer_status = serializers.SerializerMethodField()
    work_assignments = serializers.SerializerMethodField()
    viewer_work_assignments = serializers.SerializerMethodField()

    class Meta:
        model = Task
        fields = [
            "id",
            "employee",
            "employee_detail",
            "tester",
            "tester_detail",
            "testers",
            "tester_details",
            "backend_developers",
            "backend_developer_details",
            "frontend_developers",
            "frontend_developer_details",
            "project",
            "project_name",
            "team",
            "team_name",
            "title",
            "task_type",
            "task_label",
            "task_label_display",
            "task_labels",
            "task_bucket",
            "task_bucket_display",
            "description",
            "priority",
            "status",
            "viewer_status",
            "work_assignments",
            "viewer_work_assignments",
            "due_date",
            "assigned_by",
            "assigned_by_name",
            "assigned_by_role",
            "testing_requested_at",
            "testing_requested_by",
            "testing_status",
            "backend_production_requested_at",
            "backend_production_requested_by",
            "backend_production_pushed_at",
            "backend_production_pushed_by",
            "frontend_production_requested_at",
            "frontend_production_requested_by",
            "frontend_production_pushed_at",
            "frontend_production_pushed_by",
            "comments",
            "status_history",
            "comments_count",
            "unread_comments_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "assigned_by", "testing_requested_at", "testing_requested_by",
            "backend_production_requested_at", "backend_production_requested_by", "backend_production_pushed_at", "backend_production_pushed_by",
            "frontend_production_requested_at", "frontend_production_requested_by", "frontend_production_pushed_at", "frontend_production_pushed_by",
            "created_at", "updated_at",
        ]

    def get_comments(self, obj):
        # Conversation history is intentionally fetched from its paginated endpoint.
        return []

    def get_status_history(self, obj):
        prefetched = getattr(obj, "_prefetched_objects_cache", {})
        if "status_history" not in prefetched:
            return []
        return TaskStatusHistorySerializer(prefetched["status_history"], many=True).data

    def get_comments_count(self, obj):
        annotated = getattr(obj, "comments_count", None)
        if annotated is not None:
            return annotated
        prefetched = getattr(obj, "_prefetched_objects_cache", {})
        if "comments" in prefetched:
            return len(prefetched["comments"])
        return obj.comments.count()

    def get_unread_comments_count(self, obj):
        annotated = getattr(obj, "unread_comments_count", None)
        if annotated is not None:
            return annotated
        request = self.context.get("request")
        if not request or not request.user or not request.user.is_authenticated:
            return 0
        return obj.comments.filter(recipient=request.user, is_read=False).count()

    def get_viewer_status(self, obj):
        request = self.context.get("request")
        prefetched = getattr(obj, "_prefetched_objects_cache", {})
        prefetched_testers = prefetched.get("testers")
        tester_user_ids = {tester.user_id for tester in prefetched_testers} if prefetched_testers is not None else None
        has_tester = bool(obj.tester_id or (tester_user_ids is not None and tester_user_ids))
        is_current_tester = False
        if request and request.user and request.user.is_authenticated:
            is_current_tester = getattr(obj.tester, "user_id", None) == request.user.id
            if not is_current_tester:
                if tester_user_ids is not None:
                    is_current_tester = request.user.id in tester_user_ids
                else:
                    is_current_tester = obj.testers.filter(user=request.user).exists()
        if (
            request
            and request.user
            and request.user.is_authenticated
            and has_tester
            and obj.testing_requested_at
            and is_current_tester
            and getattr(obj.employee, "user_id", None) != request.user.id
        ):
            return obj.testing_status or Task.Status.PENDING
        return obj.status

    def _work_assignments(self, obj):
        prefetched = getattr(obj, "_prefetched_objects_cache", {})
        if "work_assignments" in prefetched:
            return list(prefetched["work_assignments"])
        return list(obj.work_assignments.select_related("employee__user").all())

    def get_work_assignments(self, obj):
        return TaskWorkAssignmentSerializer(self._work_assignments(obj), many=True).data

    def get_viewer_work_assignments(self, obj):
        request = self.context.get("request")
        if not request or not request.user or not request.user.is_authenticated:
            return []
        assignments = [item for item in self._work_assignments(obj) if item.employee.user_id == request.user.id]
        return TaskWorkAssignmentSerializer(assignments, many=True).data

    def validate_task_type(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("Select or enter a task type.")
        if len(value) > 80:
            raise serializers.ValidationError("Task type must be 80 characters or fewer.")
        return value

    def validate_task_labels(self, value):
        return normalize_task_labels(value)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if not data.get("task_labels") and data.get("task_label"):
            data["task_labels"] = [data["task_label"]]
        return data

    def validate(self, attrs):
        request = self.context.get("request")
        has_explicit_testers = "testers" in attrs
        employee = attrs.get("employee", getattr(self.instance, "employee", None))
        tester = attrs.get("tester", getattr(self.instance, "tester", None))
        testers = attrs.get("testers", list(getattr(self.instance, "testers", []).all()) if self.instance else [])
        backend_developers = attrs.get("backend_developers", list(getattr(self.instance, "backend_developers", []).all()) if self.instance else [])
        frontend_developers = attrs.get("frontend_developers", list(getattr(self.instance, "frontend_developers", []).all()) if self.instance else [])
        task_labels = attrs.get("task_labels")
        if task_labels is None and not self.instance:
            legacy_label = attrs.get("task_label")
            task_labels = [legacy_label] if legacy_label else [Task.TaskLabel.BACKEND]
            attrs["task_labels"] = normalize_task_labels(task_labels)
        if task_labels is not None:
            first_predefined = next((item for item in task_labels if item in PREDEFINED_TASK_LABELS), "")
            attrs["task_label"] = first_predefined
        if employee and not backend_developers:
            backend_developers = [employee]
            attrs["backend_developers"] = backend_developers
        if tester and not testers:
            testers = [tester]
            attrs["testers"] = testers
        if testers and not tester:
            attrs["tester"] = testers[0]
            tester = testers[0]
        if request and request.user and request.user.is_authenticated and employee:
            allowed = scope_employees_for_admin(employee.__class__.objects.all(), request.user).filter(id=employee.id).exists()
            if not allowed:
                raise serializers.ValidationError({"employee": "You do not have access to this employee's team."})
        if request and request.user and request.user.is_authenticated and tester:
            allowed = scope_employees_for_admin(tester.__class__.objects.all(), request.user).filter(id=tester.id).exists()
            if not allowed:
                raise serializers.ValidationError({"tester": "You do not have access to this tester's team."})
        for item in testers:
            if request and request.user and request.user.is_authenticated:
                allowed = scope_employees_for_admin(item.__class__.objects.all(), request.user).filter(id=item.id).exists()
                if not allowed:
                    raise serializers.ValidationError({"testers": "You do not have access to one or more selected testers."})
            if not is_tester_employee(item):
                field = "testers" if has_explicit_testers else "tester"
                raise serializers.ValidationError({field: "Select employees with tester or QA designation/role."})
        for item in backend_developers:
            if request and request.user and request.user.is_authenticated:
                allowed = scope_employees_for_admin(item.__class__.objects.all(), request.user).filter(id=item.id).exists()
                if not allowed:
                    raise serializers.ValidationError({"backend_developers": "You do not have access to one or more backend developers."})
        for item in frontend_developers:
            if request and request.user and request.user.is_authenticated:
                allowed = scope_employees_for_admin(item.__class__.objects.all(), request.user).filter(id=item.id).exists()
                if not allowed:
                    raise serializers.ValidationError({"frontend_developers": "You do not have access to one or more frontend developers."})
            if not is_frontend_employee(item):
                raise serializers.ValidationError({"frontend_developers": "Select employees from frontend, UI, design, or development roles."})
        project = attrs.get("project", getattr(self.instance, "project", None))
        team = attrs.get("team", getattr(self.instance, "team", None))
        if team and project and team.project_id != project.id:
            raise serializers.ValidationError({"team": "Selected team does not belong to the selected project."})
        if team and not project:
            attrs["project"] = team.project
            project = team.project
        if employee and team and not self.employee_belongs_to_team(employee, team):
            raise serializers.ValidationError({"employee": "Select an employee assigned to this team."})
        if employee and project and not team and self.project_has_members(project) and not self.employee_belongs_to_project(employee, project):
            raise serializers.ValidationError({"employee": "Select an employee assigned to this project."})
        for item in testers:
            if project and self.project_has_members(project) and not self.employee_belongs_to_project(item, project):
                raise serializers.ValidationError({"testers": "Select testers assigned to this project."})
            if employee and employee.id == item.id:
                raise serializers.ValidationError({"testers": "Tester must be different from the assigned developer."})
        for item in backend_developers:
            if project and self.project_has_members(project) and not self.employee_belongs_to_project(item, project):
                raise serializers.ValidationError({"backend_developers": "Select backend developers assigned to this project."})
        for item in frontend_developers:
            if project and self.project_has_members(project) and not self.employee_belongs_to_project(item, project):
                raise serializers.ValidationError({"frontend_developers": "Select frontend developers assigned to this project."})
        return attrs

    def employee_belongs_to_team(self, employee, team):
        return team.lead_id == employee.id or team.memberships.filter(employee=employee).exists()

    def project_has_members(self, project):
        return Team.objects.filter(project=project).filter(Q(lead__isnull=False) | Q(memberships__isnull=False)).distinct().exists()

    def employee_belongs_to_project(self, employee, project):
        return Team.objects.filter(project=project).filter(Q(lead=employee) | Q(memberships__employee=employee)).distinct().exists()


class EmployeeTaskStatusSerializer(serializers.ModelSerializer):
    class Meta:
        model = Task
        fields = ["status"]

    def validate_status(self, value):
        if value in {Task.Status.COMPLETED, Task.Status.BLOCKED, Task.Status.CANCELLED}:
            raise serializers.ValidationError("This status is not available in the task workflow.")
        return value


class EmployeeTaskCreateSerializer(serializers.ModelSerializer):
    testers = serializers.PrimaryKeyRelatedField(queryset=EmployeeProfile.objects.all(), many=True, required=False)
    backend_developers = serializers.PrimaryKeyRelatedField(queryset=EmployeeProfile.objects.all(), many=True, required=False)
    frontend_developers = serializers.PrimaryKeyRelatedField(queryset=EmployeeProfile.objects.all(), many=True, required=False)

    class Meta:
        model = Task
        fields = [
            "id",
            "employee",
            "tester",
            "testers",
            "backend_developers",
            "frontend_developers",
            "project",
            "team",
            "title",
            "task_type",
            "task_label",
            "task_labels",
            "description",
            "priority",
            "status",
            "due_date",
        ]
        read_only_fields = ["id"]

    def validate_project(self, project):
        request = self.context.get("request")
        employee = getattr(getattr(request, "user", None), "employee_profile", None)
        if not project:
            raise serializers.ValidationError("Select a project.")
        if not employee_belongs_to_project(employee, project):
            raise serializers.ValidationError("You can create tasks only for projects assigned to you.")
        return project

    def validate_employee(self, employee):
        request = self.context.get("request")
        if not employee or not employee.user.is_active:
            raise serializers.ValidationError("Select an active assignee.")
        if request and employee.user.organization_id != request.user.organization_id:
            raise serializers.ValidationError("Select an assignee from your organization.")
        return employee

    def validate_tester(self, tester):
        request = self.context.get("request")
        if not tester:
            return tester
        if not tester.user.is_active:
            raise serializers.ValidationError("Select an active tester.")
        if request and tester.user.organization_id != request.user.organization_id:
            raise serializers.ValidationError("Select a tester from your organization.")
        if not is_tester_employee(tester):
            raise serializers.ValidationError("Select an employee with a tester or QA designation/role.")
        return tester

    def validate_task_type(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("Select or enter a task type.")
        if len(value) > 80:
            raise serializers.ValidationError("Task type must be 80 characters or fewer.")
        return value

    def validate_task_labels(self, value):
        return normalize_task_labels(value)

    def validate_status(self, value):
        if value not in {Task.Status.PENDING, Task.Status.IN_PROGRESS}:
            raise serializers.ValidationError("Employee-created tasks can start only as Pending or In Progress.")
        return value

    def validate(self, attrs):
        request = self.context.get("request")
        project = attrs.get("project")
        assignee = attrs.get("employee")
        tester = attrs.get("tester")
        testers = attrs.get("testers", [])
        backend_developers = attrs.get("backend_developers", [])
        frontend_developers = attrs.get("frontend_developers", [])
        task_labels = attrs.get("task_labels")
        if task_labels is None:
            legacy_label = attrs.get("task_label")
            task_labels = [legacy_label] if legacy_label else [Task.TaskLabel.BACKEND]
            attrs["task_labels"] = normalize_task_labels(task_labels)
        attrs["task_label"] = next((item for item in task_labels if item in PREDEFINED_TASK_LABELS), "")
        if assignee and not backend_developers:
            backend_developers = [assignee]
            attrs["backend_developers"] = backend_developers
        if tester and not testers:
            attrs["testers"] = [tester]
            testers = attrs["testers"]
        if testers and not tester:
            attrs["tester"] = testers[0]
            tester = testers[0]
        team = attrs.get("team")
        if team and project and team.project_id != project.id:
            raise serializers.ValidationError({"team": "Selected team does not belong to the selected project."})
        if team and not project:
            attrs["project"] = team.project
            project = team.project
        if project and assignee and not employee_belongs_to_project(assignee, project):
            raise serializers.ValidationError({"employee": "Select an assignee who belongs to the selected project."})
        for item in testers:
            self.validate_tester(item)
            if project and not employee_belongs_to_project(item, project):
                raise serializers.ValidationError({"testers": "Select testers assigned to the selected project."})
            if assignee and assignee.id == item.id:
                raise serializers.ValidationError({"testers": "Tester must be different from the assigned developer."})
        for item in backend_developers:
            if not item.user.is_active:
                raise serializers.ValidationError({"backend_developers": "Select active backend developers."})
            if request and item.user.organization_id != request.user.organization_id:
                raise serializers.ValidationError({"backend_developers": "Select backend developers from your organization."})
            if project and not employee_belongs_to_project(item, project):
                raise serializers.ValidationError({"backend_developers": "Select backend developers assigned to the selected project."})
        for item in frontend_developers:
            if not item.user.is_active:
                raise serializers.ValidationError({"frontend_developers": "Select active frontend developers."})
            if request and item.user.organization_id != request.user.organization_id:
                raise serializers.ValidationError({"frontend_developers": "Select frontend developers from your organization."})
            if project and not employee_belongs_to_project(item, project):
                raise serializers.ValidationError({"frontend_developers": "Select frontend developers assigned to the selected project."})
        return attrs


class EmployeeCreatedTaskUpdateSerializer(EmployeeTaskCreateSerializer):
    class Meta(EmployeeTaskCreateSerializer.Meta):
        fields = EmployeeTaskCreateSerializer.Meta.fields

    def validate_status(self, value):
        if value in {Task.Status.COMPLETED, Task.Status.BLOCKED, Task.Status.CANCELLED}:
            raise serializers.ValidationError("This status is not available in the task workflow.")
        return value
