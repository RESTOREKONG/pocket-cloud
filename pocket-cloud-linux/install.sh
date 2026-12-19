#!/usr/bin/env bash
set -euo pipefail

SERVER_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SERVER_DIR"

echo "============================================================"
echo "  PocketVault Linux — Guided Installer (Terminal + UI)"
echo "============================================================"
echo "Everything stays inside: $SERVER_DIR"
echo

echo "[Step 1/4] Checking Python 3.10+ and Bubblewrap (bwrap)..."
PY_BIN=""
for cand in python3 python; do
  if command -v "$cand" >/dev/null 2>&1; then
    if "$cand" -c "import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)" >/dev/null 2>&1; then
      PY_BIN="$cand"
      break
    fi
  fi
done
if [[ -z "$PY_BIN" ]]; then
  echo "Error: Python 3.10 or newer is required." >&2
  exit 1
fi
echo "Found Python: $PY_BIN"

if command -v bwrap >/dev/null 2>&1; then
  echo "Found Bubblewrap: $(bwrap --version 2>/dev/null || echo ok)"
else
  echo "Warning: bubblewrap (bwrap) is not installed."
  echo "Install it via your package manager (e.g. 'sudo dnf install bubblewrap' or 'sudo apt install bubblewrap')."
fi

chmod +x "$SERVER_DIR"/*.sh "$SERVER_DIR/bin/run-sandboxed.sh" 2>/dev/null || true

echo
echo "[Step 2/4] Setting up Python virtual environment (.venv)..."
if [[ ! -x "$SERVER_DIR/.venv/bin/python" ]]; then
  "$PY_BIN" -m venv "$SERVER_DIR/.venv"
fi
"$SERVER_DIR/.venv/bin/pip" install --upgrade pip >/dev/null
"$SERVER_DIR/.venv/bin/pip" install -r "$SERVER_DIR/requirements.txt"

echo
echo "[Step 3/4] Cloudflare Tunnel tool (needed only for Internet Phone Link)..."
mkdir -p "$SERVER_DIR/bin"
if [[ -x "$SERVER_DIR/bin/cloudflared" ]]; then
  echo "bin/cloudflared is already installed."
else
  ARCH="$(uname -m)"
  CF_ASSET="cloudflared-linux-amd64"
  [[ "$ARCH" == "aarch64" || "$ARCH" == "arm64" ]] && CF_ASSET="cloudflared-linux-arm64"
  CF_URL="https://github.com/cloudflare/cloudflared/releases/latest/download/${CF_ASSET}"
  read -r -p "Download official cloudflared from $CF_URL? [y/N]: " ans
  if [[ "$ans" =~ ^[Yy]$ ]]; then
    curl -fsSL "$CF_URL" -o "$SERVER_DIR/bin/cloudflared"
    chmod +x "$SERVER_DIR/bin/cloudflared"
    echo "Downloaded bin/cloudflared."
  else
    echo "Skipped cloudflared download. You can still use --wifi or --local modes."
  fi
fi

echo
echo "[Step 4/4] Desktop Launcher (UI Edition)..."
read -r -p "Create a Desktop shortcut (PocketVault.desktop) for the GUI version? [y/N]: " d_ans
if [[ "$d_ans" =~ ^[Yy]$ && -d "$HOME/Desktop" ]]; then
  sed "s|__SERVER_DIR__|$SERVER_DIR|g" "$SERVER_DIR/PocketVault.desktop.template" > "$HOME/Desktop/PocketVault.desktop"
  chmod +x "$HOME/Desktop/PocketVault.desktop"
  echo "Created $HOME/Desktop/PocketVault.desktop"
fi

echo
echo "============================================================"
echo "  Install Complete!"
echo "============================================================"
echo "  Terminal Edition : ./start.sh       (or ./start.sh --wizard)"
echo "  Desktop UI       : ./start-ui.sh"
echo "  Manage Users     : ./users.sh"
echo "  Manage Devices   : ./devices.sh"
echo "============================================================"
