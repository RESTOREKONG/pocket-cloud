# Changelog

All notable changes to **pocket-cloud** (Windows & Linux editions) are documented here.

## [3.2.0] - 2026-12-19

### Added
- **Unified Multi-Platform Repository (`pocket-cloud`):** Combines `pocket-cloud-windows` and `pocket-cloud-linux` in one repository with automated cross-platform CI and GitHub Release packaging (`ZIP`, `TAR.GZ`, and `SHA256SUMS.txt`).
- **Windows Host Control Panel & Guided Setup Wizard:** Beginner-friendly desktop interface (`Install.bat`, `Start-PocketVault.vbs`, `host/gui.py`) with 4-step onboarding, live QR codes, multi-user & guest request approval, device kicking/IP blocking, custom domain setup, and logs.
- **Linux Terminal CLI + Desktop UI (`bwrap` Sandboxed):** Choice of terminal commands (`./start.sh`, `./users.sh`, `./devices.sh`) or Desktop UI (`./start-ui.sh`), sharing the same Bubblewrap OS sandbox and configuration.
- **Modern Cloud & Streaming Web UI:** Sidebar navigation, Continue Watching strip, All-folders search, auto-chunked large uploads (>50 MB), theater video player (`-15s`/`+15s`, speed, `ffmpeg` quality options, auto-next, resume), and per-video comments.
- **Custom Domain Support:** Optional Cloudflare Tunnel Token + permanent domain URL configuration with registrar-neutral setup instructions.
- **Disclaimer & Support Policy:** Added `DISCLAIMER.md` and dedicated support contact (`shoothk01@gmail.com`).

### Removed
- **File/Folder Rename:** Removed rename option from both Web UI and API for file safety.
