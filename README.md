<div align="center">

# pocket-cloud

**Your own private cloud drive and media streaming hub — hosted right from your Windows or Linux PC.**

![Platforms](https://img.shields.io/badge/Platforms-Windows%2010%2F11%20%7C%20Linux-2563eb?style=for-the-badge)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776ab?style=for-the-badge&logo=python&logoColor=white)
![Security](https://img.shields.io/badge/Security-scrypt%20%2B%20CSRF%20%2B%20bwrap-16a34a?style=for-the-badge)
![Build](https://img.shields.io/badge/Builds-Verified%20CI%20%26%20SHA256-0f172a?style=for-the-badge)

*Upload files from your phone, stream videos with resume and playback controls, manage multiple users, and connect via Cloudflare Tunnel or local Wi-Fi — with no subscriptions or third-party cloud storage.*

</div>

---

## Why pocket-cloud?

- **You Own Everything:** All files stay on your own drive (`storage/`). No monthly fees, upload caps, or third-party tracking.
- **Phone-Ready Media Hub & Cloud Drive:** Sleek dark web interface with **Continue Watching**, **All-folders search**, chunked large-file uploads (>50 MB auto-chunking), and a Theater Video Player (`-15s`/`+15s` seek, speed `0.75x`–`2x`, `ffmpeg` quality options, auto-next, and per-video comments).
- **3 Flexible Ways to Connect:**
  1. **Internet Link (Cloudflare Tunnel):** Reach your PC from anywhere over HTTPS without router port-forwarding — works with a **Free Random Link** or **your own custom domain**.
  2. **Local Wi-Fi Mode (HTTPS):** Encrypted streaming on home Wi-Fi with zero internet needed.
  3. **This PC Only:** Private loopback (`127.0.0.1:8765`).
- **Multi-User & Guest Access Requests:** Stay solo with 1 account, create as many user accounts as you want from the Host UI/CLI, or let visitors submit a **Request Access** form on `/login` for your one-click approval.
- **Live Device Control:** See active phones/browsers in real time, kick devices, or block IP addresses immediately.

---

## Choose Your Edition

Both editions share the same hardened FastAPI backend, modern web UI, and security controls:

| Edition | Folder | Best For | How to Start |
| :--- | :--- | :--- | :--- |
| **Windows Edition** | [`pocket-cloud-windows/`](pocket-cloud-windows/) | Windows 10 / 11 PCs | Double-click `Install.bat`, then use the **PocketVault** Desktop shortcut |
| **Linux Edition** | [`pocket-cloud-linux/`](pocket-cloud-linux/) | Fedora / Ubuntu / Debian PCs (Terminal **+** Desktop UI, Bubblewrap `bwrap` sandboxed) | Run `./install.sh`, then `./start-ui.sh` (GUI) or `./start.sh` (Terminal) |

> **Service Availability Notice:** When starting in **Internet Link (Cloudflare)** mode, initial tunnel registration and global DNS propagation may occasionally take **5–10 minutes** before the public website becomes reachable. Local and Wi-Fi links are available immediately.

---

## Quick Start

### Windows (`pocket-cloud-windows/`)
1. Install **Python 3.10+** from [python.org](https://www.python.org/downloads/) *(check **"Add python.exe to PATH"**)* — or download a pre-built ZIP from **Releases**.
2. Open `pocket-cloud-windows/` and double-click **`Install.bat`** (creates a local `.venv`, installs dependencies, optionally downloads official `cloudflared.exe`, and creates a Desktop shortcut).
3. Double-click the Desktop shortcut (or `Start-PocketVault.vbs`) to follow the **4-step Guided Setup Wizard**.

Full guide: [`pocket-cloud-windows/README.md`](pocket-cloud-windows/README.md)

### Linux (`pocket-cloud-linux/`)
1. Install Python 3.10+, Bubblewrap (`bwrap`), and Tkinter:
   - Fedora: `sudo dnf install bubblewrap python3-tkinter`
   - Ubuntu / Debian: `sudo apt install bubblewrap python3-venv python3-tk`
2. Run the guided installer:
   ```bash
   cd pocket-cloud-linux
   ./install.sh
   ```
3. Launch either edition anytime (both share the same accounts, files, and Bubblewrap sandbox):
   - **Desktop UI:** `./start-ui.sh`
   - **Terminal CLI:** `./start.sh` (`./users.sh` for accounts, `./devices.sh` for live devices, `./stop.sh` to stop)

Full guide: [`pocket-cloud-linux/README.md`](pocket-cloud-linux/README.md)

---

## Transparency & Security Architecture

**pocket-cloud** is built so anyone can inspect what runs on their computer before installing:

- **Readable Source & Installers:** `Install.bat`, `install.sh`, `app/`, and `host/` are plain text — nothing is hidden or obfuscated.
- **No Hidden System Changes:** Everything stays inside its folder (`config/`, `logs/`, `storage/`, `.venv/`). No Windows Registry startup keys or background system services are added.
- **Explicit Tool Downloads:** `cloudflared` is downloaded directly from [Cloudflare's official GitHub Releases](https://github.com/cloudflare/cloudflared/releases) **only after asking your permission**.
- **Verifiable Release Checksums:** Every tagged GitHub Release is built cleanly by GitHub Actions and includes `SHA256SUMS.txt`.
- **Strong Application Security:**
  - `scrypt` salted password hashing (`N=16384, r=8, p=1`) — plaintext passwords are never stored (even for pending access requests).
  - Signed `HttpOnly`, `SameSite=Lax` cookies (`Secure` over HTTPS) + `X-CSRF-Token` checks on all state-changing actions.
  - Per-IP login rate limiting, lockout, and global circuit breaker.
  - Strict `PathSandbox` blocking `..` traversal and symlink escapes.
  - Strict Content Security Policy (`default-src 'self'`, no `'unsafe-inline'`) and safe preview allowlist (HTML/SVG/JS/XML never render inline).
  - Linux server processes run inside **Bubblewrap (`bwrap`)** with `--unshare-all --cap-drop ALL --clearenv` and read-only `app/` and `config/` mounts.

See [SECURITY.md](SECURITY.md) for reporting guidelines.

---

## Repository Layout

```text
pocket-cloud/
├── .github/workflows/        # Automated Windows & Linux CI tests + Release ZIP/TAR/SHA256 builder
├── pocket-cloud-windows/     # Windows Host Control Panel, Setup Wizard, .bat installers, FastAPI app
├── pocket-cloud-linux/       # Linux Terminal CLI + Desktop UI, Bubblewrap sandbox, FastAPI app
├── DISCLAIMER.md             # Ownership, No Warranty & Limitation of Liability
├── SECURITY.md               # Security design & private vulnerability reporting
├── CONTRIBUTING.md           # Development, test & release workflow
├── CHANGELOG.md              # Release history
├── publish-release.sh        # One-command version tag & release publisher
└── sync-editions.sh          # Helper to sync clean code from local Windows/Linux folders
```

---

## Support

- **Email Support & Security Reports:** `shoothk01@gmail.com`

---

## Disclaimer & Acceptable Use

Please read [DISCLAIMER.md](DISCLAIMER.md) carefully before using this software:

- **Ownership & Future Versions:** No open-source license is granted at this time; all rights remain reserved by the maintainer unless explicitly licensed in the future.
- **No Warranty ("AS IS"):** This software is provided **"AS IS"** without warranty of any kind.
- **User Responsibility & No Author Liability:** By installing or running **pocket-cloud**, you accept full responsibility for your own computer, network/firewall/tunnel configuration, passwords, access approvals, shared content, and compliance with applicable laws. The author assumes **no liability** for any data loss, system damage, unauthorized access, or misuse.
