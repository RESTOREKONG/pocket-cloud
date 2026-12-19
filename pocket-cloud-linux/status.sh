#!/usr/bin/env bash
set -euo pipefail

SERVER_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SHOW_QR=0
[[ "${1:-}" == "--qr" ]] && SHOW_QR=1

RUN_DIR="$SERVER_DIR/run"
LOGS_DIR="$SERVER_DIR/logs"
CONFIG_DIR="$SERVER_DIR/config"
PYTHON_BIN="$SERVER_DIR/.venv/bin/python"

SERVER_PID_FILE="$RUN_DIR/server.pid"
SERVER_ADDR_FILE="$RUN_DIR/server.addr"
TUNNEL_PID_FILE="$RUN_DIR/tunnel.pid"
TUNNEL_URL_FILE="$RUN_DIR/tunnel.url"
WIFI_URL_FILE="$RUN_DIR/wifi.url"

ADDR_HOST=""
ADDR_PORT=""
if [[ -f "$SERVER_ADDR_FILE" ]]; then
  RUNNING_ADDR="$(tr -d '[:space:]' < "$SERVER_ADDR_FILE" 2>/dev/null || true)"
  if [[ "$RUNNING_ADDR" == *:* ]]; then
    ADDR_HOST="${RUNNING_ADDR%:*}"
    ADDR_PORT="${RUNNING_ADDR##*:}"
  fi
fi
HOST="${SERVER_HOST:-${ADDR_HOST:-127.0.0.1}}"
PORT="${SERVER_PORT:-${ADDR_PORT:-8765}}"

pid_matches_proc() {
  local pid_file="$1" pattern="$2" arg_hint="${3:-}"
  [[ -f "$pid_file" ]] || return 1
  local pid
  pid="$(tr -d '[:space:]' < "$pid_file" 2>/dev/null || true)"
  [[ "$pid" =~ ^[0-9]+$ ]] || return 1
  kill -0 "$pid" 2>/dev/null || return 1
  local comm args
  comm="$(ps -p "$pid" -o comm= 2>/dev/null | tr -d '[:space:]' || true)"
  [[ "$comm" =~ $pattern ]] && return 0
  if [[ -n "$arg_hint" ]]; then
    args="$(ps -p "$pid" -o args= 2>/dev/null || true)"
    [[ "$args" == *"$arg_hint"* ]] && return 0
  fi
  return 1
}

echo "=== PocketVault Linux Status ==="
if [[ -f "$CONFIG_DIR/auth.json" ]]; then
  PYTHONPATH="$SERVER_DIR" "$PYTHON_BIN" - "$CONFIG_DIR/auth.json" "$LOGS_DIR/access_requests.json" <<'PY'
import sys
from pathlib import Path
from app.setup_auth import list_users
from app.security import AccessRequestStore
users = list_users(Path(sys.argv[1]))
reqs = AccessRequestStore(Path(sys.argv[2])).list_public()
print(f"Users       : {len(users)} ({', '.join(u['username'] for u in users)})")
print(f"Requests    : {len(reqs)} pending")
PY
else
  echo "Credentials : NOT CONFIGURED (run ./users.sh wizard or ./start-ui.sh)"
fi

if pid_matches_proc "$SERVER_PID_FILE" '^(bwrap|python|uvicorn)' "$SERVER_DIR/"; then
  SPID="$(tr -d '[:space:]' < "$SERVER_PID_FILE")"
  WIFI_URL="$(cat "$WIFI_URL_FILE" 2>/dev/null || true)"
  USE_SSL=0; [[ -n "$WIFI_URL" ]] && USE_SSL=1
  PROBE_HOST="$HOST"; [[ "$PROBE_HOST" == "0.0.0.0" ]] && PROBE_HOST="127.0.0.1"
  SCHEME="http"; [[ "$USE_SSL" -eq 1 ]] && SCHEME="https"
  HEALTH="$("$PYTHON_BIN" - "$PROBE_HOST" "$PORT" "$USE_SSL" <<'PY'
import ssl, sys, urllib.request
scheme = "https" if sys.argv[3] == "1" else "http"
ctx = ssl._create_unverified_context() if sys.argv[3] == "1" else None
try:
    with urllib.request.urlopen(f"{scheme}://{sys.argv[1]}:{sys.argv[2]}/health", timeout=1.5, context=ctx) as resp:
        print("healthy" if resp.status == 200 else f"http_{resp.status}")
except Exception:
    print("unreachable")
PY
)"
  echo "Server      : RUNNING (PID $SPID, ${SCHEME}://${PROBE_HOST}:${PORT}, health=${HEALTH})"
  [[ -n "$WIFI_URL" ]] && echo "Wi-Fi URL   : $WIFI_URL"
else
  echo "Server      : STOPPED"
fi

TUNNEL_URL=""
if pid_matches_proc "$TUNNEL_PID_FILE" '^cloudflared' "$SERVER_DIR/bin/cloudflared"; then
  TPID="$(tr -d '[:space:]' < "$TUNNEL_PID_FILE")"
  TUNNEL_URL="$(cat "$TUNNEL_URL_FILE" 2>/dev/null || true)"
  echo "Tunnel      : RUNNING (PID $TPID)"
  [[ -n "$TUNNEL_URL" ]] && echo "Phone URL   : $TUNNEL_URL"
else
  echo "Tunnel      : STOPPED"
fi

if [[ -f "$LOGS_DIR/audit.log" ]]; then
  echo
  echo "Recent audit events:"
  tail -n 5 "$LOGS_DIR/audit.log"
fi

QR_TARGET="${TUNNEL_URL:-${WIFI_URL:-}}"
if [[ "$SHOW_QR" -eq 1 && -n "$QR_TARGET" ]]; then
  echo
  echo "QR code for $QR_TARGET:"
  PYTHONPATH="$SERVER_DIR" "$PYTHON_BIN" -m app.qr "$QR_TARGET" || true
fi
