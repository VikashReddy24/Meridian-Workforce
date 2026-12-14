from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from accounts.models import CustomUser
from core.models import TimestampedModel
from core.validators import validate_image_upload
from departments.models import Department


def format_employee_id(sequence_number: int) -> str:
    return f"MW-EMP-{sequence_number:04d}"


def _max_existing_employee_number() -> int:
    max_num = 0
    for emp_id in Employee.objects.filter(employee_id__startswith="MW-EMP-").values_list("employee_id", flat=True):
        suffix = emp_id.replace("MW-EMP-", "", 1)
        if suffix.isdigit():
            max_num = max(max_num, int(suffix))
    return max_num


def preview_next_employee_id() -> str:
    seq = EmployeeIDSequence.objects.filter(key="MW_EMP").first()
    current = max(seq.last_number if seq else 0, _max_existing_employee_number())
    return format_employee_id(current + 1)


def generate_next_employee_id() -> str:
    with transaction.atomic():
        seq, _ = EmployeeIDSequence.objects.select_for_update().get_or_create(
            key="MW_EMP",
            defaults={"last_number": 0},
        )
        next_number = max(seq.last_number, _max_existing_employee_number()) + 1
        candidate = format_employee_id(next_number)
        while Employee.objects.filter(employee_id=candidate).exists():
            next_number += 1
            candidate = format_employee_id(next_number)
        seq.last_number = next_number
        seq.save(update_fields=["last_number"])
        return candidate


class EmployeeIDSequence(models.Model):
    key = models.CharField(max_length=32, primary_key=True, default="MW_EMP")
    last_number = models.PositiveIntegerField(default=0)

    def __str__(self) -> str:
        return f"{self.key}: {self.last_number}"


class Employee(TimestampedModel):
    class EmploymentStatus(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        ON_LEAVE = "ON_LEAVE", "On Leave"
        SUSPENDED = "SUSPENDED", "Suspended"
        INACTIVE = "INACTIVE", "Inactive"
        TERMINATED = "TERMINATED", "Terminated"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="employee_profile",
    )
    employee_id = models.CharField(max_length=32, unique=True, db_index=True)
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    email = models.EmailField(unique=True, db_index=True)
    phone_number = models.CharField(max_length=24, blank=True)
    profile_photo = models.ImageField(
        upload_to="employees/photos/",
        blank=True,
        null=True,
        validators=[validate_image_upload],
    )
    department = models.ForeignKey(
        Department,
        on_delete=models.PROTECT,
        related_name="employees",
    )
    designation = models.CharField(max_length=120)
    address = models.TextField(blank=True)
    date_of_joining = models.DateField(db_index=True)
    employment_status = models.CharField(
        max_length=20,
        choices=EmploymentStatus.choices,
        default=EmploymentStatus.ACTIVE,
        db_index=True,
    )
    assigned_role = models.CharField(
        max_length=20,
        choices=CustomUser.Role.choices,
        default=CustomUser.Role.EMPLOYEE,
    )
    emergency_contact = models.CharField(max_length=180, blank=True)

    class Meta:
        ordering = ["employee_id"]
        indexes = [
            models.Index(fields=["department", "employment_status"], name="emp_dept_status_idx"),
            models.Index(fields=["last_name", "first_name"], name="emp_name_idx"),
        ]

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    @property
    def has_historical_records(self) -> bool:
        return self.attendances.exists() or self.leave_requests.exists()

    def deactivate(self):
        self.employment_status = self.EmploymentStatus.INACTIVE
        self.save(update_fields=["employment_status", "updated_at"])
        if self.user_id:
            self.user.is_active = False
            self.user.save(update_fields=["is_active", "updated_at"])

    def delete(self, *args, **kwargs):
        if self.has_historical_records:
            raise ValidationError(
                "Cannot permanently delete employee with existing attendance or leave history. Deactivate instead."
            )
        return super().delete(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.employee_id} — {self.full_name}"

