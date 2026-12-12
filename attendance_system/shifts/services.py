from datetime import date, datetime, timedelta
from django.db.models import Q
from django.utils import timezone
from .models import EmployeeShift, Shift


def get_effective_shift_assignment(employee, target_date: date):
    return (
        EmployeeShift.objects.select_related("shift")
        .filter(
            employee=employee,
            is_active=True,
            shift__is_active=True,
            start_date__lte=target_date,
        )
        .filter(Q(end_date__isnull=True) | Q(end_date__gte=target_date))
        .order_by("-start_date")
        .first()
    )


def get_effective_shift(employee, target_date: date):
    assignment = get_effective_shift_assignment(employee, target_date)
    return assignment.shift if assignment else None


def get_shift_window(shift: Shift, attendance_date: date):
    """Return timezone-aware (start_dt, end_dt, grace_deadline_dt) for a given attendance_date."""
    tz = timezone.get_current_timezone()
    start_dt = timezone.make_aware(datetime.combine(attendance_date, shift.start_time), tz)
    end_date = attendance_date + timedelta(days=1) if shift.is_overnight else attendance_date
    end_dt = timezone.make_aware(datetime.combine(end_date, shift.end_time), tz)
    grace_deadline_dt = start_dt + timedelta(minutes=shift.grace_period_minutes)
    return start_dt, end_dt, grace_deadline_dt


def resolve_attendance_date_for_now(employee, now_dt=None) -> date:
    """
    Determines the proper attendance date for a timestamp, accounting for overnight shifts
    that started the previous calendar day and are still active past midnight.
    """
    local_now = timezone.localtime(now_dt or timezone.now())
    today = local_now.date()
    yesterday = today - timedelta(days=1)

    yesterday_shift = get_effective_shift(employee, yesterday)
    if yesterday_shift and yesterday_shift.is_overnight:
        _, yesterday_end_dt, _ = get_shift_window(yesterday_shift, yesterday)
        # Allow a 2-hour post-shift checkout buffer for overnight shifts
        if local_now <= yesterday_end_dt + timedelta(hours=2):
            # If the employee already has an open check-in yesterday or is checking in right after midnight
            if local_now.time() < yesterday_shift.end_time or employee.attendances.filter(
                attendance_date=yesterday, check_out_time__isnull=True
            ).exists():
                return yesterday
    return today
