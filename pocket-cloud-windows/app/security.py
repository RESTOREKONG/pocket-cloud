"""Security primitives: multi-user scrypt auth, signed sessions, CSRF, rate limiting, IP blocks, access requests, and path sandboxing."""

from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import json
import os
import secrets
import tempfile
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from fastapi import Request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

SCRYPT_N = 16384
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 64
SCRYPT_MAXMEM = 64 * 1024 * 1024

SESSION_COOKIE_NAME = "pocketvault_session"


def _safe_chmod(path: Path, mode: int) -> None:
    try:
        os.chmod(path, mode)
    except OSError:
        pass


# Strictly non-executable preview allowlist (never allow HTML, SVG, JS, XML).
NATIVE_VIDEO_MIME_TYPES: dict[str, str] = {
    ".mp4": "video/mp4",
    ".m4v": "video/mp4",
    ".mov": "video/quicktime",
    ".webm": "video/webm",
    ".ogv": "video/ogg",
    ".3gp": "video/3gpp",
}

TRANSCODE_VIDEO_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".mkv",
        ".avi",
        ".flv",
        ".wmv",
        ".ts",
        ".mts",
        ".m2ts",
        ".mpg",
        ".mpeg",
        ".vob",
    }
)

SAFE_PREVIEW_MIME_TYPES: dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".pdf": "application/pdf",
    **NATIVE_VIDEO_MIME_TYPES,
    ".mp3": "audio/mpeg",
    ".mp2": "audio/mpeg",
    ".wav": "audio/wav",
    ".ogg": "audio/ogg",
    ".oga": "audio/ogg",
    ".opus": "audio/opus",
    ".m4a": "audio/mp4",
    ".m4b": "audio/mp4",
    ".m4p": "audio/mp4",
    ".aac": "audio/aac",
    ".flac": "audio/flac",
    ".weba": "audio/webm",
    ".amr": "audio/amr",
    ".wma": "audio/x-ms-wma",
    ".aiff": "audio/aiff",
    ".aif": "audio/aiff",
    ".caf": "audio/x-caf",
    ".3ga": "audio/3gpp",
    ".mid": "audio/midi",
    ".midi": "audio/midi",
    ".txt": "text/plain; charset=utf-8",
    ".md": "text/plain; charset=utf-8",
    ".log": "text/plain; charset=utf-8",
    ".json": "text/plain; charset=utf-8",
    ".csv": "text/plain; charset=utf-8",
    ".py": "text/plain; charset=utf-8",
    ".sh": "text/plain; charset=utf-8",
    ".yaml": "text/plain; charset=utf-8",
    ".yml": "text/plain; charset=utf-8",
    ".toml": "text/plain; charset=utf-8",
    ".ini": "text/plain; charset=utf-8",
    ".conf": "text/plain; charset=utf-8",
}


class PathSecurityError(ValueError):
    """Raised when a requested path violates storage sandbox rules."""


class AuthNotConfiguredError(RuntimeError):
    """Raised when auth.json does not exist or is invalid."""


@dataclass(frozen=True)
class UserRecord:
    """Single user credential entry inside config/auth.json."""

    username: str
    salt_b64: str
    password_hash_b64: str
    role: str = "user"
    created_at: str = ""


@dataclass(frozen=True)
class AuthConfig:
    """Loaded multi-user credentials from config/auth.json."""

    users: tuple[UserRecord, ...]
    session_secret: str

    @property
    def primary_username(self) -> str:
        return self.users[0].username

    def find_user(self, username: str) -> UserRecord | None:
        target = username.strip().encode("utf-8")
        matched: UserRecord | None = None
        for rec in self.users:
            if hmac.compare_digest(target, rec.username.encode("utf-8")):
                matched = rec
        return matched


@dataclass(frozen=True)
class SessionData:
    """Authenticated user session decoded from signed cookie."""

    username: str
    csrf_token: str
    session_id: str = ""


def hash_password(password: str, salt: bytes | None = None) -> tuple[str, str]:
    """Hash a password using scrypt and return base64-encoded (salt, digest)."""
    if not password:
        raise ValueError("Password cannot be empty")
    raw_salt = salt if salt is not None else secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=raw_salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=SCRYPT_DKLEN,
        maxmem=SCRYPT_MAXMEM,
    )
    return (
        base64.b64encode(raw_salt).decode("ascii"),
        base64.b64encode(digest).decode("ascii"),
    )


def verify_password(password: str, salt_b64: str, expected_hash_b64: str) -> bool:
    """Verify a password against a stored scrypt salt and digest in constant time."""
    try:
        raw_salt = base64.b64decode(salt_b64.encode("ascii"), validate=True)
        expected_digest = base64.b64decode(expected_hash_b64.encode("ascii"), validate=True)
        actual_digest = hashlib.scrypt(
            password.encode("utf-8"),
            salt=raw_salt,
            n=SCRYPT_N,
            r=SCRYPT_R,
            p=SCRYPT_P,
            dklen=len(expected_digest),
            maxmem=SCRYPT_MAXMEM,
        )
    except Exception:
        return False
    return hmac.compare_digest(actual_digest, expected_digest)


def load_auth_config(auth_file: Path) -> AuthConfig:
    """Read and validate multi-user (or legacy single-user) credentials from disk."""
    if not auth_file.exists():
        raise AuthNotConfiguredError(
            f"Missing {auth_file}. Complete first-time setup first."
        )
    try:
        payload = json.loads(auth_file.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("auth.json must be an object")
        session_secret = str(payload.get("session_secret", ""))
        if len(session_secret) < 24:
            raise ValueError("Missing or short session_secret")

        records: list[UserRecord] = []
        seen_names: set[str] = set()
        raw_users = payload.get("users")
        if isinstance(raw_users, list) and raw_users:
            for item in raw_users:
                if not isinstance(item, dict):
                    continue
                uname = str(item.get("username", "")).strip()
                salt = str(item.get("salt", ""))
                pwhash = str(item.get("password_hash", ""))
                role = str(item.get("role", "user")).strip() or "user"
                created_at = str(item.get("created_at", ""))[:40]
                if not uname or not salt or not pwhash:
                    raise ValueError("Incomplete user record")
                if uname.casefold() in seen_names:
                    raise ValueError("Duplicate username in auth.json")
                seen_names.add(uname.casefold())
                records.append(
                    UserRecord(
                        username=uname,
                        salt_b64=salt,
                        password_hash_b64=pwhash,
                        role=role,
                        created_at=created_at,
                    )
                )
        else:
            # Legacy single-user schema
            uname = str(payload.get("username", "")).strip()
            salt = str(payload.get("salt", ""))
            pwhash = str(payload.get("password_hash", ""))
            if not uname or not salt or not pwhash:
                raise ValueError("Incomplete auth configuration")
            records.append(
                UserRecord(
                    username=uname,
                    salt_b64=salt,
                    password_hash_b64=pwhash,
                    role="admin",
                    created_at=str(payload.get("created_at", ""))[:40],
                )
            )

        if not records:
            raise ValueError("No users configured")
    except Exception as exc:
        raise AuthNotConfiguredError(f"Invalid auth configuration in {auth_file}: {exc}") from exc

    return AuthConfig(users=tuple(records), session_secret=session_secret)


@dataclass
class ActiveSession:
    """Tracked active session metadata for host-admin visibility and kicking."""

    session_id: str
    username: str
    client_ip: str
    device_label: str
    is_laptop: bool
    created_wall: float
    last_seen_wall: float
    expires_mono: float


def describe_device(user_agent: str | None) -> str:
    """Convert a raw User-Agent string into a concise, safe device label."""
    ua = (user_agent or "").strip()
    if not ua:
        return "Unknown device"

    ua_low = ua.lower()
    if "iphone" in ua_low:
        os_name = "iPhone"
    elif "ipad" in ua_low:
        os_name = "iPad"
    elif "android" in ua_low:
        os_name = "Android"
    elif "windows" in ua_low:
        os_name = "Windows"
    elif "macintosh" in ua_low or "mac os" in ua_low:
        os_name = "Mac"
    elif "linux" in ua_low:
        os_name = "Linux"
    elif "curl/" in ua_low or "python" in ua_low or "httpx" in ua_low:
        return "CLI / Host App"
    else:
        os_name = "Device"

    if "firefox/" in ua_low:
        browser = "Firefox"
    elif "edg/" in ua_low:
        browser = "Edge"
    elif "opr/" in ua_low or "opera" in ua_low:
        browser = "Opera"
    elif "chrome/" in ua_low or "crios/" in ua_low:
        browser = "Chrome"
    elif "safari/" in ua_low:
        browser = "Safari"
    else:
        browser = "Browser"

    return f"{os_name} • {browser}"


class SessionManager:
    """Signed HttpOnly cookie session manager with CSRF, active tracking, and revocation."""

    MAX_REVOKED_ENTRIES = 10_000
    MAX_ACTIVE_ENTRIES = 1_000

    def __init__(self, session_secret: str, ttl_seconds: int) -> None:
        self._serializer = URLSafeTimedSerializer(session_secret, salt="pocketvault-session-v1")
        self._ttl_seconds = ttl_seconds
        self._lock = threading.Lock()
        self._revoked: dict[str, float] = {}
        self._active: dict[str, ActiveSession] = {}

    def _prune_locked(self, now_mono: float) -> None:
        expired_rev = [sid for sid, exp in self._revoked.items() if exp <= now_mono]
        for sid in expired_rev:
            del self._revoked[sid]
        while len(self._revoked) > self.MAX_REVOKED_ENTRIES:
            oldest = next(iter(self._revoked))
            del self._revoked[oldest]

        expired_act = [sid for sid, sess in self._active.items() if sess.expires_mono <= now_mono]
        for sid in expired_act:
            del self._active[sid]
        while len(self._active) > self.MAX_ACTIVE_ENTRIES:
            oldest = min(self._active, key=lambda k: self._active[k].last_seen_wall)
            del self._active[oldest]

    def create_session(
        self,
        username: str,
        *,
        client_ip: str = "unknown",
        user_agent: str = "",
        is_laptop: bool = False,
    ) -> tuple[str, str]:
        """Return (signed_cookie_value, csrf_token) and register active session."""
        csrf_token = secrets.token_urlsafe(32)
        session_id = secrets.token_urlsafe(16)
        cookie_val = self._serializer.dumps({"u": username, "c": csrf_token, "j": session_id})
        now_mono = time.monotonic()
        now_wall = time.time()
        with self._lock:
            self._prune_locked(now_mono)
            self._active[session_id] = ActiveSession(
                session_id=session_id,
                username=username,
                client_ip=client_ip,
                device_label=describe_device(user_agent),
                is_laptop=is_laptop,
                created_wall=now_wall,
                last_seen_wall=now_wall,
                expires_mono=now_mono + self._ttl_seconds,
            )
        return cookie_val, csrf_token

    def verify_session(self, cookie_val: str | None) -> SessionData | None:
        """Decode and validate signature, expiration, and revocation, returning None if invalid."""
        if not cookie_val:
            return None
        try:
            data = self._serializer.loads(cookie_val, max_age=self._ttl_seconds)
        except (BadSignature, SignatureExpired):
            return None
        if not isinstance(data, dict):
            return None
        username = data.get("u")
        csrf_token = data.get("c")
        session_id = data.get("j")
        if (
            not isinstance(username, str)
            or not isinstance(csrf_token, str)
            or not isinstance(session_id, str)
        ):
            return None
        if not username or not csrf_token or not session_id:
            return None
        now_mono = time.monotonic()
        with self._lock:
            self._prune_locked(now_mono)
            if session_id in self._revoked:
                return None
        return SessionData(username=username, csrf_token=csrf_token, session_id=session_id)

    def touch_session(
        self,
        session: SessionData,
        *,
        client_ip: str,
        user_agent: str,
        is_laptop: bool,
    ) -> None:
        """Update activity timestamp and metadata for an active session."""
        now_mono = time.monotonic()
        now_wall = time.time()
        label = describe_device(user_agent)
        with self._lock:
            self._prune_locked(now_mono)
            if session.session_id in self._revoked:
                return
            existing = self._active.get(session.session_id)
            if existing is None:
                self._active[session.session_id] = ActiveSession(
                    session_id=session.session_id,
                    username=session.username,
                    client_ip=client_ip,
                    device_label=label,
                    is_laptop=is_laptop,
                    created_wall=now_wall,
                    last_seen_wall=now_wall,
                    expires_mono=now_mono + self._ttl_seconds,
                )
            else:
                existing.client_ip = client_ip
                if user_agent.strip():
                    existing.device_label = label
                existing.is_laptop = is_laptop
                existing.last_seen_wall = now_wall

    def active_count(self) -> int:
        now_mono = time.monotonic()
        with self._lock:
            self._prune_locked(now_mono)
            return len(self._active)

    def list_sessions(self, current_session_id: str) -> list[dict[str, Any]]:
        now_mono = time.monotonic()
        now_wall = time.time()
        with self._lock:
            self._prune_locked(now_mono)
            items = list(self._active.values())

        items.sort(key=lambda s: (s.session_id != current_session_id, -s.last_seen_wall))
        out: list[dict[str, Any]] = []
        for s in items:
            out.append(
                {
                    "session_id": s.session_id,
                    "username": s.username,
                    "client_ip": s.client_ip,
                    "device_label": s.device_label,
                    "is_laptop": s.is_laptop,
                    "is_current": s.session_id == current_session_id,
                    "created_at": datetime.fromtimestamp(s.created_wall, tz=timezone.utc).isoformat(),
                    "last_seen_at": datetime.fromtimestamp(s.last_seen_wall, tz=timezone.utc).isoformat(),
                    "idle_seconds": max(0, int(now_wall - s.last_seen_wall)),
                }
            )
        return out

    def revoke_session_id(self, session_id: str) -> bool:
        if not session_id:
            return False
        now_mono = time.monotonic()
        with self._lock:
            self._prune_locked(now_mono)
            existed = self._active.pop(session_id, None) is not None
            self._revoked[session_id] = now_mono + self._ttl_seconds
            return existed

    def revoke_all_except(self, keep_session_id: str) -> int:
        now_mono = time.monotonic()
        kicked = 0
        with self._lock:
            self._prune_locked(now_mono)
            for sid in list(self._active):
                if sid == keep_session_id:
                    continue
                del self._active[sid]
                self._revoked[sid] = now_mono + self._ttl_seconds
                kicked += 1
        return kicked

    def revoke_by_ip(self, client_ip: str) -> int:
        target = normalize_ip(client_ip)
        if not target:
            return 0
        now_mono = time.monotonic()
        kicked = 0
        with self._lock:
            self._prune_locked(now_mono)
            for sid in list(self._active):
                if normalize_ip(self._active[sid].client_ip) == target:
                    del self._active[sid]
                    self._revoked[sid] = now_mono + self._ttl_seconds
                    kicked += 1
        return kicked

    def revoke_by_username(self, username: str) -> int:
        target = username.strip().casefold()
        if not target:
            return 0
        now_mono = time.monotonic()
        kicked = 0
        with self._lock:
            self._prune_locked(now_mono)
            for sid in list(self._active):
                if self._active[sid].username.strip().casefold() == target:
                    del self._active[sid]
                    self._revoked[sid] = now_mono + self._ttl_seconds
                    kicked += 1
        return kicked

    def revoke_session(self, cookie_val: str | None) -> None:
        if not cookie_val:
            return
        try:
            data = self._serializer.loads(cookie_val, max_age=self._ttl_seconds)
        except (BadSignature, SignatureExpired):
            return
        if not isinstance(data, dict):
            return
        session_id = data.get("j")
        if not isinstance(session_id, str) or not session_id:
            return
        self.revoke_session_id(session_id)

    @staticmethod
    def verify_csrf(session: SessionData, supplied_token: str | None) -> bool:
        if not supplied_token:
            return False
        return hmac.compare_digest(session.csrf_token, supplied_token)


class LoginRateLimiter:
    """In-memory brute-force protection with per-IP tracking and global circuit breaker."""

    def __init__(self, window_seconds: int, max_attempts: int, lockout_seconds: int) -> None:
        self._window = window_seconds
        self._max_attempts = max_attempts
        self._lockout = lockout_seconds
        self._lock = threading.Lock()
        self._attempts: dict[str, list[float]] = {}
        self._locked_until: dict[str, float] = {}
        self._global_failures: list[float] = []

    def check_allowed(self, client_ip: str) -> tuple[bool, int]:
        now = time.monotonic()
        with self._lock:
            self._prune(now)
            global_lock = self._locked_until.get("__global__", 0.0)
            if global_lock > now:
                return False, max(1, int(global_lock - now))

            ip_lock = self._locked_until.get(client_ip, 0.0)
            if ip_lock > now:
                return False, max(1, int(ip_lock - now))

            return True, 0

    def record_failure(self, client_ip: str) -> int:
        now = time.monotonic()
        with self._lock:
            self._prune(now)
            history = self._attempts.setdefault(client_ip, [])
            history.append(now)
            self._global_failures.append(now)

            if len(history) >= self._max_attempts:
                self._locked_until[client_ip] = now + self._lockout
                self._attempts.pop(client_ip, None)
                return self._lockout

            if len(self._global_failures) >= self._max_attempts * 5:
                self._locked_until["__global__"] = now + min(self._lockout, 300)
                self._global_failures.clear()
                return min(self._lockout, 300)

            return 0

    def record_success(self, client_ip: str) -> None:
        with self._lock:
            self._attempts.pop(client_ip, None)
            self._locked_until.pop(client_ip, None)

    def _prune(self, now: float) -> None:
        cutoff = now - self._window
        for key in list(self._attempts):
            kept = [ts for ts in self._attempts[key] if ts > cutoff]
            if kept:
                self._attempts[key] = kept
            else:
                del self._attempts[key]
        for key in list(self._locked_until):
            if self._locked_until[key] <= now:
                del self._locked_until[key]
        self._global_failures = [ts for ts in self._global_failures if ts > cutoff]


def is_laptop_admin(request: Request) -> bool:
    """Return True only when the request comes directly from the host loopback without proxy headers."""
    proxy_headers = ("cf-connecting-ip", "cf-ray", "x-forwarded-for", "x-real-ip", "forwarded")
    if any(h in request.headers for h in proxy_headers):
        return False
    peer = request.client.host if request.client else ""
    return peer in ("127.0.0.1", "::1", "testclient")


def normalize_ip(ip_str: str | None) -> str:
    raw = (ip_str or "").strip()
    if not raw:
        return ""
    try:
        return str(ipaddress.ip_address(raw))
    except ValueError:
        return raw


def load_blocked_ips(block_file: Path) -> list[dict[str, str]]:
    if not block_file.exists():
        return []
    try:
        payload = json.loads(block_file.read_text(encoding="utf-8"))
    except Exception:
        return []
    raw_list = payload.get("blocked") if isinstance(payload, dict) else []
    if not isinstance(raw_list, list):
        return []

    seen: set[str] = set()
    out: list[dict[str, str]] = []
    for item in raw_list:
        if not isinstance(item, dict):
            continue
        ip_norm = normalize_ip(str(item.get("ip", "")))
        if not ip_norm or ip_norm in seen:
            continue
        seen.add(ip_norm)
        out.append(
            {
                "ip": ip_norm,
                "label": str(item.get("label", ""))[:64],
                "blocked_at": str(item.get("blocked_at", ""))[:40],
            }
        )
    return out


def write_blocked_ips(block_file: Path, records: list[dict[str, str]]) -> None:
    block_file.parent.mkdir(parents=True, exist_ok=True)
    _safe_chmod(block_file.parent, 0o700)
    payload = json.dumps({"blocked": records}, indent=2) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=".blocked_", suffix=".tmp", dir=str(block_file.parent))
    tmp_path = Path(tmp_name)
    try:
        _safe_chmod(tmp_path, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fp:
            fp.write(payload)
            fp.flush()
            os.fsync(fp.fileno())
        os.replace(tmp_path, block_file)
        _safe_chmod(block_file, 0o600)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


class IpBlockStore:
    """Thread-safe blocked-IP checker that auto-reloads when config/blocked_ips.json changes."""

    def __init__(self, block_file: Path) -> None:
        self._block_file = block_file
        self._lock = threading.Lock()
        self._stamp: tuple[int, int, int] | None = None
        self._blocked: set[str] = set()

    def _reload_if_needed_locked(self) -> None:
        try:
            st = self._block_file.stat()
        except FileNotFoundError:
            self._stamp = None
            self._blocked = set()
            return
        stamp = (st.st_mtime_ns, st.st_size, st.st_ino)
        if stamp != self._stamp:
            self._blocked = {rec["ip"] for rec in load_blocked_ips(self._block_file)}
            self._stamp = stamp

    def is_blocked(self, client_ip: str) -> bool:
        norm = normalize_ip(client_ip)
        if not norm:
            return False
        with self._lock:
            self._reload_if_needed_locked()
            return norm in self._blocked


class AccessRequestStore:
    """Thread-safe store for guest account requests awaiting host approval."""

    MAX_PENDING = 50

    def __init__(self, requests_file: Path) -> None:
        self._file = requests_file
        self._lock = threading.Lock()

    def _load_locked(self) -> list[dict[str, str]]:
        if not self._file.is_file():
            return []
        try:
            data = json.loads(self._file.read_text(encoding="utf-8"))
        except Exception:
            return []
        items = data.get("requests") if isinstance(data, dict) else []
        return [item for item in items if isinstance(item, dict)] if isinstance(items, list) else []

    def _save_locked(self, items: list[dict[str, str]]) -> None:
        self._file.parent.mkdir(parents=True, exist_ok=True)
        _safe_chmod(self._file.parent, 0o700)
        fd, tmp_name = tempfile.mkstemp(prefix=".req_", suffix=".tmp", dir=str(self._file.parent))
        tmp_path = Path(tmp_name)
        try:
            _safe_chmod(tmp_path, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as fp:
                json.dump({"requests": items}, fp, indent=2)
                fp.write("\n")
                fp.flush()
                os.fsync(fp.fileno())
            os.replace(tmp_path, self._file)
            _safe_chmod(self._file, 0o600)
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise

    def list_public(self) -> list[dict[str, str]]:
        """Return pending requests without password hashes."""
        with self._lock:
            items = self._load_locked()
        return [
            {
                "id": str(r.get("id", "")),
                "username": str(r.get("username", "")),
                "client_ip": str(r.get("client_ip", "")),
                "device": str(r.get("device", "")),
                "note": str(r.get("note", "")),
                "requested_at": str(r.get("requested_at", "")),
            }
            for r in items
        ]

    def submit(
        self,
        username: str,
        salt_b64: str,
        password_hash_b64: str,
        *,
        client_ip: str,
        device_label: str,
        note: str = "",
    ) -> dict[str, str]:
        clean_note = "".join(ch if ord(ch) >= 32 and ch != "\x7f" else " " for ch in note).strip()[:200]
        with self._lock:
            items = self._load_locked()
            if len(items) >= self.MAX_PENDING:
                raise ValueError("Too many pending access requests right now. Please ask the host.")
            if any(str(r.get("username", "")).strip().casefold() == username.casefold() for r in items):
                raise ValueError("An access request for this username is already pending.")

            rec = {
                "id": secrets.token_hex(8),
                "username": username,
                "salt": salt_b64,
                "password_hash": password_hash_b64,
                "client_ip": str(client_ip)[:64],
                "device": str(device_label)[:64],
                "note": clean_note,
                "requested_at": datetime.now(timezone.utc).isoformat(),
            }
            items.append(rec)
            self._save_locked(items)
            return {
                "id": rec["id"],
                "username": rec["username"],
                "requested_at": rec["requested_at"],
            }

    def pop_by_id(self, request_id: str) -> dict[str, str] | None:
        with self._lock:
            items = self._load_locked()
            found: dict[str, str] | None = None
            kept: list[dict[str, str]] = []
            for item in items:
                if found is None and item.get("id") == request_id:
                    found = item
                else:
                    kept.append(item)
            if found is not None:
                self._save_locked(kept)
            return found


def get_client_ip(request: Request) -> str:
    peer = request.client.host if request.client else "unknown"
    if peer in ("127.0.0.1", "::1"):
        cf_ip = request.headers.get("cf-connecting-ip", "").strip()
        if cf_ip and len(cf_ip) <= 64:
            return cf_ip
    return peer


def is_https_request(request: Request) -> bool:
    if request.url.scheme == "https":
        return True
    proto = request.headers.get("x-forwarded-proto", "").lower().strip()
    if proto == "https":
        return True
    if "cf-ray" in request.headers:
        return True
    return False


class PathSandbox:
    """Enforces strict containment of all file operations inside storage_root."""

    TEMP_PREFIX = ".pocketvault_tmp_"

    def __init__(self, storage_root: Path) -> None:
        storage_root.mkdir(parents=True, exist_ok=True)
        self.root = Path(os.path.realpath(storage_root))

    MAX_SEGMENT_CHARS = 200
    MAX_SEGMENT_BYTES = 255

    @classmethod
    def validate_segment(cls, segment: str) -> str:
        if not segment or segment in (".", ".."):
            raise PathSecurityError("Invalid name")
        if len(segment) > cls.MAX_SEGMENT_CHARS or len(segment.encode("utf-8")) > cls.MAX_SEGMENT_BYTES:
            raise PathSecurityError("Name is too long (max 200 characters / 255 UTF-8 bytes)")
        if "/" in segment or "\\" in segment or "\x00" in segment:
            raise PathSecurityError("Path separators and null bytes are not allowed in names")
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in segment):
            raise PathSecurityError("Control characters are not allowed in names")
        if segment.startswith(cls.TEMP_PREFIX):
            raise PathSecurityError("Reserved internal prefix")
        cleaned = segment.strip()
        if not cleaned or cleaned in (".", ".."):
            raise PathSecurityError("Invalid name")
        return segment

    def normalize_rel_parts(self, rel_path: str | None) -> list[str]:
        if not rel_path:
            return []
        if "\x00" in rel_path or "\\" in rel_path:
            raise PathSecurityError("Illegal characters in path")
        raw = rel_path.strip("/")
        if not raw:
            return []
        parts = raw.split("/")
        return [self.validate_segment(part) for part in parts]

    def resolve_path(
        self,
        rel_path: str | None,
        *,
        must_exist: bool = False,
        allow_root: bool = False,
    ) -> tuple[Path, str]:
        parts = self.normalize_rel_parts(rel_path)
        if not parts and not allow_root:
            raise PathSecurityError("Root path is not permitted for this operation")

        current = self.root
        for part in parts:
            current = current / part
            if current.is_symlink():
                raise PathSecurityError("Symbolic links are blocked by storage sandbox")

        resolved = Path(os.path.realpath(current))
        if not resolved.is_relative_to(self.root):
            raise PathSecurityError("Path escapes storage sandbox")

        if must_exist and not resolved.exists():
            raise FileNotFoundError("Target does not exist")

        return resolved, "/".join(parts)

    def ensure_no_symlinks_in_tree(self, target: Path) -> None:
        if target.is_symlink():
            raise PathSecurityError("Symbolic links are blocked by storage sandbox")
        if target.is_dir():
            for root, dirs, files in os.walk(target, followlinks=False):
                root_path = Path(root)
                for name in list(dirs) + list(files):
                    if (root_path / name).is_symlink():
                        raise PathSecurityError("Symbolic links are blocked by storage sandbox")

    @staticmethod
    def sanitize_upload_filename(raw_filename: str | None) -> str:
        if not raw_filename:
            raise PathSecurityError("Missing filename")
        basename = raw_filename.replace("\\", "/").split("/")[-1].strip()
        if basename in (".", ".."):
            raise PathSecurityError("Invalid upload filename")
        return PathSandbox.validate_segment(basename)

    @staticmethod
    def safe_preview_mime(path: Path) -> str | None:
        return SAFE_PREVIEW_MIME_TYPES.get(path.suffix.lower())

    @staticmethod
    def native_video_mime(path: Path) -> str | None:
        return NATIVE_VIDEO_MIME_TYPES.get(path.suffix.lower())

    @staticmethod
    def is_transcode_video(path: Path) -> bool:
        return path.suffix.lower() in TRANSCODE_VIDEO_EXTENSIONS

    def to_rel_path(self, abs_path: Path) -> str:
        resolved = Path(os.path.realpath(abs_path))
        if not resolved.is_relative_to(self.root):
            raise PathSecurityError("Path escapes storage sandbox")
        if resolved == self.root:
            return ""
        return resolved.relative_to(self.root).as_posix()


def _truncate_utf8(text: str, max_chars: int, max_bytes: int) -> str:
    if max_chars <= 0 or max_bytes <= 0:
        return ""
    out: list[str] = []
    byte_total = 0
    for ch in text:
        if len(out) >= max_chars:
            break
        ch_bytes = len(ch.encode("utf-8"))
        if byte_total + ch_bytes > max_bytes:
            break
        out.append(ch)
        byte_total += ch_bytes
    return "".join(out)


def _format_indexed_filename(filename: str, idx: int) -> str:
    tag = f" ({idx})"
    stem = Path(filename).stem
    suffix = Path(filename).suffix
    tag_bytes = len(tag.encode("utf-8"))

    max_stem_chars = PathSandbox.MAX_SEGMENT_CHARS - len(tag) - len(suffix)
    max_stem_bytes = PathSandbox.MAX_SEGMENT_BYTES - tag_bytes - len(suffix.encode("utf-8"))
    if max_stem_chars >= 1 and max_stem_bytes >= 1:
        fitted_stem = _truncate_utf8(stem, max_stem_chars, max_stem_bytes).rstrip()
        if fitted_stem:
            return f"{fitted_stem}{tag}{suffix}"

    base_fit = _truncate_utf8(
        filename,
        PathSandbox.MAX_SEGMENT_CHARS - len(tag),
        PathSandbox.MAX_SEGMENT_BYTES - tag_bytes,
    ).rstrip()
    return f"{base_fit or 'file'}{tag}"


def place_uploaded_file(
    src_tmp: Path,
    dest_dir: Path,
    filename: str,
    *,
    overwrite: bool,
    lock: threading.Lock,
) -> Path:
    if overwrite:
        dest_path = dest_dir / filename
        if dest_path.is_symlink():
            raise PathSecurityError("Symbolic links are blocked")
        if dest_path.is_dir():
            raise IsADirectoryError(f"Cannot overwrite directory '{filename}'")
        os.replace(src_tmp, dest_path)
        return dest_path

    with lock:
        for idx in range(0, 10000):
            cand_name = filename if idx == 0 else _format_indexed_filename(filename, idx)
            candidate = dest_dir / cand_name
            if candidate.is_symlink():
                continue
            try:
                os.link(src_tmp, candidate)
                src_tmp.unlink(missing_ok=True)
                return candidate
            except FileExistsError:
                continue
            except OSError:
                if not candidate.exists() and not candidate.is_symlink():
                    os.replace(src_tmp, candidate)
                    return candidate
        raise FileExistsError("Too many conflicting filenames")


def iter_safe_children(directory: Path) -> Iterable[os.DirEntry[str]]:
    with os.scandir(directory) as it:
        for entry in it:
            if entry.is_symlink():
                continue
            if entry.name.startswith(PathSandbox.TEMP_PREFIX):
                continue
            yield entry
