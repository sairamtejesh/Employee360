from django.conf import settings
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.generics import ListCreateAPIView, RetrieveUpdateDestroyAPIView, ListAPIView, UpdateAPIView
from rest_framework.views import APIView

from accounts.permissions import IsAdminUserRole, IsEmployeeUserRole
from office_work_tracker.pagination import paginated_api_response, pagination_payload
from office_work_tracker.realtime import broadcast_dashboard, broadcast_to_admins, broadcast_to_user
from office_work_tracker.responses import api_response
from office_work_tracker.tenancy import scope_admin_notifications_for_user, scope_projects_for_admin, scope_tasks_for_admin, scope_team_members_for_admin, scope_teams_for_admin
from tasks.models import Task
from .models import AdminNotification, Notification, Project, PushSubscription, Team, TeamMember
from .push import push_is_configured
from .serializers import (
    NotificationSerializer,
    AdminNotificationSerializer,
    ProjectSerializer,
    PushSubscriptionSerializer,
    TeamMemberSerializer,
    TeamSerializer,
)
from .services import DELIVERY_TASK_STATUSES, OPEN_TASK_STATUSES, project_health_label, project_performance_score


def allowed_admin_notification_types(user):
    if user.role != "SUB_ADMIN":
        return None
    allowed = {AdminNotification.NotificationType.TEAM_CHAT}
    permitted = user.permitted_screens or []
    if "tasks" in permitted:
        allowed.update([
            AdminNotification.NotificationType.TASK_COMMENT,
            AdminNotification.NotificationType.TASK_COMPLETED,
            AdminNotification.NotificationType.TASK_OVERDUE,
            AdminNotification.NotificationType.TASK_UPDATED,
        ])
    if "leave_requests" in permitted:
        allowed.add(AdminNotification.NotificationType.LEAVE_REQUEST)
    if "work_updates" in permitted:
        allowed.add(AdminNotification.NotificationType.DAILY_WORK_UPDATE)
    if "attendance" in permitted:
        allowed.add(AdminNotification.NotificationType.ATTENDANCE_CORRECTION)
    return allowed


class AdminProjectListCreateView(ListCreateAPIView):
    permission_classes = [IsAdminUserRole]
    serializer_class = ProjectSerializer
    required_admin_screen = "projects"

    def get_required_admin_screens(self):
        if self.request.method == "GET":
            return ["projects", "tasks", "teams", "reports"]
        return [self.required_admin_screen]

    def get_queryset(self):
        queryset = scope_projects_for_admin(Project.objects.all(), self.request.user).annotate(
            teams_count=Count("teams", distinct=True),
            tasks_count=Count("tasks", distinct=True),
            completed_tasks=Count("tasks", filter=Q(tasks__status__in=[Task.Status.TESTING_VERIFIED, Task.Status.COMPLETED]), distinct=True),
        )
        search = self.request.query_params.get("search")
        status = self.request.query_params.get("status")
        priority = self.request.query_params.get("priority")
        if search:
            queryset = queryset.filter(Q(name__icontains=search) | Q(code__icontains=search) | Q(client_name__icontains=search))
        if status:
            queryset = queryset.filter(status=status)
        if priority:
            queryset = queryset.filter(priority=priority)
        return queryset.order_by("-created_at", "-id")

    def list(self, request, *args, **kwargs):
        return paginated_api_response(self, self.get_queryset(), "Projects fetched.")

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        project = serializer.save(created_by=request.user)
        broadcast_dashboard({"source": "project", "project_id": project.id, "action": "created"})
        return api_response(True, "Project created.", self.get_serializer(project).data, 201)


class AdminProjectDetailView(RetrieveUpdateDestroyAPIView):
    permission_classes = [IsAdminUserRole]
    serializer_class = ProjectSerializer
    required_admin_screen = "projects"

    def get_queryset(self):
        return scope_projects_for_admin(Project.objects.all(), self.request.user).annotate(
            teams_count=Count("teams", distinct=True),
            tasks_count=Count("tasks", distinct=True),
            completed_tasks=Count("tasks", filter=Q(tasks__status__in=[Task.Status.TESTING_VERIFIED, Task.Status.COMPLETED]), distinct=True),
        )

    def retrieve(self, request, *args, **kwargs):
        return api_response(True, "Project fetched.", self.get_serializer(self.get_object()).data)

    def update(self, request, *args, **kwargs):
        serializer = self.get_serializer(self.get_object(), data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        project = serializer.save()
        broadcast_dashboard({"source": "project", "project_id": project.id, "action": "updated"})
        return api_response(True, "Project updated.", self.get_serializer(project).data)

    def destroy(self, request, *args, **kwargs):
        project = self.get_object()
        project.status = Project.Status.CANCELLED
        project.save(update_fields=["status", "updated_at"])
        broadcast_dashboard({"source": "project", "project_id": project.id, "action": "cancelled"})
        return api_response(True, "Project cancelled.", None)


class AdminTeamListCreateView(ListCreateAPIView):
    permission_classes = [IsAdminUserRole]
    serializer_class = TeamSerializer
    required_admin_screen = "teams"

    def get_required_admin_screens(self):
        if self.request.method == "GET":
            return ["teams", "tasks"]
        return [self.required_admin_screen]

    def get_queryset(self):
        queryset = scope_teams_for_admin(
            Team.objects.select_related("project", "lead__user").prefetch_related("memberships__employee__user"),
            self.request.user,
        ).annotate(
            members_count=Count("memberships", distinct=True)
        )
        project = self.request.query_params.get("project")
        team_type = self.request.query_params.get("team_type")
        search = self.request.query_params.get("search")
        if project:
            queryset = queryset.filter(project_id=project)
        if team_type:
            queryset = queryset.filter(team_type=team_type)
        if search:
            queryset = queryset.filter(Q(name__icontains=search) | Q(project__name__icontains=search))
        return queryset.order_by("project__name", "team_type", "name", "id")

    def list(self, request, *args, **kwargs):
        return paginated_api_response(self, self.get_queryset(), "Teams fetched.")

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        team = serializer.save(created_by=request.user)
        if team.lead:
            notification = Notification.objects.create(
                employee=team.lead,
                project=team.project,
                title=f"You are leading {team.name}",
                message=f"You were assigned as lead for {team.name} in project {team.project.name}.",
                notification_type=Notification.NotificationType.TEAM_ASSIGNED,
            )
            broadcast_to_user(team.lead.user_id, "notification.new", NotificationSerializer(notification).data)
        broadcast_dashboard({"source": "team", "team_id": team.id, "action": "created"})
        return api_response(True, "Team created.", self.get_serializer(team).data, 201)


class AdminTeamDetailView(RetrieveUpdateDestroyAPIView):
    permission_classes = [IsAdminUserRole]
    serializer_class = TeamSerializer
    required_admin_screen = "teams"

    def get_queryset(self):
        return scope_teams_for_admin(
            Team.objects.select_related("project", "lead__user").prefetch_related("memberships__employee__user"),
            self.request.user,
        ).annotate(
            members_count=Count("memberships", distinct=True)
        )

    def retrieve(self, request, *args, **kwargs):
        return api_response(True, "Team fetched.", self.get_serializer(self.get_object()).data)

    def update(self, request, *args, **kwargs):
        serializer = self.get_serializer(self.get_object(), data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        team = serializer.save()
        broadcast_dashboard({"source": "team", "team_id": team.id, "action": "updated"})
        return api_response(True, "Team updated.", self.get_serializer(team).data)

    def destroy(self, request, *args, **kwargs):
        team = self.get_object()
        team_id = team.id
        team.delete()
        broadcast_dashboard({"source": "team", "team_id": team_id, "action": "deleted"})
        return api_response(True, "Team deleted.", None)


class AdminTeamMemberListCreateView(ListCreateAPIView):
    permission_classes = [IsAdminUserRole]
    serializer_class = TeamMemberSerializer
    required_admin_screen = "teams"

    def get_queryset(self):
        queryset = scope_team_members_for_admin(TeamMember.objects.select_related("team__project", "employee__user"), self.request.user)
        team = self.request.query_params.get("team")
        project = self.request.query_params.get("project")
        if team:
            queryset = queryset.filter(team_id=team)
        if project:
            queryset = queryset.filter(team__project_id=project)
        return queryset

    def list(self, request, *args, **kwargs):
        return paginated_api_response(self, self.get_queryset(), "Team members fetched.")

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        membership = serializer.save()
        notification = Notification.objects.create(
            employee=membership.employee,
            project=membership.team.project,
            title=f"Added to {membership.team.name}",
            message=f"You were added to {membership.team.name} as {membership.role_type.replace('_', ' ').title()}.",
            notification_type=Notification.NotificationType.TEAM_ASSIGNED,
        )
        broadcast_to_user(membership.employee.user_id, "notification.new", NotificationSerializer(notification).data)
        broadcast_dashboard({"source": "team_member", "team_id": membership.team_id, "action": "created"})
        return api_response(True, "Team member added.", self.get_serializer(membership).data, 201)


class AdminTeamMemberDetailView(RetrieveUpdateDestroyAPIView):
    permission_classes = [IsAdminUserRole]
    serializer_class = TeamMemberSerializer
    required_admin_screen = "teams"
    def get_queryset(self):
        return scope_team_members_for_admin(TeamMember.objects.select_related("team__project", "employee__user"), self.request.user)

    def update(self, request, *args, **kwargs):
        serializer = self.get_serializer(self.get_object(), data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        return api_response(True, "Team member updated.", self.get_serializer(serializer.save()).data)

    def destroy(self, request, *args, **kwargs):
        self.get_object().delete()
        return api_response(True, "Team member removed.", None)


class AdminProjectPerformanceView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "projects"

    def get(self, request, pk):
        project = get_object_or_404(scope_projects_for_admin(Project.objects.all(), request.user), pk=pk)
        tasks = scope_tasks_for_admin(Task.objects.filter(project=project), request.user)
        today = timezone.localdate()
        delivery_tasks = tasks.filter(status__in=DELIVERY_TASK_STATUSES)
        total_tasks = delivery_tasks.count()
        completed = tasks.filter(status__in=[Task.Status.TESTING_VERIFIED, Task.Status.COMPLETED]).count()
        pending = tasks.filter(status=Task.Status.PENDING).count()
        in_progress = tasks.filter(status=Task.Status.IN_PROGRESS).count()
        pushed_to_testing = tasks.filter(status=Task.Status.PUSHED_TO_TESTING).count()
        blocked = tasks.filter(status__in=[Task.Status.REOPENED, Task.Status.BLOCKED]).count()
        overdue = tasks.filter(due_date__lt=today, status__in=OPEN_TASK_STATUSES).count()
        cancelled = tasks.filter(status=Task.Status.CANCELLED).count()
        counts = {
            "delivery_tasks": total_tasks,
            "completed_tasks": completed,
            "pending_tasks": pending,
            "in_progress_tasks": in_progress,
            "blocked_tasks": blocked,
            "overdue_tasks": overdue,
        }
        performance_score = project_performance_score(project, counts)
        data = {
            "project": ProjectSerializer(project).data,
            "summary": {
                "total_tasks": total_tasks,
                "completed_tasks": completed,
                "pending_tasks": pending,
                "in_progress_tasks": in_progress,
                "pushed_to_testing_tasks": pushed_to_testing,
                "reopened_tasks": blocked,
                "blocked_tasks": blocked,
                "overdue_tasks": overdue,
                "cancelled_tasks": cancelled,
                "completion_rate": round((completed / total_tasks) * 100, 1) if total_tasks else 0,
                "performance_score": performance_score,
                "health_label": project_health_label(performance_score),
                "teams_count": project.teams.count(),
                "members_count": TeamMember.objects.filter(team__project=project).values("employee_id").distinct().count(),
            },
            "by_status": list(tasks.values("status").annotate(count=Count("id")).order_by("status")),
            "by_priority": list(tasks.values("priority").annotate(count=Count("id")).order_by("priority")),
            "team_workload": list(
                tasks.values("team__name", "team__team_type")
                .annotate(total=Count("id"))
                .order_by("-total")
            ),
        }
        return api_response(True, "Project performance fetched.", data)


class AdminNotificationListView(ListAPIView):
    permission_classes = [IsAdminUserRole]
    serializer_class = AdminNotificationSerializer
    required_admin_screen = None
    excluded_notification_types = ["EMPLOYEE_ACTIVITY"]

    def allowed_notification_types(self):
        return allowed_admin_notification_types(self.request.user)

    def get_queryset(self):
        queryset = (
            scope_admin_notifications_for_user(AdminNotification.objects.all(), self.request.user)
            .select_related("project", "task", "task__employee__user", "leave_request", "leave_request__employee__user")
            .exclude(notification_type__in=self.excluded_notification_types)
        )
        allowed = self.allowed_notification_types()
        if allowed is not None:
            queryset = queryset.filter(notification_type__in=allowed)
        status = self.request.query_params.get("status")
        if status == "unread":
            queryset = queryset.filter(is_read=False)
        if status == "read":
            queryset = queryset.filter(is_read=True)
        return queryset

    def list(self, request, *args, **kwargs):
        queryset = self.get_queryset()
        all_notifications = scope_admin_notifications_for_user(AdminNotification.objects.all(), request.user).exclude(notification_type__in=self.excluded_notification_types)
        allowed = self.allowed_notification_types()
        if allowed is not None:
            all_notifications = all_notifications.filter(notification_type__in=allowed)
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return api_response(
                True,
                "Admin notifications fetched.",
                {
                    "unread_count": all_notifications.filter(is_read=False).count(),
                    "notifications": pagination_payload(self.paginator, serializer),
                },
            )
        return api_response(
            True,
            "Admin notifications fetched.",
            {
                "unread_count": all_notifications.filter(is_read=False).count(),
                "notifications": self.get_serializer(queryset, many=True).data,
            },
        )


class AdminNotificationReadView(UpdateAPIView):
    permission_classes = [IsAdminUserRole]
    serializer_class = AdminNotificationSerializer
    required_admin_screen = None
    excluded_notification_types = AdminNotificationListView.excluded_notification_types

    def get_queryset(self):
        queryset = (
            scope_admin_notifications_for_user(AdminNotification.objects.all(), self.request.user)
            .select_related("project", "task", "task__employee__user", "leave_request", "leave_request__employee__user")
            .exclude(notification_type__in=self.excluded_notification_types)
        )
        if self.request.user.role == "SUB_ADMIN":
            allowed = allowed_admin_notification_types(self.request.user)
            queryset = queryset.filter(notification_type__in=allowed)
        return queryset

    def update(self, request, *args, **kwargs):
        notification = self.get_object()
        notification.is_read = True
        notification.save(update_fields=["is_read"])
        data = self.get_serializer(notification).data
        unread_notifications = scope_admin_notifications_for_user(AdminNotification.objects.all(), request.user).exclude(notification_type__in=self.excluded_notification_types).filter(is_read=False)
        if request.user.role == "SUB_ADMIN":
            allowed = allowed_admin_notification_types(request.user)
            unread_notifications = unread_notifications.filter(notification_type__in=allowed)
        unread_count = unread_notifications.count()
        broadcast_to_admins("notification.read", {"id": notification.id, "unread_count": unread_count})
        return api_response(True, "Notification marked as seen.", data)


class AdminNotificationMarkAllReadView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = None
    excluded_notification_types = AdminNotificationListView.excluded_notification_types

    def post(self, request):
        notifications = scope_admin_notifications_for_user(AdminNotification.objects.all(), request.user).exclude(
            notification_type__in=self.excluded_notification_types
        ).filter(is_read=False)
        if request.user.role == "SUB_ADMIN":
            allowed = allowed_admin_notification_types(request.user)
            notifications = notifications.filter(notification_type__in=allowed)
        updated = notifications.update(is_read=True)
        broadcast_to_user(request.user.id, "notification.read", {"id": None, "unread_count": 0})
        return api_response(True, "All notifications marked as seen.", {"updated_count": updated, "unread_count": 0})


class AdminNotificationDeleteView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = None

    def delete(self, request, pk):
        notification = get_object_or_404(AdminNotification.objects.filter(user=request.user), pk=pk)
        notification.delete()
        unread_count = AdminNotification.objects.filter(user=request.user, is_read=False).count()
        broadcast_to_user(request.user.id, "notification.read", {"id": pk, "unread_count": unread_count})
        return api_response(True, "Notification permanently deleted.", {"id": pk, "unread_count": unread_count})


class AdminNotificationDeleteAllView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = None

    def delete(self, request):
        deleted_count, _ = AdminNotification.objects.filter(user=request.user).delete()
        broadcast_to_user(request.user.id, "notification.read", {"id": None, "unread_count": 0})
        return api_response(True, "All notifications permanently deleted.", {"deleted_count": deleted_count, "unread_count": 0})


class EmployeeNotificationListView(ListAPIView):
    permission_classes = [IsEmployeeUserRole]
    serializer_class = NotificationSerializer
    required_employee_screen = "notifications"

    def get_queryset(self):
        queryset = Notification.objects.filter(employee__user=self.request.user).select_related("project", "task", "leave_request")
        status = self.request.query_params.get("status")
        if status == "unread":
            queryset = queryset.filter(is_read=False)
        if status == "read":
            queryset = queryset.filter(is_read=True)
        return queryset

    def list(self, request, *args, **kwargs):
        queryset = self.get_queryset()
        all_notifications = Notification.objects.filter(employee__user=request.user)
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return api_response(
                True,
                "Notifications fetched.",
                {
                    "unread_count": all_notifications.filter(is_read=False).count(),
                    "notifications": pagination_payload(self.paginator, serializer),
                },
            )
        return api_response(
            True,
            "Notifications fetched.",
            {
                "unread_count": all_notifications.filter(is_read=False).count(),
                "notifications": self.get_serializer(queryset, many=True).data,
            },
        )


class EmployeeNotificationReadView(UpdateAPIView):
    permission_classes = [IsEmployeeUserRole]
    serializer_class = NotificationSerializer
    required_employee_screen = "notifications"

    def get_queryset(self):
        return Notification.objects.filter(employee__user=self.request.user)

    def update(self, request, *args, **kwargs):
        notification = self.get_object()
        notification.is_read = True
        notification.save(update_fields=["is_read"])
        data = self.get_serializer(notification).data
        broadcast_to_user(request.user.id, "notification.read", {"id": notification.id, "unread_count": Notification.objects.filter(employee__user=request.user, is_read=False).count()})
        return api_response(True, "Notification marked as seen.", data)


class EmployeeNotificationMarkAllReadView(APIView):
    permission_classes = [IsEmployeeUserRole]
    required_employee_screen = "notifications"

    def post(self, request):
        notifications = Notification.objects.filter(employee__user=request.user, is_read=False)
        updated = notifications.update(is_read=True)
        broadcast_to_user(request.user.id, "notification.read", {"id": None, "unread_count": 0})
        return api_response(True, "All notifications marked as seen.", {"updated_count": updated, "unread_count": 0})


class EmployeeNotificationDeleteView(APIView):
    permission_classes = [IsEmployeeUserRole]
    required_employee_screen = "notifications"

    def delete(self, request, pk):
        notification = get_object_or_404(Notification.objects.filter(employee__user=request.user), pk=pk)
        notification.delete()
        unread_count = Notification.objects.filter(employee__user=request.user, is_read=False).count()
        broadcast_to_user(request.user.id, "notification.read", {"id": pk, "unread_count": unread_count})
        return api_response(True, "Notification permanently deleted.", {"id": pk, "unread_count": unread_count})


class EmployeeNotificationDeleteAllView(APIView):
    permission_classes = [IsEmployeeUserRole]
    required_employee_screen = "notifications"

    def delete(self, request):
        deleted_count, _ = Notification.objects.filter(employee__user=request.user).delete()
        broadcast_to_user(request.user.id, "notification.read", {"id": None, "unread_count": 0})
        return api_response(True, "All notifications permanently deleted.", {"deleted_count": deleted_count, "unread_count": 0})


class EmployeePushPublicKeyView(APIView):
    permission_classes = [IsEmployeeUserRole]

    def get(self, request):
        return api_response(
            True,
            "Push public key fetched.",
            {
                "public_key": settings.WEB_PUSH_VAPID_PUBLIC_KEY,
                "enabled": push_is_configured(),
            },
        )


class EmployeePushSubscriptionView(APIView):
    permission_classes = [IsEmployeeUserRole]

    def post(self, request):
        employee = request.user.employee_profile
        serializer = PushSubscriptionSerializer(
            data=request.data,
            context={"employee": employee, "request": request},
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return api_response(True, "Push alerts enabled.", None, 201)

    def delete(self, request):
        endpoint = request.data.get("endpoint")
        if endpoint:
            PushSubscription.objects.filter(employee__user=request.user, endpoint=endpoint).update(is_active=False)
        return api_response(True, "Push alerts disabled.", None)


class AdminPushPublicKeyView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = None

    def get(self, request):
        return api_response(
            True,
            "Push public key fetched.",
            {
                "public_key": settings.WEB_PUSH_VAPID_PUBLIC_KEY,
                "enabled": push_is_configured(),
            },
        )


class AdminPushSubscriptionView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = None

    def post(self, request):
        serializer = PushSubscriptionSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return api_response(True, "Push alerts enabled.", None, 201)

    def delete(self, request):
        endpoint = request.data.get("endpoint")
        if endpoint:
            PushSubscription.objects.filter(user=request.user, endpoint=endpoint).update(is_active=False)
        return api_response(True, "Push alerts disabled.", None)


class EmployeeProjectListView(ListAPIView):
    permission_classes = [IsEmployeeUserRole]
    serializer_class = ProjectSerializer
    required_employee_screen = "projects"

    def get_queryset(self):
        return Project.objects.filter(teams__memberships__employee__user=self.request.user).annotate(
            teams_count=Count("teams", distinct=True),
            tasks_count=Count("tasks", distinct=True),
            completed_tasks=Count("tasks", filter=Q(tasks__status__in=[Task.Status.TESTING_VERIFIED, Task.Status.COMPLETED]), distinct=True),
        ).distinct()

    def list(self, request, *args, **kwargs):
        return paginated_api_response(self, self.get_queryset(), "Projects fetched.")
