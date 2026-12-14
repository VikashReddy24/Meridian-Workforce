import json
from datetime import timedelta
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView
from accounts.models import CustomUser
from attendance.models import Attendance
from attendance.serializers import AttendanceSerializer
from core.demo_seed import get_demo_directory_status, seed_demo_workspace
from core.models import AuditLog, Holiday
from core.permissions import IsAdmin, IsAdminOrHR, IsAuthenticatedAndPasswordChanged, role_required
from core.services import record_audit_log
from departments.models import Department
from employees.models import Employee
from leave_management.models import LeaveBalance, LeaveRequest
from leave_management.serializers import LeaveBalanceSerializer, LeaveRequestSerializer
from leave_management.services import ensure_employee_leave_balances
from notifications.models import Notification
from shifts.serializers import ShiftSerializer
from shifts.services import get_effective_shift
from .forms import HolidayForm
from .serializers import AuditLogSerializer, HolidaySerializer


def _build_management_dashboard_context(user):
    today = timezone.localdate()
    active_employees = Employee.objects.filter(employment_status=Employee.EmploymentStatus.ACTIVE)
    total_employees = active_employees.count()

    today_attendance = Attendance.objects.filter(attendance_date=today, employee__employment_status=Employee.EmploymentStatus.ACTIVE)
    present_today = today_attendance.filter(status__in=[Attendance.Status.PRESENT, Attendance.Status.HALF_DAY]).count()
    late_today = today_attendance.filter(status=Attendance.Status.LATE).count()
    on_leave_today = today_attendance.filter(status=Attendance.Status.ON_LEAVE).count()

    is_holiday_today = Holiday.is_holiday(today)
    checked_in_total = present_today + late_today
    if is_holiday_today:
        absent_today = 0
        attendance_percentage = 100.0 if checked_in_total > 0 else 0.0
    else:
        absent_today = max(total_employees - checked_in_total - on_leave_today, 0)
        attendance_percentage = round((checked_in_total / total_employees) * 100, 1) if total_employees > 0 else 0.0

    # Department-wise breakdown for today
    dept_stats = []
    for dept in Department.objects.all():
        dept_total = active_employees.filter(department=dept).count()
        dept_present = today_attendance.filter(
            employee__department=dept,
            status__in=[Attendance.Status.PRESENT, Attendance.Status.LATE, Attendance.Status.HALF_DAY],
        ).count()
        dept_late = today_attendance.filter(employee__department=dept, status=Attendance.Status.LATE).count()
        dept_leave = today_attendance.filter(employee__department=dept, status=Attendance.Status.ON_LEAVE).count()
        dept_pct = round((dept_present / dept_total) * 100, 1) if dept_total > 0 else 0.0
        dept_stats.append({
            "id": dept.id,
            "name": dept.name,
            "code": dept.code,
            "total": dept_total,
            "present": dept_present,
            "late": dept_late,
            "on_leave": dept_leave,
            "percentage": dept_pct,
        })

    # Weekly trend (last 7 days)
    weekly_labels = []
    weekly_present = []
    weekly_late = []
    for offset in range(6, -1, -1):
        day = today - timedelta(days=offset)
        day_qs = Attendance.objects.filter(attendance_date=day)
        weekly_labels.append(day.strftime("%a %d"))
        weekly_present.append(day_qs.filter(status=Attendance.Status.PRESENT).count())
        weekly_late.append(day_qs.filter(status=Attendance.Status.LATE).count())

    # Monthly trend (last 30 days)
    monthly_labels = []
    monthly_rates = []
    for offset in range(29, -1, -1):
        day = today - timedelta(days=offset)
        monthly_labels.append(day.strftime("%b %d"))
        if total_employees > 0:
            day_checked = Attendance.objects.filter(
                attendance_date=day,
                status__in=[Attendance.Status.PRESENT, Attendance.Status.LATE, Attendance.Status.HALF_DAY],
            ).count()
            monthly_rates.append(round((day_checked / total_employees) * 100, 1))
        else:
            monthly_rates.append(0)

    pending_leaves = (
        LeaveRequest.objects.select_related("employee", "leave_type")
        .filter(status=LeaveRequest.Status.PENDING)
        .order_by("start_date")[:8]
    )
    recent_activities = AuditLog.objects.select_related("actor")[:10]

    chart_payload = {
        "weekly_labels": weekly_labels,
        "weekly_present": weekly_present,
        "weekly_late": weekly_late,
        "monthly_labels": monthly_labels,
        "monthly_rates": monthly_rates,
        "dept_labels": [d["name"] for d in dept_stats],
        "dept_rates": [d["percentage"] for d in dept_stats],
    }

    return {
        "today": today,
        "is_holiday_today": is_holiday_today,
        "total_employees": total_employees,
        "present_today": present_today + late_today,
        "on_time_today": present_today,
        "late_today": late_today,
        "on_leave_today": on_leave_today,
        "absent_today": absent_today,
        "attendance_percentage": attendance_percentage,
        "dept_stats": dept_stats,
        "pending_leaves": pending_leaves,
        "pending_leave_count": LeaveRequest.objects.filter(status=LeaveRequest.Status.PENDING).count(),
        "recent_activities": recent_activities,
        "chart_payload": chart_payload,
        "chart_payload_json": json.dumps(chart_payload),
    }


@login_required
def dashboard_view(request):
    user = request.user
    if user.is_admin_role:
        ctx = _build_management_dashboard_context(user)
        return render(request, "dashboards/admin_dashboard.html", ctx)
    if user.is_hr_role:
        ctx = _build_management_dashboard_context(user)
        return render(request, "dashboards/hr_dashboard.html", ctx)

    employee = getattr(user, "employee_profile", None)
    today = timezone.localdate()
    today_record = None
    assigned_shift = None
    leave_balances = []
    recent_attendance = []
    pending_leaves = []
    notifications = Notification.objects.filter(recipient=user)[:6]

    if employee:
        ensure_employee_leave_balances(employee, today.year)
        today_record = Attendance.objects.filter(employee=employee, attendance_date=today).first()
        assigned_shift = get_effective_shift(employee, today)
        leave_balances = LeaveBalance.objects.select_related("leave_type").filter(employee=employee, year=today.year)
        recent_attendance = Attendance.objects.select_related("shift").filter(employee=employee).order_by("-attendance_date")[:10]
        pending_leaves = LeaveRequest.objects.select_related("leave_type").filter(
            employee=employee,
            status=LeaveRequest.Status.PENDING,
        )

    return render(
        request,
        "dashboards/employee_dashboard.html",
        {
            "employee": employee,
            "today": today,
            "today_record": today_record,
            "assigned_shift": assigned_shift,
            "leave_balances": leave_balances,
            "recent_attendance": recent_attendance,
            "pending_leaves": pending_leaves,
            "notifications": notifications,
        },
    )


@login_required
def holiday_list_view(request):
    holidays = Holiday.objects.all()
    form = HolidayForm()
    if request.method == "POST":
        if not request.user.is_admin_role:
            messages.error(request, "Only administrators can modify holiday records.")
            return redirect("holidays")
        edit_id = request.POST.get("holiday_id")
        instance = get_object_or_404(Holiday, pk=edit_id) if edit_id else None
        form = HolidayForm(request.POST, instance=instance)
        if form.is_valid():
            holiday = form.save()
            record_audit_log(
                actor=request.user,
                action="HOLIDAY_SAVED",
                target_model="Holiday",
                target_id=holiday.pk,
                description=f"Saved holiday {holiday.name} ({holiday.date}).",
                request=request,
            )
            messages.success(request, f"Holiday '{holiday.name}' saved.")
            return redirect("holidays")
        messages.error(request, "Please correct the errors in the holiday form.")

    return render(request, "core/holidays.html", {"holidays": holidays, "form": form})


@role_required(CustomUser.Role.ADMIN)
def holiday_delete_view(request, pk):
    if request.method == "POST":
        holiday = get_object_or_404(Holiday, pk=pk)
        name = holiday.name
        holiday.delete()
        record_audit_log(
            actor=request.user,
            action="HOLIDAY_DELETED",
            target_model="Holiday",
            target_id=pk,
            description=f"Deleted holiday {name}.",
            request=request,
        )
        messages.success(request, f"Holiday '{name}' removed.")
    return redirect("holidays")


@role_required(CustomUser.Role.ADMIN)
def audit_log_list_view(request):
    logs = AuditLog.objects.select_related("actor")[:200]
    return render(request, "core/audit_logs.html", {"logs": logs})


class DashboardAPI(APIView):
    permission_classes = [IsAuthenticatedAndPasswordChanged]

    def get(self, request):
        user = request.user
        today = timezone.localdate()
        payload = {
            "today": today.isoformat(),
            "role": user.role,
            "unread_notifications": Notification.objects.filter(recipient=user, is_read=False).count(),
        }

        if user.is_management:
            ctx = _build_management_dashboard_context(user)
            payload["management"] = {
                "today": ctx["today"].isoformat(),
                "is_holiday_today": ctx["is_holiday_today"],
                "total_employees": ctx["total_employees"],
                "present_today": ctx["present_today"],
                "on_time_today": ctx["on_time_today"],
                "late_today": ctx["late_today"],
                "on_leave_today": ctx["on_leave_today"],
                "absent_today": ctx["absent_today"],
                "attendance_percentage": ctx["attendance_percentage"],
                "pending_leave_count": ctx["pending_leave_count"],
                "dept_stats": ctx["dept_stats"],
                "chart_payload": ctx["chart_payload"],
                "pending_leaves": LeaveRequestSerializer(ctx["pending_leaves"], many=True).data,
                "recent_activities": AuditLogSerializer(ctx["recent_activities"], many=True).data,
            }

        employee = getattr(user, "employee_profile", None)
        if employee:
            ensure_employee_leave_balances(employee, today.year)
            today_record = Attendance.objects.filter(employee=employee, attendance_date=today).first()
            assigned_shift = get_effective_shift(employee, today)
            leave_balances = LeaveBalance.objects.select_related("leave_type").filter(employee=employee, year=today.year)
            recent_attendance = (
                Attendance.objects.select_related("shift")
                .filter(employee=employee)
                .order_by("-attendance_date")[:10]
            )
            pending_leaves = LeaveRequest.objects.select_related("leave_type").filter(
                employee=employee,
                status=LeaveRequest.Status.PENDING,
            )
            payload["personal"] = {
                "today_record": AttendanceSerializer(today_record).data if today_record else None,
                "assigned_shift": ShiftSerializer(assigned_shift).data if assigned_shift else None,
                "leave_balances": LeaveBalanceSerializer(leave_balances, many=True).data,
                "recent_attendance": AttendanceSerializer(recent_attendance, many=True).data,
                "pending_leaves": LeaveRequestSerializer(pending_leaves, many=True).data,
            }
        else:
            payload["personal"] = None

        return Response(payload)


class HolidayListCreateAPI(generics.ListCreateAPIView):
    queryset = Holiday.objects.all()
    serializer_class = HolidaySerializer

    def get_permissions(self):
        if self.request.method in permissions.SAFE_METHODS:
            return [IsAuthenticatedAndPasswordChanged()]
        return [IsAdmin()]

    def perform_create(self, serializer):
        holiday = serializer.save()
        record_audit_log(
            actor=self.request.user,
            action="HOLIDAY_CREATED_API",
            target_model="Holiday",
            target_id=holiday.pk,
            description=f"Added holiday {holiday.name} ({holiday.date}).",
            request=self.request,
        )


class HolidayDetailAPI(generics.RetrieveUpdateDestroyAPIView):
    queryset = Holiday.objects.all()
    serializer_class = HolidaySerializer

    def get_permissions(self):
        if self.request.method in permissions.SAFE_METHODS:
            return [IsAuthenticatedAndPasswordChanged()]
        return [IsAdmin()]

    def perform_destroy(self, instance):
        name = instance.name
        pk = instance.pk
        instance.delete()
        record_audit_log(
            actor=self.request.user,
            action="HOLIDAY_DELETED_API",
            target_model="Holiday",
            target_id=pk,
            description=f"Deleted holiday {name}.",
            request=self.request,
        )


class AuditLogListAPI(generics.ListAPIView):
    queryset = AuditLog.objects.select_related("actor")
    serializer_class = AuditLogSerializer
    permission_classes = [IsAdmin]


class SeedDemoStatusAPI(APIView):
    permission_classes = [IsAdmin]

    def get(self, request):
        return Response(get_demo_directory_status(), status=status.HTTP_200_OK)


class SeedDemoDataAPI(APIView):
    permission_classes = [IsAdmin]

    def post(self, request):
        reset_existing = bool(request.data.get("reset_existing_demo_passwords", False))
        result = seed_demo_workspace(reset_existing_demo_passwords=reset_existing)
        record_audit_log(
            actor=request.user,
            action="DEMO_PASSWORDS_ROTATED_API" if reset_existing else "DEMO_DATASET_SEEDED_API",
            target_model="Workspace",
            target_id="seed_demo_data",
            description=(
                "Admin provisioned/synced demo role accounts with unique hashed passwords "
                f"(created={result['created_count']}, rotated={result['rotated_count']}, preserved={result['preserved_count']})."
            ),
            request=request,
        )
        return Response(
            {
                "message": (
                    "Demo roles, departments, shifts, leaves, and attendance records synchronized safely with unique per-account passwords."
                ),
                "created_count": result["created_count"],
                "rotated_count": result["rotated_count"],
                "preserved_count": result["preserved_count"],
                "one_time_credentials": result["one_time_credentials"],
                "accounts": result["directory"]["accounts"],
                "counts": result["directory"]["counts"],
            },
            status=status.HTTP_200_OK,
        )
