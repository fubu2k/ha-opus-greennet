"""A key pair, so that a gateway backup needs no password when it is made.

The password is set once. From then on Home Assistant keeps two things, and
neither opens a backup on its own:

* the public key, which can only encrypt, and
* the private key, locked with the password (scrypt and AES-256-GCM).

Every backup file carries both as well. So a file and the password are enough
to open it, also on a fresh installation. The password itself is never stored.

A backup is encrypted with HPKE (RFC 9180: X25519, HKDF-SHA256, AES-256-GCM).

File: magic, public key, locked private key (salt, nonce, ciphertext with tag),
then what HPKE returns. The locked private key is authenticated on its own and
is not part of what HPKE authenticates: a new password replaces only this part
and leaves the backup itself untouched.
"""

from __future__ import annotations

import json
import logging
import secrets
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hpke
from cryptography.hazmat.primitives.asymmetric.x25519 import (
    X25519PrivateKey,
    X25519PublicKey,
)
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from ..const import DOMAIN

_LOGGER = logging.getLogger(__name__)

MAGIC = b"OGWB-KEYPAIR-1\n"
KEY_BYTES = 32
SALT_BYTES = 16
NONCE_BYTES = 12
TAG_BYTES = 16
LOCKED_BYTES = SALT_BYTES + NONCE_BYTES + KEY_BYTES + TAG_BYTES
HEADER_BYTES = len(MAGIC) + KEY_BYTES + LOCKED_BYTES
# HPKE puts its own public key (32 bytes) in front of the ciphertext.
MIN_BYTES = HEADER_BYTES + KEY_BYTES + TAG_BYTES
MIN_PASSWORD_LENGTH = 12

_SUITE = hpke.Suite(hpke.KEM.X25519, hpke.KDF.HKDF_SHA256, hpke.AEAD.AES_256_GCM)


class WrongPasswordError(Exception):
    """The password does not open the private key, or the key was changed."""


class PasswordTooShortError(Exception):
    """The password is shorter than ``MIN_PASSWORD_LENGTH``."""


@dataclass(frozen=True)
class BackupKey:
    """The public key and the private key locked with the password."""

    public: bytes
    locked: bytes

    def __post_init__(self) -> None:
        """Refuse anything that is not a key."""
        if len(self.public) != KEY_BYTES or len(self.locked) != LOCKED_BYTES:
            raise ValueError("not a backup key")

    def __repr__(self) -> str:
        """Leave the locked key out of logs: it can be attacked by guessing."""
        return f"BackupKey({self.public.hex()[:8]})"


def password_key(password: str, salt: bytes) -> bytes:
    """Return the key that a password gives: scrypt with 64 MiB (N=2^16, r=8, p=2)."""
    return Scrypt(salt=salt, length=KEY_BYTES, n=2**16, r=8, p=2).derive(
        password.encode()
    )


def check_password(password: str) -> None:
    """Refuse a password that is too short to protect a file."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise PasswordTooShortError


def _bound(public: bytes) -> bytes:
    """Return what ties a locked key and a backup to this key pair."""
    return MAGIC + public


def _lock(private: X25519PrivateKey, password: str) -> BackupKey:
    check_password(password)
    public = private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    # A fresh salt per lock, so the nonce never meets the same key twice.
    salt = secrets.token_bytes(SALT_BYTES)
    nonce = secrets.token_bytes(NONCE_BYTES)
    raw = private.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())
    sealed = AESGCM(password_key(password, salt)).encrypt(nonce, raw, _bound(public))
    return BackupKey(public, salt + nonce + sealed)


def create_key(password: str) -> BackupKey:
    """Make a new key pair and lock its private key with ``password``."""
    return _lock(X25519PrivateKey.generate(), password)


def _unlock(key: BackupKey, password: str) -> X25519PrivateKey:
    salt = key.locked[:SALT_BYTES]
    nonce = key.locked[SALT_BYTES : SALT_BYTES + NONCE_BYTES]
    sealed = key.locked[SALT_BYTES + NONCE_BYTES :]
    try:
        raw = AESGCM(password_key(password, salt)).decrypt(
            nonce, sealed, _bound(key.public)
        )
    except InvalidTag as err:
        raise WrongPasswordError from err
    private = X25519PrivateKey.from_private_bytes(raw)
    public = private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    if public != key.public:
        # Only someone who knows the password can build this.
        raise WrongPasswordError
    return private


def check_key(key: BackupKey, password: str) -> None:
    """Raise ``WrongPasswordError`` unless ``password`` opens the key."""
    _unlock(key, password)


def relock(key: BackupKey, current: str, new: str) -> BackupKey:
    """Return the same key pair locked with another password."""
    check_password(new)
    return _lock(_unlock(key, current), new)


def seal(data: bytes, key: BackupKey) -> bytes:
    """Encrypt for the key pair; this needs no password."""
    public = X25519PublicKey.from_public_bytes(key.public)
    sealed = _SUITE.encrypt(data, public, info=_bound(key.public))
    return MAGIC + key.public + key.locked + sealed


def is_sealed(data: bytes) -> bool:
    """Return whether this is a backup encrypted for a key pair."""
    return data.startswith(MAGIC) and len(data) >= MIN_BYTES


def key_of(data: bytes) -> BackupKey:
    """Return the key that a sealed backup carries."""
    start = len(MAGIC)
    return BackupKey(
        data[start : start + KEY_BYTES], data[start + KEY_BYTES : HEADER_BYTES]
    )


def with_key(data: bytes, key: BackupKey) -> bytes:
    """Return a sealed backup with its private key locked anew.

    Only for the same key pair: with another one the backup could not be opened.
    """
    if key.public != key_of(data).public:
        raise ValueError("another key pair")
    return MAGIC + key.public + key.locked + data[HEADER_BYTES:]


def unseal(data: bytes, password: str) -> bytes:
    """Decrypt a sealed backup; a wrong password and a changed file look alike."""
    key = key_of(data)
    private = _unlock(key, password)
    try:
        return _SUITE.decrypt(data[HEADER_BYTES:], private, info=_bound(key.public))
    except (InvalidTag, ValueError) as err:
        raise WrongPasswordError from err


class KeyNotStoredError(Exception):
    """The key did not reach the disk; the one before is still in use."""


class KeyStore:
    """Keeps the key in Home Assistant's own storage, readable by its user only."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Prepare the file; it is read when it is needed first."""
        self._hass = hass
        self._store: Store[dict[str, Any]] = Store(
            hass, 1, f"{DOMAIN}.backup_key", private=True
        )
        self._loaded = False
        self._key: BackupKey | None = None
        self.created_at: str | None = None

    async def async_get(self) -> BackupKey | None:
        """Return the key, or nothing if no password was set here yet."""
        if not self._loaded:
            try:
                data = await self._store.async_load() or {}
            except HomeAssistantError as err:
                # Every backup carries its key, so none is lost with this file.
                _LOGGER.warning("The key for gateway backups cannot be read: %s", err)
                data = {}
            if not self._loaded:
                self._loaded = True
                try:
                    self._key = BackupKey(
                        bytes.fromhex(data["public"]), bytes.fromhex(data["locked"])
                    )
                    self.created_at = str(data.get("created_at"))
                except KeyError, TypeError, ValueError:
                    if data:
                        _LOGGER.warning("The key for gateway backups is damaged")
        return self._key

    async def async_set(self, key: BackupKey) -> None:
        """Store a key in place of the one before, and make sure it arrived.

        Home Assistant only logs a failed write. A key that exists in memory
        alone would be gone after a restart, with the backups made for it.
        """
        created_at = dt_util.utcnow().isoformat(timespec="seconds")
        data = {
            "public": key.public.hex(),
            "locked": key.locked.hex(),
            "created_at": created_at,
        }
        await self._store.async_save(data)

        def on_disk() -> bool:
            try:
                stored = json.loads(Path(self._store.path).read_bytes())
            except OSError, ValueError:
                return False
            return isinstance(stored, dict) and stored.get("data") == data

        if not await self._hass.async_add_executor_job(on_disk):
            raise KeyNotStoredError
        self._loaded, self._key, self.created_at = True, key, created_at
