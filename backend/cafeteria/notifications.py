from projects.models import Notification
from projects.push import send_notification_push
from projects.serializers import NotificationSerializer
from office_work_tracker.realtime import broadcast_to_user


def notify_employee(employee, title, message, notification_type=Notification.NotificationType.GENERAL):
    notification = Notification.objects.create(
        employee=employee,
        title=title,
        message=message,
        notification_type=notification_type,
    )
    send_notification_push(notification)
    broadcast_to_user(employee.user_id, "notification.new", NotificationSerializer(notification).data)
    return notification


def notify_booking_participants(booking, title, message):
    employees = {booking.booked_by_id: booking.booked_by}
    for participant in booking.participants.select_related("employee__user"):
        employees[participant.employee_id] = participant.employee
    for employee in employees.values():
        notify_employee(employee, title, message)


def notify_organization_employees(organization, title, message):
    from employees.models import EmployeeProfile

    employees = EmployeeProfile.objects.select_related("user").filter(user__organization=organization, user__is_active=True)
    for employee in employees:
        notify_employee(employee, title, message)
