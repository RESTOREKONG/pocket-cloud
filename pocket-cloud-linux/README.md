# PocketVault Linux (pocket-cloud) — Self-Hosted Cloud Storage & Media Server

**Own your own server. Own your own cloud storage and media.**

**PocketVault Linux (pocket-cloud)** turns your Linux PC into your own private cloud drive so you keep 100% control of your files and media on your own drive (`storage/`) and share anything from anywhere via **Internet Tunnel** or offline **Local Wi-Fi (HTTPS)** — with **both** a **Terminal Edition** (CLI) and a **Desktop UI Edition** (GUI), sharing the exact same Bubblewrap (`bwrap`) OS sandbox, accounts, storage folder, and custom domain settings.

---

## Table of Contents
1. [Two Ways to Run: Terminal vs Desktop UI](#two-ways-to-run-terminal-vs-desktop-ui)
2. [Quick Install](#quick-install)
3. [Edition 1: Desktop UI (`./start-ui.sh`)](#edition-1-desktop-ui-start-uish)
4. [Edition 2: Terminal CLI (`./start.sh`)](#edition-2-terminal-cli-startsh)
5. [Multiple Users & "Request Access"](#multiple-users--request-access)
6. [Using Your Own Domain (Any Domain Registrar + Cloudflare)](#using-your-own-domain-any-domain-registrar--cloudflare)
7. [Modern Web App Features](#modern-web-app-features)
8. [Bubblewrap (`bwrap`) Security Architecture](#bubblewrap-bwrap-security-architecture)
9. [Publishing to GitHub & Easy Updates](#publishing-to-github--easy-updates)
10. [Support, Disclaimer & Troubleshooting](#support-disclaimer--troubleshooting)

---

## Two Ways to Run: Terminal vs Desktop UI

You can switch freely between them anytime — they share the same `config/`, `storage/`, and `logs/` folders, and **both run the web server inside Bubblewrap (`bwrap`)**:

| Feature | Desktop UI (`./start-ui.sh`) | Terminal Edition (`./start.sh`) |
| :--- | :--- | :--- |
| **Start / Stop / QR Code** | Click buttons & scan QR on screen | `./start.sh` (`--wifi`, `--local`), `./stop.sh`, `./status.sh --qr` |
| **Guided Setup Wizard** | 4-step GUI wizard | `./start.sh --wizard` or `./users.sh wizard` |
| **Multi-User & Requests** | **Users & Requests** tab (1-click Approve/Deny) | `./users.sh list\|add\|passwd\|remove\|requests\|approve\|deny` |
| **Connected Devices & IP Block** | **Devices & Blocklist** tab | `./devices.sh` (live monitor), `kick`, `block`, `unblock` |
| **Custom Domain (Tunnel Token)** | **Domain & Settings** tab | `./users.sh domain` |
| **Bubblewrap OS Sandbox** | Active by default (`bin/run-sandboxed.sh`) | Active by default (`bin/run-sandboxed.sh`) |

---

## Quick Install (Step-by-Step for Beginners)

1. **Open Terminal:** Press **`Ctrl + Alt + T`** (or open **Terminal** from your app menu).
2. **Install required system tools once** *(enter your Linux password when asked)*:
   - Ubuntu / Debian / Linux Mint: `sudo apt update && sudo apt install -y curl python3 python3-venv python3-tk bubblewrap`
   - Fedora: `sudo dnf install -y curl python3 python3-tkinter bubblewrap`

### Option 1: Fastest One-Line `curl` Install (Recommended)
Paste this into Terminal and press **Enter**:
```bash
curl -fsSL https://raw.githubusercontent.com/RESTOREKONG/pocket-cloud/main/install-linux.sh | bash
```
- When asked **`Download official cloudflared? [y/N]`**, type **`y`** + Enter for Internet access from anywhere (or Enter for Home Wi-Fi only).
- When asked **`Create a Desktop shortcut? [y/N]`**, type **`y`** + Enter for a Desktop icon.
- *(Re-running this same command later safely updates your install while keeping `config/`, `storage/`, `logs/`, and `bin/` untouched.)*

### Option 2: Manual Install from GitHub Releases
1. Download **`pocket-cloud-linux-v3.2.0.tar.gz`** from **[GitHub Releases](https://github.com/RESTOREKONG/pocket-cloud/releases/latest)**.
2. Extract and run the guided installer:
   ```bash
   mkdir -p ~/pocket-cloud
   tar -xzf ~/Downloads/pocket-cloud-linux-*.tar.gz -C ~/pocket-cloud --strip-components=1
   cd ~/pocket-cloud
   ./install.sh
   ```

---

## Edition 1: Desktop UI (`./start-ui.sh`)

```bash
cd ~/Desktop/PocketVault-Linux
./start-ui.sh
```

- **First run:** Opens a 4-step **Setup Wizard** (checks `bwrap`/`cloudflared`/`ffmpeg`, creates your host account, selects your storage folder, and optionally configures a Custom Domain).
- **Dashboard & QR:** One-click buttons for **Start Internet Link (Cloudflare)**, **Start Local Wi-Fi (HTTPS)**, or **Start This PC Only**, live QR canvas, Copy Link, and Open Storage Folder.
- **Users & Requests:** Create as many user accounts as you want (or keep 1 account alone), toggle **"Allow guests to send Request Access"**, and approve or deny pending requests.
- **Devices & Blocklist:** Live view of signed-in phones/browsers with Kick, Kick All Phones, Block IP, and Unblock IP.
- **Domain & Settings:** Switch between Free Quick Tunnel and Custom Domain, toggle Bubblewrap sandbox, change port/max upload/storage path, and check for GitHub updates.
- **Logs & Audit:** View `audit.log`, `server.log`, and `tunnel.log`.

---

## Edition 2: Terminal CLI (`./start.sh`)

### Start & Stop
| Command | What it does |
| :--- | :--- |
| `./start.sh` | Start Bubblewrap-sandboxed server + Cloudflare Tunnel (custom domain or quick link) + QR |
| `./start.sh --wizard` | Run guided terminal setup wizard before starting |
| `./start.sh --wifi` | Encrypted HTTPS on local Wi-Fi (no internet needed; generates cert in Python/`openssl`) |
| `./start.sh --local` | Local-only (`http://127.0.0.1:8765`) |
| `./status.sh` / `./status.sh --qr` | Show users, pending requests, running state, recent audit logs, and reprint QR |
| `./stop.sh` | Stop tunnel and Bubblewrap server |

> **Service Availability Notice:** When starting in **Internet Link (Cloudflare)** mode (from either the UI or `./start.sh`), initial tunnel registration and global DNS propagation may occasionally take **5–10 minutes** before the public website becomes reachable. Local and Wi-Fi URLs are available immediately.

### Managing Users & Access Requests (`./users.sh`)
| Command | What it does |
| :--- | :--- |
| `./users.sh wizard` | Guided terminal setup (account, guest requests, storage folder, custom domain) |
| `./users.sh list` | List configured users and pending request count |
| `./users.sh add [username]` | Add a new user |
| `./users.sh passwd [username]` | Change a user's password (invalidates old sessions) |
| `./users.sh remove <username>` | Remove a user account |
| `./users.sh requests` | List pending guest access requests from `/login` |
| `./users.sh approve <#|id>` | Approve a pending request so that user can sign in |
| `./users.sh deny <#|id>` | Deny and remove a pending request |
| `./users.sh allow-requests on\|off` | Enable or disable "Request Access" on the web login page |
| `./users.sh domain` | Configure your Custom Domain + Cloudflare Tunnel Token (`--off` to revert) |

### Managing Connected Devices (`./devices.sh`)
| Command | What it does |
| :--- | :--- |
| `./devices.sh` | Live auto-updating device monitor (`q` or `Ctrl+C` to exit) |
| `./devices.sh --once` | Print connected devices and blocked IPs once |
| `./devices.sh kick <#|phones|all>` | Disconnect a specific device, all phones, or everyone |
| `./devices.sh block <#|ip>` | Block an IP address persistently and kick it |
| `./devices.sh blocked` / `unblock <ip|all>` | View or unblock blocked IP addresses |

---

## Multiple Users & "Request Access"

- **Solo Mode:** Keep just 1 account and disable guest requests (`./users.sh allow-requests off` or uncheck in the UI).
- **Multi-User + Guest Requests:** When enabled, visitors on `/login` can click **Request Access from Host**, choose a username & 10+ character password, and submit. Their password is **immediately hashed with `scrypt`** inside `logs/access_requests.json` (never stored in plaintext) and waits for your explicit approval via `./users.sh approve` or the UI.

---

## Using Your Own Domain (Any Domain Registrar + Cloudflare)

If you already own a domain from any domain registrar (wherever you purchased your domain name):
1. Add your domain to a **free Cloudflare account** (`https://dash.cloudflare.com`) and point your domain registrar's nameservers to the 2 Cloudflare nameservers shown (no domain transfer needed).
2. In Cloudflare **Zero Trust → Networks → Tunnels → Create a tunnel**, choose `Cloudflared`, copy the **Tunnel Token** (starts with `eyJ...`), and point your subdomain (e.g. `files.yourdomain.com`) to `http://127.0.0.1:8765`.
3. Paste `https://files.yourdomain.com` + token in `./users.sh domain` or the UI's **Domain & Settings** tab.

---

## Modern Web App Features

- **Cloud Drive + Media Hub Layout:** Left sidebar navigation (All Files, Videos & Stream, Photos, Music & Audio, Docs & Folders) + mobile bottom dock.
- **Continue Watching Rail:** Resume partially watched videos with one click.
- **Subfolder Search:** Toggle **All folders** next to the search bar (or press `/`) to search across every subfolder.
- **Chunked Large Uploads:** Files over 50 MB automatically split into 20 MB chunks to bypass Cloudflare's 100 MB request cap.
- **Theater Video Player:** Seek (`-15s`/`+15s` and timeline slider), speed (`0.75x`–`2x`), quality switching (`Original`, `Compat`, `720p`, `480p`), auto-next toggle, auto-resume, and per-video comments.
- **Safety Choices:** File/folder **Rename** and web-based **Delete** buttons are omitted from the web UI by design.

---

## Bubblewrap (`bwrap`) Security Architecture

Inside `bin/run-sandboxed.sh`:
- Namespaces `--unshare-all --share-net --die-with-parent --new-session --cap-drop ALL --clearenv`.
- `app/`, `.venv/`, and `config/` (`auth.json`, `settings.json`, `blocked_ips.json`) are mounted **read-only**.
- Only `storage/`, `logs/` (audit, comments, pending access requests), and `run/tmp/` (as `/tmp`) are writable.
- Your personal `/home` directories remain hidden from the server process.

---

## Publishing to GitHub & Easy Updates

- **Publish:** All GitHub files (`DISCLAIMER.md`, `.gitignore`, `.gitattributes`, `CONTRIBUTING.md`, `SECURITY.md`, `.github/workflows/ci.yml`, `.github/workflows/release.yml`) are ready. User secrets and files (`config/`, `storage/`, `logs/`, `run/`, `.venv/`, `bin/cloudflared`) are excluded by `.gitignore`.
- **Release an update:** Bump `VERSION`, update `CHANGELOG.md`, commit, and push a tag (`git tag v3.2.1 && git push origin main --tags`). GitHub Actions runs `pytest` + `bwrap` integration checks and publishes `pocket-cloud-linux-v3.2.1.tar.gz`.
- **Update an install:** Run `./update.sh` (or click **Check Updates** in the UI).

---

## Support, Disclaimer & Troubleshooting

- **Support & Security Contact:** `shoothk01@gmail.com`
- **Ownership & Self-Hosting Terms:** See [DISCLAIMER.md](DISCLAIMER.md). No open-source license is granted at this time. Provided **"AS IS"**; since you host this server on your own PC, you are solely responsible for your passwords, access approvals, shared content, network configuration, and lawful use, with no liability assumed by the maintainer.

- **`bwrap` permission error on Ubuntu 24.04+:** If AppArmor blocks unprivileged user namespaces on Ubuntu 24.04+, check `sysctl kernel.apparmor_restrict_unprivileged_userns`.
- **Tkinter missing (`ModuleNotFoundError: No module named 'tkinter'`):** Install your distro's Tk package (`sudo dnf install python3-tkinter` or `sudo apt install python3-tk`). The Terminal Edition (`./start.sh`) works even without Tkinter installed!
- **Run tests:** `.venv/bin/pytest -v`
