from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from office_work_tracker.realtime import broadcast_presence
from .models import EmployeeProfile
from .serializers import EmployeeListSerializer


@shared_task
def expire_stale_presence():
    cutoff = timezone.now() - timedelta(minutes=2)
    stale_employees = list(
        EmployeeProfile.objects.select_related("user").filter(
            user__is_active=True,
            presence_status__in=[
                EmployeeProfile.PresenceStatus.ONLINE,
                EmployeeProfile.PresenceStatus.AWAY,
                EmployeeProfile.PresenceStatus.BUSY,
            ],
            last_active_at__lt=cutoff,
        )
    )
    for employee in stale_employees:
        employee.presence_status = EmployeeProfile.PresenceStatus.OFFLINE
        employee.active_since = None
        employee.save(update_fields=["presence_status", "active_since", "updated_at"])
        broadcast_presence(EmployeeListSerializer(employee).data)
    return len(stale_employees)
