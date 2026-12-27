#!/usr/bin/env bash
# Raven · start the console (API + built web UI) on http://127.0.0.1:8080
# Usage: ./scripts/dev.sh [--rebuild] [--port 8080]
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PORT=8080
REBUILD=0
while [ $# -gt 0 ]; do
  case "$1" in
    --rebuild) REBUILD=1; shift ;;
    --port) PORT="$2"; shift 2 ;;
    *) shift ;;
  esac
done

"$ROOT/scripts/meko.sh" start

if [ "$REBUILD" = "1" ] || [ ! -f "$ROOT/frontend/dist/index.html" ]; then
  echo "▸ building the web console…"
  (cd "$ROOT/frontend" && npm install --no-fund --no-audit --silent && npx vite build >/dev/null)
fi

echo "▸ starting Raven console on http://127.0.0.1:${PORT}"
cd "$ROOT/backend"
exec python3 -m raven.cli serve --host 127.0.0.1 --port "$PORT"
