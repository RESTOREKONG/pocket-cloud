#!/usr/bin/env bash
set -euo pipefail

SERVER_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ ! -x "$SERVER_DIR/.venv/bin/python" ]] || ! "$SERVER_DIR/.venv/bin/python" -c "import fastapi, uvicorn" >/dev/null 2>&1; then
  echo "Installing Python dependencies via ./install.sh..."
  "$SERVER_DIR/install.sh"
fi

cd "$SERVER_DIR"
export PYTHONPATH="$SERVER_DIR"
exec "$SERVER_DIR/.venv/bin/python" -m host.launcher "$@"
