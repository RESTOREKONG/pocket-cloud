#!/usr/bin/env bash
set -euo pipefail

SERVER_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SERVER_DIR"

if [[ ! -x "$SERVER_DIR/.venv/bin/python" ]]; then
  echo "Run ./install.sh first." >&2
  exit 1
fi
exec "$SERVER_DIR/.venv/bin/python" "$SERVER_DIR/scripts/update_app.py" "$@"
