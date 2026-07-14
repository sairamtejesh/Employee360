from datetime import datetime

from celery import shared_task
from django.utils import timezone

from projects.models import Notification

from .models import AttendanceEvent, AttendanceRecord


def finalize_record(record, check_out_at):
    policy = record.policy
    minutes = max(int((check_out_at - record.check_in_at).total_seconds() // 60), 0)
    if minutes >= policy.minimum_work_minutes:
        status = AttendanceRecord.Status.LATE if record.is_late else AttendanceRecord.Status.PRESENT
    elif minutes >= policy.half_day_minutes:
        status = AttendanceRecord.Status.HALF_DAY
    else:
        status = AttendanceRecord.Status.ABSENT
    record.check_out_at = check_out_at
    record.gross_work_minutes = minutes
    record.net_work_minutes = minutes
    record.attendance_status = status
    record.save(update_fields=["check_out_at", "gross_work_minutes", "net_work_minutes", "attendance_status", "updated_at"])
    AttendanceEvent.objects.create(
        attendance=record,
        employee=record.employee,
        event_type=AttendanceEvent.EventType.CHECK_OUT,
        method=AttendanceRecord.Method.API,
        occurred_at=check_out_at,
        metadata={"automatic": True, "status": status},
    )


@shared_task
def process_attendance_automation():
    now = timezone.now()
    today = timezone.localdate(now)
    processed = 0
    open_records = AttendanceRecord.objects.select_related("policy", "employee__user").filter(check_out_at__isnull=True)
    for record in open_records:
        if record.date < today:
            record.attendance_status = AttendanceRecord.Status.INCOMPLETE
            record.save(update_fields=["attendance_status", "updated_at"])
            Notification.objects.get_or_create(
                employee=record.employee,
                title="Missing attendance checkout",
                message=f"No checkout was recorded for {record.date}. Submit a regularization request.",
                notification_type=Notification.NotificationType.GENERAL,
            )
            processed += 1
            continue
        if record.policy.auto_checkout_time:
            auto_checkout = timezone.make_aware(datetime.combine(today, record.policy.auto_checkout_time))
            if now >= auto_checkout:
                finalize_record(record, auto_checkout)
                Notification.objects.get_or_create(
                    employee=record.employee,
                    title="Attendance auto-checkout",
                    message=f"Your attendance was automatically checked out at {record.policy.auto_checkout_time.strftime('%I:%M %p')}.",
                    notification_type=Notification.NotificationType.GENERAL,
                )
                processed += 1
    return processed
