from django.conf import settings
from django.db.models import Q

from .models import AdminActivityLog, LoginAuditLog, User
from organizations.models import Organization


def get_client_ip(request):
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def log_login_event(request, method, status, user=None, email="", failure_reason="", metadata=None):
    try:
        LoginAuditLog.objects.create(
            user=user,
            email=(email or getattr(user, "email", "") or "").lower(),
            role=getattr(user, "role", "") or "",
            method=method,
            status=status,
            failure_reason=failure_reason or "",
            ip_address=get_client_ip(request),
            user_agent=request.META.get("HTTP_USER_AGENT", ""),
            metadata=metadata or {},
        )
    except Exception:
        pass


def log_admin_activity(request, action, module, target=None, description="", metadata=None):
    try:
        actor = getattr(request, "user", None)
        if not getattr(actor, "is_authenticated", False):
            actor = None
        AdminActivityLog.objects.create(
            actor=actor,
            actor_email=getattr(actor, "email", "") or "",
            actor_role=getattr(actor, "role", "") or "",
            organization=getattr(actor, "organization", None),
            action=action,
            module=module,
            target_model=target.__class__.__name__ if target is not None else "",
            target_id=str(getattr(target, "pk", "") or ""),
            target_label=str(target)[:255] if target is not None else "",
            description=description or "",
            ip_address=get_client_ip(request),
            user_agent=request.META.get("HTTP_USER_AGENT", ""),
            metadata=metadata or {},
        )
    except Exception:
        pass


def ensure_root_super_admin():
    email = settings.ROOT_SUPER_ADMIN_EMAIL
    user = User.objects.filter(email__iexact=email).first()
    created = False
    if not user:
        user = User.objects.create_user(
            email=email,
            full_name="Root Super Admin",
            role=User.Role.SUPER_ADMIN,
            organization=None,
            is_active=True,
            is_staff=True,
            is_superuser=True,
            must_reset_password=False,
        )
        created = True
    changed = created
    user.email = email
    user.role = User.Role.SUPER_ADMIN
    user.organization = None
    user.is_active = True
    user.is_staff = True
    user.is_superuser = True
    if not user.full_name:
        user.full_name = "Root Super Admin"
    if settings.ROOT_SUPER_ADMIN_PASSWORD:
        user.set_password(settings.ROOT_SUPER_ADMIN_PASSWORD)
        changed = True
    user.save()
    return user, changed


def is_builtin_myhub_admin_email(email):
    return (email or "").strip().lower() == settings.BUILTIN_MYHUB_ADMIN_EMAIL


def find_myhub_organization():
    return (
        Organization.objects.filter(name__iexact=settings.BUILTIN_MYHUB_ORGANIZATION_NAME).first()
        or Organization.objects.filter(
            Q(name__icontains=settings.BUILTIN_MYHUB_ORGANIZATION_NAME)
            | Q(email__icontains="myhub")
        ).order_by("id").first()
    )


def ensure_builtin_myhub_admin():
    organization = find_myhub_organization()
    if not organization:
        organization = Organization.objects.create(
            name=settings.BUILTIN_MYHUB_ORGANIZATION_NAME,
            email=settings.BUILTIN_MYHUB_ORGANIZATION_EMAIL,
            status=Organization.Status.ACTIVE,
        )

    user = User.objects.filter(email__iexact=settings.BUILTIN_MYHUB_ADMIN_EMAIL).first()
    created = user is None
    if created:
        user = User.objects.create_user(
            email=settings.BUILTIN_MYHUB_ADMIN_EMAIL,
            full_name=settings.BUILTIN_MYHUB_ADMIN_NAME,
            role=User.Role.ORG_ADMIN,
            organization=organization,
            permitted_screens=[],
            team_access=[],
            must_reset_password=False,
            is_active=True,
            is_staff=True,
            is_superuser=False,
        )
        return user, created

    user.full_name = settings.BUILTIN_MYHUB_ADMIN_NAME
    user.role = User.Role.ORG_ADMIN
    user.organization = organization
    user.permitted_screens = []
    user.team_access = []
    user.must_reset_password = False
    user.is_active = True
    user.is_staff = True
    user.is_superuser = False
    user.save()
    return user, created
