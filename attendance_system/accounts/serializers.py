from rest_framework import serializers
from .models import CustomUser


class UserSerializer(serializers.ModelSerializer):
    role_display = serializers.CharField(source="get_role_display", read_only=True)
    full_name = serializers.SerializerMethodField()

    class Meta:
        model = CustomUser
        fields = [
            "id",
            "email",
            "first_name",
            "last_name",
            "full_name",
            "role",
            "role_display",
            "phone_number",
            "must_change_password",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "email", "must_change_password", "created_at", "updated_at"]

    def get_full_name(self, obj) -> str:
        return obj.get_full_name() or obj.email
