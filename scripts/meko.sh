#!/usr/bin/env bash
# Raven · project-local Meko engine helper
#
#   ./scripts/meko.sh start    download (first run), configure and start Meko on 127.0.0.1:7777
#   ./scripts/meko.sh stop     stop it
#   ./scripts/meko.sh status   health + datapacks
#
# Everything stays inside the repo: the release goes to .tools/meko, the data folder to
# .meko-data (with [secrets] store = "file" so no macOS Keychain is touched).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MEKO_VERSION="${MEKO_VERSION:-1.20261215.0}"
MEKO_BIN="$ROOT/.tools/meko/bin/meko"
DATA_DIR="${MEKO_DATA_DIR:-$ROOT/.meko-data}"
PORT="${MEKO_PORT:-7777}"
URL="http://127.0.0.1:${PORT}"

ensure_bin() {
  if [ -x "$MEKO_BIN" ]; then return; fi
  echo "↓ downloading Meko ${MEKO_VERSION} (open-source, Apache-2.0)…"
  mkdir -p "$ROOT/.tools"
  (
    cd "$ROOT/.tools"
    ASSET="meko-${MEKO_VERSION}-darwin-arm64.tar.gz"
    curl -fsSL -o "$ASSET" "https://github.com/yugabyte/meko/releases/download/meko-v${MEKO_VERSION}/${ASSET}"
    rm -rf meko && mkdir meko && tar -xzf "$ASSET" -C meko --strip-components=1
  )
}

ensure_config() {
  mkdir -p "$DATA_DIR/logs"
  if [ ! -f "$DATA_DIR/config.toml" ]; then
    cat > "$DATA_DIR/config.toml" <<'EOF'
# Raven's local Meko data folder (project-local, file secrets, no call-home)
[secrets]
store = "file"

[call_home]
enabled = false
EOF
  fi
}

is_up() { curl -fsS -m 2 "$URL/healthz" >/dev/null 2>&1; }

case "${1:-start}" in
  start)
    ensure_bin
    ensure_config
    if is_up; then
      echo "✓ Meko already running at $URL"
    else
      nohup "$MEKO_BIN" serve --data-dir "$DATA_DIR" --port "$PORT" --log-level info \
        >> "$DATA_DIR/logs/serve.log" 2>&1 &
      echo $! > "$DATA_DIR/run/serve.pid" 2>/dev/null || true
      for _ in $(seq 1 60); do
        if is_up; then break; fi
        sleep 0.5
      done
      if is_up; then
        echo "✓ Meko started at $URL  (data: $DATA_DIR)"
      else
        echo "✗ Meko did not answer on $URL — see $DATA_DIR/logs/serve.log" >&2
        exit 1
      fi
    fi
    curl -fsS -m 3 "$URL/healthz" >/dev/null 2>&1 && echo "  health: $(curl -fsS -m 3 "$URL/healthz")"
    ;;
  stop)
    if [ -f "$DATA_DIR/run/serve.pid" ]; then kill "$(cat "$DATA_DIR/run/serve.pid")" 2>/dev/null || true; rm -f "$DATA_DIR/run/serve.pid"; fi
    pkill -f "meko serve --data-dir $DATA_DIR" 2>/dev/null || true
    echo "✓ Meko stopped"
    ;;
  status)
    if is_up; then
      echo "✓ Meko running at $URL"
      echo "  $(curl -fsS -m 3 "$URL/healthz")"
      if [ -f "$DATA_DIR/client.token" ]; then
        echo "  token: $(head -c 8 "$DATA_DIR/client.token")…  (full token in $DATA_DIR/client.token)"
      fi
    else
      echo "✗ Meko not running (start with ./scripts/meko.sh start)"
      exit 1
    fi
    ;;
  *)
    echo "usage: $0 {start|stop|status}" >&2
    exit 2
    ;;
esac
