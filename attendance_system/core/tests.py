import os
from unittest.mock import patch
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient
from accounts.models import CustomUser
from attendance.models import Attendance
from departments.models import Department
from employees.models import Employee
from leave_management.models import LeaveRequest
from notifications.models import Notification
from shifts.models import EmployeeShift, Shift


class SeedDemoDataAndEndToEndTests(TestCase):
    DEMO_PW = "MeridianDemo!2026"

    def test_seed_demo_data_is_repeatable_and_preserves_existing_records(self):
        existing_admin = CustomUser.objects.create_superuser(
            email="primary.admin@meridianworkforce.local",
            password=self.DEMO_PW,
            first_name="Primary",
            last_name="Admin",
        )
        custom_dept = Department.objects.create(name="Custom Security", code="SEC")

        call_command("seed_demo_data", password=self.DEMO_PW)
        first_emp_count = Employee.objects.count()
        first_att_count = Attendance.objects.count()
        first_leave_count = LeaveRequest.objects.count()

        # Existing admin & custom department preserved; no duplicate admin created
        self.assertEqual(CustomUser.objects.filter(role=CustomUser.Role.ADMIN).count(), 1)
        self.assertTrue(CustomUser.objects.filter(pk=existing_admin.pk).exists())
        self.assertTrue(Department.objects.filter(pk=custom_dept.pk).exists())
        self.assertGreaterEqual(Department.objects.count(), 6)
        self.assertGreaterEqual(Shift.objects.count(), 3)
        self.assertGreaterEqual(EmployeeShift.objects.filter(is_active=True).count(), 10)
        self.assertGreater(first_att_count, 0)
        self.assertGreater(first_leave_count, 0)

        # Running a second time produces zero duplicates
        call_command("seed_demo_data", password=self.DEMO_PW)
        self.assertEqual(Employee.objects.count(), first_emp_count)
        self.assertEqual(Attendance.objects.count(), first_att_count)
        self.assertEqual(LeaveRequest.objects.count(), first_leave_count)

    def test_if_env_skips_when_disabled(self):
        with patch.dict(os.environ, {"ENABLE_DEMO_SEED": "false", "DEMO_ACCOUNT_PASSWORD": self.DEMO_PW}):
            call_command("seed_demo_data", if_env=True)
        self.assertEqual(Department.objects.count(), 0)
        self.assertEqual(Employee.objects.count(), 0)

    def test_demo_roles_login_permissions_and_workflows(self):
        call_command("seed_demo_data", password=self.DEMO_PW)

        # 1. Admin login & full management verification
        admin_api = APIClient()
        login_admin = admin_api.post(
            "/api/v1/accounts/api/login/",
            {"email": "admin@meridianworkforce.local", "password": self.DEMO_PW},
            format="json",
        )
        self.assertEqual(login_admin.status_code, status.HTTP_200_OK)
        self.assertEqual(login_admin.data["user"]["role"], CustomUser.Role.ADMIN)

        dash_admin = admin_api.get("/api/v1/core/api/dashboard/")
        self.assertEqual(dash_admin.status_code, status.HTTP_200_OK)
        self.assertIsNotNone(dash_admin.data["management"])

        # Admin creates a new employee and gets one_time_credentials
        eng = Department.objects.get(code="ENG")
        created = admin_api.post(
            "/api/v1/employees/api/",
            {
                "first_name": "Nadia",
                "last_name": "Kerr",
                "email": "nadia.kerr@meridianworkforce.local",
                "password": "TempOnboard!2026",
                "department": eng.pk,
                "designation": "QA Engineer",
                "date_of_joining": timezone.localdate().isoformat(),
                "assigned_role": "EMPLOYEE",
            },
            format="json",
        )
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        self.assertIn("one_time_credentials", created.data)
        self.assertEqual(created.data["one_time_credentials"]["initial_password"], "TempOnboard!2026")
        self.assertTrue(created.data["one_time_credentials"]["must_change_password"])

        # Admin attendance correction accepts timezone-aware ISO timestamps (Z and offset)
        sample_att = Attendance.objects.first()
        corr_resp = admin_api.post(
            f"/api/v1/attendance/api/{sample_att.pk}/correct/",
            {
                "status": "PRESENT",
                "check_in_time": f"{sample_att.attendance_date.isoformat()}T09:05:00Z",
                "check_out_time": f"{sample_att.attendance_date.isoformat()}T18:05:00+00:00",
                "correction_reason": "Verified badge reader sync timestamp",
            },
            format="json",
        )
        self.assertEqual(corr_resp.status_code, status.HTTP_200_OK)

        # 2. HR Manager permissions (can view directory & reports, cannot create employees or audit logs)
        hr_api = APIClient()
        login_hr = hr_api.post(
            "/api/v1/accounts/api/login/",
            {"email": "priya.menon@meridianworkforce.local", "password": self.DEMO_PW},
            format="json",
        )
        self.assertEqual(login_hr.status_code, status.HTTP_200_OK)
        self.assertEqual(hr_api.get("/api/v1/employees/api/").status_code, status.HTTP_200_OK)
        self.assertEqual(hr_api.get("/api/v1/core/api/audit-logs/").status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(hr_api.get("/api/v1/reports/api/summary/").status_code, status.HTTP_200_OK)

        # 3. Employee permissions & live check-in (Maya has no today attendance yet)
        emp_api = APIClient()
        login_emp = emp_api.post(
            "/api/v1/accounts/api/login/",
            {"email": "maya.patel@meridianworkforce.local", "password": self.DEMO_PW},
            format="json",
        )
        self.assertEqual(login_emp.status_code, status.HTTP_200_OK)
        self.assertEqual(emp_api.get("/api/v1/employees/api/").status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(emp_api.post("/api/v1/attendance/api/check-in/", {}, format="json").status_code, status.HTTP_201_CREATED)
        self.assertEqual(emp_api.post("/api/v1/attendance/api/check-out/", {}, format="json").status_code, status.HTTP_200_OK)
        self.assertEqual(emp_api.get("/api/v1/notifications/api/").status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(Notification.objects.count(), 3)

        # 4. Onboarding employee enforces password rotation before dashboard access
        onboard_api = APIClient()
        login_onboard = onboard_api.post(
            "/api/v1/accounts/api/login/",
            {"email": "onboarding.demo@meridianworkforce.local", "password": self.DEMO_PW},
            format="json",
        )
        self.assertEqual(login_onboard.status_code, status.HTTP_200_OK)
        self.assertTrue(login_onboard.data["must_change_password"])
        self.assertEqual(onboard_api.get("/api/v1/core/api/dashboard/").status_code, status.HTTP_403_FORBIDDEN)

        # 5. SeedDemoDataAPI requires Admin role and validates password cleanly
        self.assertEqual(
            hr_api.post("/api/v1/core/api/seed-demo/", {"demo_password": self.DEMO_PW}, format="json").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            admin_api.post("/api/v1/core/api/seed-demo/", {"demo_password": "short"}, format="json").status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        seed_resp = admin_api.post(
            "/api/v1/core/api/seed-demo/",
            {"demo_password": self.DEMO_PW},
            format="json",
        )
        self.assertEqual(seed_resp.status_code, status.HTTP_200_OK)
        self.assertIn("counts", seed_resp.data)

