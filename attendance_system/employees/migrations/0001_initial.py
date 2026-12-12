import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
import core.validators


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("departments", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="EmployeeIDSequence",
            fields=[
                ("key", models.CharField(default="MW_EMP", max_length=32, primary_key=True, serialize=False)),
                ("last_number", models.PositiveIntegerField(default=0)),
            ],
        ),
        migrations.CreateModel(
            name="Employee",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("employee_id", models.CharField(db_index=True, max_length=32, unique=True)),
                ("first_name", models.CharField(max_length=100)),
                ("last_name", models.CharField(max_length=100)),
                ("email", models.EmailField(db_index=True, max_length=254, unique=True)),
                ("phone_number", models.CharField(blank=True, max_length=24)),
                (
                    "profile_photo",
                    models.ImageField(
                        blank=True,
                        null=True,
                        upload_to="employees/photos/",
                        validators=[core.validators.validate_image_upload],
                    ),
                ),
                ("designation", models.CharField(max_length=120)),
                ("address", models.TextField(blank=True)),
                ("date_of_joining", models.DateField(db_index=True)),
                (
                    "employment_status",
                    models.CharField(
                        choices=[
                            ("ACTIVE", "Active"),
                            ("ON_LEAVE", "On Leave"),
                            ("SUSPENDED", "Suspended"),
                            ("INACTIVE", "Inactive"),
                            ("TERMINATED", "Terminated"),
                        ],
                        db_index=True,
                        default="ACTIVE",
                        max_length=20,
                    ),
                ),
                (
                    "assigned_role",
                    models.CharField(
                        choices=[("ADMIN", "Administrator"), ("HR_MANAGER", "HR Manager"), ("EMPLOYEE", "Employee")],
                        default="EMPLOYEE",
                        max_length=20,
                    ),
                ),
                ("emergency_contact", models.CharField(blank=True, max_length=180)),
                (
                    "department",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="employees",
                        to="departments.department",
                    ),
                ),
                (
                    "user",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="employee_profile",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "ordering": ["employee_id"],
            },
        ),
        migrations.AddIndex(
            model_name="employee",
            index=models.Index(fields=["department", "employment_status"], name="emp_dept_status_idx"),
        ),
        migrations.AddIndex(
            model_name="employee",
            index=models.Index(fields=["last_name", "first_name"], name="emp_name_idx"),
        ),
    ]
