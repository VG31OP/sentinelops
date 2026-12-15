#!/usr/bin/env bash
set -euo pipefail

BACKUP_FILE="${1:?Usage: restore_postgres.sh <backup.sql.gz>}"

gunzip -c "$BACKUP_FILE" | docker compose exec -T postgres psql -U "${POSTGRES_USER:-sentinel}" "${POSTGRES_DB:-sentinelops}"
echo "Restored database from ${BACKUP_FILE}"
