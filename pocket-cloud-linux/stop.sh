#!/usr/bin/env bash
set -euo pipefail

SERVER_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  echo "Usage: ./stop.sh"
  exit 0
fi

RUN_DIR="$SERVER_DIR/run"
SERVER_PID_FILE="$RUN_DIR/server.pid"
SERVER_ADDR_FILE="$RUN_DIR/server.addr"
TUNNEL_PID_FILE="$RUN_DIR/tunnel.pid"
TUNNEL_URL_FILE="$RUN_DIR/tunnel.url"
WIFI_URL_FILE="$RUN_DIR/wifi.url"

stop_pid_file() {
  local label="$1" pid_file="$2" pattern="$3" arg_hint="${4:-}"
  [[ -f "$pid_file" ]] || return 1
  local pid
  pid="$(tr -d '[:space:]' < "$pid_file" 2>/dev/null || true)"
  [[ "$pid" =~ ^[0-9]+$ ]] || { rm -f "$pid_file"; return 1; }
  kill -0 "$pid" 2>/dev/null || { rm -f "$pid_file"; return 1; }

  local comm args matched=0
  comm="$(ps -p "$pid" -o comm= 2>/dev/null | tr -d '[:space:]' || true)"
  args="$(ps -p "$pid" -o args= 2>/dev/null || true)"
  [[ "$comm" =~ $pattern ]] && matched=1
  [[ -n "$arg_hint" && "$args" == *"$arg_hint"* ]] && matched=1
  if [[ "$matched" -ne 1 ]]; then
    rm -f "$pid_file"
    return 1
  fi

  kill -TERM "$pid" 2>/dev/null || true
  for _ in $(seq 1 25); do
    if ! kill -0 "$pid" 2>/dev/null; then
      rm -f "$pid_file"
      echo "Stopped $label (PID $pid)."
      return 0
    fi
    sleep 0.2
  done
  kill -KILL "$pid" 2>/dev/null || true
  rm -f "$pid_file"
  echo "Force-stopped $label (PID $pid)."
  return 0
}

STOPPED_ANY=0
if stop_pid_file "Cloudflare Tunnel" "$TUNNEL_PID_FILE" '^cloudflared' "$SERVER_DIR/bin/cloudflared"; then
  STOPPED_ANY=1
fi
rm -f "$TUNNEL_URL_FILE"

if stop_pid_file "PocketVault sandboxed server" "$SERVER_PID_FILE" '^(bwrap|python|uvicorn)' "$SERVER_DIR/"; then
  STOPPED_ANY=1
fi
rm -f "$SERVER_ADDR_FILE" "$WIFI_URL_FILE"
[[ -d "$RUN_DIR/tmp" ]] && find "$RUN_DIR/tmp" -mindepth 1 -delete 2>/dev/null || true

if [[ "$STOPPED_ANY" -eq 0 ]]; then
  echo "PocketVault is already stopped."
else
  echo "All PocketVault services are stopped."
fi
