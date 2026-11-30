#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

DUMP=${1:?usage: ./restore.sh backups/duty-YYYYmmdd-HHMMSS.dump}
# shellcheck disable=SC1091
set -a; . ./.env; set +a

docker compose exec -T postgres pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists < "$DUMP"
echo "restored from $DUMP"
