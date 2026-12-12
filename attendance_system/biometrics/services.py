from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from attendance.models import Attendance
from attendance.services import perform_check_in, perform_check_out
from core.services import record_audit_log
from shifts.services import resolve_attendance_date_for_now
from .models import BiometricDevice, BiometricEnrollmentReference, BiometricVerification
from .providers import BiometricProviderError, get_biometric_provider


@transaction.atomic
def process_biometric_attendance(employee, device: BiometricDevice, *, assertion_payload: dict, actor=None, request=None):
    if not device.is_active:
        raise ValidationError("Selected biometric terminal is currently inactive.")

    enrollment = BiometricEnrollmentReference.objects.filter(
        employee=employee,
        device=device,
        is_active=True,
    ).first()
    external_subject_id = enrollment.external_subject_id if enrollment else f"EXT-{employee.employee_id}"

    provider = get_biometric_provider(device)
    try:
        result = provider.verify(
            employee_id=employee.employee_id,
            external_subject_id=external_subject_id,
            device_reference=device.external_reference or device.device_id,
            modality=device.modality,
            assertion_payload=assertion_payload,
        )
    except BiometricProviderError as exc:
        log = BiometricVerification.objects.create(
            employee=employee,
            device=device,
            modality=device.modality,
            provider_name=provider.provider_name,
            is_simulated=provider.is_simulated,
            status=BiometricVerification.Status.ERROR,
            message=str(exc)[:255],
        )
        record_audit_log(
            actor=actor or employee.user,
            action="BIOMETRIC_PROVIDER_ERROR",
            target_model="BiometricVerification",
            target_id=log.pk,
            description=f"Biometric provider error on {device.device_id}: {exc}",
            request=request,
        )
        raise ValidationError(str(exc)) from exc

    if not result.verified:
        log = BiometricVerification.objects.create(
            employee=employee,
            device=device,
            modality=device.modality,
            provider_name=result.provider_name,
            is_simulated=result.is_simulated,
            status=BiometricVerification.Status.FAILED,
            external_event_id=result.external_event_id,
            message=result.message[:255],
        )
        record_audit_log(
            actor=actor or employee.user,
            action="BIOMETRIC_VERIFICATION_FAILED",
            target_model="BiometricVerification",
            target_id=log.pk,
            description=f"Biometric verification failed for {employee.employee_id} on {device.device_id}.",
            request=request,
        )
        raise ValidationError(result.message)

    log = BiometricVerification.objects.create(
        employee=employee,
        device=device,
        modality=device.modality,
        provider_name=result.provider_name,
        is_simulated=result.is_simulated,
        status=BiometricVerification.Status.SUCCESS,
        external_event_id=result.external_event_id,
        message=result.message[:255],
    )

    now_dt = timezone.localtime(timezone.now())
    attendance_date = resolve_attendance_date_for_now(employee, now_dt)
    existing = Attendance.objects.filter(employee=employee, attendance_date=attendance_date).first()
    if existing and existing.check_in_time and not existing.check_out_time:
        attendance = perform_check_out(
            employee,
            method=Attendance.Method.BIOMETRIC,
            now_dt=now_dt,
            actor=actor or employee.user,
            request=request,
        )
        action_label = "CHECK_OUT"
    else:
        attendance = perform_check_in(
            employee,
            method=Attendance.Method.BIOMETRIC,
            now_dt=now_dt,
            location_label=device.location or device.name,
            actor=actor or employee.user,
            request=request,
        )
        action_label = "CHECK_IN"

    return verification_payload(log, attendance, action_label)


def verification_payload(log: BiometricVerification, attendance: Attendance, action_label: str) -> dict:
    return {
        "verification_id": log.pk,
        "provider_name": log.provider_name,
        "is_simulated": log.is_simulated,
        "status": log.status,
        "message": log.message,
        "external_event_id": log.external_event_id,
        "attendance_id": attendance.pk,
        "attendance_action": action_label,
    }
