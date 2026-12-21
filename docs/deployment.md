# Deployment, HTTPS, Migration & Backup Guide

> **Verification note**: Local Docker is not installed on the development workstation; Dockerfiles and `docker-compose.yml` are authored for cloud/VPS deployment and verified at deploy time. Managed Neon PostgreSQL migrations, seeding, backend `pytest`, React production builds, and GitHub Actions APK builds were executed and verified directly.

---

## 1. Backend Deployment (Render Blueprint or Railway + Neon PostgreSQL)

### Option A — Render (Recommended Free Tier via `render.yaml`)
1. Push the repository to GitHub (already on `origin/main`).
2. In the Render dashboard: **New -> Blueprint** -> select `Aakshat-01/employee-wellness-platform`.
3. Render reads [`render.yaml`](../render.yaml) (`rootDir: backend`) and prompts for the `sync: false` secrets:
   - `DATABASE_URL`: your Neon pooled PostgreSQL connection string (`postgresql://...?sslmode=require`).
   - `CORS_ORIGINS`: comma-separated HTTPS origins of both deployed React portals (e.g. `https://<employee-portal>.vercel.app,https://<super-admin-portal>.vercel.app`).
   - `SEED_DEMO_DATA`: set to `"true"` for initial demo/evaluation deployment so startup runs `alembic upgrade head && python -m app.seed`; set back to `"false"` for strict production.
4. Confirm live backend health and API docs:
   - `GET https://<render-service>.onrender.com/health` -> `{"status":"ok","version":"1.0.0"}`
   - Swagger UI: `https://<render-service>.onrender.com/docs`

### Option B — Railway
1. Create a Railway service from the GitHub repo with **Root Directory** = `backend` (or using `backend/Dockerfile`).
2. Set `DATABASE_URL`, `JWT_SECRET_KEY`, `CORS_ORIGINS`, `SEED_DEMO_DATA=false` (or `"true"` once for demo seeding).
3. Start command:
   ```sh
   alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT
   ```

---

## 2. Isolated Web Portals (Vercel or Netlify)

Deploy each portal as a **separate** frontend project so tenant and platform-admin boundaries remain physically isolated:

### Employee Portal (`employee-portal/`)
- **Root Directory**: `employee-portal`
- **Build Command**: `npm run build`
- **Output Directory**: `dist`
- **Environment Variable**: `VITE_API_BASE_URL=https://<your-backend-domain>`
- SPA routing fallback is configured in `employee-portal/vercel.json`.

### Super Admin Portal (`super-admin-portal/`)
- **Root Directory**: `super-admin-portal`
- **Build Command**: `npm run build`
- **Output Directory**: `dist`
- **Environment Variable**: `VITE_API_BASE_URL=https://<your-backend-domain>`
- SPA routing fallback is configured in `super-admin-portal/vercel.json`.

---

## 3. Android Release APK (GitHub Actions)

Once your backend has a public HTTPS URL:
1. Open GitHub -> **Actions** -> **Build Flutter Release APK** ([`.github/workflows/build-apk.yml`](../.github/workflows/build-apk.yml)).
2. Click **Run workflow** -> select branch `main` -> set **`api_base_url`** to `https://<your-backend-domain>` (no trailing `/api/v1`).
3. Download the `employee-wellness-release-apk` artifact (`app-release.apk`) and install on an Android 8.0+ (API 26+) device via `adb install -r app-release.apk`.

---

## 4. Docker Compose (Self-Hosted VPS with TLS)

```bash
cp backend/.env.example backend/.env   # populate DATABASE_URL and JWT_SECRET_KEY
PUBLIC_API_URL=https://api.example.com docker compose up -d --build
# With automatic Caddy HTTPS proxy:
APP_DOMAIN=api.example.com PUBLIC_API_URL=https://api.example.com docker compose --profile https up -d --build
```

---

## 5. Database Backups (`pg_dump`) & Recovery

- Schedule [`scripts/backup_db.sh`](../scripts/backup_db.sh) via cron (and keep Neon branch/point-in-time recovery enabled):
  ```cron
  0 2 * * * DATABASE_URL="postgresql://..." /opt/ewp/scripts/backup_db.sh /var/backups/ewp
  ```
- Restore a compressed backup into a clean PostgreSQL database:
  ```bash
  gunzip -c ewp_backup_YYYYMMDDTHHMMSSZ.sql.gz | psql "$DATABASE_URL"
  ```
