import os
from unittest.mock import patch
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient
from accounts.models import CustomUser
from attendance.models import Attendance
from core.demo_seed import seed_demo_workspace
from departments.models import Department
from employees.models import Employee
from leave_management.models import LeaveRequest
from notifications.models import Notification
from shifts.models import EmployeeShift, Shift


class SeedDemoDataAndEndToEndTests(TestCase):
    def test_seed_demo_data_generates_unique_hashed_passwords_and_is_repeatable(self):
        existing_admin = CustomUser.objects.create_superuser(
            email="primary.admin@meridianworkforce.local",
            password="PrimaryAdminStrong!2026",
            first_name="Primary",
            last_name="Admin",
        )
        custom_dept = Department.objects.create(name="Custom Security", code="SEC")

        first_result = seed_demo_workspace()
        first_creds = first_result["one_time_credentials"]
        first_emp_count = Employee.objects.count()
        first_att_count = Attendance.objects.count()
        first_leave_count = LeaveRequest.objects.count()

        # Existing admin & custom department preserved; no duplicate admin created
        self.assertEqual(CustomUser.objects.filter(role=CustomUser.Role.ADMIN).count(), 1)
        self.assertTrue(CustomUser.objects.filter(pk=existing_admin.pk).exists())
        self.assertTrue(Department.objects.filter(pk=custom_dept.pk).exists())
        self.assertEqual(len(first_creds), 11)

        # Every newly created demo account received a distinct password stored hashed in Django
        issued_passwords = [item["initial_password"] for item in first_creds]
        self.assertEqual(len(issued_passwords), len(set(issued_passwords)))
        for item in first_creds:
            user = CustomUser.objects.get(email=item["email"])
            self.assertNotEqual(user.password, item["initial_password"])
            self.assertTrue(user.check_password(item["initial_password"]))
            emp = Employee.objects.get(user=user)
            self.assertEqual(emp.assigned_role, user.role)
            self.assertIsNotNone(emp.department_id)

        self.assertGreaterEqual(Department.objects.count(), 6)
        self.assertGreaterEqual(Shift.objects.count(), 3)
        self.assertGreaterEqual(EmployeeShift.objects.filter(is_active=True).count(), 10)
        self.assertGreater(first_att_count, 0)
        self.assertGreater(first_leave_count, 0)

        # Running a second time produces zero duplicates and preserves existing passwords
        second_result = seed_demo_workspace()
        self.assertEqual(second_result["created_count"], 0)
        self.assertEqual(second_result["one_time_credentials"], [])
        self.assertEqual(Employee.objects.count(), first_emp_count)
        self.assertEqual(Attendance.objects.count(), first_att_count)
        self.assertEqual(LeaveRequest.objects.count(), first_leave_count)

    def test_if_env_skips_when_disabled_and_runs_when_enabled(self):
        with patch.dict(os.environ, {"ENABLE_DEMO_SEED": "false"}):
            call_command("seed_demo_data", if_env=True)
        self.assertEqual(Department.objects.count(), 0)
        self.assertEqual(Employee.objects.count(), 0)

        with patch.dict(os.environ, {"ENABLE_DEMO_SEED": "true"}):
            call_command("seed_demo_data", if_env=True)
        self.assertEqual(CustomUser.objects.filter(role=CustomUser.Role.ADMIN).count(), 1)
        self.assertEqual(Employee.objects.count(), 11)

    def test_demo_roles_unique_login_permissions_and_admin_api(self):
        seed_result = seed_demo_workspace()
        creds_by_email = {item["email"]: item for item in seed_result["one_time_credentials"]}

        admin_cred = creds_by_email["admin@meridianworkforce.local"]
        hr_cred = creds_by_email["priya.menon@meridianworkforce.local"]
        emp_cred = creds_by_email["maya.patel@meridianworkforce.local"]
        onboard_cred = creds_by_email["onboarding.demo@meridianworkforce.local"]

        # Distinct passwords: HR password cannot authenticate Admin or Employee
        admin_api = APIClient()
        bad_pw = admin_api.post(
            "/api/v1/accounts/api/login/",
            {"email": admin_cred["email"], "password": hr_cred["initial_password"]},
            format="json",
        )
        self.assertEqual(bad_pw.status_code, status.HTTP_401_UNAUTHORIZED)

        # 1. Admin login with CSRF endpoint & full management verification
        csrf_resp = admin_api.get("/api/v1/accounts/csrf/")
        self.assertEqual(csrf_resp.status_code, status.HTTP_200_OK)
        self.assertIn("csrfToken", csrf_resp.data)

        login_admin = admin_api.post(
            "/api/v1/accounts/api/login/",
            {"email": admin_cred["email"], "password": admin_cred["initial_password"]},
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

        # Admin attendance correction accepts timezone-aware ISO timestamps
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

        # 2. HR Manager login with own unique password & permissions verification
        hr_api = APIClient()
        login_hr = hr_api.post(
            "/api/v1/accounts/api/login/",
            {"email": hr_cred["email"], "password": hr_cred["initial_password"]},
            format="json",
        )
        self.assertEqual(login_hr.status_code, status.HTTP_200_OK)
        self.assertEqual(hr_api.get("/api/v1/employees/api/").status_code, status.HTTP_200_OK)
        self.assertEqual(hr_api.get("/api/v1/core/api/audit-logs/").status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(hr_api.get("/api/v1/reports/api/summary/").status_code, status.HTTP_200_OK)

        # 3. Employee login with own unique password & live check-in/out (Maya has no today attendance)
        emp_api = APIClient()
        login_emp = emp_api.post(
            "/api/v1/accounts/api/login/",
            {"email": emp_cred["email"], "password": emp_cred["initial_password"]},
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
            {"email": onboard_cred["email"], "password": onboard_cred["initial_password"]},
            format="json",
        )
        self.assertEqual(login_onboard.status_code, status.HTTP_200_OK)
        self.assertTrue(login_onboard.data["must_change_password"])
        self.assertEqual(onboard_api.get("/api/v1/core/api/dashboard/").status_code, status.HTTP_403_FORBIDDEN)

        # 5. SeedDemoStatusAPI & SeedDemoDataAPI strictly restricted to Admin
        anon_api = APIClient()
        self.assertIn(anon_api.get("/api/v1/core/api/seed-demo/status/").status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))
        self.assertIn(anon_api.post("/api/v1/core/api/seed-demo/", {}, format="json").status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))
        self.assertEqual(hr_api.get("/api/v1/core/api/seed-demo/status/").status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(hr_api.post("/api/v1/core/api/seed-demo/", {}, format="json").status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(emp_api.get("/api/v1/core/api/seed-demo/status/").status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(emp_api.post("/api/v1/core/api/seed-demo/", {}, format="json").status_code, status.HTTP_403_FORBIDDEN)

        # POST-only endpoint rejects GET with 405 Method Not Allowed
        self.assertEqual(admin_api.get("/api/v1/core/api/seed-demo/").status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
        # Read-only status endpoint rejects POST with 405 Method Not Allowed
        self.assertEqual(admin_api.post("/api/v1/core/api/seed-demo/status/", {}, format="json").status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

        status_resp = admin_api.get("/api/v1/core/api/seed-demo/status/")
        self.assertEqual(status_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(status_resp.data["accounts"]), 12)
        for acct in status_resp.data["accounts"]:
            self.assertTrue(acct["is_provisioned"])
            self.assertIn("database_status", acct)
            self.assertIn("Provisioned", acct["database_status"])
            self.assertNotIn("initial_password", acct)
            self.assertNotIn("password", acct)
            self.assertNotIn("token", acct)

        # Non-destructive POST preserves existing passwords and returns empty one_time_credentials
        sync_resp = admin_api.post("/api/v1/core/api/seed-demo/", {}, format="json")
        self.assertEqual(sync_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(sync_resp.data["created_count"], 0)
        self.assertEqual(sync_resp.data["one_time_credentials"], [])

        # Explicit Admin rotation regenerates unique passwords ONLY for non-admin demo accounts
        rot_resp = admin_api.post(
            "/api/v1/core/api/seed-demo/",
            {"reset_existing_demo_passwords": True},
            format="json",
        )
        self.assertEqual(rot_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(rot_resp.data["rotated_count"], 11)
        rot_creds = rot_resp.data["one_time_credentials"]
        self.assertEqual(len(rot_creds), 11)
        self.assertNotIn(admin_cred["email"], [c["email"] for c in rot_creds])
        rotated_pw_map = {c["email"]: c["initial_password"] for c in rot_creds}
        self.assertEqual(len(set(rotated_pw_map.values())), 11)
        self.assertNotEqual(rotated_pw_map[hr_cred["email"]], hr_cred["initial_password"])

        # Admin's own password remains unchanged
        admin_user = CustomUser.objects.get(email=admin_cred["email"])
        self.assertTrue(admin_user.check_password(admin_cred["initial_password"]))

    def test_seed_demo_status_reports_unprovisioned_before_post_and_provisioned_after_post(self):
        only_admin = CustomUser.objects.create_superuser(
            email="boot.admin@meridianworkforce.local",
            password="BootAdminStrong!2026",
            first_name="Boot",
            last_name="Admin",
        )
        admin_api = APIClient()
        admin_api.force_authenticate(user=only_admin)

        before = admin_api.get("/api/v1/core/api/seed-demo/status/")
        self.assertEqual(before.status_code, status.HTTP_200_OK)
        admin_rows = [a for a in before.data["accounts"] if a["role"] == CustomUser.Role.ADMIN]
        non_admin_rows = [a for a in before.data["accounts"] if a["role"] != CustomUser.Role.ADMIN]
        self.assertTrue(admin_rows[0]["is_provisioned"])
        self.assertTrue(all(not r["is_provisioned"] and r["database_status"] == "Not Provisioned" for r in non_admin_rows))

        post_resp = admin_api.post("/api/v1/core/api/seed-demo/", {}, format="json")
        self.assertEqual(post_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(post_resp.data["created_count"], 11)
        self.assertEqual(len(post_resp.data["one_time_credentials"]), 11)

        after = admin_api.get("/api/v1/core/api/seed-demo/status/")
        self.assertEqual(after.status_code, status.HTTP_200_OK)
        self.assertTrue(all(a["is_provisioned"] for a in after.data["accounts"]))
