from django.contrib import admin
from .models import AttendanceReport


@admin.register(AttendanceReport)
class AttendanceReportAdmin(admin.ModelAdmin):
    list_display = ("title", "report_type", "start_date", "end_date", "generated_by", "total_records", "generated_at")
    list_filter = ("report_type",)
