import calendar
import json

from django.db.models import Count, Q
from django.utils import timezone

from assets.models import AssetAssignment
from attendance.models import AttendanceRecord, AttendanceRegularization
from cafeteria.models import CafeteriaBooking, get_cafeteria_settings
from employees.models import Policy
from holidays.models import Holiday
from leave_requests.models import LeaveRequest
from leave_requests.services import leave_balance_for_employee
from payslips.models import Payslip
from projects.models import Notification, TeamMember
from tasks.models import Task
from work_updates.models import DailyWorkUpdate

from .utils import compact


OPEN_TASK_STATUSES = ["PENDING", "IN_PROGRESS", "PUSHED_TO_TESTING", "REOPENED", "PRODUCTION_REQUESTED", "PRODUCTION", "BLOCKED"]
CLOSED_TASK_STATUSES = ["TESTING_VERIFIED", "COMPLETED", "CANCELLED"]
PRIORITY_ORDER = {"URGENT": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}

EMPLOYEE360_KNOWLEDGE = {
    "dashboard": "Dashboard gives a quick snapshot of employee work, attendance, notifications, and shortcuts.",
    "copilot": "Employee Copilot is read-only. It can explain, summarize, draft text, and guide the employee, but it cannot update or delete records.",
    "projects": "Projects show the employee's assigned project/team memberships and related work.",
    "tasks": "Tasks are assigned work items with priority, status, due date, project, tester, comments, and updates.",
    "work_updates": "Work Updates are daily status notes employees submit for completed work, blockers, and progress.",
    "attendance": "Attendance tracks check-in, check-out, mode, late minutes, worked minutes, and regularization requests.",
    "leave_wfh": "Leave & WFH includes leave requests, work-from-home requests, approval status, paid days, LOP days, and balance.",
    "payslips": "Payslips show salary slips released to the logged-in employee. Copilot must never reveal another employee's salary.",
    "assets": "My Assets shows company assets assigned to the logged-in employee, return status, and acknowledgement status.",
    "holidays": "Holiday Calendar shows company holidays. If holiday data is not retrieved, direct the employee to the Holiday Calendar.",
    "policies": "Policies are company documents published by admins and visible to employees.",
    "cafeteria": "Cafeteria shows lunch booking settings, slots, bookings, and booking history for the employee.",
    "notifications": "Notifications include unread and recent task, leave, project, payslip, asset, and general alerts.",
    "profile": "Profile contains the logged-in employee's identity, contact, department, designation, and profile photo.",
}


def wants(query, *terms):
    text = (query or "").lower()
    return any(term in text for term in terms)


def include_all(query):
    text = (query or "").strip().lower()
    return not text or any(term in text for term in ["who i am", "who am i", "overview", "everything", "summary", "dashboard", "employee360", "help"])


def serialize_task(task):
    return {
        "id": task.id,
        "title": task.title,
        "project": task.project.name if task.project else "",
        "team": task.team.name if task.team else "",
        "type": task.task_type,
        "label": task.task_label,
        "bucket": task.task_bucket,
        "priority": task.priority,
        "status": task.status,
        "due_date": task.due_date.isoformat() if task.due_date else "",
        "assigned_by": task.assigned_by.full_name or task.assigned_by.email if task.assigned_by_id else "",
        "tester": task.tester.user.full_name if task.tester_id and task.tester.user_id else "",
        "description": compact(task.description, 500),
        "updated_at": task.updated_at.isoformat() if task.updated_at else "",
    }


def task_context(employee):
    today = timezone.localdate()
    tasks = Task.objects.filter(Q(employee=employee) | Q(tester=employee)).select_related("project", "team", "assigned_by", "tester__user").order_by("due_date", "-updated_at")
    open_tasks = list(tasks.filter(status__in=OPEN_TASK_STATUSES)[:18])
    overdue_tasks = list(tasks.filter(status__in=OPEN_TASK_STATUSES, due_date__lt=today)[:10])
    urgent_tasks = sorted(open_tasks, key=lambda task: (PRIORITY_ORDER.get(task.priority, 9), task.due_date or today))[:8]
    return {
        "summary_by_status": list(tasks.values("status").annotate(count=Count("id")).order_by("status")),
        "open_count": tasks.filter(status__in=OPEN_TASK_STATUSES).count(),
        "completed_count": tasks.filter(status__in=CLOSED_TASK_STATUSES).count(),
        "overdue_count": tasks.filter(status__in=OPEN_TASK_STATUSES, due_date__lt=today).count(),
        "urgent_or_high_priority": [serialize_task(task) for task in urgent_tasks],
        "open": [serialize_task(task) for task in open_tasks],
        "overdue": [serialize_task(task) for task in overdue_tasks],
    }


def attendance_context(employee):
    today = timezone.localdate()
    month_start = today.replace(day=1)
    records = AttendanceRecord.objects.filter(employee=employee, date__gte=month_start, date__lte=today).select_related("policy", "office").order_by("-date")[:12]
    today_record = next((record for record in records if record.date == today), None)
    regularizations = AttendanceRegularization.objects.filter(employee=employee).order_by("-created_at")[:5]
    return {
        "today": {
            "status": getattr(today_record, "attendance_status", "NOT_RECORDED") if today_record else "NOT_RECORDED",
            "mode": getattr(today_record, "mode", "") if today_record else "",
            "check_in_at": today_record.check_in_at.isoformat() if today_record and today_record.check_in_at else "",
            "check_out_at": today_record.check_out_at.isoformat() if today_record and today_record.check_out_at else "",
            "net_work_minutes": getattr(today_record, "net_work_minutes", 0) if today_record else 0,
            "is_late": bool(getattr(today_record, "is_late", False)) if today_record else False,
            "late_minutes": getattr(today_record, "late_minutes", 0) if today_record else 0,
        },
        "recent_records": [
            {
                "date": record.date.isoformat(),
                "status": record.attendance_status,
                "mode": record.mode,
                "check_in_at": record.check_in_at.isoformat() if record.check_in_at else "",
                "check_out_at": record.check_out_at.isoformat() if record.check_out_at else "",
                "net_work_minutes": record.net_work_minutes,
                "late_minutes": record.late_minutes,
            }
            for record in records
        ],
        "regularization_requests": [
            {
                "date": item.date.isoformat(),
                "status": item.status,
                "reason": compact(item.reason, 220),
                "decision_note": compact(item.decision_note, 220),
            }
            for item in regularizations
        ],
    }


def leave_context(employee):
    today = timezone.localdate()
    requests = LeaveRequest.objects.filter(employee=employee).order_by("-start_date", "-created_at")[:10]
    try:
        balance = leave_balance_for_employee(employee, today.year)
    except Exception:
        balance = {}
    return {
        "balance": balance,
        "recent_requests": [
            {
                "type": item.request_type,
                "category": item.leave_category,
                "start_date": item.start_date.isoformat(),
                "end_date": item.end_date.isoformat(),
                "total_days": item.total_days,
                "status": item.status,
                "paid_leave_days": str(item.paid_leave_days),
                "lop_days": str(item.lop_days),
                "reason": compact(item.reason, 220),
                "decision_note": compact(item.decision_note, 220),
            }
            for item in requests
        ],
    }


def projects_context(employee):
    memberships = TeamMember.objects.filter(employee=employee).select_related("team__project", "team__lead__user")[:18]
    return [
        {
            "project": item.team.project.name,
            "project_code": item.team.project.code,
            "project_status": item.team.project.status,
            "project_priority": item.team.project.priority,
            "team": item.team.name,
            "team_type": item.team.team_type,
            "role": item.role_type,
            "allocation_percentage": item.allocation_percentage,
            "lead": item.team.lead.user.full_name if item.team.lead_id and item.team.lead.user_id else "",
        }
        for item in memberships
    ]


def work_updates_context(employee):
    updates = DailyWorkUpdate.objects.filter(employee=employee).select_related("task").order_by("-work_date", "-created_at")[:10]
    return [
        {
            "date": item.work_date.isoformat(),
            "title": item.title,
            "status": item.status,
            "task": item.task.title if item.task_id else "",
            "summary": compact(item.description, 420),
        }
        for item in updates
    ]


def policies_context(employee, query):
    policies = Policy.objects.filter(organization=employee.user.organization, is_active=True)
    if query:
        policies = policies.filter(Q(title__icontains=query) | Q(summary__icontains=query) | Q(content__icontains=query) | Q(category__icontains=query)) or policies
    return [
        {
            "title": policy.title,
            "category": policy.get_category_display(),
            "published_on": policy.published_on.isoformat() if policy.published_on else "",
            "summary": compact(policy.summary or policy.content, 700),
        }
        for policy in policies.order_by("-published_on", "-updated_at")[:10]
    ]


def notifications_context(employee):
    notifications = Notification.objects.filter(employee=employee).select_related("task", "project", "leave_request").order_by("-created_at")[:15]
    return [
        {
            "title": item.title,
            "message": compact(item.message, 280),
            "type": item.notification_type,
            "is_read": item.is_read,
            "task": item.task.title if item.task_id else "",
            "project": item.project.name if item.project_id else "",
            "created_at": item.created_at.isoformat(),
        }
        for item in notifications
    ]


def payslip_context(employee):
    payslips = Payslip.objects.filter(employee=employee, is_sent=True).order_by("-year", "-month")[:6]
    return [
        {
            "period": f"{calendar.month_name[item.month]} {item.year}",
            "generated_at": item.generated_at.isoformat() if item.generated_at else "",
            "sent_at": item.sent_at.isoformat() if item.sent_at else "",
            "working_days": item.working_days,
            "days_present": str(item.days_present),
            "download_available": True,
        }
        for item in payslips
    ]


def assets_context(employee):
    assignments = AssetAssignment.objects.filter(employee=employee).select_related("asset", "asset__category").order_by("-assigned_date", "-created_at")[:10]
    return [
        {
            "asset_name": item.asset.asset_name,
            "asset_code": item.asset.asset_code,
            "category": item.asset.category.name if item.asset.category_id else "",
            "brand": item.asset.brand,
            "model": item.asset.model,
            "status": item.assignment_status,
            "assigned_date": item.assigned_date.isoformat() if item.assigned_date else "",
            "expected_return_date": item.expected_return_date.isoformat() if item.expected_return_date else "",
            "acknowledgement_required": item.acknowledgement_required,
            "employee_acknowledged": item.employee_acknowledged,
        }
        for item in assignments
    ]


def cafeteria_context(employee):
    today = timezone.localdate()
    settings = get_cafeteria_settings(employee.user.organization)
    bookings = CafeteriaBooking.objects.filter(Q(booked_by=employee) | Q(participants__employee=employee)).select_related("table").distinct().order_by("-booking_date", "-start_time")[:8]
    return {
        "settings": {
            "booking_unlock_time": settings.booking_unlock_time.isoformat() if settings.booking_unlock_time else "",
            "lunch_start_time": settings.lunch_start_time.isoformat() if settings.lunch_start_time else "",
            "lunch_end_time": settings.lunch_end_time.isoformat() if settings.lunch_end_time else "",
            "slot_duration_minutes": settings.slot_duration_minutes,
        },
        "today": today.isoformat(),
        "recent_bookings": [
            {
                "date": item.booking_date.isoformat(),
                "table": item.table.table_name,
                "table_number": item.table.table_number,
                "time": f"{item.start_time.strftime('%H:%M')} - {item.end_time.strftime('%H:%M')}",
                "seats_reserved": item.seats_reserved,
                "status": item.booking_status,
                "booked_by_me": item.booked_by_id == employee.id,
            }
            for item in bookings
        ],
    }


def holidays_context(employee):
    today = timezone.localdate()
    year_start = today.replace(month=1, day=1)
    year_end = today.replace(month=12, day=31)
    holidays = Holiday.objects.filter(
        organization=employee.user.organization,
        date__gte=year_start,
        date__lte=year_end,
    ).order_by("date", "title")
    upcoming = holidays.filter(date__gte=today)[:12]
    return {
        "year": today.year,
        "today": today.isoformat(),
        "total_this_year": holidays.count(),
        "upcoming": [
            {
                "title": item.title,
                "date": item.date.isoformat(),
                "type": item.get_holiday_type_display(),
                "description": compact(item.description, 220),
            }
            for item in upcoming
        ],
    }


def selected_sections(query):
    all_sections = include_all(query)
    return {
        "tasks": all_sections or wants(query, "task", "priority", "deadline", "overdue", "bug", "testing"),
        "attendance": all_sections or wants(query, "attendance", "check in", "checkout", "late", "present", "absent", "regularization"),
        "leave": all_sections or wants(query, "leave", "wfh", "work from home", "balance", "lop", "sick", "casual"),
        "projects": all_sections or wants(query, "project", "team", "lead", "allocation"),
        "work_updates": all_sections or wants(query, "work update", "daily update", "eod", "status update", "standup"),
        "policies": all_sections or wants(query, "policy", "policies", "rule", "company"),
        "notifications": all_sections or wants(query, "notification", "alert", "unread"),
        "payslips": all_sections or wants(query, "payslip", "payroll", "salary slip"),
        "assets": all_sections or wants(query, "asset", "laptop", "device", "return"),
        "cafeteria": all_sections or wants(query, "cafeteria", "lunch", "table", "booking", "seat"),
        "holidays": all_sections or wants(query, "holiday", "calendar", "festival", "optional holiday", "company holiday"),
    }


def build_employee_context(employee, query=""):
    today = timezone.localdate()
    now = timezone.localtime()
    sections = selected_sections(query)
    context = {
        "current_date": today.isoformat(),
        "current_time": now.strftime("%H:%M %Z"),
        "read_only": True,
        "privacy_boundary": "Use only this logged-in employee's data. Do not expose another employee's confidential salary, passwords, OTPs, tokens, keys, or secrets.",
        "employee": {
            "name": employee.user.full_name,
            "email": employee.user.email,
            "mobile": employee.user.mobile,
            "c_code": employee.c_code,
            "department": employee.department,
            "designation": employee.designation,
            "team": employee.team,
            "joining_date": employee.joining_date.isoformat() if employee.joining_date else "",
        },
        "employee360_knowledge": EMPLOYEE360_KNOWLEDGE,
    }

    if sections["tasks"]:
        context["tasks"] = task_context(employee)
    if sections["attendance"]:
        context["attendance"] = attendance_context(employee)
    if sections["leave"]:
        context["leave_and_wfh"] = leave_context(employee)
    if sections["projects"]:
        context["projects"] = projects_context(employee)
    if sections["work_updates"]:
        context["work_updates"] = work_updates_context(employee)
    if sections["policies"]:
        context["company_policies"] = policies_context(employee, query)
    if sections["notifications"]:
        context["notifications"] = notifications_context(employee)
    if sections["payslips"]:
        context["payslips"] = payslip_context(employee)
    if sections["assets"]:
        context["assets"] = assets_context(employee)
    if sections["cafeteria"]:
        context["cafeteria"] = cafeteria_context(employee)
    if sections["holidays"]:
        context["holiday_calendar"] = holidays_context(employee)

    return json.dumps(context, default=str, indent=2)
