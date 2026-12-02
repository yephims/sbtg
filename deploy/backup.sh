#!/usr/bin/env bash
# Бэкап БД и фото. Запускать по cron от пользователя deploy.
set -euo pipefail

APP_DIR="${APP_DIR:-/srv/sbtg}"
BACKUP_DIR="${BACKUP_DIR:-/var/backups/sbtg}"
COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.prod.yml}"
KEEP_DAYS="${KEEP_DAYS:-14}"
PG_USER="${POSTGRES_USER:-tracker}"
PG_DB="${POSTGRES_DB:-tracker}"

STAMP="$(date +%F_%H%M)"
mkdir -p "$BACKUP_DIR"
cd "$APP_DIR"

echo "==> db dump"
docker compose -f "$COMPOSE_FILE" exec -T db pg_dump -U "$PG_USER" "$PG_DB" \
  | gzip > "$BACKUP_DIR/db_${STAMP}.sql.gz"

echo "==> media archive"
tar czf "$BACKUP_DIR/media_${STAMP}.tar.gz" -C "$APP_DIR" media

echo "==> retention ${KEEP_DAYS}d"
find "$BACKUP_DIR" -type f -mtime "+${KEEP_DAYS}" -delete

ls -lh "$BACKUP_DIR" | tail -5
