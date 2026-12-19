"""Modern Tkinter Host Control Panel & Guided First-Run Wizard for PocketVault Windows."""

from __future__ import annotations

import os
import shutil
import subprocess
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from app.config import HostSettings
from app.qr import get_qr_matrix
from app.setup_auth import validate_password, validate_username
from host.controller import HostController

BG = "#0b1120"
SURFACE = "#111827"
SURFACE_2 = "#1e293b"
TEXT = "#f8fafc"
MUTED = "#94a3b8"
ACCENT = "#3b82f6"
SUCCESS = "#22c55e"
DANGER = "#ef4444"
BORDER = "#334155"


def open_folder_in_os(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        os.startfile(str(path))  # type: ignore[attr-defined]
    elif shutil.which("xdg-open"):
        subprocess.Popen(["xdg-open", str(path)])


def apply_dark_theme(root: tk.Misc) -> None:
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    style.configure(".", background=BG, foreground=TEXT, fieldbackground=SURFACE_2, bordercolor=BORDER)
    style.configure("TFrame", background=BG)
    style.configure("Card.TFrame", background=SURFACE)
    style.configure("TLabel", background=BG, foreground=TEXT, font=("Segoe UI", 10))
    style.configure("Card.TLabel", background=SURFACE, foreground=TEXT, font=("Segoe UI", 10))
    style.configure("Title.TLabel", background=BG, foreground=TEXT, font=("Segoe UI", 15, "bold"))
    style.configure("Sub.TLabel", background=BG, foreground=MUTED, font=("Segoe UI", 9))
    style.configure("CardSub.TLabel", background=SURFACE, foreground=MUTED, font=("Segoe UI", 9))
    style.configure("TButton", background=SURFACE_2, foreground=TEXT, padding=(10, 6), font=("Segoe UI", 9, "bold"))
    style.map("TButton", background=[("active", "#2b3b55")])
    style.configure("Primary.TButton", background=ACCENT, foreground="#ffffff", padding=(12, 7), font=("Segoe UI", 9, "bold"))
    style.map("Primary.TButton", background=[("active", "#2563eb")])
    style.configure("Danger.TButton", background=DANGER, foreground="#ffffff", padding=(10, 6), font=("Segoe UI", 9, "bold"))
    style.map("Danger.TButton", background=[("active", "#dc2626")])
    style.configure("TNotebook", background=BG, borderwidth=0)
    style.configure("TNotebook.Tab", background=SURFACE, foreground=MUTED, padding=(14, 7), font=("Segoe UI", 9, "bold"))
    style.map("TNotebook.Tab", background=[("selected", SURFACE_2)], foreground=[("selected", TEXT)])
    style.configure("Treeview", background=SURFACE, foreground=TEXT, fieldbackground=SURFACE, rowheight=26, font=("Segoe UI", 9))
    style.configure("Treeview.Heading", background=SURFACE_2, foreground=TEXT, font=("Segoe UI", 9, "bold"))
    style.configure("TCheckbutton", background=SURFACE, foreground=TEXT, font=("Segoe UI", 9))
    style.configure("TRadiobutton", background=SURFACE, foreground=TEXT, font=("Segoe UI", 9))
    style.configure("TEntry", fieldbackground=SURFACE_2, foreground=TEXT, insertcolor=TEXT)
    style.map("TEntry", fieldbackground=[("disabled", "#0f172a")], foreground=[("disabled", MUTED)])


def show_domain_guide_dialog(parent: tk.Misc) -> None:
    win = tk.Toplevel(parent)
    win.title("Custom Domain Setup Guide (Cloudflare Tunnel)")
    win.geometry("620x480")
    win.configure(bg=BG)
    win.transient(parent)

    txt = tk.Text(win, wrap="word", bg=SURFACE, fg=TEXT, font=("Segoe UI", 10), padx=16, pady=14, relief="flat")
    txt.pack(fill="both", expand=True, padx=14, pady=(14, 8))
    txt.insert(
        "1.0",
        "How to Use Your Own Domain (Works with Any Domain Registrar)\n"
        "================================================================\n\n"
        "You do NOT need to buy a new domain or pay to transfer it!\n\n"
        "Step 1 — Connect your domain to Cloudflare DNS (Free Plan):\n"
        "  1. Create a free account at https://dash.cloudflare.com\n"
        "  2. Click 'Add a domain' and type your domain (e.g. yourdomain.com).\n"
        "  3. Cloudflare gives you 2 Nameserver addresses.\n"
        "  4. Sign in to the website where you bought your domain (your domain\n"
        "     registrar), open DNS / Nameservers, and replace them with Cloudflare's 2 addresses.\n"
        "  5. Wait ~5-15 minutes until Cloudflare says your site is Active.\n\n"
        "Step 2 — Create Your Tunnel Token:\n"
        "  1. In Cloudflare Dashboard, open Zero Trust -> Networks -> Tunnels.\n"
        "  2. Click 'Create a tunnel' -> choose Cloudflared -> name it 'pocketvault'.\n"
        "  3. Copy the long secret Tunnel Token (starts with eyJ...).\n"
        "  4. Under 'Public Hostname', add e.g.:\n"
        "       Subdomain: files   |  Domain: yourdomain.com\n"
        "       Service:   HTTP    |  URL: 127.0.0.1:8765\n\n"
        "Step 3 — Enter Both Fields in PocketVault:\n"
        "  - Select 'Use My Own Domain'\n"
        "  - Domain URL:   https://files.yourdomain.com\n"
        "  - Tunnel Token: paste the eyJ... token -> Save.\n"
        "  - No router port forwarding or manual SSL certificates needed!\n",
    )
    txt.configure(state="disabled")
    ttk.Button(win, text="Close", command=win.destroy).pack(pady=(0, 12))


class SetupWizard(tk.Toplevel):
    """Step-by-step guided setup wizard for first-time Windows users."""

    def __init__(self, parent: tk.Misc, controller: HostController, on_complete: callable) -> None:
        super().__init__(parent)
        self.controller = controller
        self.on_complete = on_complete
        self.title("PocketVault Setup Wizard")
        self.geometry("640x580")
        self.resizable(False, False)
        self.configure(bg=BG)
        self.grab_set()

        self.step = 0
        self.settings = controller.get_settings()

        self.header_lbl = ttk.Label(self, text="Welcome to PocketVault", style="Title.TLabel")
        self.header_lbl.pack(anchor="w", padx=22, pady=(18, 2))
        self.sub_lbl = ttk.Label(self, text="Step 1 of 4", style="Sub.TLabel")
        self.sub_lbl.pack(anchor="w", padx=22, pady=(0, 12))

        self.body_frame = ttk.Frame(self, style="Card.TFrame", padding=18)
        self.body_frame.pack(fill="both", expand=True, padx=22, pady=(0, 14))

        nav = ttk.Frame(self)
        nav.pack(fill="x", padx=22, pady=(0, 18))
        self.back_btn = ttk.Button(nav, text="Back", command=self._prev_step)
        self.back_btn.pack(side="left")
        self.next_btn = ttk.Button(nav, text="Next", style="Primary.TButton", command=self._next_step)
        self.next_btn.pack(side="right")

        # Form variables
        existing_users = controller.get_users()
        self.var_user = tk.StringVar(value=existing_users[0]["username"] if existing_users else "admin")
        self.var_pw1 = tk.StringVar()
        self.var_pw2 = tk.StringVar()
        self.var_storage = tk.StringVar(value=str(controller.get_storage_dir()))
        self.var_domain_mode = tk.StringVar(value="custom" if self.settings.custom_domain_enabled else "quick")
        self.var_domain_url = tk.StringVar(value=self.settings.custom_domain_url)
        self.var_tunnel_token = tk.StringVar(value=self.settings.cloudflare_tunnel_token)
        self.var_allow_req = tk.BooleanVar(value=self.settings.allow_access_requests)
        self.cf_status_var = tk.StringVar()
        self._refresh_tool_labels()

        self._render_step()

    def _refresh_tool_labels(self) -> None:
        cf = self.controller.find_cloudflared()
        ff = self.controller.find_ffmpeg()
        cf_txt = f"Installed ({cf.name})" if cf else "Not installed yet (needed only for Internet link)"
        ff_txt = f"Installed ({ff.name})" if ff else "Optional — not found (MP4/MOV play without it)"
        self.cf_status_var.set(f"Cloudflare Tunnel tool: {cf_txt}\nFFmpeg video converter: {ff_txt}")

    def _clear_body(self) -> None:
        for child in self.body_frame.winfo_children():
            child.destroy()

    def _render_step(self) -> None:
        self._clear_body()
        self.back_btn.configure(state="normal" if self.step > 0 else "disabled")

        if self.step == 0:
            self.header_lbl.configure(text="Step 1: Welcome & Quick Check")
            self.sub_lbl.configure(text="PocketVault lets you access, upload, and stream your computer's files from your phone.")
            ttk.Label(
                self.body_frame,
                text=(
                    "Everything runs privately on your computer — no monthly fees and no cloud lock-in.\n\n"
                    "Let's check your optional tools:"
                ),
                style="Card.TLabel",
                wraplength=540,
            ).pack(anchor="w", pady=(0, 10))
            ttk.Label(self.body_frame, textvariable=self.cf_status_var, style="CardSub.TLabel").pack(anchor="w", pady=(0, 12))

            btn_row = ttk.Frame(self.body_frame, style="Card.TFrame")
            btn_row.pack(anchor="w", pady=(0, 10))
            self.dl_btn = ttk.Button(btn_row, text="Install Official Cloudflare Tool (Optional)", command=self._download_cf)
            self.dl_btn.pack(side="left")
            ttk.Label(
                self.body_frame,
                text="Source: Official github.com/cloudflare/cloudflared release.\nYou can also skip this and use Local Wi-Fi mode without internet.",
                style="CardSub.TLabel",
            ).pack(anchor="w", pady=(4, 0))
            self.next_btn.configure(text="Next ->")

        elif self.step == 1:
            self.header_lbl.configure(text="Step 2: Create Your Host Account")
            self.sub_lbl.configure(text="Set your username and password for signing in from your phone or browser.")
            has_existing = self.controller.has_users()
            if has_existing:
                ttk.Label(
                    self.body_frame,
                    text="An account already exists. Leave the password fields blank to keep your current password, or enter a new one to update it.",
                    style="CardSub.TLabel",
                    wraplength=540,
                ).pack(anchor="w", pady=(0, 10))
            ttk.Label(self.body_frame, text="Username:", style="Card.TLabel").pack(anchor="w")
            ttk.Entry(self.body_frame, textvariable=self.var_user, width=40).pack(anchor="w", pady=(2, 10))
            ttk.Label(self.body_frame, text="Password (at least 10 characters):", style="Card.TLabel").pack(anchor="w")
            ttk.Entry(self.body_frame, textvariable=self.var_pw1, show="*", width=40).pack(anchor="w", pady=(2, 10))
            ttk.Label(self.body_frame, text="Confirm Password:", style="Card.TLabel").pack(anchor="w")
            ttk.Entry(self.body_frame, textvariable=self.var_pw2, show="*", width=40).pack(anchor="w", pady=(2, 10))
            ttk.Checkbutton(
                self.body_frame,
                text="Allow guests to send 'Request Access' from the web login page (requires your approval)",
                variable=self.var_allow_req,
            ).pack(anchor="w", pady=(6, 0))
            self.next_btn.configure(text="Next ->")

        elif self.step == 2:
            self.header_lbl.configure(text="Step 3: Storage Folder & Domain (Optional)")
            self.sub_lbl.configure(text="Choose where shared files live and whether you want a custom domain.")
            ttk.Label(self.body_frame, text="Shared Files Folder (storage):", style="Card.TLabel").pack(anchor="w")
            srow = ttk.Frame(self.body_frame, style="Card.TFrame")
            srow.pack(fill="x", pady=(2, 12))
            ttk.Entry(srow, textvariable=self.var_storage).pack(side="left", fill="x", expand=True)
            ttk.Button(srow, text="Browse...", command=self._browse_storage).pack(side="left", padx=(6, 0))

            ttk.Label(self.body_frame, text="Internet Link Option:", style="Card.TLabel").pack(anchor="w", pady=(2, 4))
            ttk.Radiobutton(
                self.body_frame,
                text="Free Random Link (No domain needed — instant trycloudflare.com link)",
                variable=self.var_domain_mode,
                value="quick",
                command=self._sync_domain_fields,
            ).pack(anchor="w")
            ttk.Radiobutton(
                self.body_frame,
                text="Use My Own Domain (Connect any domain you already own via Cloudflare Tunnel)",
                variable=self.var_domain_mode,
                value="custom",
                command=self._sync_domain_fields,
            ).pack(anchor="w", pady=(2, 8))

            ttk.Label(self.body_frame, text="Your Web Address / Domain URL (only if using your own domain):", style="Card.TLabel").pack(anchor="w")
            self.wiz_domain_entry = ttk.Entry(self.body_frame, textvariable=self.var_domain_url, width=52)
            self.wiz_domain_entry.pack(anchor="w", pady=(2, 1))
            ttk.Label(
                self.body_frame,
                text="Example: https://files.yourdomain.com (the web address you will open on your phone)",
                style="CardSub.TLabel",
            ).pack(anchor="w", pady=(0, 8))

            ttk.Label(self.body_frame, text="Cloudflare Tunnel Token (only if using your own domain):", style="Card.TLabel").pack(anchor="w")
            self.wiz_token_entry = ttk.Entry(self.body_frame, textvariable=self.var_tunnel_token, show="*", width=52)
            self.wiz_token_entry.pack(anchor="w", pady=(2, 1))
            ttk.Label(
                self.body_frame,
                text="Paste the secret token (starts with eyJ...) from Cloudflare Zero Trust -> Networks -> Tunnels",
                style="CardSub.TLabel",
            ).pack(anchor="w", pady=(0, 10))

            ttk.Button(self.body_frame, text="How to Connect Any Custom Domain?", command=lambda: show_domain_guide_dialog(self)).pack(anchor="w")
            self._sync_domain_fields()
            self.next_btn.configure(text="Next ->")

        elif self.step == 3:
            self.header_lbl.configure(text="Step 4: Ready to Go!")
            self.sub_lbl.configure(text="Review your setup and click Finish to open the PocketVault Control Panel.")
            domain_summary = (
                f"Custom Domain ({self.var_domain_url.get().strip()})"
                if self.var_domain_mode.get() == "custom" and self.var_domain_url.get().strip()
                else "Free Quick Link (automatic)"
            )
            summary = (
                f"Account: {self.var_user.get().strip()}\n"
                f"Guest Access Requests: {'Enabled (requires your approval)' if self.var_allow_req.get() else 'Disabled'}\n"
                f"Storage Folder: {self.var_storage.get().strip()}\n"
                f"Internet Link: {domain_summary}\n\n"
                "You can change any of these settings, add more users, or switch modes anytime inside the Control Panel."
            )
            ttk.Label(self.body_frame, text=summary, style="Card.TLabel", wraplength=540).pack(anchor="w")
            self.next_btn.configure(text="Finish Setup")

    def _sync_domain_fields(self) -> None:
        state = "normal" if self.var_domain_mode.get() == "custom" else "disabled"
        if hasattr(self, "wiz_domain_entry"):
            self.wiz_domain_entry.configure(state=state)
        if hasattr(self, "wiz_token_entry"):
            self.wiz_token_entry.configure(state=state)

    def _browse_storage(self) -> None:
        chosen = filedialog.askdirectory(initialdir=self.var_storage.get() or str(self.controller.base_dir))
        if chosen:
            self.var_storage.set(chosen)

    def _download_cf(self) -> None:
        if not messagebox.askyesno(
            "Download Official Cloudflare Tool",
            "This will download cloudflared directly from Cloudflare's official GitHub releases:\n"
            "https://github.com/cloudflare/cloudflared/releases\n\nContinue?",
            parent=self,
        ):
            return
        self.dl_btn.configure(state="disabled", text="Downloading...")

        def _worker() -> None:
            try:
                self.controller.download_cloudflared()
                self.after(0, lambda: self._on_cf_done(None))
            except Exception as exc:
                self.after(0, lambda e=exc: self._on_cf_done(str(e)))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_cf_done(self, err: str | None) -> None:
        if not self.winfo_exists():
            return
        self.dl_btn.configure(state="normal", text="Install Official Cloudflare Tool (Optional)")
        self._refresh_tool_labels()
        if err:
            messagebox.showerror("Download Failed", err, parent=self)
        else:
            messagebox.showinfo("Installed", "cloudflared was installed into bin/ successfully.", parent=self)

    def _prev_step(self) -> None:
        if self.step > 0:
            self.step -= 1
            self._render_step()

    def _next_step(self) -> None:
        if self.step == 1:
            uname = self.var_user.get().strip()
            pw1 = self.var_pw1.get()
            pw2 = self.var_pw2.get()
            try:
                validate_username(uname)
            except ValueError as exc:
                messagebox.showerror("Invalid Username", str(exc), parent=self)
                return
            if not self.controller.has_users() or pw1 or pw2:
                try:
                    validate_password(pw1, uname)
                except ValueError as exc:
                    messagebox.showerror("Weak Password", str(exc), parent=self)
                    return
                if pw1 != pw2:
                    messagebox.showerror("Password Mismatch", "Passwords did not match.", parent=self)
                    return

        if self.step == 2:
            if self.var_domain_mode.get() == "custom":
                if not self.var_domain_url.get().strip() or not self.var_tunnel_token.get().strip():
                    messagebox.showerror(
                        "Custom Domain Details Needed",
                        "Enter both your Domain URL and Cloudflare Tunnel Token, or switch back to Free Random Link.",
                        parent=self,
                    )
                    return

        if self.step < 3:
            self.step += 1
            self._render_step()
            return

        # Save everything on Finish
        try:
            uname = self.var_user.get().strip()
            pw1 = self.var_pw1.get()
            if not self.controller.has_users() or pw1:
                self.controller.upsert_user(uname, pw1, role="admin")

            storage_path = Path(self.var_storage.get().strip()).expanduser().resolve()
            storage_path.mkdir(parents=True, exist_ok=True)

            s = self.controller.get_settings()
            s.storage_dir = str(storage_path)
            s.allow_access_requests = bool(self.var_allow_req.get())
            s.custom_domain_enabled = self.var_domain_mode.get() == "custom"
            s.custom_domain_url = self.var_domain_url.get().strip()
            s.cloudflare_tunnel_token = self.var_tunnel_token.get().strip()
            s.setup_completed = True
            self.controller.save_settings(s)
        except Exception as exc:
            messagebox.showerror("Setup Error", str(exc), parent=self)
            return

        self.destroy()
        self.on_complete()


class PocketVaultHostApp(tk.Tk):
    """Main Windows Host Control Panel containing every feature to run & manage PocketVault."""

    def __init__(self, controller: HostController, *, force_wizard: bool = False) -> None:
        super().__init__()
        self.controller = controller
        self.title("PocketVault — Host Control Panel")
        self.geometry("940x680")
        self.minsize(820, 600)
        self.configure(bg=BG)
        apply_dark_theme(self)

        self._qr_last_url = ""
        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        settings = self.controller.get_settings()
        if force_wizard or not self.controller.has_users() or not settings.setup_completed:
            self.after(150, self.open_wizard)

        self._refresh_all()
        self.after(2500, self._poll_loop)

    def _build_ui(self) -> None:
        # Top Header
        top = ttk.Frame(self, padding=(16, 12))
        top.pack(fill="x")
        left_top = ttk.Frame(top)
        left_top.pack(side="left")
        ttk.Label(left_top, text="PocketVault Host Control Panel", style="Title.TLabel").pack(anchor="w")
        self.header_sub = ttk.Label(left_top, text="Personal Cloud & Media Streaming Server", style="Sub.TLabel")
        self.header_sub.pack(anchor="w")

        right_top = ttk.Frame(top)
        right_top.pack(side="right")
        self.status_badge = tk.Label(
            right_top,
            text="  STOPPED  ",
            bg="#334155",
            fg="#f8fafc",
            font=("Segoe UI", 9, "bold"),
            padx=8,
            pady=4,
        )
        self.status_badge.pack(side="left", padx=(0, 8))
        ttk.Button(right_top, text="Setup Wizard", command=self.open_wizard).pack(side="left", padx=(0, 6))
        ttk.Button(right_top, text="Check Updates", command=self._check_updates).pack(side="left")

        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=16, pady=(0, 14))

        self.tab_dash = ttk.Frame(self.notebook, padding=14)
        self.tab_users = ttk.Frame(self.notebook, padding=14)
        self.tab_devices = ttk.Frame(self.notebook, padding=14)
        self.tab_settings = ttk.Frame(self.notebook, padding=14)
        self.tab_logs = ttk.Frame(self.notebook, padding=14)

        self.notebook.add(self.tab_dash, text="  Dashboard & QR  ")
        self.notebook.add(self.tab_users, text="  Users & Requests  ")
        self.notebook.add(self.tab_devices, text="  Devices & Blocklist  ")
        self.notebook.add(self.tab_settings, text="  Domain & Settings  ")
        self.notebook.add(self.tab_logs, text="  Logs & Audit  ")

        self._build_dashboard_tab()
        self._build_users_tab()
        self._build_devices_tab()
        self._build_settings_tab()
        self._build_logs_tab()

    # ------------------------------------------------------------------
    # Tab 1: Dashboard & QR
    # ------------------------------------------------------------------
    def _build_dashboard_tab(self) -> None:
        ctrl_card = ttk.Frame(self.tab_dash, style="Card.TFrame", padding=14)
        ctrl_card.pack(fill="x", pady=(0, 12))
        ttk.Label(ctrl_card, text="Server Controls", style="Card.TLabel", font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(0, 8))

        btn_row = ttk.Frame(ctrl_card, style="Card.TFrame")
        btn_row.pack(fill="x")
        self.btn_start_tunnel = ttk.Button(btn_row, text="Start Internet Link (Cloudflare)", style="Primary.TButton", command=lambda: self._start_mode("tunnel"))
        self.btn_start_tunnel.pack(side="left", padx=(0, 8))
        self.btn_start_wifi = ttk.Button(btn_row, text="Start Local Wi-Fi (HTTPS)", command=lambda: self._start_mode("wifi"))
        self.btn_start_wifi.pack(side="left", padx=(0, 8))
        self.btn_start_local = ttk.Button(btn_row, text="Start This PC Only", command=lambda: self._start_mode("local"))
        self.btn_start_local.pack(side="left", padx=(0, 8))
        self.btn_stop = ttk.Button(btn_row, text="Stop Server", style="Danger.TButton", command=self._stop_server)
        self.btn_stop.pack(side="right")

        split = ttk.Frame(self.tab_dash)
        split.pack(fill="both", expand=True)

        info_card = ttk.Frame(split, style="Card.TFrame", padding=14)
        info_card.pack(side="left", fill="both", expand=True, padx=(0, 10))
        ttk.Label(info_card, text="Connection Details", style="Card.TLabel", font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(0, 8))

        self.var_mode_info = tk.StringVar(value="Mode: Stopped")
        self.var_public_url = tk.StringVar(value="Not active")
        self.var_local_url = tk.StringVar(value="Not active")
        self.var_storage_info = tk.StringVar(value="")

        ttk.Label(info_card, textvariable=self.var_mode_info, style="Card.TLabel").pack(anchor="w", pady=(0, 8))
        ttk.Label(info_card, text="Phone / Public URL:", style="CardSub.TLabel").pack(anchor="w")
        pub_entry = ttk.Entry(info_card, textvariable=self.var_public_url, state="readonly")
        pub_entry.pack(fill="x", pady=(2, 8))

        url_btns = ttk.Frame(info_card, style="Card.TFrame")
        url_btns.pack(anchor="w", pady=(0, 12))
        ttk.Button(url_btns, text="Copy Phone URL", command=self._copy_public_url).pack(side="left", padx=(0, 6))
        ttk.Button(url_btns, text="Open in Browser", command=self._open_in_browser).pack(side="left", padx=(0, 6))
        ttk.Button(url_btns, text="Open Storage Folder", command=lambda: open_folder_in_os(self.controller.get_storage_dir())).pack(side="left")

        ttk.Label(info_card, text="Local Computer URL:", style="CardSub.TLabel").pack(anchor="w")
        ttk.Entry(info_card, textvariable=self.var_local_url, state="readonly").pack(fill="x", pady=(2, 12))
        ttk.Label(info_card, textvariable=self.var_storage_info, style="CardSub.TLabel", wraplength=420).pack(anchor="w", pady=(0, 10))
        ttk.Label(
            info_card,
            text="Notice: Initial Cloudflare Tunnel registration and DNS propagation may take 5–10 minutes before the public website becomes reachable.",
            style="CardSub.TLabel",
            wraplength=420,
        ).pack(anchor="w")

        qr_card = ttk.Frame(split, style="Card.TFrame", padding=14)
        qr_card.pack(side="right", fill="y")
        ttk.Label(qr_card, text="Scan on Phone", style="Card.TLabel", font=("Segoe UI", 11, "bold")).pack(anchor="center", pady=(0, 6))
        self.qr_canvas = tk.Canvas(qr_card, width=230, height=230, bg="#ffffff", highlightthickness=0)
        self.qr_canvas.pack(pady=4)
        self.qr_caption = ttk.Label(qr_card, text="Start Internet or Wi-Fi mode\nto display QR code", style="CardSub.TLabel", justify="center")
        self.qr_caption.pack(pady=(6, 0))

    # ------------------------------------------------------------------
    # Tab 2: Users & Access Requests
    # ------------------------------------------------------------------
    def _build_users_tab(self) -> None:
        top_opt = ttk.Frame(self.tab_users, style="Card.TFrame", padding=10)
        top_opt.pack(fill="x", pady=(0, 10))
        self.var_allow_requests = tk.BooleanVar(value=self.controller.get_settings().allow_access_requests)
        ttk.Checkbutton(
            top_opt,
            text="Allow guests to send 'Request Access' on the web login page (requires your approval here)",
            variable=self.var_allow_requests,
            command=self._toggle_allow_requests,
        ).pack(side="left")

        # Users section
        u_card = ttk.Frame(self.tab_users, style="Card.TFrame", padding=12)
        u_card.pack(fill="both", expand=True, pady=(0, 10))
        u_head = ttk.Frame(u_card, style="Card.TFrame")
        u_head.pack(fill="x", pady=(0, 6))
        ttk.Label(u_head, text="User Accounts (Create as many as you want, or stay alone)", style="Card.TLabel", font=("Segoe UI", 10, "bold")).pack(side="left")
        ttk.Button(u_head, text="+ Add User", style="Primary.TButton", command=self._add_user_dialog).pack(side="right", padx=(6, 0))
        ttk.Button(u_head, text="Change Password", command=self._change_password_dialog).pack(side="right", padx=(6, 0))
        ttk.Button(u_head, text="Remove User", style="Danger.TButton", command=self._delete_selected_user).pack(side="right")

        self.users_tree = ttk.Treeview(u_card, columns=("username", "role", "created"), show="headings", height=5)
        self.users_tree.heading("username", text="Username")
        self.users_tree.heading("role", text="Role")
        self.users_tree.heading("created", text="Created")
        self.users_tree.column("username", width=220)
        self.users_tree.column("role", width=100)
        self.users_tree.column("created", width=260)
        self.users_tree.pack(fill="both", expand=True)

        # Pending Requests section
        r_card = ttk.Frame(self.tab_users, style="Card.TFrame", padding=12)
        r_card.pack(fill="both", expand=True)
        r_head = ttk.Frame(r_card, style="Card.TFrame")
        r_head.pack(fill="x", pady=(0, 6))
        ttk.Label(r_head, text="Pending Access Requests from Web Login", style="Card.TLabel", font=("Segoe UI", 10, "bold")).pack(side="left")
        ttk.Button(r_head, text="Approve Selected", style="Primary.TButton", command=self._approve_selected_request).pack(side="right", padx=(6, 0))
        ttk.Button(r_head, text="Deny Selected", style="Danger.TButton", command=self._deny_selected_request).pack(side="right", padx=(6, 0))
        ttk.Button(r_head, text="Refresh", command=self._refresh_users_and_requests).pack(side="right")

        self.req_tree = ttk.Treeview(r_card, columns=("id", "username", "ip", "device", "note"), show="headings", height=5)
        self.req_tree.heading("id", text="ID")
        self.req_tree.heading("username", text="Requested User")
        self.req_tree.heading("ip", text="IP")
        self.req_tree.heading("device", text="Device")
        self.req_tree.heading("note", text="Note")
        self.req_tree.column("id", width=90)
        self.req_tree.column("username", width=140)
        self.req_tree.column("ip", width=130)
        self.req_tree.column("device", width=150)
        self.req_tree.column("note", width=240)
        self.req_tree.pack(fill="both", expand=True)

    # ------------------------------------------------------------------
    # Tab 3: Connected Devices & IP Blocklist
    # ------------------------------------------------------------------
    def _build_devices_tab(self) -> None:
        s_card = ttk.Frame(self.tab_devices, style="Card.TFrame", padding=12)
        s_card.pack(fill="both", expand=True, pady=(0, 10))
        s_head = ttk.Frame(s_card, style="Card.TFrame")
        s_head.pack(fill="x", pady=(0, 6))
        ttk.Label(s_head, text="Connected Devices", style="Card.TLabel", font=("Segoe UI", 10, "bold")).pack(side="left")
        ttk.Button(s_head, text="Block IP", style="Danger.TButton", command=self._block_selected_device).pack(side="right", padx=(6, 0))
        ttk.Button(s_head, text="Kick All Phones", command=self._kick_all_phones).pack(side="right", padx=(6, 0))
        ttk.Button(s_head, text="Kick Selected", command=self._kick_selected_device).pack(side="right", padx=(6, 0))
        ttk.Button(s_head, text="Refresh", command=self._refresh_devices).pack(side="right")

        self.dev_tree = ttk.Treeview(s_card, columns=("sid", "user", "device", "ip", "idle"), show="headings", height=6)
        self.dev_tree.heading("sid", text="Session ID")
        self.dev_tree.heading("user", text="User")
        self.dev_tree.heading("device", text="Device")
        self.dev_tree.heading("ip", text="IP Address")
        self.dev_tree.heading("idle", text="Idle (s)")
        self.dev_tree.column("sid", width=120)
        self.dev_tree.column("user", width=120)
        self.dev_tree.column("device", width=180)
        self.dev_tree.column("ip", width=160)
        self.dev_tree.column("idle", width=80)
        self.dev_tree.pack(fill="both", expand=True)

        b_card = ttk.Frame(self.tab_devices, style="Card.TFrame", padding=12)
        b_card.pack(fill="both", expand=True)
        b_head = ttk.Frame(b_card, style="Card.TFrame")
        b_head.pack(fill="x", pady=(0, 6))
        ttk.Label(b_head, text="Blocked IP Addresses", style="Card.TLabel", font=("Segoe UI", 10, "bold")).pack(side="left")
        ttk.Button(b_head, text="Unblock All", command=self._unblock_all_ips).pack(side="right", padx=(6, 0))
        ttk.Button(b_head, text="Unblock Selected", command=self._unblock_selected_ip).pack(side="right", padx=(6, 0))
        ttk.Button(b_head, text="+ Block IP", command=self._block_ip_manual).pack(side="right")

        self.block_tree = ttk.Treeview(b_card, columns=("ip", "label", "when"), show="headings", height=4)
        self.block_tree.heading("ip", text="IP Address")
        self.block_tree.heading("label", text="Device Label")
        self.block_tree.heading("when", text="Blocked At")
        self.block_tree.column("ip", width=180)
        self.block_tree.column("label", width=200)
        self.block_tree.column("when", width=260)
        self.block_tree.pack(fill="both", expand=True)

    # ------------------------------------------------------------------
    # Tab 4: Domain & Settings
    # ------------------------------------------------------------------
    def _build_settings_tab(self) -> None:
        s = self.controller.get_settings()
        self.set_domain_mode = tk.StringVar(value="custom" if s.custom_domain_enabled else "quick")
        self.set_domain_url = tk.StringVar(value=s.custom_domain_url)
        self.set_token = tk.StringVar(value=s.cloudflare_tunnel_token)
        self.set_port = tk.StringVar(value=str(s.port))
        self.set_max_mb = tk.StringVar(value=str(s.max_upload_mb))
        self.set_ttl_hours = tk.StringVar(value=str(max(1, s.session_ttl_seconds // 3600)))
        self.set_storage = tk.StringVar(value=str(self.controller.get_storage_dir()))

        dom_card = ttk.Frame(self.tab_settings, style="Card.TFrame", padding=12)
        dom_card.pack(fill="x", pady=(0, 10))
        dh = ttk.Frame(dom_card, style="Card.TFrame")
        dh.pack(fill="x")
        ttk.Label(dh, text="Custom Domain & Cloudflare Tunnel", style="Card.TLabel", font=("Segoe UI", 10, "bold")).pack(side="left")
        ttk.Button(dh, text="Custom Domain Guide", command=lambda: show_domain_guide_dialog(self)).pack(side="right")

        ttk.Radiobutton(dom_card, text="Free Quick Tunnel (random *.trycloudflare.com link)", variable=self.set_domain_mode, value="quick").pack(anchor="w", pady=(6, 0))
        ttk.Radiobutton(dom_card, text="Use My Own Domain (Cloudflare Tunnel Token)", variable=self.set_domain_mode, value="custom").pack(anchor="w", pady=(2, 6))

        grid_d = ttk.Frame(dom_card, style="Card.TFrame")
        grid_d.pack(fill="x")
        ttk.Label(grid_d, text="Domain URL:", style="Card.TLabel").grid(row=0, column=0, sticky="w", padx=(0, 8), pady=3)
        ttk.Entry(grid_d, textvariable=self.set_domain_url, width=48).grid(row=0, column=1, sticky="ew", pady=3)
        ttk.Label(grid_d, text="Example: https://files.yourdomain.com", style="CardSub.TLabel").grid(row=1, column=1, sticky="w", pady=(0, 4))
        ttk.Label(grid_d, text="Tunnel Token:", style="Card.TLabel").grid(row=2, column=0, sticky="w", padx=(0, 8), pady=3)
        ttk.Entry(grid_d, textvariable=self.set_token, show="*", width=48).grid(row=2, column=1, sticky="ew", pady=3)
        ttk.Label(grid_d, text="Starts with eyJ... (from Cloudflare Zero Trust -> Networks -> Tunnels)", style="CardSub.TLabel").grid(row=3, column=1, sticky="w", pady=(0, 2))
        grid_d.columnconfigure(1, weight=1)

        gen_card = ttk.Frame(self.tab_settings, style="Card.TFrame", padding=12)
        gen_card.pack(fill="x", pady=(0, 10))
        ttk.Label(gen_card, text="Server & Storage Settings", style="Card.TLabel", font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 6))

        grid_g = ttk.Frame(gen_card, style="Card.TFrame")
        grid_g.pack(fill="x")
        ttk.Label(grid_g, text="Storage Folder:", style="Card.TLabel").grid(row=0, column=0, sticky="w", pady=3, padx=(0, 8))
        ttk.Entry(grid_g, textvariable=self.set_storage).grid(row=0, column=1, sticky="ew", pady=3)
        ttk.Button(grid_g, text="Browse", command=self._browse_settings_storage).grid(row=0, column=2, padx=(6, 0), pady=3)

        ttk.Label(grid_g, text="Local Port:", style="Card.TLabel").grid(row=1, column=0, sticky="w", pady=3, padx=(0, 8))
        ttk.Entry(grid_g, textvariable=self.set_port, width=16).grid(row=1, column=1, sticky="w", pady=3)

        ttk.Label(grid_g, text="Max Upload (MB):", style="Card.TLabel").grid(row=2, column=0, sticky="w", pady=3, padx=(0, 8))
        ttk.Entry(grid_g, textvariable=self.set_max_mb, width=16).grid(row=2, column=1, sticky="w", pady=3)

        ttk.Label(grid_g, text="Session Lifetime (hours):", style="Card.TLabel").grid(row=3, column=0, sticky="w", pady=3, padx=(0, 8))
        ttk.Entry(grid_g, textvariable=self.set_ttl_hours, width=16).grid(row=3, column=1, sticky="w", pady=3)
        grid_g.columnconfigure(1, weight=1)

        foot = ttk.Frame(self.tab_settings)
        foot.pack(fill="x", pady=(4, 0))
        ttk.Button(foot, text="Save Settings", style="Primary.TButton", command=self._save_settings_tab).pack(side="left")
        ttk.Button(foot, text="Install / Update cloudflared", command=self._install_cloudflared_from_settings).pack(side="left", padx=(8, 0))
        ttk.Button(foot, text="Open bin/ Folder", command=lambda: open_folder_in_os(self.controller.bin_dir)).pack(side="left", padx=(8, 0))

    # ------------------------------------------------------------------
    # Tab 5: Logs & Audit
    # ------------------------------------------------------------------
    def _build_logs_tab(self) -> None:
        bar = ttk.Frame(self.tab_logs)
        bar.pack(fill="x", pady=(0, 8))
        self.var_log_file = tk.StringVar(value="audit.log")
        for fname in ("audit.log", "server.log", "tunnel.log"):
            ttk.Radiobutton(bar, text=fname, variable=self.var_log_file, value=fname, command=self._refresh_logs).pack(side="left", padx=(0, 10))
        ttk.Button(bar, text="Open Logs Folder", command=lambda: open_folder_in_os(self.controller.logs_dir)).pack(side="right")
        ttk.Button(bar, text="Refresh", command=self._refresh_logs).pack(side="right", padx=(0, 6))

        self.log_text = tk.Text(self.tab_logs, wrap="none", bg=SURFACE, fg=TEXT, font=("Consolas", 9), relief="flat", padx=10, pady=10)
        self.log_text.pack(fill="both", expand=True)

    # ------------------------------------------------------------------
    # Actions & Polling
    # ------------------------------------------------------------------
    def open_wizard(self) -> None:
        SetupWizard(self, self.controller, on_complete=self._on_wizard_done)

    def _on_wizard_done(self) -> None:
        s = self.controller.get_settings()
        self.var_allow_requests.set(s.allow_access_requests)
        self.set_domain_mode.set("custom" if s.custom_domain_enabled else "quick")
        self.set_domain_url.set(s.custom_domain_url)
        self.set_token.set(s.cloudflare_tunnel_token)
        self.set_storage.set(str(self.controller.get_storage_dir()))
        self._refresh_all()

    def _start_mode(self, mode: str) -> None:
        if not self.controller.has_users():
            messagebox.showwarning("Setup Needed", "Create your first user account in the Setup Wizard first.")
            self.open_wizard()
            return
        self.status_badge.configure(text="  STARTING...  ", bg="#d97706")
        self.update_idletasks()

        def _worker() -> None:
            try:
                self.controller.start(mode)
                self.after(0, lambda: self._on_start_done(None))
            except Exception as exc:
                self.after(0, lambda e=exc: self._on_start_done(str(e)))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_start_done(self, err: str | None) -> None:
        self._refresh_status()
        if err:
            messagebox.showerror("Could Not Start Server", err)

    def _stop_server(self) -> None:
        self.controller.stop()
        self._refresh_status()

    def _draw_qr(self, url: str) -> None:
        if url == self._qr_last_url:
            return
        self._qr_last_url = url
        self.qr_canvas.delete("all")
        if not url or url == "Not active":
            self.qr_caption.configure(text="Start Internet or Wi-Fi mode\nto display QR code")
            return
        try:
            matrix = get_qr_matrix(url)
            size = len(matrix)
            canvas_px = 230
            margin = 14
            cell = max(2, (canvas_px - 2 * margin) // size)
            offset = (canvas_px - cell * size) // 2
            for r_idx, row in enumerate(matrix):
                for c_idx, dark in enumerate(row):
                    if dark:
                        x0 = offset + c_idx * cell
                        y0 = offset + r_idx * cell
                        self.qr_canvas.create_rectangle(x0, y0, x0 + cell, y0 + cell, fill="#000000", outline="")
            self.qr_caption.configure(text="Scan with your phone camera")
        except Exception as exc:
            self.qr_caption.configure(text=f"QR error: {exc}")

    def _refresh_status(self) -> None:
        snap = self.controller.status_snapshot()
        if snap["running"]:
            self.status_badge.configure(text=f"  LIVE ({snap['mode'].upper()})  ", bg=SUCCESS)
            self.var_mode_info.set(f"Mode: {snap['mode'].upper()}  •  Tunnel: {snap['tunnel_status']}")
            self.var_local_url.set(snap["local_url"] or "Not active")
            pub = snap["public_url"] or snap["local_url"] or "Connecting..."
            self.var_public_url.set(pub)
            qr_target = snap["public_url"] if snap["mode"] in ("tunnel", "wifi") else ""
            self._draw_qr(qr_target)
        else:
            self.status_badge.configure(text="  STOPPED  ", bg="#334155")
            self.var_mode_info.set("Mode: Stopped")
            self.var_local_url.set("Not active")
            self.var_public_url.set("Not active")
            self._draw_qr("")

        storage = self.controller.get_storage_dir()
        usage = shutil.disk_usage(storage)
        free_gb = usage.free / (1024 ** 3)
        total_gb = usage.total / (1024 ** 3)
        self.var_storage_info.set(
            f"Version: v{snap['version']}  •  Storage: {storage}\nDisk Space: {free_gb:.1f} GB free of {total_gb:.1f} GB"
        )

    def _copy_public_url(self) -> None:
        url = self.var_public_url.get().strip()
        if not url or url in ("Not active", "Connecting..."):
            return
        self.clipboard_clear()
        self.clipboard_append(url)
        messagebox.showinfo("Copied", f"Copied URL to clipboard:\n{url}")

    def _open_in_browser(self) -> None:
        url = self.var_local_url.get().strip()
        if url and url != "Not active":
            webbrowser.open(url)

    def _toggle_allow_requests(self) -> None:
        s = self.controller.get_settings()
        s.allow_access_requests = bool(self.var_allow_requests.get())
        self.controller.save_settings(s)

    def _refresh_users_and_requests(self) -> None:
        for row in self.users_tree.get_children():
            self.users_tree.delete(row)
        for u in self.controller.get_users():
            self.users_tree.insert("", "end", values=(u["username"], u["role"], u["created_at"][:19].replace("T", " ")))

        for row in self.req_tree.get_children():
            self.req_tree.delete(row)
        for req in self.controller.get_access_requests():
            self.req_tree.insert("", "end", values=(req["id"], req["username"], req["client_ip"], req["device"], req["note"]))

    def _add_user_dialog(self) -> None:
        uname = simpledialog.askstring("Add User", "Enter username (letters, numbers, . _ - @):", parent=self)
        if not uname:
            return
        pw = simpledialog.askstring("Add User", f"Enter password for '{uname}' (10+ characters):", show="*", parent=self)
        if not pw:
            return
        try:
            action = self.controller.upsert_user(uname, pw, role="user")
            self._refresh_users_and_requests()
            messagebox.showinfo("Success", f"User '{uname}' {action}.")
        except ValueError as exc:
            messagebox.showerror("Invalid Input", str(exc))

    def _change_password_dialog(self) -> None:
        sel = self.users_tree.selection()
        uname = self.users_tree.item(sel[0], "values")[0] if sel else None
        if not uname:
            messagebox.showinfo("Select User", "Select a user in the table first.")
            return
        pw = simpledialog.askstring("Change Password", f"Enter new password for '{uname}' (10+ characters):", show="*", parent=self)
        if not pw:
            return
        try:
            self.controller.upsert_user(uname, pw)
            self._refresh_users_and_requests()
            messagebox.showinfo("Updated", f"Password updated for '{uname}'. Old sessions for all devices were signed out for safety.")
        except ValueError as exc:
            messagebox.showerror("Invalid Password", str(exc))

    def _delete_selected_user(self) -> None:
        sel = self.users_tree.selection()
        if not sel:
            messagebox.showinfo("Select User", "Select a user in the table first.")
            return
        uname = self.users_tree.item(sel[0], "values")[0]
        if not messagebox.askyesno("Remove User", f"Remove user '{uname}'?"):
            return
        try:
            self.controller.delete_user(uname)
            self._refresh_users_and_requests()
        except Exception as exc:
            messagebox.showerror("Cannot Remove", str(exc))

    def _approve_selected_request(self) -> None:
        sel = self.req_tree.selection()
        if not sel:
            messagebox.showinfo("Select Request", "Select a pending request first.")
            return
        req_id = self.req_tree.item(sel[0], "values")[0]
        try:
            uname = self.controller.approve_access_request(req_id)
            self._refresh_users_and_requests()
            messagebox.showinfo("Approved", f"Approved '{uname}'! They can now sign in on the web page.")
        except Exception as exc:
            messagebox.showerror("Error", str(exc))

    def _deny_selected_request(self) -> None:
        sel = self.req_tree.selection()
        if not sel:
            messagebox.showinfo("Select Request", "Select a pending request first.")
            return
        req_id = self.req_tree.item(sel[0], "values")[0]
        self.controller.deny_access_request(req_id)
        self._refresh_users_and_requests()

    def _refresh_devices(self) -> None:
        for row in self.dev_tree.get_children():
            self.dev_tree.delete(row)
        try:
            sessions = self.controller.list_sessions()
        except Exception:
            sessions = []
        for s in sessions:
            self.dev_tree.insert("", "end", values=(s["session_id"], s["username"], s["device_label"], s["client_ip"], s["idle_seconds"]))

        for row in self.block_tree.get_children():
            self.block_tree.delete(row)
        for b in self.controller.list_blocked_ips():
            self.block_tree.insert("", "end", values=(b["ip"], b.get("label", ""), b.get("blocked_at", "")[:19].replace("T", " ")))

    def _kick_selected_device(self) -> None:
        sel = self.dev_tree.selection()
        if not sel:
            return
        sid = self.dev_tree.item(sel[0], "values")[0]
        self.controller.kick_session(sid)
        self._refresh_devices()

    def _kick_all_phones(self) -> None:
        kicked = self.controller.kick_all_remote()
        self._refresh_devices()
        messagebox.showinfo("Kicked", f"Disconnected {kicked} remote device(s).")

    def _block_selected_device(self) -> None:
        sel = self.dev_tree.selection()
        if not sel:
            return
        vals = self.dev_tree.item(sel[0], "values")
        ip, label = vals[3], vals[2]
        try:
            self.controller.block_ip(ip, label=label)
            self._refresh_devices()
        except ValueError as exc:
            messagebox.showerror("Cannot Block", str(exc))

    def _block_ip_manual(self) -> None:
        ip = simpledialog.askstring("Block IP", "Enter IPv4 or IPv6 address to block:", parent=self)
        if not ip:
            return
        try:
            self.controller.block_ip(ip, label="Manual block")
            self._refresh_devices()
        except ValueError as exc:
            messagebox.showerror("Invalid IP", str(exc))

    def _unblock_selected_ip(self) -> None:
        sel = self.block_tree.selection()
        if not sel:
            return
        ip = self.block_tree.item(sel[0], "values")[0]
        self.controller.unblock_ip(ip)
        self._refresh_devices()

    def _unblock_all_ips(self) -> None:
        count = self.controller.unblock_all_ips()
        self._refresh_devices()
        messagebox.showinfo("Unblocked", f"Unblocked {count} IP address(es).")

    def _browse_settings_storage(self) -> None:
        chosen = filedialog.askdirectory(initialdir=self.set_storage.get() or str(self.controller.base_dir))
        if chosen:
            self.set_storage.set(chosen)

    def _save_settings_tab(self) -> None:
        try:
            port = int(self.set_port.get().strip())
            max_mb = int(self.set_max_mb.get().strip())
            ttl_hrs = int(self.set_ttl_hours.get().strip())
            storage = Path(self.set_storage.get().strip()).expanduser().resolve()
            storage.mkdir(parents=True, exist_ok=True)
        except Exception as exc:
            messagebox.showerror("Invalid Settings", str(exc))
            return

        s = self.controller.get_settings()
        s.port = max(1024, min(65535, port))
        s.max_upload_mb = max(1, max_mb)
        s.session_ttl_seconds = max(300, ttl_hrs * 3600)
        s.storage_dir = str(storage)
        s.custom_domain_enabled = self.set_domain_mode.get() == "custom"
        s.custom_domain_url = self.set_domain_url.get().strip()
        s.cloudflare_tunnel_token = self.set_token.get().strip()
        if not s.github_repo:
            s.github_repo = "RESTOREKONG/pocket-cloud"
        self.controller.save_settings(s)
        self._refresh_status()
        messagebox.showinfo("Saved", "Settings saved! Restart the server if it is currently running for port/storage changes to apply.")

    def _install_cloudflared_from_settings(self) -> None:
        if not messagebox.askyesno(
            "Install Cloudflare Tool",
            "Download official cloudflared binary from github.com/cloudflare/cloudflared/releases into bin/?",
        ):
            return
        try:
            dest = self.controller.download_cloudflared()
            messagebox.showinfo("Installed", f"Installed {dest}")
        except Exception as exc:
            messagebox.showerror("Download Failed", str(exc))

    def _refresh_logs(self) -> None:
        content = self.controller.read_log_tail(self.var_log_file.get())
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.insert("1.0", content)
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _check_updates(self) -> None:
        try:
            res = self.controller.check_github_update()
            if res["status"] == "update_available" and res["url"]:
                if messagebox.askyesno("Update Available", f"{res['message']}\n\nOpen release page in browser?"):
                    webbrowser.open(res["url"])
            else:
                messagebox.showinfo("Version Check", res["message"])
        except Exception as exc:
            messagebox.showerror("Update Check Failed", str(exc))

    def _refresh_all(self) -> None:
        self._refresh_status()
        self._refresh_users_and_requests()
        self._refresh_devices()
        self._refresh_logs()

    def _poll_loop(self) -> None:
        self._refresh_status()
        current_tab = self.notebook.index(self.notebook.select())
        if current_tab == 1:
            self._refresh_users_and_requests()
        elif current_tab == 2:
            self._refresh_devices()
        elif current_tab == 4:
            self._refresh_logs()
        self.after(2500, self._poll_loop)

    def _on_close(self) -> None:
        if self.controller.is_running():
            if not messagebox.askyesno("Exit PocketVault", "The server is currently running. Stop the server and exit?"):
                return
            self.controller.stop()
        self.destroy()
