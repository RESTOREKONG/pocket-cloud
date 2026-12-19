# Changelog

All notable changes to **PocketVault Linux** will be documented in this file.

## [3.2.1] - 2026-12-19

### Fixed
- **Windowed Server Start Guard:** Passed `log_config=None` to `uvicorn.Config` in `host/controller.py` and added a `sys.stdout`/`sys.stderr` fallback in `host/launcher.py`.

## [3.2.0] - 2026-12-19

### Added
- **Two Editions in One Package (Terminal CLI + Desktop UI):**
  - **Terminal Edition (`./start.sh`, `./users.sh`, `./devices.sh`, `./status.sh`, `./stop.sh`, `./setup-password.sh`):** Guided terminal wizard (`./start.sh --wizard`), Bubblewrap (`bwrap`) isolation, multi-user & request approval CLI (`./users.sh`), live device monitor/kick/block (`./devices.sh`), and custom domain support.
  - **Desktop UI Edition (`./start-ui.sh`):** Full Tkinter Host Control Panel & 4-step Setup Wizard launching the server inside the same Bubblewrap (`bwrap`) sandbox.
- **Multi-User & Access Requests:** Create as many users as you want (or stay solo), and optionally let guests click **"Request Access"** on the login page for one-click host approval via UI or `./users.sh`.
- **Custom Domain Support:** Optional Cloudflare Tunnel Token + permanent domain URL during setup (`./start.sh --wizard` or Host UI), with step-by-step custom domain setup instructions.
- **Modern Cloud & Streaming Web UI:** Sidebar navigation, Continue Watching strip, All-folders search, drag-and-drop & chunked uploads (>50 MB), theater video player with auto-next & comments.
- **Pure-Python Wi-Fi Certs + `openssl` Fallback:** Works cleanly with or without `openssl` CLI installed.
- **GitHub-Ready & Easy Updates:** CI workflows (`ci.yml`), automated `.tar.gz` GitHub Release builder (`release.yml`), and safe `./update.sh` updater preserving `config/`, `storage/`, `logs/`, `bin/`, and `.venv/`.

### Removed
- **File/Folder Rename:** Removed rename option from both the Web UI and API as requested.
