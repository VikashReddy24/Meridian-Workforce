from django.db import models
from core.models import TimestampedModel
from employees.models import Employee


class BiometricDevice(TimestampedModel):
    class Modality(models.TextChoices):
        FINGERPRINT = "FINGERPRINT", "Fingerprint Terminal"
        FACE = "FACE", "Face Recognition Terminal"
        MULTI = "MULTI", "Multi-Modal Terminal"

    device_id = models.CharField(max_length=64, unique=True, db_index=True)
    name = models.CharField(max_length=120)
    modality = models.CharField(max_length=20, choices=Modality.choices, default=Modality.FINGERPRINT)
    provider_name = models.CharField(max_length=80, default="SimulatedDevProvider")
    external_reference = models.CharField(
        max_length=160,
        blank=True,
        help_text="External hardware serial number or vendor cloud endpoint reference.",
    )
    location = models.CharField(max_length=140, blank=True)
    is_simulated = models.BooleanField(
        default=True,
        help_text="Indicates this device uses the development simulation provider rather than physical hardware.",
    )
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        sim_tag = " [SIMULATED]" if self.is_simulated else ""
        return f"{self.name} ({self.device_id}){sim_tag}"


class BiometricEnrollmentReference(TimestampedModel):
    """
    Stores ONLY external provider/device enrollment IDs.
    Raw fingerprint images and facial biometric templates are NEVER stored in the application database.
    """

    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="biometric_references")
    device = models.ForeignKey(BiometricDevice, on_delete=models.CASCADE, related_name="enrollments")
    external_subject_id = models.CharField(max_length=128)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["employee", "device"], name="unique_employee_biometric_device")
        ]

    def __str__(self) -> str:
        return f"{self.employee.employee_id} @ {self.device.device_id}"


class BiometricVerification(models.Model):
    class Status(models.TextChoices):
        SUCCESS = "SUCCESS", "Verified"
        FAILED = "FAILED", "Failed"
        ERROR = "ERROR", "Provider Error"

    employee = models.ForeignKey(
        Employee,
        on_delete=models.CASCADE,
        related_name="biometric_verifications",
    )
    device = models.ForeignKey(
        BiometricDevice,
        on_delete=models.SET_NULL,
        null=True,
        related_name="verifications",
    )
    modality = models.CharField(max_length=20, choices=BiometricDevice.Modality.choices)
    provider_name = models.CharField(max_length=80)
    is_simulated = models.BooleanField(default=True)
    status = models.CharField(max_length=20, choices=Status.choices, db_index=True)
    external_event_id = models.CharField(max_length=128, blank=True)
    message = models.CharField(max_length=255, blank=True)
    verified_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-verified_at"]
        indexes = [
            models.Index(fields=["employee", "verified_at"], name="bio_emp_verified_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.employee.employee_id} - {self.modality} ({self.status})"
