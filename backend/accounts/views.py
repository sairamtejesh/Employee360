from secrets import randbelow

from django.contrib.auth import authenticate, login as auth_login
from django.conf import settings
from django.core.cache import cache
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.generics import ListAPIView, ListCreateAPIView, RetrieveUpdateDestroyAPIView
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken

from .permissions import IsAdminUserRole
from office_work_tracker.pagination import paginated_api_response
from office_work_tracker.responses import api_response
from office_work_tracker.tenancy import scope_users_for_admin
from .models import AdminActivityLog, AdminOTPVerification, LoginAuditLog, PasswordResetOTP, User
from .models import GlobalSettings
from .security import ensure_builtin_myhub_admin, is_builtin_myhub_admin_email, log_admin_activity, log_login_event
from .serializers import (
    AdminLoginSerializer,
    AdminActivityLogSerializer,
    AdminOTPVerifySerializer,
    ChangeRequiredPasswordSerializer,
    GlobalSettingsSerializer,
    LoginAuditLogSerializer,
    PasswordResetRequestSerializer,
    PasswordResetSerializer,
    SubAdminSerializer,
    SuperAdminLoginSerializer,
    UserSerializer,
    validate_strong_password,
)


ADMIN_OTP_RESEND_SECONDS = 60
ADMIN_OTP_MAX_REQUESTS_PER_HOUR = 5
ADMIN_OTP_MAX_VERIFY_ATTEMPTS = 5


def token_payload_for(user):
    refresh = RefreshToken.for_user(user)
    return {
        "access": str(refresh.access_token),
        "refresh": str(refresh),
        "user": UserSerializer(user).data,
    }


def create_login_session(request, user, method):
    auth_login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    request.session["auth_method"] = method
    request.session["user_role"] = user.role
    request.session["login_at"] = timezone.now().isoformat()
    request.session.save()


def save_admin_otp(user, otp):
    verification = (
        AdminOTPVerification.objects.filter(user=user)
        .order_by("-created_at")
        .first()
    )
    if verification:
        verification.email = user.email
        verification.otp = otp
        verification.expires_at = AdminOTPVerification.expiry_time()
        verification.is_used = False
        verification.save(update_fields=["email", "otp", "expires_at", "is_used"])
        return verification
    return AdminOTPVerification.objects.create(
        user=user,
        email=user.email,
        otp=otp,
        expires_at=AdminOTPVerification.expiry_time(),
    )


def default_login_otp():
    return getattr(settings, "DEFAULT_LOGIN_OTP", getattr(settings, "DEFAULT_EMPLOYEE_OTP", "123456"))


def real_login_otp_enabled():
    return GlobalSettings.real_otp_enabled()


def generate_random_otp():
    return f"{randbelow(1000000):06d}"


def generate_admin_otp():
    if not real_login_otp_enabled():
        return default_login_otp()
    return generate_random_otp()


def admin_throttle_key(prefix, identifier):
    return f"employee360:admin:{prefix}:{identifier}"


def increment_cache_counter(key, timeout):
    if cache.add(key, 0, timeout):
        return cache.incr(key)
    try:
        return cache.incr(key)
    except ValueError:
        cache.set(key, 1, timeout)
        return 1


def admin_otp_email_html(otp):
    return f"""<!DOCTYPE html>
<html lang="en">
<body style="margin:0;padding:0;background:#f4f6f9;font-family:Arial,Helvetica,sans-serif;">
  <table width="100%" cellpadding="0" cellspacing="0" style="background:#f4f6f9;padding:30px 0;">
    <tr><td align="center">
      <table width="600" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:10px;overflow:hidden;">
        <tr><td align="center" style="background:#0f172a;padding:25px;"><h1 style="color:#ffffff;margin:0;font-size:28px;">MyHub Admin</h1></td></tr>
        <tr><td style="padding:40px 30px;">
          <h2 style="margin-top:0;color:#333333;">Login Verification</h2>
          <p style="font-size:16px;line-height:1.6;color:#555555;">Use this one-time password to sign in to the admin panel.</p>
          <div style="text-align:center;margin:30px 0;"><span style="display:inline-block;padding:15px 30px;background:#eef4ff;border:2px dashed #2563eb;border-radius:8px;font-size:32px;font-weight:bold;letter-spacing:6px;color:#2563eb;">{otp}</span></div>
          <p style="font-size:15px;color:#555555;">This OTP is valid for <strong>10 minutes</strong>.</p>
          <p style="font-size:15px;color:#555555;">If you did not request this login, you can ignore this email.</p>
        </td></tr>
      </table>
    </td></tr>
  </table>
</body>
</html>"""


def send_admin_otp_email(user, otp):
    subject = "MyHub Admin Login OTP"
    text_body = (
        "Use this one-time password to sign in to the MyHub admin panel.\n\n"
        f"Your OTP is {otp}.\n\n"
        "This OTP is valid for 10 minutes.\n"
        "If you did not request this login, you can ignore this email."
    )
    message = EmailMultiAlternatives(subject, text_body, settings.DEFAULT_FROM_EMAIL, [user.email])
    message.attach_alternative(admin_otp_email_html(otp), "text/html")
    message.send(fail_silently=False)


def send_otp_email(user, otp, subject, heading, body):
    html = admin_otp_email_html(otp).replace("MyHub Admin", heading).replace("Login Verification", heading).replace("Use this one-time password to sign in to the admin panel.", body)
    text_body = f"{body}\n\nYour OTP is {otp}.\n\nThis OTP is valid for 10 minutes."
    message = EmailMultiAlternatives(subject, text_body, settings.DEFAULT_FROM_EMAIL, [user.email])
    message.attach_alternative(html, "text/html")
    message.send(fail_silently=True)


def generic_password_reset_message():
    return api_response(True, "If the email exists, a reset OTP has been sent.", None)


class AdminLoginView(APIView):
    authentication_classes = []
    permission_classes = []
    throttle_scope = "auth_otp"

    def post(self, request):
        serializer = AdminLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].strip().lower()
        if is_builtin_myhub_admin_email(email):
            ensure_builtin_myhub_admin()
        user = User.objects.filter(email__iexact=email).first()
        if not user or user.role not in {User.Role.ADMIN, User.Role.ORG_ADMIN, User.Role.SUB_ADMIN} or not user.is_active:
            log_login_event(request, LoginAuditLog.Method.OTP, LoginAuditLog.Status.FAILED, user=user, email=email, failure_reason="invalid_admin_email")
            return api_response(False, "Invalid admin email.", None, 401)

        cooldown_key = admin_throttle_key("otp-cooldown", user.id)
        if cache.get(cooldown_key):
            log_login_event(request, LoginAuditLog.Method.OTP, LoginAuditLog.Status.FAILED, user=user, email=email, failure_reason="otp_cooldown")
            return api_response(
                False,
                f"Please wait {ADMIN_OTP_RESEND_SECONDS} seconds before requesting another OTP.",
                {"retry_after_seconds": ADMIN_OTP_RESEND_SECONDS},
                429,
            )

        hourly_key = admin_throttle_key("otp-hourly", user.id)
        if increment_cache_counter(hourly_key, 60 * 60) > ADMIN_OTP_MAX_REQUESTS_PER_HOUR:
            log_login_event(request, LoginAuditLog.Method.OTP, LoginAuditLog.Status.FAILED, user=user, email=email, failure_reason="otp_hourly_limit")
            return api_response(False, "Too many OTP requests. Please try again later.", None, 429)

        otp = generate_admin_otp()
        save_admin_otp(user, otp)
        if real_login_otp_enabled():
            try:
                send_admin_otp_email(user, otp)
            except Exception:
                log_login_event(request, LoginAuditLog.Method.OTP, LoginAuditLog.Status.FAILED, user=user, email=email, failure_reason="otp_email_failed")
                return api_response(False, "Could not send OTP. Please try again.", None, 500)
        cache.set(cooldown_key, True, ADMIN_OTP_RESEND_SECONDS)
        cache.delete(admin_throttle_key("otp-verify", user.id))
        log_login_event(request, LoginAuditLog.Method.OTP, LoginAuditLog.Status.SUCCESS, user=user, email=email, metadata={"event": "admin_otp_requested"})
        return api_response(
            True,
            "OTP sent to admin email." if real_login_otp_enabled() else "Default OTP is enabled.",
            {"email": user.email, "resend_after_seconds": ADMIN_OTP_RESEND_SECONDS},
        )


class AdminOTPVerifyView(APIView):
    authentication_classes = []
    permission_classes = []
    throttle_scope = "auth_otp"

    def post(self, request):
        serializer = AdminOTPVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].strip().lower()
        otp = serializer.validated_data["otp"]
        if is_builtin_myhub_admin_email(email):
            ensure_builtin_myhub_admin()
        user = User.objects.filter(email__iexact=email).first()
        if not user or user.role not in {User.Role.ADMIN, User.Role.ORG_ADMIN, User.Role.SUB_ADMIN} or not user.is_active:
            log_login_event(request, LoginAuditLog.Method.OTP, LoginAuditLog.Status.FAILED, user=user, email=email, failure_reason="admin_cannot_login")
            return api_response(False, "Admin cannot login.", None, 403)

        attempts_key = admin_throttle_key("otp-verify", user.id)
        if increment_cache_counter(attempts_key, 10 * 60) > ADMIN_OTP_MAX_VERIFY_ATTEMPTS:
            AdminOTPVerification.objects.filter(user=user, is_used=False).update(is_used=True)
            log_login_event(request, LoginAuditLog.Method.OTP, LoginAuditLog.Status.FAILED, user=user, email=email, failure_reason="too_many_attempts")
            return api_response(False, "Too many incorrect OTP attempts. Please request a new OTP.", None, 429)

        verification = (
            AdminOTPVerification.objects.filter(user=user, otp=otp, is_used=False)
            .order_by("-created_at")
            .first()
        )
        if not verification or verification.is_expired:
            log_login_event(request, LoginAuditLog.Method.OTP, LoginAuditLog.Status.FAILED, user=user, email=email, failure_reason="invalid_or_expired_otp")
            return api_response(False, "Invalid or expired OTP.", None, 400)
        verification.is_used = True
        verification.save(update_fields=["is_used"])
        cache.delete(attempts_key)
        create_login_session(request, user, "admin_otp")
        log_login_event(request, LoginAuditLog.Method.OTP, LoginAuditLog.Status.SUCCESS, user=user, email=email)
        log_admin_activity(request, AdminActivityLog.Action.LOGIN, "security", target=user, description="Admin OTP login")
        return api_response(True, "Login successful.", token_payload_for(user))


class SuperAdminLoginView(APIView):
    authentication_classes = []
    permission_classes = []
    throttle_scope = "auth"

    def post(self, request):
        serializer = SuperAdminLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = authenticate(
            request,
            email=serializer.validated_data["email"],
            password=serializer.validated_data["password"],
        )
        if not user or user.role != User.Role.SUPER_ADMIN or not user.is_active:
            log_login_event(request, LoginAuditLog.Method.PASSWORD, LoginAuditLog.Status.FAILED, email=serializer.validated_data["email"], failure_reason="invalid_super_admin_credentials")
            return api_response(False, "Invalid super admin credentials.", None, 401)
        create_login_session(request, user, "super_admin_password")
        log_login_event(request, LoginAuditLog.Method.PASSWORD, LoginAuditLog.Status.SUCCESS, user=user, email=user.email)
        log_admin_activity(request, AdminActivityLog.Action.LOGIN, "security", target=user, description="Super admin password login")
        return api_response(True, "Login successful.", token_payload_for(user))


class SuperAdminOTPRequestView(APIView):
    authentication_classes = []
    permission_classes = []
    throttle_scope = "auth_otp"

    def post(self, request):
        serializer = AdminLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].strip().lower()
        if email != settings.ROOT_SUPER_ADMIN_EMAIL:
            log_login_event(request, LoginAuditLog.Method.OTP, LoginAuditLog.Status.FAILED, email=email, failure_reason="not_root_super_admin")
            return api_response(False, "Super admin OTP is available only for the root super admin.", None, 403)
        user = User.objects.filter(email__iexact=email, role=User.Role.SUPER_ADMIN, is_active=True).first()
        if not user:
            log_login_event(request, LoginAuditLog.Method.OTP, LoginAuditLog.Status.FAILED, email=email, failure_reason="root_user_missing")
            return api_response(False, "Root super admin is not configured.", None, 403)
        cooldown_key = admin_throttle_key("root-otp-cooldown", user.id)
        if cache.get(cooldown_key):
            return api_response(False, f"Please wait {ADMIN_OTP_RESEND_SECONDS} seconds before requesting another OTP.", {"retry_after_seconds": ADMIN_OTP_RESEND_SECONDS}, 429)
        hourly_key = admin_throttle_key("root-otp-hourly", user.id)
        if increment_cache_counter(hourly_key, 60 * 60) > ADMIN_OTP_MAX_REQUESTS_PER_HOUR:
            return api_response(False, "Too many OTP requests. Please try again later.", None, 429)
        otp = generate_admin_otp()
        save_admin_otp(user, otp)
        if real_login_otp_enabled():
            send_otp_email(user, otp, "MyHub Root Super Admin OTP", "Root Super Admin Verification", "Use this one-time password to sign in to the MyHub platform console.")
        cache.set(cooldown_key, True, ADMIN_OTP_RESEND_SECONDS)
        cache.delete(admin_throttle_key("root-otp-verify", user.id))
        log_login_event(request, LoginAuditLog.Method.OTP, LoginAuditLog.Status.SUCCESS, user=user, email=email, metadata={"event": "root_otp_requested"})
        return api_response(True, "OTP sent to root super admin email." if real_login_otp_enabled() else "Default OTP is enabled.", {"email": user.email, "resend_after_seconds": ADMIN_OTP_RESEND_SECONDS})


class SuperAdminOTPVerifyView(APIView):
    authentication_classes = []
    permission_classes = []
    throttle_scope = "auth_otp"

    def post(self, request):
        serializer = AdminOTPVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].strip().lower()
        otp = serializer.validated_data["otp"]
        if email != settings.ROOT_SUPER_ADMIN_EMAIL:
            log_login_event(request, LoginAuditLog.Method.OTP, LoginAuditLog.Status.FAILED, email=email, failure_reason="not_root_super_admin")
            return api_response(False, "Super admin OTP is available only for the root super admin.", None, 403)
        user = User.objects.filter(email__iexact=email, role=User.Role.SUPER_ADMIN, is_active=True).first()
        if not user:
            log_login_event(request, LoginAuditLog.Method.OTP, LoginAuditLog.Status.FAILED, email=email, failure_reason="root_user_missing")
            return api_response(False, "Root super admin is not configured.", None, 403)
        attempts_key = admin_throttle_key("root-otp-verify", user.id)
        if increment_cache_counter(attempts_key, 10 * 60) > ADMIN_OTP_MAX_VERIFY_ATTEMPTS:
            AdminOTPVerification.objects.filter(user=user, is_used=False).update(is_used=True)
            return api_response(False, "Too many incorrect OTP attempts. Please request a new OTP.", None, 429)
        verification = AdminOTPVerification.objects.filter(user=user, otp=otp, is_used=False).order_by("-created_at").first()
        if not verification or verification.is_expired:
            log_login_event(request, LoginAuditLog.Method.OTP, LoginAuditLog.Status.FAILED, user=user, email=email, failure_reason="invalid_or_expired_otp")
            return api_response(False, "Invalid or expired OTP.", None, 400)
        verification.is_used = True
        verification.save(update_fields=["is_used"])
        cache.delete(attempts_key)
        create_login_session(request, user, "root_super_admin_otp")
        log_login_event(request, LoginAuditLog.Method.OTP, LoginAuditLog.Status.SUCCESS, user=user, email=email)
        log_admin_activity(request, AdminActivityLog.Action.LOGIN, "security", target=user, description="Root super admin OTP login")
        return api_response(True, "Login successful.", token_payload_for(user))


class PasswordForgotView(APIView):
    authentication_classes = []
    permission_classes = []
    throttle_scope = "password_reset"

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].strip().lower()
        throttle_key = admin_throttle_key("password-forgot", email)
        if increment_cache_counter(throttle_key, 60 * 60) > ADMIN_OTP_MAX_REQUESTS_PER_HOUR:
            return generic_password_reset_message()
        user = User.objects.filter(email__iexact=email, is_active=True).first()
        if user:
            otp = generate_random_otp()
            PasswordResetOTP.objects.filter(user=user, is_used=False).update(is_used=True)
            PasswordResetOTP.objects.create(user=user, email=user.email, otp=otp, expires_at=PasswordResetOTP.expiry_time())
            send_otp_email(user, otp, "MyHub Password Reset OTP", "Password Reset", "Use this one-time password to reset your MyHub password.")
            log_login_event(request, LoginAuditLog.Method.PASSWORD_RESET, LoginAuditLog.Status.SUCCESS, user=user, email=email, metadata={"event": "password_reset_requested"})
        else:
            log_login_event(request, LoginAuditLog.Method.PASSWORD_RESET, LoginAuditLog.Status.FAILED, email=email, failure_reason="unknown_email")
        return generic_password_reset_message()


class PasswordResetView(APIView):
    authentication_classes = []
    permission_classes = []
    throttle_scope = "password_reset"

    def post(self, request):
        serializer = PasswordResetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].strip().lower()
        user = User.objects.filter(email__iexact=email, is_active=True).first()
        if not user:
            log_login_event(request, LoginAuditLog.Method.PASSWORD_RESET, LoginAuditLog.Status.FAILED, email=email, failure_reason="unknown_email")
            return api_response(False, "Invalid or expired OTP.", None, 400)
        try:
            validate_strong_password(serializer.validated_data["new_password"], serializer.validated_data["confirm_password"], email, user)
        except Exception as exc:
            log_login_event(request, LoginAuditLog.Method.PASSWORD_RESET, LoginAuditLog.Status.FAILED, user=user, email=email, failure_reason="weak_password")
            return api_response(False, str(exc), None, 400)
        verification = PasswordResetOTP.objects.filter(user=user, otp=serializer.validated_data["otp"], is_used=False).order_by("-created_at").first()
        if not verification or verification.is_expired:
            log_login_event(request, LoginAuditLog.Method.PASSWORD_RESET, LoginAuditLog.Status.FAILED, user=user, email=email, failure_reason="invalid_or_expired_otp")
            return api_response(False, "Invalid or expired OTP.", None, 400)
        user.set_password(serializer.validated_data["new_password"])
        user.must_reset_password = False
        user.save(update_fields=["password", "must_reset_password", "updated_at"])
        PasswordResetOTP.objects.filter(user=user, is_used=False).update(is_used=True)
        log_login_event(request, LoginAuditLog.Method.PASSWORD_RESET, LoginAuditLog.Status.SUCCESS, user=user, email=email)
        log_admin_activity(request, AdminActivityLog.Action.PASSWORD_RESET, "security", target=user, description="Password reset completed")
        return api_response(True, "Password reset successful.", None)


class ChangeRequiredPasswordView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = ChangeRequiredPasswordSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        request.user.set_password(serializer.validated_data["new_password"])
        request.user.must_reset_password = False
        request.user.save(update_fields=["password", "must_reset_password", "updated_at"])
        log_login_event(request, LoginAuditLog.Method.FORCE_PASSWORD_RESET, LoginAuditLog.Status.SUCCESS, user=request.user, email=request.user.email)
        log_admin_activity(request, AdminActivityLog.Action.PASSWORD_RESET, "security", target=request.user, description="Required password reset completed")
        return api_response(True, "Password changed.", token_payload_for(request.user))


class ProfileView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return api_response(True, "Profile fetched.", UserSerializer(request.user).data)


class GlobalSettingsView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "global_settings"

    def get(self, request):
        return api_response(True, "Global settings fetched.", GlobalSettingsSerializer(GlobalSettings.get_solo()).data)

    def put(self, request):
        settings_obj = GlobalSettings.get_solo()
        serializer = GlobalSettingsSerializer(settings_obj, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save(updated_by=request.user)
        log_admin_activity(request, AdminActivityLog.Action.UPDATE, "settings", target=settings_obj, description="Global settings updated")
        return api_response(True, "Global settings saved.", serializer.data)


class RefreshTokenView(APIView):
    authentication_classes = []
    permission_classes = []
    throttle_scope = "auth"

    def post(self, request):
        serializer = TokenRefreshSerializer(data=request.data)
        try:
            serializer.is_valid(raise_exception=True)
        except TokenError:
            log_login_event(request, LoginAuditLog.Method.TOKEN_REFRESH, LoginAuditLog.Status.FAILED, failure_reason="invalid_refresh")
            return api_response(False, "Refresh token is invalid or expired.", None, 401)
        return api_response(True, "Token refreshed.", serializer.validated_data)


class LoginAuditListView(ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = LoginAuditLogSerializer

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if request.path.startswith("/api/super-admin/") and request.user.role != User.Role.SUPER_ADMIN:
            self.permission_denied(request, message="Only super admins can access platform security logs.")

    def get_queryset(self):
        user = self.request.user
        queryset = LoginAuditLog.objects.select_related("user", "user__organization")
        if user.role != User.Role.SUPER_ADMIN:
            if user.role == User.Role.SUB_ADMIN and not set(user.permitted_screens or []).intersection({"security", "activity_logs"}):
                return LoginAuditLog.objects.none()
            queryset = queryset.filter(user__organization=user.organization)
        for field in ["email", "role", "method", "status"]:
            value = self.request.query_params.get(field)
            if value:
                queryset = queryset.filter(**{f"{field}__iexact": value})
        search = self.request.query_params.get("search")
        if search:
            queryset = queryset.filter(Q(email__icontains=search) | Q(failure_reason__icontains=search) | Q(user_agent__icontains=search))
        date_from = self.request.query_params.get("date_from")
        date_to = self.request.query_params.get("date_to")
        if date_from:
            queryset = queryset.filter(created_at__date__gte=date_from)
        if date_to:
            queryset = queryset.filter(created_at__date__lte=date_to)
        return queryset

    def list(self, request, *args, **kwargs):
        return paginated_api_response(self, self.get_queryset(), "Login audit logs fetched.")


class AdminActivityLogListView(ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = AdminActivityLogSerializer

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if request.path.startswith("/api/super-admin/") and request.user.role != User.Role.SUPER_ADMIN:
            self.permission_denied(request, message="Only super admins can access platform activity logs.")

    def get_queryset(self):
        user = self.request.user
        queryset = AdminActivityLog.objects.select_related("actor", "organization")
        if user.role != User.Role.SUPER_ADMIN:
            if user.role == User.Role.SUB_ADMIN and not set(user.permitted_screens or []).intersection({"security", "activity_logs"}):
                return AdminActivityLog.objects.none()
            queryset = queryset.filter(organization=user.organization)
        for field in ["actor_email", "actor_role", "action", "module"]:
            value = self.request.query_params.get(field)
            if value:
                queryset = queryset.filter(**{f"{field}__iexact": value})
        organization = self.request.query_params.get("organization")
        if organization and user.role == User.Role.SUPER_ADMIN:
            queryset = queryset.filter(organization_id=organization)
        search = self.request.query_params.get("search")
        if search:
            queryset = queryset.filter(Q(actor_email__icontains=search) | Q(target_label__icontains=search) | Q(description__icontains=search))
        date_from = self.request.query_params.get("date_from")
        date_to = self.request.query_params.get("date_to")
        if date_from:
            queryset = queryset.filter(created_at__date__gte=date_from)
        if date_to:
            queryset = queryset.filter(created_at__date__lte=date_to)
        return queryset

    def list(self, request, *args, **kwargs):
        return paginated_api_response(self, self.get_queryset(), "Admin activity logs fetched.")


class SubAdminListCreateView(ListCreateAPIView):
    permission_classes = [IsAdminUserRole]
    serializer_class = SubAdminSerializer
    required_admin_screen = "sub_admins"

    def get_queryset(self):
        queryset = scope_users_for_admin(
            User.objects.filter(role__in=[User.Role.ADMIN, User.Role.SUB_ADMIN]),
            self.request.user,
        ).order_by("-created_at")
        search = self.request.query_params.get("search")
        active = self.request.query_params.get("active")
        if search:
            queryset = queryset.filter(Q(full_name__icontains=search) | Q(email__icontains=search))
        if active in {"true", "false"}:
            queryset = queryset.filter(is_active=(active == "true"))
        return queryset

    def list(self, request, *args, **kwargs):
        return paginated_api_response(self, self.get_queryset(), "Sub admins fetched.")

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return api_response(True, "Sub admin created.", self.get_serializer(serializer.save()).data, 201)


class SubAdminDetailView(RetrieveUpdateDestroyAPIView):
    permission_classes = [IsAdminUserRole]
    serializer_class = SubAdminSerializer
    required_admin_screen = "sub_admins"

    def get_queryset(self):
        return scope_users_for_admin(User.objects.filter(role__in=[User.Role.ADMIN, User.Role.SUB_ADMIN]), self.request.user)

    def retrieve(self, request, *args, **kwargs):
        return api_response(True, "Sub admin fetched.", self.get_serializer(self.get_object()).data)

    def update(self, request, *args, **kwargs):
        serializer = self.get_serializer(self.get_object(), data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        return api_response(True, "Sub admin updated.", self.get_serializer(serializer.save()).data)

    def destroy(self, request, *args, **kwargs):
        sub_admin = self.get_object()
        with transaction.atomic():
            sub_admin.assigned_tasks.all().delete()
            sub_admin.delete()
        return api_response(True, "Sub admin permanently deleted.", None)
