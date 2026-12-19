"""Terminal CLI for live device monitoring, kicking, and IP blocking on PocketVault."""

from __future__ import annotations

import argparse
import ipaddress
import os
import select
import sys
import termios
import time
import tty
from datetime import datetime, timezone
from pathlib import Path

import httpx

from app.config import ServerConfig
from app.security import (
    SESSION_COOKIE_NAME,
    AuthNotConfiguredError,
    SessionManager,
    load_auth_config,
    load_blocked_ips,
    normalize_ip,
    write_blocked_ips,
)

BLOCKED_IPS_FILENAME = "blocked_ips.json"


def _detect_base_url(server_dir: Path, cfg: ServerConfig) -> tuple[str, bool]:
    run_dir = server_dir / "run"
    addr_file = run_dir / "server.addr"
    wifi_file = run_dir / "wifi.url"

    host = cfg.host
    port = cfg.port
    if addr_file.is_file():
        raw = addr_file.read_text(encoding="utf-8").strip()
        if ":" in raw:
            h, p = raw.rsplit(":", 1)
            if h:
                host = h
            if p.isdigit():
                port = int(p)
    if host == "0.0.0.0":
        host = "127.0.0.1"
    use_ssl = wifi_file.is_file()
    scheme = "https" if use_ssl else "http"
    return f"{scheme}://{host}:{port}", use_ssl


def _format_idle(seconds: int) -> str:
    if seconds < 10:
        return "Active now"
    if seconds < 60:
        return f"{seconds}s ago"
    if seconds < 3600:
        return f"{seconds // 60}m ago"
    return f"{seconds // 3600}h ago"


def _create_cli_client(cfg: ServerConfig, base_url: str) -> tuple[httpx.Client, str]:
    auth_cfg = load_auth_config(cfg.auth_file)
    sm = SessionManager(auth_cfg.session_secret, cfg.session_ttl_seconds)
    cookie_val, csrf_token = sm.create_session(
        auth_cfg.primary_username,
        client_ip="127.0.0.1",
        user_agent="PocketVault-CLI",
        is_laptop=True,
    )
    client = httpx.Client(
        base_url=base_url,
        verify=False,
        timeout=5.0,
        cookies={SESSION_COOKIE_NAME: cookie_val},
    )
    return client, csrf_token


def _fetch_remote_sessions(client: httpx.Client) -> list[dict]:
    resp = client.get("/api/admin/sessions")
    if resp.status_code != 200:
        raise RuntimeError(f"Server returned HTTP {resp.status_code}: {resp.text}")
    return [s for s in (resp.json().get("sessions") or []) if not s.get("is_current")]


def _format_snapshot_lines(
    sessions: list[dict], blocked: list[dict[str, str]], *, live_mode: bool = False, error_msg: str | None = None
) -> list[str]:
    lines: list[str] = []
    if live_mode:
        lines.append(f"=== PocketVault Live Devices Monitor (updated {datetime.now().strftime('%H:%M:%S')}, press q or Ctrl+C to exit) ===")
    lines.append(f"Connected devices: {len(sessions)}")

    if error_msg:
        lines.append(f"Status: {error_msg}")
    elif not sessions:
        lines.append("No browsers or phones are currently signed in.")
    else:
        lines.append("")
        lines.append(f"{'#':<4} {'User':<14} {'Device':<20} {'IP':<18} {'Activity':<12} {'Role'}")
        lines.append("-" * 80)
        for idx, item in enumerate(sessions, start=1):
            role = "Laptop" if item.get("is_laptop") else "Remote"
            lines.append(
                f"{idx:<4} "
                f"{str(item.get('username', '?'))[:13]:<14} "
                f"{str(item.get('device_label', 'Device'))[:19]:<20} "
                f"{str(item.get('client_ip', '?'))[:17]:<18} "
                f"{_format_idle(int(item.get('idle_seconds', 0))):<12} "
                f"{role}"
            )

    lines.append("")
    if blocked:
        lines.append(f"Blocked IPs ({len(blocked)}): " + ", ".join(b["ip"] for b in blocked))
    else:
        lines.append("Blocked IPs: none")
    lines.append("")
    lines.append("Commands: ./devices.sh kick <#|phones|all> | ./devices.sh block <#|ip> | ./devices.sh unblock <ip|all>")
    return lines


def _print_once(sessions: list[dict], blocked: list[dict[str, str]]) -> None:
    for line in _format_snapshot_lines(sessions, blocked, live_mode=False):
        print(line)


def _render_in_place(lines: list[str]) -> None:
    buf = ["\033[H"]
    for line in lines:
        buf.append(f"{line}\033[K\n")
    buf.append("\033[J")
    sys.stdout.write("".join(buf))
    sys.stdout.flush()


def _watch_loop(cfg: ServerConfig, base_url: str, block_file: Path, interval: float) -> int:
    client, csrf = _create_cli_client(cfg, base_url)
    stdin_fd = sys.stdin.fileno() if sys.stdin.isatty() else None
    old_term = termios.tcgetattr(stdin_fd) if stdin_fd is not None else None

    sys.stdout.write("\033[?1049h\033[?25l")
    sys.stdout.flush()
    try:
        if stdin_fd is not None:
            tty.setcbreak(stdin_fd)
        while True:
            error_msg = None
            sessions: list[dict] = []
            try:
                sessions = _fetch_remote_sessions(client)
            except httpx.HTTPError as exc:
                error_msg = f"Waiting for server at {base_url} ({exc})"
            except RuntimeError as exc:
                error_msg = str(exc)

            _render_in_place(_format_snapshot_lines(sessions, load_blocked_ips(block_file), live_mode=True, error_msg=error_msg))
            deadline = time.monotonic() + max(0.5, interval)
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                if stdin_fd is not None:
                    rlist, _, _ = select.select([stdin_fd], [], [], min(0.25, remaining))
                    if rlist:
                        ch = os.read(stdin_fd, 1)
                        if ch in (b"q", b"Q", b"\x03"):
                            return 0
                else:
                    time.sleep(min(0.25, remaining))
    except KeyboardInterrupt:
        return 0
    finally:
        if old_term is not None and stdin_fd is not None:
            termios.tcsetattr(stdin_fd, termios.TCSADRAIN, old_term)
        sys.stdout.write("\033[?25h\033[?1049l")
        sys.stdout.flush()
        try:
            client.post("/api/logout", headers={"X-CSRF-Token": csrf})
        except Exception:
            pass
        client.close()


def _is_valid_remote_ip(candidate: str) -> str | None:
    norm = normalize_ip(candidate)
    if not norm:
        return None
    try:
        addr = ipaddress.ip_address(norm)
    except ValueError:
        return None
    return "LOOPBACK" if addr.is_loopback else str(addr)


def _cmd_blocked(block_file: Path) -> int:
    blocked = load_blocked_ips(block_file)
    print(f"Blocked IPs: {len(blocked)}")
    if not blocked:
        print("No IPs are currently blocked.")
        return 0
    print()
    print(f"{'#':<4} {'IP':<24} {'Device':<22} {'Blocked At'}")
    print("-" * 72)
    for idx, item in enumerate(blocked, start=1):
        print(f"{idx:<4} {item['ip']:<24} {(item.get('label') or '-')[:21]:<22} {item.get('blocked_at') or '-'}")
    print()
    print("To unblock: ./devices.sh unblock <ip>   (or ./devices.sh unblock all)")
    return 0


def _cmd_unblock(block_file: Path, target: str) -> int:
    target = target.strip()
    blocked = load_blocked_ips(block_file)
    if not blocked:
        print("No IPs are currently blocked.")
        return 0
    if target.lower() == "all":
        count = len(blocked)
        write_blocked_ips(block_file, [])
        print(f"Unblocked {count} IP address(es).")
        return 0
    target_ip = blocked[int(target) - 1]["ip"] if target.isdigit() and 1 <= int(target) <= len(blocked) else normalize_ip(target)
    kept = [item for item in blocked if item["ip"] != target_ip]
    if len(kept) == len(blocked):
        print(f"Error: '{target}' is not in the blocked list.", file=sys.stderr)
        return 1
    write_blocked_ips(block_file, kept)
    print(f"Unblocked {target_ip}.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="devices.sh", description="Monitor, kick, block, or unblock devices.")
    parser.add_argument("--once", action="store_true", help="Print connected devices once and exit")
    parser.add_argument("--interval", type=float, default=2.0, help="Refresh interval in seconds")
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("list", help="Show connected devices once")
    sub.add_parser("watch", help="Live auto-updating view in place")
    kick_p = sub.add_parser("kick", help="Disconnect a device by #, ID, 'phones', or 'all'")
    kick_p.add_argument("target")
    block_p = sub.add_parser("block", help="Block an IP or device # and kick it")
    block_p.add_argument("target")
    unblock_p = sub.add_parser("unblock", help="Unblock an IP, #, or 'all'")
    unblock_p.add_argument("target")
    sub.add_parser("blocked", help="List blocked IP addresses")

    args = parser.parse_args(argv)
    cmd = args.command
    base_override = os.environ.get("SERVER_BASE_DIR")
    cfg = ServerConfig.from_env(base_dir=Path(base_override).resolve() if base_override else None)
    block_file = cfg.config_dir / BLOCKED_IPS_FILENAME

    if cmd == "blocked":
        return _cmd_blocked(block_file)
    if cmd == "unblock":
        return _cmd_unblock(block_file, args.target)

    base_url, _ = _detect_base_url(cfg.base_dir, cfg)
    if cmd == "watch" or (cmd is None and sys.stdout.isatty() and not args.once):
        try:
            return _watch_loop(cfg, base_url, block_file, args.interval)
        except AuthNotConfiguredError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

    try:
        client, csrf = _create_cli_client(cfg, base_url)
    except AuthNotConfiguredError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    try:
        sessions: list[dict] = []
        server_reachable = True
        try:
            sessions = _fetch_remote_sessions(client)
        except httpx.HTTPError as exc:
            server_reachable = False
            if cmd != "block":
                print(f"Error: Could not reach PocketVault at {base_url} ({exc}). Is it running?", file=sys.stderr)
                return 1
        except RuntimeError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        if cmd in (None, "list"):
            _print_once(sessions, load_blocked_ips(block_file))
            return 0

        if cmd == "block":
            target = args.target.strip()
            target_ip, target_label = None, ""
            if target.isdigit():
                idx = int(target)
                if not server_reachable:
                    print("Error: Server is not running; specify an IP address directly.", file=sys.stderr)
                    return 1
                if 1 <= idx <= len(sessions):
                    chosen = sessions[idx - 1]
                    target_ip = str(chosen.get("client_ip", ""))
                    target_label = str(chosen.get("device_label", ""))
                else:
                    print(f"Error: No connected device #{idx}.", file=sys.stderr)
                    return 1
            else:
                target_ip = target

            validated = _is_valid_remote_ip(target_ip)
            if validated == "LOOPBACK":
                print("Error: Refusing to block localhost (127.0.0.1 / ::1).", file=sys.stderr)
                return 1
            if validated is None:
                print(f"Error: '{target}' is not a valid IP address or connected device number.", file=sys.stderr)
                return 1

            blocked = load_blocked_ips(block_file)
            if not any(item["ip"] == validated for item in blocked):
                blocked.append({"ip": validated, "label": target_label, "blocked_at": datetime.now(timezone.utc).isoformat()})
                write_blocked_ips(block_file, blocked)

            kicked = 0
            if server_reachable:
                k_resp = client.post("/api/admin/sessions/kick", headers={"X-CSRF-Token": csrf}, json={"ip": validated})
                if k_resp.status_code == 200:
                    kicked = k_resp.json().get("kicked", 0)
            print(f"Blocked IP {validated} (kicked {kicked} active session(s)).")
            return 0

        target = args.target.strip()
        if target.lower() == "all":
            k_resp = client.post("/api/admin/sessions/kick", headers={"X-CSRF-Token": csrf}, json={"all_others": True})
            if k_resp.status_code != 200:
                print(f"Error: {k_resp.text}", file=sys.stderr)
                return 1
            print(f"Kicked {k_resp.json().get('kicked', 0)} device(s).")
            return 0

        if target.lower() in ("phones", "remote"):
            kicked = 0
            for item in sessions:
                if not item.get("is_laptop"):
                    r = client.post("/api/admin/sessions/kick", headers={"X-CSRF-Token": csrf}, json={"session_id": item["session_id"]})
                    if r.status_code == 200:
                        kicked += r.json().get("kicked", 0)
            print(f"Kicked {kicked} remote/phone device(s).")
            return 0

        chosen = None
        if target.isdigit():
            idx = int(target)
            if 1 <= idx <= len(sessions):
                chosen = sessions[idx - 1]
        else:
            for item in sessions:
                if item.get("session_id") == target or str(item.get("session_id", "")).startswith(target):
                    chosen = item
                    break

        if chosen is None:
            print(f"Error: No connected device matching '{target}'.", file=sys.stderr)
            return 1
        k_resp = client.post("/api/admin/sessions/kick", headers={"X-CSRF-Token": csrf}, json={"session_id": chosen["session_id"]})
        if k_resp.status_code != 200:
            print(f"Error: {k_resp.text}", file=sys.stderr)
            return 1
        print(f"Kicked {chosen.get('device_label')} ({chosen.get('client_ip')}).")
        return 0
    finally:
        try:
            client.post("/api/logout", headers={"X-CSRF-Token": csrf})
        except Exception:
            pass
        client.close()


if __name__ == "__main__":
    raise SystemExit(main())
