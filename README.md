# Employee Management & Wellness Platform

Multi-tenant Employee Management & Wellness Platform consisting of a Python **FastAPI** backend with **PostgreSQL**, two isolated **React + Vite** web portals (`employee-portal/` and `super-admin-portal/`), and a **Flutter** Android employee mobile app (`mobile/`).

---

## Live Deployment & Verification Links

> **Deployment Status**: All three web/API services are deployed live on HTTPS (Render + Neon PostgreSQL + Vercel), seeded demo logins are active, and the production-configured Android release APK has been built via GitHub Actions `workflow_dispatch` (**Run #7**). Note: Render free-tier instances sleep after inactivity (~15–30s cold start on first request).

| Component | Status | URL / Artifact |
| :--- | :--- | :--- |
| **Backend API (`/health`)** | Live (Render Free Tier + Neon) | <https://employee-wellness-api.onrender.com> |
| **Swagger / OpenAPI (`/docs`)** | Live | <https://employee-wellness-api.onrender.com/docs> |
| **Employee React Portal** | Live (Vercel) | <https://employee-wellness-portal.vercel.app> |
| **Super Admin React Portal** | Live (Vercel, Isolated) | <https://employee-wellness-super-admin.vercel.app> |
| **Android Release APK (`workflow_dispatch`)** | Built in CI Run #7 | [GitHub Actions Run #7](https://github.com/Aakshat-01/employee-wellness-platform/actions/runs/51039908879) (`employee-wellness-release-apk`, 25.7 MB) |
| **UI/UX Design Spec & Clickable Prototype** | Approved (`docs/design/`) | [docs/design/prototype/index.html](docs/design/prototype/index.html) & [docs/design/design-spec.md](docs/design/design-spec.md) |

---

## Architecture & Monorepo Layout

```text
Employee-Wellness-Platform/
├── backend/                 # Python FastAPI, SQLAlchemy 2.0, Alembic, PostgreSQL, pytest
│   ├── alembic/             # Database migrations (Phase B core + Phase C wellness/awards)
│   ├── app/
│   │   ├── models.py        # Multi-tenant schema + DB unique constraints (idempotent attendance/awards)
│   │   ├── security.py      # JWT access + rotating refresh tokens, bcrypt, strict company_id isolation
│   │   ├── seed.py          # Idempotent demo seed (2 companies, 14-day challenge, tiers & rules)
│   │   ├── services/        # Wellness score calculation & idempotent award engine
│   │   └── routers/         # auth, admin_platform (/platform/*), hr, attendance_leave, wellness, awards_reports
│   ├── Dockerfile
│   └── tests/               # Integration tests (auth, RBAC, tenant isolation, attendance/leave, wellness/awards)
├── employee-portal/         # React + Vite web portal (Employee, Manager, HR, Company Admin)
│   ├── Dockerfile
│   └── vercel.json
├── super-admin-portal/      # Isolated React + Vite portal (SUPER_ADMIN only -> /api/v1/platform/*)
│   ├── Dockerfile
│   └── vercel.json
├── mobile/                  # Flutter Android app (M-01..M-12) + Health Connect + local reminders
├── .github/workflows/       # GitHub Actions APK pipeline (build-apk.yml)
├── scripts/backup_db.sh     # Automated pg_dump backup script with 14-file rotation
├── docs/                    # Design package, deployment guide, test report, handover matrix
├── render.yaml              # Render free-tier Blueprint for backend
└── docker-compose.yml       # Reference Compose stack with Caddy HTTPS profile (deploy-time verified)
```

### Security & Architectural Boundaries
- **Strict Tenant Isolation**: `company_id` is derived exclusively from the verified JWT payload (`get_tenant_context` in `backend/app/security.py`), never from request query/body parameters.
- **Isolated Platform Plane**: `SUPER_ADMIN` has `company_id = NULL`, authenticates via `/api/v1/platform/*` and `super-admin-portal/`, and tenant roles are rejected at that boundary.
- **Idempotency at DB Layer**: One attendance record per employee per date, one external sync entry per `(employee_id, external_sync_id)`, and one automatic award grant per `(company_id, employee_id, rule_id, evaluation_period_key)`.
- **Dynamic Configuration**: Wellness goals (company/department/individual precedence), meal-reminder windows, challenge duration/tasks, and Silver/Gold/Diamond award rules are stored in PostgreSQL and served via API without mobile app updates.

---

## Development / Demo Test Logins

> **SECURITY WARNING**: These credentials are strictly for **local development and demo evaluation** (`python -m app.seed`). Rotate or remove all seeded accounts and disable `SEED_DEMO_DATA` before real production use.

| Portal / App | Role | Company | Email | Password |
| :--- | :--- | :--- | :--- | :--- |
| **Super Admin Portal** | `SUPER_ADMIN` | Platform | `superadmin@wellnessplatform.com` | `DemoSuper#2026` |
| **Employee Portal / Mobile** | `COMPANY_ADMIN` | Apex Health Corp | `admin@apexhealth.com` | `DemoPass#2026` |
| **Employee Portal / Mobile** | `HR` | Apex Health Corp | `hr@apexhealth.com` | `DemoPass#2026` |
| **Employee Portal / Mobile** | `MANAGER` | Apex Health Corp | `manager@apexhealth.com` | `DemoPass#2026` |
| **Employee Portal / Mobile** | `EMPLOYEE` | Apex Health Corp | `emp1@apexhealth.com` (`emp2`, `emp3`) | `DemoPass#2026` |
| **Employee Portal / Mobile** | `COMPANY_ADMIN` | Vertex Logistics Ltd | `admin@vertexlogistics.com` | `DemoPass#2026` |
| **Employee Portal / Mobile** | `HR` | Vertex Logistics Ltd | `hr@vertexlogistics.com` | `DemoPass#2026` |
| **Employee Portal / Mobile** | `MANAGER` | Vertex Logistics Ltd | `manager@vertexlogistics.com` | `DemoPass#2026` |
| **Employee Portal / Mobile** | `EMPLOYEE` | Vertex Logistics Ltd | `emp1@vertexlogistics.com` (`emp2`, `emp3`) | `DemoPass#2026` |

---

## Local Setup Steps

### 1. Backend (`backend/`)
```bash
cd backend
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Populate DATABASE_URL and TEST_DATABASE_URL (Neon or PostgreSQL) + JWT_SECRET_KEY in backend/.env
alembic upgrade head
python -m app.seed
pytest -v
uvicorn app.main:app --reload --port 8000
```
- Health endpoint: `http://localhost:8000/health`
- Swagger / OpenAPI docs: `http://localhost:8000/docs`

### 2. Employee React Portal (`employee-portal/`)
```bash
cd employee-portal
cp .env.example .env
npm install
npm run dev      # http://localhost:5173
npm run build    # Production bundle -> dist/
```

### 3. Super Admin React Portal (`super-admin-portal/`)
```bash
cd super-admin-portal
cp .env.example .env
npm install
npm run dev      # http://localhost:5174
npm run build    # Production bundle -> dist/
```

### 4. Mobile App APK Download & Build (`mobile/`)
Download the production-configured Android APK built against `https://employee-wellness-api.onrender.com`:
1. Open [GitHub Actions Run #7 (`workflow_dispatch`)](https://github.com/Aakshat-01/employee-wellness-platform/actions/runs/51039908879).
2. Download the **`employee-wellness-release-apk`** artifact (`app-release.apk`, 25,704,305 bytes) and install on Android 8.0+ (`adb install -r app-release.apk`).
3. To rebuild for a different backend URL, trigger **Actions -> Build Flutter Release APK -> Run workflow** with `api_base_url` set (no trailing `/api/v1`).

*(Optional local build if Flutter stable + Java 17 + Android SDK 36 are installed:)*
```bash
cd mobile
flutter pub get
flutter test
flutter build apk --release --dart-define=API_BASE_URL=https://employee-wellness-api.onrender.com
```

---

## Additional Documentation
- [docs/deployment.md](docs/deployment.md) — Render/Railway, Vercel/Netlify, Docker Compose + HTTPS, and `pg_dump` backups
- [docs/test-report.md](docs/test-report.md) — Observed backend, portal, and CI mobile verification results
- [docs/handover.md](docs/handover.md) — Brief §8 deliverables & §9 acceptance criteria mapping
