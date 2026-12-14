# Meridian Workforce — Cloud Deployment Guide (GitHub + Railway + Google AI Studio)

This repository is prepared for a split cloud deployment that preserves the required architecture:
- **Frontend:** React + TypeScript + Chart.js (published via Google AI Studio or any static host)
- **Backend:** Python 3.11 + Django 5 + Django REST Framework (`attendance_system/`)
- **Database:** MySQL 8.x (hosted on Railway)

> **Important:** Nothing is deployed to Railway or MySQL yet. Follow the browser steps below in order to provision MySQL, deploy Django on Railway, and connect your published React frontend.

---

## Step 1: Push the Complete Project to GitHub

1. Initialize or connect your GitHub repository from the project root (containing both `src/` and `attendance_system/`).
2. Confirm **no `.env` files, passwords, or secret keys** are staged (`git status` should never list `.env` or `attendance_system/.env`; `.gitignore` ignores them while keeping `.env.example` and `attendance_system/.env.example`).
3. Push all files—including `attendance_system/requirements.txt`, `attendance_system/railway.toml`, `attendance_system/Procfile`, and all `0001_initial.py` migrations—to your GitHub repository.

---

## Step 2: Create the MySQL 8 Service on Railway (Browser UI)

1. Sign in to [Railway](https://railway.app) and click **New Project**.
2. Choose **Deploy from GitHub repo** (or create an **Empty Project** first, then add services).
3. On the Railway project canvas, click **+ New** → **Database** → **Add MySQL**.
4. Wait until the MySQL service status shows **Online**. Railway automatically provisions a MySQL 8 database and creates `MYSQL_URL`, `MYSQLHOST`, `MYSQLPORT`, `MYSQLDATABASE`, `MYSQLUSER`, and `MYSQLPASSWORD` on the MySQL service.

---

## Step 3: Deploy the Django Backend from GitHub on Railway

1. On the same Railway project canvas, click **+ New** → **GitHub Repo** and select your Meridian Workforce repository.
2. Immediately open the new Django service → **Settings**:
   - Set **Root Directory** to `attendance_system` (critical so Railway detects `requirements.txt`, `railway.toml`, and `Procfile`).
   - Verify **Custom Start Command** is empty or matches `attendance_system/railway.toml`:
     ```bash
     python manage.py migrate --noinput && python manage.py init_reference_data && python manage.py bootstrap_admin --from-env-if-set && python manage.py collectstatic --noinput && gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 120
     ```
3. Open the Django service → **Variables** tab and add these environment variables:

| Variable | Value |
| --- | --- |
| `MYSQL_URL` | `${{MySQL.MYSQL_URL}}` |
| `DJANGO_SECRET_KEY` | A long random 50+ character secret string |
| `DJANGO_DEBUG` | `False` |
| `DJANGO_ALLOWED_HOSTS` | `.up.railway.app,healthcheck.railway.app` |
| `FRONTEND_ORIGIN` | Your Google AI Studio published app URL (see Step 4, e.g. `https://ais-pre-xxxx.run.app`) |
| `CORS_ALLOWED_ORIGINS` | Comma-separated frontend origins, e.g. `https://ais-pre-xxxx.run.app,https://ais-dev-xxxx.run.app` |
| `CSRF_TRUSTED_ORIGINS` | Comma-separated frontend + backend origins, e.g. `https://ais-pre-xxxx.run.app,https://ais-dev-xxxx.run.app` |
| `INITIAL_ADMIN_EMAIL` | Your initial Administrator email address |
| `INITIAL_ADMIN_PASSWORD` | Strong initial Administrator password (8+ chars, non-common) |
| `ENABLE_DEMO_SEED` | Optional (`true` to preload demo departments, shifts, employees, attendance, and leaves on startup; keep `false` for blank production) |
| `DEMO_ACCOUNT_PASSWORD` | Required only if `ENABLE_DEMO_SEED=true`; strong initial password assigned to newly seeded demo HR/employee accounts |
| `TIME_ZONE` | `UTC` (or your organization's IANA timezone, e.g. `Asia/Kolkata`) |

4. Open the Django service → **Settings** → **Networking** → **Generate Domain**.
   - Copy the generated HTTPS URL, for example: `https://meridian-workforce-production.up.railway.app`.
5. Trigger or wait for deployment to finish. Check **Deploy Logs** to confirm:
   - `Applying ... 0001_initial... OK` (migrations ran against Railway MySQL)
   - `Initialized system reference leave types and simulated biometric device metadata.`
   - `Created initial administrator account: ...`
   - `Listening at: http://0.0.0.0:...` (Gunicorn running)
6. Visit `https://<your-railway-domain>/api/v1/accounts/csrf/` in your browser—you should receive JSON `{"csrfToken": "..."}`.

---

## Step 4: Connect the Published React Frontend (Google AI Studio)

1. In Google AI Studio, open your app's environment / build variables (or `.env` in external static hosting) and set:
   ```env
   VITE_API_BASE_URL=https://<your-railway-domain>
   ```
   *(Do **not** include a trailing slash.)*
2. Click **Publish** in Google AI Studio so Vite builds `dist/` with `VITE_API_BASE_URL` baked into the frontend bundle.
3. Copy your published Google AI Studio URL (`https://ais-pre-...run.app`) and make sure it is listed in Railway's `FRONTEND_ORIGIN` (and `CORS_ALLOWED_ORIGINS` / `CSRF_TRUSTED_ORIGINS`) on the Django service, then redeploy Django if you updated those variables after Step 3.
4. Open the published React app and sign in using `INITIAL_ADMIN_EMAIL` and `INITIAL_ADMIN_PASSWORD`.

---

## Security Notes

- In production (`DJANGO_DEBUG=False`), Django enforces `SESSION_COOKIE_SECURE=True`, `CSRF_COOKIE_SECURE=True`, and `SameSite=None` so authenticated session cookies and CSRF tokens work securely over HTTPS between AI Studio and Railway.
- Remove or rotate `INITIAL_ADMIN_PASSWORD` from Railway Variables after the initial Administrator account has been created if desired (`bootstrap_admin` runs once and never overwrites or duplicates an existing admin).
