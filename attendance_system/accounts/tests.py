from datetime import date
import os
from unittest.mock import patch
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient
from accounts.models import CustomUser
from departments.models import Department
from employees.models import Employee


class AuthenticationAndRBACTests(TestCase):
    def setUp(self):
        self.dept = Department.objects.create(name="Engineering", code="ENG")
        self.admin = CustomUser.objects.create_user(
            email="admin@test.local", password="StrongPass!123", role=CustomUser.Role.ADMIN
        )
        self.hr = CustomUser.objects.create_user(
            email="hr@test.local", password="StrongPass!123", role=CustomUser.Role.HR_MANAGER
        )
        self.emp_user = CustomUser.objects.create_user(
            email="emp@test.local",
            password="StrongPass!123",
            role=CustomUser.Role.EMPLOYEE,
            must_change_password=False,
        )
        self.emp = Employee.objects.create(
            user=self.emp_user,
            employee_id="MW-EMP-9001",
            first_name="Alex",
            last_name="Test",
            email="emp@test.local",
            department=self.dept,
            designation="Developer",
            date_of_joining=date(2025, 1, 10),
            assigned_role=CustomUser.Role.EMPLOYEE,
        )
        self.client_api = APIClient()

    def test_bootstrap_admin_creates_single_initial_admin(self):
        CustomUser.objects.filter(role=CustomUser.Role.ADMIN).delete()
        with patch.dict(
            os.environ,
            {
                "INITIAL_ADMIN_EMAIL": "initial.admin@meridian.local",
                "INITIAL_ADMIN_PASSWORD": "InitialAdmin!2026",
            },
        ):
            call_command("bootstrap_admin")
            admin_obj = CustomUser.objects.get(email="initial.admin@meridian.local")
            self.assertTrue(admin_obj.is_admin_role)
            self.assertTrue(admin_obj.is_superuser)
            self.assertNotEqual(admin_obj.password, "InitialAdmin!2026")
            self.assertTrue(admin_obj.check_password("InitialAdmin!2026"))

            # Running again does not create a second admin
            call_command("bootstrap_admin")
            self.assertEqual(CustomUser.objects.filter(role=CustomUser.Role.ADMIN).count(), 1)

    def test_email_login_logout_template_and_api(self):
        # Django template login using email as login identifier
        resp = self.client.post(reverse("login"), {"username": "emp@test.local", "password": "StrongPass!123"})
        self.assertRedirects(resp, reverse("dashboard"))
        resp_out = self.client.post(reverse("logout"))
        self.assertRedirects(resp_out, reverse("login"))

        # REST API login + logout
        bad = self.client_api.post("/api/v1/accounts/api/login/", {"email": "emp@test.local", "password": "WrongPassword!"}, format="json")
        self.assertEqual(bad.status_code, status.HTTP_400_BAD_REQUEST)

        ok = self.client_api.post("/api/v1/accounts/api/login/", {"email": "emp@test.local", "password": "StrongPass!123"}, format="json")
        self.assertEqual(ok.status_code, status.HTTP_200_OK)
        self.assertEqual(ok.data["user"]["email"], "emp@test.local")

        out = self.client_api.post("/api/v1/accounts/api/logout/")
        self.assertEqual(out.status_code, status.HTTP_200_OK)

    def test_no_public_registration_endpoints_exist(self):
        for route in ("/accounts/register/", "/register/", "/signup/", "/api/v1/accounts/register/"):
            resp = self.client_api.post(route, {"email": "hacker@test.local", "password": "Password!123"}, format="json")
            self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)

    def test_must_change_password_blocks_workspace_until_changed(self):
        temp_user = CustomUser.objects.create_user(
            email="temp@test.local",
            password="TempPassword!123",
            role=CustomUser.Role.EMPLOYEE,
            must_change_password=True,
        )
        self.client_api.force_authenticate(user=temp_user)

        blocked = self.client_api.get("/api/v1/core/api/dashboard/")
        self.assertEqual(blocked.status_code, status.HTTP_403_FORBIDDEN)

        changed = self.client_api.post(
            "/api/v1/accounts/api/change-password/",
            {
                "current_password": "TempPassword!123",
                "new_password": "NewSecurePassword!456",
                "confirm_password": "NewSecurePassword!456",
            },
            format="json",
        )
        self.assertEqual(changed.status_code, status.HTTP_200_OK)
        temp_user.refresh_from_db()
        self.assertFalse(temp_user.must_change_password)

        self.client_api.force_authenticate(user=temp_user)
        allowed = self.client_api.get("/api/v1/core/api/dashboard/")
        self.assertEqual(allowed.status_code, status.HTTP_200_OK)

    def test_unauthenticated_api_blocked(self):
        resp = self.client_api.get("/api/v1/employees/api/")
        self.assertIn(resp.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))

    def test_employee_cannot_access_admin_endpoints_or_employee_list(self):
        self.client_api.force_authenticate(user=self.emp_user)
        resp_emp = self.client_api.get("/api/v1/employees/api/")
        self.assertEqual(resp_emp.status_code, status.HTTP_403_FORBIDDEN)

        resp_audit = self.client_api.get("/api/v1/core/api/audit-logs/")
        self.assertEqual(resp_audit.status_code, status.HTTP_403_FORBIDDEN)

    def test_hr_cannot_create_department_only_admin_can(self):
        self.client_api.force_authenticate(user=self.hr)
        resp = self.client_api.post("/api/v1/departments/api/", {"name": "Legal", "code": "LEG"})
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

        self.client_api.force_authenticate(user=self.admin)
        resp_ok = self.client_api.post("/api/v1/departments/api/", {"name": "Legal", "code": "LEG"})
        self.assertEqual(resp_ok.status_code, status.HTTP_201_CREATED)
