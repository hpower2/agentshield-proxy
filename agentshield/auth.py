"""Multi-tenant authentication: PBKDF2-SHA256 passwords & SQLite session cookies."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from http.cookies import SimpleCookie
from typing import Optional, Tuple


PBKDF2_ITERATIONS = 200_000
SESSION_COOKIE_NAME = "agentshield_session"
SESSION_TTL_SEC = 60 * 60 * 24 * 30  # 30 days
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def is_valid_email(email: str) -> bool:
    return bool(_EMAIL_RE.match(normalize_email(email)))


def hash_password(password: str) -> str:
    """Hash password with salted PBKDF2-HMAC-SHA256 (200,000 iterations)."""
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        PBKDF2_ITERATIONS,
    )
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify password against stored PBKDF2-HMAC-SHA256 hash in constant time."""
    if not password or not stored_hash:
        return False
    parts = stored_hash.split("$")
    if len(parts) != 4 or parts[0] != "pbkdf2_sha256":
        return False
    try:
        iterations = int(parts[1])
        salt = bytes.fromhex(parts[2])
        expected = bytes.fromhex(parts[3])
    except ValueError:
        return False
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(dk, expected)


def generate_session_token() -> Tuple[str, str]:
    """Generate a cryptographically random session token and its SHA-256 hash."""
    raw = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return raw, token_hash


def hash_session_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def extract_session_token(cookie_header: str) -> Optional[str]:
    """Parse the `agentshield_session` cookie value from an HTTP Cookie header."""
    if not cookie_header:
        return None
    jar = SimpleCookie()
    try:
        jar.load(cookie_header)
    except Exception:  # noqa: BLE001
        return None
    morsel = jar.get(SESSION_COOKIE_NAME)
    if not morsel or not morsel.value:
        return None
    return morsel.value.strip()


def build_session_cookie(raw_token: str, secure: bool = False, max_age: int = SESSION_TTL_SEC) -> str:
    """Build a Set-Cookie header value with HttpOnly; SameSite=Lax; Path=/."""
    parts = [
        f"{SESSION_COOKIE_NAME}={raw_token}",
        "HttpOnly",
        "SameSite=Lax",
        "Path=/",
        f"Max-Age={max_age}",
    ]
    if secure:
        parts.append("Secure")
    return "; ".join(parts)


def build_clear_session_cookie(secure: bool = False) -> str:
    """Build a Set-Cookie header value that immediately clears the session cookie."""
    return build_session_cookie("", secure=secure, max_age=0)
