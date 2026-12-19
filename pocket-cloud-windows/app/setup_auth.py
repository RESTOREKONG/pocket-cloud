"""Multi-user credential management and validation for PocketVault."""

from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path

from app.config import ServerConfig
from app.security import AuthNotConfiguredError, UserRecord, hash_password, load_auth_config

USERNAME_RE = re.compile(r"^[A-Za-z0-9._@-]{1,64}$")
MIN_PASSWORD_LEN = 10
MAX_PASSWORD_LEN = 512

WEAK_PASSWORDS = frozenset(
    {
        "1234567890",
        "0123456789",
        "123456789012",
        "password123",
        "password1234",
        "qwertyuiop",
        "admin12345",
        "adminadmin",
        "letmein123",
        "changeme123",
    }
)


def _safe_chmod(path: Path, mode: int) -> None:
    try:
        os.chmod(path, mode)
    except OSError:
        pass


def validate_username(raw_username: str) -> str:
    username = raw_username.strip()
    if not USERNAME_RE.fullmatch(username):
        raise ValueError(
            "Username must be 1-64 characters and contain only letters, numbers, '.', '_', '-', or '@'."
        )
    return username


def validate_password(password: str, username: str) -> None:
    if len(password) < MIN_PASSWORD_LEN:
        raise ValueError(f"Password must be at least {MIN_PASSWORD_LEN} characters long.")
    if len(password) > MAX_PASSWORD_LEN:
        raise ValueError(f"Password must be at most {MAX_PASSWORD_LEN} characters long.")
    if not password.strip():
        raise ValueError("Password cannot be blank or whitespace only.")
    if password.lower() == username.lower():
        raise ValueError("Password cannot be the same as the username.")
    if len(set(password)) < 3:
        raise ValueError("Password is too repetitive. Mix different characters.")
    if password.strip().lower() in WEAK_PASSWORDS:
        raise ValueError("Password is too common. Choose a stronger password or passphrase.")


def _atomic_save_auth_payload(auth_file: Path, payload: dict) -> None:
    auth_file.parent.mkdir(parents=True, exist_ok=True)
    _safe_chmod(auth_file.parent, 0o700)

    tmp_path = auth_file.parent / f".auth_{secrets.token_hex(8)}.tmp"
    raw = (json.dumps(payload, indent=2) + "\n").encode("utf-8")
    fd = os.open(tmp_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.write(fd, raw)
        os.fsync(fd)
    finally:
        os.close(fd)

    _safe_chmod(tmp_path, 0o600)
    os.replace(tmp_path, auth_file)
    _safe_chmod(auth_file, 0o600)


def _records_to_payload(users: list[UserRecord], session_secret: str) -> dict:
    return {
        "session_secret": session_secret,
        "users": [
            {
                "username": u.username,
                "salt": u.salt_b64,
                "password_hash": u.password_hash_b64,
                "role": u.role,
                "created_at": u.created_at or datetime.now(timezone.utc).isoformat(),
            }
            for u in users
        ],
    }


def write_auth_config(auth_file: Path, username: str, password: str) -> None:
    """Create or reset auth.json with a single admin user and fresh session_secret."""
    clean_user = validate_username(username)
    validate_password(password, clean_user)
    salt_b64, password_hash_b64 = hash_password(password)
    rec = UserRecord(
        username=clean_user,
        salt_b64=salt_b64,
        password_hash_b64=password_hash_b64,
        role="admin",
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    _atomic_save_auth_payload(auth_file, _records_to_payload([rec], secrets.token_urlsafe(48)))


def add_or_update_user(
    auth_file: Path,
    username: str,
    password: str,
    *,
    role: str = "user",
) -> str:
    """Add a new user (preserving existing sessions) or update an existing user's password (rotating secret)."""
    clean_user = validate_username(username)
    validate_password(password, clean_user)
    salt_b64, password_hash_b64 = hash_password(password)
    return add_or_update_hashed_user(
        auth_file,
        clean_user,
        salt_b64,
        password_hash_b64,
        role=role,
    )


def add_or_update_hashed_user(
    auth_file: Path,
    username: str,
    salt_b64: str,
    password_hash_b64: str,
    *,
    role: str = "user",
) -> str:
    """Insert or update a pre-hashed user in auth.json. Returns 'added' or 'updated'."""
    clean_user = validate_username(username)
    existing_users: list[UserRecord] = []
    session_secret = secrets.token_urlsafe(48)

    if auth_file.exists():
        try:
            cfg = load_auth_config(auth_file)
            existing_users = list(cfg.users)
            session_secret = cfg.session_secret
        except AuthNotConfiguredError:
            existing_users = []

    now_iso = datetime.now(timezone.utc).isoformat()
    updated_list: list[UserRecord] = []
    action = "added"
    for rec in existing_users:
        if rec.username.casefold() == clean_user.casefold():
            action = "updated"
            updated_list.append(
                UserRecord(
                    username=clean_user,
                    salt_b64=salt_b64,
                    password_hash_b64=password_hash_b64,
                    role=rec.role or role,
                    created_at=rec.created_at or now_iso,
                )
            )
        else:
            updated_list.append(rec)

    if action == "added":
        assigned_role = "admin" if not updated_list else role
        updated_list.append(
            UserRecord(
                username=clean_user,
                salt_b64=salt_b64,
                password_hash_b64=password_hash_b64,
                role=assigned_role,
                created_at=now_iso,
            )
        )
    else:
        # Rotate session secret when a password is changed so old sessions invalidate.
        session_secret = secrets.token_urlsafe(48)

    _atomic_save_auth_payload(auth_file, _records_to_payload(updated_list, session_secret))
    return action


def remove_user(auth_file: Path, username: str) -> bool:
    """Remove a user from auth.json (refuses to delete the last remaining user). Rotates secret."""
    clean_user = validate_username(username)
    cfg = load_auth_config(auth_file)
    kept = [u for u in cfg.users if u.username.casefold() != clean_user.casefold()]
    if len(kept) == len(cfg.users):
        return False
    if not kept:
        raise ValueError("Cannot delete the last remaining user account.")
    _atomic_save_auth_payload(auth_file, _records_to_payload(kept, secrets.token_urlsafe(48)))
    return True


def list_users(auth_file: Path) -> list[dict[str, str]]:
    """Return non-sensitive user metadata from auth.json."""
    if not auth_file.exists():
        return []
    try:
        cfg = load_auth_config(auth_file)
    except AuthNotConfiguredError:
        return []
    return [
        {
            "username": u.username,
            "role": u.role,
            "created_at": u.created_at,
        }
        for u in cfg.users
    ]


def interactive_setup(auth_file: Path) -> int:
    if not sys.stdin.isatty():
        print("Error: interactive password setup requires a terminal (TTY).", file=sys.stderr)
        return 1

    print("============================================================")
    print("  PocketVault — Credential Setup")
    print("============================================================")
    try:
        username = ""
        for _ in range(5):
            raw = input("Username [admin]: ").strip()
            candidate = raw or "admin"
            try:
                username = validate_username(candidate)
                break
            except ValueError as exc:
                print(f"Invalid username: {exc}")
        else:
            return 1

        for _ in range(5):
            pw1 = getpass.getpass("Password (10+ chars): ")
            try:
                validate_password(pw1, username)
            except ValueError as exc:
                print(f"Weak password: {exc}")
                continue
            pw2 = getpass.getpass("Confirm password: ")
            if pw1 != pw2:
                print("Passwords did not match.")
                continue
            action = add_or_update_user(auth_file, username, pw1)
            print(f"User '{username}' {action} successfully.")
            return 0
    except (KeyboardInterrupt, EOFError):
        print("\nSetup cancelled.", file=sys.stderr)
        return 1
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Set up or change PocketVault login credentials.")
    parser.add_argument("--check", action="store_true", help="Exit 0 if auth.json exists, 1 otherwise.")
    args = parser.parse_args(argv)

    cfg = ServerConfig.from_env()
    if args.check:
        return 0 if cfg.auth_file.exists() else 1
    return interactive_setup(cfg.auth_file)


if __name__ == "__main__":
    raise SystemExit(main())
