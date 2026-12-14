from datetime import date
from django.conf import settings
from django.db import models


class TimestampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Holiday(TimestampedModel):
    name = models.CharField(max_length=150)
    date = models.DateField(unique=True, db_index=True)
    description = models.TextField(blank=True)
    is_annual = models.BooleanField(
        default=False,
        help_text="When enabled, this holiday recurs every year on the same month and day.",
    )

    class Meta:
        ordering = ["date"]
        indexes = [
            models.Index(fields=["is_annual", "date"], name="core_hol_annual_date_idx"),
        ]

    @classmethod
    def is_holiday(cls, target_date: date) -> bool:
        if cls.objects.filter(date=target_date).exists():
            return True
        return cls.objects.filter(
            is_annual=True,
            date__month=target_date.month,
            date__day=target_date.day,
        ).exists()

    @classmethod
    def get_holiday_dates_between(cls, start_date: date, end_date: date) -> set[date]:
        exact_dates = set(
            cls.objects.filter(date__gte=start_date, date__lte=end_date).values_list("date", flat=True)
        )
        annual_holidays = list(cls.objects.filter(is_annual=True).values_list("date", flat=True))
        if annual_holidays:
            for year in range(start_date.year, end_date.year + 1):
                for h_date in annual_holidays:
                    try:
                        recurred = date(year, h_date.month, h_date.day)
                    except ValueError:
                        continue
                    if start_date <= recurred <= end_date:
                        exact_dates.add(recurred)
        return exact_dates

    def __str__(self) -> str:
        return f"{self.name} ({self.date})"


class AuditLog(models.Model):
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_logs",
    )
    action = models.CharField(max_length=100, db_index=True)
    target_model = models.CharField(max_length=100, db_index=True)
    target_id = models.CharField(max_length=64, blank=True)
    description = models.TextField()
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["target_model", "created_at"], name="core_audit_model_dt_idx"),
        ]

    def __str__(self) -> str:
        return f"[{self.created_at:%Y-%m-%d %H:%M}] {self.action} on {self.target_model}"
