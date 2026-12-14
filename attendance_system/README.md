# Meridian Workforce — Enterprise Employee Attendance Management System

Production-oriented Enterprise Employee Attendance Management System (**Data Alcott Systems PY-EN-003**) built with **Python 3.11+**, **Django 5.x**, **Django REST Framework**, **MySQL 8.x**, **React + TypeScript**, and **Chart.js**.

---

## Unified Architecture

- **Backend & Database (Single Source of Truth)**: Django 5.x + Django REST Framework connected exclusively to **MySQL 8.x** (`attendance_system/`).
- **Frontend**: React + TypeScript + Tailwind + Chart.js (`src/`) communicating directly with Django `/api/v1/...` REST endpoints and `/reports/export/...` endpoints using Django session authentication and CSRF protection (proxied via `vite.config.ts` in development).
- **Server-Rendered Django Templates**: Also preserved under `attendance_system/templates/` for Django-only direct browsing on port `8000`.
- **No Mock Persistence**: Zero in-memory JS databases, zero Express APIs, zero preloaded mock employees/attendance, and zero public self-signup routes.

```text
├── src/                         # React + TypeScript Meridian Workforce frontend (Port 3000)
│   ├── api/client.ts            # Session + CSRF Django REST client
│   ├── components/              # Chart.js visualizations
│   ├── types.ts                 # DRF-aligned TypeScript types
│   └── App.tsx                  # Full Meridian Workforce workspace UI
└── attendance_system/           # Django 5.x + DRF + MySQL 8.x Backend (Port 8000)
    ├── manage.py
    ├── requirements.txt
    ├── .env.example
    ├── scripts/setup_mysql.sql
    ├── config/                  # Settings, URLs, CORS/CSRF, PyMySQL shim
    ├── accounts/                # Email-login CustomUser, bootstrap_admin, password change APIs
    ├── core/                    # DashboardAPI, Holidays, AuditLog, RBAC, init_reference_data
    ├── departments/             # Department CRUD
    ├── employees/               # Auto MW-EMP-XXXX sequence, Admin-only onboarding, soft deactivation
    ├── shifts/                  # Standard & overnight shifts, overlap-validated assignments
    ├── attendance/              # Check-in/out engine, OT calculations, signed single-use QR tokens
    ├── biometrics/              # Modular BaseBiometricProvider & SimulatedDevBiometricProvider
    ├── leave_management/        # Leave types, balances, overlap check, approval -> attendance sync
    ├── reports/                 # Analytics API, PDF (ReportLab) & Excel (openpyxl) exports
    └── notifications/           # In-app notifications, email alerts, Admin broadcasts
```

---

## Local Setup on Windows (Python 3.11+, MySQL 8.x & Node.js)

### 1. Create MySQL 8.x Database & User

Open **MySQL Command Line Client** or **MySQL Workbench** as root and run:

```sql
SOURCE attendance_system/scripts/setup_mysql.sql;
```

Or execute manually (replace with a strong secret password):

```sql
CREATE DATABASE IF NOT EXISTS enterprise_attendance CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS 'attendance_user'@'localhost' IDENTIFIED BY 'YourStrongPasswordHere';
GRANT ALL PRIVILEGES ON enterprise_attendance.* TO 'attendance_user'@'localhost';
FLUSH PRIVILEGES;
```

### 2. Configure Django Backend (`attendance_system/`)

```powershell
cd attendance_system
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `attendance_system/.env`:
- `DJANGO_SECRET_KEY` — generate a long random secret key
- `DB_NAME=enterprise_attendance`
- `DB_USER=attendance_user`
- `DB_PASSWORD=YourStrongPasswordHere`
- `DB_HOST=127.0.0.1`
- `DB_PORT=3306`

### 3. Apply Database Migrations

Initial migrations (`0001_initial.py`) are included for all 10 Django apps:

```powershell
python manage.py migrate
```

### 4. Bootstrap the ONE Initial Administrator Account

Create the initial Administrator interactively (or via `INITIAL_ADMIN_EMAIL` / `INITIAL_ADMIN_PASSWORD` environment variables):

```powershell
python manage.py bootstrap_admin
```

Optionally initialize baseline reference lookup data (standard Leave Types and simulated Biometric Terminal definitions — creates **zero** employee or attendance records):

```powershell
python manage.py init_reference_data
```

Optionally load repeatable demo/test accounts across `ADMIN`, `HR_MANAGER`, and `EMPLOYEE` roles with realistic departments, shifts, attendance history, leave workflows, biometric verification logs, and notifications (each newly created account receives a unique random password printed once to stdout or shown to the authorized Admin in **Account & Security**):

```powershell
python manage.py seed_demo_data
```

Seeded demo accounts cover all three roles (`admin@meridianworkforce.local` if no Admin exists yet, `priya.menon@meridianworkforce.local` / `david.chen@meridianworkforce.local` as HR Managers, `arjun.kapoor@meridianworkforce.local` / `maya.patel@meridianworkforce.local` / etc. across 5 departments, plus `onboarding.demo@meridianworkforce.local` with forced first-login password rotation).

### 5. Run Django Backend & React Frontend

Terminal 1 (Django Backend on port `8000`):

```powershell
cd attendance_system
.\venv\Scripts\Activate.ps1
python manage.py runserver 8000
```

Terminal 2 (React Frontend on port `3000`):

```powershell
npm install
npm run dev
```

Open `http://127.0.0.1:3000/` in your browser and sign in with your Administrator **email address and password**.

---

## Onboarding Employees

1. Sign in as **Administrator**.
2. Click **Create Employee Account** (only Administrators have permission to create employee or HR Manager accounts; HR Managers and Employees cannot create accounts or elevate roles).
3. Employee IDs (`MW-EMP-0001`, `MW-EMP-0002`, ...) are assigned automatically on the backend inside an atomic transaction.
4. Copy the one-time credentials shown immediately after creation. On first login, the employee is required to change their temporary initial password before accessing attendance, QR, or leave features.

---

## Running Automated Tests

```powershell
cd attendance_system
.\venv\Scripts\Activate.ps1
python manage.py test
```

---

## Cloud Deployment (Railway + MySQL 8 + Google AI Studio)

See the root [`DEPLOYMENT.md`](../DEPLOYMENT.md) for complete browser-based steps covering GitHub sync, Railway MySQL 8 provisioning, `attendance_system/railway.toml` deployment, production environment variables (`MYSQL_URL`, `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=False`, `FRONTEND_ORIGIN`), and connecting the React frontend via `VITE_API_BASE_URL`.

