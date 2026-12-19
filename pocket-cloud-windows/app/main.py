"""PocketVault FastAPI application: multi-user, cross-platform personal cloud & streaming server."""

from __future__ import annotations

import asyncio
import errno
import html
import json
import os
import re
import secrets
import shutil
import stat
import tempfile
import threading
import time
import urllib.parse
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, TypeVar

from fastapi import FastAPI, HTTPException, Query, Request, status
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile as StarletteUploadFile
from starlette.formparsers import MultiPartException

from app.audit import AuditLogger
from app.config import ServerConfig, load_host_settings
from app.security import (
    SESSION_COOKIE_NAME,
    AccessRequestStore,
    AuthConfig,
    AuthNotConfiguredError,
    IpBlockStore,
    LoginRateLimiter,
    PathSandbox,
    PathSecurityError,
    SessionData,
    SessionManager,
    describe_device,
    get_client_ip,
    hash_password,
    is_https_request,
    is_laptop_admin,
    iter_safe_children,
    load_auth_config,
    normalize_ip,
    place_uploaded_file,
    verify_password,
)
from app.setup_auth import (
    add_or_update_hashed_user,
    add_or_update_user,
    list_users,
    remove_user,
    validate_password,
    validate_username,
)
from app.streaming import (
    COPY_COMPAT_VIDEO_CODECS,
    MAX_START_SECONDS,
    VALID_STREAM_QUALITIES,
    TranscodeLimiter,
    build_ffmpeg_args,
    can_decode_video,
    has_ffmpeg,
    probe_video,
    start_ffmpeg_stream,
)

APP_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = APP_DIR / "templates"
STATIC_DIR = APP_DIR / "static"

STAGING_DIR_NAME = f"{PathSandbox.TEMP_PREFIX}uploads"
STALE_TEMP_AGE_SECONDS = 24 * 3600
MAX_ACTIVE_STAGED_UPLOADS = 50
MAX_CHUNK_BYTES = 64 * 1024 * 1024
MAX_JSON_BODY_BYTES = 64 * 1024
MAX_ZIP_ENTRIES = 10_000
MAX_SEARCH_RESULTS = 250
MAX_USERNAME_LEN = 64
MAX_PASSWORD_LEN = 512
UPLOAD_ID_RE = re.compile(r"^[A-Za-z0-9_-]{16,64}$")
TModel = TypeVar("TModel", bound=BaseModel)

_DUMMY_SALT_B64, _DUMMY_HASH_B64 = hash_password("pocketvault-dummy-timing-guard")


def _safe_chmod(path: Path, mode: int) -> None:
    try:
        os.chmod(path, mode)
    except OSError:
        pass


class LoginPayload(BaseModel):
    username: str = Field(..., min_length=1, max_length=MAX_USERNAME_LEN)
    password: str = Field(..., min_length=1, max_length=MAX_PASSWORD_LEN)


class AccessRequestPayload(BaseModel):
    username: str = Field(..., min_length=1, max_length=MAX_USERNAME_LEN)
    password: str = Field(..., min_length=10, max_length=MAX_PASSWORD_LEN)
    note: str = Field(default="", max_length=200)


class AdminUserCreatePayload(BaseModel):
    username: str = Field(..., min_length=1, max_length=MAX_USERNAME_LEN)
    password: str = Field(..., min_length=10, max_length=MAX_PASSWORD_LEN)
    role: str = Field(default="user", max_length=16)


class AdminUserDeletePayload(BaseModel):
    username: str = Field(..., min_length=1, max_length=MAX_USERNAME_LEN)


class AdminRequestActionPayload(BaseModel):
    request_id: str = Field(..., min_length=8, max_length=64)


class MkdirPayload(BaseModel):
    parent: str = ""
    name: str = Field(..., min_length=1, max_length=200)


class MovePayload(BaseModel):
    path: str = Field(..., min_length=1)
    dest_dir: str = ""


class DeletePayload(BaseModel):
    path: str = Field(..., min_length=1)


class UploadInitPayload(BaseModel):
    path: str = ""
    filename: str = Field(..., min_length=1, max_length=255)
    total_size: int = Field(..., ge=0)
    overwrite: bool = False


class UploadCompletePayload(BaseModel):
    upload_id: str = Field(..., min_length=16, max_length=64)


class KickSessionPayload(BaseModel):
    session_id: str | None = Field(default=None, min_length=8, max_length=64)
    ip: str | None = Field(default=None, min_length=1, max_length=64)
    all_others: bool = False


class VideoCommentPayload(BaseModel):
    path: str = Field(..., min_length=1)
    text: str = Field(..., min_length=1, max_length=500)


class VideoCommentStore:
    """Thread-safe JSON store for per-video comments persisted inside logs/comments.json."""

    MAX_COMMENTS_PER_VIDEO = 200

    def __init__(self, comments_file: Path) -> None:
        self._file = comments_file
        self._lock = threading.Lock()

    def _load_locked(self) -> dict[str, list[dict[str, str]]]:
        if not self._file.exists():
            return {}
        try:
            data = json.loads(self._file.read_text(encoding="utf-8"))
        except Exception:
            return {}
        return data if isinstance(data, dict) else {}

    def _save_locked(self, data: dict[str, list[dict[str, str]]]) -> None:
        self._file.parent.mkdir(parents=True, exist_ok=True)
        _safe_chmod(self._file.parent, 0o700)
        fd, tmp_name = tempfile.mkstemp(prefix=".comments_", suffix=".tmp", dir=str(self._file.parent))
        tmp_path = Path(tmp_name)
        try:
            _safe_chmod(tmp_path, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as fp:
                json.dump(data, fp, ensure_ascii=False)
                fp.flush()
                os.fsync(fp.fileno())
            os.replace(tmp_path, self._file)
            _safe_chmod(self._file, 0o600)
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise

    def list_comments(self, rel_path: str) -> list[dict[str, str]]:
        with self._lock:
            data = self._load_locked()
            entries = data.get(rel_path)
            return list(entries) if isinstance(entries, list) else []

    def add_comment(self, rel_path: str, author: str, device: str, text: str) -> tuple[dict[str, str], list[dict[str, str]]]:
        item = {
            "id": secrets.token_hex(8),
            "author": author[:64],
            "device": device[:64],
            "text": text[:500],
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        with self._lock:
            data = self._load_locked()
            entries = data.get(rel_path)
            if not isinstance(entries, list):
                entries = []
            entries.append(item)
            if len(entries) > self.MAX_COMMENTS_PER_VIDEO:
                entries = entries[-self.MAX_COMMENTS_PER_VIDEO :]
            data[rel_path] = entries
            self._save_locked(data)
            return item, list(entries)

    def migrate_path(self, old_rel: str, new_rel: str) -> None:
        if not old_rel or old_rel == new_rel:
            return
        with self._lock:
            data = self._load_locked()
            changed = False
            prefix = old_rel + "/"
            for key in list(data):
                if key == old_rel:
                    data[new_rel] = data.pop(key)
                    changed = True
                elif key.startswith(prefix):
                    suffix = key[len(prefix) :]
                    data[f"{new_rel}/{suffix}"] = data.pop(key)
                    changed = True
            if changed:
                self._save_locked(data)

    def remove_path(self, rel_path: str) -> None:
        if not rel_path:
            return
        with self._lock:
            data = self._load_locked()
            changed = False
            prefix = rel_path + "/"
            for key in list(data):
                if key == rel_path or key.startswith(prefix):
                    del data[key]
                    changed = True
            if changed:
                self._save_locked(data)


class AuthRuntime:
    """Thread-safe auth & session holder that reloads automatically if auth.json changes."""

    def __init__(self, auth_file: Path, session_ttl_seconds: int) -> None:
        self._auth_file = auth_file
        self._ttl = session_ttl_seconds
        self._lock = threading.Lock()
        self._stamp: tuple[int, int, int] | None = None
        self._auth_cfg: AuthConfig | None = None
        self._sessions: SessionManager | None = None
        self._last_secret: str | None = None

    def get(self) -> tuple[AuthConfig, SessionManager]:
        with self._lock:
            try:
                st = self._auth_file.stat()
            except FileNotFoundError as exc:
                self._stamp = None
                self._auth_cfg = None
                self._sessions = None
                self._last_secret = None
                raise AuthNotConfiguredError(
                    f"Missing {self._auth_file}. Complete first-time setup first."
                ) from exc

            stamp = (st.st_mtime_ns, st.st_size, st.st_ino)
            if stamp != self._stamp or self._auth_cfg is None or self._sessions is None:
                cfg = load_auth_config(self._auth_file)
                self._auth_cfg = cfg
                # Preserve active sessions when adding a new user (secret unchanged);
                # recreate SessionManager if session_secret rotated (password changed / user removed).
                if self._sessions is None or cfg.session_secret != self._last_secret:
                    self._sessions = SessionManager(cfg.session_secret, self._ttl)
                    self._last_secret = cfg.session_secret
                self._stamp = stamp
            return self._auth_cfg, self._sessions


def _write_all(fd: int, data: bytes) -> None:
    view = memoryview(data)
    while view:
        written = os.write(fd, view)
        view = view[written:]


async def _read_json_limited(request: Request, max_bytes: int = MAX_JSON_BODY_BYTES) -> Any:
    content_length_hdr = request.headers.get("content-length")
    if content_length_hdr is not None:
        try:
            content_len = int(content_length_hdr)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid Content-Length header",
            ) from exc
        if content_len < 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid Content-Length header",
            )
        if content_len > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="JSON request body too large",
            )

    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        if not chunk:
            continue
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="JSON request body too large",
            )
        chunks.append(chunk)

    try:
        return json.loads(b"".join(chunks).decode("utf-8"))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid JSON payload",
        ) from exc


async def _parse_json_model(
    request: Request,
    model_cls: type[TModel],
    *,
    max_bytes: int = MAX_JSON_BODY_BYTES,
    invalid_detail: str | None = None,
) -> TModel:
    body = await _read_json_limited(request, max_bytes=max_bytes)
    try:
        return model_cls.model_validate(body)
    except ValidationError as exc:
        if invalid_detail:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=invalid_detail) from exc
        first = exc.errors()[0] if exc.errors() else None
        msg = first.get("msg", "Invalid request payload") if isinstance(first, dict) else "Invalid request payload"
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(msg)) from exc


def content_disposition_header(disposition: str, filename: str) -> str:
    ascii_chars = []
    for ch in filename:
        code = ord(ch)
        if 32 <= code < 127 and ch not in ('"', "\\", ";"):
            ascii_chars.append(ch)
        elif ch not in ("\r", "\n", "\x00"):
            ascii_chars.append("_")
    fallback = "".join(ascii_chars).strip() or "download"
    encoded = urllib.parse.quote(filename, safe="")
    return f"{disposition}; filename=\"{fallback}\"; filename*=UTF-8''{encoded}"


def _build_breadcrumbs(rel_path: str) -> list[dict[str, str]]:
    crumbs = [{"name": "Home", "path": ""}]
    if not rel_path:
        return crumbs
    parts = rel_path.split("/")
    running: list[str] = []
    for part in parts:
        running.append(part)
        crumbs.append({"name": part, "path": "/".join(running)})
    return crumbs


def _is_initial_range_request(request: Request) -> bool:
    range_hdr = request.headers.get("range", "").strip().lower()
    return not range_hdr or range_hdr.startswith("bytes=0-")


def _entry_metadata(sandbox: PathSandbox, path: Path, ffmpeg_available: bool | None = None) -> dict[str, Any]:
    st = path.stat()
    is_dir = path.is_dir()
    mime = None if is_dir else PathSandbox.safe_preview_mime(path)
    native_video_mime = None if is_dir else PathSandbox.native_video_mime(path)
    transcode_video = False if is_dir else PathSandbox.is_transcode_video(path)
    ff_ok = has_ffmpeg() if ffmpeg_available is None else ffmpeg_available
    is_video = bool(native_video_mime) or (ff_ok and transcode_video)
    mod_dt = datetime.fromtimestamp(st.st_mtime, tz=timezone.utc)
    return {
        "name": path.name,
        "path": sandbox.to_rel_path(path),
        "is_dir": is_dir,
        "size": 0 if is_dir else st.st_size,
        "modified_ts": st.st_mtime,
        "modified_at": mod_dt.isoformat(),
        "previewable": mime is not None,
        "mime_type": mime,
        "is_video": is_video,
        "streamable": is_video,
        "native_streamable": bool(native_video_mime),
    }


def _sweep_stale_temp_files(storage_root: Path, max_age_seconds: int = STALE_TEMP_AGE_SECONDS) -> None:
    now = time.time()
    staging_dir = storage_root / STAGING_DIR_NAME
    if staging_dir.is_dir() and not staging_dir.is_symlink():
        for entry in list(staging_dir.iterdir()):
            try:
                if entry.is_symlink():
                    entry.unlink()
                elif entry.is_file() and (now - entry.stat().st_mtime) > max_age_seconds:
                    entry.unlink()
            except OSError:
                pass

    for root, dirs, files in os.walk(storage_root, followlinks=False):
        root_path = Path(root)
        dirs[:] = [d for d in dirs if d != STAGING_DIR_NAME]
        for name in files:
            if name.startswith(PathSandbox.TEMP_PREFIX):
                candidate = root_path / name
                try:
                    if not candidate.is_symlink() and (now - candidate.stat().st_mtime) > max_age_seconds:
                        candidate.unlink()
                except OSError:
                    pass


def create_app(config: ServerConfig | None = None) -> FastAPI:
    """Create and configure the PocketVault FastAPI application."""
    cfg = config or ServerConfig.from_env()
    cfg.storage_dir.mkdir(parents=True, exist_ok=True)
    cfg.logs_dir.mkdir(parents=True, exist_ok=True)

    sandbox = PathSandbox(cfg.storage_dir)
    audit = AuditLogger(cfg.audit_log_file)
    auth_runtime = AuthRuntime(cfg.auth_file, cfg.session_ttl_seconds)
    block_store = IpBlockStore(cfg.config_dir / "blocked_ips.json")
    request_store = AccessRequestStore(cfg.config_dir / "access_requests.json")
    comment_store = VideoCommentStore(cfg.logs_dir / "comments.json")
    rate_limiter = LoginRateLimiter(
        window_seconds=cfg.rate_limit_window_seconds,
        max_attempts=cfg.rate_limit_max_attempts,
        lockout_seconds=cfg.lockout_seconds,
    )
    request_limiter = LoginRateLimiter(
        window_seconds=cfg.rate_limit_window_seconds,
        max_attempts=max(3, cfg.rate_limit_max_attempts),
        lockout_seconds=cfg.lockout_seconds,
    )

    upload_locks_guard = threading.Lock()
    upload_locks: dict[str, asyncio.Lock] = {}
    placement_lock = threading.Lock()
    transcode_limiter = TranscodeLimiter(
        max_concurrent=int(os.environ.get("SERVER_MAX_TRANSCODES", "4"))
    )

    def requests_enabled() -> bool:
        if os.environ.get("SERVER_ALLOW_ACCESS_REQUESTS") is not None:
            return cfg.allow_access_requests
        if cfg.settings_file.is_file():
            return load_host_settings(cfg.settings_file).allow_access_requests
        return cfg.allow_access_requests

    def get_upload_lock(upload_id: str) -> asyncio.Lock:
        with upload_locks_guard:
            lock = upload_locks.get(upload_id)
            if lock is None:
                lock = asyncio.Lock()
                upload_locks[upload_id] = lock
            return lock

    def drop_upload_lock(upload_id: str) -> None:
        with upload_locks_guard:
            upload_locks.pop(upload_id, None)

    _sweep_stale_temp_files(sandbox.root)

    app = FastAPI(
        title="PocketVault Personal Cloud & Stream",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    login_html_template = (TEMPLATES_DIR / "login.html").read_text(encoding="utf-8")
    index_html_template = (TEMPLATES_DIR / "index.html").read_text(encoding="utf-8")

    @app.middleware("http")
    async def security_headers_middleware(request: Request, call_next):
        client_ip = get_client_ip(request)
        if not is_laptop_admin(request) and block_store.is_blocked(client_ip):
            response = JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={"detail": "Access blocked by host."},
            )
            response.headers["Cache-Control"] = "private, no-store"
            response.headers["X-Content-Type-Options"] = "nosniff"
            return response

        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        response.headers.setdefault(
            "Content-Security-Policy",
            (
                "default-src 'self'; "
                "script-src 'self'; "
                "style-src 'self'; "
                "img-src 'self' blob:; "
                "media-src 'self' blob:; "
                "object-src 'none'; "
                "frame-ancestors 'none'; "
                "base-uri 'self'; "
                "form-action 'self'"
            ),
        )
        if request.url.path.startswith("/static/"):
            response.headers.setdefault("Cache-Control", "public, max-age=300")
        else:
            response.headers.setdefault("Cache-Control", "private, no-store")
        return response

    def get_current_session(request: Request) -> SessionData | None:
        try:
            auth_cfg, sessions = auth_runtime.get()
        except AuthNotConfiguredError:
            return None
        cookie_val = request.cookies.get(SESSION_COOKIE_NAME)
        session = sessions.verify_session(cookie_val)
        if session is not None:
            if auth_cfg.find_user(session.username) is None:
                return None
            sessions.touch_session(
                session,
                client_ip=get_client_ip(request),
                user_agent=request.headers.get("user-agent", ""),
                is_laptop=is_laptop_admin(request),
            )
        return session

    def require_api_session(request: Request) -> SessionData:
        try:
            auth_cfg, sessions = auth_runtime.get()
        except AuthNotConfiguredError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Server credentials are not configured yet.",
            ) from exc

        session = sessions.verify_session(request.cookies.get(SESSION_COOKIE_NAME))
        if session is None or auth_cfg.find_user(session.username) is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required",
            )
        sessions.touch_session(
            session,
            client_ip=get_client_ip(request),
            user_agent=request.headers.get("user-agent", ""),
            is_laptop=is_laptop_admin(request),
        )
        return session

    def require_laptop_admin(request: Request) -> tuple[SessionData, SessionManager]:
        session = require_api_session(request)
        if not is_laptop_admin(request):
            audit.log(
                "admin_denied",
                client_ip=get_client_ip(request),
                username=session.username,
                path=request.url.path,
                status="denied",
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Host admin controls are only available on the host computer.",
            )
        _, sessions = auth_runtime.get()
        return session, sessions

    def verify_csrf_or_403(
        request: Request,
        session: SessionData,
        fallback_token: str | None = None,
    ) -> None:
        supplied = request.headers.get("x-csrf-token") or fallback_token
        if not SessionManager.verify_csrf(session, supplied):
            audit.log(
                "csrf_rejected",
                client_ip=get_client_ip(request),
                username=session.username,
                path=request.url.path,
                status="denied",
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid or missing CSRF token",
            )

    def resolve_safe_or_http(
        rel_path: str | None,
        *,
        must_exist: bool = False,
        allow_root: bool = False,
    ) -> tuple[Path, str]:
        try:
            return sandbox.resolve_path(rel_path, must_exist=must_exist, allow_root=allow_root)
        except PathSecurityError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    def staging_paths(upload_id: str) -> tuple[Path, Path]:
        if not UPLOAD_ID_RE.fullmatch(upload_id):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid upload ID")
        staging_dir = sandbox.root / STAGING_DIR_NAME
        staging_dir.mkdir(parents=True, exist_ok=True)
        _safe_chmod(staging_dir, 0o700)
        return staging_dir / f"{upload_id}.part", staging_dir / f"{upload_id}.json"

    # ------------------------------------------------------------------
    # Health & HTML pages
    # ------------------------------------------------------------------

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/login", response_class=HTMLResponse)
    async def login_page(request: Request):
        if get_current_session(request) is not None:
            return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
        allow_flag = "1" if requests_enabled() else "0"
        rendered = login_html_template.replace("__ALLOW_REQUESTS__", allow_flag)
        return HTMLResponse(content=rendered)

    @app.get("/", response_class=HTMLResponse)
    async def index_page(request: Request):
        session = get_current_session(request)
        if session is None:
            return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)

        replacements = {
            "__CSRF_TOKEN__": html.escape(session.csrf_token, quote=True),
            "__USERNAME__": html.escape(session.username, quote=True),
            "__MAX_UPLOAD_BYTES__": str(cfg.max_upload_bytes),
        }
        rendered = re.sub(
            r"__(?:CSRF_TOKEN|USERNAME|MAX_UPLOAD_BYTES)__",
            lambda m: replacements[m.group(0)],
            index_html_template,
        )
        return HTMLResponse(content=rendered)

    # ------------------------------------------------------------------
    # Authentication & Access Requests
    # ------------------------------------------------------------------

    @app.get("/api/auth/request-status")
    async def api_request_status():
        return {"allow_requests": requests_enabled()}

    @app.post("/api/request-access")
    async def api_request_access(request: Request):
        if not requests_enabled():
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account requests are currently disabled by the host.",
            )

        client_ip = get_client_ip(request)
        allowed, retry_after = request_limiter.check_allowed(client_ip)
        if not allowed:
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                headers={"Retry-After": str(retry_after)},
                content={"detail": f"Too many requests. Try again in {retry_after} seconds."},
            )

        payload = await _parse_json_model(
            request,
            AccessRequestPayload,
            max_bytes=16 * 1024,
        )
        try:
            clean_user = validate_username(payload.username)
            validate_password(payload.password, clean_user)
        except ValueError as exc:
            request_limiter.record_failure(client_ip)
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

        try:
            auth_cfg, _ = auth_runtime.get()
            if auth_cfg.find_user(clean_user) is not None:
                request_limiter.record_failure(client_ip)
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="That username is already registered.",
                )
        except AuthNotConfiguredError:
            pass

        salt_b64, pw_hash_b64 = await run_in_threadpool(hash_password, payload.password)
        device_label = describe_device(request.headers.get("user-agent", ""))
        try:
            created = await run_in_threadpool(
                request_store.submit,
                clean_user,
                salt_b64,
                pw_hash_b64,
                client_ip=client_ip,
                device_label=device_label,
                note=payload.note,
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

        request_limiter.record_failure(client_ip)
        audit.log(
            "access_request",
            client_ip=client_ip,
            username=clean_user,
            detail=f"device={device_label}",
        )
        return {
            "ok": True,
            "request": created,
            "message": "Request sent! Ask the host to approve your account in the PocketVault Host window.",
        }

    @app.post("/api/login")
    async def api_login(request: Request):
        client_ip = get_client_ip(request)
        try:
            auth_cfg, sessions = auth_runtime.get()
        except AuthNotConfiguredError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(exc),
            ) from exc

        allowed, retry_after = rate_limiter.check_allowed(client_ip)
        if not allowed:
            audit.log(
                "login_rate_limited",
                client_ip=client_ip,
                status="denied",
                detail=f"retry_after={retry_after}s",
            )
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                headers={"Retry-After": str(retry_after)},
                content={
                    "detail": f"Too many failed login attempts. Try again in {retry_after} seconds."
                },
            )

        payload = await _parse_json_model(
            request,
            LoginPayload,
            max_bytes=16 * 1024,
            invalid_detail="Username and password are required",
        )

        supplied_user = payload.username.strip()
        user_rec = auth_cfg.find_user(supplied_user)
        if user_rec is not None:
            password_ok = await run_in_threadpool(
                verify_password,
                payload.password,
                user_rec.salt_b64,
                user_rec.password_hash_b64,
            )
        else:
            await run_in_threadpool(
                verify_password,
                payload.password,
                _DUMMY_SALT_B64,
                _DUMMY_HASH_B64,
            )
            password_ok = False

        if user_rec is None or not password_ok:
            lockout = rate_limiter.record_failure(client_ip)
            audit.log(
                "login_failure",
                client_ip=client_ip,
                username=supplied_user,
                status="denied",
                detail=f"lockout={lockout}s" if lockout else "bad_credentials",
            )
            if lockout:
                return JSONResponse(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    headers={"Retry-After": str(lockout)},
                    content={
                        "detail": f"Too many failed login attempts. Locked for {lockout} seconds."
                    },
                )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid username or password",
            )

        rate_limiter.record_success(client_ip)
        cookie_val, csrf_token = sessions.create_session(
            user_rec.username,
            client_ip=client_ip,
            user_agent=request.headers.get("user-agent", ""),
            is_laptop=is_laptop_admin(request),
        )
        audit.log("login_success", client_ip=client_ip, username=user_rec.username, status="ok")

        response = JSONResponse(
            content={
                "username": user_rec.username,
                "csrf_token": csrf_token,
            }
        )
        response.set_cookie(
            key=SESSION_COOKIE_NAME,
            value=cookie_val,
            max_age=cfg.session_ttl_seconds,
            httponly=True,
            samesite="lax",
            secure=is_https_request(request),
            path="/",
        )
        return response

    @app.post("/api/logout")
    async def api_logout(request: Request):
        session = require_api_session(request)
        verify_csrf_or_403(request, session)
        try:
            _, sessions = auth_runtime.get()
            sessions.revoke_session(request.cookies.get(SESSION_COOKIE_NAME))
        except AuthNotConfiguredError:
            pass
        audit.log("logout", client_ip=get_client_ip(request), username=session.username)
        response = JSONResponse(content={"ok": True})
        response.delete_cookie(
            key=SESSION_COOKIE_NAME,
            path="/",
            httponly=True,
            samesite="lax",
            secure=is_https_request(request),
        )
        return response

    @app.get("/api/me")
    async def api_me(request: Request):
        session = require_api_session(request)
        admin = is_laptop_admin(request)
        active_sessions: int | None = None
        if admin:
            _, sessions = auth_runtime.get()
            active_sessions = sessions.active_count()
        return {
            "username": session.username,
            "csrf_token": session.csrf_token,
            "max_upload_bytes": cfg.max_upload_bytes,
            "ffmpeg_available": has_ffmpeg(),
            "is_admin": admin,
            "active_sessions": active_sessions,
        }

    # ------------------------------------------------------------------
    # Host-Only Admin APIs (Sessions, Users, Access Requests)
    # ------------------------------------------------------------------

    @app.get("/api/admin/sessions")
    async def api_admin_list_sessions(request: Request):
        session, sessions = require_laptop_admin(request)
        items = sessions.list_sessions(session.session_id)
        return {"count": len(items), "sessions": items}

    @app.post("/api/admin/sessions/kick")
    async def api_admin_kick_session(request: Request):
        session, sessions = require_laptop_admin(request)
        verify_csrf_or_403(request, session)
        payload = await _parse_json_model(request, KickSessionPayload)

        if payload.all_others:
            kicked = sessions.revoke_all_except(session.session_id)
            audit.log("session_kicked", client_ip=get_client_ip(request), username=session.username, detail=f"all_others={kicked}")
            return {"kicked": kicked, "count": sessions.active_count()}

        if payload.ip:
            target_ip = normalize_ip(payload.ip)
            kicked = sessions.revoke_by_ip(target_ip)
            audit.log("session_kicked", client_ip=get_client_ip(request), username=session.username, detail=f"ip={target_ip},kicked={kicked}")
            return {"kicked": kicked, "count": sessions.active_count()}

        if not payload.session_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Specify session_id, ip, or all_others=true")
        if payload.session_id == session.session_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot kick your current host session")

        removed = sessions.revoke_session_id(payload.session_id)
        audit.log("session_kicked", client_ip=get_client_ip(request), username=session.username, detail=f"session_id={payload.session_id},existed={removed}")
        return {"kicked": 1 if removed else 0, "count": sessions.active_count()}

    @app.get("/api/admin/users")
    async def api_admin_list_users(request: Request):
        require_laptop_admin(request)
        return {"users": list_users(cfg.auth_file)}

    @app.post("/api/admin/users")
    async def api_admin_upsert_user(request: Request):
        session, _ = require_laptop_admin(request)
        verify_csrf_or_403(request, session)
        payload = await _parse_json_model(request, AdminUserCreatePayload)
        role = "admin" if payload.role.strip().lower() == "admin" else "user"
        try:
            action = await run_in_threadpool(
                add_or_update_user,
                cfg.auth_file,
                payload.username,
                payload.password,
                role=role,
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        audit.log("user_upsert", client_ip=get_client_ip(request), username=session.username, detail=f"{action}:{payload.username}")
        return {"ok": True, "action": action, "users": list_users(cfg.auth_file)}

    @app.post("/api/admin/users/delete")
    async def api_admin_delete_user(request: Request):
        session, sessions = require_laptop_admin(request)
        verify_csrf_or_403(request, session)
        payload = await _parse_json_model(request, AdminUserDeletePayload)
        try:
            removed = await run_in_threadpool(remove_user, cfg.auth_file, payload.username)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        if not removed:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
        sessions.revoke_by_username(payload.username)
        audit.log("user_deleted", client_ip=get_client_ip(request), username=session.username, detail=payload.username)
        return {"ok": True, "users": list_users(cfg.auth_file)}

    @app.get("/api/admin/requests")
    async def api_admin_list_requests(request: Request):
        require_laptop_admin(request)
        return {"requests": request_store.list_public()}

    @app.post("/api/admin/requests/approve")
    async def api_admin_approve_request(request: Request):
        session, _ = require_laptop_admin(request)
        verify_csrf_or_403(request, session)
        payload = await _parse_json_model(request, AdminRequestActionPayload)
        req_item = await run_in_threadpool(request_store.pop_by_id, payload.request_id)
        if req_item is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Access request not found")
        try:
            await run_in_threadpool(
                add_or_update_hashed_user,
                cfg.auth_file,
                req_item["username"],
                req_item["salt"],
                req_item["password_hash"],
                role="user",
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        audit.log("access_approved", client_ip=get_client_ip(request), username=session.username, detail=req_item["username"])
        return {"ok": True, "username": req_item["username"], "requests": request_store.list_public()}

    @app.post("/api/admin/requests/deny")
    async def api_admin_deny_request(request: Request):
        session, _ = require_laptop_admin(request)
        verify_csrf_or_403(request, session)
        payload = await _parse_json_model(request, AdminRequestActionPayload)
        req_item = await run_in_threadpool(request_store.pop_by_id, payload.request_id)
        if req_item is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Access request not found")
        audit.log("access_denied", client_ip=get_client_ip(request), username=session.username, detail=req_item["username"])
        return {"ok": True, "requests": request_store.list_public()}

    # ------------------------------------------------------------------
    # Directory listing, search & creation (Rename intentionally removed)
    # ------------------------------------------------------------------

    @app.get("/api/files")
    async def api_list_files(request: Request, path: str = Query(default="")):
        session = require_api_session(request)
        target_dir, canonical_rel = resolve_safe_or_http(path, must_exist=True, allow_root=True)
        if not target_dir.is_dir():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Path is not a directory")

        entries: list[dict[str, Any]] = []
        ff_ok = has_ffmpeg()
        for child in iter_safe_children(target_dir):
            try:
                child_path = Path(child.path)
                entries.append(_entry_metadata(sandbox, child_path, ff_ok))
            except OSError:
                continue

        entries.sort(key=lambda item: (not item["is_dir"], item["name"].casefold()))
        usage = shutil.disk_usage(sandbox.root)
        return {
            "path": canonical_rel,
            "breadcrumbs": _build_breadcrumbs(canonical_rel),
            "entries": entries,
            "disk": {
                "total_bytes": usage.total,
                "free_bytes": usage.free,
            },
            "username": session.username,
        }

    @app.get("/api/files/search")
    async def api_search_files(
        request: Request,
        q: str = Query(default="", max_length=120),
        path: str = Query(default=""),
    ):
        require_api_session(request)
        target_dir, canonical_rel = resolve_safe_or_http(path, must_exist=True, allow_root=True)
        if not target_dir.is_dir():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Path is not a directory")

        term = q.strip().casefold()
        if not term:
            return {"path": canonical_rel, "query": "", "entries": [], "truncated": False}

        def _search_sync() -> tuple[list[dict[str, Any]], bool]:
            results: list[dict[str, Any]] = []
            truncated = False
            ff_ok = has_ffmpeg()
            for root, dirs, files in os.walk(target_dir, followlinks=False):
                root_path = Path(root)
                safe_dirs: list[str] = []
                for d in sorted(dirs):
                    if d.startswith(PathSandbox.TEMP_PREFIX):
                        continue
                    d_path = root_path / d
                    if d_path.is_symlink():
                        continue
                    safe_dirs.append(d)
                    if term in d.casefold():
                        try:
                            results.append(_entry_metadata(sandbox, d_path, ff_ok))
                        except OSError:
                            pass
                        if len(results) >= MAX_SEARCH_RESULTS:
                            truncated = True
                            break
                dirs[:] = safe_dirs
                if truncated:
                    break
                for fname in sorted(files):
                    if fname.startswith(PathSandbox.TEMP_PREFIX):
                        continue
                    if term not in fname.casefold():
                        continue
                    fpath = root_path / fname
                    if fpath.is_symlink():
                        continue
                    try:
                        results.append(_entry_metadata(sandbox, fpath, ff_ok))
                    except OSError:
                        continue
                    if len(results) >= MAX_SEARCH_RESULTS:
                        truncated = True
                        break
                if truncated:
                    break
            results.sort(key=lambda item: (not item["is_dir"], item["name"].casefold()))
            return results, truncated

        entries, truncated = await run_in_threadpool(_search_sync)
        return {
            "path": canonical_rel,
            "query": q.strip(),
            "entries": entries,
            "truncated": truncated,
        }

    @app.post("/api/files/mkdir")
    async def api_mkdir(request: Request):
        session = require_api_session(request)
        verify_csrf_or_403(request, session)
        payload = await _parse_json_model(request, MkdirPayload)

        parent_dir, _ = resolve_safe_or_http(payload.parent, must_exist=True, allow_root=True)
        if not parent_dir.is_dir():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Parent is not a directory")

        try:
            folder_name = sandbox.validate_segment(payload.name)
        except PathSecurityError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

        dest = parent_dir / folder_name
        if dest.is_symlink():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Symbolic links are blocked")
        if dest.exists():
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An item with that name already exists")

        try:
            dest.mkdir(mode=0o700, parents=False, exist_ok=False)
        except FileExistsError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An item with that name already exists") from exc
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied creating folder") from exc
        except OSError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Could not create folder: {exc.strerror or exc}") from exc

        rel_created = sandbox.to_rel_path(dest)
        audit.log("mkdir", client_ip=get_client_ip(request), username=session.username, path=rel_created)
        return _entry_metadata(sandbox, dest)

    # ------------------------------------------------------------------
    # Standard multipart upload
    # ------------------------------------------------------------------

    @app.post("/api/files/upload")
    async def api_upload(
        request: Request,
        path: str = Query(default=""),
        overwrite: bool = Query(default=False),
    ):
        session = require_api_session(request)
        verify_csrf_or_403(request, session)

        max_body_bytes = cfg.max_upload_bytes + 4 * 1024 * 1024
        content_length_hdr = request.headers.get("content-length")
        if content_length_hdr is not None:
            try:
                content_len = int(content_length_hdr)
            except ValueError as exc:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid Content-Length header") from exc
            if content_len < 0:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid Content-Length header")
            if content_len > max_body_bytes:
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail=f"Upload exceeds limit of {cfg.max_upload_bytes} bytes",
                )

        target_dir, _ = resolve_safe_or_http(path, must_exist=True, allow_root=True)
        if not target_dir.is_dir():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Destination is not a directory")

        too_large = False
        received_body_bytes = 0

        async def bounded_receive():
            nonlocal received_body_bytes, too_large
            message = await request.receive()
            if message.get("type") == "http.request":
                body = message.get("body", b"")
                received_body_bytes += len(body)
                if received_body_bytes > max_body_bytes:
                    too_large = True
                    raise MultiPartException("Upload exceeds maximum allowed size")
            return message

        bounded_request = Request(request.scope, receive=bounded_receive)
        try:
            form = await bounded_request.form(max_files=200, max_fields=200)
        except HTTPException as exc:
            if too_large:
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail=f"Upload exceeds limit of {cfg.max_upload_bytes} bytes",
                ) from exc
            raise

        files = [item for item in form.getlist("files") if isinstance(item, StarletteUploadFile)]
        if not files:
            for val in form.values():
                if isinstance(val, StarletteUploadFile):
                    await val.close()
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No files provided")

        uploaded_entries: list[dict[str, Any]] = []
        created_temps: list[Path] = []
        total_written = 0

        try:
            for item in files:
                try:
                    safe_name = PathSandbox.sanitize_upload_filename(item.filename)
                except PathSecurityError as exc:
                    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

                tmp_name = f"{PathSandbox.TEMP_PREFIX}up_{secrets.token_hex(8)}"
                tmp_path = target_dir / tmp_name
                created_temps.append(tmp_path)

                file_bytes = 0
                fd = os.open(tmp_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                try:
                    while True:
                        chunk = await item.read(1024 * 1024)
                        if not chunk:
                            break
                        total_written += len(chunk)
                        file_bytes += len(chunk)
                        if total_written > cfg.max_upload_bytes:
                            raise HTTPException(
                                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                                detail=f"Upload exceeds limit of {cfg.max_upload_bytes} bytes",
                            )
                        _write_all(fd, chunk)
                finally:
                    os.close(fd)

                try:
                    dest_path = place_uploaded_file(
                        tmp_path,
                        target_dir,
                        safe_name,
                        overwrite=overwrite,
                        lock=placement_lock,
                    )
                except PathSecurityError as exc:
                    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
                except (IsADirectoryError, FileExistsError) as exc:
                    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

                if tmp_path in created_temps:
                    created_temps.remove(tmp_path)

                rel_dest = sandbox.to_rel_path(dest_path)
                audit.log(
                    "upload",
                    client_ip=get_client_ip(request),
                    username=session.username,
                    path=rel_dest,
                    size_bytes=file_bytes,
                )
                uploaded_entries.append(_entry_metadata(sandbox, dest_path))
        finally:
            for item in files:
                try:
                    await item.close()
                except Exception:
                    pass
            for leftover in created_temps:
                try:
                    if leftover.exists() and not leftover.is_symlink():
                        leftover.unlink()
                except OSError:
                    pass

        return {"uploaded": uploaded_entries}

    # ------------------------------------------------------------------
    # Chunked upload (>50MB files, stays under Cloudflare's 100MB limit)
    # ------------------------------------------------------------------

    @app.post("/api/files/upload/init")
    async def api_upload_init(request: Request):
        session = require_api_session(request)
        verify_csrf_or_403(request, session)
        payload = await _parse_json_model(request, UploadInitPayload)

        if payload.total_size > cfg.max_upload_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File size exceeds limit of {cfg.max_upload_bytes} bytes",
            )

        dest_dir, canonical_dir = resolve_safe_or_http(payload.path, must_exist=True, allow_root=True)
        if not dest_dir.is_dir():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Destination is not a directory")

        try:
            safe_name = PathSandbox.sanitize_upload_filename(payload.filename)
        except PathSecurityError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

        _sweep_stale_temp_files(sandbox.root)
        staging_dir = sandbox.root / STAGING_DIR_NAME
        staging_dir.mkdir(parents=True, exist_ok=True)
        _safe_chmod(staging_dir, 0o700)

        active_metas = list(staging_dir.glob("*.json"))
        if len(active_metas) >= MAX_ACTIVE_STAGED_UPLOADS:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many concurrent chunked uploads in progress. Try again shortly.",
            )

        upload_id = secrets.token_urlsafe(18)
        part_path, meta_path = staging_paths(upload_id)

        fd = os.open(part_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.close(fd)

        meta = {
            "dest_dir": canonical_dir,
            "filename": safe_name,
            "total_size": payload.total_size,
            "received_bytes": 0,
            "overwrite": payload.overwrite,
            "username": session.username,
        }
        mfd = os.open(meta_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            _write_all(mfd, json.dumps(meta).encode("utf-8"))
        finally:
            os.close(mfd)

        return {"upload_id": upload_id, "chunk_size": 20 * 1024 * 1024}

    @app.post("/api/files/upload/chunk")
    async def api_upload_chunk(
        request: Request,
        upload_id: str = Query(...),
        offset: int = Query(..., ge=0),
    ):
        session = require_api_session(request)
        verify_csrf_or_403(request, session)

        content_length_hdr = request.headers.get("content-length")
        declared_chunk_len: int | None = None
        if content_length_hdr is not None:
            try:
                declared_chunk_len = int(content_length_hdr)
            except ValueError as exc:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid Content-Length header") from exc
            if declared_chunk_len < 0:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid Content-Length header")
            if declared_chunk_len > MAX_CHUNK_BYTES:
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail=f"Single chunk exceeds {MAX_CHUNK_BYTES} bytes",
                )

        part_path, meta_path = staging_paths(upload_id)
        lock = get_upload_lock(upload_id)

        async with lock:
            if not meta_path.is_file() or not part_path.is_file():
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Upload session not found")

            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if meta.get("username") != session.username:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Upload belongs to another user")

            expected_offset = int(meta["received_bytes"])
            total_size = int(meta["total_size"])
            if offset != expected_offset:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Unexpected chunk offset {offset}; expected {expected_offset}",
                )
            if declared_chunk_len is not None and (
                expected_offset + declared_chunk_len > total_size
                or expected_offset + declared_chunk_len > cfg.max_upload_bytes
            ):
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail="Chunk exceeds declared total upload size",
                )

            written = 0
            fd = os.open(part_path, os.O_WRONLY)
            try:
                os.lseek(fd, expected_offset, os.SEEK_SET)
                os.ftruncate(fd, expected_offset)
                async for piece in request.stream():
                    if not piece:
                        continue
                    written += len(piece)
                    if written > MAX_CHUNK_BYTES:
                        raise HTTPException(
                            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            detail=f"Single chunk exceeds {MAX_CHUNK_BYTES} bytes",
                        )
                    if expected_offset + written > total_size or expected_offset + written > cfg.max_upload_bytes:
                        raise HTTPException(
                            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            detail="Chunk exceeds declared total upload size",
                        )
                    _write_all(fd, piece)
            except Exception:
                try:
                    os.ftruncate(fd, expected_offset)
                except OSError:
                    pass
                raise
            finally:
                os.close(fd)

            new_received = expected_offset + written
            meta["received_bytes"] = new_received
            tmp_meta = meta_path.with_suffix(".json.tmp")
            mfd = os.open(tmp_meta, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            try:
                _write_all(mfd, json.dumps(meta).encode("utf-8"))
            finally:
                os.close(mfd)
            os.replace(tmp_meta, meta_path)

            return {"upload_id": upload_id, "received_bytes": new_received}

    @app.post("/api/files/upload/complete")
    async def api_upload_complete(request: Request):
        session = require_api_session(request)
        verify_csrf_or_403(request, session)
        payload = await _parse_json_model(request, UploadCompletePayload)

        upload_id = payload.upload_id
        part_path, meta_path = staging_paths(upload_id)
        lock = get_upload_lock(upload_id)

        async with lock:
            if not meta_path.is_file() or not part_path.is_file():
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Upload session not found")

            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if meta.get("username") != session.username:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Upload belongs to another user")

            total_size = int(meta["total_size"])
            received = int(meta["received_bytes"])
            actual_size = part_path.stat().st_size
            if received != total_size or actual_size != total_size:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Upload incomplete ({actual_size}/{total_size} bytes received)",
                )

            dest_dir, _ = resolve_safe_or_http(meta["dest_dir"], must_exist=True, allow_root=True)
            if not dest_dir.is_dir():
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Destination directory no longer exists")

            safe_name = meta["filename"]
            try:
                dest_path = place_uploaded_file(
                    part_path,
                    dest_dir,
                    safe_name,
                    overwrite=bool(meta.get("overwrite")),
                    lock=placement_lock,
                )
            except PathSecurityError as exc:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
            except (IsADirectoryError, FileExistsError) as exc:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

            try:
                meta_path.unlink()
            except OSError:
                pass
            drop_upload_lock(upload_id)

            rel_dest = sandbox.to_rel_path(dest_path)
            audit.log(
                "upload",
                client_ip=get_client_ip(request),
                username=session.username,
                path=rel_dest,
                size_bytes=total_size,
                detail="chunked",
            )
            return {"uploaded": [_entry_metadata(sandbox, dest_path)]}

    @app.delete("/api/files/upload/{upload_id}")
    async def api_upload_abort(request: Request, upload_id: str):
        session = require_api_session(request)
        verify_csrf_or_403(request, session)

        part_path, meta_path = staging_paths(upload_id)
        lock = get_upload_lock(upload_id)
        async with lock:
            if meta_path.is_file():
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                if meta.get("username") != session.username:
                    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Upload belongs to another user")
            for p in (part_path, meta_path):
                try:
                    if p.exists() and not p.is_symlink():
                        p.unlink()
                except OSError:
                    pass
            drop_upload_lock(upload_id)
        return {"aborted": True}

    # ------------------------------------------------------------------
    # Download, Zip Download, Preview, Streaming & Comments
    # ------------------------------------------------------------------

    @app.get("/api/files/download")
    async def api_download(request: Request, path: str = Query(...)):
        session = require_api_session(request)
        target, canonical_rel = resolve_safe_or_http(path, must_exist=True, allow_root=False)
        if not target.is_file():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Requested path is not a regular file; use /api/files/download-zip for folders",
            )

        audit.log(
            "download",
            client_ip=get_client_ip(request),
            username=session.username,
            path=canonical_rel,
            size_bytes=target.stat().st_size,
        )
        return FileResponse(
            path=target,
            media_type="application/octet-stream",
            headers={
                "Content-Disposition": content_disposition_header("attachment", target.name),
                "X-Content-Type-Options": "nosniff",
            },
        )

    @app.get("/api/files/download-zip")
    async def api_download_zip(request: Request, path: str = Query(default="")):
        session = require_api_session(request)
        target_dir, canonical_rel = resolve_safe_or_http(path, must_exist=True, allow_root=True)
        if not target_dir.is_dir():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Path is not a directory")

        def _build_zip_sync() -> Path:
            sandbox.ensure_no_symlinks_in_tree(target_dir)

            files_to_pack: list[tuple[Path, str]] = []
            total_bytes = 0
            for root, dirs, files in os.walk(target_dir, followlinks=False):
                root_path = Path(root)
                dirs[:] = sorted(
                    d for d in dirs if not d.startswith(PathSandbox.TEMP_PREFIX) and not (root_path / d).is_symlink()
                )
                for fname in sorted(files):
                    if fname.startswith(PathSandbox.TEMP_PREFIX):
                        continue
                    fpath = root_path / fname
                    if fpath.is_symlink() or not fpath.is_file():
                        continue
                    total_bytes += fpath.stat().st_size
                    if len(files_to_pack) >= MAX_ZIP_ENTRIES or total_bytes > cfg.max_upload_bytes:
                        raise HTTPException(
                            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            detail="Folder is too large to zip in a single download",
                        )
                    arcname = fpath.relative_to(target_dir).as_posix()
                    files_to_pack.append((fpath, arcname))

            tmp_fd, tmp_zip_str = tempfile.mkstemp(prefix="pocketvault_zip_", suffix=".zip")
            os.close(tmp_fd)
            tmp_zip = Path(tmp_zip_str)
            _safe_chmod(tmp_zip, 0o600)

            nofollow_flag = getattr(os, "O_NOFOLLOW", 0)
            binary_flag = getattr(os, "O_BINARY", 0)

            try:
                with zipfile.ZipFile(tmp_zip, mode="w", compression=zipfile.ZIP_DEFLATED, compresslevel=1) as zf:
                    for fpath, arcname in files_to_pack:
                        if fpath.is_symlink():
                            raise PathSecurityError("Symbolic links are blocked by storage sandbox")
                        try:
                            fd = os.open(fpath, os.O_RDONLY | nofollow_flag | binary_flag)
                        except OSError as exc:
                            if exc.errno == getattr(errno, "ELOOP", -1):
                                raise PathSecurityError("Symbolic links are blocked by storage sandbox") from exc
                            raise
                        with os.fdopen(fd, "rb") as src_fp:
                            st = os.fstat(src_fp.fileno())
                            if not stat.S_ISREG(st.st_mode):
                                continue
                            dt = time.localtime(st.st_mtime)[:6]
                            if dt[0] < 1980:
                                dt = (1980, 1, 1, 0, 0, 0)
                            zinfo = zipfile.ZipInfo(filename=arcname, date_time=dt)
                            zinfo.compress_type = zipfile.ZIP_DEFLATED
                            zinfo.external_attr = (st.st_mode & 0xFFFF) << 16
                            with zf.open(zinfo, "w") as dst_fp:
                                shutil.copyfileobj(src_fp, dst_fp, 256 * 1024)
            except Exception:
                try:
                    tmp_zip.unlink()
                except OSError:
                    pass
                raise
            return tmp_zip

        try:
            tmp_zip = await run_in_threadpool(_build_zip_sync)
        except PathSecurityError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied reading files for zip") from exc
        except OSError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Could not create zip: {exc.strerror or exc}") from exc

        zip_name = f"{target_dir.name}.zip" if canonical_rel else "storage.zip"
        audit.log(
            "download_zip",
            client_ip=get_client_ip(request),
            username=session.username,
            path=canonical_rel or "/",
            size_bytes=tmp_zip.stat().st_size,
        )
        return FileResponse(
            path=tmp_zip,
            media_type="application/zip",
            headers={
                "Content-Disposition": content_disposition_header("attachment", zip_name),
                "X-Content-Type-Options": "nosniff",
            },
            background=BackgroundTask(lambda p: p.unlink(missing_ok=True), tmp_zip),
        )

    @app.get("/api/files/preview")
    async def api_preview(request: Request, path: str = Query(...)):
        session = require_api_session(request)
        target, canonical_rel = resolve_safe_or_http(path, must_exist=True, allow_root=False)
        if not target.is_file():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Requested path is not a file")

        mime = PathSandbox.safe_preview_mime(target)
        if mime is None:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail="Inline preview is disabled for this file type; download it instead.",
            )

        if mime.startswith("text/"):
            csp = "default-src 'none'; sandbox"
            cache_ctl = "private, no-store"
        elif mime == "application/pdf":
            csp = "default-src 'none'; object-src 'self'; frame-ancestors 'none'; form-action 'none'"
            cache_ctl = "private, max-age=0, must-revalidate"
        else:
            csp = "default-src 'none'; img-src 'self'; media-src 'self'; frame-ancestors 'none'"
            cache_ctl = "private, max-age=0, must-revalidate"

        if _is_initial_range_request(request):
            audit.log(
                "preview",
                client_ip=get_client_ip(request),
                username=session.username,
                path=canonical_rel,
                size_bytes=target.stat().st_size,
            )
        return FileResponse(
            path=target,
            media_type=mime,
            headers={
                "Content-Disposition": content_disposition_header("inline", target.name),
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": csp,
                "Cache-Control": cache_ctl,
            },
        )

    @app.get("/api/files/video-info")
    async def api_video_info(request: Request, path: str = Query(...)):
        require_api_session(request)
        target, canonical_rel = resolve_safe_or_http(path, must_exist=True, allow_root=False)
        if not target.is_file():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Requested path is not a file")

        native_mime = PathSandbox.native_video_mime(target)
        is_transcode = PathSandbox.is_transcode_video(target)
        ff_ok = has_ffmpeg()
        if native_mime is None and not (ff_ok and is_transcode):
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail="File is not a supported streamable video format",
            )

        info = await run_in_threadpool(probe_video, target)
        transcode_supported = can_decode_video(info.video_codec) if ff_ok else False
        copy_compat = info.video_codec in COPY_COMPAT_VIDEO_CODECS if info.video_codec else False
        qualities: list[dict[str, str]] = []
        if native_mime is not None:
            qualities.append({"id": "original", "label": "Original (Direct)"})
        if ff_ok and (transcode_supported or copy_compat):
            qualities.append({"id": "compat", "label": "Compat (Auto)"})
        if ff_ok and transcode_supported:
            qualities.append({"id": "720p", "label": "720p (Mobile)"})
            qualities.append({"id": "480p", "label": "480p (Data Saver)"})

        return {
            "path": canonical_rel,
            "name": target.name,
            "duration": info.duration,
            "width": info.width,
            "height": info.height,
            "video_codec": info.video_codec,
            "audio_codec": info.audio_codec,
            "has_audio": info.has_audio,
            "size_bytes": info.size_bytes,
            "native_streamable": native_mime is not None,
            "ffmpeg_available": ff_ok,
            "transcode_supported": transcode_supported,
            "qualities": qualities,
        }

    @app.get("/api/files/stream")
    async def api_stream_video(
        request: Request,
        path: str = Query(...),
        quality: str = Query(default="original"),
        start: float = Query(default=0.0, ge=0.0, le=MAX_START_SECONDS),
    ):
        session = require_api_session(request)
        if quality not in VALID_STREAM_QUALITIES:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid quality option")

        target, canonical_rel = resolve_safe_or_http(path, must_exist=True, allow_root=False)
        if not target.is_file():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Requested path is not a file")

        native_mime = PathSandbox.native_video_mime(target)
        is_transcode = PathSandbox.is_transcode_video(target)
        if native_mime is None and not is_transcode:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail="File is not a supported streamable video format",
            )

        if quality == "original" and native_mime is not None and start == 0.0:
            if _is_initial_range_request(request):
                audit.log(
                    "stream",
                    client_ip=get_client_ip(request),
                    username=session.username,
                    path=canonical_rel,
                    size_bytes=target.stat().st_size,
                    detail="quality=original",
                )
            return FileResponse(
                path=target,
                media_type=native_mime,
                headers={
                    "Content-Disposition": content_disposition_header("inline", target.name),
                    "X-Content-Type-Options": "nosniff",
                    "Content-Security-Policy": "default-src 'none'; media-src 'self'; frame-ancestors 'none'",
                    "Cache-Control": "private, max-age=0, must-revalidate",
                },
            )

        effective_quality = "compat" if quality == "original" else quality
        if not has_ffmpeg():
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Live transcode streaming requires ffmpeg on the host.",
            )

        if not await transcode_limiter.try_acquire():
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many active video transcode streams; try again shortly.",
            )

        try:
            info = await run_in_threadpool(probe_video, target)
            if (
                effective_quality in ("720p", "480p")
                and not can_decode_video(info.video_codec)
                and info.video_codec in COPY_COMPAT_VIDEO_CODECS
            ):
                effective_quality = "compat"
            cmd = build_ffmpeg_args(target, effective_quality, start_sec=start, info=info)
        except Exception as exc:
            await transcode_limiter.release()
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

        try:
            _, _, chunk_iter = await start_ffmpeg_stream(cmd, transcode_limiter)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail=f"Could not stream this video: {exc}",
            ) from exc

        audit.log(
            "stream",
            client_ip=get_client_ip(request),
            username=session.username,
            path=canonical_rel,
            size_bytes=target.stat().st_size,
            detail=f"quality={effective_quality},start={start:.1f}",
        )
        return StreamingResponse(
            chunk_iter,
            media_type="video/mp4",
            headers={
                "Content-Disposition": content_disposition_header("inline", f"{target.stem}.mp4"),
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "default-src 'none'; media-src 'self'; frame-ancestors 'none'",
                "Cache-Control": "private, no-store",
            },
        )

    @app.get("/api/files/comments")
    async def api_list_comments(request: Request, path: str = Query(...)):
        require_api_session(request)
        target, canonical_rel = resolve_safe_or_http(path, must_exist=True, allow_root=False)
        if not target.is_file():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Requested path is not a file")
        if PathSandbox.native_video_mime(target) is None and not PathSandbox.is_transcode_video(target):
            raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Comments are supported on video files")
        return {"path": canonical_rel, "comments": comment_store.list_comments(canonical_rel)}

    @app.post("/api/files/comments")
    async def api_add_comment(request: Request):
        session = require_api_session(request)
        verify_csrf_or_403(request, session)
        payload = await _parse_json_model(request, VideoCommentPayload)

        target, canonical_rel = resolve_safe_or_http(payload.path, must_exist=True, allow_root=False)
        if not target.is_file():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Requested path is not a file")
        if PathSandbox.native_video_mime(target) is None and not PathSandbox.is_transcode_video(target):
            raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Comments are supported on video files")

        cleaned_text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", payload.text).strip()
        if not cleaned_text:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Comment cannot be empty")

        device_label = describe_device(request.headers.get("user-agent", ""))
        item, all_comments = await run_in_threadpool(
            comment_store.add_comment,
            canonical_rel,
            session.username,
            device_label,
            cleaned_text,
        )
        audit.log(
            "comment",
            client_ip=get_client_ip(request),
            username=session.username,
            path=canonical_rel,
            detail=f"len={len(cleaned_text)}",
        )
        return {"path": canonical_rel, "comment": item, "comments": all_comments}

    # ------------------------------------------------------------------
    # Move & Delete (Rename removed by design)
    # ------------------------------------------------------------------

    @app.post("/api/files/move")
    async def api_move(request: Request):
        session = require_api_session(request)
        verify_csrf_or_403(request, session)
        payload = await _parse_json_model(request, MovePayload)

        src, canonical_src = resolve_safe_or_http(payload.path, must_exist=True, allow_root=False)
        dest_dir, _ = resolve_safe_or_http(payload.dest_dir, must_exist=True, allow_root=True)
        if not dest_dir.is_dir():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Destination is not a directory")

        if src.is_dir() and (dest_dir == src or dest_dir.is_relative_to(src)):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot move a folder into itself or one of its subfolders",
            )

        dest = dest_dir / src.name
        if dest.is_symlink():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Symbolic links are blocked")
        if dest == src:
            return _entry_metadata(sandbox, src)
        if dest.exists():
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An item with that name already exists in destination")

        try:
            src.rename(dest)
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied moving item") from exc
        except OSError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Could not move item: {exc.strerror or exc}") from exc

        canonical_dest = sandbox.to_rel_path(dest)
        await run_in_threadpool(comment_store.migrate_path, canonical_src, canonical_dest)
        audit.log(
            "move",
            client_ip=get_client_ip(request),
            username=session.username,
            path=canonical_src,
            detail=f"to={canonical_dest}",
        )
        return _entry_metadata(sandbox, dest)

    async def _perform_delete(request: Request, session: SessionData, rel_path: str) -> dict[str, Any]:
        target, canonical_rel = resolve_safe_or_http(rel_path, must_exist=True, allow_root=False)
        if target.is_dir():
            try:
                await run_in_threadpool(sandbox.ensure_no_symlinks_in_tree, target)
            except PathSecurityError as exc:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
            try:
                await run_in_threadpool(shutil.rmtree, target)
            except PermissionError as exc:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied deleting directory") from exc
            except OSError as exc:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Could not delete directory: {exc.strerror or exc}") from exc
        else:
            try:
                target.unlink()
            except PermissionError as exc:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied deleting file") from exc
            except OSError as exc:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Could not delete file: {exc.strerror or exc}") from exc

        await run_in_threadpool(comment_store.remove_path, canonical_rel)
        audit.log("delete", client_ip=get_client_ip(request), username=session.username, path=canonical_rel)
        return {"deleted": canonical_rel}

    @app.post("/api/files/delete")
    async def api_delete_post(request: Request):
        session = require_api_session(request)
        verify_csrf_or_403(request, session)
        payload = await _parse_json_model(request, DeletePayload)
        return await _perform_delete(request, session, payload.path)

    @app.delete("/api/files")
    async def api_delete_verb(request: Request, path: str = Query(...)):
        session = require_api_session(request)
        verify_csrf_or_403(request, session)
        return await _perform_delete(request, session, path)

    return app


app = create_app()
