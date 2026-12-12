from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from .models import EmployeeShift, Shift


class ShiftSerializer(serializers.ModelSerializer):
    is_overnight = serializers.BooleanField(read_only=True)
    scheduled_work_hours = serializers.DecimalField(max_digits=5, decimal_places=2, read_only=True)

    class Meta:
        model = Shift
        fields = [
            "id",
            "name",
            "start_time",
            "end_time",
            "break_duration_minutes",
            "grace_period_minutes",
            "is_active",
            "is_overnight",
            "scheduled_work_hours",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate(self, attrs):
        instance = Shift(**{**({
            "name": self.instance.name,
            "start_time": self.instance.start_time,
            "end_time": self.instance.end_time,
            "break_duration_minutes": self.instance.break_duration_minutes,
            "grace_period_minutes": self.instance.grace_period_minutes,
            "is_active": self.instance.is_active,
        } if self.instance else {}), **attrs})
        try:
            instance.clean()
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"non_field_errors": exc.messages})
        return attrs


class EmployeeShiftSerializer(serializers.ModelSerializer):
    employee_code = serializers.CharField(source="employee.employee_id", read_only=True)
    employee_name = serializers.CharField(source="employee.full_name", read_only=True)
    shift_name = serializers.CharField(source="shift.name", read_only=True)

    class Meta:
        model = EmployeeShift
        fields = [
            "id",
            "employee",
            "employee_code",
            "employee_name",
            "shift",
            "shift_name",
            "start_date",
            "end_date",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate(self, attrs):
        instance = self.instance or EmployeeShift()
        for field_name in ("employee", "shift", "start_date", "end_date", "is_active"):
            if field_name in attrs:
                setattr(instance, field_name, attrs[field_name])
        try:
            instance.clean()
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"non_field_errors": exc.messages})
        return attrs

