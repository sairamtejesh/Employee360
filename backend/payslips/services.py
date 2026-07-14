import calendar
from datetime import date
from decimal import Decimal
from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.core.mail import EmailMessage
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from attendance.models import AttendanceRecord
from office_work_tracker.realtime import broadcast_to_user
from projects.models import Notification
from projects.push import send_notification_push
from projects.serializers import NotificationSerializer
from .models import Payslip

COMPANY_ADDRESS = (
    "Flat No.1002, 10th Floor, Asian Suncity, Behind Sarath City Mall, "
    "B Block, Forest Dept Colony, Kondapur, Hyderabad, Telangana - 500084"
)


EARNING_FIELDS = [
    ("Basic", "basic"),
    ("HRA", "hra"),
    ("Conveyance", "conveyance"),
    ("Medical", "medical"),
    ("CCA", "cca"),
    ("Transport Allowance", "transport_allowance"),
    ("Special Allowance", "special_allowance"),
    ("Other Allowance", "other_allowance"),
]

DEDUCTION_FIELDS = [
    ("TDS", "tds"),
    ("Profession Tax", "professional_tax"),
    ("Advance Salary", "advance_salary"),
    ("PF", "pf"),
    ("ESI", "esi"),
]

PRESENT_STATUSES = {
    AttendanceRecord.Status.PRESENT,
    AttendanceRecord.Status.LATE,
    AttendanceRecord.Status.CHECKED_IN,
}


def money(value):
    return Decimal(value or 0).quantize(Decimal("0.01"))


def format_money(value):
    return f"{money(value):,.2f}"


def format_component_amount(label, value):
    return format_money(value)


def format_decimal_count(value):
    text = str(value).rstrip("0").rstrip(".")
    return text or "0"


def month_name(month):
    return calendar.month_name[int(month)]


def attendance_summary(employee, year, month):
    start = date(year, month, 1)
    _, last_day = calendar.monthrange(year, month)
    end = date(year, month, last_day)
    records = AttendanceRecord.objects.filter(employee=employee, date__range=(start, end))
    present = Decimal("0.0")
    for record in records:
        if record.attendance_status in PRESENT_STATUSES:
            present += Decimal("1.0")
        elif record.attendance_status == AttendanceRecord.Status.HALF_DAY:
            present += Decimal("0.5")
    return present, last_day


def payslip_values(profile):
    earnings = [(label, money(getattr(profile, field))) for label, field in EARNING_FIELDS]
    deductions = [(label, money(getattr(profile, field))) for label, field in DEDUCTION_FIELDS]
    gross = sum((amount for _, amount in earnings), Decimal("0.00"))
    total_deduction = sum((amount for _, amount in deductions), Decimal("0.00"))
    return earnings, deductions, gross, total_deduction, gross - total_deduction


def build_payslip(employee, profile, year, month, generated_by=None, working_days=None, days_present=None):
    attendance_days_present, attendance_working_days = attendance_summary(employee, year, month)
    days_present = Decimal(str(days_present)) if days_present is not None else attendance_days_present
    working_days = int(working_days) if working_days is not None else attendance_working_days
    earnings, deductions, gross, total_deduction, net_salary = payslip_values(profile)
    payslip, _ = Payslip.objects.update_or_create(
        employee=employee,
        year=year,
        month=month,
        defaults={
            "payroll_profile": profile,
            "generated_by": generated_by,
            "days_present": days_present,
            "working_days": working_days,
            "gross_salary": gross,
            "total_deduction": total_deduction,
            "net_salary": net_salary,
            "outstanding_salary": Decimal("0.00"),
            "is_sent": False,
            "sent_at": None,
        },
    )
    return payslip


def refresh_payslip_pdf(payslip):
    earnings, deductions, gross, total_deduction, net_salary = payslip_values(payslip.payroll_profile)
    payslip.gross_salary = gross
    payslip.total_deduction = total_deduction
    payslip.net_salary = net_salary
    payslip.save(update_fields=["gross_salary", "total_deduction", "net_salary"])
    return payslip


def payslip_filename(payslip):
    return f"Payslip_{payslip.employee.c_code}_{month_name(payslip.month)}_{payslip.year}.pdf".replace(" ", "_")


def render_payslip_pdf_for_download(payslip):
    earnings, deductions, _, _, _ = payslip_values(payslip.payroll_profile)
    return render_payslip_pdf(payslip, earnings, deductions)


def draw_wrapped_text(pdf, text, x, y, max_width, line_height=11, font="Helvetica", size=9):
    pdf.setFont(font, size)
    words = text.split()
    line = ""
    for word in words:
        candidate = f"{line} {word}".strip()
        if pdf.stringWidth(candidate, font, size) <= max_width:
            line = candidate
        else:
            pdf.drawString(x, y, line)
            y -= line_height
            line = word
    if line:
        pdf.drawString(x, y, line)
    return y


def draw_fit_text(pdf, text, x, y, max_width, font="Helvetica", size=9, min_size=6.5):
    next_size = size
    while next_size > min_size and pdf.stringWidth(text, font, next_size) > max_width:
        next_size -= 0.25
    pdf.setFont(font, next_size)
    pdf.drawString(x, y, text)


def split_cell_lines(pdf, text, max_width, font, size, max_lines=2):
    lines = []
    for raw_line in str(text).splitlines() or [""]:
        words = raw_line.split()
        if not words:
            lines.append("")
            continue
        line = ""
        for word in words:
            candidate = f"{line} {word}".strip()
            if pdf.stringWidth(candidate, font, size) <= max_width:
                line = candidate
                continue
            if line:
                lines.append(line)
            line = word
        if line:
            lines.append(line)
    return lines[:max_lines]


def draw_cell_text(pdf, text, x, y_top, width, height, font="Helvetica", size=8.8, min_size=6.2, max_lines=2):
    max_width = width - 10
    next_size = size
    lines = split_cell_lines(pdf, text, max_width, font, next_size, max_lines=max_lines)
    while next_size > min_size and any(pdf.stringWidth(line, font, next_size) > max_width for line in lines):
        next_size -= 0.25
        lines = split_cell_lines(pdf, text, max_width, font, next_size, max_lines=max_lines)
    line_height = min(next_size + 2, 9)
    block_height = line_height * len(lines)
    y = y_top - (height - block_height) / 2 - next_size
    pdf.setFont(font, next_size)
    for line in lines:
        pdf.drawString(x + 6, y, line)
        y -= line_height


def render_payslip_pdf(payslip, earnings, deductions):
    employee = payslip.employee
    user = employee.user
    profile = payslip.payroll_profile
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    outer_left = 52
    outer_right = width - 52
    outer_top = height - 34
    outer_bottom = 78
    left = outer_left + 12
    right = outer_right - 12
    table_width = right - left
    pdf.setStrokeColor(colors.black)
    pdf.setFillColor(colors.black)
    pdf.setLineWidth(0.55)
    pdf.rect(outer_left, outer_bottom, outer_right - outer_left, outer_top - outer_bottom)

    logo_path = Path(__file__).resolve().parent / "assets" / "myhub-logo.jpg"
    if logo_path.exists():
        pdf.drawImage(ImageReader(str(logo_path)), outer_right - 158, outer_top - 82, width=132, height=70, preserveAspectRatio=True)

    pdf.setFont("Helvetica-Bold", 18)
    pdf.drawCentredString(width / 2, outer_top - 82, "PAY SLIP")

    today = timezone.localdate()
    pdf.setFont("Helvetica", 11)
    pdf.drawRightString(right - 4, outer_top - 112, f"Date: {today.strftime('%B')} {today.day}, {today.year}")
    pdf.drawString(left, outer_top - 136, f"Pay slip of Month:  {month_name(payslip.month)}, {payslip.year}")

    detail_top = outer_top - 142
    detail_row_h = 19
    detail_rows = 6
    detail_col_widths = [84, 150, 112, table_width - 84 - 150 - 112]
    detail_x = [left]
    for col_width in detail_col_widths:
        detail_x.append(detail_x[-1] + col_width)
    detail_bottom = detail_top - detail_row_h * detail_rows

    pdf.setLineWidth(0.45)
    for x in detail_x:
        pdf.line(x, detail_top, x, detail_bottom)
    for index in range(detail_rows + 1):
        y_line = detail_top - detail_row_h * index
        pdf.line(left, y_line, right, y_line)

    details = [
        ("Employee Code:", employee.c_code, "Employee Name:", user.full_name.upper()),
        ("Designation:", employee.designation, "Department:", employee.department),
        ("PAN", profile.pan or "-", "Date of Joining", employee.joining_date.strftime("%d %B, %Y") if employee.joining_date else "-"),
        ("UAN Number", profile.uan_number or "-", "Number of Days Present:", format_decimal_count(payslip.days_present)),
        ("Bank Account:", profile.bank_account or "-", "Number of Working\nDays:", str(payslip.working_days)),
        ("IFSC Code", profile.ifsc_code or "-", "", ""),
    ]
    for row_index, row in enumerate(details):
        for col_index, text in enumerate(row):
            font = "Helvetica-Bold" if col_index in {0, 2} and text else "Helvetica"
            draw_cell_text(
                pdf,
                text,
                detail_x[col_index],
                detail_top - detail_row_h * row_index,
                detail_col_widths[col_index],
                detail_row_h,
                font=font,
                size=8.8,
            )

    pay_top = detail_bottom - 24
    row_heights = [21] + [16] * 9 + [16, 18]
    pay_bottom = pay_top - sum(row_heights)
    pay_cols = [left, left + 157, left + 249, left + 384, right]

    pdf.setFillColor(colors.HexColor("#f2f2f2"))
    pdf.rect(left, pay_top - row_heights[0], table_width, row_heights[0], stroke=0, fill=1)
    pdf.setFillColor(colors.black)
    merged_top = pay_bottom
    pdf.line(pay_cols[0], pay_top, pay_cols[0], pay_bottom)
    pdf.line(pay_cols[-1], pay_top, pay_cols[-1], pay_bottom)
    for x in pay_cols[1:-1]:
        pdf.line(x, pay_top, x, merged_top)
    y_line = pay_top
    for row_height in row_heights:
        pdf.line(left, y_line, right, y_line)
        y_line -= row_height
    pdf.line(left, pay_bottom, right, pay_bottom)

    pdf.setFont("Helvetica-Bold", 12)
    header_y = pay_top - 14
    pdf.drawString(pay_cols[0] + 6, header_y, "Pay & Allowances")
    pdf.drawString(pay_cols[1] + 6, header_y, "Amount")
    pdf.drawString(pay_cols[2] + 6, header_y, "Deductions")
    pdf.drawString(pay_cols[3] + 6, header_y, "Amount")

    earning_rows = earnings + [("Outstanding Salary", money(payslip.outstanding_salary))]
    deduction_rows = deductions
    pdf.setFont("Helvetica", 10)
    y_cursor = pay_top - row_heights[0]
    for index in range(9):
        row_y = y_cursor - 11
        if index < len(earning_rows):
            label, amount = earning_rows[index]
            pdf.drawString(pay_cols[0] + 6, row_y, label)
            pdf.drawRightString(pay_cols[2] - 6, row_y, format_component_amount(label, amount))
        if index < len(deduction_rows):
            label, amount = deduction_rows[index]
            pdf.drawString(pay_cols[2] + 6, row_y, label)
            pdf.drawRightString(pay_cols[4] - 6, row_y, format_component_amount(label, amount))
        y_cursor -= row_heights[index + 1]

    gross_y = y_cursor - 11
    pdf.setFont("Helvetica-Bold", 10)
    pdf.drawString(pay_cols[0] + 6, gross_y, "Gross")
    pdf.drawRightString(pay_cols[2] - 6, gross_y, format_money(payslip.gross_salary))
    pdf.drawString(pay_cols[2] + 6, gross_y, "Total Deduction")
    pdf.drawRightString(pay_cols[4] - 6, gross_y, format_money(payslip.total_deduction))
    y_cursor -= row_heights[10]

    net_y = y_cursor - 13
    pdf.setFont("Helvetica-Bold", 13)
    pdf.drawString(pay_cols[2] + 6, net_y, "NET Salary")
    pdf.drawRightString(pay_cols[4] - 6, net_y, format_money(payslip.net_salary))
    pdf.setFont("Helvetica-Bold", 8)
    pdf.drawCentredString(width / 2, pay_bottom - 20, "**This is a computer-generated Payslip, no signature is required**")

    pdf.setFont("Helvetica", 7.5)
    pdf.drawCentredString(width / 2, outer_bottom + 18, COMPANY_ADDRESS)
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def send_payslip_email(payslip):
    employee = payslip.employee
    subject = f"Payslip for {month_name(payslip.month)} {payslip.year}"
    body = (
        f"Dear {employee.user.full_name},\n\n"
        f"Please find attached your payslip for {month_name(payslip.month)} {payslip.year}.\n\n"
        "Regards,\nHR Team"
    )
    email = EmailMessage(subject, body, settings.DEFAULT_FROM_EMAIL, [employee.user.email])
    email.attach(payslip_filename(payslip), render_payslip_pdf_for_download(payslip), "application/pdf")
    email.send(fail_silently=False)
    payslip.is_sent = True
    payslip.sent_at = timezone.now()
    payslip.save(update_fields=["is_sent", "sent_at"])
    return payslip


def notify_payslip_available(payslip, send_email=True):
    if send_email:
        send_payslip_email(payslip)
    else:
        payslip.is_sent = True
        payslip.sent_at = timezone.now()
        payslip.save(update_fields=["is_sent", "sent_at"])

    notification = Notification.objects.create(
        employee=payslip.employee,
        title=f"Payslip available - {month_name(payslip.month)} {payslip.year}",
        message="Your payslip is ready in MyHub. You can download it from the Payslips section.",
        notification_type=Notification.NotificationType.GENERAL,
    )
    payload = NotificationSerializer(notification).data
    broadcast_to_user(payslip.employee.user_id, "notification.new", payload)
    send_notification_push(notification)
    return payslip
