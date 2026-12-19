"""Automated test suite for PocketVault Linux (Terminal + UI + Bubblewrap integration)."""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import time
import urllib.request
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.certs import ensure_wifi_cert
from app.config import HostSettings, ServerConfig, load_host_settings, save_host_settings
from app.main import create_app
from app.qr import get_qr_matrix, render_qr_terminal
from app.setup_auth import add_or_update_user, list_users, remove_user, write_auth_config
from app.users_cli import main as users_cli_main
from host.controller import HostController
from scripts.update_app import apply_update_from_dir

SERVER_ROOT = Path(__file__).resolve().parent.parent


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
        requests_file=logs_dir / "access_requests.json",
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


def test_multi_user_management_and_sessions(tmp_path: Path):
    cfg, _, admin_client = _setup_client(tmp_path)
    _login(admin_client)
    assert admin_client.get("/api/files").status_code == 200

    assert add_or_update_user(cfg.auth_file, "friend1", "FriendStrongPass!22") == "added"
    assert len(list_users(cfg.auth_file)) == 2
    assert admin_client.get("/api/files").status_code == 200

    friend_client = TestClient(admin_client.app, base_url="http://127.0.0.1:8765")
    _login(friend_client, "friend1", "FriendStrongPass!22")
    assert friend_client.get("/api/files").status_code == 200

    assert add_or_update_user(cfg.auth_file, "friend1", "FriendUpdatedPass!99") == "updated"
    assert friend_client.get("/api/files").status_code == 401
    _login(friend_client, "friend1", "FriendUpdatedPass!99")

    assert remove_user(cfg.auth_file, "friend1") is True
    with pytest.raises(ValueError):
        remove_user(cfg.auth_file, "admin")


def test_access_requests_stored_in_logs_and_terminal_cli_approval(tmp_path: Path, monkeypatch):
    cfg, app, _ = _setup_client(tmp_path)
    guest = TestClient(app, base_url="https://files.example.com")
    assert 'data-allow-requests="1"' in guest.get("/login").text

    req = guest.post(
        "/api/request-access",
        json={"username": "sam", "password": "SamStrongPass!123", "note": "Linux phone"},
    )
    assert req.status_code == 200, req.text
    assert cfg.requests_file.is_file()
    assert "SamStrongPass!123" not in cfg.requests_file.read_text(encoding="utf-8")

    # Approve via Terminal users CLI
    monkeypatch.setenv("SERVER_BASE_DIR", str(tmp_path))
    monkeypatch.setenv("SERVER_CONFIG_DIR", str(cfg.config_dir))
    monkeypatch.setenv("SERVER_LOGS_DIR", str(cfg.logs_dir))
    assert users_cli_main(["requests"]) == 0
    assert users_cli_main(["approve", "1"]) == 0

    _login(guest, "sam", "SamStrongPass!123")


def test_rename_removed_everywhere(tmp_path: Path):
    _, _, client = _setup_client(tmp_path)
    csrf = _login(client)
    assert "openRenameModal" not in client.get("/").text
    assert "/api/files/rename" not in client.get("/static/app.js").text
    assert client.post("/api/files/rename", headers={"X-CSRF-Token": csrf}, json={"path": "a", "new_name": "b"}).status_code in (404, 405)


def test_search_zip_and_comment_cleanup_on_delete(tmp_path: Path):
    cfg, _, client = _setup_client(tmp_path)
    csrf = _login(client)
    assert client.post("/api/files/mkdir", headers={"X-CSRF-Token": csrf}, json={"parent": "", "name": "Clips"}).status_code == 200
    assert client.post(
        "/api/files/upload?path=Clips",
        headers={"X-CSRF-Token": csrf},
        files=[("files", ("demo.mp4", b"\x00\x00\x00\x18ftypmp42", "video/mp4"))],
    ).status_code == 200

    sr = client.get("/api/files/search?q=demo&path=")
    assert sr.status_code == 200
    assert [e["path"] for e in sr.json()["entries"]] == ["Clips/demo.mp4"]

    zr = client.get("/api/files/download-zip?path=Clips")
    assert zr.status_code == 200
    with zipfile.ZipFile(io.BytesIO(zr.content)) as zf:
        assert "demo.mp4" in zf.namelist()

    assert client.post("/api/files/comments", headers={"X-CSRF-Token": csrf}, json={"path": "Clips/demo.mp4", "text": "Nice"}).status_code == 200
    assert client.post("/api/files/delete", headers={"X-CSRF-Token": csrf}, json={"path": "Clips/demo.mp4"}).status_code == 200
    assert "Clips/demo.mp4" not in json.loads((cfg.logs_dir / "comments.json").read_text(encoding="utf-8"))


def test_certs_qr_settings_updater_and_controller(tmp_path: Path):
    sfile = tmp_path / "config" / "settings.json"
    save_host_settings(sfile, HostSettings(port=8891, custom_domain_enabled=True, custom_domain_url="https://box.example.com"))
    loaded = load_host_settings(sfile)
    assert loaded.port == 8891 and loaded.custom_domain_enabled is True

    cert, key = ensure_wifi_cert(tmp_path / "config", "192.168.1.44")
    assert cert.is_file() and key.is_file()
    assert len(get_qr_matrix("https://box.example.com")) > 10
    assert render_qr_terminal("https://box.example.com").strip()

    src, dst = tmp_path / "rel", tmp_path / "inst"
    (src / "app").mkdir(parents=True)
    (src / "VERSION").write_text("1.0.2\n", encoding="utf-8")
    (dst / "config").mkdir(parents=True)
    (dst / "config" / "auth.json").write_text("keep", encoding="utf-8")
    apply_update_from_dir(src, dst)
    assert (dst / "VERSION").read_text(encoding="utf-8").strip() == "1.0.2"
    assert (dst / "config" / "auth.json").read_text(encoding="utf-8") == "keep"

    ctrl = HostController(base_dir=tmp_path / "ui_env")
    ctrl.upsert_user("owner", "OwnerStrongPass!1", role="admin")
    hs = ctrl.get_settings()
    hs.port = 18987
    hs.use_bwrap_sandbox = False
    hs.setup_completed = True
    ctrl.save_settings(hs)
    snap = ctrl.start(mode="local")
    try:
        assert snap["running"] is True
        assert ctrl.block_ip("198.51.100.10", label="Phone") == "198.51.100.10"
        assert ctrl.unblock_ip("198.51.100.10") is True
    finally:
        ctrl.stop()
    assert ctrl.is_running() is False


def test_real_bwrap_sandbox_integration(tmp_path: Path):
    venv_py = SERVER_ROOT / ".venv" / "bin" / "python"
    if not shutil.which("bwrap") or not venv_py.is_file():
        pytest.skip("bwrap or .venv not available in current test runner")
    dep_check = subprocess.run([str(venv_py), "-c", "import fastapi, uvicorn"], capture_output=True, check=False)
    if dep_check.returncode != 0:
        pytest.skip(".venv dependencies not installed yet (run ./install.sh)")

    stage = tmp_path / "bwrap_srv"
    (stage / "bin").mkdir(parents=True)
    (stage / "config").mkdir(mode=0o700)
    (stage / "storage").mkdir(mode=0o700)
    (stage / "logs").mkdir(mode=0o700)
    (stage / "run" / "tmp").mkdir(parents=True, mode=0o700)
    os.symlink(SERVER_ROOT / "app", stage / "app")
    os.symlink(SERVER_ROOT / ".venv", stage / ".venv")
    run_sh = stage / "bin" / "run-sandboxed.sh"
    run_sh.write_text((SERVER_ROOT / "bin" / "run-sandboxed.sh").read_text(encoding="utf-8"), encoding="utf-8")
    run_sh.chmod(0o755)
    write_auth_config(stage / "config" / "auth.json", "admin", "SandboxPass!123")

    env = os.environ.copy()
    env.update({"SERVER_HOST": "127.0.0.1", "SERVER_PORT": "18993"})
    proc = subprocess.Popen([str(run_sh)], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        ok = False
        for _ in range(40):
            if proc.poll() is not None:
                break
            try:
                with urllib.request.urlopen("http://127.0.0.1:18993/health", timeout=1.0) as resp:
                    if resp.status == 200:
                        ok = True
                        break
            except Exception:
                time.sleep(0.2)
        assert ok, "bwrap sandboxed server failed health check"
    finally:
        proc.terminate()
        proc.wait(timeout=5)
