from datetime import date, datetime, time, timedelta
from decimal import Decimal
from unittest.mock import patch
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient
from accounts.models import CustomUser
from attendance.models import Attendance
from attendance.services import (
    generate_qr_token_for_employee,
    perform_check_in,
    perform_check_out,
    verify_and_process_qr_token,
)
from biometrics.models import BiometricDevice
from biometrics.services import process_biometric_attendance
from core.models import AuditLog
from departments.models import Department
from employees.models import Employee
from shifts.models import EmployeeShift, Shift


class AttendanceAndQRTests(TestCase):
    def setUp(self):
        self.dept = Department.objects.create(name="Operations", code="OPS")
        self.admin = CustomUser.objects.create_user(
            email="att_admin@test.local", password="StrongPass!123", role=CustomUser.Role.ADMIN
        )
        self.user = CustomUser.objects.create_user(
            email="att@test.local", password="StrongPass!123", must_change_password=False
        )
        self.other_user = CustomUser.objects.create_user(
            email="other_att@test.local", password="StrongPass!123", must_change_password=False
        )
        self.emp = Employee.objects.create(
            user=self.user,
            employee_id="MW-EMP-3001",
            first_name="Priya",
            last_name="Nair",
            email="att@test.local",
            department=self.dept,
            designation="Operator",
            date_of_joining=date(2025, 1, 1),
        )
        self.other_emp = Employee.objects.create(
            user=self.other_user,
            employee_id="MW-EMP-3002",
            first_name="Rohan",
            last_name="Sen",
            email="other_att@test.local",
            department=self.dept,
            designation="Operator",
            date_of_joining=date(2025, 1, 1),
        )
        self.day_shift = Shift.objects.create(
            name="Day 9-6",
            start_time=time(9, 0),
            end_time=time(18, 0),
            break_duration_minutes=60,
            grace_period_minutes=15,
        )
        EmployeeShift.objects.create(employee=self.emp, shift=self.day_shift, start_date=date(2025, 1, 1))

    def test_duplicate_checkin_and_checkout_validation(self):
        tz = timezone.get_current_timezone()
        t_in = timezone.make_aware(datetime(2026, 4, 6, 9, 5), tz)
        t_out = timezone.make_aware(datetime(2026, 4, 6, 18, 5), tz)

        # Checkout before check-in fails
        with self.assertRaises(ValidationError):
            perform_check_out(self.emp, now_dt=t_out)

        rec = perform_check_in(self.emp, now_dt=t_in)
        self.assertEqual(rec.status, Attendance.Status.PRESENT)

        # Duplicate check-in fails
        with self.assertRaises(ValidationError):
            perform_check_in(self.emp, now_dt=t_in + timedelta(minutes=10))

        # Checkout calculates net hours (9h gross - 1h break = 8.00 hrs)
        done = perform_check_out(self.emp, now_dt=t_out)
        self.assertEqual(done.total_work_hours, Decimal("8.00"))
        self.assertEqual(done.overtime_hours, Decimal("0.00"))

        # Duplicate checkout fails
        with self.assertRaises(ValidationError):
            perform_check_out(self.emp, now_dt=t_out + timedelta(minutes=5))

    def test_late_and_overtime_calculation(self):
        tz = timezone.get_current_timezone()
        t_late = timezone.make_aware(datetime(2026, 4, 7, 9, 30), tz)
        t_out = timezone.make_aware(datetime(2026, 4, 7, 20, 30), tz)

        rec = perform_check_in(self.emp, now_dt=t_late)
        self.assertEqual(rec.status, Attendance.Status.LATE)
        self.assertEqual(rec.late_minutes, 30)

        done = perform_check_out(self.emp, now_dt=t_out)
        # 11h gross - 1h break = 10.00h total; scheduled 8.00h => 2.00h OT
        self.assertEqual(done.total_work_hours, Decimal("10.00"))
        self.assertEqual(done.overtime_hours, Decimal("2.00"))

    def test_overnight_shift_checkin_and_checkout(self):
        EmployeeShift.objects.filter(employee=self.emp).update(is_active=False)
        night = Shift.objects.create(
            name="Night 22-06",
            start_time=time(22, 0),
            end_time=time(6, 0),
            break_duration_minutes=30,
            grace_period_minutes=15,
        )
        EmployeeShift.objects.create(employee=self.emp, shift=night, start_date=date(2025, 1, 1))

        tz = timezone.get_current_timezone()
        t_in = timezone.make_aware(datetime(2026, 4, 8, 22, 5), tz)
        t_out = timezone.make_aware(datetime(2026, 4, 9, 6, 5), tz)

        rec = perform_check_in(self.emp, now_dt=t_in)
        self.assertEqual(rec.attendance_date, date(2026, 4, 8))
        self.assertEqual(rec.status, Attendance.Status.PRESENT)

        done = perform_check_out(self.emp, now_dt=t_out)
        self.assertEqual(done.attendance_date, date(2026, 4, 8))
        # 8h gross - 0.5h break = 7.50h
        self.assertEqual(done.total_work_hours, Decimal("7.50"))

    @override_settings(QR_TOKEN_TTL_SECONDS=60)
    def test_qr_token_verification_replay_ownership_and_expiration(self):
        bundle = generate_qr_token_for_employee(self.emp)

        # Another employee cannot consume Priya's QR token
        with self.assertRaises(ValidationError):
            verify_and_process_qr_token(bundle["token"], scanner_user=self.other_user)

        att, action = verify_and_process_qr_token(bundle["token"], scanner_user=self.user)
        self.assertEqual(action, "CHECK_IN")
        self.assertEqual(att.check_in_method, Attendance.Method.QR)

        # Replay of same token must fail
        with self.assertRaises(ValidationError):
            verify_and_process_qr_token(bundle["token"], scanner_user=self.user)

        # Expired token must fail
        expired_bundle = generate_qr_token_for_employee(self.emp)
        with patch("django.core.signing.time.time", return_value=timezone.now().timestamp() + 300):
            with self.assertRaises(ValidationError):
                verify_and_process_qr_token(expired_bundle["token"], scanner_user=self.user)

    def test_admin_correction_requires_reason_and_logs_audit(self):
        rec = perform_check_in(self.emp)
        api = APIClient()
        api.force_authenticate(user=self.admin)

        bad = api.post(f"/api/v1/attendance/api/{rec.pk}/correct/", {"status": "PRESENT", "correction_reason": ""}, format="json")
        self.assertEqual(bad.status_code, status.HTTP_400_BAD_REQUEST)

        ok = api.post(
            f"/api/v1/attendance/api/{rec.pk}/correct/",
            {"status": "PRESENT", "correction_reason": "Approved remote morning adjustment"},
            format="json",
        )
        self.assertEqual(ok.status_code, status.HTTP_200_OK)
        self.assertTrue(AuditLog.objects.filter(action="ATTENDANCE_ADMIN_CORRECTION", target_id=str(rec.pk)).exists())

    def test_simulated_biometric_provider(self):
        dev = BiometricDevice.objects.create(
            device_id="SIM-TEST-01",
            name="Sim FP",
            modality=BiometricDevice.Modality.FINGERPRINT,
            is_simulated=True,
        )
        res = process_biometric_attendance(self.emp, dev, assertion_payload={"simulate_outcome": "success"})
        self.assertTrue(res["is_simulated"])
        self.assertEqual(res["attendance_action"], "CHECK_IN")
