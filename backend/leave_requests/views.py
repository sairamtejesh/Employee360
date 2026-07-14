import json
from django.core.serializers.json import DjangoJSONEncoder
from django.db.models import Q, Sum
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework.views import APIView

from accounts.models import User
from accounts.permissions import IsAdminUserRole, IsEmployeeUserRole
from employees.models import EmployeeProfile
from office_work_tracker.pagination import DefaultCursorPagination, manual_paginated_api_response
from office_work_tracker.realtime import broadcast_to_user
from office_work_tracker.responses import api_response
from office_work_tracker.tenancy import admin_recipients_for_employee, scope_employees_for_admin
from projects.models import AdminNotification, Notification
from projects.serializers import AdminNotificationSerializer, NotificationSerializer
from projects.tasks import send_admin_notification_push_async, send_employee_notification_push_async
from .models import LeaveBalanceAuditLog, LeaveRequest, MonthlyLeaveLedger
from .serializers import LeaveBalanceUpdateSerializer, LeaveDecisionSerializer, LeaveRequestSerializer
from .services import (
    allocate_paid_and_lop_for_request,
    availability_map_for_employees,
    leave_balance_for_employee,
    leave_balances_for_employees,
    leave_history_for_employee,
    leave_year_bounds,
    leave_year_start_for_date,
    recompute_leave_ledger,
)


def json_safe(value):
    return json.loads(json.dumps(value, cls=DjangoJSONEncoder))


def queue_admin_push(notification):
    try:
        send_admin_notification_push_async.delay(notification.id)
    except Exception:
        send_admin_notification_push_async.apply(args=[notification.id])


def queue_employee_push(notification):
    try:
        send_employee_notification_push_async.delay(notification.id)
    except Exception:
        send_employee_notification_push_async.apply(args=[notification.id])


def request_type_label(leave_request):
    return "Work From Home" if leave_request.request_type == LeaveRequest.RequestType.WORK_FROM_HOME else f"{leave_request.get_leave_category_display()} Leave"


def notify_admins_leave_request(leave_request):
    label = request_type_label(leave_request)
    for admin_user in admin_recipients_for_employee(leave_request.employee, "leave_requests"):
        notification = AdminNotification.objects.create(
            user=admin_user,
            leave_request=leave_request,
            title=f"{label} request from {leave_request.employee.user.full_name}",
            message=f"{leave_request.employee.user.full_name} requested {label.lower()} from {leave_request.start_date} to {leave_request.end_date}.",
            notification_type=AdminNotification.NotificationType.LEAVE_REQUEST,
        )
        broadcast_to_user(admin_user.id, "notification.new", AdminNotificationSerializer(notification).data)
        queue_admin_push(notification)


def notify_employee_leave_decision(leave_request):
    approved = leave_request.status == LeaveRequest.Status.APPROVED
    label = request_type_label(leave_request)
    notification = Notification.objects.create(
        employee=leave_request.employee,
        leave_request=leave_request,
        title=f"{label} {leave_request.status.lower()}",
        message=f"Your {label.lower()} request for {leave_request.start_date} to {leave_request.end_date} was {leave_request.status.lower()}.",
        notification_type=Notification.NotificationType.LEAVE_REQUEST_APPROVED if approved else Notification.NotificationType.LEAVE_REQUEST_REJECTED,
    )
    broadcast_to_user(leave_request.employee.user_id, "notification.new", NotificationSerializer(notification).data)
    queue_employee_push(notification)


class EmployeeLeaveRequestListCreateView(APIView):
    permission_classes = [IsEmployeeUserRole]
    required_employee_screen = "leave_requests"

    def get(self, request):
        requests = request.user.employee_profile.leave_requests.select_related("employee__user", "reviewed_by")
        return manual_paginated_api_response(request, requests, LeaveRequestSerializer, "Leave requests fetched.")

    def post(self, request):
        serializer = LeaveRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        leave_request = serializer.save(employee=request.user.employee_profile)
        notify_admins_leave_request(leave_request)
        return api_response(True, "Request submitted for approval.", LeaveRequestSerializer(leave_request).data, 201)


class EmployeeLeaveRequestCancelView(APIView):
    permission_classes = [IsEmployeeUserRole]
    required_employee_screen = "leave_requests"

    def post(self, request, pk):
        leave_request = request.user.employee_profile.leave_requests.filter(pk=pk).first()
        if not leave_request:
            return api_response(False, "Request not found.", None, 404)
        if leave_request.status != LeaveRequest.Status.PENDING:
            return api_response(False, "Only pending requests can be cancelled.", None, 400)
        leave_request.status = LeaveRequest.Status.CANCELLED
        leave_request.save(update_fields=["status", "updated_at"])
        return api_response(True, "Request cancelled.", LeaveRequestSerializer(leave_request).data)


class EmployeeLeaveBalanceView(APIView):
    permission_classes = [IsEmployeeUserRole]
    required_employee_screen = "leave_requests"

    def get(self, request):
        year = int(request.query_params.get("year") or leave_year_start_for_date())
        return api_response(True, "Leave balance fetched.", leave_balance_for_employee(request.user.employee_profile, year))


class EmployeeLeaveHistoryView(APIView):
    permission_classes = [IsEmployeeUserRole]
    required_employee_screen = "leave_requests"

    def get(self, request):
        year = int(request.query_params.get("year") or leave_year_start_for_date())
        return api_response(True, "Leave history fetched.", leave_history_for_employee(request.user.employee_profile, year))


class AdminLeaveRequestListView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "leave_requests"

    def get(self, request):
        employees = scope_employees_for_admin(EmployeeProfile.objects.all(), request.user)
        requests = LeaveRequest.objects.select_related("employee__user", "reviewed_by").filter(employee__in=employees)
        status = request.query_params.get("status")
        request_type = request.query_params.get("request_type")
        employee_id = request.query_params.get("employee")
        department = request.query_params.get("department")
        team = request.query_params.get("team")
        date = parse_date(request.query_params.get("date") or "")
        if status:
            requests = requests.filter(status=status)
        if request_type:
            requests = requests.filter(request_type=request_type)
        if employee_id:
            requests = requests.filter(employee_id=employee_id)
        if department:
            requests = requests.filter(employee__department__iexact=department)
        if team:
            requests = requests.filter(employee__team__iexact=team)
        if date:
            requests = requests.filter(start_date__lte=date, end_date__gte=date)
        return manual_paginated_api_response(request, requests, LeaveRequestSerializer, "Leave requests fetched.")


class AdminLeaveRequestDecisionView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "leave_requests"

    def post(self, request, pk):
        employees = scope_employees_for_admin(EmployeeProfile.objects.all(), request.user)
        leave_request = LeaveRequest.objects.select_related("employee__user").filter(employee__in=employees, pk=pk).first()
        if not leave_request:
            return api_response(False, "Request not found.", None, 404)
        if leave_request.status != LeaveRequest.Status.PENDING:
            return api_response(False, "Only pending requests can be reviewed.", None, 400)
        serializer = LeaveDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if serializer.validated_data["status"] == LeaveRequest.Status.APPROVED:
            allocate_paid_and_lop_for_request(leave_request)
        leave_request.mark_decision(
            serializer.validated_data["status"],
            request.user,
            serializer.validated_data.get("decision_note", ""),
        )
        if leave_request.status == LeaveRequest.Status.APPROVED:
            recompute_leave_ledger(leave_request.employee, leave_year_start_for_date(leave_request.start_date), actor=request.user)
        AdminNotification.objects.filter(leave_request=leave_request, is_read=False).update(is_read=True)
        notify_employee_leave_decision(leave_request)
        return api_response(True, "Request reviewed.", LeaveRequestSerializer(leave_request).data)


class AdminLeaveBalanceReportView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "leave_requests"

    def get(self, request):
        year = int(request.query_params.get("year") or leave_year_start_for_date())
        employees = scope_employees_for_admin(EmployeeProfile.objects.select_related("user").filter(user__is_active=True), request.user)
        employee_id = request.query_params.get("employee")
        department = request.query_params.get("department")
        team = request.query_params.get("team")
        search = (request.query_params.get("search") or "").strip()
        if employee_id:
            employees = employees.filter(id=employee_id)
        if department:
            employees = employees.filter(department__iexact=department)
        if team:
            employees = employees.filter(team__iexact=team)
        if search:
            employees = employees.filter(
                Q(user__full_name__icontains=search)
                | Q(user__email__icontains=search)
                | Q(c_code__icontains=search)
                | Q(department__icontains=search)
                | Q(designation__icontains=search)
            )
        employee_ids = list(employees.values_list("id", flat=True))
        availability_by_employee = availability_map_for_employees(employee_ids)

        paginator = DefaultCursorPagination()
        paginator.ordering = "-created_at"
        employee_list = paginator.paginate_queryset(employees.order_by("-created_at"), request)
        page_employee_ids = [employee.id for employee in employee_list]
        page_availability = {employee_id: availability_by_employee[employee_id] for employee_id in page_employee_ids}
        balances_by_employee = leave_balances_for_employees(page_employee_ids, year)
        rows = [
            {
                "employee_id": employee.id,
                "c_code": employee.c_code,
                "full_name": employee.user.full_name,
                "department": employee.department,
                "team": employee.team,
                "designation": employee.designation,
                "availability": page_availability[employee.id],
                **balances_by_employee[employee.id],
            }
            for employee in employee_list
        ]
        year_start, year_end = leave_year_bounds(year)
        leave_totals = LeaveRequest.objects.filter(
            employee_id__in=employee_ids,
            request_type=LeaveRequest.RequestType.LEAVE,
            start_date__lte=year_end,
            end_date__gte=year_start,
        ).aggregate(
            used_leave_days=Sum("paid_leave_days", filter=Q(status=LeaveRequest.Status.APPROVED)),
            lop_leave_days=Sum("lop_days", filter=Q(status=LeaveRequest.Status.APPROVED)),
            pending_leave_days=Sum("paid_leave_days", filter=Q(status=LeaveRequest.Status.PENDING)),
            pending_lop_leave_days=Sum("lop_days", filter=Q(status=LeaveRequest.Status.PENDING)),
        )
        approved_wfh_days = sum(
            request.total_days
            for request in LeaveRequest.objects.filter(
                employee_id__in=employee_ids,
                request_type=LeaveRequest.RequestType.WORK_FROM_HOME,
                status=LeaveRequest.Status.APPROVED,
                start_date__lte=year_end,
                end_date__gte=year_start,
            )
        )
        totals = {
            "used_leave_days": leave_totals.get("used_leave_days") or 0,
            "lop_leave_days": leave_totals.get("lop_leave_days") or 0,
            "pending_leave_days": leave_totals.get("pending_leave_days") or 0,
            "pending_lop_leave_days": leave_totals.get("pending_lop_leave_days") or 0,
            "approved_wfh_days": approved_wfh_days,
        }
        summary = {
            "year": year,
            "employees_count": len(employee_ids),
            **totals,
            "on_leave_today": sum(1 for item in availability_by_employee.values() if item["status"] == "LEAVE"),
            "wfh_today": sum(1 for item in availability_by_employee.values() if item["status"] == "WORK_FROM_HOME"),
        }
        return api_response(
            True,
            "Leave balance report fetched.",
            {
                "summary": summary,
                "employees": {
                    "count": paginator.page.paginator.count,
                    "page_count": len(rows),
                    "page": paginator.page.number,
                    "page_size": paginator.get_page_size(request) or len(rows) or paginator.page_size,
                    "total_pages": paginator.page.paginator.num_pages,
                    "has_next": paginator.page.has_next(),
                    "has_previous": paginator.page.has_previous(),
                    "next": paginator.get_next_link(),
                    "previous": paginator.get_previous_link(),
                    "results": rows,
                },
            },
        )


class AdminLeaveBalanceUpdateView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "leave_requests"

    def patch(self, request, employee_id):
        employee = scope_employees_for_admin(
            EmployeeProfile.objects.select_related("user"), request.user
        ).filter(id=employee_id).first()
        if not employee:
            return api_response(False, "Employee not found.", None, 404)
        serializer = LeaveBalanceUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        year = values.get("leave_year_start") or values.get("year")
        before = leave_balance_for_employee(employee, year)
        ledger = None
        if "probation_end_date" in values:
            employee.probation_end_date = values["probation_end_date"]
            employee.is_employee_probation_completed = bool(values["probation_end_date"] and values["probation_end_date"] <= timezone.localdate())
            employee.save(update_fields=["probation_end_date", "is_employee_probation_completed", "updated_at"])
        if values.get("month"):
            month = values["month"]
            ledger = MonthlyLeaveLedger.objects.filter(employee=employee, leave_year_start=year, month=month).first()
            if not ledger:
                recompute_leave_ledger(employee, year, actor=request.user)
                ledger = MonthlyLeaveLedger.objects.filter(employee=employee, leave_year_start=year, month=month).first()
            if not ledger:
                return api_response(False, "Leave ledger month not found.", None, 404)
            if "monthly_credit" in values:
                ledger.monthly_credit_override = values["monthly_credit"]
            if "carry_forward" in values:
                ledger.carry_forward_override = values["carry_forward"]
            if "leave_balance" in values:
                ledger.closing_balance_override = values["leave_balance"]
            if "lop_days" in values:
                ledger.lop_adjustment = values["lop_days"]
            if "paid_used" in values:
                ledger.paid_used_adjustment = values["paid_used"]
            ledger.updated_by = request.user
            ledger.save()
        recompute_leave_ledger(employee, year, actor=request.user)
        after = leave_balance_for_employee(employee, year)
        LeaveBalanceAuditLog.objects.create(
            employee=employee,
            ledger=ledger,
            actor=request.user,
            action="ADMIN_BALANCE_UPDATE",
            before=json_safe(before),
            after=json_safe(after),
            note=values.get("note", ""),
        )
        return api_response(
            True,
            "Leave balance updated.",
            after,
        )


class AdminAvailabilityTodayView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "dashboard"

    def get(self, request):
        employees = scope_employees_for_admin(EmployeeProfile.objects.select_related("user").filter(user__is_active=True), request.user)
        employee_list = list(employees)
        availability_by_employee = availability_map_for_employees([employee.id for employee in employee_list])
        rows = [
            {
                "employee_id": employee.id,
                "full_name": employee.user.full_name,
                "department": employee.department,
                "designation": employee.designation,
                "presence_status": employee.effective_presence_status,
                "availability": availability_by_employee[employee.id],
            }
            for employee in employee_list
        ]
        return api_response(
            True,
            "Today availability fetched.",
            {
                "office": [row for row in rows if row["availability"]["status"] == "OFFICE"],
                "leave": [row for row in rows if row["availability"]["status"] == "LEAVE"],
                "work_from_home": [row for row in rows if row["availability"]["status"] == "WORK_FROM_HOME"],
            },
        )
