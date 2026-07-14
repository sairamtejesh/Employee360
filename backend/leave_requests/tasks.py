from celery import shared_task
from django.utils import timezone

from employees.models import EmployeeProfile
from .services import leave_year_start_for_date, recompute_leave_ledger


@shared_task
def process_monthly_leave_credits():
    today = timezone.localdate()
    leave_year_start = leave_year_start_for_date(today)
    employee_ids = EmployeeProfile.objects.filter(user__is_active=True).values_list("id", flat=True)
    for employee_id in employee_ids.iterator():
        employee = EmployeeProfile.objects.get(id=employee_id)
        recompute_leave_ledger(employee, leave_year_start, through_date=today)
    return {"processed": employee_ids.count(), "leave_year_start": leave_year_start}
