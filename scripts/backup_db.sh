#!/usr/bin/env bash
set -euo pipefail

# Automated PostgreSQL backup using pg_dump against DATABASE_URL.
# Usage: DATABASE_URL="postgresql://..." ./scripts/backup_db.sh [output_dir]

if [[ -z "${DATABASE_URL:-}" ]]; then
  echo "ERROR: DATABASE_URL environment variable is required." >&2
  exit 1
fi

OUT_DIR="${1:-./backups}"
mkdir -p "${OUT_DIR}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT_FILE="${OUT_DIR}/ewp_backup_${STAMP}.sql.gz"

pg_dump "${DATABASE_URL}" --no-owner --no-acl --clean --if-exists | gzip > "${OUT_FILE}"
echo "Backup written to ${OUT_FILE}"

# Retain the newest 14 backups
ls -1t "${OUT_DIR}"/ewp_backup_*.sql.gz 2>/dev/null | tail -n +15 | xargs -r rm -f
