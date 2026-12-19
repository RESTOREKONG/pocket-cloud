"""Structured JSON-lines audit logger for security and file operations."""

from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _sanitize_log_value(value: Any) -> Any:
    """Strip CR/LF and control characters to prevent log forging/injection."""
    if isinstance(value, str):
        return "".join(ch if ord(ch) >= 32 and ch != "\x7f" else " " for ch in value)[:512]
    return value


class AuditLogger:
    """Thread-safe append-only JSON-lines audit writer."""

    def __init__(self, log_file: Path) -> None:
        self._log_file = log_file
        self._lock = threading.Lock()
        self._log_file.parent.mkdir(parents=True, exist_ok=True)

    def log(
        self,
        event: str,
        *,
        client_ip: str = "unknown",
        username: str | None = None,
        path: str | None = None,
        status: str = "ok",
        detail: str | None = None,
        size_bytes: int | None = None,
    ) -> None:
        """Append a single structured audit entry with restrictive file mode."""
        record: dict[str, Any] = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "event": _sanitize_log_value(event),
            "ip": _sanitize_log_value(client_ip),
            "status": _sanitize_log_value(status),
        }
        if username is not None:
            record["user"] = _sanitize_log_value(username)
        if path is not None:
            record["path"] = _sanitize_log_value(path)
        if size_bytes is not None:
            record["bytes"] = int(size_bytes)
        if detail is not None:
            record["detail"] = _sanitize_log_value(detail)

        line = json.dumps(record, ensure_ascii=True) + "\n"
        with self._lock:
            fd = os.open(self._log_file, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            try:
                os.write(fd, line.encode("utf-8"))
            finally:
                os.close(fd)
