import io
from datetime import date, timedelta
from decimal import Decimal
from django.db.models import Avg, Count, Q, Sum
from django.utils import timezone
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from attendance.models import Attendance
from core.models import Holiday
from employees.models import Employee


def resolve_report_date_range(report_type: str, start_date: date | None, end_date: date | None):
    today = timezone.localdate()
    if report_type == "DAILY":
        target = start_date or today
        return target, target
    if report_type == "WEEKLY":
        end_d = end_date or today
        start_d = start_date or (end_d - timedelta(days=6))
        return start_d, end_d
    if report_type == "MONTHLY":
        target = start_date or today
        first_day = target.replace(day=1)
        if first_day.month == 12:
            last_day = first_day.replace(year=first_day.year + 1, month=1, day=1) - timedelta(days=1)
        else:
            last_day = first_day.replace(month=first_day.month + 1, day=1) - timedelta(days=1)
        return first_day, min(last_day, end_date or last_day)
    # CUSTOM
    s = start_date or (today - timedelta(days=30))
    e = end_date or today
    if e < s:
        s, e = e, s
    return s, e


def build_attendance_report_data(*, user, report_type="MONTHLY", start_date=None, end_date=None, department_id=None, employee_id=None):
    s_date, e_date = resolve_report_date_range(report_type, start_date, end_date)
    qs = Attendance.objects.select_related("employee", "employee__department", "shift").filter(
        attendance_date__gte=s_date,
        attendance_date__lte=e_date,
    )

    emp_qs = Employee.objects.filter(employment_status=Employee.EmploymentStatus.ACTIVE)

    if not user.is_management:
        qs = qs.filter(employee__user=user)
        emp_qs = emp_qs.filter(user=user)
    else:
        if department_id:
            qs = qs.filter(employee__department_id=department_id)
            emp_qs = emp_qs.filter(department_id=department_id)
        if employee_id:
            qs = qs.filter(employee_id=employee_id)
            emp_qs = emp_qs.filter(id=employee_id)

    qs = qs.order_by("-attendance_date", "employee__employee_id")

    total_employees = emp_qs.count()
    holiday_dates = Holiday.get_holiday_dates_between(s_date, e_date)

    # Calculate working days excluding weekends & holidays
    working_days = []
    cur = s_date
    while cur <= e_date:
        if cur.weekday() < 5 and cur not in holiday_dates:
            working_days.append(cur)
        cur += timedelta(days=1)

    agg = qs.aggregate(
        present_count=Count("id", filter=Q(status=Attendance.Status.PRESENT)),
        late_count=Count("id", filter=Q(status=Attendance.Status.LATE)),
        half_day_count=Count("id", filter=Q(status=Attendance.Status.HALF_DAY)),
        leave_count=Count("id", filter=Q(status=Attendance.Status.ON_LEAVE)),
        absent_count=Count("id", filter=Q(status=Attendance.Status.ABSENT)),
        avg_work_hours=Avg("total_work_hours"),
        total_overtime=Sum("overtime_hours"),
        total_work_hours=Sum("total_work_hours"),
        total_late_minutes=Sum("late_minutes"),
    )

    present_like = (agg["present_count"] or 0) + (agg["late_count"] or 0) + (agg["half_day_count"] or 0)
    expected_person_days = total_employees * max(len(working_days), 1)
    attendance_pct = round((present_like / expected_person_days) * 100, 1) if expected_person_days > 0 else 0.0

    # Estimated absences when no explicit ABSENT row was created for a workday
    logged_non_absent = present_like + (agg["leave_count"] or 0)
    computed_absent = max((agg["absent_count"] or 0), max(expected_person_days - logged_non_absent, 0)) if s_date == e_date else (agg["absent_count"] or 0)

    # Daily breakdown for Chart.js
    daily_stats = list(
        qs.values("attendance_date")
        .annotate(
            present=Count("id", filter=Q(status=Attendance.Status.PRESENT)),
            late=Count("id", filter=Q(status=Attendance.Status.LATE)),
            on_leave=Count("id", filter=Q(status=Attendance.Status.ON_LEAVE)),
            half_day=Count("id", filter=Q(status=Attendance.Status.HALF_DAY)),
        )
        .order_by("attendance_date")
    )

    total_days_logged = qs.count()
    present_total = agg["present_count"] or 0
    late_total = agg["late_count"] or 0
    half_day_total = agg["half_day_count"] or 0
    leave_total = agg["leave_count"] or 0

    return {
        "report_type": report_type,
        "start_date": s_date,
        "end_date": e_date,
        "records": qs,
        "summary": {
            "total_employees": total_employees,
            "total_days_logged": total_days_logged,
            "present": present_total,
            "present_count": present_total,
            "late": late_total,
            "late_count": late_total,
            "half_day": half_day_total,
            "half_day_count": half_day_total,
            "on_leave": leave_total,
            "on_leave_count": leave_total,
            "absent": computed_absent,
            "absent_count": computed_absent,
            "attendance_percentage": min(attendance_pct, 100.0),
            "avg_working_hours": round(float(agg["avg_work_hours"] or 0), 2),
            "total_overtime_hours": round(float(agg["total_overtime"] or 0), 2),
            "total_work_hours": round(float(agg["total_work_hours"] or 0), 2),
            "total_late_minutes": int(agg["total_late_minutes"] or 0),
            "working_days_count": len(working_days),
            "holiday_count": len(holiday_dates),
        },
        "daily_stats": daily_stats,
    }


def generate_excel_report(report_data: dict) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Attendance Report"

    header_fill = PatternFill(start_color="1D4ED8", end_color="1D4ED8", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)

    ws.append([f"Meridian Workforce — Attendance Report ({report_data['start_date']} to {report_data['end_date']})"])
    ws["A1"].font = Font(size=13, bold=True)
    ws.append([])

    headers = [
        "Employee ID",
        "Employee Name",
        "Department",
        "Date",
        "Shift",
        "Check In",
        "Check Out",
        "Status",
        "Work Hours",
        "Overtime Hours",
        "Late (mins)",
    ]
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=3, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    for rec in report_data["records"]:
        in_str = timezone.localtime(rec.check_in_time).strftime("%H:%M") if rec.check_in_time else "-"
        out_str = timezone.localtime(rec.check_out_time).strftime("%H:%M") if rec.check_out_time else "-"
        ws.append([
            rec.employee.employee_id,
            rec.employee.full_name,
            rec.employee.department.name,
            rec.attendance_date.isoformat(),
            rec.shift.name if rec.shift else "-",
            in_str,
            out_str,
            rec.get_status_display(),
            float(rec.total_work_hours),
            float(rec.overtime_hours),
            rec.late_minutes,
        ])

    for column_cells in ws.columns:
        length = max(len(str(cell.value or "")) for cell in column_cells)
        ws.column_dimensions[column_cells[0].column_letter].width = min(max(length + 4, 12), 34)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def generate_pdf_report(report_data: dict) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(letter), topMargin=28, bottomMargin=28, leftMargin=24, rightMargin=24)
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph(f"<b>Meridian Workforce — Attendance Report</b>", styles["Title"]))
    elements.append(
        Paragraph(
            f"Period: {report_data['start_date']} to {report_data['end_date']} | "
            f"Employees: {report_data['summary']['total_employees']} | "
            f"Attendance Rate: {report_data['summary']['attendance_percentage']}% | "
            f"Total Overtime: {report_data['summary']['total_overtime_hours']} hrs",
            styles["Normal"],
        )
    )
    elements.append(Spacer(1, 14))

    rows = [
        ["Emp ID", "Employee", "Department", "Date", "In", "Out", "Status", "Hours", "OT", "Late (m)"]
    ]
    for rec in report_data["records"][:500]:
        rows.append([
            rec.employee.employee_id,
            rec.employee.full_name[:22],
            rec.employee.department.code,
            rec.attendance_date.isoformat(),
            timezone.localtime(rec.check_in_time).strftime("%H:%M") if rec.check_in_time else "-",
            timezone.localtime(rec.check_out_time).strftime("%H:%M") if rec.check_out_time else "-",
            rec.get_status_display(),
            str(rec.total_work_hours),
            str(rec.overtime_hours),
            str(rec.late_minutes),
        ])

    table = Table(rows, repeatRows=1)
    table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A8A")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
            ("ALIGN", (7, 1), (-1, -1), "RIGHT"),
        ])
    )
    elements.append(table)
    doc.build(elements)
    return buf.getvalue()
