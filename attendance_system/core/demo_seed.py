from datetime import date, datetime, time, timedelta
from decimal import Decimal
import os
import secrets
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import transaction
from django.utils import timezone
from accounts.models import CustomUser
from attendance.models import Attendance
from attendance.services import compute_work_and_overtime
from biometrics.models import BiometricDevice, BiometricEnrollmentReference, BiometricVerification
from core.models import AuditLog, Holiday
from departments.models import Department
from employees.models import Employee, generate_next_employee_id
from leave_management.models import LeaveBalance, LeaveRequest, LeaveType
from notifications.models import Notification
from shifts.models import EmployeeShift, Shift


DEPARTMENT_SPECS = [
    ("ENG", "Engineering", "Core software architecture, platform reliability, and backend systems."),
    ("HR", "Human Resources", "People operations, talent onboarding, and attendance governance."),
    ("OPS", "Operations", "Facilities, logistics coordination, and shift operations."),
    ("FIN", "Finance & Compliance", "Payroll reconciliation, financial controls, and statutory audits."),
    ("PRD", "Product & Design", "Product strategy, UX research, and enterprise interface design."),
]

DEPARTMENT_NAME_BY_CODE = {code: name for code, name, _ in DEPARTMENT_SPECS}

DEMO_PEOPLE_SPECS = [
    {
        "email": "priya.menon@meridianworkforce.local",
        "first_name": "Priya",
        "last_name": "Menon",
        "role": CustomUser.Role.HR_MANAGER,
        "dept": "HR",
        "designation": "HR Operations Manager",
        "joining_days_ago": 540,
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
        "joining_days_ago": 460,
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
        "joining_days_ago": 410,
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
        "joining_days_ago": 390,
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
        "joining_days_ago": 340,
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
        "joining_days_ago": 300,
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
        "joining_days_ago": 275,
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
        "joining_days_ago": 220,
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
        "joining_days_ago": 200,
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
        "joining_days_ago": 150,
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
        "joining_days_ago": 7,
        "shift": "Day Core (09:00-18:00)",
        "must_change_password": True,
        "phone": "+1-555-0151",
    },
]


def generate_unique_demo_password(user_email: str = "") -> str:
    """Generate a unique, high-entropy initial password validated by Django's AUTH_PASSWORD_VALIDATORS."""
    for _ in range(12):
        token = secrets.token_urlsafe(12)
        candidate = f"Mw!{token}9a"
        try:
            validate_password(candidate)
            return candidate
        except ValidationError:
            continue
    raise ValueError(f"Unable to generate a compliant initial password for {user_email or 'demo account'}.")


def get_demo_directory_status() -> dict:
    """
    Query the live MySQL database and return the actual provisioning state of the demo role directory.
    Never returns password hashes or plaintext secrets.
    """
    accounts_status = []

    existing_admin = CustomUser.objects.filter(role=CustomUser.Role.ADMIN).first() or CustomUser.objects.filter(
        is_superuser=True
    ).first()
    fallback_admin_email = (os.environ.get("INITIAL_ADMIN_EMAIL") or "admin@meridianworkforce.local").strip().lower()
    admin_provisioned = existing_admin is not None
    admin_must_change = bool(existing_admin.must_change_password) if existing_admin else False
    accounts_status.append(
        {
            "email": existing_admin.email if existing_admin else fallback_admin_email,
            "full_name": existing_admin.get_full_name() or "System Administrator" if existing_admin else "System Administrator",
            "role": CustomUser.Role.ADMIN,
            "employee_id": "-",
            "department_name": "Executive / System",
            "is_provisioned": admin_provisioned,
            "database_status": (
                "Provisioned in MySQL (Password rotation required)"
                if admin_provisioned and admin_must_change
                else ("Provisioned in MySQL" if admin_provisioned else "Not Provisioned")
            ),
            "is_active": bool(existing_admin.is_active) if existing_admin else False,
            "must_change_password": admin_must_change,
        }
    )

    emails = [spec["email"].strip().lower() for spec in DEMO_PEOPLE_SPECS]
    users_by_email = {u.email.lower(): u for u in CustomUser.objects.filter(email__in=emails)}
    emps_by_email = {
        e.email.lower(): e
        for e in Employee.objects.select_related("department").filter(email__in=emails)
    }

    for spec in DEMO_PEOPLE_SPECS:
        email = spec["email"].strip().lower()
        user = users_by_email.get(email)
        emp = emps_by_email.get(email)
        is_provisioned = bool(user and emp)
        must_change = bool(user.must_change_password) if user else spec["must_change_password"]
        accounts_status.append(
            {
                "email": email,
                "full_name": emp.full_name if emp else f"{spec['first_name']} {spec['last_name']}",
                "role": user.role if user else spec["role"],
                "employee_id": emp.employee_id if emp else None,
                "department_name": emp.department.name if emp else DEPARTMENT_NAME_BY_CODE.get(spec["dept"], spec["dept"]),
                "is_provisioned": is_provisioned,
                "database_status": (
                    "Provisioned in MySQL (Password rotation required)"
                    if is_provisioned and must_change
                    else ("Provisioned in MySQL" if is_provisioned else "Not Provisioned")
                ),
                "is_active": bool(user.is_active) if user else False,
                "must_change_password": must_change,
            }
        )

    return {
        "accounts": accounts_status,
        "counts": {
            "departments": Department.objects.count(),
            "employees": Employee.objects.count(),
            "attendance_records": Attendance.objects.count(),
            "leave_requests": LeaveRequest.objects.count(),
            "notifications": Notification.objects.count(),
        },
    }


@transaction.atomic
def seed_demo_workspace(*, reset_existing_demo_passwords: bool = False, stdout=None) -> dict:
    """
    Safely seeds repeatable, non-destructive demo/test accounts with unique per-account initial
    passwords (securely hashed in Django) and realistic enterprise attendance data.
    Never modifies existing accounts unless reset_existing_demo_passwords=True is explicitly requested
    (and even then, never modifies Administrator or non-demo employee accounts).
    """
    # 1. Baseline reference data (LeaveTypes + simulated FP device)
    call_command("init_reference_data", stdout=stdout)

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

    one_time_credentials: list[dict] = []
    created_count = 0
    rotated_count = 0
    preserved_count = 0

    # 2. Initial Administrator (preserves single-admin invariant: never duplicates or resets an existing Admin)
    existing_admin = CustomUser.objects.filter(role=CustomUser.Role.ADMIN).first() or CustomUser.objects.filter(
        is_superuser=True
    ).first()
    if existing_admin is None:
        admin_email = (os.environ.get("INITIAL_ADMIN_EMAIL") or "admin@meridianworkforce.local").strip().lower()
        admin_password = generate_unique_demo_password(admin_email)
        existing_admin = CustomUser.objects.create_superuser(
            email=admin_email,
            password=admin_password,
            first_name="System",
            last_name="Administrator",
            role=CustomUser.Role.ADMIN,
            must_change_password=False,
        )
        created_count += 1
        one_time_credentials.append(
            {
                "employee_id": "-",
                "full_name": "System Administrator",
                "email": existing_admin.email,
                "role": CustomUser.Role.ADMIN,
                "department_name": "Executive / System",
                "initial_password": admin_password,
                "must_change_password": False,
                "credential_event": "CREATED",
            }
        )
    else:
        preserved_count += 1

    # 3. Departments
    departments: dict[str, Department] = {}
    for code, name, desc in DEPARTMENT_SPECS:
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

    # 5. Employees across HR_MANAGER and EMPLOYEE roles (unique password per account)
    seeded_employees: dict[str, Employee] = {}
    for spec in DEMO_PEOPLE_SPECS:
        email = spec["email"].strip().lower()
        joining_date = today - timedelta(days=spec["joining_days_ago"])
        user = CustomUser.objects.filter(email__iexact=email).first()
        issued_password = None
        event_type = None

        if user is None:
            issued_password = generate_unique_demo_password(email)
            user = CustomUser.objects.create_user(
                email=email,
                password=issued_password,
                first_name=spec["first_name"],
                last_name=spec["last_name"],
                role=spec["role"],
                phone_number=spec["phone"],
                must_change_password=spec["must_change_password"],
                is_active=True,
            )
            created_count += 1
            event_type = "CREATED"
        elif reset_existing_demo_passwords and not user.is_admin_role:
            issued_password = generate_unique_demo_password(email)
            user.set_password(issued_password)
            user.must_change_password = spec["must_change_password"]
            user.save(update_fields=["password", "must_change_password", "updated_at"])
            rotated_count += 1
            event_type = "ROTATED"
        else:
            preserved_count += 1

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
                date_of_joining=joining_date,
                employment_status=Employee.EmploymentStatus.ACTIVE,
                assigned_role=spec["role"],
                address="Meridian Corporate Campus",
                emergency_contact="HR Desk +1-555-0100",
            )
        seeded_employees[email] = emp

        if issued_password is not None and event_type is not None:
            one_time_credentials.append(
                {
                    "employee_id": emp.employee_id,
                    "full_name": emp.full_name,
                    "email": email,
                    "role": spec["role"],
                    "department_name": emp.department.name,
                    "initial_password": issued_password,
                    "must_change_password": spec["must_change_password"],
                    "credential_event": event_type,
                }
            )

        # Assign active shift only if employee has no active assignment yet
        shift_obj = shifts[spec["shift"]]
        if not EmployeeShift.objects.filter(employee=emp, is_active=True).exists():
            EmployeeShift.objects.create(
                employee=emp,
                shift=shift_obj,
                start_date=min(joining_date, today - timedelta(days=30)),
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
            extra_out_min = 90 if (idx % 2 == 0 and offset % 4 == 0) else 10
            base_out = timezone.make_aware(datetime.combine(day, shift_obj.end_time), tz)
            if shift_obj.is_overnight:
                base_out += timedelta(days=1)
            check_out_dt = base_out + timedelta(minutes=extra_out_min)

            is_late = actual_delay > shift_obj.grace_period_minutes
            att_status = Attendance.Status.LATE if is_late else Attendance.Status.PRESENT
            if email == "lucas.meyer@meridianworkforce.local" and offset == 2:
                check_out_dt = check_in_dt + timedelta(hours=4)
                att_status = Attendance.Status.HALF_DAY

            att = Attendance(
                employee=emp,
                shift=shift_obj,
                attendance_date=day,
                check_in_time=check_in_dt,
                check_out_time=check_out_dt,
                check_in_method=method,
                check_out_method=method,
                status=att_status,
                late_minutes=actual_delay if is_late else 0,
                location_label="Meridian HQ",
            )
            work_hrs, ot_hrs = compute_work_and_overtime(att, check_in_dt, check_out_dt)
            att.total_work_hours = work_hrs
            att.overtime_hours = ot_hrs
            att.save()

    today_present_completed = [
        ("priya.menon@meridianworkforce.local", 3, Attendance.Method.WEB, True),
        ("david.chen@meridianworkforce.local", 6, Attendance.Method.QR, True),
        ("liam.oconnor@meridianworkforce.local", 4, Attendance.Method.BIOMETRIC, True),
        ("elena.vance@meridianworkforce.local", 24, Attendance.Method.WEB, True),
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
        att = Attendance(
            employee=emp,
            shift=shift_obj,
            attendance_date=today,
            check_in_time=in_dt,
            check_out_time=out_dt,
            check_in_method=method,
            check_out_method=method if out_dt else "",
            status=Attendance.Status.LATE if is_late else Attendance.Status.PRESENT,
            late_minutes=delay_min if is_late else 0,
            location_label="Meridian HQ",
        )
        if out_dt:
            work_hrs, ot_hrs = compute_work_and_overtime(att, in_dt, out_dt)
            att.total_work_hours = work_hrs
            att.overtime_hours = ot_hrs
        att.save()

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

    # 8. Leave Requests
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

    return {
        "one_time_credentials": one_time_credentials,
        "created_count": created_count,
        "rotated_count": rotated_count,
        "preserved_count": preserved_count,
        "departments_count": len(departments),
        "shifts_count": len(shifts),
        "employees_count": len(seeded_employees),
        "directory": get_demo_directory_status(),
    }
