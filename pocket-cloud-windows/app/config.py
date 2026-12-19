"""Runtime configuration and persistent host settings for PocketVault Windows."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


def _safe_chmod(path: Path, mode: int) -> None:
    try:
        os.chmod(path, mode)
    except OSError:
        pass


@dataclass
class HostSettings:
    """User-editable settings stored in config/settings.json."""

    port: int = 8765
    max_upload_mb: int = 2048
    session_ttl_seconds: int = 43200
    rate_limit_window_seconds: int = 300
    rate_limit_max_attempts: int = 5
    lockout_seconds: int = 900
    storage_dir: str = ""
    exposure_mode: str = "tunnel"  # "tunnel" | "wifi" | "local"
    custom_domain_enabled: bool = False
    custom_domain_url: str = ""
    cloudflare_tunnel_token: str = ""
    allow_access_requests: bool = True
    setup_completed: bool = False
    github_repo: str = "RESTOREKONG/pocket-cloud"

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "HostSettings":
        mode = str(data.get("exposure_mode", "tunnel")).strip().lower()
        if mode not in ("tunnel", "wifi", "local"):
            mode = "tunnel"
        return cls(
            port=max(1024, min(65535, int(data.get("port", 8765)))),
            max_upload_mb=max(1, int(data.get("max_upload_mb", 2048))),
            session_ttl_seconds=max(60, int(data.get("session_ttl_seconds", 43200))),
            rate_limit_window_seconds=max(30, int(data.get("rate_limit_window_seconds", 300))),
            rate_limit_max_attempts=max(1, int(data.get("rate_limit_max_attempts", 5))),
            lockout_seconds=max(60, int(data.get("lockout_seconds", 900))),
            storage_dir=str(data.get("storage_dir", "")).strip(),
            exposure_mode=mode,
            custom_domain_enabled=bool(data.get("custom_domain_enabled", False)),
            custom_domain_url=str(data.get("custom_domain_url", "")).strip(),
            cloudflare_tunnel_token=str(data.get("cloudflare_tunnel_token", "")).strip(),
            allow_access_requests=bool(data.get("allow_access_requests", True)),
            setup_completed=bool(data.get("setup_completed", False)),
            github_repo=str(data.get("github_repo") or "RESTOREKONG/pocket-cloud").strip(),
        )


def load_host_settings(settings_file: Path) -> HostSettings:
    """Load config/settings.json safely, falling back to defaults if absent/corrupt."""
    if not settings_file.is_file():
        return HostSettings()
    try:
        raw = json.loads(settings_file.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            return HostSettings.from_dict(raw)
    except Exception:
        pass
    return HostSettings()


def save_host_settings(settings_file: Path, settings: HostSettings) -> None:
    """Atomically write config/settings.json with restrictive permissions."""
    settings_file.parent.mkdir(parents=True, exist_ok=True)
    _safe_chmod(settings_file.parent, 0o700)
    payload = json.dumps(asdict(settings), indent=2) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=".settings_", suffix=".tmp", dir=str(settings_file.parent))
    tmp_path = Path(tmp_name)
    try:
        _safe_chmod(tmp_path, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fp:
            fp.write(payload)
            fp.flush()
            os.fsync(fp.fileno())
        os.replace(tmp_path, settings_file)
        _safe_chmod(settings_file, 0o600)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


@dataclass(frozen=True)
class ServerConfig:
    """Immutable configuration snapshot loaded at process startup."""

    base_dir: Path
    storage_dir: Path
    config_dir: Path
    logs_dir: Path
    auth_file: Path
    settings_file: Path
    audit_log_file: Path
    host: str
    port: int
    max_upload_bytes: int
    session_ttl_seconds: int
    rate_limit_window_seconds: int
    rate_limit_max_attempts: int
    lockout_seconds: int
    allow_access_requests: bool = True

    @classmethod
    def from_env(cls, base_dir: Path | None = None) -> "ServerConfig":
        """Build configuration from environment variables and config/settings.json."""
        root = (base_dir or Path(__file__).resolve().parent.parent).resolve()
        config_dir = Path(os.environ.get("SERVER_CONFIG_DIR", root / "config")).resolve()
        settings_file = config_dir / "settings.json"
        saved = load_host_settings(settings_file)

        env_storage = os.environ.get("SERVER_STORAGE_DIR")
        if env_storage:
            storage_dir = Path(env_storage).resolve()
        elif saved.storage_dir:
            storage_dir = Path(saved.storage_dir).expanduser().resolve()
        else:
            storage_dir = (root / "storage").resolve()

        logs_dir = Path(os.environ.get("SERVER_LOGS_DIR", root / "logs")).resolve()

        max_upload_mb = int(os.environ.get("SERVER_MAX_UPLOAD_MB", str(saved.max_upload_mb)))
        allow_req_env = os.environ.get("SERVER_ALLOW_ACCESS_REQUESTS")
        allow_req = (
            allow_req_env.strip().lower() in ("1", "true", "yes", "on")
            if allow_req_env is not None
            else saved.allow_access_requests
        )
        return cls(
            base_dir=root,
            storage_dir=storage_dir,
            config_dir=config_dir,
            logs_dir=logs_dir,
            auth_file=config_dir / "auth.json",
            settings_file=settings_file,
            audit_log_file=logs_dir / "audit.log",
            host=os.environ.get("SERVER_HOST", "127.0.0.1"),
            port=int(os.environ.get("SERVER_PORT", str(saved.port))),
            max_upload_bytes=max(1, max_upload_mb) * 1024 * 1024,
            session_ttl_seconds=max(60, int(os.environ.get("SERVER_SESSION_TTL", str(saved.session_ttl_seconds)))),
            rate_limit_window_seconds=max(
                30, int(os.environ.get("SERVER_RATE_LIMIT_WINDOW", str(saved.rate_limit_window_seconds)))
            ),
            rate_limit_max_attempts=max(
                1, int(os.environ.get("SERVER_RATE_LIMIT_ATTEMPTS", str(saved.rate_limit_max_attempts)))
            ),
            lockout_seconds=max(60, int(os.environ.get("SERVER_LOCKOUT_SECONDS", str(saved.lockout_seconds)))),
            allow_access_requests=allow_req,
        )
