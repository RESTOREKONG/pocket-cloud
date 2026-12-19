# PocketVault Windows (pocket-cloud) — Self-Hosted Cloud Storage & Media Server

**Own your own server. Own your own cloud storage and media.**

**PocketVault (pocket-cloud Windows)** turns your Windows PC into your own private cloud drive — all your files stay on your own hard drive (`storage/`) with zero monthly fees or third-party cloud storage. Share anything from anywhere over an encrypted **Internet Link**, transfer & stream offline over **Local Wi-Fi (HTTPS)**, manage multiple users, control connected devices, and play media right in the browser — **no terminal commands required**.

---

## Table of Contents
1. [Key Features](#key-features)
2. [Quick Start for Beginners (Windows)](#quick-start-for-beginners-windows)
3. [First-Time Guided Setup Wizard](#first-time-guided-setup-wizard)
4. [Inside the Windows Host Control Panel](#inside-the-windows-host-control-panel)
5. [Multiple Users & "Request Access"](#multiple-users--request-access)
6. [Using Your Own Domain (Any Domain Registrar + Cloudflare)](#using-your-own-domain-any-domain-registrar--cloudflare)
7. [Using the Web App (Phone & Browser)](#using-the-web-app-phone--browser)
8. [Security & Transparency (Why It's Safe to Install)](#security--transparency-why-its-safe-to-install)
9. [Folder Layout](#folder-layout)
10. [Publishing on GitHub & Easy Future Updates](#publishing-on-github--easy-future-updates)
11. [Support, Disclaimer & Troubleshooting](#support-disclaimer--troubleshooting)

---

## Key Features

- **Your PC Is Your Server:** Everything runs directly on your Windows PC and saves to your chosen folder (`storage/`). You keep 100% control of your media, backups, and documents with zero third-party storage limits.
- **3 Ways to Connect & Share Anything:**
  1. **Internet Link (Cloudflare Tunnel):** Open and share from anywhere in the world (`https://...`) with zero router port-forwarding — using a **free automatic link** or **your own custom domain**.
  2. **Local Wi-Fi Mode (Encrypted HTTPS — Works Offline!):** Instant encrypted access over your home Wi-Fi with zero internet needed. Automatically generates an HTTPS certificate in Python (no `openssl` install needed) for fast local transfers and streaming.
  3. **This PC Only:** Runs strictly on `http://127.0.0.1:8765`.
- **All-in-One Windows Control Panel:** Start/stop the server, view live QR codes right inside the window, copy links, open your storage folder, manage users, approve access requests, kick/block devices, configure custom domains, and read logs — all with buttons.
- **Multi-User + Guest Request System:** Stay solo with 1 account, create as many accounts as you want from the Host UI, or let friends/family click **"Request Access"** on the login page and approve/deny them with one click.
- **Cloud Drive & Built-in Media Playback:**
  - Modern Cloud Drive + Media layout with sidebar filters, **All-folders search**, drag-and-drop uploads, and **chunked large uploads** (>50 MB auto-split to bypass Cloudflare's 100 MB request cap).
  - Safe file management: create folders, move files/folders, download individual files or whole folders as `.zip`. *(Rename and web-based delete are omitted by design for file safety.)*
  - Built-in playback & streaming for photos, audio, PDFs, and videos (`MP4`/`MOV`/`WebM` direct playback + optional `ffmpeg` quality options for `MKV`/`AVI`, `-15s`/`+15s` seek, speed, Continue Watching, and comments).

---

## Quick Start for Beginners (Windows)

### Option A: Fastest Install (`curl` One-Liner — No Python Needed)
1. Hold **`Windows Key + R`**, type **`cmd`**, and press **Enter** to open Command Prompt.
2. Paste this line and press **Enter**:
   ```bat
   curl -fsSL https://raw.githubusercontent.com/RESTOREKONG/pocket-cloud/main/install-windows.bat -o "%TEMP%\install-pocket-cloud.bat" && "%TEMP%\install-pocket-cloud.bat"
   ```
3. It downloads the latest release into `C:\Users\<YourName>\pocket-cloud`, puts a **`pocket-cloud`** shortcut on your Desktop, and launches the 4-step Setup Wizard!

### Option B: Click & Download `.exe` Release (Recommended — No Commands, No Python)
1. Go to **[GitHub Releases](https://github.com/RESTOREKONG/pocket-cloud/releases/latest)** and click **`pocket-cloud-windows-v3.2.1.zip`** (or the newest `.zip`).
2. Right-click the downloaded `.zip` in **Downloads** → click **Extract All...** → click **Extract**.
3. Open the extracted folder and double-click **`PocketVault.exe`**.

#### Normal Windows Popups (Do Not Worry!)
- **Blue box *"Windows protected your PC"*:** This is completely normal for new free apps that haven't purchased an expensive corporate signing certificate from Microsoft yet. Simply click **More info**, then **Run anyway** *(and every script in this repository is plain text if you want to read it yourself)*.
- **Windows Firewall popup:** When starting **Local Wi-Fi** mode, check **Private networks** and click **Allow access** so your phone on the same Wi-Fi can connect to your PC.

### Option C: Easy Source Install (Using `Install.bat`)
1. Install **Python 3.10+** from the official site: [https://www.python.org/downloads/](https://www.python.org/downloads/)
   - **Important:** Check the box **"Add python.exe to PATH"** on the first screen of the Python installer.
2. Download or unzip this `pocket-cloud-windows` folder anywhere (e.g. `Desktop\pocket-cloud-windows`).
3. Double-click **`Install.bat`**.
   - It shows every step clearly:
     - Checks Python
     - Creates a private `.venv` inside this folder
     - Installs open-source Python packages from `requirements.txt`
     - Asks your permission before downloading the official `cloudflared.exe` from Cloudflare's GitHub (`github.com/cloudflare/cloudflared`)
     - Creates a **`PocketVault`** shortcut on your Desktop
4. After setup finishes, double-click the **`PocketVault`** shortcut on your Desktop (or `Start-PocketVault.vbs` / `Start-PocketVault.bat`) anytime!

---

## First-Time Guided Setup Wizard

When you open PocketVault for the first time, a **4-step Setup Wizard** walks you through:
1. **Step 1 — Welcome & Tool Check:** Checks whether `cloudflared.exe` (for Internet Link) and optional `ffmpeg.exe` (for `.mkv`/`.avi` conversion) are installed. You can install `cloudflared.exe` with one click or skip it for Local Wi-Fi use.
2. **Step 2 — Create Your Host Account:** Choose your username (default: `admin`) and a strong password (10+ characters), plus choose whether guests can submit **"Request Access"** on the login page.
3. **Step 3 — Storage Folder & Optional Custom Domain:** Pick which folder on your PC to share (default: `storage/`), and optionally enter a custom domain + Cloudflare Tunnel Token (or leave it on **Free Random Link**).
4. **Step 4 — Finish:** Opens the main **PocketVault Host Control Panel**.

---

## Inside the Windows Host Control Panel

Everything you need is organized into 5 tabs:

1. **Dashboard & QR:**
   - Start in **Internet Link (Cloudflare)**, **Local Wi-Fi (HTTPS)**, or **This PC Only**, or **Stop Server**.
   - View & copy your live Phone URL, open it in your browser, open your `storage/` folder in File Explorer, and scan the **live QR Code** directly on screen.
   - > **Service Availability Notice:** When starting in **Internet Link (Cloudflare)** mode, initial tunnel registration and global DNS propagation may occasionally take **5–10 minutes** before the public website becomes reachable. Local and Wi-Fi URLs are available immediately.
2. **Users & Requests:**
   - Toggle **"Allow guests to send Request Access"** on or off anytime.
   - **Add User**, **Change Password**, or **Remove User** (you can have 1 user or many).
   - View **Pending Access Requests** from the web login page and click **Approve Selected** or **Deny Selected**.
3. **Devices & Blocklist:**
   - See every signed-in phone/browser in real time (username, device type, IP address, idle time).
   - **Kick Selected**, **Kick All Phones**, or **Block IP** (and unblock IPs anytime).
4. **Domain & Settings:**
   - Switch between **Free Quick Tunnel** and **Custom Domain (Cloudflare Tunnel Token)**, with a built-in step-by-step **Custom Domain Guide** button.
   - Change local port (`8765`), max upload size (`2048 MB`), session lifetime, storage folder, or install/update `cloudflared.exe`.
5. **Logs & Audit:**
   - Inspect `audit.log` (logins, uploads, downloads, comments, kicks), `server.log`, and `tunnel.log`.

---

## Multiple Users & "Request Access"

- **Staying Alone:** Just create 1 account during setup and uncheck *"Allow guests to send Request Access"* if you want it 100% private.
- **Adding Users Manually:** Go to **Users & Requests → + Add User** in the Host Control Panel. Existing logged-in devices stay signed in when you add a new user.
- **Handling Access Requests:**
  1. When enabled, visitors on the `/login` page see a **"Request Access from Host"** button.
  2. They enter their desired username, password (10+ characters), and an optional note.
  3. Their password is **immediately hashed with `scrypt`** (never stored as plaintext) and queued in `config/access_requests.json`.
  4. You see their request in **Users & Requests** and click **Approve Selected** or **Deny Selected**.

---

## Using Your Own Domain (Any Domain Registrar + Cloudflare)

If you own a domain with **any domain registrar** (wherever you purchased your domain name), you **do not** need to buy a new domain or pay to transfer it:

1. Create a free account at [https://dash.cloudflare.com](https://dash.cloudflare.com) and add your domain (`yourdomain.com`).
2. Cloudflare gives you **2 Nameserver addresses**. Paste those into your domain registrar's **DNS / Nameservers** settings once and wait ~5–15 minutes.
3. In Cloudflare Dashboard, go to **Zero Trust → Networks → Tunnels → Create a tunnel** (`Cloudflared`).
4. Copy the secret **Tunnel Token** (starts with `eyJ...`), and under **Public Hostname** point e.g. `files.yourdomain.com` → `HTTP` → `127.0.0.1:8765`.
5. Paste `https://files.yourdomain.com` and the **Tunnel Token** into PocketVault's Setup Wizard or **Domain & Settings** tab!

---

## Using the Web App (Phone & Browser)

- **Library Sidebar & Filters:** Filter instantly by **All Files**, **Videos & Stream**, **Photos**, **Music & Audio**, or **Docs & Folders**.
- **Continue Watching:** Videos you've partially watched appear in a quick resume rail at the top.
- **Search:** Press `/` (or tap the search box) to filter the current folder, or check **All folders** to search across every subfolder inside `storage/`.
- **Upload:** Drag & drop files, tap **+ Upload**, or use **+ Audio** on mobile. Files larger than 50 MB chunk automatically.
- **Preview & Stream:** Tap photos, audio, PDFs, or text files to preview safely; tap videos to open the Theater Player with seek slider, `-15s`/`+15s`, speed, quality switching, auto-next, and comments.

---

## Security & Transparency (Why It's Safe to Install)

- **No Hidden Behavior:** PocketVault stays completely inside its own folder. It does not edit Windows Registry startup keys, install background services without you opening it, or hide network calls.
- **Clear Sources:** `Install.bat` and `host/controller.py` only install standard PyPI packages (`requirements.txt`) and ask your permission before downloading `cloudflared.exe` from Cloudflare's official GitHub releases.
- **Strong Web Security:**
  - `scrypt` password hashing (`N=16384, r=8, p=1`) in `config/auth.json`.
  - Signed `HttpOnly`, `SameSite=Lax` cookies (`Secure` over HTTPS) + `X-CSRF-Token` checks on all state-changing requests.
  - Per-IP login rate limiting + lockout + global circuit breaker.
  - Strict `PathSandbox` preventing `..` traversal, symbolic link escapes, and unsafe filename characters.
  - Strict `Content-Security-Policy` and preview allowlist (HTML/SVG/JS/XML are never rendered inline, preventing stored XSS).

---

## Folder Layout

```text
PocketVault-Windows/
├── .github/workflows/        # Automated tests (ci.yml) & Windows .exe release builder (release.yml)
├── app/                      # FastAPI web server, security, streaming, templates, static UI
├── host/                     # Windows Tkinter Host Control Panel & Setup Wizard
├── scripts/                  # PyInstaller .exe builder & safe updater
├── tests/                    # Automated pytest suite
├── bin/                      # Optional cloudflared.exe & ffmpeg.exe live here
├── config/                   # auth.json, settings.json, blocked_ips.json, access_requests.json (user data)
├── logs/                     # server.log, tunnel.log, audit.log, comments.json (user data)
├── storage/                  # Default shared files folder (user data)
├── Install.bat               # Beginner-friendly Windows installer + Desktop shortcut
├── Start-PocketVault.bat     # Standard launcher
├── Start-PocketVault.vbs     # Clean windowless launcher for Desktop shortcut
├── Update.bat                # Safe updater preserving config/, storage/, logs/, bin/
├── VERSION                   # Current app version
├── CHANGELOG.md              # Release history
└── README.md                 # This documentation
```

---

## Publishing on GitHub & Easy Future Updates

### Publishing This Project to GitHub
Everything needed for GitHub is already included (`DISCLAIMER.md`, `.gitignore`, `.gitattributes`, `CONTRIBUTING.md`, `SECURITY.md`, `.github/workflows/ci.yml`, `.github/workflows/release.yml`):
```bash
cd PocketVault-Windows
git init
git add .
git commit -m "Initial pocket-cloud Windows release"
git branch -M main
git remote add origin https://github.com/YOUR_USER/pocket-cloud.git
git push -u origin main
```
*(User folders `config/`, `storage/`, `logs/`, `run/`, `.venv/`, and `bin/*.exe` are automatically ignored by `.gitignore` so personal passwords and files are never uploaded!)*

### Publishing Future Updates (Automatic `.exe` Build)
1. Edit code, update `VERSION` (e.g. `3.2.1`), and add notes to `CHANGELOG.md`.
2. Commit, tag, and push:
   ```bash
   git add .
   git commit -m "Release v3.2.1"
   git tag v3.2.1
   git push origin main --tags
   ```
3. GitHub Actions automatically runs all tests on Windows and publishes **`pocket-cloud-windows-v3.2.1.zip`** (with a freshly built `PocketVault.exe`) to **GitHub Releases**!
4. Users can either run **`Update.bat`** (for git installs) or click **Check Updates** inside the Host Control Panel.

---

## Support, Disclaimer & Troubleshooting

- **Support & Security Contact:** `shoothk01@gmail.com`
- **Ownership & Self-Hosting Terms:** See [DISCLAIMER.md](DISCLAIMER.md). No open-source license is granted at this time. Provided **"AS IS"**; since you host this server on your own PC, you are solely responsible for your passwords, access approvals, shared content, network configuration, and lawful use, with no liability assumed by the maintainer.

- **"Windows protected your PC" popup:** This is normal for new free apps without an expensive paid corporate certificate. Click **More info → Run anyway** (or inspect and run `Install.bat` in Notepad if you prefer).
- **Windows Firewall popup in Wi-Fi mode:** Allow access on **Private networks** when Windows asks on your first Wi-Fi start so your phone on the same Wi-Fi can connect.
- **Phone shows certificate warning in Wi-Fi mode:** Because local Wi-Fi uses a self-signed certificate generated on your PC, tap **Advanced → Proceed** once in your phone browser. (Internet / Cloudflare mode has a trusted HTTPS certificate with no warning.)
- **Want to reset everything?** Stop the server, delete `config\auth.json` and `config\settings.json`, and reopen PocketVault to run the Setup Wizard again.
- **Running automated tests:**
  ```bash
  .venv\Scripts\pytest -v
  ```
