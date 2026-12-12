from django.contrib import admin
from .models import BiometricDevice, BiometricEnrollmentReference, BiometricVerification


@admin.register(BiometricDevice)
class BiometricDeviceAdmin(admin.ModelAdmin):
    list_display = ("device_id", "name", "modality", "provider_name", "is_simulated", "is_active")
    list_filter = ("modality", "is_simulated", "is_active")


@admin.register(BiometricEnrollmentReference)
class BiometricEnrollmentReferenceAdmin(admin.ModelAdmin):
    list_display = ("employee", "device", "external_subject_id", "is_active")


@admin.register(BiometricVerification)
class BiometricVerificationAdmin(admin.ModelAdmin):
    list_display = ("employee", "device", "modality", "status", "is_simulated", "verified_at")
    list_filter = ("status", "is_simulated", "modality")
