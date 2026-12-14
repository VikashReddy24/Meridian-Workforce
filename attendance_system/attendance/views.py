from datetime import datetime
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView
from accounts.models import CustomUser
from biometrics.models import BiometricDevice, BiometricVerification
from core.permissions import IsAdmin, IsAuthenticatedAndPasswordChanged, role_required
from departments.models import Department
from employees.models import Employee
from .models import Attendance
from .serializers import AttendanceSerializer
from .services import (
    correct_attendance,
    generate_qr_token_for_employee,
    perform_check_in,
    perform_check_out,
    verify_and_process_qr_token,
)


def _parse_iso_datetime(value: str) -> datetime:
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    parsed = datetime.fromisoformat(normalized)
    if timezone.is_naive(parsed):
        return timezone.make_aware(parsed, timezone.get_current_timezone())
    return parsed


@login_required
def attendance_list_view(request):
    qs = Attendance.objects.select_related("employee", "employee__department", "shift", "corrected_by")

    if not request.user.is_management:
        qs = qs.filter(employee__user=request.user)

    date_filter = request.GET.get("date", "").strip()
    dept_filter = request.GET.get("department", "").strip()
    emp_filter = request.GET.get("employee", "").strip()
    status_filter = request.GET.get("status", "").strip()

    if date_filter:
        qs = qs.filter(attendance_date=date_filter)
    if status_filter:
        qs = qs.filter(status=status_filter)
    if request.user.is_management:
        if dept_filter:
            qs = qs.filter(employee__department_id=dept_filter)
        if emp_filter:
            qs = qs.filter(employee_id=emp_filter)

    paginator = Paginator(qs.order_by("-attendance_date", "employee__employee_id"), 20)
    page_obj = paginator.get_page(request.GET.get("page"))

    employee = getattr(request.user, "employee_profile", None)
    today = timezone.localdate()
    today_record = Attendance.objects.filter(employee=employee, attendance_date=today).first() if employee else None

    biometric_devices = BiometricDevice.objects.filter(is_active=True)
    recent_biometric_logs = (
        BiometricVerification.objects.select_related("employee", "device")[:6]
        if request.user.is_management
        else BiometricVerification.objects.select_related("device").filter(employee=employee)[:6]
        if employee
        else []
    )

    return render(
        request,
        "attendance/attendance_list.html",
        {
            "page_obj": page_obj,
            "today_record": today_record,
            "departments": Department.objects.all() if request.user.is_management else [],
            "employees": Employee.objects.filter(employment_status=Employee.EmploymentStatus.ACTIVE)
            if request.user.is_management
            else [],
            "status_choices": Attendance.Status.choices,
            "date_filter": date_filter,
            "dept_filter": dept_filter,
            "emp_filter": emp_filter,
            "status_filter": status_filter,
            "biometric_devices": biometric_devices,
            "recent_biometric_logs": recent_biometric_logs,
        },
    )


@login_required
def qr_scanner_view(request):
    employee = getattr(request.user, "employee_profile", None)
    qr_bundle = generate_qr_token_for_employee(employee) if employee else None
    return render(
        request,
        "attendance/qr_scanner.html",
        {"employee": employee, "qr_bundle": qr_bundle},
    )


@role_required(CustomUser.Role.ADMIN)
def attendance_correct_view(request, pk):
    attendance = get_object_or_404(Attendance, pk=pk)
    if request.method == "POST":
        new_status = request.POST.get("status", attendance.status)
        reason = request.POST.get("correction_reason", "").strip()
        in_str = request.POST.get("check_in_time", "").strip()
        out_str = request.POST.get("check_out_time", "").strip()
        notes = request.POST.get("notes", "").strip()

        try:
            in_dt = _parse_iso_datetime(in_str) if in_str else None
            out_dt = _parse_iso_datetime(out_str) if out_str else None
            correct_attendance(
                attendance,
                actor=request.user,
                status=new_status,
                check_in_time=in_dt,
                check_out_time=out_dt,
                correction_reason=reason,
                notes=notes,
                request=request,
            )
            messages.success(request, f"Attendance record #{attendance.pk} corrected and logged in audit trail.")
        except (ValidationError, ValueError) as exc:
            msg = exc.message if hasattr(exc, "message") else str(exc)
            messages.error(request, msg)
    return redirect("attendance-list")


class CheckInAPI(APIView):
    permission_classes = [IsAuthenticatedAndPasswordChanged]

    def post(self, request):
        employee = getattr(request.user, "employee_profile", None)
        if not employee:
            return Response({"detail": "No employee profile is linked to this account."}, status=status.HTTP_400_BAD_REQUEST)
        lat = request.data.get("location_lat")
        lng = request.data.get("location_lng")
        label = request.data.get("location_label", "")
        try:
            record = perform_check_in(
                employee,
                method=Attendance.Method.WEB,
                location_lat=lat,
                location_lng=lng,
                location_label=label,
                actor=request.user,
                request=request,
            )
        except ValidationError as exc:
            return Response({"detail": exc.messages[0] if hasattr(exc, "messages") else str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(AttendanceSerializer(record).data, status=status.HTTP_201_CREATED)


class CheckOutAPI(APIView):
    permission_classes = [IsAuthenticatedAndPasswordChanged]

    def post(self, request):
        employee = getattr(request.user, "employee_profile", None)
        if not employee:
            return Response({"detail": "No employee profile is linked to this account."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            record = perform_check_out(
                employee,
                method=Attendance.Method.WEB,
                actor=request.user,
                request=request,
            )
        except ValidationError as exc:
            return Response({"detail": exc.messages[0] if hasattr(exc, "messages") else str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(AttendanceSerializer(record).data, status=status.HTTP_200_OK)


class QRTokenGenerateAPI(APIView):
    permission_classes = [IsAuthenticatedAndPasswordChanged]

    def get(self, request):
        employee = getattr(request.user, "employee_profile", None)
        if not employee:
            return Response({"detail": "No employee profile linked to this account."}, status=status.HTTP_400_BAD_REQUEST)
        return Response(generate_qr_token_for_employee(employee))


class QRTokenVerifyAPI(APIView):
    permission_classes = [IsAuthenticatedAndPasswordChanged]

    def post(self, request):
        token = request.data.get("token", "")
        if not token:
            return Response({"detail": "QR token is required."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            attendance, action_type = verify_and_process_qr_token(token, scanner_user=request.user, request=request)
        except ValidationError as exc:
            return Response({"detail": exc.messages[0] if hasattr(exc, "messages") else str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            {
                "action": action_type,
                "message": f"QR {action_type.replace('_', ' ').title()} confirmed for {attendance.employee.full_name}.",
                "attendance": AttendanceSerializer(attendance).data,
            },
            status=status.HTTP_200_OK,
        )


class AttendanceListAPI(generics.ListAPIView):
    serializer_class = AttendanceSerializer
    permission_classes = [IsAuthenticatedAndPasswordChanged]
    filterset_fields = ["attendance_date", "status", "employee"]

    def get_queryset(self):
        qs = Attendance.objects.select_related("employee", "employee__department", "shift")
        if self.request.user.is_management:
            return qs
        return qs.filter(employee__user=self.request.user)


class AttendanceCorrectionAPI(APIView):
    permission_classes = [IsAdmin]

    def post(self, request, pk):
        attendance = get_object_or_404(Attendance, pk=pk)
        try:
            in_str = request.data.get("check_in_time")
            out_str = request.data.get("check_out_time")
            in_dt = _parse_iso_datetime(str(in_str)) if in_str else attendance.check_in_time
            out_dt = _parse_iso_datetime(str(out_str)) if out_str else attendance.check_out_time
            updated = correct_attendance(
                attendance,
                actor=request.user,
                status=request.data.get("status", attendance.status),
                check_in_time=in_dt,
                check_out_time=out_dt,
                correction_reason=request.data.get("correction_reason", ""),
                notes=request.data.get("notes", ""),
                request=request,
            )
        except ValidationError as exc:
            msg = exc.messages[0] if hasattr(exc, "messages") else str(exc)
            return Response({"detail": msg}, status=status.HTTP_400_BAD_REQUEST)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(AttendanceSerializer(updated).data)

