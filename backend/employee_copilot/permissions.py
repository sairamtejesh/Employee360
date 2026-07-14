from rest_framework.permissions import BasePermission

from accounts.models import User


class IsEmployeeCopilotUser(BasePermission):
    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role == User.Role.EMPLOYEE
            and hasattr(request.user, "employee_profile")
        )

