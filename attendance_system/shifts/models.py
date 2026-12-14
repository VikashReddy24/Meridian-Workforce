from decimal import Decimal, ROUND_HALF_UP
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from core.models import TimestampedModel
from employees.models import Employee


class Shift(TimestampedModel):
    name = models.CharField(max_length=100, unique=True)
    start_time = models.TimeField()
    end_time = models.TimeField()
    break_duration_minutes = models.PositiveIntegerField(default=30)
    grace_period_minutes = models.PositiveIntegerField(default=15)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["start_time", "name"]

    @property
    def is_overnight(self) -> bool:
        return self.end_time <= self.start_time

    @property
    def total_span_minutes(self) -> int:
        start_m = self.start_time.hour * 60 + self.start_time.minute
        end_m = self.end_time.hour * 60 + self.end_time.minute
        if self.is_overnight:
            return (24 * 60 - start_m) + end_m
        return end_m - start_m

    @property
    def scheduled_work_minutes(self) -> int:
        return max(self.total_span_minutes - self.break_duration_minutes, 0)

    @property
    def scheduled_work_hours(self) -> Decimal:
        hours = Decimal(self.scheduled_work_minutes) / Decimal(60)
        return hours.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    def clean(self):
        if self.total_span_minutes <= 0:
            raise ValidationError("Shift duration must be greater than zero minutes.")
        if self.break_duration_minutes >= self.total_span_minutes:
            raise ValidationError("Break duration cannot exceed total shift duration.")

    def __str__(self) -> str:
        overnight_tag = " (Overnight)" if self.is_overnight else ""
        return f"{self.name} ({self.start_time:%H:%M} - {self.end_time:%H:%M}{overnight_tag})"


class EmployeeShift(TimestampedModel):
    employee = models.ForeignKey(
        Employee,
        on_delete=models.CASCADE,
        related_name="shift_assignments",
    )
    shift = models.ForeignKey(
        Shift,
        on_delete=models.PROTECT,
        related_name="assignments",
    )
    start_date = models.DateField(db_index=True)
    end_date = models.DateField(null=True, blank=True, db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["-start_date", "employee__employee_id"]
        indexes = [
            models.Index(fields=["employee", "is_active", "start_date", "end_date"], name="empshift_active_range_idx"),
        ]

    def clean(self):
        if self.end_date and self.end_date < self.start_date:
            raise ValidationError("Assignment end date cannot be earlier than start date.")
        if not self.is_active:
            return

        overlapping = EmployeeShift.objects.filter(
            employee=self.employee,
            is_active=True,
        )
        if self.pk:
            overlapping = overlapping.exclude(pk=self.pk)

        # Overlap condition: existing.start_date <= self.end_date (or self.end_date is None)
        # AND (existing.end_date is None OR existing.end_date >= self.start_date)
        if self.end_date:
            overlapping = overlapping.filter(start_date__lte=self.end_date)
        overlapping = overlapping.filter(Q(end_date__isnull=True) | Q(end_date__gte=self.start_date))

        if overlapping.exists():
            raise ValidationError(
                "This employee already has an active overlapping shift assignment for the selected date range."
            )

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        end_label = self.end_date.isoformat() if self.end_date else "Ongoing"
        return f"{self.employee.employee_id} -> {self.shift.name} ({self.start_date} to {end_label})"
