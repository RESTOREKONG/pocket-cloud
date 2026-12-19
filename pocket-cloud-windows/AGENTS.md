# AGENTS.md — Architecture & Maintenance Guide

## Overview
PocketVault Windows is a cross-platform (Windows-focused) personal cloud storage & media streaming server with a local Tkinter Host Control Panel (`host/`) and a FastAPI web server (`app/`).

## Key Directories
- `app/`: FastAPI backend (`main.py`, `security.py`, `config.py`, `certs.py`, `streaming.py`, `audit.py`, `qr.py`, `setup_auth.py`), templates (`login.html`, `index.html`), and static assets (`styles.css`, `app.js`, `login.js`).
- `host/`: Windows Host Control Panel (`gui.py`, `controller.py`, `launcher.py`) providing guided first-run setup, server lifecycle, live QR rendering, multi-user & access-request management, device kicking/IP blocking, custom domain settings, and log viewing.
- `scripts/`: `build_exe.py` (PyInstaller) and `update_app.py` (non-destructive updater preserving `config/`, `storage/`, `logs/`).
- `tests/`: Automated `pytest` suite.

## Security Invariants
1. Keep default bind on `127.0.0.1` except explicit `--wifi` mode (`0.0.0.0` over HTTPS).
2. Never add HTML/SVG/JS/XML to `SAFE_PREVIEW_MIME_TYPES`.
3. Keep `X-CSRF-Token` verification on all mutating API routes.
4. Never bypass `PathSandbox` or follow symlinks inside `storage/`.
5. Never expose `config/auth.json` or `config/settings.json` tunnel tokens via API responses.
6. Rename functionality is intentionally removed from both Web UI and API (`/api/files/rename` is absent).
7. Always keep `config/`, `storage/`, and `logs/` untouched during updates.
