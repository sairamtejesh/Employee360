from django.conf import settings


def default_notification_cc():
    return [email for email in getattr(settings, "DEFAULT_NOTIFICATION_CC", []) if email]


def normalize_email_list(emails):
    cleaned = []
    seen = set()
    for email in emails or []:
        normalized = str(email).strip().lower()
        if normalized and normalized not in seen:
            cleaned.append(normalized)
            seen.add(normalized)
    return cleaned


def organization_notification_cc(organization):
    if organization:
        try:
            settings_obj = organization.daily_summary_settings
        except Exception:
            settings_obj = None
        if settings_obj:
            return normalize_email_list(settings_obj.cc_emails)
    return default_notification_cc()
