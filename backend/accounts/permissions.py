from rest_framework.permissions import BasePermission

from .models import User


class IsAdminUserRole(BasePermission):
    def get_required_screens(self, request, view):
        if hasattr(view, "get_required_admin_screens"):
            required_screens = view.get_required_admin_screens()
        else:
            required_screens = getattr(view, "required_admin_screens", None)
        if required_screens is None:
            required_screen = getattr(view, "required_admin_screen", None)
            required_screens = [required_screen] if required_screen else []
        if isinstance(required_screens, str):
            return [required_screens]
        return list(required_screens)

    def has_permission(self, request, view):
        if not (
            request.user
            and request.user.is_authenticated
            and request.user.role in {User.Role.ADMIN, User.Role.ORG_ADMIN, User.Role.SUB_ADMIN}
            and request.user.is_active
        ):
            return False
        if request.user.role != User.Role.SUB_ADMIN:
            return True
        required_screens = self.get_required_screens(request, view)
        if not required_screens:
            return True
        permitted_screens = request.user.permitted_screens or []
        return any(screen in permitted_screens for screen in required_screens)


class IsSuperAdminRole(BasePermission):
    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role == User.Role.SUPER_ADMIN
            and request.user.is_active
        )


class IsEmployeeUserRole(BasePermission):
    def get_required_screens(self, request, view):
        if hasattr(view, "get_required_employee_screens"):
            required_screens = view.get_required_employee_screens()
        else:
            required_screens = getattr(view, "required_employee_screens", None)
        if required_screens is None:
            required_screen = getattr(view, "required_employee_screen", None)
            required_screens = [required_screen] if required_screen else []
        if isinstance(required_screens, str):
            return [required_screens]
        return list(required_screens)

    def has_permission(self, request, view):
        if not (
            request.user
            and request.user.is_authenticated
            and request.user.role == User.Role.EMPLOYEE
            and request.user.is_active
        ):
            return False
        required_screens = self.get_required_screens(request, view)
        if not required_screens:
            return True
        permitted_screens = request.user.permitted_screens or []
        if not permitted_screens:
            return True
        return any(screen in permitted_screens for screen in required_screens)
