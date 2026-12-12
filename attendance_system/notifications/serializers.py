from rest_framework import serializers
from .models import Notification


class NotificationSerializer(serializers.ModelSerializer):
    category_display = serializers.CharField(source="get_category_display", read_only=True)

    class Meta:
        model = Notification
        fields = [
            "id",
            "title",
            "message",
            "category",
            "category_display",
            "is_read",
            "read_at",
            "link",
            "created_at",
        ]
        read_only_fields = ["id", "read_at", "created_at"]
