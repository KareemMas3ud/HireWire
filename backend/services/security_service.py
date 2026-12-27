"""
Security & BYOK Encryption Utilities for HireWire.
Handles Fernet symmetric encryption for per-user Gemini API keys at rest,
safe key masking, and high-entropy per-user Chrome Extension API tokens.
"""

import base64
from functools import lru_cache
import hashlib
import secrets
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken


@lru_cache(maxsize=4)
def _derive_fernet(secret_key: str) -> Fernet:
    """Derive and cache a deterministic 32-byte URL-safe Fernet key from Flask's SECRET_KEY."""
    seed = (secret_key or "hirewire-dev-fallback-key").encode("utf-8")
    digest = hashlib.sha256(seed).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_api_key(plain_key: str, secret_key: str) -> str:
    """Encrypt a user-supplied Gemini API key for storage in SQLite."""
    clean = (plain_key or "").strip()
    if not clean:
        return ""
    fernet = _derive_fernet(secret_key)
    return fernet.encrypt(clean.encode("utf-8")).decode("ascii")


def decrypt_api_key(encrypted_token: Optional[str], secret_key: str) -> str:
    """Decrypt a stored Gemini API key; returns empty string if missing or invalid."""
    if not encrypted_token:
        return ""
    try:
        fernet = _derive_fernet(secret_key)
        return fernet.decrypt(encrypted_token.encode("ascii")).decode("utf-8").strip()
    except (InvalidToken, ValueError, TypeError):
        return ""


def mask_api_key(plain_key: Optional[str]) -> Optional[str]:
    """Return a safe masked suffix (e.g. '••••abcd') so raw keys are never exposed."""
    clean = (plain_key or "").strip()
    if not clean:
        return None
    suffix = clean[-4:] if len(clean) >= 4 else clean
    return f"••••{suffix}"


def mask_token(token: Optional[str]) -> Optional[str]:
    """Return a safe masked preview of an extension API token."""
    clean = (token or "").strip()
    if not clean:
        return None
    if len(clean) <= 8:
        return "••••" + clean[-4:]
    return f"{clean[:4]}••••{clean[-4:]}"


def generate_api_token() -> str:
    """Generate a high-entropy per-user API token for the Chrome Extension."""
    return f"hw_{secrets.token_urlsafe(28)}"
