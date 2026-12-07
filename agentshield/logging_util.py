"""Verbose, unbuffered, timestamped logging utility."""

from __future__ import annotations

import datetime
import sys
import threading

_LOG_LOCK = threading.Lock()


def log(level: str, message: str, **fields: object) -> None:
    """Emit an unbuffered timestamped log line with flush=True."""
    ts = datetime.datetime.now().strftime("%H:%M:%S")
    suffix = ""
    if fields:
        parts = [f"{k}={v}" for k, v in fields.items()]
        suffix = " | " + " ".join(parts)
    line = f"[{ts}] [{level.upper():<5}] {message}{suffix}"
    with _LOG_LOCK:
        print(line, file=sys.stdout, flush=True)


def info(message: str, **fields: object) -> None:
    log("INFO", message, **fields)


def warn(message: str, **fields: object) -> None:
    log("WARN", message, **fields)


def error(message: str, **fields: object) -> None:
    log("ERROR", message, **fields)
