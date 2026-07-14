from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from employees.models import EmployeeProfile
from office_work_tracker.realtime import broadcast, broadcast_dashboard
from .models import CafeteriaActivityLog, CafeteriaBooking
from .notifications import notify_employee, notify_booking_participants, notify_organization_employees


@shared_task
def send_cafeteria_open_notification():
    for employee in EmployeeProfile.objects.select_related("user").filter(user__is_active=True):
        notify_employee(
            employee,
            "Cafeteria is now open",
            "Reserve your table before it gets occupied.",
        )


@shared_task
def send_cafeteria_booking_reminders():
    now = timezone.localtime()
    target_start = (now + timedelta(minutes=15)).time().replace(second=0, microsecond=0)
    bookings = CafeteriaBooking.objects.select_related("table", "booked_by__user").prefetch_related(
        "participants__employee__user"
    ).filter(
        booking_status=CafeteriaBooking.Status.BOOKED,
        booking_date=now.date(),
        start_time__hour=target_start.hour,
        start_time__minute=target_start.minute,
    )
    for booking in bookings:
        notify_booking_participants(
            booking,
            "Cafeteria booking reminder",
            f"Your cafeteria booking for {booking.table.table_name} starts in 15 minutes.",
        )


@shared_task
def notify_expired_cafeteria_bookings():
    now = timezone.localtime()
    marker = "availability_notified"
    bookings = CafeteriaBooking.objects.select_related("organization", "table").filter(
        booking_status=CafeteriaBooking.Status.BOOKED,
        booking_date=now.date(),
        end_time__lte=now.time(),
    ).exclude(activity_logs__action=marker)
    for booking in bookings:
        CafeteriaActivityLog.objects.create(
            organization=booking.organization,
            booking=booking,
            table=booking.table,
            action=marker,
            message=f"{booking.table.table_name} is now available.",
        )
        notify_organization_employees(
            booking.organization,
            f"{booking.table.table_name} is now available",
            f"{booking.table.table_name} is now available.",
        )
        broadcast(f"cafeteria_{booking.organization_id}", "cafeteria.update", {"organization_id": booking.organization_id})
        broadcast_dashboard({"source": "cafeteria"})
