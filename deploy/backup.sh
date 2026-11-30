#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

STAMP=$(date +%Y%m%d-%H%M%S)
OUT_DIR="${BACKUP_DIR:-./backups}"
mkdir -p "$OUT_DIR"

# shellcheck disable=SC1091
set -a; . ./.env; set +a

docker compose exec -T postgres pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -F c \
  > "$OUT_DIR/duty-$STAMP.dump"

find "$OUT_DIR" -name 'duty-*.dump' -mtime +30 -delete
echo "backup written: $OUT_DIR/duty-$STAMP.dump"
