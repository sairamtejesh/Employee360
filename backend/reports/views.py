from datetime import timedelta

from django.core.cache import cache
from django.db.models import Count, F, Q, Sum
from django.db.models.functions import TruncMonth
from django.utils.dateparse import parse_date
from django.utils import timezone
from rest_framework.views import APIView

from accounts.permissions import IsAdminUserRole
from employees.models import EmployeeProfile
from office_work_tracker.responses import api_response
from office_work_tracker.tenancy import scope_employees_for_admin, scope_projects_for_admin, scope_tasks_for_admin, scope_work_updates_for_admin
from projects.models import Project, TeamMember
from tasks.models import Task
from work_updates.models import DailyWorkUpdate
from leave_requests.models import LeaveRequest


def report_date_range(request, default_days=30):
    today = timezone.localdate()
    end = parse_date(request.query_params.get("end_date") or "") or today
    start = parse_date(request.query_params.get("start_date") or "") or (end - timedelta(days=default_days - 1))
    if start > end:
        start, end = end, start
    return start, end


def filtered_employees(request):
    employees = scope_employees_for_admin(EmployeeProfile.objects.select_related("user").filter(user__is_active=True), request.user)
    department = request.query_params.get("department")
    team = request.query_params.get("team")
    employee_id = request.query_params.get("employee")
    project_id = request.query_params.get("project")
    if department:
        employees = employees.filter(department__iexact=department)
    if team:
        employees = employees.filter(team__iexact=team)
    if employee_id:
        employees = employees.filter(id=employee_id)
    if project_id:
        employees = employees.filter(team_memberships__team__project_id=project_id)
    return employees.distinct()


def availability_counts(employee_ids, date):
    rows = (
        LeaveRequest.objects.filter(
            employee_id__in=employee_ids,
            status=LeaveRequest.Status.APPROVED,
            start_date__lte=date,
            end_date__gte=date,
        )
        .values("employee_id", "request_type")
        .order_by("employee_id", "-request_type")
    )
    seen = set()
    counts = {"LEAVE": 0, "WORK_FROM_HOME": 0, "OFFICE": 0}
    for row in rows:
        employee_id = row["employee_id"]
        if employee_id in seen:
            continue
        seen.add(employee_id)
        if row["request_type"] == LeaveRequest.RequestType.WORK_FROM_HOME:
            counts["WORK_FROM_HOME"] += 1
        else:
            counts["LEAVE"] += 1
    counts["OFFICE"] = max(len(employee_ids) - len(seen), 0)
    return counts


class DashboardReportView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "dashboard"

    def get(self, request):
        today = timezone.localdate()
        cache_key = f"dashboard-report:{request.user.id}:{today.isoformat()}"
        cached = cache.get(cache_key)
        if cached:
            return api_response(True, "Dashboard report fetched.", cached)

        employees = filtered_employees(request)
        employee_ids = list(employees.values_list("id", flat=True))
        submitted = scope_work_updates_for_admin(DailyWorkUpdate.objects.filter(work_date=today), request.user).filter(employee_id__in=employee_ids).values("employee_id").distinct().count()
        total_employees = len(employee_ids)
        availability = availability_counts(employee_ids, today)
        task_counts = {
            row["status"]: row["count"]
            for row in scope_tasks_for_admin(Task.objects.all(), request.user).values("status").annotate(count=Count("id"))
        }
        data = {
            "total_employees": total_employees,
            "submitted_today": submitted,
            "not_submitted_today": max(total_employees - submitted, 0),
            "on_leave_today": availability["LEAVE"],
            "work_from_home_today": availability["WORK_FROM_HOME"],
            "office_today": availability["OFFICE"],
            "pending_tasks": task_counts.get(Task.Status.PENDING, 0),
            "completed_tasks": task_counts.get(Task.Status.TESTING_VERIFIED, 0) + task_counts.get(Task.Status.COMPLETED, 0),
            "blocked_tasks": task_counts.get(Task.Status.REOPENED, 0),
        }
        cache.set(cache_key, data, 30)
        return api_response(True, "Dashboard report fetched.", data)


class ProjectAnalyticsDashboardView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "dashboard"

    def get(self, request):
        today = timezone.localdate()
        projects = scope_projects_for_admin(Project.objects.all(), request.user)
        tasks = scope_tasks_for_admin(Task.objects.select_related("project", "team").filter(project__in=projects), request.user)
        employees = filtered_employees(request)
        updates = scope_work_updates_for_admin(DailyWorkUpdate.objects.filter(task__project__in=projects), request.user)

        total_projects = projects.exclude(status=Project.Status.CANCELLED).count()
        active_projects = projects.filter(status__in=[Project.Status.PLANNING, Project.Status.ACTIVE, Project.Status.ON_HOLD])
        completed_projects = projects.filter(status=Project.Status.COMPLETED)
        completed_count = completed_projects.count()
        projects_with_deadline = completed_projects.filter(end_date__isnull=False)
        on_time_count = projects_with_deadline.filter(updated_at__date__lte=F("end_date")).count()
        total_allocated = TeamMember.objects.filter(team__project__in=projects, employee__in=employees).aggregate(total=Sum("allocation_percentage"))["total"] or 0
        employee_capacity = max(employees.count() * 100, 1)
        utilization = min(round((total_allocated / employee_capacity) * 100, 1), 100)
        completed_tasks = tasks.filter(status__in=[Task.Status.TESTING_VERIFIED, Task.Status.COMPLETED]).count()
        total_tasks = tasks.count()
        overdue_tasks = tasks.filter(
            due_date__lt=today,
            status__in=[Task.Status.PENDING, Task.Status.IN_PROGRESS, Task.Status.PUSHED_TO_TESTING, Task.Status.REOPENED],
        ).count()
        blocked_tasks = tasks.filter(status=Task.Status.REOPENED).count()
        completion_rate = round((completed_count / total_projects) * 100, 1) if total_projects else 0
        task_completion_rate = round((completed_tasks / total_tasks) * 100, 1) if total_tasks else 0
        on_time_rate = round((on_time_count / projects_with_deadline.count()) * 100, 1) if projects_with_deadline.exists() else 0
        team_productivity = max(0, min(100, round((task_completion_rate * 0.65) + min(utilization, 100) * 0.2 - blocked_tasks * 2 - overdue_tasks * 1.5, 1)))
        health_score = max(0, min(100, round((task_completion_rate * 0.5) + (on_time_rate * 0.25) + (100 - min(overdue_tasks * 8, 60)) * 0.25 - blocked_tasks * 2, 1)))

        status_map = {
            Project.Status.PLANNING: "Not Started",
            Project.Status.ACTIVE: "In Progress",
            Project.Status.COMPLETED: "Completed",
            Project.Status.ON_HOLD: "On Hold",
        }
        status_counts = [
            {"status": status_map.get(row["status"], row["status"]), "count": row["count"]}
            for row in projects.exclude(status=Project.Status.CANCELLED).values("status").annotate(count=Count("id"))
        ]
        monthly_completed = list(
            completed_projects.annotate(month=TruncMonth("updated_at"))
            .values("month")
            .annotate(completed=Count("id"))
            .order_by("month")
        )
        for row in monthly_completed:
            row["month"] = row["month"].strftime("%b %Y") if row["month"] else "Unknown"

        member_counts = {
            row["team_id"]: row["members"]
            for row in TeamMember.objects.filter(team__project__in=projects, employee__in=employees).values("team_id").annotate(members=Count("id"))
        }
        team_rows = []
        for row in tasks.values("team_id", "team__name", "team__project__name").annotate(
            total=Count("id"),
            completed=Count("id", filter=Q(status__in=[Task.Status.TESTING_VERIFIED, Task.Status.COMPLETED])),
        ):
            total = row["total"]
            completed = row["completed"]
            team_rows.append({
                "team": row["team__name"] or "Unassigned",
                "project": row["team__project__name"] or "Unassigned",
                "completion": round((completed / total) * 100, 1) if total else 0,
                "tasks": total,
                "members": member_counts.get(row["team_id"], 0),
            })

        project_health = []
        project_task_counts = {
            row["project_id"]: row
            for row in tasks.values("project_id").annotate(
                task_total=Count("id"),
                task_completed=Count("id", filter=Q(status__in=[Task.Status.TESTING_VERIFIED, Task.Status.COMPLETED])),
                project_blocked=Count("id", filter=Q(status=Task.Status.REOPENED)),
            )
        }
        for project in projects.exclude(status=Project.Status.CANCELLED).order_by("-created_at")[:12]:
            task_row = project_task_counts.get(project.id, {})
            task_total = task_row.get("task_total", 0)
            task_completed = task_row.get("task_completed", 0)
            project_overdue = bool(project.end_date and project.end_date < today and project.status != Project.Status.COMPLETED)
            project_blocked = task_row.get("project_blocked", 0)
            project_completion = round((task_completed / task_total) * 100, 1) if task_total else (100 if project.status == Project.Status.COMPLETED else 0)
            risk = (35 if project_overdue else 0) + min(project_blocked * 15, 45) + (20 if project_completion < 35 and project.status == Project.Status.ACTIVE else 0)
            project_health.append({
                "id": project.id,
                "name": project.name,
                "code": project.code,
                "status": project.status,
                "completion": project_completion,
                "health": "Critical" if risk >= 55 else "At Risk" if risk >= 25 else "Healthy",
                "risk_score": min(risk, 100),
                "deadline": project.end_date,
                "overdue": project_overdue,
            })

        data = {
            "kpis": {
                "total_projects": total_projects,
                "active_projects": active_projects.count(),
                "completion_rate": completion_rate,
                "on_time_delivery_rate": on_time_rate,
                "team_productivity_score": team_productivity,
                "resource_utilization": utilization,
                "overall_performance_rating": round(max(1, min(5, health_score / 20)), 1) if total_projects else 0,
                "health_score": health_score,
                "total_employees": employees.count(),
                "online_employees": employees.exclude(presence_status=EmployeeProfile.PresenceStatus.OFFLINE).count(),
                "offline_employees": employees.filter(presence_status=EmployeeProfile.PresenceStatus.OFFLINE).count(),
            },
            "charts": {
                "project_status_distribution": status_counts,
                "project_completion_trend": monthly_completed,
                "team_performance": sorted(team_rows, key=lambda item: item["completion"], reverse=True)[:8],
                "deadline_tracking": [
                    {"label": "Upcoming Deadlines", "count": active_projects.filter(end_date__gte=today, end_date__lte=today + timedelta(days=14)).count()},
                    {"label": "Overdue Projects", "count": active_projects.filter(end_date__lt=today).count()},
                    {"label": "Completed Before Deadline", "count": on_time_count},
                ],
                "resource_allocation": [
                    {"label": "Allocated Resources", "count": employees.filter(team_memberships__team__project__in=projects).distinct().count()},
                    {"label": "Available Resources", "count": max(employees.count() - employees.filter(team_memberships__team__project__in=projects).distinct().count(), 0)},
                ],
            },
            "summary": {
                "total_tasks": total_tasks,
                "completed_tasks": completed_tasks,
                "overdue_tasks": overdue_tasks,
                "blocked_tasks": blocked_tasks,
                "work_minutes": updates.aggregate(total=Sum("time_spent_minutes"))["total"] or 0,
                "health_label": "Healthy" if health_score >= 75 else "At Risk" if health_score >= 45 else "Critical",
            },
            "project_health": project_health,
        }
        return api_response(True, "Project analytics dashboard fetched.", data)


class DailyReportView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "reports"

    def get(self, request):
        date = request.query_params.get("date") or timezone.localdate()
        updates = scope_work_updates_for_admin(DailyWorkUpdate.objects.filter(work_date=date), request.user)
        data = {
            "date": str(date),
            "total_updates": updates.count(),
            "total_time_spent_minutes": updates.aggregate(total=Sum("time_spent_minutes"))["total"] or 0,
            "by_status": list(updates.values("status").annotate(count=Count("id")).order_by("status")),
            "by_department": list(updates.values("employee__department").annotate(count=Count("id")).order_by("employee__department")),
            "by_team": list(updates.values("employee__team").annotate(count=Count("id")).order_by("employee__team")),
        }
        return api_response(True, "Daily report fetched.", data)


class MonthlyReportView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "reports"

    def get(self, request):
        today = timezone.localdate()
        year = int(request.query_params.get("year", today.year))
        month = int(request.query_params.get("month", today.month))
        start = today.replace(year=year, month=month, day=1)
        next_month = start.replace(year=year + (month == 12), month=1 if month == 12 else month + 1)
        updates = scope_work_updates_for_admin(DailyWorkUpdate.objects.filter(work_date__gte=start, work_date__lt=next_month), request.user)
        data = {
            "year": year,
            "month": month,
            "total_updates": updates.count(),
            "total_time_spent_minutes": updates.aggregate(total=Sum("time_spent_minutes"))["total"] or 0,
            "daily_counts": list(updates.values("work_date").annotate(count=Count("id")).order_by("work_date")),
            "by_status": list(updates.values("status").annotate(count=Count("id")).order_by("status")),
        }
        return api_response(True, "Monthly report fetched.", data)


class PerformanceReportView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "reports"

    def get(self, request):
        start, end = report_date_range(request)
        employees = filtered_employees(request)
        employee_ids = list(employees.values_list("id", flat=True))
        total_days = max((end - start).days + 1, 1)

        updates = DailyWorkUpdate.objects.filter(
            employee_id__in=employee_ids,
            work_date__gte=start,
            work_date__lte=end,
        )
        tasks = Task.objects.filter(
            employee_id__in=employee_ids,
            created_at__date__gte=start,
            created_at__date__lte=end,
        )
        project_id = request.query_params.get("project")
        if project_id:
            updates = updates.filter(Q(task__project_id=project_id) | Q(employee__team_memberships__team__project_id=project_id)).distinct()
            tasks = tasks.filter(project_id=project_id)

        updates_by_employee = {
            row["employee_id"]: row
            for row in updates.values("employee_id").annotate(
                updates_count=Count("id"),
                submitted_days=Count("work_date", distinct=True),
                time_minutes=Sum("time_spent_minutes"),
            )
        }
        tasks_by_employee = {
            row["employee_id"]: row
            for row in tasks.values("employee_id").annotate(
                total_tasks=Count("id"),
                completed_tasks=Count("id", filter=Q(status__in=[Task.Status.TESTING_VERIFIED, Task.Status.COMPLETED])),
                blocked_tasks=Count("id", filter=Q(status=Task.Status.REOPENED)),
            )
        }

        rows = []
        for employee in employees:
            update_row = updates_by_employee.get(employee.id, {})
            task_row = tasks_by_employee.get(employee.id, {})
            total_tasks = task_row.get("total_tasks", 0)
            completed_tasks = task_row.get("completed_tasks", 0)
            blocked_tasks = task_row.get("blocked_tasks", 0)
            submitted_days = update_row.get("submitted_days", 0)
            time_minutes = update_row.get("time_minutes") or 0
            submission_rate = round((submitted_days / total_days) * 100, 1)
            completion_rate = round((completed_tasks / total_tasks) * 100, 1) if total_tasks else 0
            score = max(0, min(100, round((submission_rate * 0.45) + (completion_rate * 0.45) - (blocked_tasks * 5), 1)))
            rows.append(
                {
                    "employee_id": employee.id,
                    "c_code": employee.c_code,
                    "full_name": employee.user.full_name,
                    "department": employee.department,
                    "team": employee.team,
                    "designation": employee.designation,
                    "updates_count": update_row.get("updates_count", 0),
                    "submitted_days": submitted_days,
                    "time_spent_minutes": time_minutes,
                    "total_tasks": total_tasks,
                    "completed_tasks": completed_tasks,
                    "blocked_tasks": blocked_tasks,
                    "submission_rate": submission_rate,
                    "completion_rate": completion_rate,
                    "performance_score": score,
                }
            )

        rows = sorted(rows, key=lambda item: item["performance_score"], reverse=True)
        summary = {
            "start_date": str(start),
            "end_date": str(end),
            "employees_count": len(rows),
            "average_score": round(sum(item["performance_score"] for item in rows) / len(rows), 1) if rows else 0,
            "total_updates": updates.count(),
            "total_time_spent_minutes": updates.aggregate(total=Sum("time_spent_minutes"))["total"] or 0,
            "total_tasks": tasks.count(),
            "completed_tasks": tasks.filter(status__in=[Task.Status.TESTING_VERIFIED, Task.Status.COMPLETED]).count(),
            "blocked_tasks": tasks.filter(status=Task.Status.REOPENED).count(),
        }
        daily_submissions = list(
            updates.values("work_date")
            .annotate(
                updates=Count("id"),
                employees=Count("employee_id", distinct=True),
                minutes=Sum("time_spent_minutes"),
            )
            .order_by("work_date")
        )
        department_workload = list(
            updates.values("employee__department")
            .annotate(
                updates=Count("id"),
                employees=Count("employee_id", distinct=True),
                minutes=Sum("time_spent_minutes"),
            )
            .order_by("employee__department")
        )
        team_workload = list(
            updates.values("employee__team")
            .annotate(
                updates=Count("id"),
                employees=Count("employee_id", distinct=True),
                minutes=Sum("time_spent_minutes"),
            )
            .order_by("employee__team")
        )
        data = {
            "summary": summary,
            "employees": rows,
            "daily_submissions": daily_submissions,
            "department_workload": department_workload,
            "team_workload": team_workload,
        }
        return api_response(True, "Performance report fetched.", data)


class TaskAnalyticsReportView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "reports"

    def get(self, request):
        start, end = report_date_range(request)
        employees = filtered_employees(request)
        today = timezone.localdate()
        tasks = Task.objects.filter(
            employee__in=employees,
            created_at__date__gte=start,
            created_at__date__lte=end,
        )
        project_id = request.query_params.get("project")
        if project_id:
            tasks = tasks.filter(project_id=project_id)

        status = request.query_params.get("status")
        priority = request.query_params.get("priority")
        if status:
            tasks = tasks.filter(status=status)
        if priority:
            tasks = tasks.filter(priority=priority)

        open_statuses = [Task.Status.PENDING, Task.Status.IN_PROGRESS, Task.Status.PUSHED_TO_TESTING, Task.Status.REOPENED]
        summary = {
            "start_date": str(start),
            "end_date": str(end),
            "total_tasks": tasks.count(),
            "open_tasks": tasks.filter(status__in=open_statuses).count(),
            "completed_tasks": tasks.filter(status__in=[Task.Status.TESTING_VERIFIED, Task.Status.COMPLETED]).count(),
            "blocked_tasks": tasks.filter(status=Task.Status.REOPENED).count(),
            "overdue_tasks": tasks.filter(due_date__lt=today, status__in=open_statuses).count(),
            "due_soon_tasks": tasks.filter(due_date__gte=today, due_date__lte=today + timedelta(days=7), status__in=open_statuses).count(),
        }
        workload_by_employee = list(
            tasks.values("employee__id", "employee__user__full_name", "employee__department", "employee__team")
            .annotate(
                total=Count("id"),
                completed=Count("id", filter=Q(status__in=[Task.Status.TESTING_VERIFIED, Task.Status.COMPLETED])),
                blocked=Count("id", filter=Q(status=Task.Status.REOPENED)),
            )
            .order_by("-total")[:10]
        )
        data = {
            "summary": summary,
            "by_status": list(tasks.values("status").annotate(count=Count("id")).order_by("status")),
            "by_priority": list(tasks.values("priority").annotate(count=Count("id")).order_by("priority")),
            "workload_by_employee": workload_by_employee,
        }
        return api_response(True, "Task analytics report fetched.", data)
