import base64
import io
import json
import uuid
from decimal import Decimal, ROUND_HALF_UP
import qrcode
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.signing import BadSignature, SignatureExpired, TimestampSigner
from django.db import transaction
from django.utils import timezone
from core.models import Holiday
from core.services import get_client_ip, record_audit_log
from employees.models import Employee
from notifications.models import Notification
from notifications.services import create_notification
from shifts.services import (
    get_effective_shift,
    get_shift_window,
    resolve_attendance_date_for_now,
)
from .models import Attendance, QRTokenUsage

QR_SIGNER_SALT = "attendance-qr-v1"


def _round_hours(minutes: float) -> Decimal:
    hours = Decimal(str(max(minutes, 0))) / Decimal("60")
    return hours.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def compute_work_and_overtime(attendance: Attendance, check_in_dt, check_out_dt):
    """Calculate net working hours (after eligible break) and overtime based on assigned shift."""
    if not check_in_dt or not check_out_dt:
        return Decimal("0.00"), Decimal("0.00")
    if check_out_dt < check_in_dt:
        raise ValidationError("Check-out time cannot be earlier than check-in time.")

    gross_minutes = (check_out_dt - check_in_dt).total_seconds() / 60.0
    shift = attendance.shift
    break_deduction = 0
    scheduled_hours = Decimal("8.00")

    if shift:
        scheduled_hours = shift.scheduled_work_hours
        # Deduct break duration only when employee worked more than 4 hours and exceeds break duration
        if gross_minutes >= 240 and gross_minutes > shift.break_duration_minutes:
            break_deduction = shift.break_duration_minutes

    net_minutes = max(gross_minutes - break_deduction, 0.0)
    total_work_hours = _round_hours(net_minutes)

    if Holiday.is_holiday(attendance.attendance_date):
        overtime_hours = total_work_hours
    else:
        overtime_hours = max(total_work_hours - scheduled_hours, Decimal("0.00")).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

    return total_work_hours, overtime_hours


@transaction.atomic
def perform_check_in(
    employee: Employee,
    *,
    method: str = Attendance.Method.WEB,
    now_dt=None,
    location_lat=None,
    location_lng=None,
    location_label: str = "",
    actor=None,
    request=None,
) -> Attendance:
    if employee.employment_status in (Employee.EmploymentStatus.INACTIVE, Employee.EmploymentStatus.TERMINATED, Employee.EmploymentStatus.SUSPENDED):
        raise ValidationError("Inactive or suspended employees cannot check in.")

    now_dt = timezone.localtime(now_dt or timezone.now())
    attendance_date = resolve_attendance_date_for_now(employee, now_dt)

    existing = Attendance.objects.select_for_update().filter(
        employee=employee,
        attendance_date=attendance_date,
    ).first()

    if existing:
        if existing.status == Attendance.Status.ON_LEAVE:
            raise ValidationError("You have an approved leave recorded for this attendance date.")
        if existing.check_in_time is not None:
            raise ValidationError("You have already checked in for this shift date.")

    shift = get_effective_shift(employee, attendance_date)
    late_minutes = 0
    status = Attendance.Status.PRESENT

    if shift:
        shift_start_dt, _, grace_deadline_dt = get_shift_window(shift, attendance_date)
        if now_dt > grace_deadline_dt:
            late_minutes = max(int((now_dt - shift_start_dt).total_seconds() // 60), 1)
            status = Attendance.Status.LATE

    if existing:
        existing.shift = shift
        existing.check_in_time = now_dt
        existing.check_in_method = method
        existing.status = status
        existing.late_minutes = late_minutes
        existing.location_lat = location_lat
        existing.location_lng = location_lng
        existing.location_label = location_label[:160]
        existing.save()
        attendance = existing
    else:
        attendance = Attendance.objects.create(
            employee=employee,
            shift=shift,
            attendance_date=attendance_date,
            check_in_time=now_dt,
            check_in_method=method,
            status=status,
            late_minutes=late_minutes,
            location_lat=location_lat,
            location_lng=location_lng,
            location_label=location_label[:160],
        )

    create_notification(
        recipient=employee.user,
        title="Check-In Recorded",
        message=f"Checked in at {timezone.localtime(now_dt):%H:%M} ({attendance.get_status_display()}) via {attendance.get_check_in_method_display()}.",
        category=Notification.Category.ATTENDANCE,
        link="/attendance/",
    )

    record_audit_log(
        actor=actor or employee.user,
        action="ATTENDANCE_CHECK_IN",
        target_model="Attendance",
        target_id=attendance.pk,
        description=f"{employee.employee_id} checked in for {attendance_date} ({status}).",
        request=request,
        metadata={"method": method, "late_minutes": late_minutes},
    )
    return attendance


@transaction.atomic
def perform_check_out(
    employee: Employee,
    *,
    method: str = Attendance.Method.WEB,
    now_dt=None,
    actor=None,
    request=None,
) -> Attendance:
    now_dt = timezone.localtime(now_dt or timezone.now())
    attendance_date = resolve_attendance_date_for_now(employee, now_dt)

    attendance = (
        Attendance.objects.select_for_update()
        .filter(employee=employee, attendance_date=attendance_date)
        .first()
    )
    if not attendance or not attendance.check_in_time:
        # Fallback: look for an open punch within the last 24h (overnight shift edge)
        attendance = (
            Attendance.objects.select_for_update()
            .filter(
                employee=employee,
                check_in_time__isnull=False,
                check_out_time__isnull=True,
            )
            .order_by("-attendance_date")
            .first()
        )

    if not attendance or not attendance.check_in_time:
        raise ValidationError("No active check-in found. Please check in before checking out.")

    if attendance.check_out_time is not None:
        raise ValidationError("You have already checked out for this attendance record.")

    total_work_hours, overtime_hours = compute_work_and_overtime(attendance, attendance.check_in_time, now_dt)

    attendance.check_out_time = now_dt
    attendance.check_out_method = method
    attendance.total_work_hours = total_work_hours
    attendance.overtime_hours = overtime_hours

    scheduled = attendance.shift.scheduled_work_hours if attendance.shift else Decimal("8.00")
    if total_work_hours < (scheduled / Decimal("2")) and attendance.status != Attendance.Status.ON_LEAVE:
        attendance.status = Attendance.Status.HALF_DAY

    attendance.save()

    create_notification(
        recipient=employee.user,
        title="Check-Out Recorded",
        message=f"Checked out at {timezone.localtime(now_dt):%H:%M}. Total worked: {total_work_hours} hrs (Overtime: {overtime_hours} hrs).",
        category=Notification.Category.ATTENDANCE,
        link="/attendance/",
    )

    record_audit_log(
        actor=actor or employee.user,
        action="ATTENDANCE_CHECK_OUT",
        target_model="Attendance",
        target_id=attendance.pk,
        description=f"{employee.employee_id} checked out for {attendance.attendance_date}. Worked {total_work_hours}h.",
        request=request,
        metadata={"method": method, "total_work_hours": str(total_work_hours), "overtime_hours": str(overtime_hours)},
    )
    return attendance


@transaction.atomic
def correct_attendance(
    attendance: Attendance,
    *,
    actor,
    status: str,
    check_in_time=None,
    check_out_time=None,
    correction_reason: str = "",
    notes: str = "",
    request=None,
) -> Attendance:
    if not correction_reason or not correction_reason.strip():
        raise ValidationError("A mandatory audit reason is required when correcting attendance.")

    previous_state = {
        "status": attendance.status,
        "check_in_time": attendance.check_in_time.isoformat() if attendance.check_in_time else None,
        "check_out_time": attendance.check_out_time.isoformat() if attendance.check_out_time else None,
        "total_work_hours": str(attendance.total_work_hours),
    }

    attendance.status = status
    attendance.check_in_time = check_in_time
    attendance.check_out_time = check_out_time
    attendance.correction_reason = correction_reason.strip()
    attendance.corrected_by = actor
    if notes:
        attendance.notes = notes

    if check_in_time and attendance.shift:
        shift_start_dt, _, grace_deadline_dt = get_shift_window(attendance.shift, attendance.attendance_date)
        local_in = timezone.localtime(check_in_time)
        attendance.late_minutes = (
            max(int((local_in - shift_start_dt).total_seconds() // 60), 0)
            if local_in > grace_deadline_dt
            else 0
        )
    else:
        attendance.late_minutes = 0

    if check_in_time and check_out_time:
        total_hours, ot_hours = compute_work_and_overtime(attendance, check_in_time, check_out_time)
        attendance.total_work_hours = total_hours
        attendance.overtime_hours = ot_hours
    else:
        attendance.total_work_hours = Decimal("0.00")
        attendance.overtime_hours = Decimal("0.00")

    attendance.save()

    record_audit_log(
        actor=actor,
        action="ATTENDANCE_ADMIN_CORRECTION",
        target_model="Attendance",
        target_id=attendance.pk,
        description=f"Corrected {attendance.employee.employee_id} on {attendance.attendance_date}. Reason: {correction_reason.strip()}",
        request=request,
        metadata={
            "previous": previous_state,
            "updated": {
                "status": attendance.status,
                "check_in_time": attendance.check_in_time.isoformat() if attendance.check_in_time else None,
                "check_out_time": attendance.check_out_time.isoformat() if attendance.check_out_time else None,
                "total_work_hours": str(attendance.total_work_hours),
            },
            "reason": correction_reason.strip(),
        },
    )
    return attendance


def generate_qr_token_for_employee(employee: Employee) -> dict:
    """
    Generate a cryptographically signed, time-limited QR payload containing NO sensitive credentials.
    """
    signer = TimestampSigner(salt=QR_SIGNER_SALT)
    payload = {
        "emp_pk": employee.pk,
        "emp_id": employee.employee_id,
        "jti": uuid.uuid4().hex,
    }
    raw = json.dumps(payload, separators=(",", ":"))
    signed_token = signer.sign(raw)

    qr = qrcode.QRCode(version=2, error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=8, border=2)
    qr.add_data(signed_token)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0F172A", back_color="#FFFFFF")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    qr_b64 = base64.b64encode(buf.getvalue()).decode("ascii")

    return {
        "token": signed_token,
        "qr_image_data_uri": f"data:image/png;base64,{qr_b64}",
        "expires_in_seconds": settings.QR_TOKEN_TTL_SECONDS,
        "employee_id": employee.employee_id,
        "employee_name": employee.full_name,
    }


@transaction.atomic
def verify_and_process_qr_token(token: str, *, scanner_user=None, request=None) -> tuple[Attendance, str]:
    signer = TimestampSigner(salt=QR_SIGNER_SALT)
    try:
        unsigned_raw = signer.unsign(token.strip(), max_age=settings.QR_TOKEN_TTL_SECONDS)
        payload = json.loads(unsigned_raw)
    except SignatureExpired as exc:
        raise ValidationError("QR attendance token has expired. Please generate a fresh QR code.") from exc
    except (BadSignature, ValueError, TypeError) as exc:
        raise ValidationError("Invalid or tampered QR attendance token.") from exc

    jti = payload.get("jti")
    emp_pk = payload.get("emp_pk")
    if not jti or not emp_pk:
        raise ValidationError("Malformed QR attendance payload.")

    if QRTokenUsage.objects.filter(token_jti=jti).exists():
        raise ValidationError("This QR token has already been used and cannot be replayed.")

    employee = Employee.objects.select_related("user", "department").filter(pk=emp_pk).first()
    if not employee:
        raise ValidationError("Employee associated with QR token does not exist.")

    if scanner_user and not scanner_user.is_management and employee.user_id != scanner_user.id:
        raise ValidationError("You are only authorized to verify your own QR attendance token.")

    now_dt = timezone.localtime(timezone.now())
    attendance_date = resolve_attendance_date_for_now(employee, now_dt)
    existing = Attendance.objects.filter(employee=employee, attendance_date=attendance_date).first()

    if existing and existing.check_in_time and not existing.check_out_time:
        action_type = "CHECK_OUT"
        attendance = perform_check_out(
            employee,
            method=Attendance.Method.QR,
            now_dt=now_dt,
            actor=scanner_user or employee.user,
            request=request,
        )
    else:
        action_type = "CHECK_IN"
        attendance = perform_check_in(
            employee,
            method=Attendance.Method.QR,
            now_dt=now_dt,
            actor=scanner_user or employee.user,
            request=request,
        )

    QRTokenUsage.objects.create(
        token_jti=jti,
        employee=employee,
        action_type=action_type,
        ip_address=get_client_ip(request),
    )

    record_audit_log(
        actor=scanner_user or employee.user,
        action=f"QR_{action_type}",
        target_model="Attendance",
        target_id=attendance.pk,
        description=f"QR {action_type} validated for {employee.employee_id}.",
        request=request,
        metadata={"jti": jti},
    )
    return attendance, action_type
