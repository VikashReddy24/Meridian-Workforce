from rest_framework import serializers
from .models import BiometricDevice, BiometricVerification


class BiometricDeviceSerializer(serializers.ModelSerializer):
    class Meta:
        model = BiometricDevice
        fields = [
            "id",
            "device_id",
            "name",
            "modality",
            "provider_name",
            "external_reference",
            "location",
            "is_simulated",
            "is_active",
        ]


class BiometricVerificationSerializer(serializers.ModelSerializer):
    employee_code = serializers.CharField(source="employee.employee_id", read_only=True)
    device_name = serializers.CharField(source="device.name", read_only=True, default="")

    class Meta:
        model = BiometricVerification
        fields = [
            "id",
            "employee",
            "employee_code",
            "device",
            "device_name",
            "modality",
            "provider_name",
            "is_simulated",
            "status",
            "external_event_id",
            "message",
            "verified_at",
        ]
