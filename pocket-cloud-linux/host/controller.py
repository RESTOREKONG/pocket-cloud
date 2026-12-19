"""Linux host controller managing Bubblewrap-sandboxed PocketVault server, Cloudflare Tunnel, users, devices, and updates."""

from __future__ import annotations

import ipaddress
import json
import logging
import os
import re
import shutil
import signal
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


def _cloudflared_download_url() -> str:
    machine = os.uname().machine.lower() if hasattr(os, "uname") else "x86_64"
    asset = "cloudflared-linux-arm64" if machine in ("aarch64", "arm64") else "cloudflared-linux-amd64"
    return f"https://github.com/cloudflare/cloudflared/releases/latest/download/{asset}"


def detect_lan_ip() -> str:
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
    return ""


def read_local_version(base_dir: Path) -> str:
    vfile = base_dir / "VERSION"
    if vfile.is_file():
        return vfile.read_text(encoding="utf-8").strip()
    return "3.2.0"


class HostController:
    """Thread-safe controller backing the Linux Desktop UI and interoperable with Terminal CLI."""

    def __init__(self, base_dir: Path | None = None) -> None:
        self.base_dir = (base_dir or Path(__file__).resolve().parent.parent).resolve()
        self.config_dir = self.base_dir / "config"
        self.logs_dir = self.base_dir / "logs"
        self.run_dir = self.base_dir / "run"
        self.bin_dir = self.base_dir / "bin"
        self.settings_file = self.config_dir / "settings.json"
        self.auth_file = self.config_dir / "auth.json"
        self.blocked_file = self.config_dir / "blocked_ips.json"
        self.requests_file = self.logs_dir / "access_requests.json"

        self.config_dir.mkdir(parents=True, exist_ok=True)
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        self.run_dir.mkdir(parents=True, exist_ok=True)
        (self.run_dir / "tmp").mkdir(parents=True, exist_ok=True)
        self.bin_dir.mkdir(parents=True, exist_ok=True)

        self._lock = threading.Lock()
        self._bwrap_proc: subprocess.Popen | None = None
        self._server_log_fp: Any = None
        self._uvicorn_server: uvicorn.Server | None = None
        self._server_thread: threading.Thread | None = None
        self._tunnel_proc: subprocess.Popen | None = None
        self._tunnel_log_fp: Any = None
        self._active_mode: str = ""
        self._active_local_url: str = ""
        self._active_public_url: str = ""
        self._last_error: str = ""
        self._tunnel_status: str = "Stopped"
        self._sandboxed_active: bool = False

    def get_settings(self) -> HostSettings:
        return load_host_settings(self.settings_file)

    def save_settings(self, settings: HostSettings) -> None:
        save_host_settings(self.settings_file, settings)

    def get_storage_dir(self) -> Path:
        s = self.get_settings()
        p = Path(s.storage_dir).expanduser().resolve() if s.storage_dir else (self.base_dir / "storage").resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p

    def has_users(self) -> bool:
        return len(list_users(self.auth_file)) > 0

    def has_bwrap(self) -> bool:
        return bool(shutil.which("bwrap")) and (self.bin_dir / "run-sandboxed.sh").is_file()

    def find_cloudflared(self) -> Path | None:
        local = self.bin_dir / "cloudflared"
        if local.is_file():
            return local
        found = shutil.which("cloudflared")
        return Path(found) if found else None

    def find_ffmpeg(self) -> Path | None:
        local = self.bin_dir / "ffmpeg"
        if local.is_file():
            return local
        found = shutil.which("ffmpeg")
        return Path(found) if found else None

    def download_cloudflared(self, progress_cb: Callable[[int, int], None] | None = None) -> Path:
        url = _cloudflared_download_url()
        dest = self.bin_dir / "cloudflared"
        tmp_dest = self.bin_dir / ".cloudflared_dl.tmp"
        req = urllib.request.Request(url, headers={"User-Agent": "PocketVault-Linux/1.0"})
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
        os.chmod(dest, 0o755)
        return dest

    def _pid_alive(self, pid_file: Path) -> int | None:
        if not pid_file.is_file():
            return None
        raw = pid_file.read_text(encoding="utf-8").strip()
        if not raw.isdigit():
            return None
        pid = int(raw)
        try:
            os.kill(pid, 0)
            return pid
        except OSError:
            return None

    def is_running(self) -> bool:
        with self._lock:
            if self._bwrap_proc is not None and self._bwrap_proc.poll() is None:
                return True
            if self._server_thread is not None and self._server_thread.is_alive():
                return True
        return self._pid_alive(self.run_dir / "server.pid") is not None

    def status_snapshot(self) -> dict[str, Any]:
        with self._lock:
            bwrap_up = self._bwrap_proc is not None and self._bwrap_proc.poll() is None
            thr_up = self._server_thread is not None and self._server_thread.is_alive()
            tunnel_up = self._tunnel_proc is not None and self._tunnel_proc.poll() is None
            running = bwrap_up or thr_up
            mode = self._active_mode
            local_url = self._active_local_url
            public_url = self._active_public_url
            tunnel_status = self._tunnel_status
            sandboxed = self._sandboxed_active
            last_err = self._last_error

        # Also detect externally started server via ./start.sh
        if not running:
            ext_pid = self._pid_alive(self.run_dir / "server.pid")
            if ext_pid is not None:
                running = True
                sandboxed = True
                addr = (self.run_dir / "server.addr").read_text(encoding="utf-8").strip() if (self.run_dir / "server.addr").is_file() else "127.0.0.1:8765"
                wifi_url = (self.run_dir / "wifi.url").read_text(encoding="utf-8").strip() if (self.run_dir / "wifi.url").is_file() else ""
                tun_url = (self.run_dir / "tunnel.url").read_text(encoding="utf-8").strip() if (self.run_dir / "tunnel.url").is_file() else ""
                if wifi_url:
                    mode = "wifi"
                    port = addr.rsplit(":", 1)[-1]
                    local_url = f"https://127.0.0.1:{port}"
                    public_url = wifi_url
                    tunnel_status = "Wi-Fi HTTPS"
                elif tun_url:
                    mode = "tunnel"
                    local_url = f"http://{addr}"
                    public_url = tun_url
                    tunnel_up = self._pid_alive(self.run_dir / "tunnel.pid") is not None
                    tunnel_status = "Live (Terminal Tunnel)" if tunnel_up else "Stopped"
                else:
                    mode = "local"
                    local_url = f"http://{addr}"
                    public_url = local_url

        return {
            "running": running,
            "mode": mode if running else "",
            "local_url": local_url if running else "",
            "public_url": public_url if running else "",
            "tunnel_alive": tunnel_up,
            "tunnel_status": tunnel_status if running else "Stopped",
            "sandboxed": sandboxed if running else False,
            "last_error": last_err,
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
            requests_file=self.requests_file,
            host=bind_host,
            port=settings.port,
            max_upload_bytes=settings.max_upload_mb * 1024 * 1024,
            session_ttl_seconds=settings.session_ttl_seconds,
            rate_limit_window_seconds=settings.rate_limit_window_seconds,
            rate_limit_max_attempts=settings.rate_limit_max_attempts,
            lockout_seconds=settings.lockout_seconds,
            allow_access_requests=settings.allow_access_requests,
        )

    def start(self, mode: str | None = None) -> dict[str, Any]:
        if not self.has_users():
            raise RuntimeError("No user accounts exist yet. Complete the Setup Wizard first.")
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
                raise RuntimeError("Could not detect a Wi-Fi / LAN IP address.")
            cert_file, key_file = ensure_wifi_cert(self.config_dir, lan_ip)
            bind_host = "0.0.0.0"
            use_ssl = True
            local_url = f"https://127.0.0.1:{settings.port}"
            public_url = f"https://{lan_ip}:{settings.port}"
        elif chosen_mode == "local":
            public_url = local_url

        if chosen_mode == "tunnel" and self.find_cloudflared() is None:
            raise RuntimeError("cloudflared is missing in bin/. Install it in Settings or choose Wi-Fi / Local mode.")

        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            probe.bind((bind_host, settings.port))
        except OSError as exc:
            raise RuntimeError(f"Port {settings.port} is already in use.") from exc
        finally:
            probe.close()

        can_bwrap = (
            settings.use_bwrap_sandbox
            and self.has_bwrap()
            and (self.base_dir / ".venv" / "bin" / "python").is_file()
        )
        storage_dir = self.get_storage_dir()

        if can_bwrap:
            log_fp = open(self.logs_dir / "server.log", "a", encoding="utf-8")
            env = os.environ.copy()
            env.update(
                {
                    "SERVER_HOST": bind_host,
                    "SERVER_PORT": str(settings.port),
                    "SERVER_SSL": "1" if use_ssl else "0",
                    "SERVER_STORAGE_DIR": str(storage_dir),
                    "SERVER_MAX_UPLOAD_MB": str(settings.max_upload_mb),
                    "SERVER_SESSION_TTL": str(settings.session_ttl_seconds),
                    "SERVER_RATE_LIMIT_WINDOW": str(settings.rate_limit_window_seconds),
                    "SERVER_RATE_LIMIT_ATTEMPTS": str(settings.rate_limit_max_attempts),
                    "SERVER_LOCKOUT_SECONDS": str(settings.lockout_seconds),
                    "SERVER_ALLOW_ACCESS_REQUESTS": "1" if settings.allow_access_requests else "0",
                }
            )
            proc = subprocess.Popen(
                [str(self.bin_dir / "run-sandboxed.sh")],
                stdout=log_fp,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                env=env,
            )
            (self.run_dir / "server.pid").write_text(f"{proc.pid}\n", encoding="utf-8")
            (self.run_dir / "server.addr").write_text(f"{bind_host}:{settings.port}\n", encoding="utf-8")
            if use_ssl and public_url:
                (self.run_dir / "wifi.url").write_text(f"{public_url}\n", encoding="utf-8")
            else:
                (self.run_dir / "wifi.url").unlink(missing_ok=True)

            with self._lock:
                self._bwrap_proc = proc
                self._server_log_fp = log_fp
                self._sandboxed_active = True
                self._active_mode = chosen_mode
                self._active_local_url = local_url
                self._active_public_url = public_url
                self._tunnel_status = "Connecting..." if chosen_mode == "tunnel" else "Not used"
                self._last_error = ""
        else:
            cfg = self._build_server_config(settings, bind_host)
            app = create_app(cfg)
            uvi_kwargs: dict[str, Any] = {
                "app": app,
                "host": bind_host,
                "port": settings.port,
                "access_log": False,
                "log_level": "warning",
                "log_config": None,
            }
            if use_ssl and cert_file and key_file:
                uvi_kwargs["ssl_certfile"] = str(cert_file)
                uvi_kwargs["ssl_keyfile"] = str(key_file)
            uvi_server = uvicorn.Server(uvicorn.Config(**uvi_kwargs))
            uvi_server.install_signal_handlers = lambda: None  # type: ignore[method-assign]

            def _run() -> None:
                try:
                    uvi_server.run()
                except Exception as exc:
                    with self._lock:
                        self._last_error = str(exc)

            thread = threading.Thread(target=_run, name="PocketVaultServer", daemon=True)
            with self._lock:
                self._uvicorn_server = uvi_server
                self._server_thread = thread
                self._sandboxed_active = False
                self._active_mode = chosen_mode
                self._active_local_url = local_url
                self._active_public_url = public_url
                self._tunnel_status = "Connecting..." if chosen_mode == "tunnel" else "Not used"
                self._last_error = ""
            thread.start()

        healthy = False
        for _ in range(40):
            if can_bwrap and self._bwrap_proc and self._bwrap_proc.poll() is not None:
                break
            if not can_bwrap and self._server_thread and not self._server_thread.is_alive():
                break
            try:
                with httpx.Client(verify=False, timeout=1.0) as client:
                    if client.get(f"{local_url}/health").status_code == 200:
                        healthy = True
                        break
            except Exception:
                pass
            time.sleep(0.2)

        if not healthy:
            self.stop()
            raise RuntimeError(self._last_error or "Server failed to start (check logs/server.log).")

        if chosen_mode == "tunnel":
            self._start_cloudflared(settings)

        return self.status_snapshot()

    def _start_cloudflared(self, settings: HostSettings) -> None:
        cf_bin = self.find_cloudflared()
        assert cf_bin is not None
        tunnel_log = self.logs_dir / "tunnel.log"
        fp = open(tunnel_log, "w", encoding="utf-8")
        env = os.environ.copy()
        cf_home = self.run_dir / "cf_home"
        cf_home.mkdir(parents=True, exist_ok=True)
        env["HOME"] = str(cf_home)
        env["XDG_CONFIG_HOME"] = str(cf_home)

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

        proc = subprocess.Popen(cmd, stdout=fp, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env)
        (self.run_dir / "tunnel.pid").write_text(f"{proc.pid}\n", encoding="utf-8")
        with self._lock:
            self._tunnel_proc = proc
            self._tunnel_log_fp = fp

        if settings.custom_domain_enabled and settings.cloudflare_tunnel_token:
            for _ in range(15):
                if proc.poll() is not None:
                    with self._lock:
                        self._tunnel_status = "Tunnel exited (check token & logs/tunnel.log)"
                    return
                time.sleep(0.2)
            with self._lock:
                self._tunnel_status = "Connected (Custom Domain)"
            (self.run_dir / "tunnel.url").write_text(f"{self._active_public_url}\n", encoding="utf-8")
            return

        found_url = ""
        for _ in range(60):
            if proc.poll() is not None:
                break
            try:
                text = tunnel_log.read_text(encoding="utf-8", errors="ignore")
                for m in QUICK_TUNNEL_RE.finditer(text):
                    cand = m.group(0)
                    if not cand.endswith(("api.trycloudflare.com", "login.trycloudflare.com", "www.trycloudflare.com")):
                        found_url = cand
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
                (self.run_dir / "tunnel.url").write_text(f"{found_url}\n", encoding="utf-8")
            else:
                self._tunnel_status = "Failed to get tunnel URL (see logs/tunnel.log)"

    def stop(self) -> None:
        with self._lock:
            t_proc = self._tunnel_proc
            t_fp = self._tunnel_log_fp
            b_proc = self._bwrap_proc
            s_fp = self._server_log_fp
            uvi = self._uvicorn_server
            thread = self._server_thread
            self._tunnel_proc = None
            self._tunnel_log_fp = None
            self._bwrap_proc = None
            self._server_log_fp = None
            self._uvicorn_server = None
            self._server_thread = None
            self._active_mode = ""
            self._active_local_url = ""
            self._active_public_url = ""
            self._tunnel_status = "Stopped"
            self._sandboxed_active = False

        for proc in (t_proc, b_proc):
            if proc is not None:
                try:
                    proc.terminate()
                    proc.wait(timeout=4.0)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass

        # Stop any externally launched PIDs if present
        for pf in (self.run_dir / "tunnel.pid", self.run_dir / "server.pid"):
            pid = self._pid_alive(pf)
            if pid is not None:
                try:
                    os.kill(pid, signal.SIGTERM)
                except OSError:
                    pass
            pf.unlink(missing_ok=True)
        for rf in (self.run_dir / "tunnel.url", self.run_dir / "server.addr", self.run_dir / "wifi.url"):
            rf.unlink(missing_ok=True)

        for fp in (t_fp, s_fp):
            if fp is not None:
                try:
                    fp.close()
                except Exception:
                    pass
        if uvi is not None:
            uvi.should_exit = True
        if thread is not None and thread.is_alive():
            thread.join(timeout=5.0)

    def _admin_client(self) -> tuple[httpx.Client, str]:
        snap = self.status_snapshot()
        if not snap["running"] or not snap["local_url"]:
            raise RuntimeError("Server is not running.")
        auth_cfg = load_auth_config(self.auth_file)
        settings = self.get_settings()
        sm = SessionManager(auth_cfg.session_secret, settings.session_ttl_seconds)
        cookie_val, csrf = sm.create_session(auth_cfg.primary_username, client_ip="127.0.0.1", user_agent="PocketVault-Host-UI", is_laptop=True)
        return httpx.Client(base_url=snap["local_url"], verify=False, timeout=4.0, cookies={SESSION_COOKIE_NAME: cookie_val}), csrf

    def list_sessions(self) -> list[dict[str, Any]]:
        if not self.is_running():
            return []
        client, csrf = self._admin_client()
        try:
            r = client.get("/api/admin/sessions")
            return [s for s in (r.json().get("sessions") or []) if not s.get("is_current")] if r.status_code == 200 else []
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
        kicked = 0
        for s in self.list_sessions():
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
            blocked.append({"ip": str(addr), "label": label[:64], "blocked_at": datetime.now(timezone.utc).isoformat()})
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

    def get_users(self) -> list[dict[str, str]]:
        return list_users(self.auth_file)

    def upsert_user(self, username: str, password: str, role: str = "user") -> str:
        return add_or_update_user(self.auth_file, username, password, role=role)

    def delete_user(self, username: str) -> bool:
        return remove_user(self.auth_file, username)

    def get_access_requests(self) -> list[dict[str, str]]:
        return AccessRequestStore(self.requests_file).list_public()

    def approve_access_request(self, request_id: str) -> str:
        item = AccessRequestStore(self.requests_file).pop_by_id(request_id)
        if item is None:
            raise ValueError("Access request no longer exists.")
        add_or_update_hashed_user(self.auth_file, item["username"], item["salt"], item["password_hash"], role="user")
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
            return {"status": "unconfigured", "current": local_ver, "latest": "", "url": "", "message": "Update repository is not configured."}
        req = urllib.request.Request(f"https://api.github.com/repos/{repo}/releases/latest", headers={"Accept": "application/vnd.github+json", "User-Agent": "PocketVault"})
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
