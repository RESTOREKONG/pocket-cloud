#!/usr/bin/env bash
set -euo pipefail

REPO="RESTOREKONG/pocket-cloud"
INSTALL_DIR="${POCKET_CLOUD_DIR:-$HOME/pocket-cloud}"

echo "============================================================"
echo "  pocket-cloud Linux — One-Line Installer"
echo "============================================================"
echo "Install folder: $INSTALL_DIR"
echo

for tool in curl tar python3; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    echo "Error: '$tool' is required but not installed." >&2
    exit 1
  fi
done

if ! python3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)" >/dev/null 2>&1; then
  echo "Error: Python 3.10 or newer is required." >&2
  exit 1
fi

if ! python3 -m venv --help >/dev/null 2>&1; then
  echo "Error: Python 'venv' module is missing." >&2
  echo "Install it first, e.g.:" >&2
  echo "  Ubuntu / Debian: sudo apt update && sudo apt install -y python3-venv python3-tk bubblewrap" >&2
  echo "  Fedora:          sudo dnf install -y python3-tkinter bubblewrap" >&2
  exit 1
fi

if ! command -v bwrap >/dev/null 2>&1; then
  echo "Note: 'bubblewrap' (bwrap) is not installed yet (recommended for OS sandbox)."
  echo "  Fedora:          sudo dnf install -y bubblewrap python3-tkinter"
  echo "  Ubuntu / Debian: sudo apt install -y bubblewrap python3-venv python3-tk"
  echo
fi

fetch_url() {
  local url="$1"
  local out="$2"
  if [[ "$out" == "-" ]]; then
    curl -fsSL "$url" 2>/dev/null || curl -4fsSL "$url"
  else
    curl -fsSL "$url" -o "$out" 2>/dev/null || curl -4fsSL "$url" -o "$out"
  fi
}

TMP_DIR="$(mktemp -d)"
cleanup() {
  rm -rf "$TMP_DIR"
}
trap cleanup EXIT

echo "[1/3] Finding latest pocket-cloud Linux release..."
ASSET_URL=""
if API_JSON="$(fetch_url "https://api.github.com/repos/${REPO}/releases/latest" - 2>/dev/null || true)"; then
  if [[ -n "$API_JSON" ]]; then
    ASSET_URL="$(printf '%s' "$API_JSON" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(next((a["browser_download_url"] for a in d.get("assets",[]) if a.get("name","").startswith("pocket-cloud-linux-") and a.get("name","").endswith(".tar.gz")), ""))' 2>/dev/null || true)"
  fi
fi

ARCHIVE_FILE="$TMP_DIR/pocket-cloud-linux.tar.gz"
if [[ -n "$ASSET_URL" ]]; then
  echo "Downloading release package: $ASSET_URL"
  fetch_url "$ASSET_URL" "$ARCHIVE_FILE"
else
  echo "Downloading latest main branch archive from GitHub..."
  fetch_url "https://github.com/${REPO}/archive/refs/heads/main.tar.gz" "$ARCHIVE_FILE"
fi

echo "[2/3] Extracting files to $INSTALL_DIR..."
mkdir -p "$TMP_DIR/extract"
tar -xzf "$ARCHIVE_FILE" -C "$TMP_DIR/extract"

SRC_ROOT=""
if [[ -f "$TMP_DIR/extract/install.sh" ]]; then
  SRC_ROOT="$TMP_DIR/extract"
else
  SRC_ROOT="$(find "$TMP_DIR/extract" -maxdepth 3 -name "install.sh" -exec dirname {} \; | head -n 1)"
fi

if [[ -z "$SRC_ROOT" || ! -f "$SRC_ROOT/install.sh" ]]; then
  echo "Error: Downloaded archive did not contain pocket-cloud Linux files." >&2
  exit 1
fi

mkdir -p "$INSTALL_DIR/bin" "$INSTALL_DIR/config" "$INSTALL_DIR/logs" "$INSTALL_DIR/run" "$INSTALL_DIR/storage"

for item in "$SRC_ROOT"/* "$SRC_ROOT"/.[!.]*; do
  [[ -e "$item" ]] || continue
  base="$(basename "$item")"
  case "$base" in
    config|storage|logs|run|.venv|.git)
      continue
      ;;
    bin)
      mkdir -p "$INSTALL_DIR/bin"
      if [[ -f "$item/run-sandboxed.sh" ]]; then
        cp -a "$item/run-sandboxed.sh" "$INSTALL_DIR/bin/run-sandboxed.sh"
      fi
      ;;
    *)
      rm -rf "${INSTALL_DIR:?}/${base}"
      cp -a "$item" "$INSTALL_DIR/${base}"
      ;;
  esac
done

chmod +x "$INSTALL_DIR"/*.sh "$INSTALL_DIR/bin/run-sandboxed.sh" 2>/dev/null || true

echo "[3/3] Running guided setup (preserving any existing config/storage)..."
if [[ "${POCKET_CLOUD_SKIP_SETUP:-0}" == "1" ]]; then
  echo "Skipped install.sh (POCKET_CLOUD_SKIP_SETUP=1)."
elif [[ -r /dev/tty && -w /dev/tty ]]; then
  "$INSTALL_DIR/install.sh" < /dev/tty
else
  printf 'n\nn\n' | "$INSTALL_DIR/install.sh"
fi

echo
echo "============================================================"
echo "  pocket-cloud is ready in: $INSTALL_DIR"
echo "============================================================"
echo "  Desktop UI : cd \"$INSTALL_DIR\" && ./start-ui.sh"
echo "  Terminal   : cd \"$INSTALL_DIR\" && ./start.sh"
echo "============================================================"
