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

## Beginner's Step-by-Step Installation Guide

> **New to GitHub?** You do **not** need a GitHub account or coding experience to install **pocket-cloud**. Pick **Windows** or **Linux** below and follow the steps in order.

---

### Windows Installation (Step-by-Step)

#### Way 1: Fastest Install (Copy & Paste 1 Command — No Python Needed)
1. Hold **`Windows Key + R`** on your keyboard, type **`cmd`**, and press **Enter** *(this opens the black Command Prompt window)*.
2. Copy this entire line, **right-click** inside the black window to paste it, and press **Enter**:
   ```bat
   curl -fsSL https://raw.githubusercontent.com/RESTOREKONG/pocket-cloud/main/install-windows.bat -o "%TEMP%\install-pocket-cloud.bat" && "%TEMP%\install-pocket-cloud.bat"
   ```
3. Wait a moment — it automatically downloads the latest Windows app into `C:\Users\<YourName>\pocket-cloud`, creates a **`pocket-cloud`** shortcut on your Desktop, and opens it for you!

#### Way 2: Point & Click Download from GitHub (No Commands, No Python Needed)
1. Look on the **right side** of this GitHub page and click **[Releases](https://github.com/RESTOREKONG/pocket-cloud/releases/latest)** *(do **not** click the green `Code` button unless you want raw source files)*.
2. Click **`pocket-cloud-windows-v3.2.0.zip`** (or the newest `pocket-cloud-windows-*.zip`) to download it.
3. Open your **Downloads** folder, **right-click** the downloaded `.zip` file → click **Extract All...** → click **Extract**.
4. Open the extracted folder and double-click **`PocketVault.exe`**.

#### Way 3: Run from Source Code (`Install.bat` — If You Prefer Inspecting All Scripts)
1. Install **Python 3.10+** from [python.org](https://www.python.org/downloads/) — on the first installer screen, **check the box `"Add python.exe to PATH"`**.
2. Click the green **`Code`** button above → **Download ZIP**, extract it, open `pocket-cloud-windows/`, and double-click **`Install.bat`**.

#### Normal Windows Popups (Do Not Worry!)
- **Blue box *"Windows protected your PC"*:** Windows shows this for new independent apps that don't have a paid corporate certificate. Click **`More info`** → click **`Run anyway`**.
- **Windows Firewall popup:** When starting **Local Wi-Fi** mode, check **`Private networks`** and click **`Allow access`** so your phone on the same Wi-Fi can connect to your PC.

Full Windows guide: [`pocket-cloud-windows/README.md`](pocket-cloud-windows/README.md)

---

### Linux Installation (Step-by-Step)

Works on **Ubuntu, Linux Mint, Debian, Pop!_OS, Fedora**, and most Linux distros.

#### Step 1: Open Terminal
Press **`Ctrl + Alt + T`** on your keyboard (or open **Terminal** from your application menu).

#### Step 2: Install One-Time Required System Packages
Copy & paste the command for your Linux system and press **Enter** *(enter your Linux login password when asked — nothing shows while typing, just press Enter)*:
- **Ubuntu / Debian / Linux Mint / Pop!_OS:**
  ```bash
  sudo apt update && sudo apt install -y curl python3 python3-venv python3-tk bubblewrap
  ```
- **Fedora:**
  ```bash
  sudo dnf install -y curl python3 python3-tkinter bubblewrap
  ```

#### Step 3: Download & Install (Pick Option A or Option B)
- **Option A — Fastest One-Line `curl` Install (Recommended):**
  Paste this command into Terminal and press **Enter**:
  ```bash
  curl -fsSL https://raw.githubusercontent.com/RESTOREKONG/pocket-cloud/main/install-linux.sh | bash
  ```
  It downloads the latest Linux release into `~/pocket-cloud` and asks two simple **`y/N`** questions:
  1. **`Download official cloudflared? [y/N]`** → Type **`y`** and press **Enter** if you want to reach your files from anywhere over the internet *(or just press Enter if you only want Home Wi-Fi)*.
  2. **`Create a Desktop shortcut? [y/N]`** → Type **`y`** and press **Enter** to add a **PocketVault** icon to your Desktop.

- **Option B — Download Manually from GitHub Releases:**
  1. Click **[Releases](https://github.com/RESTOREKONG/pocket-cloud/releases/latest)** on the right side of GitHub and download **`pocket-cloud-linux-v3.2.0.tar.gz`**.
  2. Run these commands in Terminal:
     ```bash
     mkdir -p ~/pocket-cloud
     tar -xzf ~/Downloads/pocket-cloud-linux-*.tar.gz -C ~/pocket-cloud --strip-components=1
     cd ~/pocket-cloud
     ./install.sh
     ```

#### Step 4: How to Start pocket-cloud Anytime on Linux
- **With a Window (Buttons + QR Code on Screen, just like Windows):**
  ```bash
  cd ~/pocket-cloud && ./start-ui.sh
  ```
  *(Or double-click the **PocketVault** icon on your Desktop.)*
- **In Terminal Only (No Window):**
  - Internet link from anywhere: `cd ~/pocket-cloud && ./start.sh`
  - Offline Home Wi-Fi mode: `cd ~/pocket-cloud && ./start.sh --wifi`
  - Manage users/requests: `./users.sh` | Live devices: `./devices.sh` | Stop server: `./stop.sh`

Full Linux guide: [`pocket-cloud-linux/README.md`](pocket-cloud-linux/README.md)

---

### First-Time 4-Step Setup (Same on Windows & Linux)

When you open the app for the very first time, a friendly **4-Step Setup Wizard** appears:
1. **Step 1 — Tool Check:** Click **"Install Official Cloudflare Tool (Optional)"** if you want Internet sharing *(or skip it to use offline Home Wi-Fi)*. Click **Next**.
2. **Step 2 — Create Your Login Account:** Pick a username (e.g. `admin`) and a strong password (10+ characters) so strangers cannot access your files. Click **Next**.
3. **Step 3 — Pick Your Storage Folder:** Keep the default `storage/` folder or click **Browse...** to choose any folder/drive on your PC. Leave **"Free Random Link"** selected unless you own a domain name. Click **Next**.
4. **Step 4 — Finish & Connect Your Phone:** Click **Finish Setup**. Inside the Control Panel, click **Start Internet Link (Cloudflare)** *(to access anywhere)* or **Start Local Wi-Fi (HTTPS)** *(to share offline on home Wi-Fi)* — then scan the **QR Code** with your phone camera and log in!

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
