<div align="center">

# pocket-cloud

**You own your server. You own your cloud storage & media.**

Host your own private cloud drive directly on your Windows or Linux PC — upload, organize, and share anything from anywhere, with zero monthly fees or third-party cloud storage.

![Platforms](https://img.shields.io/badge/Platforms-Windows%2010%2F11%20%7C%20Linux-2563eb?style=for-the-badge)
![Hosting](https://img.shields.io/badge/Self--Hosted-Your%20PC%2C%20Your%20Drive-0ea5e9?style=for-the-badge)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776ab?style=for-the-badge&logo=python&logoColor=white)
![Security](https://img.shields.io/badge/Security-scrypt%20%2B%20CSRF%20%2B%20bwrap-16a34a?style=for-the-badge)
![Build](https://img.shields.io/badge/Builds-Verified%20CI%20%26%20SHA256-0f172a?style=for-the-badge)

</div>

---

## Own Your Server — Share Anything From Anywhere

Most "cloud" apps keep your files on someone else's computer and charge monthly rent for storage. **pocket-cloud turns your own PC into the server**, so you keep 100% ownership of your storage, photos, videos, music, and documents right on your own hard drive (`storage/`).

### 3 Ways to Connect & Share

- **Internet Mode (Share Anywhere via Cloudflare Tunnel):** Open and share your cloud from anywhere in the world over HTTPS (`https://...`) with **no router port-forwarding** — using either a **Free Automatic Link** or **your own Custom Domain**.
- **Home Wi-Fi Mode (Encrypted HTTPS — Works Offline!):** Connect phones, tablets, and laptops directly over your local Wi-Fi at full home network speed with **zero internet needed**. Generates its own local HTTPS certificate automatically in Python. Great for transferring big folders, backing up phone photos at home, or watching media on local Wi-Fi.
- **This PC Only Mode:** Keep the server strictly on `127.0.0.1` (`http://127.0.0.1:8765`) for private local access on the host machine.

### Complete Host Control & Cloud Drive Features

- **100% Private or Shared Multi-User Access:** Use it completely alone with 1 account, create separate accounts for family/friends, or allow visitors on `/login` to submit **"Request Access"** for your 1-click approval.
- **QR Code Phone Pairing & Live Device Control:** Scan the on-screen QR code from your phone to open immediately, monitor connected phones/browsers in real time, and kick devices or block IPs in one click.
- **Reliable Large File Sharing:** Drag-and-drop uploads with automatic 20 MB chunking for large files (>50 MB), folder creation, moving files, **All-folders search**, and downloading whole folders as `.zip` archives.
- **Built-in Media & Video Playback:** Ready whenever you want to view photos, listen to audio, preview PDFs/text, or stream videos with seek/speed controls, `ffmpeg` quality options, Continue Watching, and comments.

---

## Choose Your Edition

Both editions include the same self-hosted server, cloud drive web interface, QR pairing, multi-user management, and security protections:

| Edition | Folder | Best For | How to Start |
| :--- | :--- | :--- | :--- |
| **Windows Edition** | [`pocket-cloud-windows/`](pocket-cloud-windows/) | Windows 10 / 11 PCs (All-in-One Desktop App) | Double-click `Install.bat`, then open **PocketVault** on Desktop |
| **Linux Edition** | [`pocket-cloud-linux/`](pocket-cloud-linux/) | Fedora / Ubuntu / Debian PCs (Terminal **+** Desktop UI, `bwrap` sandboxed) | Run `./install.sh`, then `./start-ui.sh` (UI) or `./start.sh` (CLI) |

> **Service Availability Notice:** When starting in **Internet Link (Cloudflare)** mode, initial tunnel registration and global DNS propagation may occasionally take **5–10 minutes** before the public website becomes reachable. **Local Wi-Fi** and **This PC Only** modes are available immediately.

---

## Quick Start

### Fastest Install (`curl` One-Liner)

- **Linux** (installs to `~/pocket-cloud` and preserves existing data on updates):
  ```bash
  curl -fsSL https://raw.githubusercontent.com/RESTOREKONG/pocket-cloud/main/install-linux.sh | bash
  ```
- **Windows** (Command Prompt — downloads the latest release to `%USERPROFILE%\pocket-cloud` and adds a Desktop shortcut):
  ```bat
  curl -fsSL https://raw.githubusercontent.com/RESTOREKONG/pocket-cloud/main/install-windows.bat -o "%TEMP%\install-pocket-cloud.bat" && "%TEMP%\install-pocket-cloud.bat"
  ```

*(You can inspect [`install-linux.sh`](install-linux.sh) and [`install-windows.bat`](install-windows.bat) directly above before running.)*

### Windows Manual Install (`pocket-cloud-windows/`)
1. Download `pocket-cloud-windows-v3.2.0.zip` from **Releases** (standalone `.exe`, no Python needed) — **or** install **Python 3.10+** from [python.org](https://www.python.org/downloads/) *(check **"Add python.exe to PATH"**)*.
2. Open `pocket-cloud-windows/` and double-click **`Install.bat`** (sets up a local `.venv`, installs open-source dependencies, optionally downloads official `cloudflared.exe`, and creates a Desktop shortcut).
3. Double-click the Desktop shortcut (or `Start-PocketVault.vbs`) to complete the **4-step Guided Setup Wizard** and pick your storage folder.

Full guide: [`pocket-cloud-windows/README.md`](pocket-cloud-windows/README.md)

### Linux Manual Install (`pocket-cloud-linux/`)
1. Install Python 3.10+, Bubblewrap (`bwrap`), and Tkinter:
   - Fedora: `sudo dnf install bubblewrap python3-tkinter`
   - Ubuntu / Debian: `sudo apt install bubblewrap python3-venv python3-tk`
2. Run the guided installer:
   ```bash
   cd pocket-cloud-linux
   ./install.sh
   ```
3. Start using either edition anytime (both share the same accounts, storage folder, Wi-Fi/Tunnel modes, and Bubblewrap sandbox):
   - **Desktop UI:** `./start-ui.sh`
   - **Terminal CLI:** `./start.sh` (or `./start.sh --wifi` for local Wi-Fi, `./users.sh` for accounts, `./devices.sh` for live devices, `./stop.sh` to stop)

Full guide: [`pocket-cloud-linux/README.md`](pocket-cloud-linux/README.md)

---

## Transparency & Security Architecture

**pocket-cloud** is designed so you can see and verify everything running on your own PC:

- **Plain-Text Source & Installers:** `Install.bat`, `install.sh`, `app/`, and `host/` are completely readable.
- **Self-Contained Folder:** User config, logs, storage, and `.venv` live inside the project folder — no Windows Registry startup edits or hidden background services.
- **Explicit Tool Downloads:** `cloudflared` comes only from [Cloudflare's official GitHub Releases](https://github.com/cloudflare/cloudflared/releases) after asking your permission.
- **Verifiable Release Checksums:** Every tagged GitHub Release is built cleanly by GitHub Actions and includes `SHA256SUMS.txt`.
- **Application Security:**
  - `scrypt` salted password hashing (`N=16384, r=8, p=1`) — plaintext passwords are never stored.
  - Signed `HttpOnly`, `SameSite=Lax` cookies (`Secure` over HTTPS) + `X-CSRF-Token` checks.
  - Per-IP login rate limiting, lockout, and global circuit breaker.
  - Strict `PathSandbox` preventing `..` path traversal and symlink escapes.
  - Strict Content Security Policy and safe preview allowlist (HTML/SVG/JS/XML never render inline).
  - Linux server processes run inside **Bubblewrap (`bwrap`)** with `--unshare-all --cap-drop ALL --clearenv` and read-only `app/` and `config/` mounts.

See [SECURITY.md](SECURITY.md) for reporting guidelines.

---

## Repository Layout

```text
pocket-cloud/
├── .github/workflows/        # Automated Windows & Linux CI tests + Release ZIP/TAR/SHA256 builder
├── pocket-cloud-windows/     # Windows Host Control Panel, Setup Wizard, .bat installers, FastAPI server
├── pocket-cloud-linux/       # Linux Terminal CLI + Desktop UI, Bubblewrap sandbox, FastAPI server
├── install-linux.sh          # One-line curl installer / updater for Linux
├── install-windows.bat       # One-line curl installer / updater for Windows
├── DISCLAIMER.md             # Ownership, Self-Hosting Terms & Limitation of Liability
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

## Disclaimer & Self-Hosting Terms

Please read [DISCLAIMER.md](DISCLAIMER.md) before using this software:

- **Ownership & Future Versions:** No open-source license is granted at this time; all rights remain reserved by the maintainer unless explicitly licensed in a future release.
- **Standard "AS IS" Terms:** Provided **"AS IS"** without warranty of any kind.
- **Your Server, Your Responsibility:** Because you self-host **pocket-cloud** on your own PC and choose what to store and share over Wi-Fi or the internet, you are solely responsible for your passwords, access approvals, shared content, network settings, and lawful use — with no liability assumed by the maintainer for user configuration, third-party misuse, or shared content.
