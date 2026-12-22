# Automated Test & Build Verification Report

This report records **observed command outputs only** across the backend API, both React web portals, and the Flutter Android CI pipeline.

---

## 1. Backend API (`backend/`) — Neon PostgreSQL Migrations, Seed & `pytest`

### Migrations & Idempotent Seed (Executed against `DATABASE_URL`)
```text
INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO  [alembic.runtime.migration] Will assume transactional DDL.
Seed complete (LOCAL/DEMO credentials only — rotate in production): {'status': 'seeded', 'companies': ['apex-health', 'vertex-logistics']}
```

### Automated Integration Suite (`pytest -v` against `TEST_DATABASE_URL`)
```text
============================= test session starts =============================
platform win32 -- Python 3.12.10, pytest-9.2.0, pluggy-1.7.0 -- E:\Assignments\Employee-Wellness-Platform\backend\.venv\Scripts\python.exe
collecting ... collected 10 items

tests/test_attendance_leave.py::test_attendance_checkin_checkout_duplicate_and_missing PASSED [ 10%]
tests/test_attendance_leave.py::test_leave_apply_overlap_approval_self_block_and_cancel PASSED [ 20%]
tests/test_attendance_leave.py::test_permission_requests_and_hr_approval PASSED [ 30%]
tests/test_auth_rbac_tenancy.py::test_auth_login_refresh_rotation_reuse_and_logout PASSED [ 40%]
tests/test_auth_rbac_tenancy.py::test_super_admin_isolation_and_company_suspension PASSED [ 50%]
tests/test_auth_rbac_tenancy.py::test_strict_cross_tenant_isolation PASSED [ 60%]
tests/test_auth_rbac_tenancy.py::test_rbac_matrix_all_roles PASSED       [ 70%]
tests/test_wellness_awards.py::test_goal_precedence_dynamic_updates_and_data_sources PASSED [ 80%]
tests/test_wellness_awards.py::test_14_day_challenge_proofs_tiers_and_leaderboard PASSED [ 90%]
tests/test_wellness_awards.py::test_award_engine_idempotency_custom_tiers_and_isolation PASSED [100%]

================== 10 passed, 1 warning in 309.79s (0:05:09) ==================
```

### Health, Seeded Logins & OpenAPI Probe (FastAPI `TestClient` against Neon DB)
```text
health: 200 {'status': 'ok', 'version': '1.0.0'}
superadmin: 200 SUPER_ADMIN
apex_admin: 200 COMPANY_ADMIN
apex_emp1: 200 EMPLOYEE
openapi_paths: 49
```

---

## 2. Employee & Super Admin React Portals (`npm run build`)

```text
> employee-wellness-portal@1.0.0 build
> vite build
✓ 35 modules transformed.
dist/index.html                   0.42 kB │ gzip:  0.29 kB
dist/assets/index-DnUc8NhS.css    7.37 kB │ gzip:  2.18 kB
dist/assets/index-BFUuFA0d.js   204.54 kB │ gzip: 60.30 kB
✓ built in 1.09s

> super-admin-portal@1.0.0 build
> vite build
✓ 34 modules transformed.
dist/index.html                   0.43 kB │ gzip:  0.30 kB
dist/assets/index-DVDzK7uS.css    6.60 kB │ gzip:  1.98 kB
dist/assets/index-aHDPYupA.js   171.13 kB │ gzip: 53.42 kB
✓ built in 1.07s
```

---

## 3. Flutter Mobile App (`mobile/`) — GitHub Actions Run #7 (`workflow_dispatch`)

Run URL: <https://github.com/Aakshat-01/employee-wellness-platform/actions/runs/51039908879>

| Step | Status | Conclusion |
| :--- | :--- | :--- |
| Setup Java 17 & Flutter (stable) | completed | success |
| Ensure Android Gradle wrapper | completed | success |
| Install Flutter dependencies (`flutter pub get`) | completed | success |
| Analyze Dart code (`flutter analyze`) | completed | success |
| Run Flutter unit and widget tests (`flutter test`) | completed | success |
| Build release APK (`flutter build apk --release --dart-define=API_BASE_URL=...`) | completed | success |
| Upload artifact (`employee-wellness-release-apk`, `25,704,305` bytes) | completed | success |

---

## 4. Live Cloud Deployment & Endpoint Verification

- **Backend API (`/health`)**: <https://employee-wellness-api.onrender.com/health> → `200 {"status": "ok", "version": "1.0.0"}`
- **Swagger UI (`/docs`)**: <https://employee-wellness-api.onrender.com/docs> → `200`
- **Employee React Portal**: <https://employee-wellness-portal.vercel.app> → `200` (deployment & seeded login verified)
- **Super Admin React Portal**: <https://employee-wellness-super-admin.vercel.app> → `200` (deployment & isolated Super Admin login verified)
- **Docker Compose**: Deploy-time configuration reference (`docker-compose.yml`, no local Docker daemon required).
