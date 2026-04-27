"""
Fernet-based encryption for sensitive columns (Zoom OAuth tokens).

How it works
------------
- Values stored in the DB are prefixed with ``enc:`` followed by a
  Fernet-encrypted, base64-encoded ciphertext.
- Plain-text legacy values (no prefix) are returned as-is and will be
  encrypted the next time they are written (e.g. after a token refresh).
- The encryption key is derived from Flask's SECRET_KEY via SHA-256 so
  no extra config variable is needed in development.  In production,
  set ``FERNET_KEY`` to an independent 32-byte URL-safe base64 secret
  (generate with: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")
"""

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken
from flask import current_app

_PREFIX = "enc:"


def _fernet() -> Fernet:
    """Return a Fernet instance keyed from config."""
    raw = current_app.config.get("FERNET_KEY")
    if raw:
        key = raw.encode() if isinstance(raw, str) else raw
    else:
        # Derive a 32-byte key from SECRET_KEY (dev convenience)
        secret = current_app.config["SECRET_KEY"]
        key = base64.urlsafe_b64encode(
            hashlib.sha256(secret.encode()).digest()
        )
    return Fernet(key)


def encrypt(plaintext: str | None) -> str | None:
    """Return an encrypted, prefixed ciphertext, or None if input is falsy."""
    if not plaintext:
        return plaintext
    if plaintext.startswith(_PREFIX):
        return plaintext  # already encrypted
    token = _fernet().encrypt(plaintext.encode()).decode()
    return _PREFIX + token


def decrypt(ciphertext: str | None) -> str | None:
    """
    Return the decrypted plaintext, or the original value if it is a
    legacy plain-text entry (no prefix).  Returns None if input is falsy.
    """
    if not ciphertext:
        return ciphertext
    if not ciphertext.startswith(_PREFIX):
        return ciphertext  # legacy plain-text — will be re-encrypted on next write
    try:
        return _fernet().decrypt(ciphertext[len(_PREFIX):].encode()).decode()
    except InvalidToken:
        # Key mismatch or corruption — surface None rather than garbage
        return None
