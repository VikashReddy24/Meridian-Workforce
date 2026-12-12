from decimal import Decimal
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("employees", "0001_initial"),
        ("shifts", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Attendance",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("attendance_date", models.DateField(db_index=True)),
                ("check_in_time", models.DateTimeField(blank=True, null=True)),
                ("check_out_time", models.DateTimeField(blank=True, null=True)),
                (
                    "check_in_method",
                    models.CharField(
                        choices=[
                            ("WEB", "Web Portal"),
                            ("QR", "QR Code"),
                            ("BIOMETRIC", "Biometric Device"),
                            ("ADMIN", "Admin Correction"),
                        ],
                        default="WEB",
                        max_length=20,
                    ),
                ),
                (
                    "check_out_method",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("WEB", "Web Portal"),
                            ("QR", "QR Code"),
                            ("BIOMETRIC", "Biometric Device"),
                            ("ADMIN", "Admin Correction"),
                        ],
                        max_length=20,
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("PRESENT", "Present"),
                            ("ABSENT", "Absent"),
                            ("LATE", "Late"),
                            ("HALF_DAY", "Half Day"),
                            ("ON_LEAVE", "On Leave"),
                        ],
                        db_index=True,
                        default="PRESENT",
                        max_length=20,
                    ),
                ),
                ("total_work_hours", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=5)),
                ("overtime_hours", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=5)),
                ("late_minutes", models.PositiveIntegerField(default=0)),
                ("location_lat", models.DecimalField(blank=True, decimal_places=6, max_digits=9, null=True)),
                ("location_lng", models.DecimalField(blank=True, decimal_places=6, max_digits=9, null=True)),
                ("location_label", models.CharField(blank=True, max_length=160)),
                ("notes", models.TextField(blank=True)),
                ("correction_reason", models.TextField(blank=True)),
                (
                    "corrected_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="corrected_attendances",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "employee",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="attendances",
                        to="employees.employee",
                    ),
                ),
                (
                    "shift",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="attendance_records",
                        to="shifts.shift",
                    ),
                ),
            ],
            options={
                "ordering": ["-attendance_date", "employee__employee_id"],
            },
        ),
        migrations.CreateModel(
            name="QRTokenUsage",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("token_jti", models.CharField(db_index=True, max_length=64, unique=True)),
                ("action_type", models.CharField(max_length=20)),
                ("used_at", models.DateTimeField(auto_now_add=True)),
                ("ip_address", models.GenericIPAddressField(blank=True, null=True)),
                (
                    "employee",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="qr_token_usages",
                        to="employees.employee",
                    ),
                ),
            ],
            options={
                "ordering": ["-used_at"],
            },
        ),
        migrations.AddConstraint(
            model_name="attendance",
            constraint=models.UniqueConstraint(fields=("employee", "attendance_date"), name="unique_employee_attendance_date"),
        ),
        migrations.AddIndex(
            model_name="attendance",
            index=models.Index(fields=["attendance_date", "status"], name="att_date_status_idx"),
        ),
        migrations.AddIndex(
            model_name="attendance",
            index=models.Index(fields=["employee", "attendance_date"], name="att_emp_date_idx"),
        ),
    ]
