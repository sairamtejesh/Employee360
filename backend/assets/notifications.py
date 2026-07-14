def notify_employee_asset_assigned(assignment):
    try:
        from projects.models import Notification

        Notification.objects.create(
            employee=assignment.employee,
            title="Company asset assigned",
            message=f"{assignment.asset.asset_name} ({assignment.asset.asset_code}) has been assigned to you.",
            notification_type=Notification.NotificationType.GENERAL,
        )
    except Exception:
        pass


def notify_admins_asset_event(assignment, title, message):
    try:
        from office_work_tracker.tenancy import admin_recipients_for_employee
        from projects.models import AdminNotification

        recipients = admin_recipients_for_employee(assignment.employee, "assets")
        AdminNotification.objects.bulk_create(
            [
                AdminNotification(
                    user=user,
                    title=title,
                    message=message,
                    notification_type=AdminNotification.NotificationType.GENERAL,
                )
                for user in recipients
            ]
        )
    except Exception:
        pass
