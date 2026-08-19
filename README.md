# HealthConnect Studio

**HealthConnect Studio** is a production-ready, modular Django 5.x web application architected for ingesting SQLite `.db` databases (Android/Apple Health Connect exports), dynamically migrating schemas into a **Neon Serverless PostgreSQL** database, analyzing health metrics, and generating draggable, resizable GridStack.js telemetry dashboards with Google Drive automated backups.

---

## 🌟 Key Architectural Features

### 1. Dual Authentication, RBAC & First-User Admin Bootstrap
- **Google OAuth2 & Local Auth:** Supports standard email/password registration and Google OAuth with automatic account linking when emails match.
- **First-User Bootstrap Rule:** Automatically assigns `is_staff = True`, `is_superuser = True`, and the `Admin` role to the very first registered user.
- **Dedicated Admin Control Suite:** Distinct custom administrative dashboard (`/admin-console/`) providing user management, role delegation, table storage analytics, and system audit logs.

### 2. Dynamic `.db` Ingestion & Schema Migration to Neon
- **SQLite Catalog Inspection:** Dynamically inspects tables, columns, constraints, foreign keys, and data types via `PRAGMA table_info` and catalog queries.
- **Dynamic PostgreSQL Table Generation:** Maps SQLite data types (`INTEGER`, `REAL`, `TEXT`, `BLOB`, `DATETIME`) cleanly to PostgreSQL equivalents (`BIGINT`, `DOUBLE PRECISION`, `TEXT`, `BYTEA`, `TIMESTAMPTZ`, `JSONB`) in isolated user-namespaced tables.
- **Batch Row Migration:** Bulk inserts records with timestamp coercion, conflict handling, and type-safe transformation.

### 3. Automated Health Metric Detection & Dashboard Visualization
- **Health Pattern Analyzer:** Automatically detects health telemetry patterns:
  - **Heart Rate & Cardio:** Spline / Area chart
  - **Steps & Cadence:** Bar / Column chart
  - **Active Calories:** Energy burn chart
  - **Sleep Stages:** Donut / Radial distribution chart
  - **Blood Pressure:** Dual-series systolic/diastolic tracking
  - **KPI Cards:** Min, Max, Avg, Latest, and Total calculations
- **Interactive GridStack.js Grid:** 12-column responsive layout allowing users to drag, resize, and rearrange widget panels.
- **Layout Position Persistence:** Grid movements debounced and automatically persisted to PostgreSQL via JSON API.
- **Widget Drawer:** Slide-out drawer to toggle visibility of any detected table or metric.

### 4. Fast Loading & Inline Records Editing
- **Zero-Reload Reactivity:** Powered by HTMX 1.9+ and Alpine.js.
- **Inline Cell Editing:** Click any data cell in the Data Explorer to swap in an inline editor that validates types and updates PostgreSQL records with instant optimistic feedback and toast notifications.

### 5. Google Drive & Multi-Format Cloud Backups
- **Google Drive API v3:** Connects via OAuth (`drive.file` scope) with Drive folder picker and folder creator.
- **Automated Scheduled Backups:** Celery worker or management command `python manage.py run_scheduled_backups`.
- **Instant Export Formats:**
  - Reconstructed SQLite DB (`.sqlite`)
  - Compressed SQL Dump (`.sql.gz`)
  - CSV Bundle (`.zip`)
- **Direct Download or Push to Drive:** Supports 1-click browser download or push to Drive.

---

## 🛠️ Tech Stack
- **Backend:** Python 3.11+, Django 5.x, Django REST Framework, `dj-database-url`, `psycopg2-binary`, `whitenoise`, `gunicorn`, `celery`.
- **Database:** Neon Serverless PostgreSQL (Primary) + `sqlite3` engine for ingestion inspection.
- **Frontend & Reactivity:** Tailwind CSS, HTMX 1.9.10, Alpine.js 3.13.
- **Dashboard & Grid:** GridStack.js 10.1, ApexCharts 3.46.
- **Cloud & Automation:** Google API Client (`google-api-python-client`, `google-auth-oauthlib`, `google-auth-httplib2`).

---

## 🚀 Quickstart & Local Setup

### 1. Clone & Setup Environment
```bash
git clone <repo-url>
cd render-django-health-connect-web-app

# Create and activate virtual environment
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure Environment Variables
Copy `.env.example` to `.env` and fill in your credentials:
```env
SECRET_KEY=your-secure-secret-key
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1,.onrender.com

# Neon PostgreSQL Connection URL
DATABASE_URL=postgresql://user:password@host/neondb?sslmode=require

# Google OAuth & Drive Credentials
GOOGLE_CLIENT_ID=your-client-id.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=your-client-secret
```

### 3. Run Migrations & Collect Static
```bash
python manage.py migrate
python manage.py collectstatic --noinput
```

### 4. Start Development Server
```bash
python manage.py runserver
```
Navigate to `http://127.0.0.1:8000/`.

---

## 🧪 Running Automated Tests
```bash
python manage.py test apps.authentication.tests apps.ingestion.tests apps.dashboard.tests
```

---

## ☁️ Deployment to Render.com

This repository includes pre-configured `render.yaml` and `Procfile` ready for deployment:

1. Connect your repository to **Render.com**.
2. Click **New > Blueprint** and select this repository (or create a **Web Service**).
3. Set the following environment variables in Render Dashboard:
   - `DATABASE_URL`: Your Neon PostgreSQL connection string
   - `GOOGLE_CLIENT_ID`: Your Google OAuth Client ID
   - `GOOGLE_CLIENT_SECRET`: Your Google OAuth Client Secret
   - `SECRET_KEY`: A random secure key
   - `ALLOWED_HOSTS`: `.onrender.com,localhost,127.0.0.1`
   - `DEBUG`: `false`
4. Deploy! Render will run the build command (`pip install -r requirements.txt && python manage.py migrate && python manage.py collectstatic --noinput`) and launch Gunicorn.
