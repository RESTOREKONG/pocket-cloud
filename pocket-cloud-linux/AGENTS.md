# AGENTS.md — Architecture & Maintenance Guide

## Overview
PocketVault Linux provides both a **Terminal Edition** (`start.sh`, `users.sh`, `devices.sh`, `status.sh`, `stop.sh`) and a **Desktop UI Edition** (`start-ui.sh` -> `host/gui.py`), both sharing the same FastAPI server (`app/`) running inside Bubblewrap (`bin/run-sandboxed.sh`).

## Critical Security Invariants
1. Keep `bin/run-sandboxed.sh` `--clearenv`, `--unshare-all`, and read-only mounts for `app/`, `.venv/`, and `config/`. Never bind `/home` into `bwrap`.
2. Keep `logs/access_requests.json` inside `logs/` (writable inside `bwrap`), never inside read-only `config/`. Only host tools outside `bwrap` write to `config/auth.json`.
3. Never bind `uvicorn` to `0.0.0.0` except explicit Wi-Fi HTTPS mode.
4. Never add HTML/SVG/JS/XML to `SAFE_PREVIEW_MIME_TYPES`.
5. Keep `X-CSRF-Token` verification on all state-changing endpoints.
6. Keep rename removed from both Web UI and API.
7. Preserve `config/`, `storage/`, `logs/`, `bin/`, and `.venv/` during updates.
