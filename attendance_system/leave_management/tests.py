from datetime import date
from decimal import Decimal
from django.core.exceptions import ValidationError
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient
from accounts.models import CustomUser
from attendance.models import Attendance
from core.models import Holiday
from departments.models import Department
from employees.models import Employee
from leave_management.models import LeaveBalance, LeaveRequest, LeaveType
from leave_management.services import review_leave_request, submit_leave_request


class LeaveWorkflowTests(TestCase):
    def setUp(self):
        self.dept = Department.objects.create(name="Finance", code="FIN")
        self.hr = CustomUser.objects.create_user(
            email="hr_l@test.local", password="StrongPass!123", role=CustomUser.Role.HR_MANAGER
        )
        self.emp_u = CustomUser.objects.create_user(
            email="emp_l@test.local", password="StrongPass!123", role=CustomUser.Role.EMPLOYEE, must_change_password=False
        )
        self.other_u = CustomUser.objects.create_user(
            email="other_l@test.local", password="StrongPass!123", role=CustomUser.Role.EMPLOYEE, must_change_password=False
        )
        self.emp = Employee.objects.create(
            user=self.emp_u,
            employee_id="MW-EMP-4001",
            first_name="Liam",
            last_name="Gray",
            email="emp_l@test.local",
            department=self.dept,
            designation="Accountant",
            date_of_joining=date(2025, 1, 1),
        )
        self.other_emp = Employee.objects.create(
            user=self.other_u,
            employee_id="MW-EMP-4002",
            first_name="Mia",
            last_name="Ross",
            email="other_l@test.local",
            department=self.dept,
            designation="Analyst",
            date_of_joining=date(2025, 1, 1),
        )
        self.casual = LeaveType.objects.create(name="Casual Leave", code="CL", default_annual_days=Decimal("10.0"), is_paid=True)
        Holiday.objects.create(name="Midweek Holiday", date=date(2026, 5, 6), is_annual=False)

    def test_leave_application_holiday_exclusion_overlap_and_approval(self):
        # May 5..7 includes May 6 holiday -> should count 2 billable days
        req = submit_leave_request(
            self.emp,
            leave_type=self.casual,
            start_date=date(2026, 5, 5),
            end_date=date(2026, 5, 7),
            reason="Family event",
        )
        self.assertEqual(req.total_days, Decimal("2.0"))

        # Overlapping application must fail
        with self.assertRaises(ValidationError):
            submit_leave_request(
                self.emp,
                leave_type=self.casual,
                start_date=date(2026, 5, 6),
                end_date=date(2026, 5, 8),
                reason="Overlap check",
            )

        approved = review_leave_request(req, approver=self.hr, decision=LeaveRequest.Status.APPROVED, remarks="Approved")
        self.assertEqual(approved.status, LeaveRequest.Status.APPROVED)

        bal = LeaveBalance.objects.get(employee=self.emp, leave_type=self.casual, year=2026)
        self.assertEqual(bal.used_days, Decimal("2.0"))
        self.assertEqual(bal.remaining_days, Decimal("8.0"))

        # Attendance records created for May 5 & May 7 (excluding holiday May 6)
        self.assertTrue(Attendance.objects.filter(employee=self.emp, attendance_date=date(2026, 5, 5), status=Attendance.Status.ON_LEAVE).exists())
        self.assertFalse(Attendance.objects.filter(employee=self.emp, attendance_date=date(2026, 5, 6)).exists())
        self.assertTrue(Attendance.objects.filter(employee=self.emp, attendance_date=date(2026, 5, 7), status=Attendance.Status.ON_LEAVE).exists())

    def test_employee_leave_isolation_and_cancel_api(self):
        req = submit_leave_request(
            self.emp,
            leave_type=self.casual,
            start_date=date(2026, 6, 10),
            end_date=date(2026, 6, 11),
            reason="Personal errand",
        )
        other_api = APIClient()
        other_api.force_authenticate(user=self.other_u)
        listed = other_api.get("/api/v1/leaves/api/requests/")
        self.assertEqual(listed.status_code, status.HTTP_200_OK)
        self.assertEqual(len(listed.data.get("results", listed.data)), 0)

        owner_api = APIClient()
        owner_api.force_authenticate(user=self.emp_u)
        cancelled = owner_api.post(f"/api/v1/leaves/api/requests/{req.pk}/cancel/")
        self.assertEqual(cancelled.status_code, status.HTTP_200_OK)
        self.assertEqual(cancelled.data["status"], LeaveRequest.Status.CANCELLED)
