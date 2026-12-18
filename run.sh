#!/usr/bin/env bash
# Starts WDB locally: the API on :8000 and the web app on http://localhost:3000. Ctrl+C stops both.
set -euo pipefail
cd "$(dirname "$0")"

for f in .env read-ui/.env.local; do
  [ -f "$f" ] || { echo "Missing $f: copy $f.example and fill it in (see RUNNING.md)."; exit 1; }
done

# npm writes node_modules/.package-lock.json on install; install again only when the lock is newer
[ read-ui/node_modules/.package-lock.json -nt read-ui/package-lock.json ] || (cd read-ui && npm install)

trap 'kill 0' EXIT
uv run --env-file .env uvicorn wdb_api.app:app --port 8000 &
(cd read-ui && npm run dev) &

until curl -sf -o /dev/null http://127.0.0.1:8000/health; do sleep 1; done
echo "API: $(curl -s http://127.0.0.1:8000/health)"
until curl -s -o /dev/null http://localhost:3000; do sleep 1; done
open http://localhost:3000 2>/dev/null || echo "Open http://localhost:3000"
wait
