"""Keys, so that a gateway backup needs no password when it is made.

The password is set once. From then on Home Assistant keeps three things, and
none of them opens a backup:

* the public key, which can only encrypt,
* the private key for reading, locked with the password (scrypt, AES-256-GCM),
* a key for signing, so that a backup shows that this Home Assistant made it.

Every backup file carries the two public keys and the locked private key. So a
file and the password are enough to open it and to tell that it is genuine,
also on a fresh installation. The password itself is never stored, and the key
for signing is in no backup file.

A backup is encrypted with HPKE (RFC 9180: X25519, HKDF-SHA256, AES-256-GCM)
and signed with Ed25519.

Why a signature: the public key is enough to encrypt, and it is in every file.
Without a signature anyone who has one file could make a backup that opens with
the owner's password. The lock of the private key names the signer and is
authenticated with the password. So only who knows the password decides whose
signature counts, and a backup signed by anyone else does not open.

File: magic, public key, signer, locked private key (salt, nonce, ciphertext
with tag), signature, then what HPKE returns. The signature covers everything
but the locked private key. That part is authenticated on its own: a new
password replaces only it and leaves the backup and its signature untouched.
"""

from __future__ import annotations

import hashlib
import json
import logging
import secrets
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives import hpke
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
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
from homeassistant.util import dt as dt_util

from ..const import DOMAIN
from ..stores import Store

_LOGGER = logging.getLogger(__name__)

MAGIC = b"OGWB-KEYPAIR-1\n"
KEY_BYTES = 32
SALT_BYTES = 16
NONCE_BYTES = 12
TAG_BYTES = 16
SIGNATURE_BYTES = 64
LOCKED_BYTES = SALT_BYTES + NONCE_BYTES + KEY_BYTES + TAG_BYTES
KEYS_BYTES = len(MAGIC) + 2 * KEY_BYTES
HEADER_BYTES = KEYS_BYTES + LOCKED_BYTES + SIGNATURE_BYTES
# HPKE puts its own public key (32 bytes) in front of the ciphertext.
MIN_BYTES = HEADER_BYTES + KEY_BYTES + TAG_BYTES
MIN_PASSWORD_LENGTH = 12

_SUITE = hpke.Suite(hpke.KEM.X25519, hpke.KDF.HKDF_SHA256, hpke.AEAD.AES_256_GCM)


class WrongPasswordError(Exception):
    """The password does not open this backup, or the backup is not genuine."""


class PasswordTooShortError(Exception):
    """The password is shorter than ``MIN_PASSWORD_LENGTH``."""


@dataclass(frozen=True)
class BackupKey:
    """What every backup carries: both public keys and the locked private key."""

    public: bytes
    signer: bytes
    locked: bytes

    def __post_init__(self) -> None:
        """Refuse anything that is not a key."""
        if (
            len(self.public) != KEY_BYTES
            or len(self.signer) != KEY_BYTES
            or len(self.locked) != LOCKED_BYTES
        ):
            raise ValueError("not a backup key")

    def __repr__(self) -> str:
        """Leave the locked key out of logs: it can be attacked by guessing."""
        return f"BackupKey({self.public.hex()[:8]})"

    @property
    def bound(self) -> bytes:
        """Return what ties the lock, the backup and the signature together."""
        return MAGIC + self.public + self.signer


@dataclass(frozen=True)
class SealingKey:
    """What Home Assistant keeps to make backups: no password is needed."""

    key: BackupKey
    signing: bytes

    def __post_init__(self) -> None:
        """Refuse a signing key that does not belong to the backup key."""
        if len(self.signing) != KEY_BYTES or _raw(self._private) != self.key.signer:
            raise ValueError("not a signing key")

    def __repr__(self) -> str:
        """Keep the signing key out of logs."""
        return f"SealingKey({self.key.public.hex()[:8]})"

    @property
    def _private(self) -> Ed25519PrivateKey:
        return Ed25519PrivateKey.from_private_bytes(self.signing)

    def sign(self, body: bytes) -> bytes:
        """Sign an encrypted backup as made for and by these keys."""
        return self._private.sign(self.key.bound + body)


def _raw(private: X25519PrivateKey | Ed25519PrivateKey) -> bytes:
    """Return the public key that belongs to a private one."""
    return private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)


def password_key(password: str, salt: bytes) -> bytes:
    """Return the key that a password gives: scrypt with 64 MiB (N=2^16, r=8, p=2)."""
    return Scrypt(salt=salt, length=KEY_BYTES, n=2**16, r=8, p=2).derive(
        password.encode()
    )


def check_password(password: str) -> None:
    """Refuse a password that is too short to protect a file."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise PasswordTooShortError


def _lock(private: X25519PrivateKey, signer: bytes, password: str) -> BackupKey:
    """Lock the private key and confirm the signer, both with the password."""
    check_password(password)
    public = _raw(private)
    # A fresh salt per lock, so the nonce never meets the same key twice.
    salt = secrets.token_bytes(SALT_BYTES)
    nonce = secrets.token_bytes(NONCE_BYTES)
    raw = private.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())
    sealed = AESGCM(password_key(password, salt)).encrypt(
        nonce, raw, MAGIC + public + signer
    )
    return BackupKey(public, signer, salt + nonce + sealed)


def create_key(password: str) -> SealingKey:
    """Make new keys; the private key for reading is locked with ``password``."""
    signing = Ed25519PrivateKey.generate()
    key = _lock(X25519PrivateKey.generate(), _raw(signing), password)
    return SealingKey(
        key, signing.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())
    )


def _unlock(key: BackupKey, password: str) -> X25519PrivateKey:
    """Open the private key; this also proves who may sign for it.

    The signer is authenticated with the password. Without the password nobody
    can name another signer, so a backup signed by anyone else does not open.
    """
    salt = key.locked[:SALT_BYTES]
    nonce = key.locked[SALT_BYTES : SALT_BYTES + NONCE_BYTES]
    sealed = key.locked[SALT_BYTES + NONCE_BYTES :]
    try:
        raw = AESGCM(password_key(password, salt)).decrypt(nonce, sealed, key.bound)
    except InvalidTag as err:
        raise WrongPasswordError from err
    private = X25519PrivateKey.from_private_bytes(raw)
    if _raw(private) != key.public:
        # Only someone who knows the password can build this.
        raise WrongPasswordError
    return private


def check_key(key: BackupKey, password: str) -> None:
    """Raise ``WrongPasswordError`` unless ``password`` opens the key."""
    _unlock(key, password)


def relock(key: BackupKey, current: str, new: str) -> BackupKey:
    """Return the same keys locked with another password; signatures stay valid."""
    check_password(new)
    return _lock(_unlock(key, current), key.signer, new)


def seal(data: bytes, sealing: SealingKey) -> bytes:
    """Encrypt for the key pair and sign; this needs no password."""
    key = sealing.key
    public = X25519PublicKey.from_public_bytes(key.public)
    body = _SUITE.encrypt(data, public, info=key.bound)
    return key.bound + key.locked + sealing.sign(body) + body


def is_sealed(data: bytes) -> bool:
    """Return whether this is a backup encrypted for a key pair."""
    return data.startswith(MAGIC) and len(data) >= MIN_BYTES


def is_intact(data: bytes) -> bool:
    """Return whether the signature in a sealed backup fits its content.

    This needs no password, so it says less than opening the backup: the locked
    private key is not covered, and whether the signer is the right one is only
    known with the password.
    """
    key = key_of(data)
    try:
        Ed25519PublicKey.from_public_bytes(key.signer).verify(
            data[KEYS_BYTES + LOCKED_BYTES : HEADER_BYTES],
            key.bound + data[HEADER_BYTES:],
        )
    except InvalidSignature, ValueError:
        return False
    return True


def key_of(data: bytes) -> BackupKey:
    """Return the key that a sealed backup carries."""
    start = len(MAGIC)
    return BackupKey(
        data[start : start + KEY_BYTES],
        data[start + KEY_BYTES : KEYS_BYTES],
        data[KEYS_BYTES : KEYS_BYTES + LOCKED_BYTES],
    )


def _checksum(stored: Mapping[str, Any]) -> str:
    """Return what shows that a part of the stored key is another one.

    Without the password nothing else tells that the locked private key is damaged,
    and no backup made with it could be opened. This is no protection: whoever can
    write the file can also write this.
    """
    parts = "".join(f"{stored[part]}\n" for part in ("public", "signer", "locked"))
    return hashlib.sha256(parts.encode()).hexdigest()


def without_lock(data: bytes) -> bytes:
    """Return a sealed backup without what changes with its password."""
    return data[:KEYS_BYTES] + data[KEYS_BYTES + LOCKED_BYTES :]


def with_key(data: bytes, key: BackupKey) -> bytes:
    """Return a sealed backup with its private key locked anew.

    Only for the same keys: with other ones the backup could not be opened.
    """
    if key.bound != key_of(data).bound:
        raise ValueError("other keys")
    return key.bound + key.locked + data[KEYS_BYTES + LOCKED_BYTES :]


def unseal(data: bytes, password: str) -> bytes:
    """Decrypt a sealed backup that is genuine.

    A wrong password, a changed file and a backup that someone else made look
    alike: none of them opens.
    """
    key = key_of(data)
    # Cheap, so a damaged file is refused before the slow password check.
    if not is_intact(data):
        raise WrongPasswordError
    # Only now is the signer known to be the one the password confirmed.
    private = _unlock(key, password)
    try:
        return _SUITE.decrypt(data[HEADER_BYTES:], private, info=key.bound)
    except (InvalidTag, ValueError) as err:
        raise WrongPasswordError from err


class KeyNotStoredError(Exception):
    """The key did not reach the disk; the one before is still in use."""


class KeyUnreadableError(Exception):
    """A key was stored here, but its file cannot be read or is damaged."""


class KeyStore:
    """Keeps the key in Home Assistant's own storage, readable by its user only."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Prepare the file; it is read when it is needed first."""
        self._hass = hass
        self._store: Store[dict[str, Any]] = Store(
            hass, 1, f"{DOMAIN}.backup_key", private=True
        )
        self._loaded = False
        self._damaged = False
        self._key: SealingKey | None = None
        self.created_at: str | None = None

    async def async_get(self) -> SealingKey | None:
        """Return the key, or nothing if no password was set here yet.

        A file that is there but cannot be used is not taken for "no password
        yet": a new one would replace it unasked. Every backup carries its key,
        so none is lost with this file.
        """
        if not self._loaded:
            try:
                data = await self._store.async_load() or {}
                if not data and await self._hass.async_add_executor_job(self._was_here):
                    data = {"damaged": True}
            except HomeAssistantError as err:
                # Not remembered: the next try may read it.
                _LOGGER.warning("The key for gateway backups cannot be read: %s", err)
                raise KeyUnreadableError from err
            if not self._loaded:
                self._loaded = True
                try:
                    checksum = _checksum(data)
                    if data.get("checksum", checksum) != checksum:
                        raise ValueError("another checksum")
                    self._key = SealingKey(
                        BackupKey(
                            bytes.fromhex(data["public"]),
                            bytes.fromhex(data["signer"]),
                            bytes.fromhex(data["locked"]),
                        ),
                        bytes.fromhex(data["signing"]),
                    )
                    self.created_at = str(data.get("created_at"))
                except KeyError, TypeError, ValueError:
                    if data:
                        self._damaged = True
                        _LOGGER.warning("The key for gateway backups is damaged")
                else:
                    if "checksum" not in data:
                        # Stored by an earlier version.
                        await self._store.async_save({**data, "checksum": checksum})
        if self._damaged:
            raise KeyUnreadableError
        return self._key

    def _was_here(self) -> bool:
        """Return whether a file is or was there although nothing could be read.

        Home Assistant puts a file that is cut off aside under another name and then
        acts as if there had never been one.
        """
        path = Path(self._store.path)
        return path.exists() or any(path.parent.glob(f"{path.name}.corrupt.*"))

    async def async_set(self, sealing: SealingKey) -> None:
        """Store a key in place of the one before, and make sure it arrived.

        A failed write is only logged (see stores.py). A key that exists in memory
        alone would be gone after a restart, with the backups made for it.
        """
        created_at = dt_util.utcnow().isoformat(timespec="seconds")
        key = sealing.key
        data = {
            "public": key.public.hex(),
            "signer": key.signer.hex(),
            "locked": key.locked.hex(),
            # Not protected by the password: backups are signed without it.
            "signing": sealing.signing.hex(),
            "created_at": created_at,
        }
        data["checksum"] = _checksum(data)
        await self._store.async_save(data)

        def on_disk() -> bool:
            try:
                stored = json.loads(Path(self._store.path).read_bytes())
            except OSError, ValueError:
                return False
            return isinstance(stored, dict) and stored.get("data") == data

        if not await self._hass.async_add_executor_job(on_disk):
            raise KeyNotStoredError
        self._loaded, self._key, self.created_at = True, sealing, created_at
        self._damaged = False
