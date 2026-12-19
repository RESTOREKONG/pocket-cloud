"""Safe updater for PocketVault Windows that preserves config/, storage/, logs/, and bin/."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

PRESERVED_DIRS = frozenset({"config", "storage", "logs", "run", "bin", ".venv"})


def apply_update_from_dir(source_dir: Path, target_dir: Path) -> list[str]:
    """Copy updated application files from source_dir into target_dir without touching user data."""
    updated: list[str] = []
    for item in source_dir.iterdir():
        if item.name in PRESERVED_DIRS or item.name == ".git":
            continue
        dest = target_dir / item.name
        if item.is_dir():
            if dest.exists():
                shutil.rmtree(dest)
            shutil.copytree(item, dest)
        else:
            shutil.copy2(item, dest)
        updated.append(item.name)
    return updated


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    print("PocketVault Safe Updater")
    print("Preserving user folders:", ", ".join(sorted(PRESERVED_DIRS)))

    if (root / ".git").is_dir() and shutil.which("git"):
        print("Detected git repository. Pulling latest updates...")
        res = subprocess.run(["git", "pull", "--ff-only"], cwd=str(root), check=False)
        if res.returncode != 0:
            print("Git pull failed. Resolve local changes or download the latest release ZIP.", file=sys.stderr)
            return res.returncode
        pip_exe = root / ".venv" / ("Scripts" if sys.platform.startswith("win") else "bin") / "pip"
        if pip_exe.is_file():
            subprocess.run([str(pip_exe), "install", "-r", str(root / "requirements.txt")], check=False)
        print("Update complete!")
        return 0

    print("This folder is not a git clone.")
    print("To update from a downloaded GitHub Release ZIP:")
    print("  1. Extract the new ZIP anywhere.")
    print("  2. Copy everything EXCEPT config/, storage/, logs/, bin/, and .venv/ into this folder.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
