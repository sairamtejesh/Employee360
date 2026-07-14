from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal

from django.utils import timezone

from employees.models import EmployeeProfile
from .models import EmployeeLeaveBalance, LeaveBalanceAuditLog, LeaveRequest, MonthlyLeaveLedger

DEFAULT_ANNUAL_LEAVE_DAYS = 24
MONTHLY_LEAVE_CREDIT = Decimal("2.00")
LEAVE_YEAR_START_MONTH = 4


def decimal_days(value):
    return Decimal(str(value or 0)).quantize(Decimal("0.01"))


def leave_year_start_for_date(target_date=None):
    current = target_date or timezone.localdate()
    return current.year if current.month >= LEAVE_YEAR_START_MONTH else current.year - 1


def leave_year_bounds(leave_year_start):
    start = date(int(leave_year_start), LEAVE_YEAR_START_MONTH, 1)
    end = date(int(leave_year_start) + 1, LEAVE_YEAR_START_MONTH, 1) - timedelta(days=1)
    return start, end


def iter_leave_year_months(leave_year_start):
    for offset in range(12):
        month_number = ((LEAVE_YEAR_START_MONTH - 1 + offset) % 12) + 1
        year = int(leave_year_start) if month_number >= LEAVE_YEAR_START_MONTH else int(leave_year_start) + 1
        yield month_number, date(year, month_number, 1)


def month_end(month_start):
    return month_start.replace(day=monthrange(month_start.year, month_start.month)[1])


def employee_probation_completed(employee, on_date=None):
    current = on_date or timezone.localdate()
    if employee.probation_end_date:
        return employee.probation_end_date <= current
    return bool(employee.is_employee_probation_completed)


def eligible_for_monthly_credit(employee, month_start):
    if employee.probation_end_date:
        return employee.probation_end_date <= month_end(month_start)
    return bool(employee.is_employee_probation_completed)


def eligible_from(employee):
    if employee.probation_end_date:
        return employee.probation_end_date
    if employee.is_employee_probation_completed:
        return employee.joining_date
    return None


def is_lop_leave_request(leave_request):
    return leave_request.request_type == LeaveRequest.RequestType.LEAVE and decimal_days(leave_request.lop_days) >= decimal_days(leave_request.total_days)


def leave_days_in_range(leave_request, start_date, end_date):
    overlap_start = max(leave_request.start_date, start_date)
    overlap_end = min(leave_request.end_date, end_date)
    if overlap_start > overlap_end:
        return 0
    return (overlap_end - overlap_start).days + 1


def approved_request_for_date(employee, date=None):
    current_date = date or timezone.localdate()
    return (
        LeaveRequest.objects.filter(
            employee=employee,
            status=LeaveRequest.Status.APPROVED,
            start_date__lte=current_date,
            end_date__gte=current_date,
        )
        .order_by("-request_type", "-created_at")
        .first()
    )


def availability_for_employee(employee, date=None):
    request = approved_request_for_date(employee, date)
    if not request:
        return {
            "status": "OFFICE",
            "label": "Office",
            "request_id": None,
            "start_date": None,
            "end_date": None,
            "leave_category": "",
        }
    if request.request_type == LeaveRequest.RequestType.WORK_FROM_HOME:
        status = "WORK_FROM_HOME"
        label = "Work From Home"
    else:
        status = "LEAVE"
        label = f"{request.get_leave_category_display()} Leave" if request.leave_category else "Leave"
    return {
        "status": status,
        "label": label,
        "request_id": request.id,
        "start_date": request.start_date,
        "end_date": request.end_date,
        "leave_category": request.leave_category,
    }


def split_request_days_by_month(leave_request):
    rows = {}
    current = leave_request.start_date
    while current <= leave_request.end_date:
        rows[(current.year, current.month)] = rows.get((current.year, current.month), 0) + 1
        current += timedelta(days=1)
    return rows


def approved_leave_usage_by_month(employee, leave_year_start):
    start, end = leave_year_bounds(leave_year_start)
    paid = {}
    lop = {}
    requests = LeaveRequest.objects.filter(
        employee=employee,
        request_type=LeaveRequest.RequestType.LEAVE,
        status=LeaveRequest.Status.APPROVED,
        start_date__lte=end,
        end_date__gte=start,
    ).order_by("start_date", "id")
    for request in requests:
        paid_remaining = decimal_days(request.paid_leave_days)
        lop_remaining = decimal_days(request.lop_days)
        for (year, month), days in split_request_days_by_month(request).items():
            month_key = (year, month)
            month_paid = min(paid_remaining, decimal_days(days))
            paid_remaining -= month_paid
            month_lop = min(lop_remaining, decimal_days(days) - month_paid)
            lop_remaining -= month_lop
            paid[month_key] = paid.get(month_key, Decimal("0.00")) + month_paid
            lop[month_key] = lop.get(month_key, Decimal("0.00")) + month_lop
    return paid, lop


def recompute_leave_ledger(employee, leave_year_start=None, through_date=None, actor=None, audit_note=""):
    current_date = through_date or timezone.localdate()
    target_year = leave_year_start or leave_year_start_for_date(current_date)
    paid_by_month, lop_by_month = approved_leave_usage_by_month(employee, target_year)
    annual_credit_cap = decimal_days(
        EmployeeLeaveBalance.objects.filter(employee=employee, year=target_year)
        .values_list("annual_leave_days", flat=True)
        .first()
        or DEFAULT_ANNUAL_LEAVE_DAYS
    )
    credited_total = Decimal("0.00")
    previous_closing = Decimal("0.00")
    ledgers = []
    for month, start in iter_leave_year_months(target_year):
        ledger, _ = MonthlyLeaveLedger.objects.get_or_create(
            employee=employee,
            leave_year_start=target_year,
            month=month,
            defaults={"month_start": start},
        )
        ledger.month_start = start
        eligible = eligible_for_monthly_credit(employee, start)
        policy_credit = Decimal("0.00")
        if eligible and start <= current_date.replace(day=1) and credited_total < annual_credit_cap:
            policy_credit = min(MONTHLY_LEAVE_CREDIT, annual_credit_cap - credited_total)
        credited_total += policy_credit
        credit = ledger.monthly_credit_override if ledger.monthly_credit_override is not None else policy_credit
        carry = ledger.carry_forward_override if ledger.carry_forward_override is not None else previous_closing
        base_paid = paid_by_month.get((start.year, start.month), Decimal("0.00"))
        base_lop = lop_by_month.get((start.year, start.month), Decimal("0.00"))
        paid_used = max(base_paid + decimal_days(ledger.paid_used_adjustment), Decimal("0.00"))
        lop_days = max(base_lop + decimal_days(ledger.lop_adjustment), Decimal("0.00"))
        computed_closing = max(carry + credit - paid_used, Decimal("0.00"))
        closing = ledger.closing_balance_override if ledger.closing_balance_override is not None else computed_closing
        changed = (
            ledger.month_start != start
            or ledger.monthly_credit != policy_credit
            or ledger.carry_forward != carry
            or ledger.paid_used != paid_used
            or ledger.lop_days != lop_days
            or ledger.closing_balance != closing
            or ledger.eligible_for_credit != eligible
            or (actor and ledger.updated_by_id != actor.id)
        )
        if changed:
            ledger.monthly_credit = policy_credit
            ledger.carry_forward = carry
            ledger.paid_used = paid_used
            ledger.lop_days = lop_days
            ledger.closing_balance = closing
            ledger.eligible_for_credit = eligible
            if actor:
                ledger.updated_by = actor
            ledger.save(
                update_fields=[
                    "month_start",
                    "monthly_credit",
                    "carry_forward",
                    "paid_used",
                    "lop_days",
                    "closing_balance",
                    "eligible_for_credit",
                    "updated_by",
                    "updated_at",
                ]
            )
        previous_closing = closing
        ledgers.append(ledger)
    if audit_note:
        LeaveBalanceAuditLog.objects.create(employee=employee, actor=actor, action="RECOMPUTE", note=audit_note)
    return ledgers


def leave_history_for_employee(employee, leave_year_start=None):
    target_year = leave_year_start or leave_year_start_for_date()
    ledgers = recompute_leave_ledger(employee, target_year)
    return [
        {
            "id": ledger.id,
            "leave_year_start": ledger.leave_year_start,
            "month": ledger.month,
            "month_start": ledger.month_start,
            "month_label": ledger.month_start.strftime("%B"),
            "monthly_credit": float(ledger.effective_monthly_credit),
            "policy_monthly_credit": float(ledger.monthly_credit),
            "carry_forward": float(ledger.carry_forward),
            "used": float(ledger.paid_used),
            "lop": float(ledger.lop_days),
            "closing_balance": float(ledger.closing_balance),
            "eligible_for_credit": ledger.eligible_for_credit,
        }
        for ledger in ledgers
    ]


def pending_leave_estimate(employee, leave_year_start):
    start, end = leave_year_bounds(leave_year_start)
    days = sum(
        request.total_days
        for request in LeaveRequest.objects.filter(
            employee=employee,
            request_type=LeaveRequest.RequestType.LEAVE,
            status=LeaveRequest.Status.PENDING,
            start_date__lte=end,
            end_date__gte=start,
        )
    )
    return decimal_days(days)


def leave_balance_for_employee(employee, year=None):
    target_year = year or leave_year_start_for_date()
    today = timezone.localdate()
    history = leave_history_for_employee(employee, target_year)
    current_month_row = next((row for row in history if row["month"] == today.month and row["month_start"].year == today.year), history[-1] if history else None)
    year_start, year_end = leave_year_bounds(target_year)
    approved_wfh_days = sum(
        request.total_days
        for request in LeaveRequest.objects.filter(
            employee=employee,
            request_type=LeaveRequest.RequestType.WORK_FROM_HOME,
            status=LeaveRequest.Status.APPROVED,
            start_date__lte=year_end,
            end_date__gte=year_start,
        )
    )
    credited = sum(decimal_days(row["monthly_credit"]) for row in history)
    paid_used = sum(decimal_days(row["used"]) for row in history)
    lop_days = sum(decimal_days(row["lop"]) for row in history)
    available = decimal_days(current_month_row["closing_balance"] if current_month_row else 0)
    pending_days = pending_leave_estimate(employee, target_year)
    return {
        "year": target_year,
        "leave_year_start": target_year,
        "leave_year_label": f"April {target_year} - March {target_year + 1}",
        "probation_period_weeks": employee.probation_period_weeks,
        "probation_end_date": employee.probation_end_date,
        "is_employee_probation_completed": employee_probation_completed(employee),
        "probation_status": "Completed" if employee_probation_completed(employee) else "Active",
        "eligible_from": eligible_from(employee),
        "annual_leave_days": DEFAULT_ANNUAL_LEAVE_DAYS,
        "credited_leave_days": float(credited),
        "current_month_credit": float(current_month_row["monthly_credit"] if current_month_row else 0),
        "carry_forward": float(current_month_row["carry_forward"] if current_month_row else 0),
        "available_leave_balance": float(available),
        "used_leave_days": float(paid_used),
        "leaves_used_this_month": float(current_month_row["used"] if current_month_row else 0),
        "total_leaves_used_leave_year": float(paid_used),
        "lop_leave_days": float(lop_days),
        "lop_days": float(lop_days),
        "pending_leave_days": float(pending_days),
        "pending_lop_leave_days": float(max(pending_days - available, Decimal("0.00"))),
        "remaining_leave_days": float(available),
        "remaining_paid_leaves": float(available),
        "approved_wfh_days": approved_wfh_days,
        "history": history,
    }


def allocate_paid_and_lop_for_request(leave_request):
    if leave_request.request_type != LeaveRequest.RequestType.LEAVE:
        leave_request.paid_leave_days = Decimal("0.00")
        leave_request.lop_days = Decimal("0.00")
        return leave_request
    if leave_request.leave_category == LeaveRequest.LeaveCategory.UNPAID:
        leave_request.paid_leave_days = Decimal("0.00")
        leave_request.lop_days = decimal_days(leave_request.total_days)
        return leave_request
    target_year = leave_year_start_for_date(leave_request.start_date)
    summary = leave_balance_for_employee(leave_request.employee, target_year)
    available = decimal_days(summary["available_leave_balance"])
    requested = decimal_days(leave_request.total_days)
    paid = min(available, requested)
    leave_request.paid_leave_days = paid
    leave_request.lop_days = requested - paid
    return leave_request


def availability_map_for_employees(employee_ids, date=None):
    current_date = date or timezone.localdate()
    rows = (
        LeaveRequest.objects.filter(
            employee_id__in=employee_ids,
            status=LeaveRequest.Status.APPROVED,
            start_date__lte=current_date,
            end_date__gte=current_date,
        )
        .order_by("employee_id", "-request_type", "-created_at")
    )
    availability = {
        employee_id: {
            "status": "OFFICE",
            "label": "Office",
            "request_id": None,
            "start_date": None,
            "end_date": None,
            "leave_category": "",
        }
        for employee_id in employee_ids
    }
    for request in rows:
        if availability[request.employee_id]["request_id"]:
            continue
        if request.request_type == LeaveRequest.RequestType.WORK_FROM_HOME:
            status = "WORK_FROM_HOME"
            label = "Work From Home"
        else:
            status = "LEAVE"
            label = f"{request.get_leave_category_display()} Leave" if request.leave_category else "Leave"
        availability[request.employee_id] = {
            "status": status,
            "label": label,
            "request_id": request.id,
            "start_date": request.start_date,
            "end_date": request.end_date,
            "leave_category": request.leave_category,
        }
    return availability


def leave_balances_for_employees(employee_ids, year=None):
    target_year = year or leave_year_start_for_date()
    employees = EmployeeProfile.objects.filter(id__in=employee_ids).select_related("user")
    return {employee.id: leave_balance_for_employee(employee, target_year) for employee in employees}
