from django.contrib import admin
from .models import EmployeeShift, Shift


@admin.register(Shift)
class ShiftAdmin(admin.ModelAdmin):
    list_display = ("name", "start_time", "end_time", "break_duration_minutes", "grace_period_minutes", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name",)


@admin.register(EmployeeShift)
class EmployeeShiftAdmin(admin.ModelAdmin):
    list_display = ("employee", "shift", "start_date", "end_date", "is_active")
    list_filter = ("is_active", "shift")
    search_fields = ("employee__employee_id", "employee__first_name", "employee__last_name")
