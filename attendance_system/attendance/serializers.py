from rest_framework import serializers
from .models import Attendance


class AttendanceSerializer(serializers.ModelSerializer):
    employee_code = serializers.CharField(source="employee.employee_id", read_only=True)
    employee_name = serializers.CharField(source="employee.full_name", read_only=True)
    department_name = serializers.CharField(source="employee.department.name", read_only=True)
    shift_name = serializers.CharField(source="shift.name", read_only=True, default="")
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = Attendance
        fields = [
            "id",
            "employee",
            "employee_code",
            "employee_name",
            "department_name",
            "shift",
            "shift_name",
            "attendance_date",
            "check_in_time",
            "check_out_time",
            "check_in_method",
            "check_out_method",
            "status",
            "status_display",
            "total_work_hours",
            "overtime_hours",
            "late_minutes",
            "location_lat",
            "location_lng",
            "location_label",
            "notes",
            "correction_reason",
            "corrected_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "employee",
            "total_work_hours",
            "overtime_hours",
            "late_minutes",
            "corrected_by",
            "created_at",
            "updated_at",
        ]
