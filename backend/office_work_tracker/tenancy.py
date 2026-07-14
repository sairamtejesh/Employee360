from django.db import connection
from django.db.models import Q

from accounts.models import User
from office_work_tracker.privacy import exclude_hidden_control_users

ALL_EMPLOYEE_TEAMS = ["IT", "SALES", "MARKETING"]


def user_organization(user):
    if not user or not getattr(user, "is_authenticated", False):
        return None
    return getattr(user, "organization", None)


def is_platform_admin(user):
    return bool(user and getattr(user, "role", None) == User.Role.SUPER_ADMIN)


def get_allowed_teams(user):
    if not user or getattr(user, "role", None) != User.Role.SUB_ADMIN:
        return list(ALL_EMPLOYEE_TEAMS)
    return [team for team in (getattr(user, "team_access", None) or []) if team in ALL_EMPLOYEE_TEAMS]


def get_allowed_departments(user):
    if not user or getattr(user, "role", None) != User.Role.SUB_ADMIN:
        return []
    cleaned = []
    for department in getattr(user, "team_access", None) or []:
        department = str(department or "").strip()
        if department and department.lower() not in {item.lower() for item in cleaned}:
            cleaned.append(department)
    return cleaned


def department_scope_q(lookup_prefix, departments):
    query = Q()
    field = f"{lookup_prefix}department__iexact" if lookup_prefix else "department__iexact"
    for department in departments:
        query |= Q(**{field: department})
    return query


def filter_queryset_by_team(queryset, user, employee_field="employee"):
    if not user or getattr(user, "role", None) != User.Role.SUB_ADMIN:
        return queryset
    allowed_departments = get_allowed_departments(user)
    if not allowed_departments:
        return queryset.none()
    lookup_prefix = f"{employee_field}__" if employee_field else ""
    return queryset.filter(department_scope_q(lookup_prefix, allowed_departments))


def scope_users_for_admin(queryset, user):
    queryset = exclude_hidden_control_users(queryset)
    if is_platform_admin(user):
        return queryset
    organization = user_organization(user)
    if not organization:
        return queryset.none()
    return queryset.filter(organization=organization)


def scope_employees_for_admin(queryset, user):
    queryset = exclude_hidden_control_users(queryset, "user__email")
    if is_platform_admin(user):
        return queryset
    organization = user_organization(user)
    if not organization:
        return queryset.none()
    queryset = queryset.filter(user__organization=organization)
    return filter_queryset_by_team(queryset, user, employee_field="")


def scope_projects_for_admin(queryset, user):
    if is_platform_admin(user):
        return queryset
    organization = user_organization(user)
    if not organization:
        return queryset.none()
    return queryset.filter(created_by__organization=organization)


def scope_teams_for_admin(queryset, user):
    if is_platform_admin(user):
        return queryset
    organization = user_organization(user)
    if not organization:
        return queryset.none()
    return queryset.filter(project__created_by__organization=organization)


def scope_team_members_for_admin(queryset, user):
    if is_platform_admin(user):
        return queryset
    organization = user_organization(user)
    if not organization:
        return queryset.none()
    queryset = queryset.filter(
        team__project__created_by__organization=organization,
        employee__user__organization=organization,
    )
    return filter_queryset_by_team(queryset, user)


def scope_tasks_for_admin(queryset, user):
    if is_platform_admin(user):
        return queryset
    organization = user_organization(user)
    if not organization:
        return queryset.none()
    queryset = queryset.filter(employee__user__organization=organization)
    if getattr(user, "role", None) == User.Role.SUB_ADMIN:
        allowed_departments = get_allowed_departments(user)
        own_tasks = Q(assigned_by=user)
        if not allowed_departments:
            return queryset.filter(own_tasks)
        return queryset.filter(own_tasks | department_scope_q("employee__", allowed_departments)).distinct()
    return filter_queryset_by_team(queryset, user)


def scope_work_updates_for_admin(queryset, user):
    if is_platform_admin(user):
        return queryset
    organization = user_organization(user)
    if not organization:
        return queryset.none()
    queryset = queryset.filter(employee__user__organization=organization)
    return filter_queryset_by_team(queryset, user)


def scope_admin_notifications_for_user(queryset, user):
    queryset = queryset.filter(user=user)
    if getattr(user, "role", None) != User.Role.SUB_ADMIN:
        return queryset
    allowed_departments = get_allowed_departments(user)
    if not allowed_departments:
        return queryset.none()
    return queryset.filter(
        Q(task__isnull=True, leave_request__isnull=True)
        | department_scope_q("task__employee__", allowed_departments)
        | department_scope_q("leave_request__employee__", allowed_departments)
    )


def admin_recipients_for_employee(employee, screen=None):
    organization = employee.user.organization
    if not organization:
        return User.objects.none()
    queryset = User.objects.filter(organization=organization, is_active=True).filter(
        Q(role__in=[User.Role.ADMIN, User.Role.ORG_ADMIN])
        | Q(role=User.Role.SUB_ADMIN)
    )
    if connection.features.supports_json_field_contains:
        if screen:
            queryset = queryset.filter(Q(role__in=[User.Role.ADMIN, User.Role.ORG_ADMIN]) | Q(permitted_screens__contains=[screen]))
        return queryset.filter(Q(role__in=[User.Role.ADMIN, User.Role.ORG_ADMIN]) | Q(team_access__contains=[employee.department]))

    # SQLite (used by local/test environments) cannot translate JSON `contains`.
    # Resolve the small sub-admin candidate set in Python, then return a normal
    # queryset so callers can continue chaining `.only()`, `.order_by()`, etc.
    department = (employee.department or "").strip().lower()
    sub_admin_ids = []
    for user in queryset.filter(role=User.Role.SUB_ADMIN).only("id", "permitted_screens", "team_access"):
        permitted = {str(item).strip().lower() for item in (user.permitted_screens or [])}
        departments = {str(item).strip().lower() for item in (user.team_access or [])}
        if (not screen or screen.lower() in permitted) and department in departments:
            sub_admin_ids.append(user.id)
    return queryset.filter(Q(role__in=[User.Role.ADMIN, User.Role.ORG_ADMIN]) | Q(id__in=sub_admin_ids))


def admin_recipients_for_task(task):
    return admin_recipients_for_employee(task.employee, "tasks")
