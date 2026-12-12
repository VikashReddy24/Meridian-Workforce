from datetime import date, timedelta
from decimal import Decimal
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from accounts.models import CustomUser
from attendance.models import Attendance
from core.models import Holiday
from core.services import record_audit_log
from notifications.models import Notification
from notifications.services import create_notification
from shifts.services import get_effective_shift
from .models import LeaveBalance, LeaveRequest, LeaveType


def ensure_employee_leave_balances(employee, year: int | None = None):
    target_year = year or timezone.localdate().year
    active_types = LeaveType.objects.filter(is_active=True)
    for leave_type in active_types:
        LeaveBalance.objects.get_or_create(
            employee=employee,
            leave_type=leave_type,
            year=target_year,
            defaults={"total_allocated": leave_type.default_annual_days, "used_days": Decimal("0.0")},
        )


def calculate_leave_duration(start_date: date, end_date: date) -> tuple[Decimal, list[date]]:
    if end_date < start_date:
        raise ValidationError("End date cannot be earlier than start date.")
    holidays = Holiday.get_holiday_dates_between(start_date, end_date)
    billable_dates = []
    cur = start_date
    while cur <= end_date:
        if cur not in holidays:
            billable_dates.append(cur)
        cur += timedelta(days=1)
    if not billable_dates:
        raise ValidationError("All selected dates fall on company holidays.")
    return Decimal(len(billable_dates)), billable_dates


@transaction.atomic
def submit_leave_request(
    employee,
    *,
    leave_type: LeaveType,
    start_date: date,
    end_date: date,
    reason: str,
    supporting_document=None,
    request=None,
) -> LeaveRequest:
    if not leave_type.is_active:
        raise ValidationError("Selected leave type is currently inactive.")

    total_days, _ = calculate_leave_duration(start_date, end_date)

    overlapping = LeaveRequest.objects.filter(
        employee=employee,
        status__in=[LeaveRequest.Status.PENDING, LeaveRequest.Status.APPROVED],
        start_date__lte=end_date,
        end_date__gte=start_date,
    )
    if overlapping.exists():
        raise ValidationError("You already have a pending or approved leave overlapping these dates.")

    ensure_employee_leave_balances(employee, start_date.year)
    if leave_type.is_paid and leave_type.default_annual_days > 0:
        balance = LeaveBalance.objects.select_for_update().get(
            employee=employee,
            leave_type=leave_type,
            year=start_date.year,
        )
        if balance.remaining_days < total_days:
            raise ValidationError(
                f"Insufficient {leave_type.name} balance. Remaining: {balance.remaining_days} days, Requested: {total_days} days."
            )

    leave_req = LeaveRequest.objects.create(
        employee=employee,
        leave_type=leave_type,
        start_date=start_date,
        end_date=end_date,
        total_days=total_days,
        reason=reason.strip(),
        supporting_document=supporting_document,
        status=LeaveRequest.Status.PENDING,
    )

    create_notification(
        recipient=employee.user,
        title="Leave Application Submitted",
        message=f"Your {leave_type.name} request ({start_date} to {end_date}, {total_days} days) is pending review.",
        category=Notification.Category.LEAVE,
        link="/leaves/",
    )

    # Notify HR and Admins
    for reviewer in CustomUser.objects.filter(role__in=[CustomUser.Role.ADMIN, CustomUser.Role.HR_MANAGER], is_active=True):
        if reviewer.id != employee.user_id:
            create_notification(
                recipient=reviewer,
                title="New Leave Approval Request",
                message=f"{employee.full_name} ({employee.employee_id}) requested {total_days} day(s) of {leave_type.name}.",
                category=Notification.Category.LEAVE,
                link="/leaves/approvals/",
            )

    record_audit_log(
        actor=employee.user,
        action="LEAVE_APPLIED",
        target_model="LeaveRequest",
        target_id=leave_req.pk,
        description=f"{employee.employee_id} applied for {leave_type.code} ({start_date} to {end_date}).",
        request=request,
    )
    return leave_req


@transaction.atomic
def review_leave_request(
    leave_request: LeaveRequest,
    *,
    approver,
    decision: str,
    remarks: str = "",
    request=None,
) -> LeaveRequest:
    leave_request = LeaveRequest.objects.select_for_update().get(pk=leave_request.pk)

    if leave_request.status != LeaveRequest.Status.PENDING:
        raise ValidationError("Only pending leave requests can be approved or rejected.")

    if leave_request.employee.user_id == approver.id and not approver.is_admin_role:
        raise ValidationError("You cannot approve or reject your own leave application.")

    if decision not in (LeaveRequest.Status.APPROVED, LeaveRequest.Status.REJECTED):
        raise ValidationError("Decision must be APPROVED or REJECTED.")

    leave_request.status = decision
    leave_request.approver = approver
    leave_request.approval_remarks = remarks.strip()
    leave_request.reviewed_at = timezone.now()

    if decision == LeaveRequest.Status.APPROVED:
        ensure_employee_leave_balances(leave_request.employee, leave_request.start_date.year)
        if leave_request.leave_type.is_paid and leave_request.leave_type.default_annual_days > 0:
            balance = LeaveBalance.objects.select_for_update().get(
                employee=leave_request.employee,
                leave_type=leave_request.leave_type,
                year=leave_request.start_date.year,
            )
            if balance.remaining_days < leave_request.total_days:
                raise ValidationError("Employee no longer has sufficient leave balance for approval.")
            balance.used_days += leave_request.total_days
            balance.save(update_fields=["used_days", "updated_at"])

        # Reflect approved leave in Attendance records (excluding holidays)
        _, billable_dates = calculate_leave_duration(leave_request.start_date, leave_request.end_date)
        for leave_date in billable_dates:
            shift = get_effective_shift(leave_request.employee, leave_date)
            Attendance.objects.update_or_create(
                employee=leave_request.employee,
                attendance_date=leave_date,
                defaults={
                    "shift": shift,
                    "status": Attendance.Status.ON_LEAVE,
                    "notes": f"Approved {leave_request.leave_type.name} (#{leave_request.pk})",
                },
            )

    leave_request.save()

    status_label = "Approved" if decision == LeaveRequest.Status.APPROVED else "Rejected"
    create_notification(
        recipient=leave_request.employee.user,
        title=f"Leave Request {status_label}",
        message=f"Your {leave_request.leave_type.name} request ({leave_request.start_date} to {leave_request.end_date}) was {status_label.lower()}."
        + (f" Remarks: {leave_request.approval_remarks}" if leave_request.approval_remarks else ""),
        category=Notification.Category.LEAVE,
        link="/leaves/",
        send_email=True,
    )

    record_audit_log(
        actor=approver,
        action=f"LEAVE_{decision}",
        target_model="LeaveRequest",
        target_id=leave_request.pk,
        description=f"{approver.username} {status_label.lower()} leave #{leave_request.pk} for {leave_request.employee.employee_id}.",
        request=request,
        metadata={"remarks": leave_request.approval_remarks},
    )
    return leave_request


@transaction.atomic
def cancel_leave_request(leave_request: LeaveRequest, *, actor, request=None) -> LeaveRequest:
    leave_request = LeaveRequest.objects.select_for_update().get(pk=leave_request.pk)
    if leave_request.status != LeaveRequest.Status.PENDING:
        raise ValidationError("Only pending leave requests can be cancelled.")
    if leave_request.employee.user_id != actor.id and not actor.is_management:
        raise ValidationError("You can only cancel your own pending leave requests.")
    leave_request.status = LeaveRequest.Status.CANCELLED
    leave_request.save(update_fields=["status", "updated_at"])
    record_audit_log(
        actor=actor,
        action="LEAVE_CANCELLED",
        target_model="LeaveRequest",
        target_id=leave_request.pk,
        description=f"Leave request #{leave_request.pk} cancelled.",
        request=request,
    )
    return leave_request
