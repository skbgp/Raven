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
MEKO_PIN="1.20261215.0"
MEKO_BIN="$ROOT/.tools/meko/bin/meko"
DATA_DIR="${MEKO_DATA_DIR:-$ROOT/.meko-data}"
PORT="${MEKO_PORT:-7777}"
URL="http://127.0.0.1:${PORT}"

ensure_bin() {
  if [ -x "$MEKO_BIN" ]; then return; fi
  if [ "$(uname -s):$(uname -m)" != "Darwin:arm64" ]; then
    echo "This installer targets Apple Silicon. Use Meko Cloud or open the saved replay." >&2
    exit 1
  fi
  mkdir -p "$ROOT/.tools"
  if [ -n "${MEKO_ARCHIVE:-}" ]; then
    MEKO_ARCHIVE="$(cd "$(dirname "$MEKO_ARCHIVE")" && pwd)/$(basename "$MEKO_ARCHIVE")"
    if [ ! -f "$MEKO_ARCHIVE" ]; then
      echo "MEKO_ARCHIVE does not point to an existing file." >&2
      exit 1
    fi
  fi
  (
    cd "$ROOT/.tools"
    ASSET="meko-${MEKO_VERSION}-darwin-arm64.tar.gz"
    ARCHIVE="${MEKO_ARCHIVE:-$ROOT/.tools/$ASSET}"
    if [ "$MEKO_VERSION" = "$MEKO_PIN" ]; then
      expected="dc5f282879e5ecf0d375a3078758e1d242d9b2dfcbd9f1b9d4d79b498401ba6b"
      release="https://github.com/skbgp/Raven/releases/download/meko-runtime-$MEKO_PIN"
    else
      expected="${MEKO_SHA256:-}"
      release="https://github.com/yugabyte/meko/releases/download/meko-v$MEKO_VERSION"
      if ! [[ "$expected" =~ ^[a-f0-9]{64}$ ]]; then
        echo "For a custom MEKO_VERSION, supply its verified MEKO_SHA256." >&2
        exit 1
      fi
    fi

    # A failed download or extraction must never count as an installed engine.
    stage="$(mktemp -d "$ROOT/.tools/engine.XXXXXX")"
    trap 'rm -rf "$stage"' EXIT
    if [ ! -f "$ARCHIVE" ]; then
      echo "Downloading Meko $MEKO_VERSION for Apple Silicon"
      if ! curl -fsSL --retry 2 --connect-timeout 15 --max-time 600 \
          --proto '=https' --proto-redir '=https' -o "$stage/$ASSET" "$release/$ASSET"; then
        echo "Download failed. See $release/$ASSET or set MEKO_ARCHIVE to a verified local tarball." >&2
        exit 1
      fi
      ARCHIVE="$stage/$ASSET"
    fi
    actual="$(shasum -a 256 "$ARCHIVE" | cut -d ' ' -f 1)"
    if [ "$actual" != "$expected" ]; then
      echo "Meko archive checksum mismatch. Check $ARCHIVE before retrying." >&2
      exit 1
    fi
    mkdir "$stage/engine"
    tar -xzf "$ARCHIVE" -C "$stage/engine" --strip-components=1
    if [ ! -x "$stage/engine/bin/meko" ] || [ "$(cat "$stage/engine/VERSION")" != "$MEKO_VERSION" ]; then
      echo "Unexpected Meko archive layout or version." >&2
      exit 1
    fi
    if [ -e meko ]; then
      echo "Incomplete installation in $ROOT/.tools/meko. Move it aside and retry." >&2
      exit 1
    fi
    mv "$stage/engine" meko
    if [ "$ARCHIVE" = "$stage/$ASSET" ]; then mv "$ARCHIVE" "$ASSET"; fi
  )
}

ensure_config() {
  mkdir -p "$DATA_DIR/logs" "$DATA_DIR/run"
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
        echo "  Local client token is available."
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
