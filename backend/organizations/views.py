from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.db.models import Count, Prefetch, Q
from django.utils.html import escape
from django.utils import timezone
from django.utils.crypto import get_random_string
from rest_framework.generics import ListCreateAPIView, RetrieveUpdateDestroyAPIView
from rest_framework.views import APIView

from accounts.models import LoginAuditLog, AdminActivityLog, User
from accounts.permissions import IsSuperAdminRole
from accounts.security import log_admin_activity
from office_work_tracker.emailing import default_notification_cc
from office_work_tracker.pagination import paginated_api_response
from office_work_tracker.responses import api_response
from .models import Organization
from .serializers import OrganizationSerializer


def make_temp_password():
    return f"MyHub-{get_random_string(10)}!"


def send_org_credentials(user, password, organization):
    subject = "Your MyHub organization admin access"
    admin_name = escape(user.full_name)
    admin_email = escape(user.email)
    organization_name = escape(organization.name)
    login_url = f"{settings.FRONTEND_BASE_URL}/admin/login"
    escaped_login_url = escape(login_url)
    escaped_password = escape(password)
    message = (
        f"Hello {user.full_name},\n\n"
        f"Your MyHub organization account for {organization.name} is ready.\n\n"
        f"Login URL: {login_url}\n"
        f"Email: {user.email}\n"
        f"Temporary password: {password}\n\n"
        "Please sign in and reset your password immediately."
    )
    html = f"""<!doctype html>
<html lang="en">
<body style="margin:0;background:#eef2f7;font-family:Arial,Helvetica,sans-serif;color:#172033;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#eef2f7;padding:28px 0;">
    <tr><td align="center">
      <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:660px;background:#ffffff;border-radius:8px;overflow:hidden;border:1px solid #d8dee9;">
        <tr><td style="background:#0f172a;color:#ffffff;padding:24px 28px;">
          <div style="font-size:13px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;opacity:.8;">MyHub</div>
          <div style="font-size:24px;font-weight:800;margin-top:6px;">Organization admin access</div>
          <div style="font-size:14px;opacity:.86;margin-top:6px;">{organization_name}</div>
        </td></tr>
        <tr><td style="padding:28px;">
          <p style="margin:0 0 16px;">Hello {admin_name},</p>
          <p style="margin:0 0 22px;line-height:1.6;color:#475569;">Your MyHub organization admin account is ready. Sign in with the temporary password below and reset it immediately.</p>
          <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="border-collapse:collapse;background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;overflow:hidden;">
            <tr><td style="padding:11px 14px;font-weight:700;color:#334155;">Login URL</td><td style="padding:11px 14px;">{escaped_login_url}</td></tr>
            <tr><td style="padding:11px 14px;font-weight:700;color:#334155;">Email</td><td style="padding:11px 14px;">{admin_email}</td></tr>
            <tr><td style="padding:11px 14px;font-weight:700;color:#334155;">Temporary Password</td><td style="padding:11px 14px;">{escaped_password}</td></tr>
          </table>
          <a href="{escaped_login_url}" style="display:inline-block;background:#2563eb;color:#ffffff;text-decoration:none;padding:12px 18px;border-radius:7px;font-weight:700;margin-top:22px;">Open Admin Login</a>
          <p style="margin:28px 0 0;line-height:1.6;color:#475569;">Regards,<br>MyHub Team</p>
        </td></tr>
      </table>
    </td></tr>
  </table>
</body>
</html>"""
    email = EmailMultiAlternatives(
        subject=subject,
        body=message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[user.email],
        cc=default_notification_cc(),
    )
    email.attach_alternative(html, "text/html")
    email.send(fail_silently=True)


class SuperAdminDashboardView(APIView):
    permission_classes = [IsSuperAdminRole]

    def get(self, request):
        organizations = Organization.objects.all()
        today = timezone.localdate()
        root = User.objects.filter(email__iexact=settings.ROOT_SUPER_ADMIN_EMAIL).first()
        data = {
            "total_organizations": organizations.count(),
            "active_organizations": organizations.filter(status=Organization.Status.ACTIVE).count(),
            "trial_organizations": organizations.filter(status=Organization.Status.TRIAL).count(),
            "suspended_organizations": organizations.filter(status=Organization.Status.SUSPENDED).count(),
            "total_users": User.objects.exclude(role=User.Role.SUPER_ADMIN).count(),
            "security": {
                "login_success_today": LoginAuditLog.objects.filter(status=LoginAuditLog.Status.SUCCESS, created_at__date=today).count(),
                "failed_logins_today": LoginAuditLog.objects.filter(status=LoginAuditLog.Status.FAILED, created_at__date=today).count(),
                "password_resets_today": LoginAuditLog.objects.filter(method=LoginAuditLog.Method.PASSWORD_RESET, status=LoginAuditLog.Status.SUCCESS, created_at__date=today).count(),
                "recent_failed_logins": list(LoginAuditLog.objects.filter(status=LoginAuditLog.Status.FAILED).values("email", "method", "failure_reason", "ip_address", "created_at")[:5]),
                "recent_admin_activities": list(AdminActivityLog.objects.values("actor_email", "action", "module", "target_label", "created_at")[:5]),
                "root_super_admin": {
                    "email": settings.ROOT_SUPER_ADMIN_EMAIL,
                    "is_active": bool(root and root.is_active),
                    "last_login": root.last_login if root else None,
                    "otp_login_enabled": bool(root and root.is_active),
                },
            },
        }
        return api_response(True, "Super admin dashboard fetched.", data)


class OrganizationListCreateView(ListCreateAPIView):
    permission_classes = [IsSuperAdminRole]
    serializer_class = OrganizationSerializer

    def get_queryset(self):
        admin_users = User.objects.filter(
            role__in=[User.Role.ORG_ADMIN, User.Role.ADMIN]
        ).order_by("id")
        queryset = Organization.objects.prefetch_related(
            Prefetch("users", queryset=admin_users, to_attr="admin_users")
        ).annotate(
            users_count=Count("users", distinct=True),
            employees_count=Count("users", filter=Q(users__role=User.Role.EMPLOYEE), distinct=True),
        )
        status = self.request.query_params.get("status")
        search = self.request.query_params.get("search")
        if status:
            queryset = queryset.filter(status=status)
        if search:
            queryset = queryset.filter(name__icontains=search) | queryset.filter(email__icontains=search)
        return queryset

    @transaction.atomic
    def perform_create(self, serializer):
        organization = serializer.save(created_by=self.request.user)
        password = make_temp_password()
        user = User.objects.create_user(
            email=organization.email,
            password=password,
            full_name=f"{organization.name} Admin",
            mobile=organization.phone,
            role=User.Role.ORG_ADMIN,
            organization=organization,
            must_reset_password=True,
            is_active=True,
        )
        send_org_credentials(user, password, organization)
        log_admin_activity(self.request, AdminActivityLog.Action.CREATE, "organizations", target=organization, description="Organization created")

    def list(self, request, *args, **kwargs):
        return paginated_api_response(self, self.get_queryset(), "Organizations fetched.")

    def create(self, request, *args, **kwargs):
        response = super().create(request, *args, **kwargs)
        return api_response(True, "Organization created and credentials sent.", response.data, 201)


class OrganizationDetailView(RetrieveUpdateDestroyAPIView):
    permission_classes = [IsSuperAdminRole]
    serializer_class = OrganizationSerializer
    queryset = Organization.objects.all()

    def retrieve(self, request, *args, **kwargs):
        return api_response(True, "Organization fetched.", self.get_serializer(self.get_object()).data)

    def update(self, request, *args, **kwargs):
        response = super().update(request, *args, **kwargs)
        log_admin_activity(request, AdminActivityLog.Action.UPDATE, "organizations", target=self.get_object(), description="Organization updated")
        return api_response(True, "Organization updated.", response.data)

    def destroy(self, request, *args, **kwargs):
        organization = self.get_object()
        organization.status = Organization.Status.SUSPENDED
        organization.save(update_fields=["status", "updated_at"])
        organization.users.update(is_active=False)
        log_admin_activity(request, AdminActivityLog.Action.SUSPEND, "organizations", target=organization, description="Organization suspended")
        return api_response(True, "Organization suspended.", None)
