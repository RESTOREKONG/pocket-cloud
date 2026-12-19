#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WIN_SRC="/home/hk/Desktop/PocketVault-Windows"
LIN_SRC="/home/hk/Desktop/PocketVault-Linux"

if [[ ! -d "$WIN_SRC/app" || ! -d "$LIN_SRC/app" ]]; then
  echo "Error: Expected $WIN_SRC and $LIN_SRC to exist." >&2
  exit 1
fi

rm -rf "${REPO_DIR:?}/pocket-cloud-windows" "${REPO_DIR:?}/pocket-cloud-linux"
mkdir -p "$REPO_DIR/pocket-cloud-windows" "$REPO_DIR/pocket-cloud-linux/bin"

# Sync Windows Edition (clean source only)
cp -a "$WIN_SRC/app" "$WIN_SRC/host" "$WIN_SRC/scripts" "$WIN_SRC/tests" "$REPO_DIR/pocket-cloud-windows/"
cp -a \
  "$WIN_SRC/AGENTS.md" \
  "$WIN_SRC/CHANGELOG.md" \
  "$WIN_SRC/CONTRIBUTING.md" \
  "$WIN_SRC/DISCLAIMER.md" \
  "$WIN_SRC/Install.bat" \
  "$WIN_SRC/README.md" \
  "$WIN_SRC/SECURITY.md" \
  "$WIN_SRC/Start-PocketVault.bat" \
  "$WIN_SRC/Start-PocketVault.vbs" \
  "$WIN_SRC/Update.bat" \
  "$WIN_SRC/VERSION" \
  "$WIN_SRC/.gitattributes" \
  "$WIN_SRC/.gitignore" \
  "$WIN_SRC/pyproject.toml" \
  "$WIN_SRC/requirements.txt" \
  "$REPO_DIR/pocket-cloud-windows/"

# Sync Linux Edition (clean source only)
cp -a "$LIN_SRC/app" "$LIN_SRC/host" "$LIN_SRC/scripts" "$LIN_SRC/tests" "$REPO_DIR/pocket-cloud-linux/"
cp -a "$LIN_SRC/bin/run-sandboxed.sh" "$REPO_DIR/pocket-cloud-linux/bin/run-sandboxed.sh"
cp -a \
  "$LIN_SRC/AGENTS.md" \
  "$LIN_SRC/CHANGELOG.md" \
  "$LIN_SRC/CONTRIBUTING.md" \
  "$LIN_SRC/DISCLAIMER.md" \
  "$LIN_SRC/PocketVault.desktop.template" \
  "$LIN_SRC/README.md" \
  "$LIN_SRC/SECURITY.md" \
  "$LIN_SRC/VERSION" \
  "$LIN_SRC/.gitattributes" \
  "$LIN_SRC/.gitignore" \
  "$LIN_SRC/devices.sh" \
  "$LIN_SRC/install.sh" \
  "$LIN_SRC/pyproject.toml" \
  "$LIN_SRC/requirements.txt" \
  "$LIN_SRC/setup-password.sh" \
  "$LIN_SRC/start-ui.sh" \
  "$LIN_SRC/start.sh" \
  "$LIN_SRC/status.sh" \
  "$LIN_SRC/stop.sh" \
  "$LIN_SRC/update.sh" \
  "$LIN_SRC/users.sh" \
  "$REPO_DIR/pocket-cloud-linux/"

find "$REPO_DIR/pocket-cloud-windows" "$REPO_DIR/pocket-cloud-linux" -name "__pycache__" -type d -exec rm -rf {} +
find "$REPO_DIR/pocket-cloud-windows" "$REPO_DIR/pocket-cloud-linux" -name ".pytest_cache" -type d -exec rm -rf {} +
chmod +x "$REPO_DIR/pocket-cloud-linux"/*.sh "$REPO_DIR/pocket-cloud-linux/bin/run-sandboxed.sh"

echo "Synced clean Windows & Linux editions into $REPO_DIR."
