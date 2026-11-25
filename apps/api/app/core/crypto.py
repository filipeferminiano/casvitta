"""Field encryption for personal data at rest, and blind indexes to find it without decrypting.

`FieldCipher` encrypts one value with AES-256-GCM (random 96-bit nonce, the key id bound as
associated data). `blind_index` is an HMAC-SHA256 of the normalised value with a separate key, so
equal values can be matched (dedup, suppression, sign-up handoff) while the column holds nothing
readable.

Keys are 32 random bytes in base64 (Secret Manager in production). Development and tests use keys
derived from a fixed label; production refuses to start without real ones (Settings).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
from dataclasses import dataclass
from functools import lru_cache

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.settings import Settings, get_settings

KEY_ID = "k1"  # bump when the data key rotates; old rows keep their key_id
_NONCE_BYTES = 12


class CipherError(Exception):
    pass


def _key(secret: str | None, label: str) -> bytes:
    if secret:
        raw = base64.b64decode(secret)
        if len(raw) != 32:
            raise CipherError(f"{label} must be 32 bytes in base64")
        return raw
    return hashlib.sha256(f"casvitta-dev-only:{label}".encode()).digest()


@dataclass(frozen=True, slots=True)
class FieldCipher:
    data_key: bytes
    index_key: bytes
    key_id: str = KEY_ID

    @classmethod
    def from_settings(cls, settings: Settings) -> FieldCipher:
        data = settings.prospect_data_key.get_secret_value() if settings.prospect_data_key else None
        index = (
            settings.prospect_index_key.get_secret_value() if settings.prospect_index_key else None
        )
        return cls(_key(data, "prospect_data_key"), _key(index, "prospect_index_key"))

    def encrypt(self, value: str) -> bytes:
        nonce = os.urandom(_NONCE_BYTES)
        sealed = AESGCM(self.data_key).encrypt(nonce, value.encode(), self.key_id.encode())
        return nonce + sealed

    def decrypt(self, blob: bytes, key_id: str = KEY_ID) -> str:
        if key_id != self.key_id:
            raise CipherError(f"unknown key id {key_id}")
        nonce, sealed = blob[:_NONCE_BYTES], blob[_NONCE_BYTES:]
        try:
            return AESGCM(self.data_key).decrypt(nonce, sealed, key_id.encode()).decode()
        except Exception as exc:  # InvalidTag: wrong key or tampered value
            raise CipherError("value cannot be decrypted") from exc

    def blind_index(self, kind: str, normalised: str) -> str:
        """HMAC of "kind:value" (e.g. "email:ana@x.com"), hex. Same input, same index."""
        message = f"{kind}:{normalised}".encode()
        return hmac.new(self.index_key, message, hashlib.sha256).hexdigest()


@lru_cache
def get_cipher() -> FieldCipher:
    return FieldCipher.from_settings(get_settings())
