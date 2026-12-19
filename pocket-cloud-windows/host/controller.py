"""Cross-platform host controller managing the PocketVault server, Cloudflare Tunnel, users, devices, and updates."""

from __future__ import annotations

import ipaddress
import json
import logging
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import httpx
import uvicorn

from app.certs import ensure_wifi_cert
from app.config import HostSettings, ServerConfig, load_host_settings, save_host_settings
from app.main import create_app
from app.security import (
    SESSION_COOKIE_NAME,
    AccessRequestStore,
    AuthNotConfiguredError,
    SessionManager,
    load_auth_config,
    load_blocked_ips,
    normalize_ip,
    write_blocked_ips,
)
from app.setup_auth import (
    add_or_update_hashed_user,
    add_or_update_user,
    list_users,
    remove_user,
)

QUICK_TUNNEL_RE = re.compile(r"https://[a-zA-Z0-9-]+\.trycloudflare\.com")
CLOUDFLARED_WIN_URL = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe"
CLOUDFLARED_LINUX_URL = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64"


def resolve_base_dir() -> Path:
    """Resolve PocketVault root directory cleanly in both source and PyInstaller frozen modes."""
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        return exe_dir
    return Path(__file__).resolve().parent.parent


def detect_lan_ip() -> str:
    """Detect the active local Wi-Fi / LAN IPv4 address without external dependencies."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("1.1.1.1", 80))
        ip = sock.getsockname()[0]
        if ip and not ip.startswith("127."):
            return ip
    except OSError:
        pass
    finally:
        sock.close()

    try:
        hostname_ips = socket.gethostbyname_ex(socket.gethostname())[2]
        for candidate in hostname_ips:
            if not candidate.startswith("127."):
                return candidate
    except OSError:
        pass
    return ""


def read_local_version(base_dir: Path) -> str:
    vfile = base_dir / "VERSION"
    if vfile.is_file():
        return vfile.read_text(encoding="utf-8").strip()
    return "3.2.0"


class HostController:
    """Thread-safe controller backing the Windows Host Control Panel GUI."""

    def __init__(self, base_dir: Path | None = None) -> None:
        self.base_dir = (base_dir or resolve_base_dir()).resolve()
        self.config_dir = self.base_dir / "config"
        self.logs_dir = self.base_dir / "logs"
        self.run_dir = self.base_dir / "run"
        self.bin_dir = self.base_dir / "bin"
        self.settings_file = self.config_dir / "settings.json"
        self.auth_file = self.config_dir / "auth.json"
        self.blocked_file = self.config_dir / "blocked_ips.json"
        self.requests_file = self.config_dir / "access_requests.json"

        self.config_dir.mkdir(parents=True, exist_ok=True)
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.bin_dir.mkdir(parents=True, exist_ok=True)

        self._lock = threading.Lock()
        self._uvicorn_server: uvicorn.Server | None = None
        self._server_thread: threading.Thread | None = None
        self._tunnel_proc: subprocess.Popen | None = None
        self._tunnel_log_fp: Any = None
        self._active_mode: str = ""
        self._active_local_url: str = ""
        self._active_public_url: str = ""
        self._last_error: str = ""
        self._tunnel_status: str = "Stopped"

    def get_settings(self) -> HostSettings:
        return load_host_settings(self.settings_file)

    def save_settings(self, settings: HostSettings) -> None:
        save_host_settings(self.settings_file, settings)

    def get_storage_dir(self) -> Path:
        s = self.get_settings()
        if s.storage_dir:
            p = Path(s.storage_dir).expanduser().resolve()
        else:
            p = (self.base_dir / "storage").resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p

    def has_users(self) -> bool:
        return len(list_users(self.auth_file)) > 0

    def find_cloudflared(self) -> Path | None:
        for name in ("cloudflared.exe", "cloudflared"):
            local = self.bin_dir / name
            if local.is_file():
                return local
        found = shutil.which("cloudflared")
        return Path(found) if found else None

    def find_ffmpeg(self) -> Path | None:
        for name in ("ffmpeg.exe", "ffmpeg"):
            local = self.bin_dir / name
            if local.is_file():
                return local
        found = shutil.which("ffmpeg")
        return Path(found) if found else None

    def download_cloudflared(self, progress_cb: Callable[[int, int], None] | None = None) -> Path:
        """Download the official Cloudflare Tunnel binary into bin/."""
        is_win = os.name == "nt"
        url = CLOUDFLARED_WIN_URL if is_win else CLOUDFLARED_LINUX_URL
        dest = self.bin_dir / ("cloudflared.exe" if is_win else "cloudflared")
        tmp_dest = self.bin_dir / (".cloudflared_dl.tmp")

        req = urllib.request.Request(url, headers={"User-Agent": "PocketVault-Setup/1.0"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            total = int(resp.headers.get("Content-Length") or 0)
            downloaded = 0
            with open(tmp_dest, "wb") as fp:
                while True:
                    chunk = resp.read(128 * 1024)
                    if not chunk:
                        break
                    fp.write(chunk)
                    downloaded += len(chunk)
                    if progress_cb:
                        progress_cb(downloaded, total)

        os.replace(tmp_dest, dest)
        if not is_win:
            try:
                os.chmod(dest, 0o755)
            except OSError:
                pass
        return dest

    def is_running(self) -> bool:
        with self._lock:
            return self._server_thread is not None and self._server_thread.is_alive()

    def status_snapshot(self) -> dict[str, Any]:
        with self._lock:
            running = self._server_thread is not None and self._server_thread.is_alive()
            tunnel_alive = self._tunnel_proc is not None and self._tunnel_proc.poll() is None
            return {
                "running": running,
                "mode": self._active_mode if running else "",
                "local_url": self._active_local_url if running else "",
                "public_url": self._active_public_url if running else "",
                "tunnel_alive": tunnel_alive,
                "tunnel_status": self._tunnel_status if running else "Stopped",
                "last_error": self._last_error,
                "version": read_local_version(self.base_dir),
            }

    def _build_server_config(self, settings: HostSettings, bind_host: str) -> ServerConfig:
        storage_dir = self.get_storage_dir()
        return ServerConfig(
            base_dir=self.base_dir,
            storage_dir=storage_dir,
            config_dir=self.config_dir,
            logs_dir=self.logs_dir,
            auth_file=self.auth_file,
            settings_file=self.settings_file,
            audit_log_file=self.logs_dir / "audit.log",
            host=bind_host,
            port=settings.port,
            max_upload_bytes=settings.max_upload_mb * 1024 * 1024,
            session_ttl_seconds=settings.session_ttl_seconds,
            rate_limit_window_seconds=settings.rate_limit_window_seconds,
            rate_limit_max_attempts=settings.rate_limit_max_attempts,
            lockout_seconds=settings.lockout_seconds,
            allow_access_requests=settings.allow_access_requests,
        )

    def _attach_file_logger(self) -> logging.Logger:
        logger = logging.getLogger("pocketvault.host.server")
        logger.setLevel(logging.INFO)
        for h in list(logger.handlers):
            logger.removeHandler(h)
            try:
                h.close()
            except Exception:
                pass
        fh = logging.FileHandler(self.logs_dir / "server.log", encoding="utf-8")
        fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        logger.addHandler(fh)
        return logger

    def start(self, mode: str | None = None) -> dict[str, Any]:
        """Start the PocketVault FastAPI server (and Cloudflare Tunnel if mode == 'tunnel')."""
        if not self.has_users():
            raise RuntimeError("No user accounts exist yet. Complete first-time setup first.")

        if self.is_running():
            self.stop()

        settings = self.get_settings()
        chosen_mode = (mode or settings.exposure_mode or "tunnel").strip().lower()
        if chosen_mode not in ("tunnel", "wifi", "local"):
            chosen_mode = "tunnel"

        bind_host = "127.0.0.1"
        use_ssl = False
        cert_file: Path | None = None
        key_file: Path | None = None
        local_url = f"http://127.0.0.1:{settings.port}"
        public_url = ""

        if chosen_mode == "wifi":
            lan_ip = detect_lan_ip()
            if not lan_ip:
                raise RuntimeError("Could not detect a Wi-Fi / LAN IP address. Connect to Wi-Fi first.")
            cert_file, key_file = ensure_wifi_cert(self.config_dir, lan_ip)
            bind_host = "0.0.0.0"
            use_ssl = True
            local_url = f"https://127.0.0.1:{settings.port}"
            public_url = f"https://{lan_ip}:{settings.port}"
        elif chosen_mode == "local":
            public_url = local_url

        if chosen_mode == "tunnel":
            cf_bin = self.find_cloudflared()
            if cf_bin is None:
                raise RuntimeError(
                    "cloudflared is not installed in bin/. Click 'Install Cloudflare Tool' or choose Wi-Fi / Local mode."
                )

        # Ensure port is free
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            probe.bind((bind_host, settings.port))
        except OSError as exc:
            raise RuntimeError(
                f"Port {settings.port} is already in use. Change the port in Settings or stop the other app."
            ) from exc
        finally:
            probe.close()

        cfg = self._build_server_config(settings, bind_host)
        fastapi_app = create_app(cfg)
        self._attach_file_logger()

        uvi_kwargs: dict[str, Any] = {
            "app": fastapi_app,
            "host": bind_host,
            "port": settings.port,
            "access_log": False,
            "log_level": "warning",
            "log_config": None,
        }
        if use_ssl and cert_file and key_file:
            uvi_kwargs["ssl_certfile"] = str(cert_file)
            uvi_kwargs["ssl_keyfile"] = str(key_file)

        uvi_config = uvicorn.Config(**uvi_kwargs)
        uvi_server = uvicorn.Server(uvi_config)
        # Allow running inside a background thread cleanly on Windows & Linux.
        uvi_server.install_signal_handlers = lambda: None  # type: ignore[method-assign]

        def _run_server() -> None:
            try:
                uvi_server.run()
            except Exception as exc:
                with self._lock:
                    self._last_error = str(exc)

        with self._lock:
            self._last_error = ""
            self._uvicorn_server = uvi_server
            self._active_mode = chosen_mode
            self._active_local_url = local_url
            self._active_public_url = public_url
            self._tunnel_status = "Connecting..." if chosen_mode == "tunnel" else "Not used"
            self._server_thread = threading.Thread(target=_run_server, name="PocketVaultServer", daemon=True)
            self._server_thread.start()

        # Wait for /health
        healthy = False
        for _ in range(40):
            if not self._server_thread.is_alive():
                break
            try:
                with httpx.Client(verify=False, timeout=1.0) as client:
                    r = client.get(f"{local_url}/health")
                    if r.status_code == 200:
                        healthy = True
                        break
            except Exception:
                pass
            time.sleep(0.15)

        if not healthy:
            self.stop()
            err = self._last_error or "Server failed to start on the configured port."
            raise RuntimeError(err)

        if chosen_mode == "tunnel":
            self._start_cloudflared(settings)

        return self.status_snapshot()

    def _start_cloudflared(self, settings: HostSettings) -> None:
        cf_bin = self.find_cloudflared()
        assert cf_bin is not None
        tunnel_log = self.logs_dir / "tunnel.log"
        fp = open(tunnel_log, "w", encoding="utf-8")

        env = os.environ.copy()
        if settings.custom_domain_enabled and settings.cloudflare_tunnel_token:
            cmd = [str(cf_bin), "tunnel", "--no-autoupdate", "run"]
            env["TUNNEL_TOKEN"] = settings.cloudflare_tunnel_token
            domain = settings.custom_domain_url.strip()
            if domain and not domain.startswith(("http://", "https://")):
                domain = f"https://{domain}"
            with self._lock:
                self._active_public_url = domain
                self._tunnel_status = "Custom domain tunnel starting..."
        else:
            cmd = [str(cf_bin), "tunnel", "--url", f"http://127.0.0.1:{settings.port}", "--no-autoupdate"]
            with self._lock:
                self._active_public_url = ""
                self._tunnel_status = "Opening quick Cloudflare link..."

        popen_kwargs: dict[str, Any] = {
            "stdout": fp,
            "stderr": subprocess.STDOUT,
            "stdin": subprocess.DEVNULL,
            "env": env,
        }
        if hasattr(subprocess, "CREATE_NO_WINDOW"):
            popen_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

        proc = subprocess.Popen(cmd, **popen_kwargs)
        with self._lock:
            self._tunnel_proc = proc
            self._tunnel_log_fp = fp

        if settings.custom_domain_enabled and settings.cloudflare_tunnel_token:
            # Wait briefly to confirm tunnel doesn't exit immediately with bad token.
            for _ in range(15):
                if proc.poll() is not None:
                    with self._lock:
                        self._tunnel_status = "Tunnel exited (check token & logs/tunnel.log)"
                    return
                time.sleep(0.2)
            with self._lock:
                self._tunnel_status = "Connected (Custom Domain)"
            return

        # Poll tunnel.log for the quick tunnel URL.
        found_url = ""
        for _ in range(60):
            if proc.poll() is not None:
                break
            try:
                text = tunnel_log.read_text(encoding="utf-8", errors="ignore")
                for m in QUICK_TUNNEL_RE.finditer(text):
                    candidate = m.group(0)
                    if not candidate.endswith(("api.trycloudflare.com", "login.trycloudflare.com", "www.trycloudflare.com")):
                        found_url = candidate
                        break
            except OSError:
                pass
            if found_url:
                break
            time.sleep(0.4)

        with self._lock:
            if found_url:
                self._active_public_url = found_url
                self._tunnel_status = "Live (Quick Tunnel)"
            else:
                self._tunnel_status = "Failed to get tunnel URL (see logs/tunnel.log)"

    def stop(self) -> None:
        with self._lock:
            proc = self._tunnel_proc
            fp = self._tunnel_log_fp
            uvi = self._uvicorn_server
            thread = self._server_thread
            self._tunnel_proc = None
            self._tunnel_log_fp = None
            self._uvicorn_server = None
            self._server_thread = None
            self._active_mode = ""
            self._active_local_url = ""
            self._active_public_url = ""
            self._tunnel_status = "Stopped"

        if proc is not None:
            try:
                proc.terminate()
                proc.wait(timeout=4.0)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        if fp is not None:
            try:
                fp.close()
            except Exception:
                pass

        if uvi is not None:
            uvi.should_exit = True
        if thread is not None and thread.is_alive():
            thread.join(timeout=5.0)

    # ------------------------------------------------------------------
    # Loopback Admin Client Helpers
    # ------------------------------------------------------------------

    def _admin_client(self) -> tuple[httpx.Client, str]:
        snap = self.status_snapshot()
        if not snap["running"] or not snap["local_url"]:
            raise RuntimeError("Server is not running.")
        auth_cfg = load_auth_config(self.auth_file)
        settings = self.get_settings()
        sm = SessionManager(auth_cfg.session_secret, settings.session_ttl_seconds)
        cookie_val, csrf = sm.create_session(
            auth_cfg.primary_username,
            client_ip="127.0.0.1",
            user_agent="PocketVault-Host-UI",
            is_laptop=True,
        )
        client = httpx.Client(
            base_url=snap["local_url"],
            verify=False,
            timeout=4.0,
            cookies={SESSION_COOKIE_NAME: cookie_val},
        )
        return client, csrf

    def list_sessions(self) -> list[dict[str, Any]]:
        if not self.is_running():
            return []
        client, csrf = self._admin_client()
        try:
            r = client.get("/api/admin/sessions")
            if r.status_code != 200:
                return []
            return [s for s in (r.json().get("sessions") or []) if not s.get("is_current")]
        finally:
            try:
                client.post("/api/logout", headers={"X-CSRF-Token": csrf})
            except Exception:
                pass
            client.close()

    def kick_session(self, session_id: str) -> int:
        client, csrf = self._admin_client()
        try:
            r = client.post("/api/admin/sessions/kick", headers={"X-CSRF-Token": csrf}, json={"session_id": session_id})
            return int(r.json().get("kicked", 0)) if r.status_code == 200 else 0
        finally:
            try:
                client.post("/api/logout", headers={"X-CSRF-Token": csrf})
            except Exception:
                pass
            client.close()

    def kick_all_remote(self) -> int:
        sessions = self.list_sessions()
        kicked = 0
        for s in sessions:
            if not s.get("is_laptop"):
                kicked += self.kick_session(str(s["session_id"]))
        return kicked

    def list_blocked_ips(self) -> list[dict[str, str]]:
        return load_blocked_ips(self.blocked_file)

    def block_ip(self, raw_ip: str, label: str = "") -> str:
        norm = normalize_ip(raw_ip)
        try:
            addr = ipaddress.ip_address(norm)
        except ValueError as exc:
            raise ValueError(f"'{raw_ip}' is not a valid IP address.") from exc
        if addr.is_loopback:
            raise ValueError("Cannot block localhost (127.0.0.1 / ::1).")

        blocked = load_blocked_ips(self.blocked_file)
        if not any(b["ip"] == str(addr) for b in blocked):
            blocked.append(
                {
                    "ip": str(addr),
                    "label": label[:64],
                    "blocked_at": datetime.now(timezone.utc).isoformat(),
                }
            )
            write_blocked_ips(self.blocked_file, blocked)

        if self.is_running():
            try:
                client, csrf = self._admin_client()
                try:
                    client.post("/api/admin/sessions/kick", headers={"X-CSRF-Token": csrf}, json={"ip": str(addr)})
                finally:
                    try:
                        client.post("/api/logout", headers={"X-CSRF-Token": csrf})
                    except Exception:
                        pass
                    client.close()
            except Exception:
                pass
        return str(addr)

    def unblock_ip(self, raw_ip: str) -> bool:
        norm = normalize_ip(raw_ip)
        blocked = load_blocked_ips(self.blocked_file)
        kept = [b for b in blocked if b["ip"] != norm]
        if len(kept) == len(blocked):
            return False
        write_blocked_ips(self.blocked_file, kept)
        return True

    def unblock_all_ips(self) -> int:
        blocked = load_blocked_ips(self.blocked_file)
        write_blocked_ips(self.blocked_file, [])
        return len(blocked)

    # Users & Access Requests
    def get_users(self) -> list[dict[str, str]]:
        return list_users(self.auth_file)

    def upsert_user(self, username: str, password: str, role: str = "user") -> str:
        return add_or_update_user(self.auth_file, username, password, role=role)

    def delete_user(self, username: str) -> bool:
        return remove_user(self.auth_file, username)

    def get_access_requests(self) -> list[dict[str, str]]:
        return AccessRequestStore(self.requests_file).list_public()

    def approve_access_request(self, request_id: str) -> str:
        store = AccessRequestStore(self.requests_file)
        item = store.pop_by_id(request_id)
        if item is None:
            raise ValueError("Access request no longer exists.")
        add_or_update_hashed_user(
            self.auth_file,
            item["username"],
            item["salt"],
            item["password_hash"],
            role="user",
        )
        return item["username"]

    def deny_access_request(self, request_id: str) -> bool:
        return AccessRequestStore(self.requests_file).pop_by_id(request_id) is not None

    def read_log_tail(self, filename: str, max_lines: int = 120) -> str:
        if filename not in ("server.log", "tunnel.log", "audit.log"):
            return ""
        path = self.logs_dir / filename
        if not path.is_file():
            return "(empty — no entries yet)"
        lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
        return "\n".join(lines[-max_lines:]) if lines else "(empty)"

    def check_github_update(self) -> dict[str, str]:
        local_ver = read_local_version(self.base_dir)
        repo = self.get_settings().github_repo.strip() or "RESTOREKONG/pocket-cloud"
        if "/" not in repo:
            return {
                "status": "unconfigured",
                "current": local_ver,
                "latest": "",
                "url": "",
                "message": "Update repository is not configured.",
            }
        api_url = f"https://api.github.com/repos/{repo}/releases/latest"
        req = urllib.request.Request(api_url, headers={"Accept": "application/vnd.github+json", "User-Agent": "PocketVault"})
        with urllib.request.urlopen(req, timeout=6.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        tag = str(data.get("tag_name", "")).lstrip("v").strip()
        html_url = str(data.get("html_url", ""))
        up_to_date = tag == local_ver or not tag
        return {
            "status": "up_to_date" if up_to_date else "update_available",
            "current": local_ver,
            "latest": tag or local_ver,
            "url": html_url,
            "message": f"You are up to date (v{local_ver})." if up_to_date else f"Update v{tag} is available!",
        }
