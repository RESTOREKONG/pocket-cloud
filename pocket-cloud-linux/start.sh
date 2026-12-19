#!/usr/bin/env bash
set -euo pipefail

SERVER_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
EXPLICIT_HOST="${SERVER_HOST:-}"
EXPLICIT_PORT="${SERVER_PORT:-}"
HOST="${SERVER_HOST:-127.0.0.1}"
PORT="${SERVER_PORT:-}"
LOCAL_ONLY=0
WIFI_MODE=0
SERVER_SSL=0
RUN_WIZARD=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --wizard)
      RUN_WIZARD=1
      shift
      ;;
    --local)
      LOCAL_ONLY=1
      shift
      ;;
    --wifi)
      WIFI_MODE=1
      LOCAL_ONLY=1
      shift
      ;;
    -h|--help)
      cat <<'EOF'
Usage: ./start.sh [--wizard] [--wifi | --local]

Starts PocketVault Linux inside its Bubblewrap + Python .venv sandbox.
Uses your saved settings (including optional Custom Domain + Tunnel Token),
or opens a free Cloudflare Quick Tunnel + QR code by default.

Options:
  --wizard   Run guided terminal setup (account, storage, optional custom domain)
  --wifi     Instant encrypted HTTPS on local Wi-Fi (works offline)
  --local    Start only on this computer (http://127.0.0.1:8765)
  -h, --help Show this help message
EOF
      exit 0
      ;;
    *)
      echo "Unknown option: $1 (try --help)" >&2
      exit 2
      ;;
  esac
done

RUN_DIR="$SERVER_DIR/run"
LOGS_DIR="$SERVER_DIR/logs"
CONFIG_DIR="$SERVER_DIR/config"
PYTHON_BIN="$SERVER_DIR/.venv/bin/python"
CLOUDFLARED_BIN="$SERVER_DIR/bin/cloudflared"

SERVER_PID_FILE="$RUN_DIR/server.pid"
SERVER_ADDR_FILE="$RUN_DIR/server.addr"
TUNNEL_PID_FILE="$RUN_DIR/tunnel.pid"
TUNNEL_URL_FILE="$RUN_DIR/tunnel.url"
WIFI_URL_FILE="$RUN_DIR/wifi.url"

mkdir -p "$CONFIG_DIR" "$LOGS_DIR" "$RUN_DIR" "$RUN_DIR/tmp" "$RUN_DIR/cf_home" "$SERVER_DIR/storage"
chmod 700 "$CONFIG_DIR" "$LOGS_DIR" "$RUN_DIR" "$RUN_DIR/tmp" "$RUN_DIR/cf_home" "$SERVER_DIR/storage"

if [[ "$RUN_WIZARD" -eq 1 ]]; then
  "$SERVER_DIR/users.sh" wizard
fi

# Read saved settings from config/settings.json
SETTINGS_OUT="$(PYTHONPATH="$SERVER_DIR" "$PYTHON_BIN" - "$CONFIG_DIR/settings.json" <<'PY'
import json, sys
from pathlib import Path
from app.config import load_host_settings
s = load_host_settings(Path(sys.argv[1]))
print(s.port)
print("1" if s.custom_domain_enabled else "0")
print(s.custom_domain_url)
print(s.cloudflare_tunnel_token)
print(s.storage_dir)
PY
)"
SAVED_PORT="$(echo "$SETTINGS_OUT" | sed -n '1p')"
CUSTOM_DOMAIN_ON="$(echo "$SETTINGS_OUT" | sed -n '2p')"
CUSTOM_DOMAIN_URL="$(echo "$SETTINGS_OUT" | sed -n '3p')"
TUNNEL_TOKEN="$(echo "$SETTINGS_OUT" | sed -n '4p')"
SAVED_STORAGE="$(echo "$SETTINGS_OUT" | sed -n '5p')"

PORT="${PORT:-${SAVED_PORT:-8765}}"
STORAGE_DIR="${SERVER_STORAGE_DIR:-${SAVED_STORAGE:-$SERVER_DIR/storage}}"
mkdir -p "$STORAGE_DIR"

pid_matches_proc() {
  local pid_file="$1" pattern="$2" arg_hint="${3:-}"
  [[ -f "$pid_file" ]] || return 1
  local pid
  pid="$(tr -d '[:space:]' < "$pid_file" 2>/dev/null || true)"
  [[ "$pid" =~ ^[0-9]+$ ]] || return 1
  kill -0 "$pid" 2>/dev/null || return 1
  local comm
  comm="$(ps -p "$pid" -o comm= 2>/dev/null | tr -d '[:space:]' || true)"
  [[ "$comm" =~ $pattern ]] && return 0
  if [[ -n "$arg_hint" ]]; then
    local args
    args="$(ps -p "$pid" -o args= 2>/dev/null || true)"
    [[ "$args" == *"$arg_hint"* ]] && return 0
  fi
  return 1
}

terminate_pid() {
  local pid="$1"
  [[ "$pid" =~ ^[0-9]+$ ]] || return 0
  kill -TERM "$pid" 2>/dev/null || true
  for _ in $(seq 1 10); do
    kill -0 "$pid" 2>/dev/null || return 0
    sleep 0.2
  done
  kill -KILL "$pid" 2>/dev/null || true
  sleep 0.1
}

detect_lan_ip() {
  if [[ -n "${SERVER_WIFI_IP:-}" ]]; then
    echo "$SERVER_WIFI_IP"
    return 0
  fi
  local ip=""
  ip="$(ip -4 route get 1.1.1.1 2>/dev/null | sed -n 's/.*src \([0-9.]*\).*/\1/p' | head -n 1 || true)"
  if [[ -z "$ip" ]]; then
    ip="$(ip -4 -o addr show scope global 2>/dev/null | awk '!/docker|br-|veth|virbr|tun|wg/ {split($4,a,"/"); print a[1]; exit}' || true)"
  fi
  echo "$ip"
}

check_health() {
  local probe_host="$HOST"
  [[ "$probe_host" == "0.0.0.0" ]] && probe_host="127.0.0.1"
  "$PYTHON_BIN" - "$probe_host" "$PORT" "$SERVER_SSL" <<'PY'
import ssl, sys, urllib.request
host, port, use_ssl = sys.argv[1], sys.argv[2], sys.argv[3] == "1"
scheme = "https" if use_ssl else "http"
ctx = ssl._create_unverified_context() if use_ssl else None
try:
    with urllib.request.urlopen(f"{scheme}://{host}:{port}/health", timeout=1.0, context=ctx) as resp:
        sys.exit(0 if resp.status == 200 else 1)
except Exception:
    sys.exit(1)
PY
}

check_port_free() {
  "$PYTHON_BIN" - "$HOST" "$PORT" <<'PY'
import socket, sys
s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
try:
    s.bind((sys.argv[1], int(sys.argv[2])))
except OSError:
    sys.exit(1)
finally:
    s.close()
sys.exit(0)
PY
}

spawn_daemon() {
  local pid_file="$1" log_file="$2"
  shift 2
  "$PYTHON_BIN" - "$pid_file" "$log_file" "$@" <<'PY'
import os, sys
pid_file, log_file, cmd = sys.argv[1], sys.argv[2], sys.argv[3:]
pid1 = os.fork()
if pid1 > 0:
    _, status = os.waitpid(pid1, 0)
    sys.exit(os.waitstatus_to_exitcode(status))
os.setsid()
pid2 = os.fork()
if pid2 > 0:
    fd = os.open(pid_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, f"{pid2}\n".encode("ascii"))
    finally:
        os.close(fd)
    os._exit(0)
devnull_fd = os.open(os.devnull, os.O_RDONLY)
log_fd = os.open(log_file, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
os.dup2(devnull_fd, 0)
os.dup2(log_fd, 1)
os.dup2(log_fd, 2)
if devnull_fd > 2: os.close(devnull_fd)
if log_fd > 2: os.close(log_fd)
os.execvp(cmd[0], cmd)
PY
}

# 1. Guided setup on first run
if [[ ! -f "$CONFIG_DIR/auth.json" ]]; then
  if [[ -t 0 ]]; then
    echo "First start detected: running guided terminal setup..."
    "$SERVER_DIR/users.sh" wizard
  else
    echo "Error: No credentials found at $CONFIG_DIR/auth.json. Run ./users.sh wizard or ./setup-password.sh first." >&2
    exit 1
  fi
fi

LAN_IP=""
WIFI_URL=""
if [[ "$WIFI_MODE" -eq 1 ]]; then
  LAN_IP="$(detect_lan_ip)"
  if [[ -z "$LAN_IP" ]]; then
    echo "Error: Could not detect Wi-Fi/LAN IP address." >&2
    exit 1
  fi
  [[ -z "$EXPLICIT_HOST" ]] && HOST="0.0.0.0"
  SERVER_SSL=1
  PYTHONPATH="$SERVER_DIR" "$PYTHON_BIN" - "$CONFIG_DIR" "$LAN_IP" <<'PY'
import sys
from pathlib import Path
from app.certs import ensure_wifi_cert
ensure_wifi_cert(Path(sys.argv[1]), sys.argv[2])
PY
  WIFI_URL="https://${LAN_IP}:${PORT}"
fi

# 2. Start or reuse sandboxed server
if pid_matches_proc "$SERVER_PID_FILE" '^(bwrap|python|uvicorn)' "$SERVER_DIR/"; then
  SERVER_PID="$(tr -d '[:space:]' < "$SERVER_PID_FILE")"
  if [[ "$WIFI_MODE" -eq 1 && ! -f "$WIFI_URL_FILE" ]]; then
    echo "Error: Server is already running in non-Wi-Fi mode. Run ./stop.sh first." >&2
    exit 1
  fi
  if [[ "$WIFI_MODE" -eq 0 && -f "$WIFI_URL_FILE" ]]; then
    echo "Error: Server is already running in Wi-Fi mode. Run ./stop.sh first." >&2
    exit 1
  fi
  echo "Sandboxed server is already running (PID $SERVER_PID on ${HOST}:${PORT})."
else
  rm -f "$SERVER_PID_FILE" "$SERVER_ADDR_FILE" "$WIFI_URL_FILE"
  if ! check_port_free; then
    echo "Error: Port $HOST:$PORT is already in use." >&2
    exit 1
  fi
  find "$RUN_DIR/tmp" -mindepth 1 -delete 2>/dev/null || true
  printf '\n=== Starting PocketVault server at %s ===\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" >> "$LOGS_DIR/server.log"
  chmod 600 "$LOGS_DIR/server.log"

  SERVER_HOST="$HOST" SERVER_PORT="$PORT" SERVER_SSL="$SERVER_SSL" SERVER_STORAGE_DIR="$STORAGE_DIR" \
    spawn_daemon "$SERVER_PID_FILE" "$LOGS_DIR/server.log" "$SERVER_DIR/bin/run-sandboxed.sh"
  SERVER_PID="$(tr -d '[:space:]' < "$SERVER_PID_FILE")"

  READY=0
  for _ in $(seq 1 40); do
    kill -0 "$SERVER_PID" 2>/dev/null || break
    if check_health; then
      READY=1
      break
    fi
    sleep 0.25
  done
  if [[ "$READY" -ne 1 ]]; then
    echo "Error: Sandboxed server failed to start. Recent logs:" >&2
    tail -n 25 "$LOGS_DIR/server.log" >&2 || true
    terminate_pid "$SERVER_PID"
    rm -f "$SERVER_PID_FILE" "$SERVER_ADDR_FILE" "$WIFI_URL_FILE"
    exit 1
  fi
  printf '%s:%s\n' "$HOST" "$PORT" > "$SERVER_ADDR_FILE"
  chmod 600 "$SERVER_ADDR_FILE"
  if [[ "$WIFI_MODE" -eq 1 ]]; then
    printf '%s\n' "$WIFI_URL" > "$WIFI_URL_FILE"
    chmod 600 "$WIFI_URL_FILE"
  fi
  echo "Sandboxed server started (PID $SERVER_PID, Bubblewrap + .venv)."
fi

if [[ "$WIFI_MODE" -eq 1 ]]; then
  WIFI_URL="$(cat "$WIFI_URL_FILE" 2>/dev/null || echo "$WIFI_URL")"
  echo
  echo "============================================================"
  echo "  PocketVault Wi-Fi Mode is LIVE (no internet needed)"
  echo "============================================================"
  echo "  Phone Wi-Fi URL : $WIFI_URL"
  echo "  Laptop URL      : https://127.0.0.1:${PORT}"
  echo "  Files Folder    : $STORAGE_DIR"
  echo "  Manage Users    : ./users.sh"
  echo "  Manage Devices  : ./devices.sh"
  echo "  Stop Server     : ./stop.sh"
  echo "============================================================"
  echo
  PYTHONPATH="$SERVER_DIR" "$PYTHON_BIN" -m app.qr "$WIFI_URL" || true
  exit 0
fi

if [[ "$LOCAL_ONLY" -eq 1 ]]; then
  echo
  echo "Local-only mode active: http://${HOST}:${PORT}"
  echo "Files folder: $STORAGE_DIR"
  exit 0
fi

# 3. Cloudflare Tunnel (Custom Domain Token OR Free Quick Tunnel)
if pid_matches_proc "$TUNNEL_PID_FILE" '^cloudflared' "$CLOUDFLARED_BIN"; then
  TUNNEL_PID="$(tr -d '[:space:]' < "$TUNNEL_PID_FILE")"
  TUNNEL_URL="$(cat "$TUNNEL_URL_FILE" 2>/dev/null || true)"
  echo "Cloudflare Tunnel is already running (PID $TUNNEL_PID)."
else
  rm -f "$TUNNEL_PID_FILE" "$TUNNEL_URL_FILE"
  if [[ ! -x "$CLOUDFLARED_BIN" ]]; then
    echo "Error: cloudflared missing at $CLOUDFLARED_BIN. Run ./install.sh or use ./start.sh --wifi" >&2
    exit 1
  fi

  : > "$LOGS_DIR/tunnel.log"
  chmod 600 "$LOGS_DIR/tunnel.log"

  if [[ "$CUSTOM_DOMAIN_ON" == "1" && -n "$TUNNEL_TOKEN" ]]; then
    echo "Starting Cloudflare Tunnel with your Custom Domain..."
    CF_ARGS=(tunnel --no-autoupdate run)
    [[ -n "${CLOUDFLARED_PROTOCOL:-}" ]] && CF_ARGS+=(--protocol "$CLOUDFLARED_PROTOCOL")
    HOME="$RUN_DIR/cf_home" XDG_CONFIG_HOME="$RUN_DIR/cf_home" TUNNEL_TOKEN="$TUNNEL_TOKEN" \
      spawn_daemon "$TUNNEL_PID_FILE" "$LOGS_DIR/tunnel.log" "$CLOUDFLARED_BIN" "${CF_ARGS[@]}"
    TUNNEL_PID="$(tr -d '[:space:]' < "$TUNNEL_PID_FILE")"
    sleep 2
    if ! kill -0 "$TUNNEL_PID" 2>/dev/null; then
      echo "Error: Custom domain tunnel exited. Check logs/tunnel.log and your Tunnel Token." >&2
      tail -n 20 "$LOGS_DIR/tunnel.log" >&2 || true
      exit 1
    fi
    TUNNEL_URL="$CUSTOM_DOMAIN_URL"
    [[ "$TUNNEL_URL" != http://* && "$TUNNEL_URL" != https://* ]] && TUNNEL_URL="https://${TUNNEL_URL}"
  else
    CF_ARGS=(tunnel --url "http://${HOST}:${PORT}" --no-autoupdate)
    [[ -n "${CLOUDFLARED_PROTOCOL:-}" ]] && CF_ARGS+=(--protocol "$CLOUDFLARED_PROTOCOL")
    echo "Opening Cloudflare Quick Tunnel for mobile internet access..."
    HOME="$RUN_DIR/cf_home" XDG_CONFIG_HOME="$RUN_DIR/cf_home" \
      spawn_daemon "$TUNNEL_PID_FILE" "$LOGS_DIR/tunnel.log" "$CLOUDFLARED_BIN" "${CF_ARGS[@]}"
    TUNNEL_PID="$(tr -d '[:space:]' < "$TUNNEL_PID_FILE")"

    TUNNEL_URL=""
    for _ in $(seq 1 50); do
      kill -0 "$TUNNEL_PID" 2>/dev/null || break
      TUNNEL_URL="$(grep -oE 'https://[a-zA-Z0-9-]+\.trycloudflare\.com' "$LOGS_DIR/tunnel.log" | grep -vE '^https://(api|login|www)\.trycloudflare\.com$' | head -n 1 || true)"
      if [[ -n "$TUNNEL_URL" ]]; then
        sleep 0.2
        kill -0 "$TUNNEL_PID" 2>/dev/null || TUNNEL_URL=""
        break
      fi
      sleep 0.5
    done
    if [[ -z "$TUNNEL_URL" ]]; then
      echo "Error: Could not establish Cloudflare Tunnel URL." >&2
      tail -n 20 "$LOGS_DIR/tunnel.log" >&2 || true
      terminate_pid "$TUNNEL_PID"
      rm -f "$TUNNEL_PID_FILE" "$TUNNEL_URL_FILE"
      exit 1
    fi
  fi

  printf '%s\n' "$TUNNEL_URL" > "$TUNNEL_URL_FILE"
  chmod 600 "$TUNNEL_URL_FILE"
fi

echo
echo "============================================================"
echo "  PocketVault Linux is LIVE"
echo "============================================================"
echo "  Phone / Internet URL : $TUNNEL_URL"
echo "  Local Laptop URL     : http://${HOST}:${PORT}"
echo "  Files Folder         : $STORAGE_DIR"
echo "  Manage Users/Requests: ./users.sh"
echo "  Manage Devices       : ./devices.sh"
echo "  Check Status         : ./status.sh"
echo "  Stop Server          : ./stop.sh"
echo "============================================================"
echo "  Notice: Initial Cloudflare Tunnel registration and DNS"
echo "  propagation may take 5-10 minutes before the public"
echo "  website becomes reachable."
echo "============================================================"
echo
PYTHONPATH="$SERVER_DIR" "$PYTHON_BIN" -m app.qr "$TUNNEL_URL" || true
