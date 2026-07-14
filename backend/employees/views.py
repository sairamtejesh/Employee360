from datetime import timedelta
from secrets import randbelow

from django.conf import settings
from django.core.cache import cache
from django.core.mail import EmailMultiAlternatives
from django.db import IntegrityError, transaction
from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncMonth, TruncWeek
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.generics import ListAPIView, ListCreateAPIView, RetrieveUpdateDestroyAPIView
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.views import APIView

from accounts.models import User
from accounts.permissions import IsAdminUserRole, IsEmployeeUserRole
from office_work_tracker.pagination import paginated_api_response
from accounts.views import create_login_session, default_login_otp, real_login_otp_enabled, token_payload_for
from office_work_tracker.realtime import broadcast_presence
from office_work_tracker.responses import api_response
from office_work_tracker.tenancy import scope_employees_for_admin
from leave_requests.services import availability_for_employee, leave_balance_for_employee
from tasks.models import Task, TaskWorkAssignment
from tasks.serializers import TaskSerializer
from work_updates.models import DailyWorkUpdate
from .models import Department, Designation, EmployeeProfile, EmployeeSessionLog, OTPVerification, Policy
from .serializers import (
    DepartmentSerializer,
    DesignationSerializer,
    EmployeeListSerializer,
    EmployeePresenceSerializer,
    EmployeeProfileSerializer,
    PolicySerializer,
    OTPRequestSerializer,
    OTPVerifySerializer,
)

OTP_RESEND_SECONDS = 60
OTP_MAX_REQUESTS_PER_HOUR = 5
OTP_MAX_VERIFY_ATTEMPTS = 5


def generate_employee_otp():
    if not real_login_otp_enabled():
        return default_login_otp()
    return f"{randbelow(1000000):06d}"


def save_employee_otp(employee, otp):
    verification = (
        OTPVerification.objects.filter(employee=employee)
        .order_by("-created_at")
        .first()
    )
    if verification:
        verification.email = employee.user.email
        verification.otp = otp
        verification.expires_at = OTPVerification.expiry_time()
        verification.is_used = False
        verification.save(update_fields=["email", "otp", "expires_at", "is_used"])
        return verification
    return OTPVerification.objects.create(
        employee=employee,
        email=employee.user.email,
        otp=otp,
        expires_at=OTPVerification.expiry_time(),
    )


def throttle_key(prefix, identifier):
    return f"employee360:{prefix}:{identifier}"


def increment_cache_counter(key, timeout):
    if cache.add(key, 0, timeout):
        return cache.incr(key)
    try:
        return cache.incr(key)
    except ValueError:
        cache.set(key, 1, timeout)
        return 1


def employee_otp_email_html(otp):
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>MyHub Login OTP</title>
</head>
<body style="margin:0;padding:0;background-color:#f4f6f9;font-family:Arial,Helvetica,sans-serif;">
    <table width="100%" cellpadding="0" cellspacing="0" style="background-color:#f4f6f9;padding:30px 0;">
        <tr>
            <td align="center">
                <table width="600" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:10px;overflow:hidden;">
                    <tr>
                        <td align="center" style="background:#2563eb;padding:25px;">
                            <h1 style="color:#ffffff;margin:0;font-size:28px;">MyHub</h1>
                        </td>
                    </tr>
                    <tr>
                        <td style="padding:40px 30px;">
                            <h2 style="margin-top:0;color:#333333;">Login Verification</h2>
                            <p style="font-size:16px;line-height:1.6;color:#555555;">
                                We received a request to sign in to your MyHub account.
                                Please use the following One-Time Password (OTP) to complete your login:
                            </p>
                            <div style="text-align:center;margin:30px 0;">
                                <span style="display:inline-block;padding:15px 30px;background:#eef4ff;border:2px dashed #2563eb;border-radius:8px;font-size:32px;font-weight:bold;letter-spacing:6px;color:#2563eb;">
                                    {otp}
                                </span>
                            </div>
                            <p style="font-size:15px;color:#555555;">
                                This OTP is valid for <strong>10 minutes</strong>.
                            </p>
                            <p style="font-size:15px;color:#555555;">
                                If you did not request this login, you can safely ignore this email.
                            </p>
                            <p style="margin-top:30px;color:#555555;">
                                Regards,<br>
                                <strong>MyHub Team</strong>
                            </p>
                        </td>
                    </tr>
                    <tr>
                        <td align="center" style="background:#f8fafc;padding:20px;font-size:12px;color:#888888;">
                            &copy; 2026 MyHub. All rights reserved.
                            <br>
                            {settings.DEFAULT_FROM_EMAIL}
                        </td>
                    </tr>
                </table>
            </td>
        </tr>
    </table>
</body>
</html>"""


def send_employee_otp_email(employee, otp):
    subject = "MyHub Login OTP"
    text_body = (
        "We received a request to sign in to your MyHub account.\n\n"
        f"Your login OTP is {otp}.\n\n"
        "This OTP is valid for 10 minutes.\n"
        "If you did not request this login, you can safely ignore this email.\n\n"
        "Regards,\nMyHub Team"
    )
    message = EmailMultiAlternatives(
        subject,
        text_body,
        settings.DEFAULT_FROM_EMAIL,
        [employee.user.email],
    )
    message.attach_alternative(employee_otp_email_html(otp), "text/html")
    message.send(fail_silently=False)


class AdminEmployeeListCreateView(ListCreateAPIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "employees"

    def get_required_admin_screens(self):
        if self.request.method == "GET":
            # Asset managers need the scoped employee list to assign inventory,
            # even when they do not have access to the Employees screen itself.
            return ["employees", "tasks", "teams", "reports", "leave_requests", "assets", "asset_management", "company_assets"]
        return [self.required_admin_screen]

    def get_queryset(self):
        queryset = scope_employees_for_admin(EmployeeProfile.objects.select_related("user"), self.request.user).order_by("-created_at")
        search = self.request.query_params.get("search")
        department = self.request.query_params.get("department")
        designation = self.request.query_params.get("designation")
        team = self.request.query_params.get("team")
        active = self.request.query_params.get("active")
        if search:
            queryset = queryset.filter(
                Q(user__full_name__icontains=search)
                | Q(user__email__icontains=search)
                | Q(c_code__icontains=search)
            )
        if department:
            queryset = queryset.filter(department__iexact=department)
        if designation:
            queryset = queryset.filter(designation__iexact=designation)
        if team:
            queryset = queryset.filter(team__iexact=team)
        if active in {"true", "false"}:
            queryset = queryset.filter(user__is_active=(active == "true"))
        return queryset

    def get_serializer_class(self):
        if self.request.method == "GET":
            return EmployeeListSerializer
        return EmployeeProfileSerializer

    def list(self, request, *args, **kwargs):
        return paginated_api_response(self, self.get_queryset(), "Employees fetched.")

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        employee = serializer.save()
        return api_response(True, "Employee created.", EmployeeListSerializer(employee).data, 201)


class AdminDepartmentListCreateView(ListCreateAPIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "employees"
    serializer_class = DepartmentSerializer

    def get_queryset(self):
        queryset = Department.objects.filter(organization=self.request.user.organization).annotate(designation_count=Count("designations"))
        if self.request.query_params.get("active") in {"true", "false"}:
            queryset = queryset.filter(is_active=self.request.query_params["active"] == "true")
        return queryset

    def list(self, request, *args, **kwargs):
        return api_response(True, "Departments fetched.", self.get_serializer(self.get_queryset(), many=True).data)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            department = serializer.save(organization=request.user.organization, created_by=request.user)
        except IntegrityError:
            return api_response(False, "Department already exists.", None, 400)
        return api_response(True, "Department created.", self.get_serializer(department).data, 201)


class AdminDepartmentDetailView(RetrieveUpdateDestroyAPIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "employees"
    serializer_class = DepartmentSerializer

    def get_queryset(self):
        return Department.objects.filter(organization=self.request.user.organization).annotate(designation_count=Count("designations"))

    def retrieve(self, request, *args, **kwargs):
        return api_response(True, "Department fetched.", self.get_serializer(self.get_object()).data)

    def update(self, request, *args, **kwargs):
        serializer = self.get_serializer(self.get_object(), data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            department = serializer.save()
        except IntegrityError:
            return api_response(False, "Department already exists.", None, 400)
        return api_response(True, "Department updated.", self.get_serializer(department).data)

    def destroy(self, request, *args, **kwargs):
        department = self.get_object()
        if EmployeeProfile.objects.filter(user__organization=request.user.organization, department__iexact=department.name).exists():
            department.is_active = False
            department.save(update_fields=["is_active", "updated_at"])
            return api_response(True, "Department disabled because employees are using it.", self.get_serializer(department).data)
        department.delete()
        return api_response(True, "Department deleted.", None)


class AdminDesignationListCreateView(ListCreateAPIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "employees"
    serializer_class = DesignationSerializer

    def get_queryset(self):
        queryset = Designation.objects.select_related("department").filter(organization=self.request.user.organization)
        if self.request.query_params.get("department"):
            queryset = queryset.filter(department_id=self.request.query_params["department"])
        if self.request.query_params.get("active") in {"true", "false"}:
            queryset = queryset.filter(is_active=self.request.query_params["active"] == "true")
        return queryset

    def list(self, request, *args, **kwargs):
        return api_response(True, "Designations fetched.", self.get_serializer(self.get_queryset(), many=True).data)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        try:
            designation = serializer.save(organization=request.user.organization, created_by=request.user)
        except IntegrityError:
            return api_response(False, "Designation already exists for this department.", None, 400)
        return api_response(True, "Designation created.", self.get_serializer(designation).data, 201)


class AdminDesignationDetailView(RetrieveUpdateDestroyAPIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "employees"
    serializer_class = DesignationSerializer

    def get_queryset(self):
        return Designation.objects.select_related("department").filter(organization=self.request.user.organization)

    def retrieve(self, request, *args, **kwargs):
        return api_response(True, "Designation fetched.", self.get_serializer(self.get_object()).data)

    def update(self, request, *args, **kwargs):
        serializer = self.get_serializer(self.get_object(), data=request.data, partial=True, context={"request": request})
        serializer.is_valid(raise_exception=True)
        try:
            designation = serializer.save()
        except IntegrityError:
            return api_response(False, "Designation already exists for this department.", None, 400)
        return api_response(True, "Designation updated.", self.get_serializer(designation).data)

    def destroy(self, request, *args, **kwargs):
        designation = self.get_object()
        if EmployeeProfile.objects.filter(user__organization=request.user.organization, department__iexact=designation.department.name, designation__iexact=designation.name).exists():
            designation.is_active = False
            designation.save(update_fields=["is_active", "updated_at"])
            return api_response(True, "Designation disabled because employees are using it.", self.get_serializer(designation).data)
        designation.delete()
        return api_response(True, "Designation deleted.", None)


class AdminPolicyListCreateView(ListCreateAPIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "policies"
    serializer_class = PolicySerializer
    parser_classes = [MultiPartParser, FormParser]

    def get_queryset(self):
        queryset = Policy.objects.filter(organization=self.request.user.organization).select_related("created_by")
        category = self.request.query_params.get("category")
        active = self.request.query_params.get("active")
        search = self.request.query_params.get("search")
        if category:
            queryset = queryset.filter(category=category)
        if active in {"true", "false"}:
            queryset = queryset.filter(is_active=(active == "true"))
        if search:
            queryset = queryset.filter(Q(title__icontains=search) | Q(summary__icontains=search) | Q(content__icontains=search))
        return queryset

    def list(self, request, *args, **kwargs):
        return paginated_api_response(self, self.get_queryset(), "Policies fetched.")

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        policy = serializer.save(organization=request.user.organization, created_by=request.user)
        return api_response(True, "Policy created.", self.get_serializer(policy).data, 201)


class AdminPolicyDetailView(RetrieveUpdateDestroyAPIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "policies"
    serializer_class = PolicySerializer
    parser_classes = [MultiPartParser, FormParser]

    def get_queryset(self):
        return Policy.objects.filter(organization=self.request.user.organization).select_related("created_by")

    def update(self, request, *args, **kwargs):
        policy = self.get_object()
        serializer = self.get_serializer(policy, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        if request.data.get("remove_attachment") == "true" and policy.attachment:
            policy.attachment.delete(save=False)
            policy.attachment = ""
        if request.FILES.get("attachment") and policy.attachment:
            policy.attachment.delete(save=False)
        policy = serializer.save()
        return api_response(True, "Policy updated.", self.get_serializer(policy).data)

    def destroy(self, request, *args, **kwargs):
        policy = self.get_object()
        if policy.attachment:
            policy.attachment.delete(save=False)
        policy.delete()
        return api_response(True, "Policy deleted.", None)


class EmployeePolicyListView(ListAPIView):
    permission_classes = [IsEmployeeUserRole]
    serializer_class = PolicySerializer
    pagination_class = None

    def get_queryset(self):
        queryset = Policy.objects.filter(
            organization=self.request.user.organization,
            is_active=True,
        ).select_related("created_by")
        category = self.request.query_params.get("category")
        search = self.request.query_params.get("search")
        if category:
            queryset = queryset.filter(category=category)
        if search:
            queryset = queryset.filter(Q(title__icontains=search) | Q(summary__icontains=search) | Q(content__icontains=search))
        return queryset

    def list(self, request, *args, **kwargs):
        return api_response(True, "Policies fetched.", self.get_serializer(self.get_queryset(), many=True).data)


class AdminEmployeeDetailView(RetrieveUpdateDestroyAPIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "employees"
    serializer_class = EmployeeProfileSerializer

    def get_queryset(self):
        return scope_employees_for_admin(EmployeeProfile.objects.select_related("user"), self.request.user)

    def retrieve(self, request, *args, **kwargs):
        employee = self.get_object()
        return api_response(True, "Employee fetched.", EmployeeListSerializer(employee).data)

    def update(self, request, *args, **kwargs):
        employee = self.get_object()
        serializer = self.get_serializer(employee, data=request.data, partial=True, context={"request": request})
        serializer.is_valid(raise_exception=True)
        employee = serializer.save()
        return api_response(True, "Employee updated.", EmployeeListSerializer(employee).data)

    def destroy(self, request, *args, **kwargs):
        employee = self.get_object()
        user = employee.user
        with transaction.atomic():
            user.delete()
        return api_response(True, "Employee permanently deleted.", None)


class AdminEmployeeAnalyticsView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "employees"

    def get(self, request, pk):
        employee = get_object_or_404(scope_employees_for_admin(EmployeeProfile.objects.select_related("user"), request.user), pk=pk)
        today = timezone.localdate()
        month_start = today.replace(day=1)
        week_start = today - timedelta(days=today.weekday())
        open_statuses = [Task.Status.PENDING, Task.Status.IN_PROGRESS, Task.Status.PUSHED_TO_TESTING, Task.Status.REOPENED]
        work_assignments = TaskWorkAssignment.objects.filter(employee=employee, task__task_bucket=Task.TaskBucket.NORMAL)
        assigned_task_ids = work_assignments.values_list("task_id", flat=True)
        tasks = Task.objects.filter(id__in=assigned_task_ids).select_related("project", "team", "assigned_by").prefetch_related("comments", "work_assignments__employee__user")
        updates = DailyWorkUpdate.objects.filter(employee=employee)
        sessions = EmployeeSessionLog.objects.filter(employee=employee)
        today_sessions = sessions.filter(login_at__date=today)

        total_tasks = tasks.count()
        completed_tasks = work_assignments.filter(completion_count__gt=0).values("task_id").distinct().count()
        overdue_tasks = tasks.filter(due_date__lt=today, status__in=open_statuses).count()
        blocked_tasks = tasks.filter(status=Task.Status.REOPENED).count()
        active_task_ids = work_assignments.exclude(status=TaskWorkAssignment.WorkStatus.COMPLETED).values_list("task_id", flat=True)
        active_tasks = tasks.filter(id__in=active_task_ids)
        completion_rate = round((completed_tasks / total_tasks) * 100, 1) if total_tasks else 0
        overdue_rate = round((overdue_tasks / total_tasks) * 100, 1) if total_tasks else 0
        submitted_days = updates.values("work_date").distinct().count()
        productivity_score = max(0, min(100, round((completion_rate * 0.55) + min(submitted_days, 30) + (0 if blocked_tasks else 10) - overdue_rate * 0.25, 1)))
        attendance_score = 100 if today_sessions.exists() else 0
        availability = availability_for_employee(employee, today)
        leave_balance = leave_balance_for_employee(employee, today.year)
        role_work = {}
        for role_key, role_label in TaskWorkAssignment.Role.choices:
            role_assignments = work_assignments.filter(role=role_key)
            totals = role_assignments.aggregate(completion_cycles=Sum("completion_count"), reopen_cycles=Sum("reopen_count"))
            role_work[role_key] = {
                "label": role_label,
                "assigned": role_assignments.count(),
                "completed": role_assignments.filter(completion_count__gt=0).count(),
                "currently_completed": role_assignments.filter(status=TaskWorkAssignment.WorkStatus.COMPLETED).count(),
                "completion_cycles": totals["completion_cycles"] or 0,
                "reopen_cycles": totals["reopen_cycles"] or 0,
            }

        def progress_for(task):
            if task.status in [Task.Status.TESTING_VERIFIED, Task.Status.COMPLETED]:
                return 100
            if task.status == Task.Status.IN_PROGRESS:
                return 55
            if task.status == Task.Status.REOPENED:
                return 35
            return 15

        current_tasks = []
        for task in active_tasks.order_by("due_date", "-created_at")[:8]:
            task_data = TaskSerializer(task, context={"request": request}).data
            task_data["progress_percentage"] = progress_for(task)
            current_tasks.append(task_data)

        weekly_productivity = list(
            updates.filter(work_date__gte=week_start - timedelta(days=28))
            .annotate(week=TruncWeek("work_date"))
            .values("week")
            .annotate(updates=Count("id"), minutes=Sum("time_spent_minutes"))
            .order_by("week")
        )
        monthly_productivity = list(
            updates.filter(work_date__gte=month_start.replace(month=1))
            .annotate(month=TruncMonth("work_date"))
            .values("month")
            .annotate(updates=Count("id"), minutes=Sum("time_spent_minutes"))
            .order_by("month")
        )

        return api_response(
            True,
            "Employee analytics fetched.",
            {
                "overview": {
                    **EmployeeListSerializer(employee).data,
                    "role": employee.user.role,
                    "login_status": "Logged in" if sessions.filter(is_active=True).exists() else "Logged out",
                    "availability": availability,
                },
                "task_summary": {
                    "total_tasks": total_tasks,
                    "active_tasks": active_tasks.count(),
                    "pending_tasks": tasks.filter(status=Task.Status.PENDING).count(),
                    "completed_tasks": completed_tasks,
                    "overdue_tasks": overdue_tasks,
                    "rejected_tasks": blocked_tasks,
                    "completion_rate": completion_rate,
                    "overdue_rate": overdue_rate,
                    "work_completion_cycles": work_assignments.aggregate(total=Sum("completion_count"))["total"] or 0,
                    "role_work": role_work,
                },
                "work_analytics": {
                    "productivity_score": productivity_score,
                    "completion_percentage": completion_rate,
                    "overdue_percentage": overdue_rate,
                    "task_success_rate": completion_rate,
                    "weekly": weekly_productivity,
                    "monthly": monthly_productivity,
                },
                "attendance": {
                    "availability": availability,
                    "leave_balance": leave_balance,
                    "first_login_today": today_sessions.order_by("login_at").values_list("login_at", flat=True).first(),
                    "last_login_today": today_sessions.order_by("-login_at").values_list("login_at", flat=True).first(),
                    "total_logins": sessions.count(),
                    "working_seconds_today": sum(session.duration_seconds for session in today_sessions),
                    "active_seconds": employee.active_duration_seconds,
                },
                "performance": {
                    "productivity_score": productivity_score,
                    "efficiency_score": max(0, min(100, round(completion_rate - overdue_rate, 1))),
                    "completion_score": completion_rate,
                    "attendance_score": attendance_score,
                    "overall_performance_score": round((productivity_score * 0.7) + (attendance_score * 0.3), 1),
                },
                "current_active_tasks": current_tasks,
                "charts": {
                    "by_status": list(tasks.values("status").annotate(count=Count("id")).order_by("status")),
                    "by_priority": list(tasks.values("priority").annotate(count=Count("id")).order_by("priority")),
                },
            },
        )


class AdminEmployeePresenceListView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "dashboard"

    def get(self, request):
        employees = scope_employees_for_admin(
            EmployeeProfile.objects.select_related("user").filter(user__is_active=True),
            request.user,
        )
        serializer = EmployeeListSerializer(employees, many=True)
        online = [item for item in serializer.data if item["presence_status"] != EmployeeProfile.PresenceStatus.OFFLINE]
        offline = [item for item in serializer.data if item["presence_status"] == EmployeeProfile.PresenceStatus.OFFLINE]
        return api_response(
            True,
            "Employee presence fetched.",
            {
                "online_count": len(online),
                "offline_count": len(offline),
                "employees": serializer.data,
            },
        )


class EmployeePresenceView(APIView):
    permission_classes = [IsEmployeeUserRole]

    def patch(self, request):
        employee = request.user.employee_profile
        serializer = EmployeePresenceSerializer(employee, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        status = serializer.validated_data["presence_status"]
        now = timezone.now()
        employee.presence_status = status
        employee.last_active_at = now
        employee.active_since = now if status != EmployeeProfile.PresenceStatus.OFFLINE and not employee.active_since else employee.active_since
        if status == EmployeeProfile.PresenceStatus.OFFLINE:
            employee.active_since = None
            EmployeeSessionLog.objects.filter(employee=employee, is_active=True).update(
                logout_at=now,
                last_seen_at=now,
                is_active=False,
            )
        employee.save(update_fields=["presence_status", "last_active_at", "active_since", "updated_at"])
        data = EmployeeListSerializer(employee).data
        broadcast_presence(data)
        return api_response(True, "Presence updated.", data)

    def post(self, request):
        employee = request.user.employee_profile
        now = timezone.now()
        if employee.presence_status == EmployeeProfile.PresenceStatus.OFFLINE:
            employee.presence_status = EmployeeProfile.PresenceStatus.ONLINE
            employee.active_since = now
        if not employee.active_since:
            employee.active_since = now
        employee.last_active_at = now
        employee.save(update_fields=["presence_status", "last_active_at", "active_since", "updated_at"])
        data = EmployeeListSerializer(employee).data
        broadcast_presence(data)
        return api_response(True, "Presence activity saved.", data)


class EmployeeProfileSelfView(APIView):
    permission_classes = [IsEmployeeUserRole]

    def get(self, request):
        return api_response(True, "Profile fetched.", EmployeeListSerializer(request.user.employee_profile).data)


class EmployeeProfilePictureView(APIView):
    permission_classes = [IsEmployeeUserRole]
    parser_classes = [MultiPartParser, FormParser]

    def put(self, request):
        return self._save_picture(request)

    def patch(self, request):
        return self._save_picture(request)

    def delete(self, request):
        employee = request.user.employee_profile
        if employee.profile_picture:
            employee.profile_picture.delete(save=False)
            employee.profile_picture = ""
            employee.save(update_fields=["profile_picture", "updated_at"])
        return api_response(True, "Profile picture deleted.", EmployeeListSerializer(employee).data)

    def _save_picture(self, request):
        employee = request.user.employee_profile
        upload = request.FILES.get("profile_picture") or request.FILES.get("image")
        if not upload:
            return api_response(False, "Upload a profile picture.", None, 400)
        if getattr(upload, "content_type", "") not in {"image/jpeg", "image/png", "image/webp"}:
            return api_response(False, "Upload a JPG, PNG, or WebP image.", None, 400)
        if upload.size > 5 * 1024 * 1024:
            return api_response(False, "Profile picture must be 5 MB or smaller.", None, 400)
        if employee.profile_picture:
            employee.profile_picture.delete(save=False)
        employee.profile_picture = upload
        employee.save(update_fields=["profile_picture", "updated_at"])
        return api_response(True, "Profile picture updated.", EmployeeListSerializer(employee).data)


class EmployeeOTPRequestView(APIView):
    authentication_classes = []
    permission_classes = []

    def post(self, request):
        serializer = OTPRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        c_code = serializer.validated_data["c_code"]
        try:
            employee = EmployeeProfile.objects.select_related("user").get(c_code__iexact=c_code)
        except EmployeeProfile.DoesNotExist:
            return api_response(False, "Invalid C-Code.", None, 404)
        if not employee.user.is_active:
            return api_response(False, "Employee is inactive.", None, 403)

        cooldown_key = throttle_key("otp-cooldown", employee.id)
        if cache.get(cooldown_key):
            return api_response(
                False,
                f"Please wait {OTP_RESEND_SECONDS} seconds before requesting another OTP.",
                {"retry_after_seconds": OTP_RESEND_SECONDS},
                429,
            )

        hourly_key = throttle_key("otp-hourly", employee.id)
        if increment_cache_counter(hourly_key, 60 * 60) > OTP_MAX_REQUESTS_PER_HOUR:
            return api_response(False, "Too many OTP requests. Please try again later.", None, 429)

        otp = generate_employee_otp()
        save_employee_otp(employee, otp)
        if real_login_otp_enabled():
            send_employee_otp_email(employee, otp)
        cache.set(cooldown_key, True, OTP_RESEND_SECONDS)
        cache.delete(throttle_key("otp-verify", employee.id))
        return api_response(
            True,
            "OTP sent to registered email." if real_login_otp_enabled() else "Default OTP is enabled.",
            {"email": employee.user.email, "resend_after_seconds": OTP_RESEND_SECONDS},
        )


class EmployeeOTPVerifyView(APIView):
    authentication_classes = []
    permission_classes = []

    def post(self, request):
        serializer = OTPVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        c_code = serializer.validated_data["c_code"]
        otp = serializer.validated_data["otp"]
        try:
            employee = EmployeeProfile.objects.select_related("user").get(c_code__iexact=c_code)
        except EmployeeProfile.DoesNotExist:
            return api_response(False, "Invalid C-Code.", None, 404)

        attempts_key = throttle_key("otp-verify", employee.id)
        if increment_cache_counter(attempts_key, 10 * 60) > OTP_MAX_VERIFY_ATTEMPTS:
            OTPVerification.objects.filter(employee=employee, is_used=False).update(is_used=True)
            return api_response(False, "Too many incorrect OTP attempts. Please request a new OTP.", None, 429)

        verification = (
            OTPVerification.objects.filter(employee=employee, otp=otp, is_used=False)
            .order_by("-created_at")
            .first()
        )
        if not verification or verification.is_expired:
            return api_response(False, "Invalid or expired OTP.", None, 400)
        if employee.user.role != User.Role.EMPLOYEE or not employee.user.is_active:
            return api_response(False, "Employee cannot login.", None, 403)
        verification.is_used = True
        verification.save(update_fields=["is_used"])
        now = timezone.now()
        employee.presence_status = EmployeeProfile.PresenceStatus.ONLINE
        employee.last_active_at = now
        employee.active_since = now
        employee.save(update_fields=["presence_status", "last_active_at", "active_since", "updated_at"])
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        EmployeeSessionLog.objects.create(
            employee=employee,
            login_at=now,
            last_seen_at=now,
            ip_address=(forwarded.split(",")[0].strip() if forwarded else request.META.get("REMOTE_ADDR")) or None,
            user_agent=request.META.get("HTTP_USER_AGENT", "")[:1000],
            is_active=True,
        )
        create_login_session(request, employee.user, "employee_otp")
        broadcast_presence(EmployeeListSerializer(employee).data)
        cache.delete(attempts_key)
        return api_response(True, "Login successful.", token_payload_for(employee.user))
