"""QR code helpers for terminal output and Windows GUI Canvas rendering."""

from __future__ import annotations

import argparse
import io
import sys

import segno


def render_qr_terminal(url: str) -> str:
    """Render a compact UTF-8 QR code suitable for terminals."""
    qr = segno.make(url, error="m")
    buf = io.StringIO()
    qr.terminal(out=buf, border=2, compact=True)
    return buf.getvalue()


def get_qr_matrix(url: str) -> list[list[bool]]:
    """Return a 2D boolean matrix (True = dark module) for Tkinter Canvas rendering."""
    qr = segno.make(url, error="m")
    return [[bool(cell) for cell in row] for row in qr.matrix]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Print a QR code for a URL in the terminal.")
    parser.add_argument("url", help="URL to encode as a QR code")
    args = parser.parse_args(argv)

    url = args.url.strip()
    if not url:
        print("Error: empty URL", file=sys.stderr)
        return 1

    sys.stdout.write(render_qr_terminal(url))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
