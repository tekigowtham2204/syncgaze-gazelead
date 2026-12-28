"""AES-256-GCM secret encryption vault for API keys, webhook secrets & SMTP passwords.

Matches SyncGaze's BimaSaarthi encrypted vault design.
"""
from __future__ import annotations

import base64
import hashlib
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.conf import settings


def _derive_key() -> bytes:
    seed = getattr(
        settings,
        "GAZELEAD_ENCRYPTION_KEY",
        "syncgaze-gazelead-aes-vault-local-key-2026",
    )
    return hashlib.sha256(seed.encode("utf-8")).digest()


def encrypt_secret(plaintext: str) -> str:
    """Encrypt a plaintext string with AES-256-GCM and return base64-encoded blob."""
    if not plaintext:
        return ""
    aes = AESGCM(_derive_key())
    nonce = os.urandom(12)
    ciphertext = aes.encrypt(nonce, plaintext.encode("utf-8"), None)
    return "enc:v1:" + base64.urlsafe_b64encode(nonce + ciphertext).decode("ascii")


def decrypt_secret(token: str) -> str:
    """Decrypt an AES-256-GCM token produced by encrypt_secret."""
    if not token:
        return ""
    if not token.startswith("enc:v1:"):
        return token
    raw = base64.urlsafe_b64decode(token[len("enc:v1:") :].encode("ascii"))
    nonce, ciphertext = raw[:12], raw[12:]
    aes = AESGCM(_derive_key())
    return aes.decrypt(nonce, ciphertext, None).decode("utf-8")


def mask_secret(plaintext_or_token: str) -> str:
    """Return a non-sensitive masked display string for Admin Integrations UI."""
    if not plaintext_or_token:
        return ""
    try:
        plain = decrypt_secret(plaintext_or_token)
    except Exception:
        return "••••••••"
    if len(plain) <= 6:
        return "••••••"
    return f"{plain[:3]}••••••{plain[-3:]}"
