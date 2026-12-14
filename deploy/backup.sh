#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
backup_dir=".local/backups/$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$backup_dir"
compose=(docker compose --project-directory . --env-file .env.production -f deploy/compose.prod.yml)
"${compose[@]}" exec -T postgres pg_dump -U folia -d folia -Fc > "$backup_dir/postgres.dump"
test -s "$backup_dir/postgres.dump"
printf 'Database backup: %s/postgres.dump\nCopy this backup off the VM.\n' "$backup_dir"
