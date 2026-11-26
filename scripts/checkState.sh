#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

echo "== Redis Group =="
docker compose exec -T redis redis-cli XINFO GROUPS events:incoming
docker compose exec -T redis redis-cli XINFO GROUPS events:retry

printf '\n== Redis Pending ==\n'
docker compose exec -T redis redis-cli XPENDING events:incoming converge-workers
docker compose exec -T redis redis-cli XPENDING events:retry converge-workers

printf '\n== Postgres Status Counts ==\n'
docker compose exec -T postgres psql -U converge_cp -d converge -c "SELECT status, COUNT(*) FROM events GROUP BY status ORDER BY status;"
