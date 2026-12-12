from django.contrib import admin
from .models import AuditLog, Holiday


@admin.register(Holiday)
class HolidayAdmin(admin.ModelAdmin):
    list_display = ("name", "date", "is_annual", "created_at")
    list_filter = ("is_annual",)
    search_fields = ("name",)


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "actor", "action", "target_model", "target_id", "ip_address")
    list_filter = ("action", "target_model")
    search_fields = ("actor__username", "description", "target_id")
