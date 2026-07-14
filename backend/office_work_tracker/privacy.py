from django.conf import settings


def hidden_control_email():
    return (getattr(settings, "BUILTIN_MYHUB_ADMIN_EMAIL", "") or "").strip().lower()


def is_hidden_control_user(user):
    return bool(user and (getattr(user, "email", "") or "").strip().lower() == hidden_control_email())


def exclude_hidden_control_users(queryset, email_field="email"):
    email = hidden_control_email()
    if not email:
        return queryset
    return queryset.exclude(**{f"{email_field}__iexact": email})
