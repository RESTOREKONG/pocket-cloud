"""Entrypoint for the PocketVault Linux Desktop UI Edition."""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

from host.controller import HostController


def _ensure_stdio_streams() -> None:
    """Ensure stdout/stderr exist even when launched without an attached terminal."""
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    _ensure_stdio_streams()
    parser = argparse.ArgumentParser(description="PocketVault Linux Desktop Control Panel")
    parser.add_argument("--wizard", action="store_true", help="Open guided setup wizard")
    parser.add_argument("--headless", choices=["tunnel", "wifi", "local"], help="Run without GUI")
    args = parser.parse_args(argv)

    base_dir = Path(__file__).resolve().parent.parent
    if str(base_dir) not in sys.path:
        sys.path.insert(0, str(base_dir))

    controller = HostController(base_dir=base_dir)

    if args.headless:
        snap = controller.start(args.headless)
        print(f"PocketVault running ({snap['mode']}): {snap['public_url'] or snap['local_url']}")
        try:
            while controller.is_running():
                time.sleep(1.0)
        except KeyboardInterrupt:
            pass
        finally:
            controller.stop()
        return 0

    from host.gui import PocketVaultHostApp

    app = PocketVaultHostApp(controller, force_wizard=args.wizard)
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
