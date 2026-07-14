import logging
from datetime import timedelta

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db import models
from django.db.models import Q
from django.template.loader import render_to_string
from django.utils import timezone

from employees.models import EmployeeProfile, EmployeeSessionLog
from office_work_tracker.emailing import normalize_email_list, organization_notification_cc

from .models import DailySummaryEmailLog, DailySummarySettings, EmailLog, Task

logger = logging.getLogger(__name__)

MAX_TASK_EMAIL_ATTEMPTS = 3


def task_testers_with_email(task):
    testers = list(task.testers.select_related("user").all())
    if task.tester_id and all(tester.id != task.tester_id for tester in testers):
        testers.insert(0, task.tester)
    unique = []
    seen = set()
    for tester in testers:
        email = (tester.user.email or "").strip().lower()
        if email and email not in seen:
            unique.append(tester)
            seen.add(email)
    return unique


def tester_for_email(task, email):
    normalized = (email or "").strip().lower()
    return next((tester for tester in task_testers_with_email(task) if tester.user.email.strip().lower() == normalized), task.tester)


def production_target_employees_with_email(task, target="BACKEND"):
    employees = list(
        (task.frontend_developers if target == "FRONTEND" else task.backend_developers)
        .select_related("user")
        .all()
    )
    if target == "BACKEND" and task.employee_id and all(employee.id != task.employee_id for employee in employees):
        employees.insert(0, task.employee)
    unique, seen = [], set()
    for employee in employees:
        email = (employee.user.email or "").strip().lower()
        if email and email not in seen:
            unique.append(employee)
            seen.add(email)
    return unique


def production_employee_for_email(task, target, email):
    normalized = (email or "").strip().lower()
    return next(
        (employee for employee in production_target_employees_with_email(task, target) if employee.user.email.strip().lower() == normalized),
        task.employee if target == "BACKEND" else None,
    )

def task_url(task):
    frontend_base_url = getattr(settings, "FRONTEND_BASE_URL", "").rstrip("/")
    path = f"/employee/tasks?task={task.id}"
    if frontend_base_url:
        return f"{frontend_base_url}{path}"
    return path


def render_task_assignment_email(task):
    company_name = task.employee.user.organization.name if task.employee.user.organization else "MyHub"
    assigned_by = task.assigned_by.full_name or task.assigned_by.email
    subject = f"New Task Assigned - {task.title}"
    due_date = task.due_date or "No due date"
    portal_url = task_url(task)
    context = {
        "company_name": company_name,
        "employee_name": task.employee.user.full_name or task.employee.user.email,
        "task_id": task.id,
        "task_title": task.title,
        "description": task.description or "No description provided.",
        "priority": task.priority,
        "due_date": due_date,
        "assigned_by": assigned_by,
        "portal_url": portal_url,
    }
    text_body = (
        f"Hello {task.employee.user.full_name},\n\n"
        f"A new task has been assigned to you.\n\n"
        f"Task ID: {task.id}\n"
        f"Task Title: {task.title}\n"
        f"Description: {context['description']}\n"
        f"Priority: {task.priority}\n"
        f"Due Date: {due_date}\n"
        f"Assigned By: {assigned_by}\n"
        f"Company: {company_name}\n"
        f"Open Task: {portal_url}\n"
    )
    html_body = render_to_string("emails/task_assigned.html", context)
    return subject, text_body, html_body


def render_task_testing_email(task, tester=None):
    tester = tester or task.tester
    company_name = tester.user.organization.name if tester.user.organization else "MyHub"
    developer_name = task.employee.user.full_name or task.employee.user.email
    subject = f"Task Ready For Testing - {task.title}"
    due_date = task.due_date or "No due date"
    portal_url = task_url(task)
    context = {
        "company_name": company_name,
        "employee_name": tester.user.full_name or tester.user.email,
        "task_id": task.id,
        "task_title": task.title,
        "description": task.description or "No description provided.",
        "priority": task.priority,
        "due_date": due_date,
        "assigned_by": developer_name,
        "portal_url": portal_url,
        "heading": "Task ready for testing",
        "intro": f"{developer_name} has pushed this completed task to testing. Please review it from your task list.",
        "button_label": "Open Testing Task",
    }
    text_body = (
        f"Hello {context['employee_name']},\n\n"
        f"{developer_name} has pushed this completed task to testing.\n\n"
        f"Task ID: {task.id}\n"
        f"Task Title: {task.title}\n"
        f"Description: {context['description']}\n"
        f"Priority: {task.priority}\n"
        f"Due Date: {due_date}\n"
        f"Developer: {developer_name}\n"
        f"Company: {company_name}\n"
        f"Open Task: {portal_url}\n"
    )
    html_body = render_to_string("emails/task_testing_requested.html", context)
    return subject, text_body, html_body


def render_task_production_request_email(task, target="BACKEND", employee=None):
    employee = employee or (production_target_employees_with_email(task, target) or [task.employee])[0]
    company_name = employee.user.organization.name if employee.user.organization else "MyHub"
    tester_name = (task.tester.user.full_name or task.tester.user.email) if task.tester_id else "Tester"
    developer_name = employee.user.full_name or employee.user.email
    target_label = target.title()
    subject = f"{'Frontend Production Push Requested' if target == 'FRONTEND' else 'Production Push Requested'} - {task.title}"
    due_date = task.due_date or "No due date"
    portal_url = task_url(task)
    context = {
        "company_name": company_name,
        "employee_name": developer_name,
        "task_id": task.id,
        "task_title": task.title,
        "description": task.description or "No description provided.",
        "priority": task.priority,
        "due_date": due_date,
        "assigned_by": tester_name,
        "portal_url": portal_url,
        "heading": f"{target_label} production push requested",
        "intro": f"{tester_name} verified testing and requested the {target_label.lower()} work to be pushed to production.",
        "button_label": "Open Task",
    }
    text_body = (
        f"Hello {developer_name},\n\n"
        f"{tester_name} verified testing and requested the {target_label.lower()} work to be pushed to production.\n\n"
        f"Task ID: {task.id}\n"
        f"Task Title: {task.title}\n"
        f"Description: {context['description']}\n"
        f"Priority: {task.priority}\n"
        f"Due Date: {due_date}\n"
        f"Tester: {tester_name}\n"
        f"Company: {company_name}\n"
        f"Open Task: {portal_url}\n"
    )
    html_body = render_to_string("emails/task_testing_requested.html", context)
    return subject, text_body, html_body


def render_task_production_pushed_email(task, tester=None, target="BACKEND"):
    tester = tester or task.tester
    company_name = tester.user.organization.name if tester and tester.user.organization else "MyHub"
    tester_name = (tester.user.full_name or tester.user.email) if tester else "Tester"
    pushed_by = getattr(task, f"{target.lower()}_production_pushed_by", None)
    developer_name = (pushed_by.full_name or pushed_by.email) if pushed_by else ((production_target_employees_with_email(task, target) or [task.employee])[0].user.full_name or (production_target_employees_with_email(task, target) or [task.employee])[0].user.email)
    target_label = target.title()
    subject = f"{'Frontend Pushed To Production' if target == 'FRONTEND' else 'Task Pushed To Production'} - {task.title}"
    due_date = task.due_date or "No due date"
    portal_url = task_url(task)
    context = {
        "company_name": company_name,
        "employee_name": tester_name,
        "task_id": task.id,
        "task_title": task.title,
        "description": task.description or "No description provided.",
        "priority": task.priority,
        "due_date": due_date,
        "assigned_by": developer_name,
        "portal_url": portal_url,
        "heading": f"{target_label} work pushed to production",
        "intro": f"{developer_name} successfully pushed the {target_label.lower()} work to production.",
        "button_label": "Open Task",
    }
    text_body = (
        f"Hello {tester_name},\n\n"
        f"{developer_name} successfully pushed the {target_label.lower()} work to production.\n\n"
        f"Task ID: {task.id}\n"
        f"Task Title: {task.title}\n"
        f"Description: {context['description']}\n"
        f"Priority: {task.priority}\n"
        f"Due Date: {due_date}\n"
        f"Developer: {developer_name}\n"
        f"Company: {company_name}\n"
        f"Open Task: {portal_url}\n"
    )
    html_body = render_to_string("emails/task_testing_requested.html", context)
    return subject, text_body, html_body


def create_task_assignment_email_log(task):
    subject, _, _ = render_task_assignment_email(task)
    log, _ = EmailLog.objects.get_or_create(
        task=task,
        email_type=EmailLog.EmailType.TASK_ASSIGNED,
        recipient_email=task.employee.user.email,
        defaults={"subject": subject, "status": EmailLog.Status.PENDING},
    )
    if log.status == EmailLog.Status.FAILED and log.attempts < MAX_TASK_EMAIL_ATTEMPTS:
        log.subject = subject
        log.status = EmailLog.Status.PENDING
        log.save(update_fields=["subject", "status", "updated_at"])
    return log


def create_task_testing_email_log(task, tester=None):
    tester = tester or task.tester
    subject, _, _ = render_task_testing_email(task, tester)
    log, _ = EmailLog.objects.get_or_create(
        task=task,
        email_type=EmailLog.EmailType.TASK_READY_FOR_TESTING,
        recipient_email=tester.user.email,
        defaults={"subject": subject, "status": EmailLog.Status.PENDING},
    )
    if log.status == EmailLog.Status.FAILED and log.attempts < MAX_TASK_EMAIL_ATTEMPTS:
        log.subject = subject
        log.status = EmailLog.Status.PENDING
        log.save(update_fields=["subject", "status", "updated_at"])
    return log


def create_task_production_request_email_log(task, target="BACKEND", employee=None):
    employee = employee or (production_target_employees_with_email(task, target) or [task.employee])[0]
    subject, _, _ = render_task_production_request_email(task, target, employee)
    log, _ = EmailLog.objects.get_or_create(
        task=task,
        email_type=(EmailLog.EmailType.TASK_FRONTEND_PRODUCTION_REQUEST if target == "FRONTEND" else EmailLog.EmailType.TASK_PRODUCTION_REQUEST),
        recipient_email=employee.user.email,
        defaults={"subject": subject, "status": EmailLog.Status.PENDING},
    )
    if log.status == EmailLog.Status.FAILED and log.attempts < MAX_TASK_EMAIL_ATTEMPTS:
        log.subject = subject
        log.status = EmailLog.Status.PENDING
        log.save(update_fields=["subject", "status", "updated_at"])
    return log


def create_task_production_pushed_email_log(task, tester=None, target="BACKEND"):
    tester = tester or task.tester
    if not tester or not tester.user.email:
        return None
    subject, _, _ = render_task_production_pushed_email(task, tester, target)
    log, _ = EmailLog.objects.get_or_create(
        task=task,
        email_type=(EmailLog.EmailType.TASK_FRONTEND_PRODUCTION_PUSHED if target == "FRONTEND" else EmailLog.EmailType.TASK_PRODUCTION_PUSHED),
        recipient_email=tester.user.email,
        defaults={"subject": subject, "status": EmailLog.Status.PENDING},
    )
    if log.status == EmailLog.Status.FAILED and log.attempts < MAX_TASK_EMAIL_ATTEMPTS:
        log.subject = subject
        log.status = EmailLog.Status.PENDING
        log.save(update_fields=["subject", "status", "updated_at"])
    return log


def send_assignment_email_log(log):
    task = log.task
    subject, text_body, html_body = render_task_assignment_email(task)
    organization = task.employee.user.organization
    log.attempts += 1
    log.subject = subject
    try:
        message = EmailMultiAlternatives(
            subject=subject,
            body=text_body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[log.recipient_email],
            cc=organization_notification_cc(organization),
            reply_to=[task.assigned_by.email] if task.assigned_by.email else None,
        )
        message.attach_alternative(html_body, "text/html")
        message.send(fail_silently=False)
    except Exception as exc:
        log.status = EmailLog.Status.FAILED
        log.failure_reason = str(exc)
        log.next_retry_at = timezone.now() + timedelta(minutes=min(30, 2 ** log.attempts))
        log.save(update_fields=["attempts", "subject", "status", "failure_reason", "next_retry_at", "updated_at"])
        logger.exception("Task assignment email failed for task_id=%s log_id=%s.", task.id, log.id)
        return False

    log.status = EmailLog.Status.SENT
    log.failure_reason = ""
    log.sent_at = timezone.now()
    log.next_retry_at = None
    log.save(update_fields=["attempts", "subject", "status", "failure_reason", "sent_at", "next_retry_at", "updated_at"])
    logger.info("Task assignment email sent for task_id=%s log_id=%s.", task.id, log.id)
    return True


def send_testing_email_log(log):
    task = log.task
    tester = tester_for_email(task, log.recipient_email)
    subject, text_body, html_body = render_task_testing_email(task, tester)
    organization = tester.user.organization
    log.attempts += 1
    log.subject = subject
    try:
        message = EmailMultiAlternatives(
            subject=subject,
            body=text_body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[log.recipient_email],
            cc=organization_notification_cc(organization),
            reply_to=[task.employee.user.email] if task.employee.user.email else None,
        )
        message.attach_alternative(html_body, "text/html")
        message.send(fail_silently=False)
    except Exception as exc:
        log.status = EmailLog.Status.FAILED
        log.failure_reason = str(exc)
        log.next_retry_at = timezone.now() + timedelta(minutes=min(30, 2 ** log.attempts))
        log.save(update_fields=["attempts", "subject", "status", "failure_reason", "next_retry_at", "updated_at"])
        logger.exception("Task testing email failed for task_id=%s log_id=%s.", task.id, log.id)
        return False

    log.status = EmailLog.Status.SENT
    log.failure_reason = ""
    log.sent_at = timezone.now()
    log.next_retry_at = None
    log.save(update_fields=["attempts", "subject", "status", "failure_reason", "sent_at", "next_retry_at", "updated_at"])
    logger.info("Task testing email sent for task_id=%s log_id=%s.", task.id, log.id)
    return True


def send_production_request_email_log(log):
    task = log.task
    target = "FRONTEND" if log.email_type == EmailLog.EmailType.TASK_FRONTEND_PRODUCTION_REQUEST else "BACKEND"
    employee = production_employee_for_email(task, target, log.recipient_email)
    subject, text_body, html_body = render_task_production_request_email(task, target, employee)
    organization = employee.user.organization
    log.attempts += 1
    log.subject = subject
    try:
        message = EmailMultiAlternatives(
            subject=subject,
            body=text_body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[log.recipient_email],
            cc=organization_notification_cc(organization),
            reply_to=[task.tester.user.email] if task.tester_id and task.tester.user.email else None,
        )
        message.attach_alternative(html_body, "text/html")
        message.send(fail_silently=False)
    except Exception as exc:
        log.status = EmailLog.Status.FAILED
        log.failure_reason = str(exc)
        log.next_retry_at = timezone.now() + timedelta(minutes=min(30, 2 ** log.attempts))
        log.save(update_fields=["attempts", "subject", "status", "failure_reason", "next_retry_at", "updated_at"])
        logger.exception("Task production request email failed for task_id=%s log_id=%s.", task.id, log.id)
        return False

    log.status = EmailLog.Status.SENT
    log.failure_reason = ""
    log.sent_at = timezone.now()
    log.next_retry_at = None
    log.save(update_fields=["attempts", "subject", "status", "failure_reason", "sent_at", "next_retry_at", "updated_at"])
    logger.info("Task production request email sent for task_id=%s log_id=%s.", task.id, log.id)
    return True


def send_production_pushed_email_log(log):
    task = log.task
    tester = tester_for_email(task, log.recipient_email)
    target = "FRONTEND" if log.email_type == EmailLog.EmailType.TASK_FRONTEND_PRODUCTION_PUSHED else "BACKEND"
    subject, text_body, html_body = render_task_production_pushed_email(task, tester, target)
    organization = tester.user.organization if tester else task.employee.user.organization
    log.attempts += 1
    log.subject = subject
    try:
        message = EmailMultiAlternatives(
            subject=subject,
            body=text_body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[log.recipient_email],
            cc=organization_notification_cc(organization),
            reply_to=None,
        )
        message.attach_alternative(html_body, "text/html")
        message.send(fail_silently=False)
    except Exception as exc:
        log.status = EmailLog.Status.FAILED
        log.failure_reason = str(exc)
        log.next_retry_at = timezone.now() + timedelta(minutes=min(30, 2 ** log.attempts))
        log.save(update_fields=["attempts", "subject", "status", "failure_reason", "next_retry_at", "updated_at"])
        logger.exception("Task production pushed email failed for task_id=%s log_id=%s.", task.id, log.id)
        return False

    log.status = EmailLog.Status.SENT
    log.failure_reason = ""
    log.sent_at = timezone.now()
    log.next_retry_at = None
    log.save(update_fields=["attempts", "subject", "status", "failure_reason", "sent_at", "next_retry_at", "updated_at"])
    logger.info("Task production pushed email sent for task_id=%s log_id=%s.", task.id, log.id)
    return True


def queue_task_assignment_email(task):
    log = create_task_assignment_email_log(task)
    if log.status == EmailLog.Status.PENDING:
        from .tasks import send_task_assignment_email_async

        send_task_assignment_email_async.delay(log.id)
    return log


def queue_task_testing_email(task):
    logs = [create_task_testing_email_log(task, tester) for tester in task_testers_with_email(task)]
    from .tasks import send_task_testing_email_async

    for log in logs:
        if log.status == EmailLog.Status.PENDING:
            send_task_testing_email_async.delay(log.id)
    return logs[0] if logs else None


def queue_task_production_request_email(task, target="BACKEND", employees=None):
    employees = employees or production_target_employees_with_email(task, target)
    logs = [create_task_production_request_email_log(task, target, employee) for employee in employees if employee.user.email]
    from .tasks import send_task_production_request_email_async
    for log in logs:
        if log.status == EmailLog.Status.PENDING:
            send_task_production_request_email_async.delay(log.id)
    return logs[0] if logs else None


def queue_task_production_pushed_email(task, target="BACKEND"):
    logs = [create_task_production_pushed_email_log(task, tester, target) for tester in task_testers_with_email(task)]
    from .tasks import send_task_production_pushed_email_async

    for log in logs:
        if log and log.status == EmailLog.Status.PENDING:
            send_task_production_pushed_email_async.delay(log.id)
    return logs[0] if logs else None


def daily_summary_payload(admin_user, summary_date):
    employees = EmployeeProfile.objects.select_related("user").filter(
        user__organization=admin_user.organization,
        user__is_active=True,
    ).order_by("team", "department", "designation", "user__full_name")
    employee_ids = list(employees.values_list("id", flat=True))
    tasks = Task.objects.filter(employee_id__in=employee_ids)
    reopened_statuses = [Task.Status.REOPENED, Task.Status.BACKEND_REOPENED, Task.Status.FRONTEND_REOPENED]
    open_statuses = [Task.Status.PENDING, Task.Status.IN_PROGRESS, Task.Status.PUSHED_TO_TESTING, *reopened_statuses, Task.Status.PRODUCTION_REQUESTED]
    pending_tasks = tasks.filter(status__in=open_statuses)
    overdue = pending_tasks.filter(due_date__lt=summary_date)
    active_employee_ids = EmployeeSessionLog.objects.filter(
        employee_id__in=employee_ids,
        login_at__date=summary_date,
    ).values_list("employee_id", flat=True).distinct()
    section_map = {}
    for employee in employees:
        employee_tasks = tasks.filter(employee=employee)
        tester_tasks = Task.objects.filter(
            tester=employee,
            testing_requested_at__isnull=False,
            task_bucket=Task.TaskBucket.NORMAL,
        ).exclude(employee=employee)
        tester_finished_tasks = tester_tasks.filter(testing_status__in=[Task.Status.TESTING_VERIFIED, *reopened_statuses])
        tester_open_tasks = tester_tasks.filter(
            Q(testing_status__in=[Task.Status.PENDING, Task.Status.IN_PROGRESS])
            | Q(status=Task.Status.PUSHED_TO_TESTING, testing_status__isnull=True)
        )
        department = (employee.department or "Unassigned Department").strip() or "Unassigned Department"
        if department not in section_map:
            section_map[department] = {
                "department": department,
                "employee_count": 0,
                "employees": [],
            }
        section_map[department]["employees"].append(
            {
                "c_code": employee.c_code,
                "name": employee.user.full_name,
                "department": employee.department,
                "team": employee.team,
                "designation": employee.designation,
                "assigned": employee_tasks.count() + tester_tasks.count(),
                "completed": employee_tasks.filter(status__in=[Task.Status.TESTING_VERIFIED, Task.Status.COMPLETED, Task.Status.PRODUCTION]).count() + tester_finished_tasks.count(),
                "pending": employee_tasks.filter(status__in=open_statuses).count() + tester_open_tasks.count(),
                "testing_verified": employee_tasks.filter(status=Task.Status.TESTING_VERIFIED).count()
                + tester_tasks.filter(testing_status=Task.Status.TESTING_VERIFIED).count(),
                "reopened": employee_tasks.filter(status__in=reopened_statuses).count()
                + tester_tasks.filter(testing_status__in=reopened_statuses).count(),
            }
        )
    for section in section_map.values():
        section["employee_count"] = len(section["employees"])
    return {
        "company_name": admin_user.organization.name,
        "admin_name": admin_user.full_name or admin_user.email,
        "summary_date": str(summary_date),
        "employees_active_today": len(active_employee_ids),
        "tasks_created": tasks.filter(created_at__date=summary_date).count(),
        "tasks_completed": tasks.filter(status__in=[Task.Status.TESTING_VERIFIED, Task.Status.COMPLETED, Task.Status.PRODUCTION], updated_at__date=summary_date).count(),
        "tasks_pending": pending_tasks.count(),
        "tasks_overdue": overdue.count(),
        "department_sections": list(section_map.values()),
        "top_pending_tasks": list(pending_tasks.order_by("due_date", "-priority").values_list("title", flat=True)[:10]),
        "overdue_tasks": list(overdue.order_by("due_date").values_list("title", flat=True)[:10]),
    }


def send_daily_summary_email_log(log):
    payload = log.payload
    recipient_emails = normalize_email_list(log.recipient_emails or payload.get("recipient_emails") or [log.recipient_email])
    section_lines = []
    for section in payload.get("department_sections", []):
        section_lines.append(f"{section['department']}: {section.get('employee_count', 0)} employees")
        for employee in section.get("employees", []):
            section_lines.append(
                f"- {employee['c_code']} {employee['name']} ({employee['designation']}): "
                f"{employee['completed']} completed / {employee['pending']} pending"
            )
    text_body = (
        f"Hi team,\n\n"
        f"Daily activity summary for {payload['summary_date']}\n\n"
        f"Employees active: {payload['employees_active_today']}\n"
        f"Tasks created: {payload['tasks_created']}\n"
        f"Tasks completed: {payload['tasks_completed']}\n"
        f"Tasks pending: {payload['tasks_pending']}\n"
        f"Tasks overdue: {payload['tasks_overdue']}\n"
        "\nEmployee lists\n"
        + ("\n".join(section_lines) if section_lines else "No active employees found.")
        + "\n"
    )
    html_body = render_to_string("emails/daily_summary.html", payload)
    log.attempts += 1
    try:
        message = EmailMultiAlternatives(
            subject=log.subject,
            body=text_body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=recipient_emails,
        )
        message.attach_alternative(html_body, "text/html")
        message.send(fail_silently=False)
    except Exception as exc:
        log.status = DailySummaryEmailLog.Status.FAILED
        log.failure_reason = str(exc)
        log.next_retry_at = timezone.now() + timedelta(minutes=15)
        log.save(update_fields=["attempts", "status", "failure_reason", "next_retry_at", "updated_at"])
        logger.exception("Daily summary email failed for log_id=%s.", log.id)
        return False
    log.status = DailySummaryEmailLog.Status.SENT
    log.failure_reason = ""
    log.sent_at = timezone.now()
    log.next_retry_at = None
    log.save(update_fields=["attempts", "status", "failure_reason", "sent_at", "next_retry_at", "updated_at"])
    return True


def queue_daily_summary_emails(summary_date=None, send_immediately=False, settings_queryset=None):
    target_date = summary_date or timezone.localdate()
    settings_rows = settings_queryset if settings_queryset is not None else DailySummarySettings.objects.filter(enabled=True, organization__isnull=False)
    settings_rows = settings_rows.select_related("organization", "updated_by")
    logs = []
    for settings_obj in settings_rows:
        admin_user = settings_obj.updated_by
        if not admin_user or not admin_user.is_active or admin_user.organization_id != settings_obj.organization_id:
            admin_user = settings_obj.organization.users.filter(is_active=True, role__in=["ORG_ADMIN", "ADMIN"]).order_by("id").first()
        if not admin_user:
            continue
        payload = daily_summary_payload(admin_user, target_date)
        recipient_emails = normalize_email_list(settings_obj.recipient_emails)
        if not recipient_emails:
            continue
        summary_time = settings_obj.send_time
        payload = {**payload, "recipient_emails": recipient_emails}
        log, created = DailySummaryEmailLog.objects.get_or_create(
            admin_user=admin_user,
            summary_date=target_date,
            summary_time=summary_time,
            defaults={
                "recipient_email": recipient_emails[0],
                "subject": f"{admin_user.organization.name} daily activity summary - {target_date}",
                "payload": payload,
                "recipient_emails": recipient_emails,
                "cc_emails": [],
            },
        )
        if not created:
            log.recipient_email = recipient_emails[0]
            log.recipient_emails = recipient_emails
            log.cc_emails = []
            log.payload = payload
            log.subject = f"{admin_user.organization.name} daily activity summary - {target_date}"
            log.save(update_fields=["recipient_email", "recipient_emails", "cc_emails", "payload", "subject", "updated_at"])
        logs.append(log)
        if created or log.status == DailySummaryEmailLog.Status.FAILED:
            if send_immediately:
                send_daily_summary_email_log(log)
                continue
            from .tasks import send_daily_summary_email_async

            send_daily_summary_email_async.delay(log.id)
    return logs


def queue_due_daily_summary_emails():
    now = timezone.localtime()
    already_sent = DailySummaryEmailLog.objects.filter(
        admin_user__organization_id=models.OuterRef("organization_id"),
        summary_date=now.date(),
        summary_time=models.OuterRef("send_time"),
        status=DailySummaryEmailLog.Status.SENT,
    )
    due_settings = DailySummarySettings.objects.filter(
        enabled=True,
        send_time__lte=now.time().replace(second=0, microsecond=0),
    ).exclude(models.Exists(already_sent))
    if not due_settings.exists():
        return []
    return queue_daily_summary_emails(timezone.localdate(), settings_queryset=due_settings)
