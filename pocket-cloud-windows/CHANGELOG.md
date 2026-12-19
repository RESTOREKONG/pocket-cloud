# Changelog

All notable changes to **PocketVault Windows** will be documented in this file.

## [3.2.1] - 2026-12-19

### Fixed
- **Windowed `.exe` / `pythonw.exe` Server Start Error (`Unable to configure formatter 'default'`):** Passed `log_config=None` to `uvicorn.Config` in `host/controller.py` and added a `sys.stdout`/`sys.stderr` fallback in `host/launcher.py` so starting the server works cleanly without a console window.

## [3.2.0] - 2026-12-19

### Added
- **Windows Host Control Panel (`host/gui.py`):** Full desktop interface to start/stop the server (Internet Cloudflare Tunnel, Local Wi-Fi HTTPS, or Local Only), view live QR codes, open the storage folder, manage users & access requests, kick/block devices, configure custom domains, and inspect logs.
- **First-Run Guided Setup Wizard:** Step-by-step setup for beginners covering environment checks, first user creation, storage location, and optional custom domain (Cloudflare Tunnel Token).
- **Multi-User & Access Requests:** Host can create/update/remove as many user accounts as needed (or stay single-user), and optionally enable "Request Access" on the web login page for one-click approval or denial from the Host UI.
- **Custom Domain Support:** Optional Cloudflare Tunnel Token + permanent domain URL configuration right in the Host UI, with step-by-step custom domain setup instructions.
- **Modern Cloud & Streaming Web UI:** Redesigned Cloud Drive + Media Hub interface with sidebar navigation, Continue Watching strip, folder + subfolder search, drag-and-drop & chunked uploads (>50 MB), theater video player with speed/quality/seek/resume, and video comments.
- **Cross-Platform Certificate & Zip Safety:** Pure-Python Wi-Fi TLS certificate generation via `cryptography` (with `openssl` fallback) and Windows-safe `O_NOFOLLOW`/symlink handling.
- **GitHub-Ready & Easy Updates:** Automated CI (`ci.yml`), automated Windows `.exe`/`.zip` release workflow (`release.yml`), and safe updater (`Update.bat` / `scripts/update_app.py`) that preserves `config/`, `storage/`, and `logs/`.

### Removed
- **File/Folder Rename:** Removed rename option from both the Web UI and API as requested.
