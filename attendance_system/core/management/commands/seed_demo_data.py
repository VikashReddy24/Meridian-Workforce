from datetime import date, datetime, time, timedelta
from decimal import Decimal
import os
import secrets
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from accounts.models import CustomUser
from attendance.models import Attendance
from attendance.services import calculate_work_and_overtime
from biometrics.models import BiometricDevice, BiometricEnrollmentReference, BiometricVerification
from core.models import AuditLog, Holiday
from departments.models import Department
from employees.models import Employee, generate_next_employee_id
from leave_management.models import LeaveBalance, LeaveRequest, LeaveType
from notifications.models import Notification
from shifts.models import EmployeeShift, Shift


class Command(BaseCommand):
    help = (
        "Safely seeds repeatable, non-destructive demo/test accounts and realistic enterprise attendance data "
        "across all supported roles (ADMIN, HR_MANAGER, EMPLOYEE) and departments."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--password",
            type=str,
            help="Password applied to newly created demo accounts (or set DEMO_ACCOUNT_PASSWORD).",
        )
        parser.add_argument(
            "--if-env",
            action="store_true",
            help="Run only when ENABLE_DEMO_SEED=true and DEMO_ACCOUNT_PASSWORD is set.",
        )

    def _resolve_password(self, options) -> tuple[str | None, bool]:
        if_env = bool(options.get("if_env"))
        if if_env:
            enabled = os.environ.get("ENABLE_DEMO_SEED", "").strip().lower() in ("1", "true", "yes", "on")
            if not enabled:
                self.stdout.write("Skipping demo seed (ENABLE_DEMO_SEED is not enabled).")
                return None, False
            password = (options.get("password") or os.environ.get("DEMO_ACCOUNT_PASSWORD") or "").strip()
            if not password:
                self.stdout.write(
                    self.style.WARNING(
                        "ENABLE_DEMO_SEED is enabled, but DEMO_ACCOUNT_PASSWORD is empty. Skipping demo seed safely."
                    )
                )
                return None, False
            return password, False

        password = (options.get("password") or os.environ.get("DEMO_ACCOUNT_PASSWORD") or "").strip()
        generated = False
        if not password:
            password = f"Mw!{secrets.token_urlsafe(12)}9a"
            generated = True

        try:
            validate_password(password)
        except ValidationError as exc:
            raise CommandError(" ".join(exc.messages)) from exc

        return password, generated

    @transaction.atomic
    def handle(self, *args, **options):
        password, was_generated = self._resolve_password(options)
        if password is None:
            return

        # 1. Baseline reference data (LeaveTypes + simulated FP device)
        call_command("init_reference_data", stdout=self.stdout)

        BiometricDevice.objects.get_or_create(
            device_id="SIM-FACE-01",
            defaults={
                "name": "Lobby Facial Recognition Terminal (Simulated)",
                "modality": BiometricDevice.Modality.FACE,
                "provider_name": "SimulatedDevBiometricProvider",
                "external_reference": "DEV-SIM-FACE-001",
                "location": "Main Reception",
                "is_simulated": True,
                "is_active": True,
            },
        )

        # 2. Initial Administrator (preserves single-admin invariant: never duplicates an existing Admin)
        created_accounts: list[tuple[str, str, str, str]] = []
        existing_admin = CustomUser.objects.filter(role=CustomUser.Role.ADMIN).first() or CustomUser.objects.filter(
            is_superuser=True
        ).first()
        if existing_admin is None:
            admin_email = (os.environ.get("INITIAL_ADMIN_EMAIL") or "admin@meridianworkforce.local").strip().lower()
            existing_admin = CustomUser.objects.create_superuser(
                email=admin_email,
                password=password,
                first_name="System",
                last_name="Administrator",
                role=CustomUser.Role.ADMIN,
                must_change_password=False,
            )
            created_accounts.append(("ADMIN", "-", existing_admin.email, "Active"))

        # 3. Departments
        dept_specs = [
            ("ENG", "Engineering", "Core software architecture, platform reliability, and backend systems."),
            ("HR", "Human Resources", "People operations, talent onboarding, and attendance governance."),
            ("OPS", "Operations", "Facilities, logistics coordination, and shift operations."),
            ("FIN", "Finance & Compliance", "Payroll reconciliation, financial controls, and statutory audits."),
            ("PRD", "Product & Design", "Product strategy, UX research, and enterprise interface design."),
        ]
        departments: dict[str, Department] = {}
        for code, name, desc in dept_specs:
            dept, _ = Department.objects.get_or_create(
                code=code,
                defaults={"name": name, "description": desc},
            )
            departments[code] = dept

        # 4. Shifts (Standard + Early + Overnight)
        shift_specs = [
            ("Day Core (09:00-18:00)", time(9, 0), time(18, 0), 60, 15),
            ("Early Operations (07:00-16:00)", time(7, 0), time(16, 0), 60, 10),
            ("Night Support (22:00-06:00)", time(22, 0), time(6, 0), 30, 15),
        ]
        shifts: dict[str, Shift] = {}
        for name, start_t, end_t, brk, grace in shift_specs:
            shift, _ = Shift.objects.get_or_create(
                name=name,
                defaults={
                    "start_time": start_t,
                    "end_time": end_t,
                    "break_duration_minutes": brk,
                    "grace_period_minutes": grace,
                    "is_active": True,
                },
            )
            shifts[name] = shift

        today = timezone.localdate()
        # 5. Employees across HR_MANAGER and EMPLOYEE roles (preserving existing accounts)
        people_specs = [
            {
                "email": "priya.menon@meridianworkforce.local",
                "first_name": "Priya",
                "last_name": "Menon",
                "role": CustomUser.Role.HR_MANAGER,
                "dept": "HR",
                "designation": "HR Operations Manager",
                "joining": today - timedelta(days=540),
                "shift": "Day Core (09:00-18:00)",
                "must_change_password": False,
                "phone": "+1-555-0141",
            },
            {
                "email": "david.chen@meridianworkforce.local",
                "first_name": "David",
                "last_name": "Chen",
                "role": CustomUser.Role.HR_MANAGER,
                "dept": "HR",
                "designation": "People Compliance Lead",
                "joining": today - timedelta(days=460),
                "shift": "Day Core (09:00-18:00)",
                "must_change_password": False,
                "phone": "+1-555-0142",
            },
            {
                "email": "arjun.kapoor@meridianworkforce.local",
                "first_name": "Arjun",
                "last_name": "Kapoor",
                "role": CustomUser.Role.EMPLOYEE,
                "dept": "ENG",
                "designation": "Senior Backend Engineer",
                "joining": today - timedelta(days=410),
                "shift": "Day Core (09:00-18:00)",
                "must_change_password": False,
                "phone": "+1-555-0143",
            },
            {
                "email": "elena.vance@meridianworkforce.local",
                "first_name": "Elena",
                "last_name": "Vance",
                "role": CustomUser.Role.EMPLOYEE,
                "dept": "ENG",
                "designation": "Platform Architect",
                "joining": today - timedelta(days=390),
                "shift": "Day Core (09:00-18:00)",
                "must_change_password": False,
                "phone": "+1-555-0144",
            },
            {
                "email": "maya.patel@meridianworkforce.local",
                "first_name": "Maya",
                "last_name": "Patel",
                "role": CustomUser.Role.EMPLOYEE,
                "dept": "PRD",
                "designation": "Lead Product Designer",
                "joining": today - timedelta(days=340),
                "shift": "Day Core (09:00-18:00)",
                "must_change_password": False,
                "phone": "+1-555-0145",
            },
            {
                "email": "lucas.meyer@meridianworkforce.local",
                "first_name": "Lucas",
                "last_name": "Meyer",
                "role": CustomUser.Role.EMPLOYEE,
                "dept": "PRD",
                "designation": "Enterprise Product Manager",
                "joining": today - timedelta(days=300),
                "shift": "Day Core (09:00-18:00)",
                "must_change_password": False,
                "phone": "+1-555-0146",
            },
            {
                "email": "liam.oconnor@meridianworkforce.local",
                "first_name": "Liam",
                "last_name": "O'Connor",
                "role": CustomUser.Role.EMPLOYEE,
                "dept": "OPS",
                "designation": "Logistics Coordinator",
                "joining": today - timedelta(days=275),
                "shift": "Early Operations (07:00-16:00)",
                "must_change_password": False,
                "phone": "+1-555-0147",
            },
            {
                "email": "sophia.martinez@meridianworkforce.local",
                "first_name": "Sophia",
                "last_name": "Martinez",
                "role": CustomUser.Role.EMPLOYEE,
                "dept": "OPS",
                "designation": "Night Operations Specialist",
                "joining": today - timedelta(days=220),
                "shift": "Night Support (22:00-06:00)",
                "must_change_password": False,
                "phone": "+1-555-0148",
            },
            {
                "email": "hannah.kim@meridianworkforce.local",
                "first_name": "Hannah",
                "last_name": "Kim",
                "role": CustomUser.Role.EMPLOYEE,
                "dept": "FIN",
                "designation": "Financial Controller",
                "joining": today - timedelta(days=200),
                "shift": "Day Core (09:00-18:00)",
                "must_change_password": False,
                "phone": "+1-555-0149",
            },
            {
                "email": "omar.hassan@meridianworkforce.local",
                "first_name": "Omar",
                "last_name": "Hassan",
                "role": CustomUser.Role.EMPLOYEE,
                "dept": "FIN",
                "designation": "Compliance Analyst",
                "joining": today - timedelta(days=150),
                "shift": "Day Core (09:00-18:00)",
                "must_change_password": False,
                "phone": "+1-555-0150",
            },
            {
                "email": "onboarding.demo@meridianworkforce.local",
                "first_name": "Claire",
                "last_name": "Bennett",
                "role": CustomUser.Role.EMPLOYEE,
                "dept": "ENG",
                "designation": "Associate Software Engineer",
                "joining": today - timedelta(days=7),
                "shift": "Day Core (09:00-18:00)",
                "must_change_password": True,
                "phone": "+1-555-0151",
            },
        ]

        seeded_employees: dict[str, Employee] = {}
        for spec in people_specs:
            email = spec["email"].strip().lower()
            user = CustomUser.objects.filter(email__iexact=email).first()
            if user is None:
                user = CustomUser.objects.create_user(
                    email=email,
                    password=password,
                    first_name=spec["first_name"],
                    last_name=spec["last_name"],
                    role=spec["role"],
                    phone_number=spec["phone"],
                    must_change_password=spec["must_change_password"],
                    is_active=True,
                )
                created_flag = True
            else:
                created_flag = False

            emp = Employee.objects.filter(user=user).first() or Employee.objects.filter(email__iexact=email).first()
            if emp is None:
                emp = Employee.objects.create(
                    user=user,
                    employee_id=generate_next_employee_id(),
                    first_name=spec["first_name"],
                    last_name=spec["last_name"],
                    email=email,
                    phone_number=spec["phone"],
                    department=departments[spec["dept"]],
                    designation=spec["designation"],
                    date_of_joining=spec["joining"],
                    employment_status=Employee.EmploymentStatus.ACTIVE,
                    assigned_role=spec["role"],
                    address="Meridian Corporate Campus",
                    emergency_contact="HR Desk +1-555-0100",
                )
            seeded_employees[email] = emp

            if created_flag:
                note = "First login requires password change" if spec["must_change_password"] else "Ready for workspace login"
                created_accounts.append((spec["role"], emp.employee_id, email, note))

            # Assign active shift only if employee has no active assignment yet
            shift_obj = shifts[spec["shift"]]
            if not EmployeeShift.objects.filter(employee=emp, is_active=True).exists():
                EmployeeShift.objects.create(
                    employee=emp,
                    shift=shift_obj,
                    start_date=min(spec["joining"], today - timedelta(days=30)),
                    end_date=None,
                    is_active=True,
                )

            # Ensure leave balances for current year
            for leave_type in LeaveType.objects.filter(is_active=True):
                LeaveBalance.objects.get_or_create(
                    employee=emp,
                    leave_type=leave_type,
                    year=today.year,
                    defaults={"total_allocated": leave_type.default_annual_days, "used_days": Decimal("0.0")},
                )

        # 6. Holidays (future & annual markers avoiding today so KPIs show real attendance)
        holiday_specs = [
            ("New Year's Day", date(today.year, 1, 1), "Annual New Year company holiday.", True),
            ("Independence Day", date(today.year, 7, 4), "National Independence holiday.", True),
            ("Annual Engineering Summit Day", today + timedelta(days=21), "Company-wide non-working summit day.", False),
        ]
        for h_name, h_date, h_desc, h_annual in holiday_specs:
            if h_date != today:
                Holiday.objects.get_or_create(
                    date=h_date,
                    defaults={"name": h_name, "description": h_desc, "is_annual": h_annual},
                )

        # 7. Realistic Historical & Today Attendance Records (never overwrites existing records)
        tz = timezone.get_current_timezone()
        hr_reviewer = seeded_employees["priya.menon@meridianworkforce.local"].user

        # Historical 14 calendar days (weekdays only)
        historical_profiles = [
            ("priya.menon@meridianworkforce.local", 0, Attendance.Method.WEB),
            ("david.chen@meridianworkforce.local", 5, Attendance.Method.WEB),
            ("arjun.kapoor@meridianworkforce.local", 4, Attendance.Method.QR),
            ("elena.vance@meridianworkforce.local", 22, Attendance.Method.WEB),
            ("maya.patel@meridianworkforce.local", 6, Attendance.Method.BIOMETRIC),
            ("lucas.meyer@meridianworkforce.local", 12, Attendance.Method.QR),
            ("liam.oconnor@meridianworkforce.local", 5, Attendance.Method.BIOMETRIC),
            ("hannah.kim@meridianworkforce.local", 2, Attendance.Method.WEB),
            ("omar.hassan@meridianworkforce.local", 25, Attendance.Method.WEB),
        ]

        for offset in range(14, 0, -1):
            day = today - timedelta(days=offset)
            if day.weekday() >= 5 or Holiday.is_holiday(day):
                continue

            for idx, (email, delay_min, method) in enumerate(historical_profiles):
                emp = seeded_employees[email]
                if Attendance.objects.filter(employee=emp, attendance_date=day).exists():
                    continue
                active_shift = (
                    EmployeeShift.objects.select_related("shift")
                    .filter(employee=emp, is_active=True)
                    .order_by("-start_date")
                    .first()
                )
                shift_obj = active_shift.shift if active_shift else shifts["Day Core (09:00-18:00)"]

                # Deterministic variety: occasional absent or half-day without fake randomness
                if email == "omar.hassan@meridianworkforce.local" and offset == 4:
                    Attendance.objects.create(
                        employee=emp,
                        shift=shift_obj,
                        attendance_date=day,
                        status=Attendance.Status.ABSENT,
                        check_in_method=Attendance.Method.ADMIN,
                        notes="Unplanned absence logged for historical completeness.",
                    )
                    continue

                base_in = timezone.make_aware(datetime.combine(day, shift_obj.start_time), tz)
                actual_delay = delay_min if (offset + idx) % 3 == 0 else min(delay_min, 5)
                check_in_dt = base_in + timedelta(minutes=actual_delay)
                # Some overtime on alternating days
                extra_out_min = 90 if (idx % 2 == 0 and offset % 4 == 0) else 10
                base_out = timezone.make_aware(datetime.combine(day, shift_obj.end_time), tz)
                if shift_obj.is_overnight:
                    base_out += timedelta(days=1)
                check_out_dt = base_out + timedelta(minutes=extra_out_min)

                is_late = actual_delay > shift_obj.grace_period_minutes
                work_hrs, ot_hrs = calculate_work_and_overtime(check_in_dt, check_out_dt, shift_obj)
                att_status = Attendance.Status.LATE if is_late else Attendance.Status.PRESENT
                if email == "lucas.meyer@meridianworkforce.local" and offset == 2:
                    check_out_dt = check_in_dt + timedelta(hours=4)
                    work_hrs, ot_hrs = calculate_work_and_overtime(check_in_dt, check_out_dt, shift_obj)
                    att_status = Attendance.Status.HALF_DAY

                Attendance.objects.create(
                    employee=emp,
                    shift=shift_obj,
                    attendance_date=day,
                    check_in_time=check_in_dt,
                    check_out_time=check_out_dt,
                    check_in_method=method,
                    check_out_method=method,
                    status=att_status,
                    total_work_hours=work_hrs,
                    overtime_hours=ot_hrs,
                    late_minutes=actual_delay if is_late else 0,
                    location_label="Meridian HQ",
                )

        # Today's realistic status mix (leaving Maya & Omar open for live check-in testing, Arjun checked in only)
        today_present_completed = [
            ("priya.menon@meridianworkforce.local", 3, Attendance.Method.WEB, True),
            ("david.chen@meridianworkforce.local", 6, Attendance.Method.QR, True),
            ("liam.oconnor@meridianworkforce.local", 4, Attendance.Method.BIOMETRIC, True),
            ("elena.vance@meridianworkforce.local", 24, Attendance.Method.WEB, True),  # Late arrival today
        ]
        for email, delay_min, method, completed in today_present_completed:
            emp = seeded_employees[email]
            if Attendance.objects.filter(employee=emp, attendance_date=today).exists():
                continue
            active_shift = EmployeeShift.objects.select_related("shift").filter(employee=emp, is_active=True).first()
            shift_obj = active_shift.shift if active_shift else shifts["Day Core (09:00-18:00)"]
            in_dt = timezone.make_aware(datetime.combine(today, shift_obj.start_time), tz) + timedelta(minutes=delay_min)
            out_dt = timezone.make_aware(datetime.combine(today, shift_obj.end_time), tz) if completed else None
            is_late = delay_min > shift_obj.grace_period_minutes
            work_hrs, ot_hrs = (
                calculate_work_and_overtime(in_dt, out_dt, shift_obj) if out_dt else (Decimal("0.00"), Decimal("0.00"))
            )
            Attendance.objects.create(
                employee=emp,
                shift=shift_obj,
                attendance_date=today,
                check_in_time=in_dt,
                check_out_time=out_dt,
                check_in_method=method,
                check_out_method=method if out_dt else "",
                status=Attendance.Status.LATE if is_late else Attendance.Status.PRESENT,
                total_work_hours=work_hrs,
                overtime_hours=ot_hrs,
                late_minutes=delay_min if is_late else 0,
                location_label="Meridian HQ",
            )

        # Arjun checked in today (can immediately test Check Out from UI)
        arjun = seeded_employees["arjun.kapoor@meridianworkforce.local"]
        if not Attendance.objects.filter(employee=arjun, attendance_date=today).exists():
            arjun_shift = shifts["Day Core (09:00-18:00)"]
            arjun_in = timezone.make_aware(datetime.combine(today, arjun_shift.start_time), tz) + timedelta(minutes=4)
            Attendance.objects.create(
                employee=arjun,
                shift=arjun_shift,
                attendance_date=today,
                check_in_time=arjun_in,
                check_in_method=Attendance.Method.QR,
                status=Attendance.Status.PRESENT,
                location_label="Meridian HQ (QR Gate A)",
            )

        # 8. Leave Requests (Approved covering today for Hannah, Pending for Lucas & Elena, Rejected historical for Omar)
        cl_type = LeaveType.objects.get(code="CL")
        sl_type = LeaveType.objects.get(code="SL")
        el_type = LeaveType.objects.get(code="EL")

        hannah = seeded_employees["hannah.kim@meridianworkforce.local"]
        if not LeaveRequest.objects.filter(employee=hannah, start_date=today, end_date=today).exists():
            lr_approved = LeaveRequest.objects.create(
                employee=hannah,
                leave_type=cl_type,
                start_date=today,
                end_date=today,
                total_days=Decimal("1.0"),
                reason="Scheduled family appointment.",
                status=LeaveRequest.Status.APPROVED,
                approver=hr_reviewer,
                approval_remarks="Approved for today; payroll balance updated.",
                reviewed_at=timezone.now() - timedelta(days=1),
            )
            bal = LeaveBalance.objects.filter(employee=hannah, leave_type=cl_type, year=today.year).first()
            if bal and bal.used_days == Decimal("0.0"):
                bal.used_days = Decimal("1.0")
                bal.save(update_fields=["used_days", "updated_at"])
            Attendance.objects.update_or_create(
                employee=hannah,
                attendance_date=today,
                defaults={
                    "shift": shifts["Day Core (09:00-18:00)"],
                    "status": Attendance.Status.ON_LEAVE,
                    "notes": f"Approved {cl_type.name} (#{lr_approved.pk})",
                },
            )

        lucas = seeded_employees["lucas.meyer@meridianworkforce.local"]
        next_mon = today + timedelta(days=4)
        if not LeaveRequest.objects.filter(employee=lucas, start_date=next_mon, end_date=next_mon + timedelta(days=1)).exists():
            LeaveRequest.objects.create(
                employee=lucas,
                leave_type=el_type,
                start_date=next_mon,
                end_date=next_mon + timedelta(days=1),
                total_days=Decimal("2.0"),
                reason="Out-of-town family travel.",
                status=LeaveRequest.Status.PENDING,
            )

        elena = seeded_employees["elena.vance@meridianworkforce.local"]
        next_week = today + timedelta(days=6)
        if not LeaveRequest.objects.filter(employee=elena, start_date=next_week, end_date=next_week).exists():
            LeaveRequest.objects.create(
                employee=elena,
                leave_type=sl_type,
                start_date=next_week,
                end_date=next_week,
                total_days=Decimal("1.0"),
                reason="Dental follow-up procedure.",
                status=LeaveRequest.Status.PENDING,
            )

        omar = seeded_employees["omar.hassan@meridianworkforce.local"]
        past_leave = today - timedelta(days=5)
        if not LeaveRequest.objects.filter(employee=omar, start_date=past_leave, end_date=past_leave).exists():
            LeaveRequest.objects.create(
                employee=omar,
                leave_type=cl_type,
                start_date=past_leave,
                end_date=past_leave,
                total_days=Decimal("1.0"),
                reason="Requested retroactive personal leave.",
                status=LeaveRequest.Status.REJECTED,
                approver=hr_reviewer,
                approval_remarks="Retroactive personal leave cannot override closed compliance window.",
                reviewed_at=timezone.now() - timedelta(days=3),
            )

        # 9. Biometric Metadata & Sample Simulated Verifications
        fp_dev = BiometricDevice.objects.get(device_id="SIM-FP-01")
        face_dev = BiometricDevice.objects.get(device_id="SIM-FACE-01")
        liam = seeded_employees["liam.oconnor@meridianworkforce.local"]
        BiometricEnrollmentReference.objects.get_or_create(
            employee=liam,
            device=fp_dev,
            defaults={"external_subject_id": f"EXT-FP-{liam.employee_id}", "is_active": True},
        )
        maya = seeded_employees["maya.patel@meridianworkforce.local"]
        BiometricEnrollmentReference.objects.get_or_create(
            employee=maya,
            device=face_dev,
            defaults={"external_subject_id": f"EXT-FACE-{maya.employee_id}", "is_active": True},
        )
        if not BiometricVerification.objects.filter(employee=liam).exists():
            BiometricVerification.objects.create(
                employee=liam,
                device=fp_dev,
                modality=fp_dev.modality,
                provider_name=fp_dev.provider_name,
                is_simulated=True,
                status=BiometricVerification.Status.SUCCESS,
                external_event_id=f"SIM-{liam.employee_id}-001",
                message="Simulated fingerprint check-in verified.",
            )

        # 10. Notifications & Audit Trail (no secrets or plaintext passwords)
        if not Notification.objects.filter(recipient=existing_admin).exists():
            Notification.objects.create(
                recipient=existing_admin,
                title="Pending Leave Approvals",
                message="2 employee leave requests are awaiting management review.",
                category=Notification.Category.LEAVE,
                link="/leaves/",
            )
            Notification.objects.create(
                recipient=existing_admin,
                title="Workspace Reference Initialized",
                message="Departments, shifts, leave policies, and simulated biometric terminals are active.",
                category=Notification.Category.SYSTEM,
                is_read=True,
                read_at=timezone.now(),
            )

        for emp_email, title, msg in [
            ("priya.menon@meridianworkforce.local", "Leave Queue Ready", "2 employee leave applications require HR review."),
            ("arjun.kapoor@meridianworkforce.local", "Morning QR Check-In Confirmed", "Your morning check-in was recorded under Day Core (09:00-18:00)."),
            ("hannah.kim@meridianworkforce.local", "Leave Request Approved", "Your Casual Leave for today has been approved and synced to attendance."),
        ]:
            target_user = seeded_employees[emp_email].user
            if not Notification.objects.filter(recipient=target_user, title=title).exists():
                Notification.objects.create(
                    recipient=target_user,
                    title=title,
                    message=msg,
                    category=Notification.Category.ATTENDANCE if "Check-In" in title else Notification.Category.LEAVE,
                )

        if not AuditLog.objects.filter(action="DEMO_DATASET_SEEDED").exists():
            AuditLog.objects.create(
                actor=existing_admin,
                action="DEMO_DATASET_SEEDED",
                target_model="Workspace",
                target_id="seed_demo_data",
                description="Initialized enterprise departments, shifts, employee profiles, leave records, and attendance history.",
                metadata={"departments": len(departments), "employees": len(seeded_employees)},
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"Demo dataset synced safely ({len(departments)} departments, {len(shifts)} shifts, "
                f"{len(seeded_employees)} employee/HR profiles)."
            )
        )
        if created_accounts:
            self.stdout.write("Newly created demo accounts:")
            for role, emp_id, email, note in created_accounts:
                self.stdout.write(f"  - [{role}] {emp_id} | {email} ({note})")
            if was_generated:
                self.stdout.write(
                    self.style.WARNING(
                        f"Generated one-time demo password (not stored in plaintext): {password}"
                    )
                )
        else:
            self.stdout.write("All demo user accounts already existed and were preserved without modification.")
