from django.db import transaction
from django.utils import timezone
from rest_framework.generics import DestroyAPIView, ListCreateAPIView, ListAPIView, RetrieveUpdateDestroyAPIView
from rest_framework.views import APIView

from accounts.models import User
from accounts.permissions import IsAdminUserRole, IsEmployeeUserRole
from employees.models import EmployeeProfile
from office_work_tracker.pagination import manual_paginated_api_response, paginated_api_response
from office_work_tracker.realtime import broadcast_to_user
from office_work_tracker.responses import api_response
from office_work_tracker.tenancy import admin_recipients_for_employee, scope_employees_for_admin, scope_work_updates_for_admin
from projects.models import AdminNotification
from projects.serializers import AdminNotificationSerializer
from projects.tasks import send_admin_notification_push_async
from .models import DailyWorkUpdate
from .serializers import DailyWorkUpdateSerializer


def notify_admins_about_work_update(update):
    for admin in admin_recipients_for_employee(update.employee, "work_updates"):
        notification = AdminNotification.objects.create(
            user=admin,
            title=f"Work update submitted: {update.employee.user.full_name}",
            message=f"{update.employee.user.full_name} submitted \"{update.title}\" for {update.work_date}.",
            notification_type=AdminNotification.NotificationType.DAILY_WORK_UPDATE,
            task=update.task,
        )
        payload = AdminNotificationSerializer(notification).data
        broadcast_to_user(admin.id, "notification.new", payload)
        transaction.on_commit(lambda notification_id=notification.id: send_admin_notification_push_async.delay(notification_id))


class EmployeeWorkUpdateListCreateView(ListCreateAPIView):
    permission_classes = [IsEmployeeUserRole]
    serializer_class = DailyWorkUpdateSerializer
    required_employee_screen = "work_updates"

    def get_queryset(self):
        return DailyWorkUpdate.objects.select_related("employee__user", "task__project").filter(
            employee__user=self.request.user
        )

    def list(self, request, *args, **kwargs):
        return paginated_api_response(self, self.get_queryset(), "Work updates fetched.")

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        employee = request.user.employee_profile
        update = serializer.save(employee=employee)
        notify_admins_about_work_update(update)
        return api_response(True, "Work update submitted.", self.get_serializer(update).data, 201)


class EmployeeTodayWorkUpdateView(ListAPIView):
    permission_classes = [IsEmployeeUserRole]
    serializer_class = DailyWorkUpdateSerializer
    required_employee_screen = "work_updates"

    def get_required_employee_screens(self):
        return ["dashboard", "work_updates"]

    def get_queryset(self):
        return DailyWorkUpdate.objects.filter(
            employee__user=self.request.user,
            work_date=timezone.localdate(),
        ).select_related("employee__user", "task__project")

    def list(self, request, *args, **kwargs):
        updates = self.get_queryset()
        return api_response(
            True,
            "Today's work updates fetched.",
            {"submitted": updates.exists(), "updates": self.get_serializer(updates, many=True).data},
        )


class EmployeeWorkUpdateDetailView(RetrieveUpdateDestroyAPIView):
    permission_classes = [IsEmployeeUserRole]
    serializer_class = DailyWorkUpdateSerializer
    required_employee_screen = "work_updates"

    def get_queryset(self):
        return DailyWorkUpdate.objects.select_related("employee__user", "task__project").filter(employee__user=self.request.user)

    def update(self, request, *args, **kwargs):
        serializer = self.get_serializer(self.get_object(), data=request.data, partial=True, context={"request": request})
        serializer.is_valid(raise_exception=True)
        return api_response(True, "Work update updated.", self.get_serializer(serializer.save()).data)

    def destroy(self, request, *args, **kwargs):
        update = self.get_object()
        update.delete()
        return api_response(True, "Work update permanently deleted.", None)


class AdminWorkUpdateListView(ListAPIView):
    permission_classes = [IsAdminUserRole]
    serializer_class = DailyWorkUpdateSerializer
    required_admin_screen = "work_updates"

    def get_queryset(self):
        queryset = scope_work_updates_for_admin(
            DailyWorkUpdate.objects.select_related("employee__user", "task__project"),
            self.request.user,
        )
        date = self.request.query_params.get("date")
        employee = self.request.query_params.get("employee")
        department = self.request.query_params.get("department")
        team = self.request.query_params.get("team")
        status = self.request.query_params.get("status")
        if date:
            queryset = queryset.filter(work_date=date)
        if employee:
            queryset = queryset.filter(employee_id=employee)
        if department:
            queryset = queryset.filter(employee__department__iexact=department)
        if team:
            queryset = queryset.filter(employee__team__iexact=team)
        if status:
            queryset = queryset.filter(status=status)
        return queryset

    def list(self, request, *args, **kwargs):
        return paginated_api_response(self, self.get_queryset(), "Work updates fetched.")


class AdminTodayWorkUpdateView(AdminWorkUpdateListView):
    def get_queryset(self):
        return super().get_queryset().filter(work_date=timezone.localdate())

    def list(self, request, *args, **kwargs):
        return paginated_api_response(self, self.get_queryset(), "Today's work updates fetched.")


class AdminWorkUpdateDetailView(DestroyAPIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "work_updates"

    def get_queryset(self):
        return scope_work_updates_for_admin(
            DailyWorkUpdate.objects.select_related("employee__user"),
            self.request.user,
        )

    def destroy(self, request, *args, **kwargs):
        update = self.get_object()
        update.delete()
        return api_response(True, "Work update permanently deleted.", None)


class AdminNotSubmittedView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "work_updates"

    def get(self, request):
        today = request.query_params.get("date") or timezone.localdate()
        submitted_ids = DailyWorkUpdate.objects.filter(work_date=today).values_list("employee_id", flat=True)
        employees = scope_employees_for_admin(
            EmployeeProfile.objects.select_related("user").filter(user__is_active=True),
            request.user,
        ).exclude(id__in=submitted_ids)
        from employees.serializers import EmployeeListSerializer

        return manual_paginated_api_response(
            request,
            employees,
            EmployeeListSerializer,
            "Employees who have not submitted fetched.",
        )
