#!/usr/bin/env bash
# Обновление прод-окружения: подтянуть код, пересобрать образ, применить миграции, поднять сервисы.
set -euo pipefail

APP_DIR="${APP_DIR:-/srv/sbtg}"
COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.prod.yml}"

cd "$APP_DIR"

echo "==> git fetch"
git fetch origin
git reset --hard origin/main
git log --oneline -1

echo "==> build"
docker compose -f "$COMPOSE_FILE" build

echo "==> db up"
docker compose -f "$COMPOSE_FILE" up -d db

echo "==> migrations"
docker compose -f "$COMPOSE_FILE" run --rm web alembic upgrade head

echo "==> up"
docker compose -f "$COMPOSE_FILE" up -d

echo "==> cleanup"
docker image prune -f >/dev/null

echo "==> status"
docker compose -f "$COMPOSE_FILE" ps
