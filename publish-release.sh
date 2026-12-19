#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$REPO_DIR"

NEW_VER="${1:-}"
if [[ ! "$NEW_VER" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  echo "Usage: ./publish-release.sh <version>  (example: ./publish-release.sh 3.2.1)" >&2
  exit 1
fi

if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  echo "Error: Initialize and push the git repository first." >&2
  exit 1
fi

printf '%s\n' "$NEW_VER" > "$REPO_DIR/VERSION"
printf '%s\n' "$NEW_VER" > "$REPO_DIR/pocket-cloud-windows/VERSION"
printf '%s\n' "$NEW_VER" > "$REPO_DIR/pocket-cloud-linux/VERSION"

if [[ -x "/home/hk/Desktop/PocketVault-Windows-Test/.venv/bin/pytest" ]]; then
  (cd "$REPO_DIR/pocket-cloud-windows" && /home/hk/Desktop/PocketVault-Windows-Test/.venv/bin/pytest -q)
fi
if [[ -x "/home/hk/Desktop/PocketVault-Linux/.venv/bin/pytest" ]]; then
  (cd "$REPO_DIR/pocket-cloud-linux" && /home/hk/Desktop/PocketVault-Linux/.venv/bin/pytest -q)
fi

git config user.name "pocket-cloud"
git config user.email "shoothk01@gmail.com"
git add -A
if ! git diff --cached --quiet; then
  git commit -m "Release v${NEW_VER}"
fi

git tag -a "v${NEW_VER}" -m "pocket-cloud v${NEW_VER}"
git push -4 origin main --tags
echo "Pushed v${NEW_VER}! GitHub Actions is now building Windows & Linux release downloads."
