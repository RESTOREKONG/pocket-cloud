#!/usr/bin/env bash
set -euo pipefail

SERVER_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [[ ! -x "$SERVER_DIR/.venv/bin/python" ]]; then
  echo "Error: Python virtualenv not found. Run ./install.sh first." >&2
  exit 1
fi
cd "$SERVER_DIR"
export PYTHONPATH="$SERVER_DIR"
export SERVER_BASE_DIR="$SERVER_DIR"
export SERVER_CONFIG_DIR="${SERVER_CONFIG_DIR:-$SERVER_DIR/config}"
exec "$SERVER_DIR/.venv/bin/python" -m app.devices_cli "$@"
