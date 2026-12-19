#!/usr/bin/env bash
set -euo pipefail

BIN_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVER_DIR="$(cd "$BIN_DIR/.." && pwd)"

HOST="${SERVER_HOST:-127.0.0.1}"
PORT="${SERVER_PORT:-8765}"
SERVER_SSL="${SERVER_SSL:-0}"
MAX_UPLOAD_MB="${SERVER_MAX_UPLOAD_MB:-2048}"
SESSION_TTL="${SERVER_SESSION_TTL:-43200}"
RATE_LIMIT_WINDOW="${SERVER_RATE_LIMIT_WINDOW:-300}"
RATE_LIMIT_ATTEMPTS="${SERVER_RATE_LIMIT_ATTEMPTS:-5}"
LOCKOUT_SECONDS="${SERVER_LOCKOUT_SECONDS:-900}"

if ! command -v bwrap >/dev/null 2>&1; then
  echo "Error: bubblewrap (bwrap) is not installed." >&2
  exit 1
fi

if [[ ! -x "$SERVER_DIR/.venv/bin/python" ]]; then
  echo "Error: Python virtualenv not found at $SERVER_DIR/.venv/bin/python" >&2
  exit 1
fi

if [[ ! -f "$SERVER_DIR/config/auth.json" ]]; then
  echo "Error: $SERVER_DIR/config/auth.json is missing. Run ./setup-password.sh first." >&2
  exit 1
fi

# Resolve host storage directory (env override -> settings.json -> default storage/)
HOST_STORAGE_DIR="${SERVER_STORAGE_DIR:-}"
if [[ -z "$HOST_STORAGE_DIR" && -f "$SERVER_DIR/config/settings.json" ]]; then
  HOST_STORAGE_DIR="$("$SERVER_DIR/.venv/bin/python" - "$SERVER_DIR/config/settings.json" <<'PY'
import json, sys
from pathlib import Path
try:
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    val = str(data.get("storage_dir", "")).strip()
    if val:
        print(str(Path(val).expanduser().resolve()))
except Exception:
    pass
PY
)"
fi
if [[ -z "$HOST_STORAGE_DIR" ]]; then
  HOST_STORAGE_DIR="$SERVER_DIR/storage"
fi

mkdir -p "$HOST_STORAGE_DIR" "$SERVER_DIR/logs" "$SERVER_DIR/run/tmp"
chmod 700 "$SERVER_DIR/config" "$SERVER_DIR/logs" "$SERVER_DIR/run" "$SERVER_DIR/run/tmp" "$HOST_STORAGE_DIR"

BWRAP_ARGS=(
  --unshare-all
  --share-net
  --die-with-parent
  --new-session
  --cap-drop ALL
  --ro-bind /usr /usr
  --symlink usr/bin /bin
  --symlink usr/lib /lib
  --symlink usr/bin /sbin
  --proc /proc
  --dev /dev
  --bind "$SERVER_DIR/run/tmp" /tmp
  --ro-bind "$SERVER_DIR/app" /srv/server/app
  --ro-bind "$SERVER_DIR/.venv" /srv/server/.venv
  --ro-bind "$SERVER_DIR/config" /srv/server/config
  --bind "$HOST_STORAGE_DIR" /srv/server/storage
  --bind "$SERVER_DIR/logs" /srv/server/logs
  --chdir /srv/server
  --clearenv
  --setenv PATH "/srv/server/.venv/bin:/usr/bin:/bin"
  --setenv HOME "/srv/server"
  --setenv TMPDIR "/tmp"
  --setenv PYTHONDONTWRITEBYTECODE "1"
  --setenv PYTHONUNBUFFERED "1"
  --setenv SERVER_HOST "$HOST"
  --setenv SERVER_PORT "$PORT"
  --setenv SERVER_STORAGE_DIR "/srv/server/storage"
  --setenv SERVER_CONFIG_DIR "/srv/server/config"
  --setenv SERVER_LOGS_DIR "/srv/server/logs"
  --setenv SERVER_MAX_UPLOAD_MB "$MAX_UPLOAD_MB"
  --setenv SERVER_SESSION_TTL "$SESSION_TTL"
  --setenv SERVER_RATE_LIMIT_WINDOW "$RATE_LIMIT_WINDOW"
  --setenv SERVER_RATE_LIMIT_ATTEMPTS "$RATE_LIMIT_ATTEMPTS"
  --setenv SERVER_LOCKOUT_SECONDS "$LOCKOUT_SECONDS"
)

if [[ -n "${SERVER_ALLOW_ACCESS_REQUESTS:-}" ]]; then
  BWRAP_ARGS+=(--setenv SERVER_ALLOW_ACCESS_REQUESTS "$SERVER_ALLOW_ACCESS_REQUESTS")
fi

if [[ -d /usr/lib64 ]]; then
  BWRAP_ARGS+=(--symlink usr/lib64 /lib64)
fi

if [[ -f /etc/ld.so.cache ]]; then
  BWRAP_ARGS+=(--ro-bind /etc/ld.so.cache /etc/ld.so.cache)
fi

UVICORN_ARGS=(
  /srv/server/.venv/bin/python -m uvicorn app.main:app
  --host "$HOST"
  --port "$PORT"
  --no-access-log
)

if [[ "$SERVER_SSL" == "1" ]]; then
  if [[ ! -f "$SERVER_DIR/config/wifi-cert.pem" || ! -f "$SERVER_DIR/config/wifi-key.pem" ]]; then
    echo "Error: SSL cert/key missing in $SERVER_DIR/config for Wi-Fi HTTPS mode." >&2
    exit 1
  fi
  UVICORN_ARGS+=(
    --ssl-certfile /srv/server/config/wifi-cert.pem
    --ssl-keyfile /srv/server/config/wifi-key.pem
  )
fi

exec nice -n 10 bwrap "${BWRAP_ARGS[@]}" "${UVICORN_ARGS[@]}"
