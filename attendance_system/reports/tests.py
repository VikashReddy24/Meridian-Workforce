from datetime import date, datetime
from django.test import TestCase
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient
from accounts.models import CustomUser
from attendance.services import perform_check_in, perform_check_out
from departments.models import Department
from employees.models import Employee
from reports.services import build_attendance_report_data, generate_excel_report, generate_pdf_report


class ReportGenerationTests(TestCase):
    def setUp(self):
        self.dept = Department.objects.create(name="Engineering", code="ENG")
        self.admin = CustomUser.objects.create_user(
            email="rep@test.local", password="StrongPass!123", role=CustomUser.Role.ADMIN
        )
        self.emp_u = CustomUser.objects.create_user(
            email="rep_e@test.local", password="StrongPass!123", role=CustomUser.Role.EMPLOYEE, must_change_password=False
        )
        self.emp = Employee.objects.create(
            user=self.emp_u,
            employee_id="MW-EMP-5001",
            first_name="Noah",
            last_name="Bell",
            email="rep_e@test.local",
            department=self.dept,
            designation="Engineer",
            date_of_joining=date(2025, 1, 1),
        )
        tz = timezone.get_current_timezone()
        perform_check_in(self.emp, now_dt=timezone.make_aware(datetime(2026, 6, 1, 9, 0), tz))
        perform_check_out(self.emp, now_dt=timezone.make_aware(datetime(2026, 6, 1, 17, 0), tz))

    def test_report_summary_pdf_and_excel_exports(self):
        data = build_attendance_report_data(
            user=self.admin,
            report_type="CUSTOM",
            start_date=date(2026, 6, 1),
            end_date=date(2026, 6, 1),
        )
        self.assertEqual(data["summary"]["present_count"], 1)

        pdf_bytes = generate_pdf_report(data)
        self.assertTrue(pdf_bytes.startswith(b"%PDF"))

        xlsx_bytes = generate_excel_report(data)
        self.assertTrue(xlsx_bytes.startswith(b"PK"))

        api = APIClient()
        api.force_authenticate(user=self.admin)
        resp = api.get("/api/v1/reports/api/summary/?report_type=CUSTOM&start_date=2026-06-01&end_date=2026-06-01")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data["summary"]["present_count"], 1)
