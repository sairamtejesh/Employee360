import csv
import logging
from calendar import monthrange
from datetime import date, timedelta
from io import BytesIO

from django.db import transaction
from django.db.models import Avg, Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework.generics import ListCreateAPIView, RetrieveUpdateDestroyAPIView
from rest_framework.views import APIView

from accounts.models import User
from accounts.permissions import IsAdminUserRole, IsEmployeeUserRole
from employees.models import EmployeeProfile
from employees.serializers import EmployeeListSerializer
from holidays.models import Holiday
from leave_requests.models import LeaveRequest
from leave_requests.services import is_lop_leave_request, leave_days_in_range
from office_work_tracker.pagination import manual_paginated_api_response, paginated_api_response
from office_work_tracker.realtime import broadcast_to_user
from office_work_tracker.responses import api_response
from office_work_tracker.tenancy import admin_recipients_for_employee, filter_queryset_by_team, scope_employees_for_admin
from projects.models import AdminNotification, Notification, Team
from projects.serializers import AdminNotificationSerializer, NotificationSerializer
from projects.tasks import send_admin_notification_push_async, send_employee_notification_push_async

from .models import AttendanceAuditLog, AttendanceEvent, AttendancePolicy, AttendanceRecord, AttendanceRegularization, OfficeLocation
from .serializers import (
    AttendanceAdminUpdateSerializer,
    AttendanceAuditLogSerializer,
    AttendanceCoordinatesSerializer,
    AttendanceEventSerializer,
    AttendancePolicySerializer,
    AttendanceRecordSerializer,
    AttendanceRegularizationSerializer,
    OfficeLocationSerializer,
    RegularizationDecisionSerializer,
)
from .services import AttendanceError, audit_log, check_in, check_out, client_metadata, policy_snapshot, recalculate_attendance, resolve_policy


ATTENDANCE_EXPORT_STATUS_LABELS = {
    AttendanceRecord.Status.PRESENT: "Present",
    AttendanceRecord.Status.LATE: "Late",
    AttendanceRecord.Status.CHECKED_IN: "Checked In",
    AttendanceRecord.Status.HALF_DAY: "Half Day",
    AttendanceRecord.Status.ABSENT: "Absent",
    AttendanceRecord.Status.INCOMPLETE: "Incomplete",
}

logger = logging.getLogger(__name__)


def admin_employees(request):
    return scope_employees_for_admin(EmployeeProfile.objects.all(), request.user)


def attendance_queryset_for_admin(request):
    return AttendanceRecord.objects.select_related(
        "employee__user", "policy", "office"
    ).filter(employee__in=admin_employees(request))


def create_admin_notification(user, **kwargs):
    notification = AdminNotification.objects.create(user=user, **kwargs)
    payload = AdminNotificationSerializer(notification).data
    broadcast_to_user(user.id, "notification.new", payload)
    def enqueue_push():
        try:
            send_admin_notification_push_async.delay(notification.id)
        except Exception:
            logger.exception("Could not queue admin attendance notification push for notification_id=%s.", notification.id)

    transaction.on_commit(enqueue_push)
    return notification


def create_employee_notification(employee, **kwargs):
    notification = Notification.objects.create(employee=employee, **kwargs)
    payload = NotificationSerializer(notification).data
    broadcast_to_user(employee.user_id, "notification.new", payload)
    def enqueue_push():
        try:
            send_employee_notification_push_async.delay(notification.id)
        except Exception:
            logger.exception("Could not queue employee attendance notification push for notification_id=%s.", notification.id)

    transaction.on_commit(enqueue_push)
    return notification


def apply_record_filters(queryset, params):
    if params.get("date"):
        queryset = queryset.filter(date=params["date"])
    if params.get("start_date"):
        queryset = queryset.filter(date__gte=params["start_date"])
    if params.get("end_date"):
        queryset = queryset.filter(date__lte=params["end_date"])
    if params.get("month"):
        try:
            year, month = [int(part) for part in params["month"].split("-", 1)]
            queryset = queryset.filter(date__year=year, date__month=month)
        except (TypeError, ValueError):
            pass
    if params.get("employee"):
        queryset = queryset.filter(employee_id=params["employee"])
    if params.get("department"):
        queryset = queryset.filter(employee__department__iexact=params["department"])
    if params.get("team"):
        queryset = queryset.filter(employee__team__iexact=params["team"])
    if params.get("status"):
        queryset = queryset.filter(attendance_status=params["status"])
    if params.get("mode"):
        queryset = queryset.filter(mode=params["mode"])
    if params.get("late") in {"true", "false"}:
        queryset = queryset.filter(is_late=params["late"] == "true")
    return queryset


def export_date_range(params):
    today = timezone.localdate()
    start_date = None
    end_date = None
    month_value = params.get("month")
    if month_value:
        try:
            year, month = [int(part) for part in month_value.split("-", 1)]
            start_date = date(year, month, 1)
            end_date = date(year, month, monthrange(year, month)[1])
        except (TypeError, ValueError):
            start_date = None
            end_date = None
    start_date = parse_date(params.get("start_date") or "") or start_date
    end_date = parse_date(params.get("end_date") or "") or end_date
    if not start_date and not end_date:
        start_date = today.replace(day=1)
        end_date = today
    elif start_date and not end_date:
        end_date = start_date
    elif end_date and not start_date:
        start_date = end_date.replace(day=1)
    if end_date < start_date:
        start_date, end_date = end_date, start_date
    if end_date > today:
        end_date = today
    return start_date, end_date


def export_employee_queryset(request):
    employees = admin_employees(request).select_related("user").filter(user__is_active=True)
    params = request.query_params
    if params.get("employee"):
        employees = employees.filter(id=params["employee"])
    if params.get("department"):
        employees = employees.filter(department__iexact=params["department"])
    if params.get("team"):
        employees = employees.filter(team__iexact=params["team"])
    return employees.order_by("c_code", "user__full_name")


def daywise_attendance_status(work_date, record, leave_request, holidays):
    if leave_request:
        return "LOP" if is_lop_leave_request(leave_request) else "Leave"
    if record:
        return ATTENDANCE_EXPORT_STATUS_LABELS.get(record.attendance_status, record.attendance_status)
    if work_date in holidays:
        return "Holiday"
    if work_date.weekday() >= 5:
        return "Week Off"
    return "Absent"


def attendance_export_data(request, records):
    start_date, end_date = export_date_range(request.query_params)
    employees = list(export_employee_queryset(request))
    employee_ids = [employee.id for employee in employees]
    date_count = (end_date - start_date).days + 1
    dates = [start_date + timedelta(days=offset) for offset in range(date_count)]
    week_off_dates = {value for value in dates if value.weekday() >= 5}
    holidays = set(Holiday.objects.filter(
        organization=request.user.organization,
        date__gte=start_date,
        date__lte=end_date,
    ).values_list("date", flat=True))
    working_dates = [value for value in dates if value not in week_off_dates and value not in holidays]
    period_records = AttendanceRecord.objects.select_related("employee").filter(
        employee_id__in=employee_ids,
        date__gte=start_date,
        date__lte=end_date,
    )
    records_by_employee = {}
    for record in period_records:
        records_by_employee.setdefault(record.employee_id, {})[record.date] = record
    approved_leave_requests = LeaveRequest.objects.select_related("employee").filter(
        employee_id__in=employee_ids,
        request_type=LeaveRequest.RequestType.LEAVE,
        status=LeaveRequest.Status.APPROVED,
        start_date__lte=end_date,
        end_date__gte=start_date,
    )
    leave_requests_by_employee = {}
    leave_counts_by_employee = {
        employee_id: {"leave_days": 0, "lop_days": 0}
        for employee_id in employee_ids
    }
    for leave_request in approved_leave_requests:
        days = leave_days_in_range(leave_request, start_date, end_date)
        if is_lop_leave_request(leave_request):
            leave_counts_by_employee[leave_request.employee_id]["lop_days"] += days
        else:
            leave_counts_by_employee[leave_request.employee_id]["leave_days"] += days
        employee_leave_dates = leave_requests_by_employee.setdefault(leave_request.employee_id, {})
        overlap_start = max(leave_request.start_date, start_date)
        overlap_end = min(leave_request.end_date, end_date)
        for offset in range((overlap_end - overlap_start).days + 1):
            leave_date = overlap_start + timedelta(days=offset)
            employee_leave_dates.setdefault(leave_date, leave_request)

    present_statuses = {
        AttendanceRecord.Status.PRESENT,
        AttendanceRecord.Status.LATE,
        AttendanceRecord.Status.CHECKED_IN,
    }
    summary_headers = [
        "C-Code", "Employee", "Team", "Department", "Period Start", "Period End",
        "Total Days", "Total Working Days", "No. of Week Offs", "No. of Holidays",
        "No. of Leaves", "No. of LOP", "Present Days", "Absent Days", "Late Days",
        "Half Days", "Recorded Work Minutes",
    ] + [value.strftime("%d-%m-%Y") for value in dates]
    summary_values = []
    for employee in employees:
        employee_records = records_by_employee.get(employee.id, {})
        employee_leave_requests = leave_requests_by_employee.get(employee.id, {})
        leave_counts = leave_counts_by_employee.get(employee.id, {"leave_days": 0, "lop_days": 0})
        present_days = 0
        half_days = 0
        late_days = 0
        work_minutes = 0
        for work_date in working_dates:
            record = employee_records.get(work_date)
            if not record:
                continue
            if record.attendance_status in present_statuses:
                present_days += 1
            if record.attendance_status == AttendanceRecord.Status.HALF_DAY:
                half_days += 1
            if record.attendance_status == AttendanceRecord.Status.LATE or record.is_late:
                late_days += 1
            work_minutes += record.net_work_minutes or 0
        absent_days = max(len(working_dates) - present_days - half_days - leave_counts["leave_days"] - leave_counts["lop_days"], 0)
        summary_values.append([
            employee.c_code,
            employee.user.full_name,
            employee.team,
            employee.department,
            start_date,
            end_date,
            len(dates),
            len(working_dates),
            len(week_off_dates),
            len(holidays),
            leave_counts["leave_days"],
            leave_counts["lop_days"],
            present_days,
            absent_days,
            late_days,
            half_days,
            work_minutes,
        ] + [
            daywise_attendance_status(
                value,
                employee_records.get(value),
                employee_leave_requests.get(value),
                holidays,
            )
            for value in dates
        ])

    detail_headers = ["Date", "C-Code", "Employee", "Team", "Department", "Mode", "Status", "Check In", "Check Out", "Working Minutes", "Late Minutes", "Office"]
    detail_values = [[
        row.date, row.employee.c_code, row.employee.user.full_name, row.employee.team, row.employee.department, row.mode,
        row.attendance_status, timezone.localtime(row.check_in_at).isoformat() if row.check_in_at else "",
        timezone.localtime(row.check_out_at).isoformat() if row.check_out_at else "", row.net_work_minutes,
        row.late_minutes, row.office.name if row.office else "",
    ] for row in records]
    return summary_headers, summary_values, detail_headers, detail_values, start_date, end_date


def rejected_event(employee, request, serializer, message):
    values = serializer.validated_data
    client = client_metadata(request)
    AttendanceEvent.objects.create(
        employee=employee,
        event_type=AttendanceEvent.EventType.GPS_REJECTED if "GPS" in message or "office" in message or "Location" in message else AttendanceEvent.EventType.ATTENDANCE_REJECTED,
        occurred_at=timezone.now(),
        latitude=values.get("latitude"), longitude=values.get("longitude"), accuracy_meters=values.get("accuracy"),
        ip_address=client["ip_address"], metadata={"reason": message, "user_agent": client["user_agent"]},
    )


class EmployeeAttendanceTodayView(APIView):
    permission_classes = [IsEmployeeUserRole]
    required_employee_screen = "attendance"

    def get(self, request):
        employee = request.user.employee_profile
        record = AttendanceRecord.objects.select_related("policy", "office", "employee__user").filter(employee=employee, date=timezone.localdate()).first()
        try:
            policy = resolve_policy(employee)
            policy_data = AttendancePolicySerializer(policy).data
            policy_error = ""
        except AttendanceError as exc:
            policy_data = None
            policy_error = str(exc)
        return api_response(
            True,
            "Today's attendance fetched.",
            {
                "record": AttendanceRecordSerializer(record).data if record else None,
                "policy": policy_data,
                "policy_error": policy_error,
                "server_time": timezone.now(),
            },
        )


class EmployeeCheckInView(APIView):
    permission_classes = [IsEmployeeUserRole]
    required_employee_screen = "attendance"

    def post(self, request):
        serializer = AttendanceCoordinatesSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            record = check_in(request.user.employee_profile, serializer.validated_data, request)
        except AttendanceError as exc:
            rejected_event(request.user.employee_profile, request, serializer, str(exc))
            return api_response(False, str(exc), None, 400)
        return api_response(True, "Checked in successfully.", AttendanceRecordSerializer(record).data, 201)


class EmployeeCheckOutView(APIView):
    permission_classes = [IsEmployeeUserRole]
    required_employee_screen = "attendance"

    def post(self, request):
        serializer = AttendanceCoordinatesSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            record = check_out(request.user.employee_profile, serializer.validated_data, request)
        except AttendanceError as exc:
            rejected_event(request.user.employee_profile, request, serializer, str(exc))
            return api_response(False, str(exc), None, 400)
        return api_response(True, "Checked out successfully.", AttendanceRecordSerializer(record).data)


class EmployeeAttendanceHistoryView(APIView):
    permission_classes = [IsEmployeeUserRole]
    required_employee_screen = "attendance"

    def get(self, request):
        queryset = apply_record_filters(
            AttendanceRecord.objects.select_related("employee__user", "policy", "office").filter(employee=request.user.employee_profile),
            request.query_params,
        )
        return manual_paginated_api_response(request, queryset, AttendanceRecordSerializer, "Attendance history fetched.")


class EmployeeAttendanceCalendarView(APIView):
    permission_classes = [IsEmployeeUserRole]
    required_employee_screen = "attendance"

    def get(self, request):
        today = timezone.localdate()
        year = int(request.query_params.get("year") or today.year)
        month = int(request.query_params.get("month") or today.month)
        records = AttendanceRecord.objects.filter(employee=request.user.employee_profile, date__year=year, date__month=month).order_by("date")
        return api_response(True, "Attendance calendar fetched.", AttendanceRecordSerializer(records, many=True).data)


class EmployeeRegularizationListCreateView(ListCreateAPIView):
    permission_classes = [IsEmployeeUserRole]
    serializer_class = AttendanceRegularizationSerializer
    required_employee_screen = "attendance"

    def get_queryset(self):
        return AttendanceRegularization.objects.select_related("employee__user", "reviewed_by").filter(employee=self.request.user.employee_profile)

    def list(self, request, *args, **kwargs):
        return paginated_api_response(self, self.get_queryset(), "Regularization requests fetched.")

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        date = serializer.validated_data["date"]
        employee = request.user.employee_profile
        if AttendanceRegularization.objects.filter(
            employee=employee,
            date=date,
            status=AttendanceRegularization.Status.PENDING,
        ).exists():
            return api_response(False, "A correction request for this date is already pending.", None, 400)
        attendance = AttendanceRecord.objects.filter(employee=employee, date=date).first()
        regularization = serializer.save(employee=employee, attendance=attendance)
        for admin in admin_recipients_for_employee(employee, "attendance").only("id", "email", "full_name", "role"):
            create_admin_notification(
                admin,
                title=f"Attendance correction requested: {request.user.full_name}",
                message=f"{request.user.full_name} requested an attendance correction for {date}.",
                notification_type=AdminNotification.NotificationType.ATTENDANCE_CORRECTION,
            )
        return api_response(True, "Regularization submitted.", self.get_serializer(regularization).data, 201)


class AdminAttendanceDashboardView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "attendance"

    def get(self, request):
        date = parse_date(request.query_params.get("date") or "") or timezone.localdate()
        employees = admin_employees(request).filter(user__is_active=True)
        employee_count = employees.count()
        records = AttendanceRecord.objects.filter(employee__in=employees, date=date)
        pending_regularizations = AttendanceRegularization.objects.filter(
            employee__in=employees,
            status=AttendanceRegularization.Status.PENDING,
        ).count()
        on_leave = LeaveRequest.objects.filter(employee__in=employees, status=LeaveRequest.Status.APPROVED, request_type=LeaveRequest.RequestType.LEAVE, start_date__lte=date, end_date__gte=date).values("employee_id").distinct().count()
        checked_in = records.filter(check_out_at__isnull=True).count()
        checked_out = records.filter(check_out_at__isnull=False).count()
        data = {
            "date": date,
            "total_employees": employee_count,
            "present_today": records.filter(attendance_status__in=[AttendanceRecord.Status.PRESENT, AttendanceRecord.Status.LATE, AttendanceRecord.Status.CHECKED_IN]).count(),
            "absent_today": max(employee_count - records.count() - on_leave, 0),
            "late_today": records.filter(is_late=True).count(),
            "wfh_today": records.filter(mode=AttendanceRecord.Mode.WORK_FROM_HOME).count(),
            "on_leave": on_leave,
            "checked_in": checked_in,
            "checked_out": checked_out,
            "still_working": checked_in,
            "average_work_minutes": round(records.filter(check_out_at__isnull=False).aggregate(value=Avg("net_work_minutes"))["value"] or 0),
            "attendance_percentage": round((records.count() / employee_count) * 100, 1) if employee_count else 0,
            "pending_corrections": pending_regularizations,
            "late_employees": AttendanceRecordSerializer(records.filter(is_late=True).select_related("employee__user", "policy", "office")[:10], many=True).data,
        }
        return api_response(True, "Attendance dashboard fetched.", data)


class AdminAttendanceLookupView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "attendance"

    def get(self, request):
        employees = admin_employees(request).select_related("user").filter(user__is_active=True).order_by("user__full_name", "c_code")
        teams = Team.objects.select_related("project", "lead__user").filter(project__created_by__organization=request.user.organization).order_by("name")
        teams = filter_queryset_by_team(teams, request.user, employee_field="lead")
        team_options = [
            {
                "id": team.id,
                "name": team.name,
                "project": team.project_id,
                "project_name": team.project.name,
                "team_type": team.team_type,
                "lead": team.lead_id,
                "lead_name": team.lead.user.full_name if team.lead_id else "",
            }
            for team in teams
        ]
        return api_response(
            True,
            "Attendance lookups fetched.",
            {
                "employees": EmployeeListSerializer(employees, many=True).data,
                "teams": team_options,
            },
        )


class AdminAttendanceRecordListView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "attendance"

    def get(self, request):
        queryset = apply_record_filters(attendance_queryset_for_admin(request), request.query_params)
        return manual_paginated_api_response(request, queryset, AttendanceRecordSerializer, "Attendance records fetched.")


class AdminAttendanceRecordDetailView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "attendance"

    def get_object(self, request, pk):
        return get_object_or_404(attendance_queryset_for_admin(request), pk=pk)

    def patch(self, request, pk):
        record = self.get_object(request, pk)
        serializer = AttendanceAdminUpdateSerializer(record, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        reason = serializer.validated_data.pop("reason")
        old_value = AttendanceRecordSerializer(record).data
        record = serializer.save()
        recalculate_attendance(record)
        record.save(update_fields=[
            "policy", "gross_work_minutes", "net_work_minutes", "attendance_status", "is_late", "late_minutes", "updated_at",
        ])
        new_value = AttendanceRecordSerializer(record).data
        audit_log(request.user.organization, request.user, AttendanceAuditLog.Action.EDITED, record, old_value, new_value, reason)
        return api_response(True, "Attendance updated.", new_value)

    def delete(self, request, pk):
        record = self.get_object(request, pk)
        reason = str(request.data.get("reason", "")).strip()
        if len(reason) < 3:
            return api_response(False, "A deletion reason is required.", None, 400)
        old_value = AttendanceRecordSerializer(record).data
        audit_log(request.user.organization, request.user, AttendanceAuditLog.Action.DELETED, record, old_value, {}, reason)
        record.delete()
        return api_response(True, "Attendance deleted with audit log.", None)


class AdminAttendancePolicyListCreateView(ListCreateAPIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "attendance"
    serializer_class = AttendancePolicySerializer

    def get_queryset(self):
        return AttendancePolicy.objects.select_related("team__project__created_by", "employee__user").filter(organization=self.request.user.organization)

    def list(self, request, *args, **kwargs):
        return paginated_api_response(self, self.get_queryset(), "Attendance policies fetched.")

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        policy = serializer.save(organization=request.user.organization, created_by=request.user)
        audit_log(request.user.organization, request.user, AttendanceAuditLog.Action.POLICY_CHANGED, new_value=self.get_serializer(policy).data, reason="Policy created")
        return api_response(True, "Attendance policy created.", self.get_serializer(policy).data, 201)


class AdminAttendancePolicyDetailView(RetrieveUpdateDestroyAPIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "attendance"
    serializer_class = AttendancePolicySerializer

    def get_queryset(self):
        return AttendancePolicy.objects.select_related("team__project__created_by", "employee__user").filter(organization=self.request.user.organization)

    def update(self, request, *args, **kwargs):
        policy = self.get_object()
        old = self.get_serializer(policy).data
        serializer = self.get_serializer(policy, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        policy = serializer.save()
        audit_log(request.user.organization, request.user, AttendanceAuditLog.Action.POLICY_CHANGED, old_value=old, new_value=self.get_serializer(policy).data, reason=str(request.data.get("reason", "Policy updated")))
        return api_response(True, "Attendance policy updated.", self.get_serializer(policy).data)

    def destroy(self, request, *args, **kwargs):
        policy = self.get_object()
        old = self.get_serializer(policy).data
        audit_log(request.user.organization, request.user, AttendanceAuditLog.Action.POLICY_CHANGED, old_value=old, reason=str(request.data.get("reason", "Policy deleted")))
        policy.delete()
        return api_response(True, "Attendance policy deleted.", None)


class AdminOfficeLocationListCreateView(ListCreateAPIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "attendance"
    serializer_class = OfficeLocationSerializer

    def get_queryset(self):
        return OfficeLocation.objects.filter(organization=self.request.user.organization)

    def list(self, request, *args, **kwargs):
        return paginated_api_response(self, self.get_queryset(), "Office locations fetched.")

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        location = serializer.save(organization=request.user.organization, created_by=request.user)
        audit_log(request.user.organization, request.user, AttendanceAuditLog.Action.LOCATION_CHANGED, new_value=self.get_serializer(location).data, reason="Location created")
        return api_response(True, "Office location created.", self.get_serializer(location).data, 201)


class AdminOfficeLocationDetailView(RetrieveUpdateDestroyAPIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "attendance"
    serializer_class = OfficeLocationSerializer

    def get_queryset(self):
        return OfficeLocation.objects.filter(organization=self.request.user.organization)

    def update(self, request, *args, **kwargs):
        location = self.get_object()
        old = self.get_serializer(location).data
        serializer = self.get_serializer(location, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        location = serializer.save()
        audit_log(request.user.organization, request.user, AttendanceAuditLog.Action.LOCATION_CHANGED, old_value=old, new_value=self.get_serializer(location).data, reason=str(request.data.get("reason", "Location updated")))
        return api_response(True, "Office location updated.", self.get_serializer(location).data)

    def destroy(self, request, *args, **kwargs):
        location = self.get_object()
        audit_log(request.user.organization, request.user, AttendanceAuditLog.Action.LOCATION_CHANGED, old_value=self.get_serializer(location).data, reason=str(request.data.get("reason", "Location deleted")))
        location.delete()
        return api_response(True, "Office location deleted.", None)


class AdminRegularizationListView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "attendance"

    def get(self, request):
        queryset = AttendanceRegularization.objects.select_related("employee__user", "reviewed_by").filter(employee__in=admin_employees(request))
        if request.query_params.get("status"):
            queryset = queryset.filter(status=request.query_params["status"])
        return manual_paginated_api_response(request, queryset, AttendanceRegularizationSerializer, "Regularizations fetched.")


class AdminRegularizationDetailView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "attendance"

    @transaction.atomic
    def delete(self, request, pk):
        regularization = get_object_or_404(
            AttendanceRegularization.objects.select_related("employee__user", "attendance").filter(employee__in=admin_employees(request)),
            pk=pk,
        )
        metadata = {
            "regularization_id": regularization.id,
            "employee_id": regularization.employee_id,
            "date": str(regularization.date),
            "status": regularization.status,
        }
        audit_log(
            request.user.organization,
            request.user,
            AttendanceAuditLog.Action.DELETED,
            regularization.attendance,
            old_value=AttendanceRegularizationSerializer(regularization).data,
            reason=str(request.data.get("reason", "Regularization permanently deleted")),
            metadata=metadata,
        )
        regularization.delete()
        return api_response(True, "Regularization permanently deleted.", None)


class AdminRegularizationDecisionView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "attendance"

    @transaction.atomic
    def post(self, request, pk):
        regularization = get_object_or_404(
            AttendanceRegularization.objects.select_for_update(of=("self",))
            .select_related("employee__user", "attendance__employee__user", "attendance__policy", "attendance__office")
            .filter(employee__in=admin_employees(request)),
            pk=pk,
        )
        if regularization.status != AttendanceRegularization.Status.PENDING:
            return api_response(False, "This request has already been reviewed.", None, 400)
        serializer = RegularizationDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        status = serializer.validated_data["status"]
        regularization.status = status
        regularization.reviewed_by = request.user
        regularization.reviewed_at = timezone.now()
        regularization.decision_note = serializer.validated_data.get("decision_note", "")
        regularization.save(update_fields=["status", "reviewed_by", "reviewed_at", "decision_note", "updated_at"])
        if status == AttendanceRegularization.Status.APPROVED:
            attendance = regularization.attendance
            if not attendance:
                if not regularization.requested_check_in:
                    return api_response(False, "Requested check-in is required when creating a missing attendance record.", None, 400)
                policy = resolve_policy(regularization.employee)
                attendance = AttendanceRecord.objects.create(
                    employee=regularization.employee, date=regularization.date, mode=AttendanceRecord.Mode.OFFICE,
                    attendance_status=AttendanceRecord.Status.INCOMPLETE, verification_method=AttendanceRecord.Method.ADMIN,
                    policy=policy, policy_snapshot=policy_snapshot(policy), check_in_at=regularization.requested_check_in,
                    check_out_at=regularization.requested_check_out, gps_overridden=True, override_reason=regularization.reason,
                )
                regularization.attendance = attendance
                regularization.save(update_fields=["attendance", "updated_at"])
            old = AttendanceRecordSerializer(attendance).data
            if regularization.requested_check_in:
                attendance.check_in_at = regularization.requested_check_in
            if regularization.requested_check_out:
                attendance.check_out_at = regularization.requested_check_out
            if attendance.check_out_at:
                minutes = max(int((attendance.check_out_at - attendance.check_in_at).total_seconds() // 60), 0)
                attendance.gross_work_minutes = minutes
                attendance.net_work_minutes = minutes
            recalculate_attendance(attendance)
            attendance.gps_overridden = True
            attendance.override_reason = regularization.reason
            attendance.save(update_fields=[
                "check_in_at", "check_out_at", "policy", "gross_work_minutes", "net_work_minutes",
                "attendance_status", "is_late", "late_minutes", "gps_overridden", "override_reason", "updated_at",
            ])
            audit_log(request.user.organization, request.user, AttendanceAuditLog.Action.CORRECTED, attendance, old, AttendanceRecordSerializer(attendance).data, regularization.reason, {"regularization_id": regularization.id})
            create_employee_notification(
                regularization.employee,
                title="Attendance correction approved",
                message=f"Your attendance correction for {regularization.date} was approved.",
                notification_type=Notification.NotificationType.GENERAL,
            )
        else:
            create_employee_notification(
                regularization.employee,
                title="Attendance correction rejected",
                message=f"Your attendance correction for {regularization.date} was rejected.",
                notification_type=Notification.NotificationType.GENERAL,
            )
        audit_log(request.user.organization, request.user, AttendanceAuditLog.Action.APPROVED if status == AttendanceRegularization.Status.APPROVED else AttendanceAuditLog.Action.REJECTED, regularization.attendance, reason=regularization.decision_note, metadata={"regularization_id": regularization.id})
        return api_response(True, "Regularization reviewed.", AttendanceRegularizationSerializer(regularization).data)


class AdminAttendanceEventListView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "attendance"

    def get(self, request):
        queryset = AttendanceEvent.objects.select_related("employee__user").filter(employee__in=admin_employees(request))
        return manual_paginated_api_response(request, queryset, AttendanceEventSerializer, "Attendance GPS events fetched.")


class AdminAttendanceAuditListView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "attendance"

    def get(self, request):
        queryset = AttendanceAuditLog.objects.select_related("actor", "attendance__employee").filter(organization=request.user.organization)
        queryset = filter_queryset_by_team(queryset, request.user, employee_field="attendance__employee")
        return manual_paginated_api_response(request, queryset, AttendanceAuditLogSerializer, "Attendance audit logs fetched.")


class AdminAttendanceExportView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "attendance"

    def get(self, request, file_type):
        queryset = apply_record_filters(attendance_queryset_for_admin(request), request.query_params)
        rows = list(queryset[:10000])
        summary_headers, summary_values, detail_headers, detail_values, start_date, end_date = attendance_export_data(request, rows)
        filename = f"attendance-{start_date}-to-{end_date}"
        if file_type == "csv":
            response = HttpResponse(content_type="text/csv")
            response["Content-Disposition"] = f'attachment; filename="{filename}.csv"'
            writer = csv.writer(response)
            writer.writerow(summary_headers)
            writer.writerows(summary_values)
            writer.writerow([])
            writer.writerow(["Attendance Details"])
            writer.writerow(detail_headers)
            writer.writerows(detail_values)
            return response
        if file_type == "xlsx":
            try:
                from openpyxl import Workbook
                from openpyxl.styles import Font
            except ImportError:
                return api_response(False, "Excel export dependency is unavailable.", None, 503)
            workbook = Workbook()
            summary_sheet = workbook.active
            summary_sheet.title = "Summary"
            summary_sheet.append(summary_headers)
            for cell in summary_sheet[1]:
                cell.font = Font(bold=True)
            for row in summary_values:
                summary_sheet.append(row)
            for column_cells in summary_sheet.columns:
                width = max(len(str(cell.value or "")) for cell in column_cells) + 2
                summary_sheet.column_dimensions[column_cells[0].column_letter].width = min(width, 28)

            detail_sheet = workbook.create_sheet("Details")
            detail_sheet.append(detail_headers)
            for cell in detail_sheet[1]:
                cell.font = Font(bold=True)
            for row in detail_values:
                detail_sheet.append(row)
            for column_cells in detail_sheet.columns:
                width = max(len(str(cell.value or "")) for cell in column_cells) + 2
                detail_sheet.column_dimensions[column_cells[0].column_letter].width = min(width, 32)
            stream = BytesIO()
            workbook.save(stream)
            response = HttpResponse(stream.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
            response["Content-Disposition"] = f'attachment; filename="{filename}.xlsx"'
            return response
        return api_response(False, "Unsupported export format.", None, 400)
