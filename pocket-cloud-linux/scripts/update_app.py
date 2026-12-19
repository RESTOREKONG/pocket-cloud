"""Safe updater for PocketVault Linux preserving config/, storage/, logs/, bin/, and .venv/."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

PRESERVED_DIRS = frozenset({"config", "storage", "logs", "run", "bin", ".venv"})


def apply_update_from_dir(source_dir: Path, target_dir: Path) -> list[str]:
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
    print("PocketVault Linux Safe Updater")
    print("Preserving user folders:", ", ".join(sorted(PRESERVED_DIRS)))

    if (root / ".git").is_dir() and shutil.which("git"):
        print("Pulling latest updates from git...")
        res = subprocess.run(["git", "pull", "--ff-only"], cwd=str(root), check=False)
        if res.returncode != 0:
            print("Git pull failed.", file=sys.stderr)
            return res.returncode
        pip_bin = root / ".venv" / "bin" / "pip"
        if pip_bin.is_file():
            subprocess.run([str(pip_bin), "install", "-r", str(root / "requirements.txt")], check=False)
        print("Update complete!")
        return 0

    print("This folder is not a git clone.")
    print("To update from a downloaded GitHub Release archive:")
    print("  1. Extract the new .tar.gz archive.")
    print("  2. Copy everything EXCEPT config/, storage/, logs/, bin/, and .venv/ into this folder.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
