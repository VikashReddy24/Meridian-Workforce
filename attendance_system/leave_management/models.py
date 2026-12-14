from decimal import Decimal
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from core.models import TimestampedModel
from core.validators import validate_document_upload
from employees.models import Employee


class LeaveType(TimestampedModel):
    name = models.CharField(max_length=80, unique=True)
    code = models.CharField(max_length=20, unique=True, db_index=True)
    default_annual_days = models.DecimalField(max_digits=5, decimal_places=1, default=Decimal("12.0"))
    is_paid = models.BooleanField(default=True)
    requires_document = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["name"]

    def save(self, *args, **kwargs):
        if self.code:
            self.code = self.code.strip().upper()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.name} ({self.code})"


class LeaveBalance(TimestampedModel):
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="leave_balances")
    leave_type = models.ForeignKey(LeaveType, on_delete=models.CASCADE, related_name="balances")
    year = models.PositiveIntegerField(db_index=True)
    total_allocated = models.DecimalField(max_digits=5, decimal_places=1, default=Decimal("0.0"))
    used_days = models.DecimalField(max_digits=5, decimal_places=1, default=Decimal("0.0"))

    class Meta:
        ordering = ["-year", "leave_type__name"]
        constraints = [
            models.UniqueConstraint(
                fields=["employee", "leave_type", "year"],
                name="unique_employee_leave_type_year",
            )
        ]

    @property
    def remaining_days(self) -> Decimal:
        return max(self.total_allocated - self.used_days, Decimal("0.0"))

    def __str__(self) -> str:
        return f"{self.employee.employee_id} | {self.leave_type.code} {self.year}: {self.remaining_days} left"


class LeaveRequest(TimestampedModel):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        CANCELLED = "CANCELLED", "Cancelled"

    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="leave_requests")
    leave_type = models.ForeignKey(LeaveType, on_delete=models.PROTECT, related_name="requests")
    start_date = models.DateField(db_index=True)
    end_date = models.DateField(db_index=True)
    total_days = models.DecimalField(max_digits=5, decimal_places=1, default=Decimal("1.0"))
    reason = models.TextField()
    supporting_document = models.FileField(
        upload_to="leaves/documents/",
        blank=True,
        null=True,
        validators=[validate_document_upload],
    )
    application_date = models.DateTimeField(auto_now_add=True, db_index=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    approver = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_leave_requests",
    )
    approval_remarks = models.TextField(blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-application_date"]
        indexes = [
            models.Index(fields=["employee", "status", "start_date", "end_date"], name="leave_emp_status_range_idx"),
        ]

    def clean(self):
        if self.end_date and self.start_date and self.end_date < self.start_date:
            raise ValidationError("Leave end date cannot be earlier than start date.")

    def __str__(self) -> str:
        return f"{self.employee.employee_id} | {self.leave_type.code} ({self.start_date} - {self.end_date}) [{self.status}]"
