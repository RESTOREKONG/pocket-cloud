"""Build a standalone Windows PocketVault.exe bundle using PyInstaller."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    sep = ";" if sys.platform.startswith("win") else ":"
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        "--name",
        "PocketVault",
        "--add-data",
        f"{root / 'app' / 'templates'}{sep}app/templates",
        "--add-data",
        f"{root / 'app' / 'static'}{sep}app/static",
        "--add-data",
        f"{root / 'VERSION'}{sep}.",
        "--hidden-import",
        "uvicorn.logging",
        "--hidden-import",
        "uvicorn.loops.auto",
        "--hidden-import",
        "uvicorn.protocols.http.auto",
        "--hidden-import",
        "uvicorn.lifespan.on",
        str(root / "host" / "launcher.py"),
    ]
    print("Running:", " ".join(cmd))
    res = subprocess.run(cmd, cwd=str(root), check=False)
    return res.returncode


if __name__ == "__main__":
    raise SystemExit(main())
