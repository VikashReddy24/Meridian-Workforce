from django.urls import path
from . import views

urlpatterns = [
    path("api/devices/", views.BiometricDeviceListCreateAPI.as_view(), name="api-biometric-devices"),
    path("api/verify/", views.BiometricVerifyAPI.as_view(), name="api-biometric-verify"),
    path("api/logs/", views.BiometricVerificationListAPI.as_view(), name="api-biometric-logs"),
]
