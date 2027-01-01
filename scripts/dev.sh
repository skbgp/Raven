#!/usr/bin/env bash
# Raven · start the console (API + built web UI) on http://127.0.0.1:8080
# Usage: ./scripts/dev.sh [--rebuild] [--skip-local-meko] [--port 8080]
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PORT=8080
REBUILD=0
SKIP_LOCAL=0
while [ $# -gt 0 ]; do
  case "$1" in
    --skip-local-meko) SKIP_LOCAL=1; shift ;;
    --rebuild) REBUILD=1; shift ;;
    --port) PORT="$2"; shift 2 ;;
    *) echo "Unknown option: $1" >&2; exit 2 ;;
  esac
done

if [ "$SKIP_LOCAL" = "0" ]; then
  "$ROOT/scripts/meko.sh" start
fi

if [ "$REBUILD" = "1" ] || [ ! -f "$ROOT/frontend/dist/index.html" ]; then
  echo "▸ building the web console…"
  (cd "$ROOT/frontend" && npm ci --no-fund --no-audit && npm run build >/dev/null)
fi

echo "▸ starting Raven console on http://127.0.0.1:${PORT}"
cd "$ROOT/backend"
exec python3 -m raven.cli serve --host 127.0.0.1 --port "$PORT"
