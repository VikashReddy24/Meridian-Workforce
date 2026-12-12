from django.contrib import admin
from .models import Employee


@admin.register(Employee)
class EmployeeAdmin(admin.ModelAdmin):
    list_display = (
        "employee_id",
        "first_name",
        "last_name",
        "email",
        "department",
        "designation",
        "employment_status",
        "assigned_role",
    )
    list_filter = ("department", "employment_status", "assigned_role")
    search_fields = ("employee_id", "first_name", "last_name", "email", "designation")
