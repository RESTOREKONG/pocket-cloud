"""Automated test suite for PocketVault Windows (multi-user, requests, UI, cross-platform host)."""

from __future__ import annotations

import json
import os
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.certs import ensure_wifi_cert
from app.config import HostSettings, ServerConfig, load_host_settings, save_host_settings
from app.main import create_app
from app.qr import get_qr_matrix, render_qr_terminal
from app.security import PathSandbox, verify_password
from app.setup_auth import (
    add_or_update_user,
    list_users,
    remove_user,
    validate_password,
    validate_username,
    write_auth_config,
)
from host.controller import HostController
from scripts.update_app import apply_update_from_dir


def _make_config(tmp_path: Path, **overrides) -> ServerConfig:
    storage_dir = tmp_path / "storage"
    config_dir = tmp_path / "config"
    logs_dir = tmp_path / "logs"
    storage_dir.mkdir(parents=True, exist_ok=True)
    config_dir.mkdir(parents=True, exist_ok=True)
    logs_dir.mkdir(parents=True, exist_ok=True)

    defaults = dict(
        base_dir=tmp_path,
        storage_dir=storage_dir,
        config_dir=config_dir,
        logs_dir=logs_dir,
        auth_file=config_dir / "auth.json",
        settings_file=config_dir / "settings.json",
        audit_log_file=logs_dir / "audit.log",
        host="127.0.0.1",
        port=8765,
        max_upload_bytes=2 * 1024 * 1024,
        session_ttl_seconds=3600,
        rate_limit_window_seconds=300,
        rate_limit_max_attempts=5,
        lockout_seconds=120,
        allow_access_requests=True,
    )
    defaults.update(overrides)
    return ServerConfig(**defaults)


def _setup_client(tmp_path: Path, username: str = "admin", password: str = "CorrectHorse!99", **cfg_overrides):
    cfg = _make_config(tmp_path, **cfg_overrides)
    write_auth_config(cfg.auth_file, username, password)
    app = create_app(cfg)
    client = TestClient(app, base_url="http://127.0.0.1:8765")
    return cfg, app, client


def _login(client: TestClient, username: str = "admin", password: str = "CorrectHorse!99") -> str:
    resp = client.post("/api/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["csrf_token"]


def test_multi_user_management_and_session_behavior(tmp_path: Path):
    cfg, _, admin_client = _setup_client(tmp_path)
    _login(admin_client)
    assert admin_client.get("/api/files").status_code == 200

    # Adding a second user preserves active admin session
    assert add_or_update_user(cfg.auth_file, "guest1", "GuestStrongPass!22") == "added"
    assert len(list_users(cfg.auth_file)) == 2
    assert admin_client.get("/api/files").status_code == 200

    # Second user can sign in
    guest_client = TestClient(admin_client.app, base_url="http://127.0.0.1:8765")
    _login(guest_client, "guest1", "GuestStrongPass!22")
    assert guest_client.get("/api/files").status_code == 200

    # Updating password rotates session secret and invalidates old sessions
    assert add_or_update_user(cfg.auth_file, "guest1", "NewGuestPass!9988") == "updated"
    assert guest_client.get("/api/files").status_code == 401
    _login(guest_client, "guest1", "NewGuestPass!9988")

    # Removing guest1 works; removing the last remaining user fails
    assert remove_user(cfg.auth_file, "guest1") is True
    with pytest.raises(ValueError):
        remove_user(cfg.auth_file, "admin")


def test_access_requests_flow_and_host_approval(tmp_path: Path):
    cfg, app, admin_client = _setup_client(tmp_path)
    admin_csrf = _login(admin_client)

    guest = TestClient(app, base_url="https://files.example.com")
    # Login page exposes Request Access when enabled
    login_html = guest.get("/login")
    assert login_html.status_code == 200
    assert 'data-allow-requests="1"' in login_html.text

    # Weak password rejected
    bad = guest.post("/api/request-access", json={"username": "alex", "password": "short", "note": "hi"})
    assert bad.status_code == 400

    # Valid access request succeeds and stores hashed password (not plaintext)
    req_resp = guest.post(
        "/api/request-access",
        json={"username": "alex", "password": "AlexStrongPass!123", "note": "From phone"},
    )
    assert req_resp.status_code == 200, req_resp.text
    req_id = req_resp.json()["request"]["id"]

    raw_requests = (cfg.config_dir / "access_requests.json").read_text(encoding="utf-8")
    assert "AlexStrongPass!123" not in raw_requests

    # Duplicate pending username blocked
    dup = guest.post(
        "/api/request-access",
        json={"username": "alex", "password": "AnotherPass!999", "note": "again"},
    )
    assert dup.status_code == 409

    # Remote browser cannot access admin requests list
    assert guest.get("/api/admin/requests", headers={"cf-ray": "123-ORD"}).status_code == 401

    # Host approves the request
    pending = admin_client.get("/api/admin/requests")
    assert pending.status_code == 200
    assert len(pending.json()["requests"]) == 1

    approve = admin_client.post(
        "/api/admin/requests/approve",
        headers={"X-CSRF-Token": admin_csrf},
        json={"request_id": req_id},
    )
    assert approve.status_code == 200
    assert approve.json()["username"] == "alex"

    # Alex can now sign in
    _login(guest, "alex", "AlexStrongPass!123")


def test_access_requests_disabled_blocks_submissions(tmp_path: Path):
    _, app, _ = _setup_client(tmp_path, allow_access_requests=False)
    guest = TestClient(app, base_url="http://127.0.0.1:8765")
    assert 'data-allow-requests="0"' in guest.get("/login").text
    r = guest.post("/api/request-access", json={"username": "bob", "password": "BobPassword!999"})
    assert r.status_code == 403


def test_rename_is_removed_from_ui_and_api(tmp_path: Path):
    _, _, client = _setup_client(tmp_path)
    csrf = _login(client)

    home = client.get("/")
    assert home.status_code == 200
    assert "openRenameModal" not in home.text

    app_js = client.get("/static/app.js")
    assert app_js.status_code == 200
    assert "/api/files/rename" not in app_js.text

    r = client.post(
        "/api/files/rename",
        headers={"X-CSRF-Token": csrf},
        json={"path": "a.txt", "new_name": "b.txt"},
    )
    assert r.status_code in (404, 405)


def test_subfolder_search_uploads_zip_and_comment_cleanup(tmp_path: Path):
    cfg, _, client = _setup_client(tmp_path)
    csrf = _login(client)

    # Create folder and upload files
    mk = client.post("/api/files/mkdir", headers={"X-CSRF-Token": csrf}, json={"parent": "", "name": "Movies"})
    assert mk.status_code == 200

    up = client.post(
        "/api/files/upload?path=Movies",
        headers={"X-CSRF-Token": csrf},
        files=[("files", ("trip_clip.mp4", b"\x00\x00\x00\x18ftypmp42", "video/mp4"))],
    )
    assert up.status_code == 200

    # Deep subfolder search finds trip_clip.mp4 from root
    sr = client.get("/api/files/search?q=trip_clip&path=")
    assert sr.status_code == 200
    names = [e["path"] for e in sr.json()["entries"]]
    assert "Movies/trip_clip.mp4" in names

    # Zip download works cleanly across platforms
    zresp = client.get("/api/files/download-zip?path=Movies")
    assert zresp.status_code == 200
    with zipfile.ZipFile(io_bytes := __import__("io").BytesIO(zresp.content)) as zf:
        assert "trip_clip.mp4" in zf.namelist()
    del io_bytes

    # Add comment and verify delete removes comment too
    c = client.post(
        "/api/files/comments",
        headers={"X-CSRF-Token": csrf},
        json={"path": "Movies/trip_clip.mp4", "text": "Great clip!"},
    )
    assert c.status_code == 200
    assert len(c.json()["comments"]) == 1

    d = client.post(
        "/api/files/delete",
        headers={"X-CSRF-Token": csrf},
        json={"path": "Movies/trip_clip.mp4"},
    )
    assert d.status_code == 200
    comments_json = json.loads((cfg.logs_dir / "comments.json").read_text(encoding="utf-8"))
    assert "Movies/trip_clip.mp4" not in comments_json


def test_chunked_upload_and_path_sandbox(tmp_path: Path):
    cfg, _, client = _setup_client(tmp_path)
    csrf = _login(client)

    payload = b"A" * 5000 + b"B" * 4000
    init = client.post(
        "/api/files/upload/init",
        headers={"X-CSRF-Token": csrf},
        json={"path": "", "filename": "big.bin", "total_size": len(payload), "overwrite": False},
    )
    assert init.status_code == 200
    uid = init.json()["upload_id"]

    c1 = client.post(
        f"/api/files/upload/chunk?upload_id={uid}&offset=0",
        headers={"X-CSRF-Token": csrf},
        content=payload[:5000],
    )
    assert c1.status_code == 200

    c2 = client.post(
        f"/api/files/upload/chunk?upload_id={uid}&offset=5000",
        headers={"X-CSRF-Token": csrf},
        content=payload[5000:],
    )
    assert c2.status_code == 200

    done = client.post(
        "/api/files/upload/complete",
        headers={"X-CSRF-Token": csrf},
        json={"upload_id": uid},
    )
    assert done.status_code == 200
    assert (cfg.storage_dir / "big.bin").read_bytes() == payload

    # Path traversal blocked
    assert client.get("/api/files/download?path=../config/auth.json").status_code == 400


def test_settings_certs_qr_updater_and_host_controller(tmp_path: Path):
    # Settings persistence
    sfile = tmp_path / "config" / "settings.json"
    s = HostSettings(
        port=8899,
        custom_domain_enabled=True,
        custom_domain_url="https://files.example.com",
        cloudflare_tunnel_token="eyJ-demo-token",
        allow_access_requests=False,
        setup_completed=True,
    )
    save_host_settings(sfile, s)
    loaded = load_host_settings(sfile)
    assert loaded.port == 8899
    assert loaded.custom_domain_enabled is True
    assert loaded.custom_domain_url == "https://files.example.com"
    assert loaded.allow_access_requests is False

    # Wi-Fi cert generation
    cert, key = ensure_wifi_cert(tmp_path / "config", "192.168.1.50")
    assert cert.is_file() and key.is_file()

    # QR matrix & terminal rendering
    mat = get_qr_matrix("https://files.example.com")
    assert len(mat) > 10 and len(mat) == len(mat[0])
    assert render_qr_terminal("https://files.example.com").strip()

    # Safe updater preserves config/, storage/, logs/
    src = tmp_path / "src_release"
    dst = tmp_path / "installed"
    (src / "app").mkdir(parents=True)
    (src / "app" / "main.py").write_text("# new code", encoding="utf-8")
    (src / "VERSION").write_text("1.0.1\n", encoding="utf-8")
    (dst / "config").mkdir(parents=True)
    (dst / "config" / "auth.json").write_text("secret", encoding="utf-8")
    (dst / "storage").mkdir(parents=True)
    (dst / "storage" / "photo.jpg").write_text("keep", encoding="utf-8")
    apply_update_from_dir(src, dst)
    assert (dst / "VERSION").read_text(encoding="utf-8").strip() == "1.0.1"
    assert (dst / "config" / "auth.json").read_text(encoding="utf-8") == "secret"
    assert (dst / "storage" / "photo.jpg").read_text(encoding="utf-8") == "keep"

    # HostController local start/stop & user/IP-block helpers
    ctrl = HostController(base_dir=tmp_path / "host_env")
    ctrl.upsert_user("owner", "OwnerStrongPass!1", role="admin")
    hs = ctrl.get_settings()
    hs.port = 18976
    hs.setup_completed = True
    ctrl.save_settings(hs)

    snap = ctrl.start(mode="local")
    try:
        assert snap["running"] is True
        assert snap["mode"] == "local"
        blocked_ip = ctrl.block_ip("203.0.113.55", label="Test")
        assert blocked_ip == "203.0.113.55"
        assert len(ctrl.list_blocked_ips()) == 1
        assert ctrl.unblock_ip("203.0.113.55") is True
    finally:
        ctrl.stop()
    assert ctrl.is_running() is False


def test_windowed_none_stdio_server_start(tmp_path: Path):
    """Ensure windowed PyInstaller / pythonw.exe (stdout/stderr=None) starts uvicorn cleanly."""
    import sys

    ctrl = HostController(base_dir=tmp_path / "windowed_env")
    ctrl.upsert_user("owner", "OwnerStrongPass!1", role="admin")
    hs = ctrl.get_settings()
    hs.port = 18977
    hs.setup_completed = True
    ctrl.save_settings(hs)

    orig_out, orig_err = sys.stdout, sys.stderr
    try:
        sys.stdout = None
        sys.stderr = None
        snap = ctrl.start(mode="local")
        assert snap["running"] is True
    finally:
        sys.stdout = orig_out
        sys.stderr = orig_err
        ctrl.stop()
