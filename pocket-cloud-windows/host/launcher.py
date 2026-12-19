"""Entrypoint for the PocketVault Windows Host Control Panel."""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

from host.controller import HostController, resolve_base_dir


def _ensure_stdio_streams() -> None:
    """Prevent crashes in PyInstaller --windowed / pythonw.exe where stdout/stderr are None."""
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    _ensure_stdio_streams()
    parser = argparse.ArgumentParser(description="PocketVault Windows Host Control Panel")
    parser.add_argument("--wizard", action="store_true", help="Open the first-run guided setup wizard")
    parser.add_argument("--headless", choices=["tunnel", "wifi", "local"], help="Run without GUI (CLI mode)")
    args = parser.parse_args(argv)

    base_dir = resolve_base_dir()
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
