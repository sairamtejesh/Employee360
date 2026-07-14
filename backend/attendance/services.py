import math
from datetime import datetime, timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from accounts.models import User
from employees.models import EmployeeSessionLog
from holidays.models import Holiday
from leave_requests.models import LeaveRequest
from projects.models import AdminNotification, Notification

from .models import AttendanceAuditLog, AttendanceEvent, AttendancePolicy, AttendanceRecord, OfficeLocation


class AttendanceError(Exception):
    pass


def resolve_policy(employee):
    organization = employee.user.organization
    policies = AttendancePolicy.objects.filter(organization=organization, is_active=True)
    policy = policies.filter(employee=employee, assignment_scope=AttendancePolicy.AssignmentScope.EMPLOYEE).order_by("-priority", "-updated_at").first()
    if policy:
        return policy
    team_ids = employee.team_memberships.values_list("team_id", flat=True)
    policy = policies.filter(team_id__in=team_ids, assignment_scope=AttendancePolicy.AssignmentScope.TEAM).order_by("-priority", "-updated_at").first()
    if policy:
        return policy
    policy = policies.filter(department__iexact=employee.department, assignment_scope=AttendancePolicy.AssignmentScope.DEPARTMENT).order_by("-priority", "-updated_at").first()
    if policy:
        return policy
    policy = policies.filter(assignment_scope=AttendancePolicy.AssignmentScope.ORGANIZATION).order_by("-priority", "-updated_at").first()
    if not policy:
        raise AttendanceError("No active attendance policy is assigned to you. Contact HR.")
    return policy


def policy_snapshot(policy):
    return {
        "id": policy.id,
        "name": policy.name,
        "office_start_time": policy.office_start_time.isoformat(),
        "office_end_time": policy.office_end_time.isoformat(),
        "grace_minutes": policy.grace_minutes,
        "minimum_work_minutes": policy.minimum_work_minutes,
        "half_day_minutes": policy.half_day_minutes,
        "require_checkout": policy.require_checkout,
        "allowed_late_count_per_month": policy.allowed_late_count_per_month,
        "require_gps": policy.require_gps,
        "gps_accuracy_threshold_meters": policy.gps_accuracy_threshold_meters,
    }


def haversine_distance_meters(lat1, lon1, lat2, lon2):
    radius = 6371000
    p1, p2 = math.radians(float(lat1)), math.radians(float(lat2))
    delta_lat = math.radians(float(lat2) - float(lat1))
    delta_lon = math.radians(float(lon2) - float(lon1))
    value = math.sin(delta_lat / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(delta_lon / 2) ** 2
    return radius * 2 * math.atan2(math.sqrt(value), math.sqrt(1 - value))


def client_metadata(request):
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    ip_address = forwarded.split(",")[0].strip() if forwarded else request.META.get("REMOTE_ADDR")
    user_agent = request.META.get("HTTP_USER_AGENT", "")[:500]
    lowered = user_agent.lower()
    browser = "Edge" if "edg/" in lowered else "Chrome" if "chrome" in lowered else "Firefox" if "firefox" in lowered else "Safari" if "safari" in lowered else "Other"
    operating_system = "Windows" if "windows" in lowered else "Android" if "android" in lowered else "iOS" if "iphone" in lowered or "ipad" in lowered else "macOS" if "mac os" in lowered else "Linux" if "linux" in lowered else "Other"
    request_data = getattr(request, "data", None) or getattr(request, "POST", {})
    return {
        "ip_address": ip_address or None,
        "browser": browser,
        "operating_system": operating_system,
        "session_id": str(request_data.get("session_id", ""))[:255],
        "user_agent": user_agent,
    }


def _coordinates(data, policy):
    latitude = data.get("latitude")
    longitude = data.get("longitude")
    accuracy = data.get("accuracy")
    if policy.require_gps and (latitude is None or longitude is None or accuracy is None):
        raise AttendanceError("Location permission is required for attendance.")
    if accuracy is not None and float(accuracy) > policy.gps_accuracy_threshold_meters:
        raise AttendanceError(f"GPS accuracy must be within {policy.gps_accuracy_threshold_meters} meters. Move to an open area and retry.")
    return latitude, longitude, accuracy


def _office_for_coordinates(employee, policy, latitude, longitude):
    if latitude is None or longitude is None:
        return None, None
    locations = OfficeLocation.objects.filter(organization=employee.user.organization, is_active=True)
    if not locations.exists():
        raise AttendanceError("No active office location is configured. Contact HR.")
    candidates = []
    for office in locations:
        distance = haversine_distance_meters(latitude, longitude, office.latitude, office.longitude)
        allowed_radius = office.allowed_radius_meters or policy.office_radius_meters
        candidates.append((distance, allowed_radius, office))
    distance, radius, office = min(candidates, key=lambda item: item[0])
    if distance > radius:
        raise AttendanceError(
            f"You are not within the allowed office radius. Move within {int(radius)} meters of {office.name} and try again."
        )
    return office, round(distance, 2)


def _attendance_mode(employee, policy, date):
    requests = LeaveRequest.objects.filter(
        employee=employee,
        status=LeaveRequest.Status.APPROVED,
        start_date__lte=date,
        end_date__gte=date,
    ).order_by("-request_type", "-created_at")
    leave = requests.filter(request_type=LeaveRequest.RequestType.LEAVE).first()
    if leave:
        raise AttendanceError("Attendance cannot be marked while you are on approved leave.")
    wfh = requests.filter(request_type=LeaveRequest.RequestType.WORK_FROM_HOME).first()
    if not wfh and policy.allow_wfh_before_start_date:
        wfh = LeaveRequest.objects.filter(
            employee=employee,
            status=LeaveRequest.Status.APPROVED,
            request_type=LeaveRequest.RequestType.WORK_FROM_HOME,
            start_date__gt=date,
        ).order_by("start_date").first()
    if not wfh and policy.allow_wfh_after_end_date:
        wfh = LeaveRequest.objects.filter(
            employee=employee,
            status=LeaveRequest.Status.APPROVED,
            request_type=LeaveRequest.RequestType.WORK_FROM_HOME,
            end_date__lt=date,
        ).order_by("-end_date").first()
    if wfh:
        if date.weekday() >= 5 and not policy.allow_weekend_wfh:
            raise AttendanceError("Weekend WFH attendance is not allowed by your policy.")
        if Holiday.objects.filter(organization=employee.user.organization, date=date).exists() and not policy.allow_holiday_wfh:
            raise AttendanceError("Holiday WFH attendance is not allowed by your policy.")
        return AttendanceRecord.Mode.WORK_FROM_HOME, wfh
    return AttendanceRecord.Mode.OFFICE, None


def _late_details(policy, moment):
    local_moment = timezone.localtime(moment)
    threshold = timezone.make_aware(datetime.combine(local_moment.date(), policy.office_start_time)) + timedelta(minutes=policy.grace_minutes)
    late_minutes = max(int((local_moment - threshold).total_seconds() // 60), 0)
    return late_minutes > 0, late_minutes


def recalculate_attendance(record):
    policy = record.policy or resolve_policy(record.employee)
    is_late, late_minutes = _late_details(policy, record.check_in_at)
    record.policy = policy
    record.is_late = is_late
    record.late_minutes = late_minutes
    if record.check_out_at:
        gross_minutes = max(int((record.check_out_at - record.check_in_at).total_seconds() // 60), 0)
        record.gross_work_minutes = gross_minutes
        record.net_work_minutes = gross_minutes
        if gross_minutes >= policy.minimum_work_minutes:
            record.attendance_status = AttendanceRecord.Status.LATE if is_late else AttendanceRecord.Status.PRESENT
        elif gross_minutes >= policy.half_day_minutes:
            record.attendance_status = AttendanceRecord.Status.HALF_DAY
        else:
            record.attendance_status = AttendanceRecord.Status.ABSENT
    else:
        record.attendance_status = AttendanceRecord.Status.CHECKED_IN
    return record


def _latest_login(employee, date):
    return EmployeeSessionLog.objects.filter(employee=employee, login_at__date=date).order_by("login_at").values_list("login_at", flat=True).first()


def _notify_employee(record, title, message):
    Notification.objects.create(employee=record.employee, title=title, message=message, notification_type=Notification.NotificationType.GENERAL)


def _notify_late_limit(record, policy):
    month_start = record.date.replace(day=1)
    late_count = AttendanceRecord.objects.filter(employee=record.employee, date__gte=month_start, date__lte=record.date, is_late=True).count()
    if late_count <= policy.allowed_late_count_per_month:
        return
    admins = User.objects.filter(organization=record.employee.user.organization, is_active=True, role__in=[User.Role.ORG_ADMIN, User.Role.ADMIN, User.Role.SUB_ADMIN])
    for admin in admins:
        AdminNotification.objects.create(
            user=admin,
            title=f"Late limit exceeded: {record.employee.user.full_name}",
            message=f"{record.employee.user.full_name} has {late_count} late arrivals this month (allowed: {policy.allowed_late_count_per_month}).",
            notification_type=AdminNotification.NotificationType.GENERAL,
        )


@transaction.atomic
def check_in(employee, data, request):
    if not employee.user.is_active:
        raise AttendanceError("Inactive employees cannot mark attendance.")
    now = timezone.now()
    date = timezone.localdate(now)
    if AttendanceRecord.objects.select_for_update().filter(employee=employee, date=date).exists():
        raise AttendanceError("You have already checked in today.")
    policy = resolve_policy(employee)
    latitude, longitude, accuracy = _coordinates(data, policy)
    mode, wfh_request = _attendance_mode(employee, policy, date)
    office = distance = None
    if mode == AttendanceRecord.Mode.OFFICE:
        office, distance = _office_for_coordinates(employee, policy, latitude, longitude)
    is_late, late_minutes = _late_details(policy, now)
    client = client_metadata(request)
    record = AttendanceRecord.objects.create(
        employee=employee,
        date=date,
        mode=mode,
        attendance_status=AttendanceRecord.Status.CHECKED_IN,
        policy=policy,
        policy_snapshot=policy_snapshot(policy),
        office=office,
        approved_wfh_request=wfh_request,
        check_in_at=now,
        login_time=_latest_login(employee, date),
        check_in_latitude=latitude,
        check_in_longitude=longitude,
        check_in_accuracy_meters=accuracy,
        check_in_distance_meters=distance,
        is_late=is_late,
        late_minutes=late_minutes,
        ip_address=client["ip_address"],
        browser=client["browser"],
        operating_system=client["operating_system"],
        session_id=client["session_id"],
    )
    AttendanceEvent.objects.create(
        attendance=record, employee=employee, event_type=AttendanceEvent.EventType.CHECK_IN,
        occurred_at=now, latitude=latitude, longitude=longitude, accuracy_meters=accuracy,
        distance_meters=distance, ip_address=client["ip_address"], metadata={"user_agent": client["user_agent"], "mode": mode},
    )
    _notify_employee(record, "Attendance check-in successful", f"Checked in at {timezone.localtime(now).strftime('%I:%M %p')} ({record.get_mode_display()}).")
    if is_late:
        _notify_employee(record, "Late arrival recorded", f"You checked in {late_minutes} minutes after the grace period.")
        _notify_late_limit(record, policy)
    return record


@transaction.atomic
def check_out(employee, data, request):
    now = timezone.now()
    date = timezone.localdate(now)
    record = (
        AttendanceRecord.objects.select_for_update(of=("self",))
        .select_related("policy", "office")
        .filter(employee=employee, date=date)
        .first()
    )
    if not record:
        raise AttendanceError("Check in before checking out.")
    if record.check_out_at:
        raise AttendanceError("You have already checked out today.")
    policy = record.policy or resolve_policy(employee)
    latitude, longitude, accuracy = _coordinates(data, policy)
    distance = None
    if record.mode == AttendanceRecord.Mode.OFFICE:
        office, distance = _office_for_coordinates(employee, policy, latitude, longitude)
        if record.office_id and office.id != record.office_id and not policy.allow_multiple_office_locations:
            raise AttendanceError("Check out from the same office used for check-in.")
    gross_minutes = max(int((now - record.check_in_at).total_seconds() // 60), 0)
    client = client_metadata(request)
    record.check_out_at = now
    record.check_out_latitude = latitude
    record.check_out_longitude = longitude
    record.check_out_accuracy_meters = accuracy
    record.check_out_distance_meters = distance
    record.gross_work_minutes = gross_minutes
    record.net_work_minutes = gross_minutes
    recalculate_attendance(record)
    record.save(update_fields=[
        "check_out_at", "check_out_latitude", "check_out_longitude", "check_out_accuracy_meters",
        "check_out_distance_meters", "gross_work_minutes", "net_work_minutes", "attendance_status", "is_late",
        "late_minutes", "policy", "updated_at",
    ])
    AttendanceEvent.objects.create(
        attendance=record, employee=employee, event_type=AttendanceEvent.EventType.CHECK_OUT,
        occurred_at=now, latitude=latitude, longitude=longitude, accuracy_meters=accuracy,
        distance_meters=distance, ip_address=client["ip_address"], metadata={"user_agent": client["user_agent"], "status": record.attendance_status},
    )
    _notify_employee(record, "Attendance check-out successful", f"Checked out with {gross_minutes // 60}h {gross_minutes % 60}m worked.")
    return record


def audit_log(organization, actor, action, attendance=None, old_value=None, new_value=None, reason="", metadata=None):
    return AttendanceAuditLog.objects.create(
        organization=organization, actor=actor, action=action, attendance=attendance,
        old_value=old_value or {}, new_value=new_value or {}, reason=reason, metadata=metadata or {},
    )
