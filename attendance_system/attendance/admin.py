from django.contrib import admin
from .models import Attendance, QRTokenUsage


@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = (
        "employee",
        "attendance_date",
        "shift",
        "check_in_time",
        "check_out_time",
        "status",
        "total_work_hours",
        "overtime_hours",
        "late_minutes",
    )
    list_filter = ("status", "attendance_date", "check_in_method")
    search_fields = ("employee__employee_id", "employee__first_name", "employee__last_name")


@admin.register(QRTokenUsage)
class QRTokenUsageAdmin(admin.ModelAdmin):
    list_display = ("employee", "action_type", "token_jti", "used_at", "ip_address")
    search_fields = ("employee__employee_id", "token_jti")
