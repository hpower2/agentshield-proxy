"""Pure-stdlib authenticated encryption at rest (HKDF-SHA256 + Encrypt-then-MAC stream cipher).

Zero external dependencies:
- Key derivation: RFC 5869 HKDF-SHA256 with a random 16-byte per-ciphertext nonce.
- Stream cipher: Counter-mode HMAC-SHA256 PRF keystream XORed with plaintext.
- Integrity/Authenticity: Encrypt-then-MAC HMAC-SHA256 verified in constant time
  before decryption.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct


TOKEN_PREFIX = "enc:v1:"
NONCE_LEN = 16
TAG_LEN = 32


class CryptoError(ValueError):
    """Raised when decryption or authentication fails."""


def _hkdf_extract(salt: bytes, ikm: bytes) -> bytes:
    return hmac.new(salt, ikm, hashlib.sha256).digest()


def _hkdf_expand(prk: bytes, info: bytes, length: int) -> bytes:
    out = bytearray()
    t = b""
    counter = 1
    while len(out) < length:
        t = hmac.new(prk, t + info + bytes([counter]), hashlib.sha256).digest()
        out.extend(t)
        counter += 1
    return bytes(out[:length])


def normalize_master_key(raw_key: str) -> bytes:
    """Normalize a string master key (hex, base64, or passphrase) into 32 key bytes."""
    cleaned = (raw_key or "").strip()
    if not cleaned:
        raise CryptoError("Master key is empty.")
    # If 64 hex chars (32 bytes), decode directly
    if len(cleaned) == 64:
        try:
            return bytes.fromhex(cleaned)
        except ValueError:
            pass
    # Otherwise domain-separated SHA-256 derivation to 32 bytes
    return hashlib.sha256(b"agentshield-master-key-v1:" + cleaned.encode("utf-8")).digest()


def _keystream(enc_key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        block = hmac.new(
            enc_key, nonce + struct.pack(">I", counter), hashlib.sha256
        ).digest()
        out.extend(block)
        counter += 1
    return bytes(out[:length])


def encrypt_secret(plaintext: str, master_key: str) -> str:
    """Encrypt a UTF-8 secret string and return an authenticated `enc:v1:...` token."""
    if not plaintext:
        return ""
    mk = normalize_master_key(master_key)
    nonce = secrets.token_bytes(NONCE_LEN)
    prk = _hkdf_extract(nonce, mk)
    enc_key = _hkdf_expand(prk, b"agentshield-enc-v1", 32)
    mac_key = _hkdf_expand(prk, b"agentshield-mac-v1", 32)

    pt_bytes = plaintext.encode("utf-8")
    ks = _keystream(enc_key, nonce, len(pt_bytes))
    ct_bytes = bytes(a ^ b for a, b in zip(pt_bytes, ks))

    tag = hmac.new(mac_key, b"v1" + nonce + ct_bytes, hashlib.sha256).digest()
    blob = nonce + tag + ct_bytes
    encoded = base64.urlsafe_b64encode(blob).decode("ascii")
    return TOKEN_PREFIX + encoded


def decrypt_secret(token: str, master_key: str) -> str:
    """Verify MAC and decrypt an `enc:v1:...` token back to UTF-8 plaintext."""
    if not token:
        return ""
    if not token.startswith(TOKEN_PREFIX):
        raise CryptoError("Invalid encrypted token format.")
    mk = normalize_master_key(master_key)
    try:
        blob = base64.urlsafe_b64decode(token[len(TOKEN_PREFIX) :].encode("ascii"))
    except Exception as exc:  # noqa: BLE001
        raise CryptoError("Malformed base64 ciphertext.") from exc

    if len(blob) < NONCE_LEN + TAG_LEN:
        raise CryptoError("Ciphertext too short.")

    nonce = blob[:NONCE_LEN]
    tag = blob[NONCE_LEN : NONCE_LEN + TAG_LEN]
    ct_bytes = blob[NONCE_LEN + TAG_LEN :]

    prk = _hkdf_extract(nonce, mk)
    enc_key = _hkdf_expand(prk, b"agentshield-enc-v1", 32)
    mac_key = _hkdf_expand(prk, b"agentshield-mac-v1", 32)

    expected_tag = hmac.new(mac_key, b"v1" + nonce + ct_bytes, hashlib.sha256).digest()
    if not hmac.compare_digest(expected_tag, tag):
        raise CryptoError("Authentication tag mismatch (wrong key or tampered data).")

    ks = _keystream(enc_key, nonce, len(ct_bytes))
    pt_bytes = bytes(a ^ b for a, b in zip(ct_bytes, ks))
    try:
        return pt_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CryptoError("Decrypted payload is not valid UTF-8.") from exc


def mask_api_key(raw_key: str) -> str:
    """Return a safe display mask (e.g. `sk-...9a2f`) without exposing raw key material."""
    k = (raw_key or "").strip()
    if not k:
        return ""
    if k.startswith("sk-") and len(k) >= 10:
        return f"sk-...{k[-4:]}"
    if len(k) >= 8:
        return f"{k[:3]}...{k[-4:]}"
    return "****"
