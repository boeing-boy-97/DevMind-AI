"""Encrypted secret storage with key rotation.

Secrets (provider tokens, webhook keys, per-project env values) are sealed with
AES-256-GCM under a versioned key-encryption key (KEK). Only the ciphertext, the key
id and a fingerprint are persisted — never the value, so a database dump cannot leak
credentials.

Rotation is a two-step, zero-downtime operation:
  1. add `DEVMIND_KEK_V2` and set `DEVMIND_KEK_ACTIVE=V2` (new writes use V2; V1 still opens)
  2. run the rotation endpoint/script — every row is resealed under V2, V1 can then be dropped

If no KEK is configured the vault **refuses to operate** (`VaultUnavailable`) instead of
silently writing plaintext.
"""
from __future__ import annotations

import base64
import hashlib
import os
import re
from dataclasses import dataclass
from typing import Mapping, Optional

KEY_ENV_PREFIX = "DEVMIND_KEK_"
ACTIVE_ENV = "DEVMIND_KEK_ACTIVE"
_KEY_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")


class VaultError(Exception):
    """Base error for vault operations."""


class VaultUnavailable(VaultError):
    """No usable key material — callers must fail closed (503)."""


class DecryptionError(VaultError):
    """Ciphertext is corrupt, tampered with, or sealed under an unknown key."""


@dataclass(frozen=True)
class SealedSecret:
    key_id: str
    token: str
    fingerprint: str

    def as_dict(self) -> dict:
        return {"key_id": self.key_id, "fingerprint": self.fingerprint}


def generate_key() -> str:
    """A fresh base64 32-byte key — for provisioning and rotation scripts."""
    return base64.b64encode(os.urandom(32)).decode()


def _parse_key(raw: str, key_id: str) -> bytes:
    try:
        key = base64.b64decode(raw, validate=True)
    except Exception as exc:  # noqa: BLE001
        raise VaultUnavailable(f"{KEY_ENV_PREFIX}{key_id} is not valid base64") from exc
    if len(key) != 32:
        raise VaultUnavailable(f"{KEY_ENV_PREFIX}{key_id} must decode to 32 bytes (got {len(key)})")
    return key


class SecretVault:
    def __init__(self, keys: Mapping[str, bytes], active: str) -> None:
        if not keys:
            raise VaultUnavailable("no key-encryption keys configured")
        if active not in keys:
            raise VaultUnavailable(f"active key {active!r} is not among the configured keys")
        self._keys = dict(keys)
        self.active = active

    # -- construction ------------------------------------------------------
    @classmethod
    def from_env(cls, env: Optional[Mapping[str, str]] = None) -> "SecretVault":
        env = os.environ if env is None else env
        keys: dict[str, bytes] = {}
        for name, value in env.items():
            if not name.startswith(KEY_ENV_PREFIX) or name == ACTIVE_ENV or not value:
                continue
            key_id = name[len(KEY_ENV_PREFIX):]
            if not _KEY_ID_RE.match(key_id):
                raise VaultUnavailable(f"invalid key id {key_id!r}")
            keys[key_id] = _parse_key(value, key_id)
        if not keys:
            raise VaultUnavailable("set DEVMIND_KEK_<id> to enable the secret vault")
        active = env.get(ACTIVE_ENV) or sorted(keys)[-1]
        return cls(keys, active)

    @classmethod
    def single(cls, key_id: str = "dev") -> "SecretVault":
        """Ephemeral vault with a throwaway key — tests and local demos only."""
        return cls({key_id: _parse_key(generate_key(), key_id)}, key_id)

    # -- operations --------------------------------------------------------
    @property
    def key_ids(self) -> list[str]:
        return sorted(self._keys)

    def _aead(self, key_id: str):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        try:
            key = self._keys[key_id]
        except KeyError as exc:
            raise DecryptionError(f"unknown key id {key_id!r}") from exc
        return AESGCM(key)

    @staticmethod
    def _ad(name: str) -> bytes:
        return f"devmind-secret:{name}".encode()

    @staticmethod
    def fingerprint(name: str, value: str) -> str:
        digest = hashlib.sha256(f"{name}\x00{value}".encode()).hexdigest()
        return f"fp_{digest[:16]}"

    def seal(self, name: str, value: str, *, key_id: Optional[str] = None) -> SealedSecret:
        if not isinstance(value, str) or not value:
            raise VaultError("secret value must be a non-empty string")
        key_id = key_id or self.active
        nonce = os.urandom(12)
        ciphertext = self._aead(key_id).encrypt(nonce, value.encode(), self._ad(name))
        token = base64.b64encode(b"\x01" + nonce + ciphertext).decode()
        return SealedSecret(key_id=key_id, token=token,
                            fingerprint=self.fingerprint(name, value))

    def open(self, name: str, key_id: str, token: str) -> str:
        from cryptography.exceptions import InvalidTag
        try:
            blob = base64.b64decode(token, validate=True)
        except Exception as exc:  # noqa: BLE001
            raise DecryptionError("ciphertext is not valid base64") from exc
        if len(blob) < 1 + 12 + 16 or blob[0] != 1:
            raise DecryptionError("unsupported ciphertext envelope")
        nonce, ciphertext = blob[1:13], blob[13:]
        try:
            return self._aead(key_id).decrypt(nonce, ciphertext, self._ad(name)).decode()
        except (InvalidTag, UnicodeDecodeError) as exc:
            raise DecryptionError("secret failed integrity check") from exc

    def reseal(self, name: str, key_id: str, token: str) -> SealedSecret:
        """Decrypt under the old key and seal under the active key."""
        if key_id == self.active:
            # Already current: re-encrypt anyway so the nonce is fresh, but avoid a
            # needless decrypt failure path for data we cannot read.
            return self.seal(name, self.open(name, key_id, token))
        return self.seal(name, self.open(name, key_id, token))

    def info(self) -> dict:
        """Key material summary. `rotation_pending` is decided by the caller, from
        stored rows: a previous key is harmless once every row is resealed."""
        return {"active_key": self.active, "key_ids": self.key_ids,
                "previous_keys": [k for k in self.key_ids if k != self.active]}


def load_vault() -> SecretVault:
    """Vault for the running process; raises VaultUnavailable when unconfigured."""
    return SecretVault.from_env()
