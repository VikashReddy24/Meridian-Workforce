from decimal import Decimal
from django.conf import settings
from django.db import models
from core.models import TimestampedModel
from employees.models import Employee
from shifts.models import Shift


class Attendance(TimestampedModel):
    class Status(models.TextChoices):
        PRESENT = "PRESENT", "Present"
        ABSENT = "ABSENT", "Absent"
        LATE = "LATE", "Late"
        HALF_DAY = "HALF_DAY", "Half Day"
        ON_LEAVE = "ON_LEAVE", "On Leave"

    class Method(models.TextChoices):
        WEB = "WEB", "Web Portal"
        QR = "QR", "QR Code"
        BIOMETRIC = "BIOMETRIC", "Biometric Device"
        ADMIN = "ADMIN", "Admin Correction"

    employee = models.ForeignKey(
        Employee,
        on_delete=models.CASCADE,
        related_name="attendances",
    )
    shift = models.ForeignKey(
        Shift,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="attendance_records",
    )
    attendance_date = models.DateField(db_index=True)
    check_in_time = models.DateTimeField(null=True, blank=True)
    check_out_time = models.DateTimeField(null=True, blank=True)
    check_in_method = models.CharField(
        max_length=20,
        choices=Method.choices,
        default=Method.WEB,
    )
    check_out_method = models.CharField(
        max_length=20,
        choices=Method.choices,
        blank=True,
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PRESENT,
        db_index=True,
    )
    total_work_hours = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    overtime_hours = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    late_minutes = models.PositiveIntegerField(default=0)
    location_lat = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    location_lng = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    location_label = models.CharField(max_length=160, blank=True)
    notes = models.TextField(blank=True)
    correction_reason = models.TextField(blank=True)
    corrected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="corrected_attendances",
    )

    class Meta:
        ordering = ["-attendance_date", "employee__employee_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["employee", "attendance_date"],
                name="unique_employee_attendance_date",
            )
        ]
        indexes = [
            models.Index(fields=["attendance_date", "status"], name="att_date_status_idx"),
            models.Index(fields=["employee", "attendance_date"], name="att_emp_date_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.employee.employee_id} | {self.attendance_date} | {self.status}"


class QRTokenUsage(models.Model):
    token_jti = models.CharField(max_length=64, unique=True, db_index=True)
    employee = models.ForeignKey(
        Employee,
        on_delete=models.CASCADE,
        related_name="qr_token_usages",
    )
    action_type = models.CharField(max_length=20)
    used_at = models.DateTimeField(auto_now_add=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["-used_at"]

    def __str__(self) -> str:
        return f"{self.employee.employee_id} - {self.action_type} ({self.token_jti[:8]})"
