from django.contrib import admin
from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path

from accounts.views import (
    AdminLoginView,
    AdminOTPVerifyView,
    ChangeRequiredPasswordView,
    PasswordForgotView,
    PasswordResetView,
    ProfileView,
    RefreshTokenView,
    SuperAdminLoginView,
    SuperAdminOTPRequestView,
    SuperAdminOTPVerifyView,
)
from employees.views import EmployeeOTPRequestView, EmployeeOTPVerifyView, EmployeePresenceView
from office_work_tracker.views import healthz

urlpatterns = [
    path("healthz/", healthz),
    path("api/healthz/", healthz),
    path("admin/", admin.site.urls),
    path("api/auth/admin/login/", AdminLoginView.as_view()),
    path("api/auth/admin/verify-otp/", AdminOTPVerifyView.as_view()),
    path("api/auth/super-admin/login/", SuperAdminLoginView.as_view()),
    path("api/auth/super-admin/request-otp/", SuperAdminOTPRequestView.as_view()),
    path("api/auth/super-admin/verify-otp/", SuperAdminOTPVerifyView.as_view()),
    path("api/auth/password/forgot/", PasswordForgotView.as_view()),
    path("api/auth/password/reset/", PasswordResetView.as_view()),
    path("api/auth/password/change-required/", ChangeRequiredPasswordView.as_view()),
    path("api/auth/employee/request-otp/", EmployeeOTPRequestView.as_view()),
    path("api/auth/employee/verify-otp/", EmployeeOTPVerifyView.as_view()),
    path("api/auth/refresh/", RefreshTokenView.as_view()),
    path("api/auth/profile/", ProfileView.as_view()),
    path("api/chat/", include("team_chat.urls")),
    path("api/employee/presence/", EmployeePresenceView.as_view()),
    path("api/employee/", include("employees.employee_urls")),
    path("api/admin/", include("accounts.admin_urls")),
    path("api/admin/", include("employees.admin_urls")),
    path("api/admin/", include("tasks.admin_urls")),
    path("api/admin/", include("work_updates.admin_urls")),
    path("api/admin/", include("leave_requests.admin_urls")),
    path("api/admin/", include("holidays.admin_urls")),
    path("api/admin/", include("projects.admin_urls")),
    path("api/admin/", include("attendance.admin_urls")),
    path("api/admin/", include("payslips.admin_urls")),
    path("api/admin/", include("assets.admin_urls")),
    path("api/admin/", include("cafeteria.admin_urls")),
    path("api/admin/reports/", include("reports.urls")),
    path("api/super-admin/", include("organizations.urls")),
    path("api/super-admin/", include("assets.super_admin_urls")),
    path("api/employee/", include("tasks.employee_urls")),
    path("api/employee/", include("work_updates.employee_urls")),
    path("api/employee/", include("leave_requests.employee_urls")),
    path("api/employee/", include("holidays.employee_urls")),
    path("api/employee/", include("projects.employee_urls")),
    path("api/employee/", include("attendance.employee_urls")),
    path("api/employee/", include("payslips.employee_urls")),
    path("api/employee/", include("assets.employee_urls")),
    path("api/employee/", include("cafeteria.employee_urls")),
]

if settings.EMPLOYEE_COPILOT_ENABLED:
    urlpatterns.append(path("api/employee-copilot/", include("employee_copilot.urls")))

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
