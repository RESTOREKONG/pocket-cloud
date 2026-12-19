<div align="center">

# pocket-cloud

**You own your server. You own your cloud storage & media.**

Turn your Windows or Linux PC into your own private cloud drive — store your files on your own hard drive and share them with your phone or friends using a private web link, with zero monthly fees.

![Platforms](https://img.shields.io/badge/Platforms-Windows%2010%2F11%20%7C%20Linux-2563eb?style=for-the-badge)
![Hosting](https://img.shields.io/badge/Self--Hosted-Your%20PC%2C%20Your%20Drive-0ea5e9?style=for-the-badge)
![Fees](https://img.shields.io/badge/Storage%20Fees-%240%20Forever-16a34a?style=for-the-badge)
![Build](https://img.shields.io/badge/Builds-Verified%20SHA256-0f172a?style=for-the-badge)

</div>

---

> ### Which one should I pick?
> **Not sure what to do? Pick the one that matches your computer:**
> - **On Windows?** Use **Easy Mouse Download (Way 1)** below — download one ZIP file, unzip it, and double-click `PocketVault.exe`. No Python or coding needed.
> - **On Linux?** Copy and paste the **1-Command Linux Installer** below — it sets up **both** the Desktop Window and Terminal modes automatically.

---

## What Do You Need Before Starting?

- **A Computer:** Any **Windows 10 / 11** PC or **Linux** PC (Ubuntu, Linux Mint, Debian, Fedora, etc.)
- **Free Disk Space:** About **150 MB** for the app itself, plus whatever space you want for your own photos, videos, and files
- **Other Devices:** Any phone, tablet, or laptop with a normal web browser (Chrome, Safari, Firefox, Edge — **nothing to install on your phone**)
- **Internet Connection?** **Not required** for Home Wi-Fi sharing! *(Only needed if you later turn on the optional "Share Over the Internet" mode at the bottom of this page.)*

---

## Why pocket-cloud?

- **You Own Your Server & Files:** Every photo, video, song, backup, and document stays right on your own hard drive (`storage/`) — never uploaded to someone else's cloud.
- **Home Wi-Fi Sharing (Works Even Offline):** Connect your phone or tablet to your PC over your home Wi-Fi at full local speed — great for backing up phone photos or watching movies at home with no internet needed.
- **Share Any Folder Anywhere:** When you want to reach your files away from home (or share a link with family/friends), switch on the optional web link mode with one click.
- **Simple Phone Pairing:** Scan the **QR code** right on your PC screen with your phone camera to open your private drive immediately.
- **Full Control Over Who Gets In:** Keep it strictly private with 1 account, add separate logins for family/friends, or let guests ask for access on the login page for your 1-click approval. You can also see active devices and disconnect them anytime.
- **Built-In Drive & Media Player:** Upload large files reliably, search across all folders, download entire folders as `.zip`, view photos/PDFs, and stream videos and music directly in the browser.

---

## See What You Get

<table>
  <tr>
    <td align="center" width="50%">
      <strong>Desktop Control Panel &amp; QR Code (Windows &amp; Linux)</strong><br>
      <img src="docs/screenshots/control-panel-qr.png" alt="Desktop Control Panel and Live QR Code" width="100%"><br>
      <sub>Start sharing with one click and scan the QR code with your phone camera.</sub>
    </td>
    <td align="center" width="50%">
      <strong>Your Cloud Drive &amp; File Browser</strong><br>
      <img src="docs/screenshots/web-drive.png" alt="Cloud Drive File Browser in Web Browser" width="100%"><br>
      <sub>Browse folders, upload from your phone, download ZIPs, and stream your own media.</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <strong>Private Login Page</strong><br>
      <img src="docs/screenshots/web-login.png" alt="Private Login Screen" width="100%"><br>
      <sub>Password-protected access with optional 1-click guest access requests.</sub>
    </td>
    <td align="center" width="50%">
      <strong>Linux Terminal Edition (Optional CLI)</strong><br>
      <img src="docs/screenshots/linux-terminal.png" alt="Linux Terminal Edition with QR Code" width="100%"><br>
      <sub>Same server, same QR code, and full controls right inside Terminal.</sub>
    </td>
  </tr>
</table>

---

## Step-by-Step Installation Guide

> **New to GitHub?** You do **not** need a GitHub account or coding experience. Pick **Windows** or **Linux** below and follow the steps in order.

### Windows Installation

#### Way 1: Easy Mouse Download (Recommended — No Commands, No Python)
1. Click **[Releases](https://github.com/RESTOREKONG/pocket-cloud/releases/latest)** *(also shown on the right side of this GitHub page — do **not** click the green `Code` button unless you want raw source files)*.
2. Click **`pocket-cloud-windows-v3.2.0.zip`** (or the newest `.zip` file) to download it.
3. Open your **Downloads** folder, **right-click** the `.zip` file → click **Extract All...** → click **Extract**.
4. Open the extracted folder and double-click **`PocketVault.exe`**.

> **Good to know before opening:** The very first time you open `PocketVault.exe`, Windows may show a message saying *"Windows protected your PC"*. **This is completely normal for new free apps** that haven't bought an expensive corporate certificate from Microsoft yet. Simply click **More info**, then **Run anyway**. *(Every script and file in this project is also available in plain text right here in this repository so anyone can inspect how it works.)*

#### Way 2: 1-Command Installer (Command Prompt)
1. Hold **`Windows Key + R`**, type **`cmd`**, and press **Enter**.
2. Paste this line into the window and press **Enter**:
   ```bat
   curl -fsSL https://raw.githubusercontent.com/RESTOREKONG/pocket-cloud/main/install-windows.bat -o "%TEMP%\install-pocket-cloud.bat" && "%TEMP%\install-pocket-cloud.bat"
   ```
   It downloads the latest Windows app into `C:\Users\<YourName>\pocket-cloud`, creates a **`pocket-cloud`** shortcut on your Desktop, and opens it automatically.

#### Way 3: Run from Source Files (`Install.bat` — For Inspecting Everything First)
1. Install **Python 3.10+** from [python.org](https://www.python.org/downloads/) *(check **"Add python.exe to PATH"** on the first screen)*.
2. Click **`Code` → Download ZIP** above, extract it, open `pocket-cloud-windows/`, and double-click **`Install.bat`**.

Full Windows details: [`pocket-cloud-windows/README.md`](pocket-cloud-windows/README.md)

---

### Linux Installation

Works on **Ubuntu, Linux Mint, Debian, Pop!_OS, Fedora**, and most Linux systems.

1. **Open Terminal:** Press **`Ctrl + Alt + T`** (or open **Terminal** from your app menu).
2. **Install the required system tools once** *(enter your Linux password when asked — nothing shows while typing, just press Enter)*:
   - **Ubuntu / Debian / Linux Mint / Pop!_OS:**
     ```bash
     sudo apt update && sudo apt install -y curl python3 python3-venv python3-tk bubblewrap
     ```
   - **Fedora:**
     ```bash
     sudo dnf install -y curl python3 python3-tkinter bubblewrap
     ```
3. **Run the 1-Command Installer:**
   ```bash
   curl -fsSL https://raw.githubusercontent.com/RESTOREKONG/pocket-cloud/main/install-linux.sh | bash
   ```
   - It installs into `~/pocket-cloud` and asks two simple `y/N` questions:
     - **`Download official cloudflared? [y/N]`** → Press **Enter** if you only need Home Wi-Fi *(or type **`y`** + Enter if you also want optional Internet sharing later)*.
     - **`Create a Desktop shortcut? [y/N]`** → Type **`y`** + Enter for a Desktop icon.
   - *(Prefer downloading manually without `curl`? Grab **`pocket-cloud-linux-v3.2.0.tar.gz`** from [Releases](https://github.com/RESTOREKONG/pocket-cloud/releases/latest), extract to `~/pocket-cloud`, and run `./install.sh`.)*
4. **How to start it anytime on Linux:**
   - **Desktop Window (Just like Windows):** `cd ~/pocket-cloud && ./start-ui.sh` *(or double-click the Desktop icon)*
   - **Terminal Mode:** `cd ~/pocket-cloud && ./start.sh --wifi` *(Home Wi-Fi)* or `./start.sh` *(Internet mode)* • `./stop.sh` to stop.

Full Linux details: [`pocket-cloud-linux/README.md`](pocket-cloud-linux/README.md)

---

## First-Time 4-Step Setup (Windows & Linux)

When you open the app the first time, a simple **4-step Setup Wizard** walks you through:

<p align="center">
  <img src="docs/screenshots/setup-wizard.png" alt="4-Step Guided Setup Wizard" width="560">
</p>

1. **Step 1 — Tool Check:** Click **Next** *(only install the optional internet tool if you want to reach your files outside your home Wi-Fi)*.
2. **Step 2 — Create Your Login Account:** Pick a username (e.g. `admin`) and a strong password (10+ characters) so only you and people you approve can open your drive.
3. **Step 3 — Choose Your Folder:** Keep the default `storage/` folder or click **Browse...** to select any folder or hard drive you want to share. Leave **Free Random Link** selected and click **Next**.
4. **Step 4 — Finish & Connect Your Phone:**
   - Click **Start Local Wi-Fi (HTTPS)** inside the Control Panel.
   - Open your phone's camera, scan the **QR Code** on the right side of the window, log in, and start uploading or viewing your files!

---

## Something Went Wrong? (Common Fixes)

- **My phone won't load the Home Wi-Fi link:**
  1. Make sure your phone and PC are on the **exact same Wi-Fi network** (not mobile data or a "Guest" Wi-Fi).
  2. If Windows popped up a **Windows Defender Firewall** question when you started Wi-Fi mode, check **Private networks** and click **Allow access**.
- **My phone browser says *"Your connection is not private"* in Home Wi-Fi mode:**
  - That is completely normal on local Home Wi-Fi because your PC generated its own private local certificate with no internet needed. Tap **Advanced** → **Proceed / Continue** once on your phone. *(Internet mode uses a standard trusted web address with no warning.)*
- **The optional Internet link shows an error right after starting:**
  - When turning on Internet sharing for the first time, registering the web link can take **5–10 minutes**. Wait a few minutes and refresh, or use **Home Wi-Fi** mode immediately.
- **I forgot my password or want to redo setup:**
  - Stop the server, delete `config/auth.json` and `config/settings.json` inside your `pocket-cloud` folder *(your saved files in `storage/` will **not** be deleted!)*, and reopen the app to run the Setup Wizard again.

---

## Share Over the Internet Anywhere (Cloudflare — Optional, Advanced)

> Most beginners only need **Home Wi-Fi** mode above. If you also want to reach your PC's files from mobile data or another city, you can enable Internet sharing anytime:

1. In Setup Step 1 (or **Domain & Settings**), install the official **Cloudflare Tool (`cloudflared`)** — it downloads straight from Cloudflare's official GitHub Releases after asking your permission.
2. On the **Dashboard & QR** tab, click **Start Internet Link (Cloudflare)** to generate an encrypted `https://...trycloudflare.com` link with **zero router port-forwarding**.
   - *Note: Initial link registration and DNS propagation may take **5–10 minutes** before the public web link becomes reachable.*
3. **Want to use your own domain name?** In **Domain & Settings** (or Wizard Step 3), select **Use My Own Domain**, enter your URL (e.g. `https://files.yourdomain.com`) + your **Cloudflare Tunnel Token**, and click **Custom Domain Guide** for step-by-step instructions (works with any domain registrar).

---

## Under the Hood (Technical Details & Security)

For technical users and reviewers checking how **pocket-cloud** works:

- **Plain-Text & Inspectable:** `Install.bat`, `install.sh`, `install-linux.sh`, `install-windows.bat`, `app/`, and `host/` are all readable plain text. Nothing modifies Windows Registry startup keys or installs hidden background services.
- **Verifiable Releases:** Every tagged GitHub Release is built cleanly via GitHub Actions and includes `SHA256SUMS.txt`.
- **Hardened FastAPI Backend:**
  - `scrypt` salted password hashing (`N=16384, r=8, p=1`) — plaintext passwords are never stored (including pending guest access requests).
  - Signed `HttpOnly`, `SameSite=Lax` session cookies (`Secure` over HTTPS) + `X-CSRF-Token` verification on state-changing routes.
  - Per-IP login rate limiting, lockout, and global circuit breaker.
  - Strict `PathSandbox` blocking `..` traversal and symlink escapes inside `storage/`.
  - Strict Content Security Policy (`default-src 'self'`, no `'unsafe-inline'`) and safe preview allowlist excluding HTML/SVG/JS/XML.
  - **Linux OS Sandbox:** Both Linux editions run the web server inside **Bubblewrap (`bwrap`)** (`--unshare-all --cap-drop ALL --clearenv`) with `app/` and `config/` mounted read-only.
  - Rename and web-based file delete are omitted by design for data safety.

See [SECURITY.md](SECURITY.md) for reporting guidelines.

---

## Repository Layout

```text
pocket-cloud/
├── .github/workflows/        # Automated Windows & Linux CI tests + Release ZIP/TAR/SHA256 builder
├── docs/screenshots/         # Preview screenshots shown above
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
