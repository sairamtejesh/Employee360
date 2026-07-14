import logging
import threading

from django.db import close_old_connections, transaction
from django.db.models import Case, Count, IntegerField, Prefetch, Q, Sum, When
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.generics import ListCreateAPIView, RetrieveUpdateDestroyAPIView, ListAPIView, UpdateAPIView
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.views import APIView

from accounts.models import User
from accounts.permissions import IsAdminUserRole, IsEmployeeUserRole
from employees.models import EmployeeProfile
from employees.serializers import EmployeeListSerializer
from office_work_tracker.pagination import paginated_api_response, pagination_payload
from office_work_tracker.realtime import broadcast_task_event, broadcast_to_user
from office_work_tracker.responses import api_response
from office_work_tracker.tenancy import scope_tasks_for_admin
from projects.models import AdminNotification, Notification, Project, Team
from projects.serializers import AdminNotificationSerializer, NotificationSerializer, ProjectSerializer, TeamSerializer
from projects.tasks import send_admin_notification_push_async, send_employee_notification_push_async, send_task_push_async
from .email_notifications import queue_task_assignment_email, queue_task_production_pushed_email, queue_task_production_request_email, queue_task_testing_email
from .models import DailySummarySettings, Task, TaskComment, TaskCommentVisibility, TaskStatusHistory, TaskWorkAssignment
from .pagination import TaskCommentPagination
from .presence import is_task_chat_active
from .serializers import DailySummarySettingsSerializer, EmployeeCreatedTaskUpdateSerializer, EmployeeTaskCreateSerializer, EmployeeTaskStatusSerializer, TaskCommentSerializer, TaskSerializer
from .work_tracking import update_role_work

logger = logging.getLogger(__name__)

ACTIVE_TASK_STATUSES = [
    Task.Status.PENDING,
    Task.Status.IN_PROGRESS,
    Task.Status.PUSHED_TO_TESTING,
    Task.Status.FRONTEND_PENDING,
    Task.Status.FRONTEND_IN_PROGRESS,
    Task.Status.REOPENED,
    Task.Status.BACKEND_REOPENED,
    Task.Status.FRONTEND_REOPENED,
    Task.Status.PRODUCTION_REQUESTED,
]
SUCCESS_TASK_STATUSES = [Task.Status.TESTING_VERIFIED, Task.Status.COMPLETED, Task.Status.PRODUCTION]
PRODUCTION_TASK_STATUSES = [Task.Status.PRODUCTION_REQUESTED, Task.Status.PRODUCTION]
PRODUCTION_TARGETS = {"BACKEND", "FRONTEND"}
WORKFLOW_STATUSES = set(ACTIVE_TASK_STATUSES + SUCCESS_TASK_STATUSES)
WORKFLOW_GROUPS = {
    "my_work": [
        Task.Status.PENDING,
        Task.Status.IN_PROGRESS,
        Task.Status.FRONTEND_PENDING,
        Task.Status.FRONTEND_IN_PROGRESS,
    ],
    "testing": [Task.Status.PUSHED_TO_TESTING],
    "reopened": [Task.Status.REOPENED, Task.Status.BACKEND_REOPENED, Task.Status.FRONTEND_REOPENED],
    "waiting": [Task.Status.PRODUCTION_REQUESTED],
    "completed": [Task.Status.TESTING_VERIFIED, Task.Status.COMPLETED, Task.Status.PRODUCTION],
}
DEVELOPER_TRANSITIONS = {
    Task.Status.PENDING: {Task.Status.IN_PROGRESS},
    Task.Status.IN_PROGRESS: {Task.Status.PUSHED_TO_TESTING},
    Task.Status.REOPENED: {Task.Status.IN_PROGRESS},
    Task.Status.BACKEND_REOPENED: {Task.Status.IN_PROGRESS},
    Task.Status.PRODUCTION_REQUESTED: {Task.Status.PRODUCTION},
}
TESTER_TRANSITIONS = {
    Task.Status.PENDING: {Task.Status.IN_PROGRESS},
    Task.Status.IN_PROGRESS: {
        Task.Status.TESTING_VERIFIED,
        Task.Status.FRONTEND_PENDING,
        Task.Status.REOPENED,
        Task.Status.BACKEND_REOPENED,
        Task.Status.FRONTEND_REOPENED,
    },
}
FRONTEND_TRANSITIONS = {
    Task.Status.FRONTEND_PENDING: {Task.Status.FRONTEND_IN_PROGRESS},
    Task.Status.FRONTEND_IN_PROGRESS: {Task.Status.PUSHED_TO_TESTING},
    Task.Status.REOPENED: {Task.Status.FRONTEND_IN_PROGRESS},
    Task.Status.FRONTEND_REOPENED: {Task.Status.FRONTEND_IN_PROGRESS},
}


def employee_profile_id_for(user):
    try:
        return user.employee_profile.id
    except EmployeeProfile.DoesNotExist:
        return None


def task_tester_ids_for(employee_id):
    return Task.testers.through.objects.filter(employeeprofile_id=employee_id).values("task_id")


def task_frontend_ids_for(employee_id):
    return Task.frontend_developers.through.objects.filter(employeeprofile_id=employee_id).values("task_id")


def task_backend_ids_for(employee_id):
    return Task.backend_developers.through.objects.filter(employeeprofile_id=employee_id).values("task_id")


def employee_visible_task_q(user, employee_id=None):
    employee_id = employee_id or employee_profile_id_for(user)
    if not employee_id:
        return Q(pk__in=[])
    return (
        Q(employee_id=employee_id)
        | Q(id__in=task_backend_ids_for(employee_id))
        | Q(tester_id=employee_id, testing_requested_at__isnull=False)
        | Q(id__in=task_tester_ids_for(employee_id), testing_requested_at__isnull=False)
        | Q(id__in=task_frontend_ids_for(employee_id))
    )


def developer_status_q(user, status, employee_id=None):
    employee_id = employee_id or employee_profile_id_for(user)
    base = Q(employee_id=employee_id) | Q(id__in=task_backend_ids_for(employee_id))
    if status == Task.Status.TESTING_VERIFIED:
        return base & Q(status__in=[Task.Status.TESTING_VERIFIED, Task.Status.PRODUCTION_REQUESTED])
    if status == Task.Status.PRODUCTION:
        return base & Q(status__in=[Task.Status.PRODUCTION_REQUESTED, Task.Status.PRODUCTION])
    return base & Q(status=status)


def tester_status_q(user, status, employee_id=None):
    employee_id = employee_id or employee_profile_id_for(user)
    base = (
        Q(tester_id=employee_id) | Q(id__in=task_tester_ids_for(employee_id))
    ) & Q(testing_requested_at__isnull=False) & ~Q(employee_id=employee_id)
    if status == Task.Status.PENDING:
        return base & Q(status=Task.Status.PUSHED_TO_TESTING) & (Q(testing_status=Task.Status.PENDING) | Q(testing_status__isnull=True))
    if status == Task.Status.TESTING_VERIFIED:
        return base & Q(testing_status__in=[Task.Status.TESTING_VERIFIED, Task.Status.PRODUCTION_REQUESTED])
    if status == Task.Status.PRODUCTION:
        return base & Q(testing_status=Task.Status.PRODUCTION)
    return base & Q(testing_status=status)


def frontend_status_q(user, status, employee_id=None):
    employee_id = employee_id or employee_profile_id_for(user)
    base = Q(id__in=task_frontend_ids_for(employee_id)) & ~Q(employee_id=employee_id)
    return base & Q(status=status)


def workflow_group_q(user, group, employee_id=None):
    """Return the exact role-aware filter used by grouped task tabs and their counts."""
    employee_id = employee_id or employee_profile_id_for(user)
    backend_base = Q(employee_id=employee_id) | Q(id__in=task_backend_ids_for(employee_id))
    tester_base = (
        Q(tester_id=employee_id) | Q(id__in=task_tester_ids_for(employee_id))
    ) & Q(testing_requested_at__isnull=False) & ~backend_base
    frontend_base = Q(id__in=task_frontend_ids_for(employee_id)) & ~backend_base
    if group == "my_work":
        tester_pending = Q(status=Task.Status.PUSHED_TO_TESTING) & (
            Q(testing_status=Task.Status.PENDING) | Q(testing_status__isnull=True)
        )
        return (
            backend_base & Q(status__in=[Task.Status.PENDING, Task.Status.IN_PROGRESS])
        ) | (
            tester_base & (tester_pending | Q(testing_status=Task.Status.IN_PROGRESS))
        ) | (
            frontend_base & Q(status__in=[Task.Status.FRONTEND_PENDING, Task.Status.FRONTEND_IN_PROGRESS])
        )
    if group == "testing":
        return (backend_base | frontend_base) & Q(status=Task.Status.PUSHED_TO_TESTING)
    if group == "reopened":
        return (
            backend_base & Q(status__in=[Task.Status.REOPENED, Task.Status.BACKEND_REOPENED])
        ) | (
            tester_base & Q(testing_status__in=[Task.Status.REOPENED, Task.Status.BACKEND_REOPENED, Task.Status.FRONTEND_REOPENED])
        ) | (
            frontend_base & Q(status__in=[Task.Status.REOPENED, Task.Status.FRONTEND_REOPENED])
        )
    if group == "waiting":
        return (
            backend_base & Q(status__in=[Task.Status.FRONTEND_PENDING, Task.Status.FRONTEND_IN_PROGRESS, Task.Status.FRONTEND_REOPENED, Task.Status.PRODUCTION_REQUESTED])
        ) | (
            tester_base & Q(testing_status__in=[Task.Status.FRONTEND_PENDING, Task.Status.FRONTEND_IN_PROGRESS, Task.Status.PRODUCTION_REQUESTED])
        ) | (
            frontend_base & Q(status=Task.Status.PRODUCTION_REQUESTED)
        )
    if group == "completed":
        return (
            backend_base & Q(status__in=SUCCESS_TASK_STATUSES)
        ) | (
            tester_base & Q(testing_status__in=SUCCESS_TASK_STATUSES)
        ) | (
            frontend_base & Q(status__in=SUCCESS_TASK_STATUSES)
        )
    return Q(pk__in=[])


def my_work_state_q(user, state, employee_id=None):
    """Filter My Work by the status the current employee sees."""
    employee_id = employee_id or employee_profile_id_for(user)
    backend_base = Q(employee_id=employee_id) | Q(id__in=task_backend_ids_for(employee_id))
    tester_base = (
        Q(tester_id=employee_id) | Q(id__in=task_tester_ids_for(employee_id))
    ) & Q(testing_requested_at__isnull=False) & ~backend_base
    frontend_base = Q(id__in=task_frontend_ids_for(employee_id)) & ~backend_base
    if state == Task.Status.PENDING:
        tester_pending = Q(status=Task.Status.PUSHED_TO_TESTING) & (
            Q(testing_status=Task.Status.PENDING) | Q(testing_status__isnull=True)
        )
        return (
            backend_base & Q(status=Task.Status.PENDING)
        ) | (
            tester_base & tester_pending
        ) | (
            frontend_base & Q(status=Task.Status.FRONTEND_PENDING)
        )
    if state == Task.Status.IN_PROGRESS:
        return (
            backend_base & Q(status=Task.Status.IN_PROGRESS)
        ) | (
            tester_base & Q(testing_status=Task.Status.IN_PROGRESS)
        ) | (
            frontend_base & Q(status=Task.Status.FRONTEND_IN_PROGRESS)
        )
    return Q(pk__in=[])


def employee_is_tester(task, user):
    if getattr(task, "tester_id", None) and getattr(task.tester, "user_id", None) == user.id:
        return True
    return task.testers.filter(user=user).exists()


def employee_is_frontend_developer(task, user):
    return task.frontend_developers.filter(user=user).exists()


def employee_is_backend_developer(task, user):
    return task.employee.user_id == user.id or task.backend_developers.filter(user=user).exists()


def task_testers(task):
    testers = list(task.testers.select_related("user").all())
    if task.tester_id and all(item.id != task.tester_id for item in testers):
        testers.insert(0, task.tester)
    return testers


def production_target_employees(task, target):
    if target == "FRONTEND":
        return list(task.frontend_developers.select_related("user").all())
    employees = list(task.backend_developers.select_related("user").all())
    if all(employee.id != task.employee_id for employee in employees):
        employees.insert(0, task.employee)
    return employees


def notify_employee(employee, task, title, message, notification_type=None):
    if not employee:
        return None
    notification = Notification.objects.create(
        employee=employee,
        project=task.project,
        task=task,
        title=title,
        message=message,
        notification_type=notification_type or Notification.NotificationType.TASK_UPDATED,
    )
    broadcast_to_user(employee.user_id, "notification.new", NotificationSerializer(notification).data)
    schedule_employee_notification_push(notification.id)
    return notification


def notify_many_employees(employees, task, title, message, notification_type=None):
    seen = set()
    for employee in employees:
        if not employee or employee.id in seen:
            continue
        seen.add(employee.id)
        notify_employee(employee, task, title, message, notification_type)


def record_task_status(task, previous_status, new_status, user, note=""):
    if previous_status == new_status and note != "created":
        return None
    return TaskStatusHistory.objects.create(
        task=task,
        previous_status=previous_status or "",
        new_status=new_status,
        changed_by=user,
        note=note,
    )


def serialize_task_for_request(task, request):
    task = Task.objects.select_related("employee__user", "tester__user", "assigned_by", "project", "team").prefetch_related(
        "testers__user",
        "backend_developers__user",
        "frontend_developers__user",
        "work_assignments__employee__user",
        Prefetch("status_history", queryset=TaskStatusHistory.objects.select_related("changed_by").order_by("created_at", "id"))
    ).annotate(
        comments_count=Count("comments", distinct=True),
        unread_comments_count=Count(
            "comments",
            filter=Q(comments__recipient=request.user, comments__is_read=False),
            distinct=True,
        ),
    ).get(pk=task.pk)
    return TaskSerializer(task, context={"request": request}).data


def queue_task_push(task):
    try:
        send_task_push_async.delay(task.id)
    except Exception:
        logger.exception("Task push queueing failed for task_id=%s.", task.id)


def queue_employee_notification_push(notification):
    try:
        send_employee_notification_push_async.delay(notification.id)
    except Exception:
        logger.exception("Employee notification push queueing failed for notification_id=%s.", notification.id)


def queue_admin_notification_push(notification):
    try:
        send_admin_notification_push_async.delay(notification.id)
    except Exception:
        logger.exception("Admin notification push queueing failed for notification_id=%s.", notification.id)


def schedule_employee_notification_push(notification_id):
    def start_worker():
        def queue_push():
            try:
                send_employee_notification_push_async.delay(notification_id)
            except Exception:
                logger.exception("Employee notification push queueing failed for notification_id=%s.", notification_id)

        threading.Thread(target=queue_push, daemon=True).start()

    transaction.on_commit(start_worker)


def schedule_admin_notification_push(notification_id):
    def start_worker():
        def queue_push():
            try:
                send_admin_notification_push_async.delay(notification_id)
            except Exception:
                logger.exception("Admin notification push queueing failed for notification_id=%s.", notification_id)

        threading.Thread(target=queue_push, daemon=True).start()

    transaction.on_commit(start_worker)


def queue_task_created_side_effects(task_id):
    try:
        close_old_connections()
        task = Task.objects.select_related("employee__user", "employee__user__organization", "assigned_by", "project", "team").get(id=task_id)
        queue_task_push(task)
        queue_task_assignment_email(task)
    except Exception:
        logger.exception("Task created side effects failed for task_id=%s.", task_id)
    finally:
        close_old_connections()


def schedule_task_created_side_effects(task_id):
    def start_worker():
        threading.Thread(target=queue_task_created_side_effects, args=(task_id,), daemon=True).start()

    transaction.on_commit(start_worker)


def queue_task_updated_side_effects(task_id):
    try:
        close_old_connections()
        task = Task.objects.select_related("employee__user").get(id=task_id)
        queue_task_push(task)
    except Exception:
        logger.exception("Task updated side effects failed for task_id=%s.", task_id)
    finally:
        close_old_connections()


def schedule_task_updated_side_effects(task_id):
    def start_worker():
        threading.Thread(target=queue_task_updated_side_effects, args=(task_id,), daemon=True).start()

    transaction.on_commit(start_worker)


def create_task_assignment_notification(task, title=None, message=None, schedule_side_effects=True):
    notification = Notification.objects.create(
        employee=task.employee,
        project=task.project,
        task=task,
        title=title or f"New task assigned: {task.title}",
        message=message or f"You were assigned a {task.priority.lower()} priority task.",
        notification_type=Notification.NotificationType.TASK_ASSIGNED,
    )
    if schedule_side_effects:
        schedule_task_created_side_effects(task.id)
    return notification


def create_task_moved_to_backlog_notification(task):
    notification = Notification.objects.create(
        employee=task.employee,
        project=task.project,
        task=task,
        title=f"Task moved to backlog: {task.title}",
        message="This task was moved back to backlog and removed from your active task list.",
        notification_type=Notification.NotificationType.TASK_UPDATED,
    )
    schedule_employee_notification_push(notification.id)
    return notification


def employee_project_queryset(user):
    return Project.objects.filter(
        Q(teams__lead__user=user) | Q(teams__memberships__employee__user=user)
    ).distinct()


def employee_project_member_queryset(project):
    return EmployeeProfile.objects.select_related("user").filter(
        user__is_active=True,
    ).filter(
        Q(leading_teams__project=project) | Q(team_memberships__team__project=project)
    ).distinct().order_by("user__full_name", "id")


def employee_can_access_project(user, project):
    return employee_project_queryset(user).filter(id=project.id).exists()


def update_comment_delivery(task, recipient, target_status):
    now = timezone.now()
    comments = task.comments.filter(recipient=recipient).exclude(status=TaskComment.MessageStatus.SEEN)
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
    if updated:
        broadcast_task_comment_event(task, {
            "action": "message_status",
            "task_id": task.id,
            "comment_ids": comment_ids,
            "status": target_status,
            "seen_at": now.isoformat() if target_status == TaskComment.MessageStatus.SEEN else None,
            "updated_count": updated,
        })
    return updated


def mark_visible_comments_delivered(task_ids, recipient):
    if not task_ids:
        return 0
    return TaskComment.objects.filter(
        task_id__in=task_ids,
        recipient=recipient,
        status=TaskComment.MessageStatus.SENT,
    ).update(status=TaskComment.MessageStatus.DELIVERED, delivered_at=timezone.now())


def comment_notification_message(user, comment):
    preview = (comment.comment or "").strip()
    if preview:
        return f"{user.full_name}: {preview[:160]}"
    if comment.attachment_name:
        return f"{user.full_name} attached {comment.attachment_name}"
    return f"{user.full_name} sent an attachment."


def visible_task_comments(task, user):
    return TaskComment.objects.select_related("commented_by__employee_profile", "recipient").filter(task=task).exclude(
        visibility_overrides__user=user
    )


def task_participant_user_ids(task):
    user_ids = {task.employee.user_id, task.assigned_by_id}
    if task.tester_id:
        user_ids.add(task.tester.user_id)
    user_ids.update(task.backend_developers.values_list("user_id", flat=True))
    user_ids.update(task.frontend_developers.values_list("user_id", flat=True))
    user_ids.update(task.testers.values_list("user_id", flat=True))
    return {user_id for user_id in user_ids if user_id}


def broadcast_task_comment_event(task, payload, only_user_id=None):
    recipients = {only_user_id} if only_user_id else task_participant_user_ids(task)
    for user_id in recipients:
        if user_id:
            broadcast_to_user(user_id, "task.update", payload)


def notify_task_comment_recipient(task, recipient, title, comment):
    if not recipient or is_task_chat_active(recipient.id, task.id):
        return None
    if recipient.role == User.Role.EMPLOYEE and hasattr(recipient, "employee_profile"):
        notification = Notification.objects.create(
            employee=recipient.employee_profile,
            project=task.project,
            task=task,
            title=title,
            message=comment_notification_message(comment.commented_by, comment),
            notification_type=Notification.NotificationType.TASK_COMMENT,
        )
        broadcast_to_user(recipient.id, "notification.new", NotificationSerializer(notification).data)
        schedule_employee_notification_push(notification.id)
        return notification
    notification = AdminNotification.objects.create(
        user=recipient,
        project=task.project,
        task=task,
        title=title,
        message=comment_notification_message(comment.commented_by, comment),
        notification_type=AdminNotification.NotificationType.TASK_COMMENT,
    )
    broadcast_to_user(recipient.id, "notification.new", AdminNotificationSerializer(notification).data)
    schedule_admin_notification_push(notification.id)
    return notification


def save_task_comment(serializer, task, user, recipient):
    client_message_id = serializer.validated_data.get("client_message_id")
    if client_message_id:
        existing = TaskComment.objects.filter(
            task=task, commented_by=user, client_message_id=client_message_id
        ).first()
        if existing:
            return existing, False
    comment = serializer.save(
        task=task,
        commented_by=user,
        recipient=recipient,
        status=TaskComment.MessageStatus.DELIVERED,
        delivered_at=timezone.now(),
    )
    return comment, True


class AdminTaskListCreateView(ListCreateAPIView):
    permission_classes = [IsAdminUserRole]
    serializer_class = TaskSerializer
    required_admin_screen = "tasks"

    def get_queryset(self):
        queryset = (
            Task.objects.select_related("employee__user", "tester__user", "assigned_by", "project", "team")
            .prefetch_related("testers__user", "backend_developers__user", "frontend_developers__user", "work_assignments__employee__user")
            .annotate(
                comments_count=Count("comments", distinct=True),
                unread_comments_count=Count(
                    "comments",
                    filter=Q(comments__recipient=self.request.user, comments__is_read=False),
                    distinct=True,
                )
            )
        )
        queryset = scope_tasks_for_admin(queryset, self.request.user)
        employee = self.request.query_params.get("employee")
        tester = self.request.query_params.get("tester")
        frontend_developer = self.request.query_params.get("frontend_developer")
        project = self.request.query_params.get("project")
        team = self.request.query_params.get("team")
        employee_team = self.request.query_params.get("employee_team")
        status = self.request.query_params.get("status")
        priority = self.request.query_params.get("priority")
        bucket = self.request.query_params.get("bucket") or Task.TaskBucket.NORMAL
        search = self.request.query_params.get("search")
        if bucket in {Task.TaskBucket.NORMAL, Task.TaskBucket.BACKLOG}:
            queryset = queryset.filter(task_bucket=bucket)
        if employee:
            queryset = queryset.filter(employee_id=employee)
        if tester:
            queryset = queryset.filter(Q(tester_id=tester) | Q(testers__id=tester)).distinct()
        if frontend_developer:
            queryset = queryset.filter(frontend_developers__id=frontend_developer).distinct()
        if project:
            queryset = queryset.filter(project_id=project)
        if team in {"IT", "SALES", "MARKETING"}:
            queryset = queryset.filter(employee__team=team)
        elif team:
            queryset = queryset.filter(team_id=team)
        if employee_team:
            queryset = queryset.filter(employee__team__iexact=employee_team)
        if status:
            queryset = queryset.filter(status=status)
        if priority:
            queryset = queryset.filter(priority=priority)
        if search:
            queryset = queryset.filter(Q(title__icontains=search) | Q(description__icontains=search))
        return queryset.order_by("-created_at")

    def list(self, request, *args, **kwargs):
        queryset = self.get_queryset()
        page = self.paginate_queryset(queryset)
        if page is not None:
            mark_visible_comments_delivered([task.id for task in page], request.user)
            serializer = self.get_serializer(page, many=True)
            return api_response(True, "Tasks fetched.", pagination_payload(self.paginator, serializer))
        mark_visible_comments_delivered(list(queryset.values_list("id", flat=True)), request.user)
        return api_response(True, "Tasks fetched.", self.get_serializer(queryset, many=True).data)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        task = serializer.save(assigned_by=request.user)
        record_task_status(task, "", task.status, request.user, "created")
        serialized_task = self.get_serializer(task).data
        if task.task_bucket == Task.TaskBucket.NORMAL:
            notification = create_task_assignment_notification(task)
            broadcast_to_user(task.employee.user_id, "notification.new", NotificationSerializer(notification).data)
            notify_many_employees(
                task.backend_developers.exclude(id=task.employee_id).select_related("user"),
                task,
                f"Backend task assigned: {task.title}",
                "You have been added as a backend developer for this task.",
                Notification.NotificationType.TASK_ASSIGNED,
            )
            if task.frontend_developers.exists():
                notify_many_employees(
                    task.frontend_developers.select_related("user"),
                    task,
                    f"Frontend task assigned: {task.title}",
                    "You have been added as an optional frontend developer for this task.",
                    Notification.NotificationType.TASK_ASSIGNED,
                )
            broadcast_task_event(task, "created", {"task": serialized_task})
            return api_response(True, "Task assigned.", serialized_task, 201)
        return api_response(True, "Backlog task saved.", serialized_task, 201)


class AdminDailySummarySettingsView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "email_settings"

    def get_settings(self, request):
        settings_obj, _ = DailySummarySettings.objects.get_or_create(organization=request.user.organization)
        return settings_obj

    def get(self, request):
        serializer = DailySummarySettingsSerializer(self.get_settings(request))
        return api_response(True, "Report summary settings fetched.", serializer.data)

    def put(self, request):
        settings_obj = self.get_settings(request)
        serializer = DailySummarySettingsSerializer(settings_obj, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save(updated_by=request.user)
        return api_response(True, "Report summary settings saved.", serializer.data)


class AdminTaskDetailView(RetrieveUpdateDestroyAPIView):
    permission_classes = [IsAdminUserRole]
    serializer_class = TaskSerializer
    required_admin_screen = "tasks"
    def get_queryset(self):
        queryset = Task.objects.select_related("employee__user", "tester__user", "assigned_by", "project", "team").prefetch_related(
            "testers__user",
            "backend_developers__user",
            "frontend_developers__user",
            "work_assignments__employee__user",
            Prefetch("comments", queryset=TaskComment.objects.select_related("commented_by__employee_profile", "recipient").order_by("created_at")),
            Prefetch("status_history", queryset=TaskStatusHistory.objects.select_related("changed_by").order_by("created_at", "id")),
        )
        if getattr(self.request.user, "role", None) == User.Role.SUB_ADMIN:
            return queryset.filter(employee__user__organization=self.request.user.organization)
        return scope_tasks_for_admin(queryset, self.request.user)

    def retrieve(self, request, *args, **kwargs):
        return api_response(True, "Task fetched.", self.get_serializer(self.get_object()).data)

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        old_status = instance.status
        old_bucket = instance.task_bucket
        serializer = self.get_serializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        task = serializer.save()
        if task.status != old_status:
            if task.status == Task.Status.PUSHED_TO_TESTING and task.tester_id and not task.testing_requested_at:
                task.testing_requested_at = timezone.now()
                task.testing_requested_by = request.user
                task.testing_status = Task.Status.PENDING
                task.save(update_fields=["testing_requested_at", "testing_requested_by", "testing_status", "updated_at"])
            if task.status in {Task.Status.REOPENED, Task.Status.BACKEND_REOPENED, Task.Status.FRONTEND_REOPENED}:
                task.testing_status = task.status
                task.save(update_fields=["testing_status", "updated_at"])
            record_task_status(task, old_status, task.status, request.user)
        if task.task_bucket == Task.TaskBucket.NORMAL and task.status != old_status and task.status in SUCCESS_TASK_STATUSES:
            notification, created = AdminNotification.objects.get_or_create(
                user=task.assigned_by,
                task=task,
                notification_type=AdminNotification.NotificationType.TASK_COMPLETED,
                defaults={
                    "project": task.project,
                    "title": f"Task completed: {task.title}",
                    "message": f"{task.employee.user.full_name} marked the task as completed.",
                },
            )
            if created:
                broadcast_to_user(task.assigned_by_id, "notification.new", AdminNotificationSerializer(notification).data)
        serialized_task = serialize_task_for_request(task, request)
        if old_bucket == Task.TaskBucket.NORMAL and task.task_bucket == Task.TaskBucket.BACKLOG:
            notification = create_task_moved_to_backlog_notification(task)
            broadcast_to_user(task.employee.user_id, "notification.new", NotificationSerializer(notification).data)
        elif task.task_bucket == Task.TaskBucket.NORMAL:
            notification = Notification.objects.create(
                employee=task.employee,
                project=task.project,
                task=task,
                title=f"Task updated: {task.title}",
                message=f"Task status is now {task.status.replace('_', ' ').title()}.",
                notification_type=Notification.NotificationType.TASK_UPDATED,
            )
            schedule_task_updated_side_effects(task.id)
            broadcast_to_user(task.employee.user_id, "notification.new", NotificationSerializer(notification).data)
        broadcast_task_event(task, "updated", {"task": serialized_task})
        return api_response(True, "Task updated.", serialized_task)

    def destroy(self, request, *args, **kwargs):
        self.get_object().delete()
        return api_response(True, "Task deleted.", None)


class AdminTaskSendView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "tasks"

    def post(self, request, pk):
        task = get_object_or_404(
            scope_tasks_for_admin(Task.objects.select_related("employee__user", "project", "team", "assigned_by"), request.user),
            pk=pk,
        )
        if task.task_bucket == Task.TaskBucket.NORMAL:
            return api_response(True, "Task is already in active tasks.", TaskSerializer(task, context={"request": request}).data)
        task.task_bucket = Task.TaskBucket.NORMAL
        task.save(update_fields=["task_bucket", "updated_at"])
        if not task.status:
            task.status = Task.Status.PENDING
            task.save(update_fields=["status", "updated_at"])
        if not task.status_history.exists():
            record_task_status(task, "", task.status, request.user, "sent_from_backlog")
        notification = create_task_assignment_notification(
            task,
            title=f"Backlog task assigned: {task.title}",
            message=f"A backlog task was moved to your active task list with {task.priority.lower()} priority.",
        )
        serialized_task = TaskSerializer(task, context={"request": request}).data
        broadcast_to_user(task.employee.user_id, "notification.new", NotificationSerializer(notification).data)
        broadcast_task_event(task, "sent_from_backlog", {"task": serialized_task})
        return api_response(True, "Task sent to employee tasks.", serialized_task)


class AdminTaskMoveBacklogView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "tasks"

    def post(self, request, pk):
        task = get_object_or_404(
            scope_tasks_for_admin(Task.objects.select_related("employee__user", "project", "team", "assigned_by"), request.user),
            pk=pk,
        )
        if task.task_bucket == Task.TaskBucket.BACKLOG:
            return api_response(True, "Task is already in backlog.", TaskSerializer(task, context={"request": request}).data)
        task.task_bucket = Task.TaskBucket.BACKLOG
        task.save(update_fields=["task_bucket", "updated_at"])
        notification = create_task_moved_to_backlog_notification(task)
        serialized_task = TaskSerializer(task, context={"request": request}).data
        broadcast_to_user(task.employee.user_id, "notification.new", NotificationSerializer(notification).data)
        broadcast_task_event(task, "moved_to_backlog", {"task": serialized_task})
        return api_response(True, "Task moved to backlog.", serialized_task)


class EmployeeTaskProjectListView(ListAPIView):
    permission_classes = [IsEmployeeUserRole]
    serializer_class = ProjectSerializer
    required_employee_screen = "tasks"

    def get_queryset(self):
        return employee_project_queryset(self.request.user).annotate(
            teams_count=Count("teams", distinct=True),
            tasks_count=Count("tasks", filter=Q(tasks__task_bucket=Task.TaskBucket.NORMAL), distinct=True),
            completed_tasks=Count("tasks", filter=Q(tasks__status__in=SUCCESS_TASK_STATUSES, tasks__task_bucket=Task.TaskBucket.NORMAL), distinct=True),
        ).order_by("name", "id")

    def list(self, request, *args, **kwargs):
        return paginated_api_response(self, self.get_queryset(), "Task projects fetched.")


class EmployeeTaskProjectMemberListView(ListAPIView):
    permission_classes = [IsEmployeeUserRole]
    serializer_class = EmployeeListSerializer
    required_employee_screen = "tasks"

    def get_project(self):
        project = get_object_or_404(Project.objects.all(), pk=self.kwargs["pk"])
        if not employee_can_access_project(self.request.user, project):
            return None
        return project

    def get_queryset(self):
        project = self.get_project()
        if not project:
            return EmployeeProfile.objects.none()
        return employee_project_member_queryset(project)

    def list(self, request, *args, **kwargs):
        project = self.get_project()
        if not project:
            return api_response(False, "You can view members only for projects assigned to you.", None, 403)
        return paginated_api_response(self, employee_project_member_queryset(project), "Project members fetched.")


class EmployeeTaskProjectTeamListView(ListAPIView):
    permission_classes = [IsEmployeeUserRole]
    serializer_class = TeamSerializer
    required_employee_screen = "tasks"

    def get_project(self):
        project = get_object_or_404(Project.objects.all(), pk=self.kwargs["pk"])
        if not employee_can_access_project(self.request.user, project):
            return None
        return project

    def get_queryset(self):
        project = self.get_project()
        if not project:
            return Team.objects.none()
        return (
            Team.objects.select_related("project", "lead__user")
            .prefetch_related("memberships__employee__user")
            .filter(project=project)
            .annotate(members_count=Count("memberships", distinct=True))
            .order_by("team_type", "name", "id")
        )

    def list(self, request, *args, **kwargs):
        project = self.get_project()
        if not project:
            return api_response(False, "You can view teams only for projects assigned to you.", None, 403)
        return paginated_api_response(self, self.get_queryset(), "Project teams fetched.")


class EmployeeProjectTaskListView(ListAPIView):
    permission_classes = [IsEmployeeUserRole]
    serializer_class = TaskSerializer
    required_employee_screen = "tasks"

    def get_project(self):
        project_id = self.request.query_params.get("project")
        if not project_id:
            return None
        project = get_object_or_404(Project.objects.all(), pk=project_id)
        if not employee_can_access_project(self.request.user, project):
            return None
        return project

    def get_queryset(self):
        project = self.get_project()
        if not project:
            return Task.objects.none()
        queryset = (
            Task.objects.select_related("employee__user", "tester__user", "assigned_by", "project", "team")
            .prefetch_related("testers__user", "backend_developers__user", "frontend_developers__user", "work_assignments__employee__user")
            .filter(project=project, task_bucket=Task.TaskBucket.NORMAL)
            .annotate(
                comments_count=Count("comments", distinct=True),
                unread_comments_count=Count(
                    "comments",
                    filter=Q(comments__recipient=self.request.user, comments__is_read=False),
                    distinct=True,
                )
            )
        )
        search = self.request.query_params.get("search")
        status = self.request.query_params.get("status")
        priority = self.request.query_params.get("priority")
        employee = self.request.query_params.get("employee")
        if search:
            queryset = queryset.filter(Q(title__icontains=search) | Q(description__icontains=search))
        if status:
            queryset = queryset.filter(status=status)
        if priority:
            queryset = queryset.filter(priority=priority)
        if employee:
            queryset = queryset.filter(employee_id=employee)
        return queryset.order_by("-created_at", "-id")

    def list(self, request, *args, **kwargs):
        project_id = request.query_params.get("project")
        if not project_id:
            return api_response(False, "Select a project to view project tasks.", None, 400)
        project = get_object_or_404(Project.objects.all(), pk=project_id)
        if not employee_can_access_project(request.user, project):
            return api_response(False, "You can view tasks only for projects assigned to you.", None, 403)
        page = self.paginate_queryset(self.get_queryset())
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return api_response(True, "Project tasks fetched.", pagination_payload(self.paginator, serializer))
        return api_response(True, "Project tasks fetched.", self.get_serializer(self.get_queryset(), many=True).data)


class EmployeeCreatedTaskListView(ListAPIView):
    permission_classes = [IsEmployeeUserRole]
    serializer_class = TaskSerializer
    required_employee_screen = "tasks"

    def get_queryset(self):
        queryset = (
            Task.objects.select_related("employee__user", "tester__user", "assigned_by", "project", "team")
            .prefetch_related("testers__user", "backend_developers__user", "frontend_developers__user", "work_assignments__employee__user")
            .filter(assigned_by=self.request.user, task_bucket=Task.TaskBucket.NORMAL)
            .annotate(
                comments_count=Count("comments", distinct=True),
                unread_comments_count=Count(
                    "comments",
                    filter=Q(comments__recipient=self.request.user, comments__is_read=False),
                    distinct=True,
                )
            )
        )
        search = self.request.query_params.get("search")
        status = self.request.query_params.get("status")
        priority = self.request.query_params.get("priority")
        employee = self.request.query_params.get("employee")
        project = self.request.query_params.get("project")
        if search:
            queryset = queryset.filter(Q(title__icontains=search) | Q(description__icontains=search))
        if status:
            queryset = queryset.filter(status=status)
        if priority:
            queryset = queryset.filter(priority=priority)
        if employee:
            queryset = queryset.filter(employee_id=employee)
        if project:
            queryset = queryset.filter(project_id=project)
        return queryset.order_by("-created_at", "-id")

    def list(self, request, *args, **kwargs):
        page = self.paginate_queryset(self.get_queryset())
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return api_response(True, "Created tasks fetched.", pagination_payload(self.paginator, serializer))
        return api_response(True, "Created tasks fetched.", self.get_serializer(self.get_queryset(), many=True).data)


class EmployeeCreatedTaskDetailView(RetrieveUpdateDestroyAPIView):
    permission_classes = [IsEmployeeUserRole]
    serializer_class = EmployeeCreatedTaskUpdateSerializer
    required_employee_screen = "tasks"

    def get_queryset(self):
        return (
            Task.objects.select_related("employee__user", "tester__user", "assigned_by", "project", "team")
            .prefetch_related("testers__user", "backend_developers__user", "frontend_developers__user")
            .filter(assigned_by=self.request.user, task_bucket=Task.TaskBucket.NORMAL)
        )

    def retrieve(self, request, *args, **kwargs):
        return api_response(True, "Task fetched.", TaskSerializer(self.get_object(), context={"request": request}).data)

    def update(self, request, *args, **kwargs):
        task = self.get_object()
        old_status = task.status
        serializer = self.get_serializer(task, data=request.data, partial=True, context={"request": request})
        serializer.is_valid(raise_exception=True)
        task = serializer.save()
        if task.status != old_status:
            record_task_status(task, old_status, task.status, request.user)
        serialized_task = TaskSerializer(task, context={"request": request}).data
        notification = Notification.objects.create(
            employee=task.employee,
            project=task.project,
            task=task,
            title=f"Task updated: {task.title}",
            message=f"{request.user.full_name} updated this task.",
            notification_type=Notification.NotificationType.TASK_UPDATED,
        )
        schedule_task_updated_side_effects(task.id)
        broadcast_to_user(task.employee.user_id, "notification.new", NotificationSerializer(notification).data)
        broadcast_task_event(task, "updated", {"task": serialized_task})
        return api_response(True, "Task updated.", serialized_task)

    def destroy(self, request, *args, **kwargs):
        task = self.get_object()
        task.delete()
        broadcast_task_event(task, "deleted", {"task_id": task.id})
        return api_response(True, "Task deleted.", None)


class EmployeeTaskDetailView(APIView):
    permission_classes = [IsEmployeeUserRole]
    required_employee_screen = "tasks"

    def get_visible_queryset(self, request):
        visible_projects = employee_project_queryset(request.user).values("id")
        employee_id = employee_profile_id_for(request.user)
        return (
            Task.objects.select_related("employee__user", "tester__user", "assigned_by", "project", "team")
            .prefetch_related(
                "testers__user",
                "backend_developers__user",
                "frontend_developers__user",
                "work_assignments__employee__user",
                Prefetch("status_history", queryset=TaskStatusHistory.objects.select_related("changed_by").order_by("created_at", "id")),
                Prefetch("comments", queryset=TaskComment.objects.select_related("commented_by__employee_profile", "recipient").order_by("created_at"))
            )
            .filter(task_bucket=Task.TaskBucket.NORMAL)
            .filter(
                employee_visible_task_q(request.user, employee_id)
                | Q(assigned_by=request.user)
                | Q(project_id__in=visible_projects)
            )
        )

    def get(self, request, pk):
        if not Task.objects.filter(pk=pk, task_bucket=Task.TaskBucket.NORMAL).exists():
            return api_response(False, "Task not found.", None, 404)
        task = self.get_visible_queryset(request).filter(pk=pk).first()
        if not task:
            return api_response(False, "You do not have permission to view this task.", None, 403)
        return api_response(True, "Task fetched.", TaskSerializer(task, context={"request": request}).data)


class EmployeeTaskListView(ListCreateAPIView):
    permission_classes = [IsEmployeeUserRole]
    serializer_class = TaskSerializer
    required_employee_screen = "tasks"

    def get_serializer_class(self):
        if self.request.method == "POST":
            return EmployeeTaskCreateSerializer
        return TaskSerializer

    def get_required_employee_screens(self):
        if self.request.query_params.get("dashboard") == "true":
            return ["dashboard", "tasks"]
        if self.request.method == "GET":
            return ["tasks", "work_updates"]
        return [self.required_employee_screen]

    def get_queryset(self):
        employee_id = employee_profile_id_for(self.request.user)
        return (
            Task.objects.select_related("employee__user", "tester__user", "assigned_by", "project", "team")
            .prefetch_related("testers__user", "backend_developers__user", "frontend_developers__user", "work_assignments__employee__user")
            .filter(employee_visible_task_q(self.request.user, employee_id))
            .filter(task_bucket=Task.TaskBucket.NORMAL)
            .annotate(
                comments_count=Count("comments", distinct=True),
                unread_comments_count=Count(
                    "comments",
                    filter=Q(comments__recipient=self.request.user, comments__is_read=False),
                    distinct=True,
                )
            )
            .order_by("-created_at")
        )

    def list(self, request, *args, **kwargs):
        queryset = self.get_queryset()
        if request.query_params.get("dashboard") == "true":
            today = timezone.localdate()
            employee_id = employee_profile_id_for(request.user)
            open_statuses = [
                Task.Status.PENDING,
                Task.Status.IN_PROGRESS,
                Task.Status.PUSHED_TO_TESTING,
                Task.Status.FRONTEND_PENDING,
                Task.Status.FRONTEND_IN_PROGRESS,
                Task.Status.REOPENED,
                Task.Status.BACKEND_REOPENED,
                Task.Status.FRONTEND_REOPENED,
                Task.Status.PRODUCTION_REQUESTED,
            ]
            backend_task_q = Q(employee_id=employee_id) | Q(id__in=task_backend_ids_for(employee_id))
            own_summary = Task.objects.filter(backend_task_q, task_bucket=Task.TaskBucket.NORMAL).distinct().aggregate(
                open_tasks=Count("id", filter=Q(status__in=open_statuses)),
                pending_tasks=Count("id", filter=Q(status=Task.Status.PENDING)),
                in_progress_tasks=Count("id", filter=Q(status=Task.Status.IN_PROGRESS)),
                pushed_to_testing_tasks=Count("id", filter=Q(status=Task.Status.PUSHED_TO_TESTING)),
                reopened_tasks=Count("id", filter=Q(status__in=[Task.Status.REOPENED, Task.Status.BACKEND_REOPENED, Task.Status.FRONTEND_REOPENED])),
                backend_reopened_tasks=Count("id", filter=Q(status__in=[Task.Status.REOPENED, Task.Status.BACKEND_REOPENED])),
                frontend_reopened_tasks=Count("id", filter=Q(status=Task.Status.FRONTEND_REOPENED)),
                testing_verified_tasks=Count("id", filter=Q(status__in=[Task.Status.TESTING_VERIFIED, Task.Status.PRODUCTION_REQUESTED])),
                production_tasks=Count("id", filter=Q(status__in=[Task.Status.PRODUCTION_REQUESTED, Task.Status.PRODUCTION])),
                completed_tasks=Count("id", filter=Q(status__in=SUCCESS_TASK_STATUSES)),
                high_priority_tasks=Count(
                    "id",
                    filter=Q(priority__in=[Task.Priority.HIGH, Task.Priority.URGENT]) & ~Q(status__in=SUCCESS_TASK_STATUSES),
                ),
                blocked_tasks=Count("id", filter=Q(status__in=[Task.Status.REOPENED, Task.Status.BACKEND_REOPENED, Task.Status.FRONTEND_REOPENED])),
                overdue_tasks=Count("id", filter=Q(due_date__lt=today, status__in=open_statuses)),
            )
            tester_summary = Task.objects.filter(
                Q(tester_id=employee_id) | Q(id__in=task_tester_ids_for(employee_id)),
                testing_requested_at__isnull=False,
                task_bucket=Task.TaskBucket.NORMAL,
            ).exclude(backend_task_q).aggregate(
                open_tasks=Count("id", filter=Q(testing_status__in=open_statuses)),
                pending_tasks=Count("id", filter=Q(testing_status=Task.Status.PENDING)),
                in_progress_tasks=Count("id", filter=Q(testing_status=Task.Status.IN_PROGRESS)),
                pushed_to_testing_tasks=Count("id", filter=Q(status=Task.Status.PUSHED_TO_TESTING, testing_status__isnull=True) | Q(testing_status=Task.Status.PENDING)),
                reopened_tasks=Count("id", filter=Q(testing_status__in=[Task.Status.REOPENED, Task.Status.BACKEND_REOPENED, Task.Status.FRONTEND_REOPENED])),
                backend_reopened_tasks=Count("id", filter=Q(testing_status__in=[Task.Status.REOPENED, Task.Status.BACKEND_REOPENED])),
                frontend_reopened_tasks=Count("id", filter=Q(testing_status=Task.Status.FRONTEND_REOPENED)),
                testing_verified_tasks=Count(
                    "id",
                    filter=Q(testing_status__in=[Task.Status.TESTING_VERIFIED, Task.Status.PRODUCTION_REQUESTED])
                    | Q(status=Task.Status.TESTING_VERIFIED),
                ),
                production_tasks=Count("id", filter=Q(testing_status=Task.Status.PRODUCTION) | Q(status=Task.Status.PRODUCTION)),
                completed_tasks=Count("id", filter=Q(testing_status__in=SUCCESS_TASK_STATUSES + [Task.Status.REOPENED, Task.Status.BACKEND_REOPENED, Task.Status.FRONTEND_REOPENED])),
                high_priority_tasks=Count(
                    "id",
                    filter=Q(priority__in=[Task.Priority.HIGH, Task.Priority.URGENT]) & ~Q(testing_status__in=SUCCESS_TASK_STATUSES) & ~Q(status__in=SUCCESS_TASK_STATUSES),
                ),
                blocked_tasks=Count("id", filter=Q(testing_status__in=[Task.Status.REOPENED, Task.Status.BACKEND_REOPENED, Task.Status.FRONTEND_REOPENED])),
                overdue_tasks=Count("id", filter=Q(due_date__lt=today, testing_status__in=open_statuses)),
            )
            frontend_summary = Task.objects.filter(
                id__in=task_frontend_ids_for(employee_id),
                task_bucket=Task.TaskBucket.NORMAL,
            ).exclude(backend_task_q).aggregate(
                open_tasks=Count("id", filter=Q(status__in=[Task.Status.FRONTEND_PENDING, Task.Status.FRONTEND_IN_PROGRESS, Task.Status.REOPENED, Task.Status.FRONTEND_REOPENED])),
                pending_tasks=Count("id", filter=Q(status=Task.Status.FRONTEND_PENDING)),
                in_progress_tasks=Count("id", filter=Q(status=Task.Status.FRONTEND_IN_PROGRESS)),
                pushed_to_testing_tasks=Count("id", filter=Q(status=Task.Status.PUSHED_TO_TESTING)),
                reopened_tasks=Count("id", filter=Q(status__in=[Task.Status.REOPENED, Task.Status.FRONTEND_REOPENED])),
                backend_reopened_tasks=Count("id", filter=Q(status=Task.Status.REOPENED)),
                frontend_reopened_tasks=Count("id", filter=Q(status=Task.Status.FRONTEND_REOPENED)),
                testing_verified_tasks=Count("id", filter=Q(status__in=[Task.Status.TESTING_VERIFIED, Task.Status.PRODUCTION_REQUESTED])),
                production_tasks=Count("id", filter=Q(status=Task.Status.PRODUCTION)),
                completed_tasks=Count("id", filter=Q(status__in=SUCCESS_TASK_STATUSES)),
                high_priority_tasks=Count(
                    "id",
                    filter=Q(priority__in=[Task.Priority.HIGH, Task.Priority.URGENT]) & ~Q(status__in=SUCCESS_TASK_STATUSES),
                ),
                blocked_tasks=Count("id", filter=Q(status__in=[Task.Status.REOPENED, Task.Status.FRONTEND_REOPENED])),
                overdue_tasks=Count("id", filter=Q(due_date__lt=today, status__in=[Task.Status.FRONTEND_PENDING, Task.Status.FRONTEND_IN_PROGRESS, Task.Status.REOPENED, Task.Status.FRONTEND_REOPENED])),
            )
            summary = {
                key: (own_summary.get(key) or 0) + (tester_summary.get(key) or 0) + (frontend_summary.get(key) or 0)
                for key in own_summary.keys()
            }
            role_work = TaskWorkAssignment.objects.filter(
                employee_id=employee_id,
                task__task_bucket=Task.TaskBucket.NORMAL,
            )
            summary["work_completed_tasks"] = role_work.filter(completion_count__gt=0).values("task_id").distinct().count()
            summary["work_completion_cycles"] = role_work.aggregate(total=Sum("completion_count"))["total"] or 0
            summary["role_work"] = {}
            for role, _label in TaskWorkAssignment.Role.choices:
                role_assignments = role_work.filter(role=role)
                totals = role_assignments.aggregate(
                    completion_cycles=Sum("completion_count"),
                    reopen_cycles=Sum("reopen_count"),
                )
                summary["role_work"][role] = {
                    "assigned": role_assignments.count(),
                    "completed": role_assignments.filter(completion_count__gt=0).count(),
                    "currently_completed": role_assignments.filter(status=TaskWorkAssignment.WorkStatus.COMPLETED).count(),
                    "completion_cycles": totals["completion_cycles"] or 0,
                    "reopen_cycles": totals["reopen_cycles"] or 0,
                }
            summary["workflow_groups"] = Task.objects.filter(
                employee_visible_task_q(request.user, employee_id),
                task_bucket=Task.TaskBucket.NORMAL,
            ).aggregate(**{
                group: Count("id", filter=workflow_group_q(request.user, group, employee_id), distinct=True)
                for group in WORKFLOW_GROUPS
            })
            priority_tasks = queryset.filter(
                (backend_task_q & Q(status__in=open_statuses))
                | (
                    (
                        Q(tester_id=employee_id, testing_requested_at__isnull=False, testing_status__in=open_statuses)
                        | Q(id__in=task_tester_ids_for(employee_id), testing_requested_at__isnull=False, testing_status__in=open_statuses)
                        | Q(id__in=task_frontend_ids_for(employee_id), status__in=[Task.Status.FRONTEND_PENDING, Task.Status.FRONTEND_IN_PROGRESS, Task.Status.REOPENED, Task.Status.FRONTEND_REOPENED])
                    )
                    & ~backend_task_q
                )
            ).order_by(
                Case(
                    When(priority=Task.Priority.URGENT, then=0),
                    When(priority=Task.Priority.HIGH, then=1),
                    When(priority=Task.Priority.MEDIUM, then=2),
                    When(priority=Task.Priority.LOW, then=3),
                    default=4,
                    output_field=IntegerField(),
                ),
                "due_date",
                "-created_at",
            )[:5]
            return api_response(
                True,
                "Task dashboard fetched.",
                {"summary": summary, "priority_tasks": self.get_serializer(priority_tasks, many=True).data},
            )
        status_group = request.query_params.get("status_group")
        status = request.query_params.get("status")
        if status_group in WORKFLOW_GROUPS:
            employee_id = employee_profile_id_for(request.user)
            queryset = queryset.filter(workflow_group_q(request.user, status_group, employee_id)).distinct()
            work_state = request.query_params.get("work_state")
            if status_group == "my_work" and work_state in {Task.Status.PENDING, Task.Status.IN_PROGRESS}:
                queryset = queryset.filter(my_work_state_q(request.user, work_state, employee_id)).distinct()
        elif status in WORKFLOW_STATUSES:
            employee_id = employee_profile_id_for(request.user)
            queryset = queryset.filter(
                developer_status_q(request.user, status, employee_id)
                | tester_status_q(request.user, status, employee_id)
                | frontend_status_q(request.user, status, employee_id)
            )
        page = self.paginate_queryset(queryset)
        if page is not None:
            mark_visible_comments_delivered([task.id for task in page], request.user)
            serializer = self.get_serializer(page, many=True)
            return api_response(True, "Tasks fetched.", pagination_payload(self.paginator, serializer))
        mark_visible_comments_delivered(list(queryset.values_list("id", flat=True)), request.user)
        return api_response(True, "Tasks fetched.", self.get_serializer(queryset, many=True).data)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        task = serializer.save(
            assigned_by=request.user,
            task_bucket=Task.TaskBucket.NORMAL,
        )
        record_task_status(task, "", task.status, request.user, "created")
        notification = create_task_assignment_notification(
            task,
            title=f"Project task assigned: {task.title}",
            message=f"{request.user.full_name} created this task in {task.project.name}.",
            schedule_side_effects=False,
        )
        serialized_task = TaskSerializer(task, context={"request": request}).data
        broadcast_to_user(task.employee.user_id, "notification.new", NotificationSerializer(notification).data)
        broadcast_task_event(task, "created", {"task": serialized_task})
        schedule_task_created_side_effects(task.id)
        return api_response(True, "Task created.", serialized_task, 201)


class EmployeeTaskStatusView(UpdateAPIView):
    permission_classes = [IsEmployeeUserRole]
    serializer_class = EmployeeTaskStatusSerializer
    required_employee_screen = "tasks"

    def get_queryset(self):
        return (
            Task.objects.select_related("employee__user", "tester__user", "assigned_by", "project")
            .prefetch_related("testers__user", "backend_developers__user", "frontend_developers__user")
            .filter(employee_visible_task_q(self.request.user))
            .filter(task_bucket=Task.TaskBucket.NORMAL)
        )

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        actor_is_tester = bool(
            (instance.tester_id or instance.testers.exists())
            and instance.testing_requested_at
            and employee_is_tester(instance, request.user)
            and instance.employee.user_id != request.user.id
            and instance.status == Task.Status.PUSHED_TO_TESTING
            and instance.testing_status not in {Task.Status.TESTING_VERIFIED, Task.Status.REOPENED, Task.Status.BACKEND_REOPENED, Task.Status.FRONTEND_REOPENED, Task.Status.PRODUCTION}
        )
        actor_is_frontend = bool(
            employee_is_frontend_developer(instance, request.user)
            and instance.status in {Task.Status.FRONTEND_PENDING, Task.Status.FRONTEND_IN_PROGRESS, Task.Status.REOPENED, Task.Status.FRONTEND_REOPENED}
        )
        actor_is_developer = bool(
            employee_is_backend_developer(instance, request.user)
            and instance.status not in {Task.Status.FRONTEND_PENDING, Task.Status.FRONTEND_IN_PROGRESS, Task.Status.FRONTEND_REOPENED}
        )
        serializer = self.get_serializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        requested_status = serializer.validated_data["status"]
        if actor_is_tester:
            task = instance
            previous_status = task.testing_status or Task.Status.PENDING
            if requested_status not in TESTER_TRANSITIONS.get(previous_status, set()):
                return api_response(False, f"Invalid tester transition: {previous_status} to {requested_status}.", None, 400)
            if requested_status == Task.Status.FRONTEND_PENDING and not task.frontend_developers.exists():
                return api_response(False, "No frontend developer is assigned to this task. Please assign at least one frontend developer before proceeding.", None, 400)
            if requested_status == Task.Status.FRONTEND_REOPENED and not task.frontend_developers.exists():
                return api_response(False, "No frontend developer is assigned to reopen this task for frontend work.", None, 400)
            task.testing_status = requested_status
            update_fields = ["testing_status", "updated_at"]
            if requested_status in {
                Task.Status.TESTING_VERIFIED,
                Task.Status.REOPENED,
                Task.Status.BACKEND_REOPENED,
                Task.Status.FRONTEND_REOPENED,
                Task.Status.FRONTEND_PENDING,
                Task.Status.PRODUCTION,
            }:
                task.status = requested_status
                update_fields.append("status")
            task.save(update_fields=update_fields)
            record_task_status(task, previous_status, requested_status, request.user)
            tester_employee_id = employee_profile_id_for(request.user)
            if requested_status == Task.Status.IN_PROGRESS:
                update_role_work(
                    task, TaskWorkAssignment.Role.TESTER, TaskWorkAssignment.WorkStatus.IN_PROGRESS,
                    request.user, requested_status, [tester_employee_id],
                )
            else:
                update_role_work(
                    task, TaskWorkAssignment.Role.TESTER, TaskWorkAssignment.WorkStatus.COMPLETED,
                    request.user, requested_status, [tester_employee_id], increment_completion=True,
                )
                if requested_status in {Task.Status.REOPENED, Task.Status.BACKEND_REOPENED}:
                    update_role_work(
                        task, TaskWorkAssignment.Role.BACKEND, TaskWorkAssignment.WorkStatus.REOPENED,
                        request.user, requested_status, increment_reopen=True,
                    )
                if requested_status == Task.Status.FRONTEND_REOPENED:
                    update_role_work(
                        task, TaskWorkAssignment.Role.FRONTEND, TaskWorkAssignment.WorkStatus.REOPENED,
                        request.user, requested_status, increment_reopen=True,
                    )
            if requested_status == Task.Status.FRONTEND_PENDING:
                notify_many_employees(
                    task.frontend_developers.select_related("user"),
                    task,
                    f"Task moved to frontend: {task.title}",
                    f"{request.user.full_name} moved this task to frontend development.",
                )
            elif requested_status == Task.Status.BACKEND_REOPENED:
                notify_many_employees(
                    task.backend_developers.select_related("user") or [task.employee],
                    task,
                    f"Backend reopened: {task.title}",
                    f"{request.user.full_name} reopened this task for backend changes.",
                )
            elif requested_status == Task.Status.FRONTEND_REOPENED:
                notify_many_employees(
                    task.frontend_developers.select_related("user"),
                    task,
                    f"Frontend reopened: {task.title}",
                    f"{request.user.full_name} reopened this task for frontend changes.",
                )
            elif requested_status == Task.Status.PRODUCTION:
                queue_task_production_pushed_email(task)
                admin_notification = AdminNotification.objects.create(
                    user=task.assigned_by,
                    task=task,
                    project=task.project,
                    title=f"Task pushed to production: {task.title}",
                    message=f"{request.user.full_name} approved this task for production.",
                    notification_type=AdminNotification.NotificationType.TASK_COMPLETED,
                )
                broadcast_to_user(task.assigned_by_id, "notification.new", AdminNotificationSerializer(admin_notification).data)
                schedule_admin_notification_push(admin_notification.id)
        elif actor_is_frontend:
            task = instance
            previous_status = task.status
            if requested_status not in FRONTEND_TRANSITIONS.get(previous_status, set()):
                return api_response(False, f"Invalid frontend transition: {previous_status} to {requested_status}.", None, 400)
            task.status = requested_status
            update_fields = ["status", "updated_at"]
            if requested_status == Task.Status.PUSHED_TO_TESTING:
                task.testing_requested_at = timezone.now()
                task.testing_requested_by = request.user
                task.testing_status = Task.Status.PENDING
                update_fields.extend(["testing_requested_at", "testing_requested_by", "testing_status"])
            task.save(update_fields=update_fields)
            record_task_status(task, previous_status, requested_status, request.user)
            if requested_status == Task.Status.FRONTEND_IN_PROGRESS:
                update_role_work(
                    task, TaskWorkAssignment.Role.FRONTEND, TaskWorkAssignment.WorkStatus.IN_PROGRESS,
                    request.user, requested_status, [employee_profile_id_for(request.user)],
                )
            elif requested_status == Task.Status.PUSHED_TO_TESTING:
                update_role_work(
                    task, TaskWorkAssignment.Role.FRONTEND, TaskWorkAssignment.WorkStatus.COMPLETED,
                    request.user, requested_status, increment_completion=True,
                )
                update_role_work(
                    task, TaskWorkAssignment.Role.TESTER, TaskWorkAssignment.WorkStatus.PENDING,
                    request.user, "AWAITING_REVIEW",
                )
            if requested_status == Task.Status.PUSHED_TO_TESTING:
                notify_many_employees(
                    task_testers(task),
                    task,
                    f"Frontend completed: {task.title}",
                    f"{request.user.full_name} completed frontend work and pushed this task back to testing.",
                )
        else:
            if not actor_is_developer:
                return api_response(False, "You do not have permission to update this task status.", None, 403)
            previous_status = instance.status
            if requested_status not in DEVELOPER_TRANSITIONS.get(previous_status, set()):
                return api_response(False, f"Invalid developer transition: {previous_status} to {requested_status}.", None, 400)
            task = instance
            task.status = requested_status
            if requested_status == Task.Status.PUSHED_TO_TESTING:
                if not task.tester_id and not task.testers.exists():
                    return api_response(False, "Assign a tester before pushing this task to testing.", None, 400)
                task.testing_requested_at = timezone.now()
                task.testing_requested_by = request.user
                task.testing_status = Task.Status.PENDING
                task.save(update_fields=["status", "testing_requested_at", "testing_requested_by", "testing_status", "updated_at"])
                update_role_work(
                    task, TaskWorkAssignment.Role.BACKEND, TaskWorkAssignment.WorkStatus.COMPLETED,
                    request.user, requested_status, increment_completion=True,
                )
                update_role_work(
                    task, TaskWorkAssignment.Role.TESTER, TaskWorkAssignment.WorkStatus.PENDING,
                    request.user, "AWAITING_REVIEW",
                )
            elif requested_status == Task.Status.PRODUCTION:
                update_fields = ["status", "testing_status", "updated_at"]
                if task.backend_production_requested_at and not task.backend_production_pushed_at:
                    task.backend_production_pushed_at = timezone.now()
                    task.backend_production_pushed_by = request.user
                    update_fields.extend(["backend_production_pushed_at", "backend_production_pushed_by"])
                frontend_pending = task.frontend_production_requested_at and not task.frontend_production_pushed_at
                task.status = Task.Status.PRODUCTION_REQUESTED if frontend_pending else Task.Status.PRODUCTION
                task.testing_status = task.status
                task.save(update_fields=update_fields)
                queue_task_production_pushed_email(task, "BACKEND")
            else:
                task.save(update_fields=["status", "updated_at"])
                if requested_status == Task.Status.IN_PROGRESS:
                    update_role_work(
                        task, TaskWorkAssignment.Role.BACKEND, TaskWorkAssignment.WorkStatus.IN_PROGRESS,
                        request.user, requested_status, [employee_profile_id_for(request.user)],
                    )
            record_task_status(task, previous_status, task.status, request.user)
        visible_status = task.testing_status if actor_is_tester and task.status == Task.Status.PUSHED_TO_TESTING else task.status
        if actor_is_tester and requested_status == Task.Status.TESTING_VERIFIED:
            notification, created = AdminNotification.objects.get_or_create(
                user=task.assigned_by,
                task=task,
                notification_type=AdminNotification.NotificationType.TASK_COMPLETED,
                defaults={
                    "project": task.project,
                    "title": f"Task completed: {task.title}",
                    "message": f"{task.employee.user.full_name} marked the task as completed.",
                },
            )
            if created:
                broadcast_to_user(task.assigned_by_id, "notification.new", AdminNotificationSerializer(notification).data)
        recipient = task.tester if requested_status in {Task.Status.PUSHED_TO_TESTING, Task.Status.PRODUCTION} else task.employee
        if recipient:
            title = f"Task status updated: {task.title}"
            message = f"Task status changed to {visible_status.replace('_', ' ').title()}."
            if requested_status == Task.Status.PUSHED_TO_TESTING:
                title = f"Task ready for testing: {task.title}"
                message = f"{task.employee.user.full_name} pushed this task to testing."
                queue_task_testing_email(task)
            elif requested_status == Task.Status.PRODUCTION:
                title = f"Task pushed to production: {task.title}"
                message = f"{task.employee.user.full_name} marked this task as pushed to production."
            elif requested_status in {Task.Status.REOPENED, Task.Status.BACKEND_REOPENED, Task.Status.FRONTEND_REOPENED}:
                title = f"Task reopened: {task.title}"
                message = f"{request.user.full_name} changed the task to {requested_status.replace('_', ' ').title()}."
            if requested_status == Task.Status.PUSHED_TO_TESTING:
                notify_many_employees(task_testers(task), task, title, message)
            elif requested_status not in {Task.Status.FRONTEND_PENDING, Task.Status.BACKEND_REOPENED, Task.Status.FRONTEND_REOPENED}:
                notify_employee(recipient, task, title, message)
        serialized_task = serialize_task_for_request(task, request)
        broadcast_task_event(task, "status_changed", {"task": serialized_task})
        return api_response(True, "Task status updated.", serialized_task)


class EmployeeTaskPushTestingView(APIView):
    permission_classes = [IsEmployeeUserRole]
    required_employee_screen = "tasks"

    def post(self, request, pk):
        task = get_object_or_404(
            Task.objects.select_related("employee__user", "tester__user", "assigned_by", "project").prefetch_related("testers__user", "backend_developers__user"),
            employee_visible_task_q(request.user),
            pk=pk,
            task_bucket=Task.TaskBucket.NORMAL,
        )
        if not employee_is_backend_developer(task, request.user):
            return api_response(False, "Only an assigned backend developer can push this task to testing.", None, 403)
        if not task.tester_id and not task.testers.exists():
            return api_response(False, "No tester has been assigned for this task.", None, 400)
        if task.status == Task.Status.PUSHED_TO_TESTING:
            if not task.testing_status:
                task.testing_status = Task.Status.PENDING
                task.save(update_fields=["testing_status", "updated_at"])
            return api_response(True, "Task is already pushed to testing.", TaskSerializer(task, context={"request": request}).data)
        if task.status != Task.Status.IN_PROGRESS:
            return api_response(False, "Move the task to In Progress before pushing it to testing.", None, 400)
        previous_status = task.status
        task.status = Task.Status.PUSHED_TO_TESTING
        task.testing_requested_at = timezone.now()
        task.testing_requested_by = request.user
        task.testing_status = Task.Status.PENDING
        task.save(update_fields=["status", "testing_requested_at", "testing_requested_by", "testing_status", "updated_at"])
        record_task_status(task, previous_status, Task.Status.PUSHED_TO_TESTING, request.user)
        update_role_work(
            task, TaskWorkAssignment.Role.BACKEND, TaskWorkAssignment.WorkStatus.COMPLETED,
            request.user, Task.Status.PUSHED_TO_TESTING, increment_completion=True,
        )
        update_role_work(
            task, TaskWorkAssignment.Role.TESTER, TaskWorkAssignment.WorkStatus.PENDING,
            request.user, "AWAITING_REVIEW",
        )
        queue_task_testing_email(task)

        title = f"Task ready for testing: {task.title}"
        message = f"{task.employee.user.full_name} pushed this task to testing."
        serialized_task = serialize_task_for_request(task, request)
        notify_many_employees(task_testers(task), task, title, message)
        broadcast_task_event(task, "pushed_to_testing", {"task": serialized_task})
        return api_response(True, "Task pushed to testing.", serialized_task)


class EmployeeTaskProductionRequestView(APIView):
    permission_classes = [IsEmployeeUserRole]
    required_employee_screen = "tasks"

    def post(self, request, pk):
        task = get_object_or_404(
            Task.objects.select_related("employee__user", "tester__user", "assigned_by", "project").prefetch_related("testers__user", "backend_developers__user", "frontend_developers__user"),
            pk=pk,
            task_bucket=Task.TaskBucket.NORMAL,
        )
        if not employee_is_tester(task, request.user):
            return api_response(False, "Only assigned testers can request production.", None, 403)
        if task.employee.user_id == request.user.id:
            return api_response(False, "Developer cannot raise a production request for their own task.", None, 400)
        target = str(request.data.get("target") or "BACKEND").upper()
        if target not in PRODUCTION_TARGETS:
            return api_response(False, "Select BACKEND or FRONTEND as the production target.", None, 400)
        allowed_states = {Task.Status.TESTING_VERIFIED, Task.Status.PRODUCTION_REQUESTED, Task.Status.PRODUCTION}
        if task.testing_status not in allowed_states or task.status not in allowed_states:
            return api_response(False, "Only testing verified tasks can be requested for production.", None, 400)
        target_employees = production_target_employees(task, target)
        if not target_employees:
            return api_response(False, f"No {target.lower()} developer is assigned to this task.", None, 400)

        requested_field = f"{target.lower()}_production_requested_at"
        requested_by_field = f"{target.lower()}_production_requested_by"
        pushed_field = f"{target.lower()}_production_pushed_at"
        if getattr(task, pushed_field):
            return api_response(False, f"The {target.lower()} production push is already complete.", None, 400)
        if getattr(task, requested_field):
            return api_response(True, f"{target.title()} production push is already requested.", serialize_task_for_request(task, request))

        previous_status = task.testing_status
        setattr(task, requested_field, timezone.now())
        setattr(task, requested_by_field, request.user)
        task.status = Task.Status.PRODUCTION_REQUESTED
        task.testing_status = Task.Status.PRODUCTION_REQUESTED
        task.save(update_fields=["status", "testing_status", requested_field, requested_by_field, "updated_at"])
        record_task_status(task, previous_status, Task.Status.PRODUCTION_REQUESTED, request.user, f"{target.lower()}_production_requested")
        queue_task_production_request_email(task, target, target_employees)

        serialized_task = serialize_task_for_request(task, request)
        for employee in target_employees:
            notification = Notification.objects.create(
                employee=employee,
                project=task.project,
                task=task,
                title=f"{target.title()} production push requested: {task.title}",
                message=f"{request.user.full_name} verified testing and requested the {target.lower()} production push.",
                notification_type=Notification.NotificationType.TASK_UPDATED,
            )
            payload = NotificationSerializer(notification).data
            payload["task_priority"] = "URGENT"
            payload["production_target"] = target
            broadcast_to_user(employee.user_id, "notification.new", payload)
            schedule_employee_notification_push(notification.id)
        broadcast_task_event(task, "production_requested", {"task": serialized_task, "production_target": target})
        return api_response(True, f"{target.title()} production push requested.", serialized_task)


class EmployeeTaskProductionPushView(APIView):
    permission_classes = [IsEmployeeUserRole]
    required_employee_screen = "tasks"

    def post(self, request, pk):
        task = get_object_or_404(
            Task.objects.select_related("employee__user", "tester__user", "assigned_by", "project").prefetch_related("testers__user", "backend_developers__user", "frontend_developers__user"),
            employee_visible_task_q(request.user),
            pk=pk,
            task_bucket=Task.TaskBucket.NORMAL,
        )
        target = str(request.data.get("target") or "BACKEND").upper()
        if target not in PRODUCTION_TARGETS:
            return api_response(False, "Select BACKEND or FRONTEND as the production target.", None, 400)
        allowed = employee_is_backend_developer(task, request.user) if target == "BACKEND" else employee_is_frontend_developer(task, request.user)
        if not allowed:
            return api_response(False, f"Only an assigned {target.lower()} developer can complete this production push.", None, 403)

        requested_field = f"{target.lower()}_production_requested_at"
        pushed_field = f"{target.lower()}_production_pushed_at"
        pushed_by_field = f"{target.lower()}_production_pushed_by"
        if not getattr(task, requested_field):
            return api_response(False, f"Testing has not requested the {target.lower()} production push.", None, 400)
        if getattr(task, pushed_field):
            return api_response(True, f"{target.title()} production push is already complete.", serialize_task_for_request(task, request))

        previous_status = task.status
        setattr(task, pushed_field, timezone.now())
        setattr(task, pushed_by_field, request.user)
        pending_request = (
            task.backend_production_requested_at and not task.backend_production_pushed_at
        ) or (
            task.frontend_production_requested_at and not task.frontend_production_pushed_at
        )
        task.status = Task.Status.PRODUCTION_REQUESTED if pending_request else Task.Status.PRODUCTION
        task.testing_status = task.status
        task.save(update_fields=[pushed_field, pushed_by_field, "status", "testing_status", "updated_at"])
        record_task_status(task, previous_status, task.status, request.user, f"{target.lower()}_production_pushed")
        queue_task_production_pushed_email(task, target)

        title = f"{target.title()} pushed to production: {task.title}"
        message = f"{request.user.full_name} completed the {target.lower()} production push."
        notify_many_employees(task_testers(task), task, title, message)
        admin_notification = AdminNotification.objects.create(
            user=task.assigned_by,
            task=task,
            project=task.project,
            title=title,
            message=message,
            notification_type=AdminNotification.NotificationType.TASK_COMPLETED,
        )
        broadcast_to_user(task.assigned_by_id, "notification.new", AdminNotificationSerializer(admin_notification).data)
        schedule_admin_notification_push(admin_notification.id)
        serialized_task = serialize_task_for_request(task, request)
        broadcast_task_event(task, "production_pushed", {"task": serialized_task, "production_target": target})
        return api_response(True, f"{target.title()} pushed to production.", serialized_task)


class AdminTaskCommentCreateView(ListCreateAPIView):
    permission_classes = [IsAdminUserRole]
    serializer_class = TaskCommentSerializer
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    pagination_class = TaskCommentPagination
    required_admin_screen = "tasks"

    def get_task(self):
        return get_object_or_404(scope_tasks_for_admin(Task.objects.select_related("employee__user"), self.request.user), pk=self.kwargs["pk"])

    def get_queryset(self):
        task = self.get_task()
        return visible_task_comments(task, self.request.user).order_by("-created_at", "-id")

    def list(self, request, *args, **kwargs):
        task = self.get_task()
        update_comment_delivery(task, request.user, TaskComment.MessageStatus.SEEN)
        page = self.paginate_queryset(self.get_queryset())
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return api_response(True, "Task comments fetched.", pagination_payload(self.paginator, serializer))
        return api_response(True, "Task comments fetched.", self.get_serializer(self.get_queryset(), many=True).data)

    def create(self, request, *args, **kwargs):
        task = self.get_task()
        data = request.data.copy()
        data["task"] = task.id
        serializer = self.get_serializer(data=data)
        serializer.is_valid(raise_exception=True)
        comment, created = save_task_comment(serializer, task, request.user, task.employee.user)
        comment_data = TaskCommentSerializer(comment).data
        if task.task_bucket == Task.TaskBucket.BACKLOG:
            broadcast_to_user(request.user.id, "task.update", {"action": "comment_added", "task_id": task.id, "comment": comment_data})
            return api_response(True, "Comment added.", comment_data, 201)
        if created:
            notify_task_comment_recipient(task, task.employee.user, f"New reply on task: {task.title}", comment)
        comment_payload = {"action": "comment_added", "task_id": task.id, "comment": comment_data}
        broadcast_task_comment_event(task, comment_payload)
        return api_response(True, "Comment added." if created else "Message already sent.", comment_data, 201 if created else 200)


def delete_comment_file_and_row(comment):
    if comment.attachment:
        comment.attachment.delete(save=False)
    comment.delete()


def broadcast_comment_deleted(task, comment_id, actor_id=None):
    payload = {"action": "comment_deleted", "task_id": task.id, "comment_id": comment_id}
    broadcast_task_comment_event(task, payload)


class AdminTaskCommentDetailView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "tasks"

    def delete(self, request, pk, comment_pk):
        task = get_object_or_404(scope_tasks_for_admin(Task.objects.select_related("employee__user", "tester__user"), request.user), pk=pk)
        comment = get_object_or_404(TaskComment.objects.filter(task=task), pk=comment_pk)
        scope = (request.query_params.get("scope") or "everyone").strip().lower()
        if scope in {"me", "self"}:
            TaskCommentVisibility.objects.get_or_create(comment=comment, user=request.user)
            payload = {"action": "comment_deleted", "task_id": task.id, "comment_id": comment_pk, "scope": "me", "user_id": request.user.id}
            broadcast_task_comment_event(task, payload, only_user_id=request.user.id)
            return api_response(True, "Message deleted for you.", payload)
        if comment.commented_by_id != request.user.id and request.user.role not in {User.Role.ADMIN, User.Role.ORG_ADMIN}:
            return api_response(False, "Only the sender or an organization admin can delete this message for everyone.", None, 403)
        delete_comment_file_and_row(comment)
        broadcast_comment_deleted(task, comment_pk, request.user.id)
        return api_response(True, "Message deleted.", {"task_id": task.id, "comment_id": comment_pk})


class EmployeeTaskCommentCreateView(ListCreateAPIView):
    permission_classes = [IsEmployeeUserRole]
    serializer_class = TaskCommentSerializer
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    pagination_class = TaskCommentPagination
    required_employee_screen = "tasks"

    def get_task(self):
        return get_object_or_404(
            Task,
            employee_visible_task_q(self.request.user)
            | Q(assigned_by=self.request.user),
            pk=self.kwargs["pk"],
            task_bucket=Task.TaskBucket.NORMAL,
        )

    def get_queryset(self):
        task = self.get_task()
        return visible_task_comments(task, self.request.user).order_by("-created_at", "-id")

    def list(self, request, *args, **kwargs):
        task = self.get_task()
        update_comment_delivery(task, request.user, TaskComment.MessageStatus.SEEN)
        page = self.paginate_queryset(self.get_queryset())
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return api_response(True, "Task comments fetched.", pagination_payload(self.paginator, serializer))
        return api_response(True, "Task comments fetched.", self.get_serializer(self.get_queryset(), many=True).data)

    def create(self, request, *args, **kwargs):
        task = self.get_task()
        data = request.data.copy()
        data["task"] = task.id
        serializer = self.get_serializer(data=data)
        serializer.is_valid(raise_exception=True)
        if employee_is_tester(task, request.user):
            recipient = task.employee.user
            title = f"Tester comment on task: {task.title}"
        elif task.assigned_by_id == request.user.id and task.employee.user_id != request.user.id:
            recipient = task.employee.user
            title = f"Creator comment on task: {task.title}"
        else:
            recipient = task.assigned_by
            title = f"New comment on task: {task.title}"
        comment, created = save_task_comment(serializer, task, request.user, recipient)
        if created:
            notify_task_comment_recipient(task, recipient, title, comment)
        comment_data = TaskCommentSerializer(comment).data
        comment_payload = {"action": "comment_added", "task_id": task.id, "comment": comment_data}
        broadcast_task_comment_event(task, comment_payload)
        return api_response(True, "Comment added." if created else "Message already sent.", comment_data, 201 if created else 200)


class EmployeeTaskCommentDetailView(APIView):
    permission_classes = [IsEmployeeUserRole]
    required_employee_screen = "tasks"

    def delete(self, request, pk, comment_pk):
        task = get_object_or_404(
            Task.objects.select_related("employee__user", "tester__user"),
            employee_visible_task_q(request.user)
            | Q(assigned_by=request.user),
            pk=pk,
            task_bucket=Task.TaskBucket.NORMAL,
        )
        comment = get_object_or_404(TaskComment.objects.filter(task=task), pk=comment_pk)
        scope = (request.query_params.get("scope") or "everyone").strip().lower()
        if scope in {"me", "self"}:
            TaskCommentVisibility.objects.get_or_create(comment=comment, user=request.user)
            payload = {"action": "comment_deleted", "task_id": task.id, "comment_id": comment_pk, "scope": "me", "user_id": request.user.id}
            broadcast_task_comment_event(task, payload, only_user_id=request.user.id)
            return api_response(True, "Message deleted for you.", payload)
        if comment.commented_by_id != request.user.id and request.user.role not in {User.Role.ADMIN, User.Role.ORG_ADMIN}:
            return api_response(False, "Only the sender or an organization admin can delete this message for everyone.", None, 403)
        delete_comment_file_and_row(comment)
        broadcast_comment_deleted(task, comment_pk, request.user.id)
        return api_response(True, "Message deleted.", {"task_id": task.id, "comment_id": comment_pk})


class AdminTaskCommentReadView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "tasks"

    def patch(self, request, pk):
        task = get_object_or_404(scope_tasks_for_admin(Task.objects.all(), request.user), pk=pk)
        updated = update_comment_delivery(task, request.user, TaskComment.MessageStatus.SEEN)
        unread_count = TaskComment.objects.filter(recipient=request.user, is_read=False).count()
        return api_response(True, "Task comments marked seen.", {"updated_count": updated, "unread_count": unread_count})


class EmployeeTaskCommentReadView(APIView):
    permission_classes = [IsEmployeeUserRole]
    required_employee_screen = "tasks"

    def patch(self, request, pk):
        task = get_object_or_404(
            Task,
            employee_visible_task_q(request.user)
            | Q(assigned_by=request.user),
            pk=pk,
            task_bucket=Task.TaskBucket.NORMAL,
        )
        updated = update_comment_delivery(task, request.user, TaskComment.MessageStatus.SEEN)
        unread_count = TaskComment.objects.filter(recipient=request.user, is_read=False).count()
        return api_response(True, "Task comments marked seen.", {"updated_count": updated, "unread_count": unread_count})
