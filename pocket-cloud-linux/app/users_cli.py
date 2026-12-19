"""Terminal CLI for managing multi-user accounts, access requests, custom domain, and guided setup."""

from __future__ import annotations

import argparse
import getpass
import os
import sys
from pathlib import Path

from app.config import ServerConfig, load_host_settings, save_host_settings
from app.security import AccessRequestStore
from app.setup_auth import (
    add_or_update_hashed_user,
    add_or_update_user,
    list_users,
    remove_user,
    validate_password,
    validate_username,
)


def _cfg() -> ServerConfig:
    base_override = os.environ.get("SERVER_BASE_DIR")
    return ServerConfig.from_env(base_dir=Path(base_override).resolve() if base_override else None)


def _prompt_password(username: str) -> str:
    for _ in range(5):
        pw1 = getpass.getpass(f"Password for '{username}' (10+ chars): ")
        try:
            validate_password(pw1, username)
        except ValueError as exc:
            print(f"Weak password: {exc}")
            continue
        pw2 = getpass.getpass("Confirm password: ")
        if pw1 != pw2:
            print("Passwords did not match.")
            continue
        return pw1
    raise RuntimeError("Too many invalid password attempts.")


def cmd_list(cfg: ServerConfig) -> int:
    users = list_users(cfg.auth_file)
    print(f"Configured users: {len(users)}")
    if users:
        print(f"{'#':<4} {'Username':<24} {'Role':<10} {'Created'}")
        print("-" * 64)
        for idx, u in enumerate(users, start=1):
            print(f"{idx:<4} {u['username']:<24} {u['role']:<10} {u['created_at'][:19]}")
    reqs = AccessRequestStore(cfg.requests_file).list_public()
    print(f"\nPending access requests: {len(reqs)}")
    return 0


def cmd_add_or_passwd(cfg: ServerConfig, raw_username: str | None) -> int:
    if raw_username:
        uname = validate_username(raw_username)
    else:
        raw = input("Username [admin]: ").strip() or "admin"
        uname = validate_username(raw)
    pw = _prompt_password(uname)
    action = add_or_update_user(cfg.auth_file, uname, pw)
    print(f"User '{uname}' {action} successfully.")
    return 0


def cmd_remove(cfg: ServerConfig, username: str) -> int:
    removed = remove_user(cfg.auth_file, username)
    if not removed:
        print(f"User '{username}' not found.", file=sys.stderr)
        return 1
    print(f"Removed user '{username}'.")
    return 0


def cmd_requests(cfg: ServerConfig) -> int:
    reqs = AccessRequestStore(cfg.requests_file).list_public()
    settings = load_host_settings(cfg.settings_file)
    print(f"Guest Access Requests: {'ENABLED' if settings.allow_access_requests else 'DISABLED'}")
    print(f"Pending requests: {len(reqs)}")
    if not reqs:
        return 0
    print()
    print(f"{'#':<4} {'ID':<18} {'Username':<16} {'IP':<16} {'Device':<20} {'Note'}")
    print("-" * 92)
    for idx, r in enumerate(reqs, start=1):
        print(f"{idx:<4} {r['id']:<18} {r['username'][:15]:<16} {r['client_ip'][:15]:<16} {r['device'][:19]:<20} {r['note'][:24]}")
    print("\nApprove with: ./users.sh approve <#|id>   |   Deny with: ./users.sh deny <#|id>")
    return 0


def _resolve_request_id(cfg: ServerConfig, target: str) -> str | None:
    reqs = AccessRequestStore(cfg.requests_file).list_public()
    t = target.strip()
    if t.isdigit():
        idx = int(t)
        if 1 <= idx <= len(reqs):
            return reqs[idx - 1]["id"]
        return None
    for r in reqs:
        if r["id"] == t or r["id"].startswith(t) or r["username"].casefold() == t.casefold():
            return r["id"]
    return None


def cmd_approve(cfg: ServerConfig, target: str) -> int:
    rid = _resolve_request_id(cfg, target)
    if not rid:
        print(f"No pending access request matching '{target}'.", file=sys.stderr)
        return 1
    item = AccessRequestStore(cfg.requests_file).pop_by_id(rid)
    if item is None:
        print("Request disappeared.", file=sys.stderr)
        return 1
    add_or_update_hashed_user(cfg.auth_file, item["username"], item["salt"], item["password_hash"], role="user")
    print(f"Approved user '{item['username']}'! They can now sign in.")
    return 0


def cmd_deny(cfg: ServerConfig, target: str) -> int:
    rid = _resolve_request_id(cfg, target)
    if not rid:
        print(f"No pending access request matching '{target}'.", file=sys.stderr)
        return 1
    item = AccessRequestStore(cfg.requests_file).pop_by_id(rid)
    print(f"Denied request for '{item['username'] if item else target}'.")
    return 0


def cmd_allow_requests(cfg: ServerConfig, state: str) -> int:
    s = load_host_settings(cfg.settings_file)
    s.allow_access_requests = state.lower() in ("on", "true", "1", "yes", "enable")
    save_host_settings(cfg.settings_file, s)
    print(f"Guest Access Requests on web login: {'ENABLED' if s.allow_access_requests else 'DISABLED'}")
    return 0


def cmd_domain(cfg: ServerConfig, disable: bool = False) -> int:
    s = load_host_settings(cfg.settings_file)
    if disable:
        s.custom_domain_enabled = False
        save_host_settings(cfg.settings_file, s)
        print("Switched to Free Quick Tunnel (random *.trycloudflare.com link).")
        return 0

    print("============================================================")
    print("  Custom Domain Setup (Cloudflare Tunnel Token)")
    print("============================================================")
    print("Tip: Works with any domain registrar (where you bought your domain) connected to free Cloudflare DNS.")
    print("Enter your full link (e.g. https://files.yourdomain.com) or leave blank for the free automatic link.")
    print()
    domain = input(f"Custom Domain URL (e.g. https://files.yourdomain.com) [{s.custom_domain_url or 'none'}]: ").strip()
    if not domain:
        if s.custom_domain_url and input("Keep existing custom domain? [y/N]: ").strip().lower() == "y":
            return 0
        s.custom_domain_enabled = False
        save_host_settings(cfg.settings_file, s)
        print("Using Free Quick Tunnel.")
        return 0
    if not domain.startswith(("http://", "https://")):
        domain = f"https://{domain}"
    token = getpass.getpass("Cloudflare Tunnel Token (starts with eyJ..., hidden input): ").strip()
    if not token:
        print("Tunnel Token cannot be empty for custom domain.", file=sys.stderr)
        return 1
    s.custom_domain_enabled = True
    s.custom_domain_url = domain
    s.cloudflare_tunnel_token = token
    save_host_settings(cfg.settings_file, s)
    print(f"Saved custom domain: {domain}")
    return 0


def cmd_wizard(cfg: ServerConfig) -> int:
    print("============================================================")
    print("  PocketVault Linux — Guided Terminal Setup Wizard")
    print("============================================================")
    s = load_host_settings(cfg.settings_file)

    print("\n[Step 1/4] Host Account")
    if not list_users(cfg.auth_file):
        cmd_add_or_passwd(cfg, None)
    else:
        print(f"Existing user(s): {', '.join(u['username'] for u in list_users(cfg.auth_file))}")
        if input("Add another user or change a password now? [y/N]: ").strip().lower() == "y":
            cmd_add_or_passwd(cfg, None)

    print("\n[Step 2/4] Guest Access Requests")
    ans = input(f"Allow guests to click 'Request Access' on the web login page? [{'Y/n' if s.allow_access_requests else 'y/N'}]: ").strip().lower()
    if ans in ("y", "yes"):
        s.allow_access_requests = True
    elif ans in ("n", "no"):
        s.allow_access_requests = False

    print("\n[Step 3/4] Shared Storage Folder")
    default_storage = s.storage_dir or str(cfg.base_dir / "storage")
    chosen_storage = input(f"Storage folder path [{default_storage}]: ").strip() or default_storage
    storage_path = Path(chosen_storage).expanduser().resolve()
    storage_path.mkdir(parents=True, exist_ok=True)
    s.storage_dir = str(storage_path)

    print("\n[Step 4/4] Custom Domain (Optional)")
    if input("Do you want to connect your own domain via Cloudflare Tunnel Token? [y/N]: ").strip().lower() == "y":
        save_host_settings(cfg.settings_file, s)
        cmd_domain(cfg, disable=False)
        s = load_host_settings(cfg.settings_file)
    else:
        s.custom_domain_enabled = False

    s.setup_completed = True
    save_host_settings(cfg.settings_file, s)
    print("\nSetup complete! Run ./start.sh (Terminal) or ./start-ui.sh (Desktop UI).")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="users.sh", description="Manage PocketVault users, access requests, and custom domain.")
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("list", help="List users and pending request count")
    add_p = sub.add_parser("add", help="Add a user or update password")
    add_p.add_argument("username", nargs="?")
    pw_p = sub.add_parser("passwd", help="Change a user's password")
    pw_p.add_argument("username", nargs="?")
    rm_p = sub.add_parser("remove", help="Remove a user account")
    rm_p.add_argument("username")
    sub.add_parser("requests", help="List pending guest access requests")
    app_p = sub.add_parser("approve", help="Approve an access request (#, id, or username)")
    app_p.add_argument("target")
    deny_p = sub.add_parser("deny", help="Deny an access request (#, id, or username)")
    deny_p.add_argument("target")
    ar_p = sub.add_parser("allow-requests", help="Enable/disable guest access requests ('on' or 'off')")
    ar_p.add_argument("state")
    dom_p = sub.add_parser("domain", help="Configure custom domain + Cloudflare Tunnel Token")
    dom_p.add_argument("--off", action="store_true", help="Switch back to free quick tunnel")
    sub.add_parser("wizard", help="Run guided terminal setup wizard")

    args = parser.parse_args(argv)
    cfg = _cfg()

    try:
        if args.command in (None, "list"):
            return cmd_list(cfg)
        if args.command in ("add", "passwd"):
            return cmd_add_or_passwd(cfg, args.username)
        if args.command == "remove":
            return cmd_remove(cfg, args.username)
        if args.command == "requests":
            return cmd_requests(cfg)
        if args.command == "approve":
            return cmd_approve(cfg, args.target)
        if args.command == "deny":
            return cmd_deny(cfg, args.target)
        if args.command == "allow-requests":
            return cmd_allow_requests(cfg, args.state)
        if args.command == "domain":
            return cmd_domain(cfg, disable=args.off)
        if args.command == "wizard":
            return cmd_wizard(cfg)
    except (ValueError, RuntimeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
