from datetime import date, time
from django.core.exceptions import ValidationError
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient
from accounts.models import CustomUser
from departments.models import Department
from employees.models import Employee
from shifts.models import EmployeeShift, Shift


class EmployeeDepartmentShiftTests(TestCase):
    def setUp(self):
        self.admin = CustomUser.objects.create_user(
            email="admin_emp@test.local", password="StrongPass!123", role=CustomUser.Role.ADMIN
        )
        self.hr = CustomUser.objects.create_user(
            email="hr_emp@test.local", password="StrongPass!123", role=CustomUser.Role.HR_MANAGER
        )
        self.dept = Department.objects.create(name="Product", code="PRD")
        self.api = APIClient()
        self.api.force_authenticate(user=self.admin)

    def test_duplicate_department_code_prevented(self):
        resp = self.api.post("/api/v1/departments/api/", {"name": "Product 2", "code": "prd"})
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_admin_only_employee_creation_auto_id_and_credentials(self):
        # Preview next ID
        preview = self.api.get("/api/v1/employees/api/next-id/")
        self.assertEqual(preview.status_code, status.HTTP_200_OK)
        self.assertEqual(preview.data["next_employee_id"], "MW-EMP-0001")

        # Create first employee without passing employee_id
        resp = self.api.post(
            "/api/v1/employees/api/",
            {
                "first_name": "Dana",
                "last_name": "Cole",
                "email": "Dana.Cole@test.local",
                "department": self.dept.pk,
                "designation": "Product Manager",
                "date_of_joining": "2025-02-01",
                "assigned_role": "EMPLOYEE",
                "password": "StrongInitialPass!123",
            },
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(resp.data["employee_id"], "MW-EMP-0001")
        self.assertEqual(resp.data["one_time_credentials"]["employee_id"], "MW-EMP-0001")
        self.assertEqual(resp.data["one_time_credentials"]["email"], "dana.cole@test.local")
        self.assertEqual(resp.data["one_time_credentials"]["initial_password"], "StrongInitialPass!123")
        self.assertTrue(resp.data["one_time_credentials"]["must_change_password"])

        emp = Employee.objects.get(employee_id="MW-EMP-0001")
        self.assertTrue(emp.user.must_change_password)
        self.assertTrue(emp.user.check_password("StrongInitialPass!123"))

        # Duplicate email rejected
        dup = self.api.post(
            "/api/v1/employees/api/",
            {
                "first_name": "Duplicate",
                "last_name": "User",
                "email": "dana.cole@test.local",
                "department": self.dept.pk,
                "designation": "Analyst",
                "date_of_joining": "2025-02-02",
                "assigned_role": "EMPLOYEE",
                "password": "StrongInitialPass!456",
            },
            format="json",
        )
        self.assertEqual(dup.status_code, status.HTTP_400_BAD_REQUEST)

        # Creating Admin via employee onboarding form is rejected
        bad_admin = self.api.post(
            "/api/v1/employees/api/",
            {
                "first_name": "Rogue",
                "last_name": "Admin",
                "email": "rogue@test.local",
                "department": self.dept.pk,
                "designation": "System",
                "date_of_joining": "2025-02-02",
                "assigned_role": "ADMIN",
                "password": "StrongInitialPass!456",
            },
            format="json",
        )
        self.assertEqual(bad_admin.status_code, status.HTTP_400_BAD_REQUEST)

        # Second employee receives MW-EMP-0002
        resp2 = self.api.post(
            "/api/v1/employees/api/",
            {
                "first_name": "Elena",
                "last_name": "Vance",
                "email": "elena@test.local",
                "department": self.dept.pk,
                "designation": "Engineer",
                "date_of_joining": "2025-02-03",
                "assigned_role": "HR_MANAGER",
                "password": "StrongInitialPass!789",
            },
            format="json",
        )
        self.assertEqual(resp2.status_code, status.HTTP_201_CREATED)
        self.assertEqual(resp2.data["employee_id"], "MW-EMP-0002")

        # Soft deactivation disables user login and preserves record
        deact = self.api.post(f"/api/v1/employees/api/{emp.pk}/deactivate/")
        self.assertEqual(deact.status_code, status.HTTP_200_OK)
        emp.refresh_from_db()
        self.assertEqual(emp.employment_status, Employee.EmploymentStatus.INACTIVE)
        self.assertFalse(emp.user.is_active)

    def test_hr_cannot_create_employee_or_change_roles(self):
        user = CustomUser.objects.create_user(email="e1@test.local", password="StrongPass!123")
        emp = Employee.objects.create(
            user=user,
            employee_id="MW-EMP-0100",
            first_name="Jordan",
            last_name="Miles",
            email="e1@test.local",
            department=self.dept,
            designation="Analyst",
            date_of_joining=date(2025, 1, 1),
        )
        hr_api = APIClient()
        hr_api.force_authenticate(user=self.hr)

        resp_create = hr_api.post(
            "/api/v1/employees/api/",
            {
                "first_name": "Blocked",
                "last_name": "Create",
                "email": "blocked@test.local",
                "department": self.dept.pk,
                "designation": "Analyst",
                "date_of_joining": "2025-02-01",
                "assigned_role": "EMPLOYEE",
                "password": "StrongInitialPass!123",
            },
            format="json",
        )
        self.assertEqual(resp_create.status_code, status.HTTP_403_FORBIDDEN)

        resp_next = hr_api.get("/api/v1/employees/api/next-id/")
        self.assertEqual(resp_next.status_code, status.HTTP_403_FORBIDDEN)

        resp_role = hr_api.patch(
            f"/api/v1/employees/api/{emp.pk}/",
            {"assigned_role": "HR_MANAGER"},
            format="json",
        )
        self.assertEqual(resp_role.status_code, status.HTTP_400_BAD_REQUEST)

    def test_employee_self_profile_update_restricts_sensitive_fields(self):
        emp_user = CustomUser.objects.create_user(
            email="self@test.local", password="StrongPass!123", must_change_password=False
        )
        emp = Employee.objects.create(
            user=emp_user,
            employee_id="MW-EMP-0200",
            first_name="Nora",
            last_name="Kim",
            email="self@test.local",
            department=self.dept,
            designation="Designer",
            date_of_joining=date(2025, 1, 1),
        )
        self_api = APIClient()
        self_api.force_authenticate(user=emp_user)
        resp = self_api.patch(
            "/api/v1/employees/api/me/",
            {
                "phone_number": "+1-555-0199",
                "employee_id": "MW-EMP-9999",
                "assigned_role": "ADMIN",
            },
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        emp.refresh_from_db()
        self.assertEqual(emp.phone_number, "+1-555-0199")
        self.assertEqual(emp.employee_id, "MW-EMP-0200")
        self.assertEqual(emp.assigned_role, CustomUser.Role.EMPLOYEE)

    def test_shift_assignment_overlap_validation(self):
        user = CustomUser.objects.create_user(email="s@test.local", password="StrongPass!123")
        emp = Employee.objects.create(
            user=user,
            employee_id="MW-EMP-2002",
            first_name="Sam",
            last_name="Lee",
            email="s@test.local",
            department=self.dept,
            designation="Analyst",
            date_of_joining=date(2025, 1, 1),
        )
        shift1 = Shift.objects.create(name="Day", start_time=time(9, 0), end_time=time(18, 0), break_duration_minutes=60)
        shift2 = Shift.objects.create(name="Evening", start_time=time(14, 0), end_time=time(22, 0), break_duration_minutes=30)

        EmployeeShift.objects.create(employee=emp, shift=shift1, start_date=date(2025, 3, 1), end_date=date(2025, 3, 31))
        with self.assertRaises(ValidationError):
            EmployeeShift.objects.create(employee=emp, shift=shift2, start_date=date(2025, 3, 15), end_date=date(2025, 4, 15))
