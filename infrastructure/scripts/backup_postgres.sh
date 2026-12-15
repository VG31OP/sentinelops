#!/usr/bin/env bash
set -euo pipefail

BACKUP_DIR="${1:-./backups}"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$BACKUP_DIR"

docker compose exec -T postgres pg_dump -U "${POSTGRES_USER:-sentinel}" "${POSTGRES_DB:-sentinelops}" \
  | gzip > "${BACKUP_DIR}/sentinelops_${TIMESTAMP}.sql.gz"

echo "Backup saved to ${BACKUP_DIR}/sentinelops_${TIMESTAMP}.sql.gz"
