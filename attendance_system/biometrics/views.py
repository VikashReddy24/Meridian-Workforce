from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView
from core.permissions import IsAdmin, IsAuthenticatedAndPasswordChanged
from employees.models import Employee
from .models import BiometricDevice, BiometricVerification
from .serializers import BiometricDeviceSerializer, BiometricVerificationSerializer
from .services import process_biometric_attendance


class BiometricDeviceListCreateAPI(generics.ListCreateAPIView):
    queryset = BiometricDevice.objects.all()
    serializer_class = BiometricDeviceSerializer

    def get_permissions(self):
        if self.request.method in permissions.SAFE_METHODS:
            return [IsAuthenticatedAndPasswordChanged()]
        return [IsAdmin()]


class BiometricVerifyAPI(APIView):
    permission_classes = [IsAuthenticatedAndPasswordChanged]

    def post(self, request):
        device_id = request.data.get("device_id")
        device = get_object_or_404(BiometricDevice, pk=device_id)

        target_emp_id = request.data.get("employee_id")
        if target_emp_id and request.user.is_management:
            employee = get_object_or_404(Employee, pk=target_emp_id)
        else:
            employee = getattr(request.user, "employee_profile", None)
            if not employee:
                return Response({"detail": "No employee profile linked to user."}, status=status.HTTP_400_BAD_REQUEST)

        assertion_payload = {
            "simulate_outcome": request.data.get("simulate_outcome", "success"),
            "device_assertion_token": request.data.get("device_assertion_token", ""),
        }
        try:
            payload = process_biometric_attendance(
                employee,
                device,
                assertion_payload=assertion_payload,
                actor=request.user,
                request=request,
            )
        except ValidationError as exc:
            return Response({"detail": exc.messages[0] if hasattr(exc, "messages") else str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(payload, status=status.HTTP_200_OK)


class BiometricVerificationListAPI(generics.ListAPIView):
    serializer_class = BiometricVerificationSerializer
    permission_classes = [IsAuthenticatedAndPasswordChanged]

    def get_queryset(self):
        qs = BiometricVerification.objects.select_related("employee", "device")
        if self.request.user.is_management:
            return qs
        return qs.filter(employee__user=self.request.user)

