import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("employees", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="BiometricDevice",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("device_id", models.CharField(db_index=True, max_length=64, unique=True)),
                ("name", models.CharField(max_length=120)),
                (
                    "modality",
                    models.CharField(
                        choices=[
                            ("FINGERPRINT", "Fingerprint Terminal"),
                            ("FACE", "Face Recognition Terminal"),
                            ("MULTI", "Multi-Modal Terminal"),
                        ],
                        default="FINGERPRINT",
                        max_length=20,
                    ),
                ),
                ("provider_name", models.CharField(default="SimulatedDevProvider", max_length=80)),
                (
                    "external_reference",
                    models.CharField(
                        blank=True,
                        help_text="External hardware serial number or vendor cloud endpoint reference.",
                        max_length=160,
                    ),
                ),
                ("location", models.CharField(blank=True, max_length=140)),
                (
                    "is_simulated",
                    models.BooleanField(
                        default=True,
                        help_text="Indicates this device uses the development simulation provider rather than physical hardware.",
                    ),
                ),
                ("is_active", models.BooleanField(db_index=True, default=True)),
            ],
            options={
                "ordering": ["name"],
            },
        ),
        migrations.CreateModel(
            name="BiometricEnrollmentReference",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("external_subject_id", models.CharField(max_length=128)),
                ("is_active", models.BooleanField(default=True)),
                (
                    "device",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="enrollments",
                        to="biometrics.biometricdevice",
                    ),
                ),
                (
                    "employee",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="biometric_references",
                        to="employees.employee",
                    ),
                ),
            ],
        ),
        migrations.CreateModel(
            name="BiometricVerification",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                (
                    "modality",
                    models.CharField(
                        choices=[
                            ("FINGERPRINT", "Fingerprint Terminal"),
                            ("FACE", "Face Recognition Terminal"),
                            ("MULTI", "Multi-Modal Terminal"),
                        ],
                        max_length=20,
                    ),
                ),
                ("provider_name", models.CharField(max_length=80)),
                ("is_simulated", models.BooleanField(default=True)),
                (
                    "status",
                    models.CharField(
                        choices=[("SUCCESS", "Verified"), ("FAILED", "Failed"), ("ERROR", "Provider Error")],
                        db_index=True,
                        max_length=20,
                    ),
                ),
                ("external_event_id", models.CharField(blank=True, max_length=128)),
                ("message", models.CharField(blank=True, max_length=255)),
                ("verified_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                (
                    "device",
                    models.ForeignKey(
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="verifications",
                        to="biometrics.biometricdevice",
                    ),
                ),
                (
                    "employee",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="biometric_verifications",
                        to="employees.employee",
                    ),
                ),
            ],
            options={
                "ordering": ["-verified_at"],
            },
        ),
        migrations.AddConstraint(
            model_name="biometricenrollmentreference",
            constraint=models.UniqueConstraint(fields=("employee", "device"), name="unique_employee_biometric_device"),
        ),
        migrations.AddIndex(
            model_name="biometricverification",
            index=models.Index(fields=["employee", "verified_at"], name="bio_emp_verified_idx"),
        ),
    ]
