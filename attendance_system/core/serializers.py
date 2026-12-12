from rest_framework import serializers
from .models import AuditLog, Holiday


class HolidaySerializer(serializers.ModelSerializer):
    class Meta:
        model = Holiday
        fields = ["id", "name", "date", "description", "is_annual", "created_at", "updated_at"]


class AuditLogSerializer(serializers.ModelSerializer):
    actor_username = serializers.CharField(source="actor.username", read_only=True, default="System")

    class Meta:
        model = AuditLog
        fields = ["id", "actor_username", "action", "target_model", "target_id", "description", "ip_address", "metadata", "created_at"]
