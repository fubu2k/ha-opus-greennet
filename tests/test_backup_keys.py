"""Gateway backups need the password only to be opened, and it is stored nowhere."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import threading
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from cryptography.hazmat.primitives import hpke
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.asymmetric.x25519 import (
    X25519PrivateKey,
    X25519PublicKey,
)
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from homeassistant.auth.models import User
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.util.file import WriteError

from custom_components.opus_greennet.config_backup import keys, store
from custom_components.opus_greennet.config_backup.manager import (
    BackupManager,
    JobError,
)
from custom_components.opus_greennet.config_backup.texts import set_language
from tests.fake_gateway import FakeGateway, device_object
from tests.ha_helpers import setup_bridge
from tests.test_backup_api import Login, login, manager
from tests.test_config_backup import DEVICE, DEVICE_KEY, _finish, admin

__all__ = ["admin", "login", "manager"]

PASSWORD = "korrekt-pferd-batterie"
NEW_PASSWORD = "ganz-anderes-kennwort"
OTHER_PASSWORD = "fremdes-kennwort-123"
SECRET = b'{"devices": [], "geheim": "DEADBEEF"}'
KEY_FILE = ".storage/opus_greennet.backup_key"

real_password_key = keys.password_key
SUITE = hpke.Suite(hpke.KEM.X25519, hpke.KDF.HKDF_SHA256, hpke.AEAD.AES_256_GCM)


@pytest.fixture(autouse=True)
def _english() -> None:
    set_language("en")


@pytest.fixture(autouse=True)
def _quick_scrypt(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the tests fast; one test checks the real cost."""

    def quick(password: str, salt: bytes) -> bytes:
        return hashlib.scrypt(password.encode(), salt=salt, n=2**4, r=8, p=1, dklen=32)

    monkeypatch.setattr(keys, "password_key", quick)
    monkeypatch.setattr(store, "password_key", quick)


def test_the_password_is_stretched_with_the_full_cost() -> None:
    """Guessing the password takes 64 MiB and real time per try."""
    with patch.object(keys, "Scrypt", wraps=keys.Scrypt) as scrypt:
        first = real_password_key(PASSWORD, b"s" * 16)
    assert scrypt.call_args.kwargs == {
        "salt": b"s" * 16,
        "length": 32,
        "n": 2**16,
        "r": 8,
        "p": 2,
    }
    assert first == hashlib.scrypt(
        PASSWORD.encode(), salt=b"s" * 16, n=2**16, r=8, p=2, dklen=32, maxmem=2**27
    )


def test_a_backup_is_made_without_the_password_and_opened_only_with_it() -> None:
    """The file and the password are enough; nothing else is needed."""
    sealing = keys.create_key(PASSWORD)
    data = keys.seal(SECRET, sealing)
    assert data.startswith(keys.MAGIC)
    assert b"DEADBEEF" not in data
    assert keys.seal(SECRET, sealing) != data
    assert keys.unseal(data, PASSWORD) == SECRET
    assert store.decrypt(data, PASSWORD) == SECRET
    with pytest.raises(keys.WrongPasswordError):
        keys.unseal(data, PASSWORD + "x")
    with pytest.raises(store.BackupFileError, match="Wrong password"):
        store.decrypt(data, PASSWORD.upper())


def test_what_is_stored_does_not_open_a_backup() -> None:
    """The public key only encrypts, the private one is locked, one only signs."""
    sealing = keys.create_key(PASSWORD)
    key = sealing.key
    body = keys.seal(SECRET, sealing)[keys.HEADER_BYTES :]
    # Neither the signing key nor any 32 bytes of the locked key read a backup.
    guesses = [sealing.signing] + [
        key.locked[start : start + 32] for start in range(len(key.locked) - 31)
    ]
    for guess in guesses:
        private = X25519PrivateKey.from_private_bytes(guess)
        with pytest.raises(Exception):  # noqa: B017, PT011
            SUITE.decrypt(body, private, info=key.bound)
    for text in (repr(key), repr(sealing)):
        assert PASSWORD not in text
        assert key.locked.hex() not in text
        assert sealing.signing.hex() not in text
    # The signing key is in no backup file.
    assert sealing.signing not in keys.seal(SECRET, sealing)


def test_the_file_is_what_the_description_says() -> None:
    """HPKE as in RFC 9180 and Ed25519, bound to the format and to the keys."""
    sealing = keys.create_key(PASSWORD)
    key = sealing.key
    data = keys.seal(SECRET, sealing)
    private = keys._unlock(key, PASSWORD)
    public = private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    signer = Ed25519PrivateKey.from_private_bytes(sealing.signing).public_key()
    bound = keys.MAGIC + public + signer.public_bytes(Encoding.Raw, PublicFormat.Raw)
    assert key.bound == bound
    signature = data[keys.HEADER_BYTES - 64 : keys.HEADER_BYTES]
    body = data[keys.HEADER_BYTES :]
    assert data == bound + key.locked + signature + body
    signer.verify(signature, bound + body)
    assert SUITE.decrypt(body, private, info=bound) == SECRET
    assert len(data) == keys.MIN_BYTES + len(SECRET)


def test_any_change_to_the_file_is_noticed() -> None:
    """Every part is authenticated: format, keys, signature and the backup."""
    data = keys.seal(SECRET, keys.create_key(PASSWORD))
    assert keys.is_sealed(data)
    for position in range(len(keys.MAGIC), len(data)):
        changed = bytearray(data)
        changed[position] ^= 1
        with pytest.raises(keys.WrongPasswordError):
            keys.unseal(bytes(changed), PASSWORD)
    for length in (keys.MIN_BYTES, len(data) - 1):
        with pytest.raises(keys.WrongPasswordError):
            keys.unseal(data[:length], PASSWORD)
    assert not keys.is_sealed(data[: keys.MIN_BYTES - 1])
    assert not keys.is_sealed(b"X" + data[1:])
    with pytest.raises(store.BackupFileError, match="not an encrypted"):
        store.decrypt(data[: keys.MIN_BYTES - 1], PASSWORD)


def test_a_backup_made_by_someone_else_does_not_open() -> None:
    """One file gives away the public key, but not the right to make backups."""
    mine = keys.create_key(PASSWORD)
    key = mine.key
    genuine = keys.seal(SECRET, mine)
    forged = SUITE.encrypt(
        b'{"devices": "forged"}',
        X25519PublicKey.from_public_bytes(key.public),
        info=key.bound,
    )
    # Without a valid signature.
    unsigned = key.bound + key.locked + bytes(64) + forged
    # With the signature of a genuine backup.
    borrowed = genuine[: keys.HEADER_BYTES] + forged
    # Signed by the forger, who has to name themselves as the signer.
    forger = Ed25519PrivateKey.generate()
    name = forger.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    bound = keys.MAGIC + key.public + name
    body = SUITE.encrypt(
        b"{}", X25519PublicKey.from_public_bytes(key.public), info=bound
    )
    own = bound + key.locked + forger.sign(bound + body) + body
    # With keys of the forger and a password they chose: not this password.
    theirs = keys.create_key(OTHER_PASSWORD)
    foreign = keys.seal(b"{}", theirs)
    for fake in (unsigned, borrowed, own, foreign):
        assert keys.is_sealed(fake)
        with pytest.raises(keys.WrongPasswordError):
            keys.unseal(fake, PASSWORD)
    # A lock that names another signer is refused as well.
    with pytest.raises(ValueError, match="other keys"):
        keys.with_key(genuine, theirs.key)
    with pytest.raises(ValueError, match="other keys"):
        keys.with_key(
            genuine, keys.BackupKey(key.public, theirs.key.signer, key.locked)
        )
    assert keys.unseal(genuine, PASSWORD) == SECRET


def test_a_new_password_keeps_the_backup_and_its_signature() -> None:
    """Only the lock of the private key is replaced."""
    sealing = keys.create_key(PASSWORD)
    key = sealing.key
    data = keys.seal(SECRET, sealing)
    fresh = keys.relock(key, PASSWORD, NEW_PASSWORD)
    assert (fresh.public, fresh.signer) == (key.public, key.signer)
    assert fresh.locked != key.locked
    again = keys.with_key(data, fresh)
    rest = len(keys.MAGIC) + 64 + keys.LOCKED_BYTES
    assert again[rest:] == data[rest:]
    assert keys.unseal(again, NEW_PASSWORD) == SECRET
    with pytest.raises(keys.WrongPasswordError):
        keys.unseal(again, PASSWORD)
    with pytest.raises(keys.WrongPasswordError):
        keys.relock(key, NEW_PASSWORD, PASSWORD)
    keys.check_key(fresh, NEW_PASSWORD)


def test_short_passwords_and_odd_keys_are_refused() -> None:
    """A password that can be guessed protects nothing."""
    with pytest.raises(keys.PasswordTooShortError):
        keys.create_key("elf-zeichen")
    sealing = keys.create_key("zwoelf-zeich")
    key = sealing.key
    with pytest.raises(keys.PasswordTooShortError):
        keys.relock(key, "zwoelf-zeich", "kurz")
    for parts in (
        (key.public[:-1], key.signer, key.locked),
        (key.public, key.signer + b"x", key.locked),
        (key.public, key.signer, key.locked + b"x"),
    ):
        with pytest.raises(ValueError, match="not a backup key"):
            keys.BackupKey(*parts)
    # A signing key that belongs to other keys would make backups nobody opens.
    for signing in (keys.create_key(PASSWORD).signing, sealing.signing[:-1]):
        with pytest.raises(ValueError, match="not a signing key"):
            keys.SealingKey(key, signing)


def _files(tmp_path: Path) -> tuple[store.BackupStore, dict[str, str]]:
    files = store.BackupStore(tmp_path / "backups")
    mine = keys.create_key(PASSWORD)
    ids = {
        "first": files.write("gateway", keys.seal(SECRET, mine)),
        "second": files.write("gateway", keys.seal(b"{}", mine)),
        "foreign": files.write(
            "gateway", keys.seal(SECRET, keys.create_key(OTHER_PASSWORD))
        ),
        "own": files.write("gateway", store.encrypt(SECRET, OTHER_PASSWORD)),
    }
    return files, ids


def test_all_stored_backups_get_the_new_password(tmp_path: Path) -> None:
    """What the old password opened, the new one opens; the rest is left alone."""
    files, ids = _files(tmp_path)
    before = {name: files.read(backup_id) for name, backup_id in ids.items()}
    (files.folder / "ha-20261224-080000-abcd.json").write_text("{}")
    (files.folder / "notes.ogwp").write_bytes(before["first"])
    outside = tmp_path / "outside.ogwp"
    outside.write_bytes(before["first"])
    (files.folder / "gateway-20261224-080000-abcd.ogwp").symlink_to(outside)
    # Left over from a power cut while this file was given a password.
    files.path(ids["first"]).with_suffix(".part").write_bytes(b"half")

    assert files.relock_all(PASSWORD, NEW_PASSWORD) == (2, 1)

    for name in ("first", "second"):
        data = files.read(ids[name])
        assert store.decrypt(data, NEW_PASSWORD) == store.decrypt(
            before[name], PASSWORD
        )
        with pytest.raises(store.BackupFileError):
            store.decrypt(data, PASSWORD)
        assert data[keys.HEADER_BYTES - 64 :] == before[name][keys.HEADER_BYTES - 64 :]
        assert files.path(ids[name]).stat().st_mode & 0o777 == 0o600
    assert files.read(ids["foreign"]) == before["foreign"]
    assert files.read(ids["own"]) == before["own"]
    assert outside.read_bytes() == before["first"]
    assert (files.folder / "notes.ogwp").read_bytes() == before["first"]
    assert not list(files.folder.glob("*.part"))
    assert store.BackupStore(tmp_path / "none").relock_all(PASSWORD, PASSWORD) == (0, 0)


def test_an_interrupted_change_can_be_repeated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A full disk halfway costs no backup."""
    files, ids = _files(tmp_path)
    write, calls = store._write_whole, []

    def fail_second(target: Path, data: bytes) -> None:
        calls.append(target)
        if len(calls) == 2:
            raise OSError(28, "No space left on device")
        write(target, data)

    monkeypatch.setattr(store, "_write_whole", fail_second)
    with pytest.raises(OSError, match="No space"):
        files.relock_all(PASSWORD, NEW_PASSWORD)
    opened = []
    for name in ("first", "second"):
        for password in (PASSWORD, NEW_PASSWORD):
            try:
                store.decrypt(files.read(ids[name]), password)
            except store.BackupFileError:
                continue
            opened.append(password)
    assert sorted(opened) == sorted([PASSWORD, NEW_PASSWORD])

    monkeypatch.setattr(store, "_write_whole", write)
    assert files.relock_all(PASSWORD, NEW_PASSWORD) == (2, 1)
    for name in ("first", "second"):
        assert store.decrypt(files.read(ids[name]), NEW_PASSWORD)
    # Once more changes no file.
    times = [files.path(ids[name]).stat().st_mtime_ns for name in ("first", "second")]
    assert files.relock_all(PASSWORD, NEW_PASSWORD) == (2, 1)
    assert times == [
        files.path(ids[name]).stat().st_mtime_ns for name in ("first", "second")
    ]


def test_the_list_tells_which_password_opens_a_backup(tmp_path: Path) -> None:
    """An older backup has the password it was made with."""
    files, ids = _files(tmp_path)
    found = {backup["id"]: backup["encryption"] for backup in files.describe_all()}
    assert found == {
        ids["first"]: "key",
        ids["second"]: "key",
        ids["foreign"]: "key",
        ids["own"]: "password",
    }


def test_a_downloaded_backup_opens_on_a_fresh_installation(tmp_path: Path) -> None:
    """Nothing of the old installation is needed besides the file."""
    files, ids = _files(tmp_path)
    data = files.read(ids["first"])
    fresh = store.BackupStore(tmp_path / "fresh")
    name = f"opus-{ids['first']}.ogwp"
    backup_id = fresh.import_file(data, name)
    assert backup_id.split("-")[1:3] == ids["first"].split("-")[1:3]
    assert store.decrypt(fresh.read(backup_id), PASSWORD) == SECRET
    with pytest.raises(store.BackupFileError, match="not an encrypted"):
        fresh.import_file(data[: keys.MIN_BYTES - 1], name)


def _stored(hass: HomeAssistant) -> str:
    """Return everything Home Assistant has written for the integration."""
    folder = Path(hass.config.path(".storage"))
    return "".join(path.read_text() for path in sorted(folder.glob("opus_greennet*")))


async def _bridge(hass: HomeAssistant, gateway: FakeGateway) -> str:
    gateway.devices = [
        device_object(DEVICE, "D2-01-0E", friendly_id="Licht", remanCode=DEVICE_KEY)
    ]
    return (await setup_bridge(hass, gateway)).entry_id


async def _backup(jobs: BackupManager, entry_id: str) -> str:
    jobs.async_gateway_create(entry_id, await jobs.async_backup_key(), radio=False)
    job = await _finish(jobs)
    assert job["state"] == "done", job
    backup_id: str = job["result"]["backup_id"]
    return backup_id


async def test_gateway_backups_run_without_the_password(
    hass: HomeAssistant, gateway: FakeGateway, caplog: pytest.LogCaptureFixture
) -> None:
    """Set once, never stored, and only needed to open or to write back."""
    caplog.set_level(logging.DEBUG)
    entry_id = await _bridge(hass, gateway)
    jobs = BackupManager(hass)
    assert (await jobs.async_info())["key"] is None
    with pytest.raises(JobError, match="Set a password"):
        await jobs.async_backup_key()
    with pytest.raises(JobError, match="at least 12"):
        await jobs.async_key_set("kurz")
    await jobs.async_key_set(PASSWORD)
    with pytest.raises(JobError, match="already set"):
        await jobs.async_key_set(NEW_PASSWORD)
    info = await jobs.async_info()
    assert set(info["key"]) == {"created_at"}

    backup_id = await _backup(jobs, entry_id)
    data = jobs.store.read(backup_id)
    assert data.startswith(keys.MAGIC)
    assert DEVICE_KEY.encode() not in data
    assert DEVICE_KEY.encode() in store.decrypt(data, PASSWORD)
    (described,) = (await jobs.async_info())["backups"]
    assert described["encryption"] == "key"

    shown = await jobs.async_gateway_show(backup_id, PASSWORD)
    assert [device["name"] for device in shown["devices"]] == ["Licht"]
    with pytest.raises(store.BackupFileError, match="Wrong password"):
        await jobs.async_gateway_show(backup_id, NEW_PASSWORD)
    jobs.async_gateway_check(entry_id, backup_id, PASSWORD, [DEVICE])
    assert (await _finish(jobs))["state"] == "done"
    jobs.async_gateway_check(entry_id, backup_id, NEW_PASSWORD, [DEVICE])
    assert "Wrong password" in (await _finish(jobs))["error"]

    # What a thief of the files or of a full Home Assistant backup gets.
    stored = _stored(hass)
    saved = json.loads(Path(hass.config.path(KEY_FILE)).read_text())["data"]
    parts = {"public", "signer", "locked", "signing"}
    assert set(saved) == parts | {"created_at", "checksum"}
    assert Path(hass.config.path(KEY_FILE)).stat().st_mode & 0o777 == 0o600
    for password in (PASSWORD, NEW_PASSWORD):
        assert password not in stored
        assert password not in caplog.text
        assert password.encode() not in data
    assert saved["locked"] not in caplog.text
    assert saved["signing"] not in caplog.text
    assert bytes.fromhex(saved["signing"]) not in data
    assert shown["signed"] is True

    # After a restart the same key is used, still without the password.
    again = BackupManager(hass)
    assert await again.async_backup_key() == await jobs.async_backup_key()


async def test_a_password_of_its_own_still_works(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """Backups from before the key pair stay readable, with or without a key."""
    entry_id = await _bridge(hass, gateway)
    jobs = BackupManager(hass)
    jobs.async_gateway_create(entry_id, OTHER_PASSWORD, radio=False)
    old_id = (await _finish(jobs))["result"]["backup_id"]
    await jobs.async_key_set(PASSWORD)
    assert (await jobs.async_key_change(PASSWORD, NEW_PASSWORD)) == {
        "changed": 0,
        "kept": 0,
    }
    shown = await jobs.async_gateway_show(old_id, OTHER_PASSWORD)
    assert [device["name"] for device in shown["devices"]] == ["Licht"]
    assert shown["signed"] is False
    (described,) = (await jobs.async_info())["backups"]
    assert described["encryption"] == "password"


async def test_the_password_can_be_changed_without_losing_a_backup(
    hass: HomeAssistant, gateway: FakeGateway, caplog: pytest.LogCaptureFixture
) -> None:
    """Old backups get the new password, new ones a new key pair."""
    caplog.set_level(logging.DEBUG)
    entry_id = await _bridge(hass, gateway)
    jobs = BackupManager(hass)
    with pytest.raises(JobError, match="Set a password"):
        await jobs.async_key_change(PASSWORD, NEW_PASSWORD)
    await jobs.async_key_set(PASSWORD)
    old_key = await jobs.async_backup_key()
    old_id = await _backup(jobs, entry_id)
    before = jobs.store.read(old_id)

    with pytest.raises(JobError, match="current password is wrong"):
        await jobs.async_key_change(OTHER_PASSWORD, NEW_PASSWORD)
    with pytest.raises(JobError, match="at least 12"):
        await jobs.async_key_change(PASSWORD, "kurz")
    assert jobs.store.read(old_id) == before
    assert await jobs.async_backup_key() == old_key

    assert await jobs.async_key_change(PASSWORD, NEW_PASSWORD) == {
        "changed": 1,
        "kept": 0,
    }
    new_key = await jobs.async_backup_key()
    # Whoever knew the old password cannot read what is backed up from now on.
    assert new_key.key.public != old_key.key.public
    assert new_key.key.signer != old_key.key.signer
    keys.check_key(new_key.key, NEW_PASSWORD)
    with pytest.raises(keys.WrongPasswordError):
        keys.check_key(new_key.key, PASSWORD)

    new_id = await _backup(jobs, entry_id)
    for backup_id in (old_id, new_id):
        shown = await jobs.async_gateway_show(backup_id, NEW_PASSWORD)
        assert [device["name"] for device in shown["devices"]] == ["Licht"]
        with pytest.raises(store.BackupFileError, match="Wrong password"):
            await jobs.async_gateway_show(backup_id, PASSWORD)
    assert keys.key_of(jobs.store.read(old_id)).bound == old_key.key.bound
    assert keys.key_of(jobs.store.read(new_id)).bound == new_key.key.bound
    # A copy taken before the change keeps the old password.
    assert DEVICE_KEY.encode() in store.decrypt(before, PASSWORD)
    for password in (PASSWORD, NEW_PASSWORD, OTHER_PASSWORD):
        assert password not in caplog.text
        assert password not in _stored(hass)


async def test_a_forgotten_password_only_costs_the_old_backups(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """Starting over is possible, and the old backups keep their password."""
    entry_id = await _bridge(hass, gateway)
    jobs = BackupManager(hass)
    await jobs.async_key_set(PASSWORD)
    old_id = await _backup(jobs, entry_id)
    await jobs.async_key_set(NEW_PASSWORD, replace=True)
    new_id = await _backup(jobs, entry_id)
    assert await jobs.async_gateway_show(old_id, PASSWORD)
    assert await jobs.async_gateway_show(new_id, NEW_PASSWORD)
    with pytest.raises(store.BackupFileError, match="Wrong password"):
        await jobs.async_gateway_show(old_id, NEW_PASSWORD)
    # The next change leaves the backup with the forgotten password alone.
    assert await jobs.async_key_change(NEW_PASSWORD, OTHER_PASSWORD) == {
        "changed": 1,
        "kept": 1,
    }
    assert await jobs.async_gateway_show(old_id, PASSWORD)


async def test_a_change_that_fails_keeps_the_old_password(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """The key is only replaced after every file was written."""
    entry_id = await _bridge(hass, gateway)
    jobs = BackupManager(hass)
    await jobs.async_key_set(PASSWORD)
    old_key = await jobs.async_backup_key()
    backup_id = await _backup(jobs, entry_id)
    with (
        patch.object(store, "_write_whole", side_effect=OSError(28, "full")),
        pytest.raises(JobError, match="could not be stored"),
    ):
        await jobs.async_key_change(PASSWORD, NEW_PASSWORD)
    assert await jobs.async_backup_key() == old_key
    assert await jobs.async_gateway_show(backup_id, PASSWORD)
    # Nothing stays locked for the next try.
    assert await jobs.async_key_change(PASSWORD, NEW_PASSWORD) == {
        "changed": 1,
        "kept": 0,
    }


async def test_nothing_else_runs_while_the_password_changes(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """A backup that starts halfway would get the old password."""
    entry_id = await _bridge(hass, gateway)
    jobs = BackupManager(hass)
    await jobs.async_key_set(PASSWORD)
    key = await jobs.async_backup_key()
    jobs.async_gateway_create(entry_id, key, radio=False)
    assert jobs.running
    with pytest.raises(JobError, match="already running"):
        await jobs.async_key_change(PASSWORD, NEW_PASSWORD)
    with pytest.raises(JobError, match="already running"):
        await jobs.async_key_set(NEW_PASSWORD, replace=True)
    await _finish(jobs)

    started: list[Any] = []
    relock = jobs.store.relock_all

    def meanwhile(current: str, new: str) -> tuple[int, int]:
        def start() -> None:
            try:
                jobs.async_gateway_create(entry_id, key, radio=False)
            except JobError as err:
                started.append(str(err))

        hass.loop.call_soon_threadsafe(start)
        return relock(current, new)

    with patch.object(jobs.store, "relock_all", meanwhile):
        await jobs.async_key_change(PASSWORD, NEW_PASSWORD)
    await hass.async_block_till_done()
    assert started == ["Something is already running. Wait until it has finished."]
    assert not jobs.running
    # Afterwards backups run again.
    await _backup(jobs, entry_id)


async def test_a_lost_key_file_costs_no_backup(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """Every backup carries its key, so the stored one can be set anew."""
    entry_id = await _bridge(hass, gateway)
    jobs = BackupManager(hass)
    await jobs.async_key_set(PASSWORD)
    backup_id = await _backup(jobs, entry_id)

    Path(hass.config.path(KEY_FILE)).unlink()
    fresh = BackupManager(hass)
    assert (await fresh.async_info())["key"] is None
    assert await fresh.async_gateway_show(backup_id, PASSWORD)
    await fresh.async_key_set(NEW_PASSWORD)
    assert await _backup(fresh, entry_id)


async def test_a_key_file_that_cannot_be_used_is_not_replaced_unasked(
    hass: HomeAssistant, gateway: FakeGateway, caplog: pytest.LogCaptureFixture
) -> None:
    """It is not taken for "no password yet": only a new password replaces it."""
    entry_id = await _bridge(hass, gateway)
    jobs = BackupManager(hass)
    await jobs.async_key_set(PASSWORD)
    backup_id = await _backup(jobs, entry_id)
    path = Path(hass.config.path(KEY_FILE))
    path.write_text('{"version": 1, "key": "x", "data": {"public": "zz"}}')

    damaged = BackupManager(hass)
    for _ in range(2):
        assert (await damaged.async_info())["key"] == {
            "created_at": None,
            "unreadable": True,
        }
    assert "is damaged" in caplog.text
    # The backup itself still opens, but nothing new is made or written.
    assert await damaged.async_gateway_show(backup_id, PASSWORD)
    for call in (
        damaged.async_backup_key(),
        damaged.async_key_set(NEW_PASSWORD),
        damaged.async_key_change(PASSWORD, NEW_PASSWORD),
        damaged._async_seal(bytes),
    ):
        with pytest.raises(JobError, match="cannot be read"):
            await call
    assert "zz" in path.read_text()

    with patch.object(Store, "async_load", side_effect=HomeAssistantError("odd")):
        unreadable = BackupManager(hass)
        with pytest.raises(keys.KeyUnreadableError):
            await unreadable.keys.async_get()
        assert (await unreadable.async_info())["key"]["unreadable"]
    assert "cannot be read: odd" in caplog.text

    await damaged.async_key_set(NEW_PASSWORD, replace=True)
    assert (await damaged.async_info())["key"]["created_at"]
    assert await _backup(damaged, entry_id)


async def test_the_page_sets_and_changes_the_password(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
    manager: BackupManager,  # noqa: F811
    login: Login,  # noqa: F811
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Over the connection, and Home Assistant's own log shows no password."""
    caplog.set_level(logging.DEBUG)
    entry_id = await _bridge(hass, gateway)
    browser = await login(admin)
    async with browser.connect() as call:
        refused = await call("gateway_create", entry_id=entry_id)
        assert refused["error"]["message"] == (
            "Set a password for your gateway backups first."
        )
        assert (await call("key_set", password=PASSWORD))["success"]
        assert (await call("info"))["result"]["key"]["created_at"]
        assert (await call("gateway_create", entry_id=entry_id))["success"]
        backup_id = (await _finish(manager))["result"]["backup_id"]
        again = await call("key_set", password=NEW_PASSWORD)
        assert "already set" in again["error"]["message"]
        wrong = await call(
            "key_change", current_password=OTHER_PASSWORD, new_password=NEW_PASSWORD
        )
        assert wrong["error"]["message"] == "The current password is wrong."
        changed = await call(
            "key_change", current_password=PASSWORD, new_password=NEW_PASSWORD
        )
        assert changed["result"] == {"changed": 1, "kept": 0}
        shown = await call("gateway_show", backup_id=backup_id, password=NEW_PASSWORD)
        assert [d["name"] for d in shown["result"]["devices"]] == ["Licht"]
        replaced = await call("key_set", password=OTHER_PASSWORD, replace=True)
        assert replaced["success"]
        # Too long for a password: refused before any work.
        assert not (await call("key_set", password="x" * 1025))["success"]
    assert "key_change" in caplog.text
    for password in (PASSWORD, NEW_PASSWORD, OTHER_PASSWORD):
        assert password not in caplog.text


async def test_only_administrators_touch_the_password(
    hass: HomeAssistant,
    manager: BackupManager,  # noqa: F811
    login: Login,  # noqa: F811
) -> None:
    """Another user can neither set nor change it."""
    guest = await hass.auth.async_create_user("Guest", group_ids=["system-users"])
    browser = await login(guest)
    async with browser.connect() as call:
        for name, fields in (
            ("key_set", {"password": PASSWORD}),
            ("key_set", {"password": PASSWORD, "replace": True}),
            (
                "key_change",
                {"current_password": PASSWORD, "new_password": NEW_PASSWORD},
            ),
        ):
            assert (await call(name, **fields))["error"]["code"] == "unauthorized"
    assert await manager.keys.async_get() is None
    assert not os.path.exists(hass.config.path(KEY_FILE))


async def test_a_key_that_did_not_reach_the_disk_is_not_used(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """Home Assistant only logs a failed write, so the page looks itself."""
    entry_id = await _bridge(hass, gateway)
    jobs = BackupManager(hass)
    failing = patch.object(Store, "_async_write_data", side_effect=WriteError("full"))
    with failing, pytest.raises(JobError, match="could not be stored"):
        await jobs.async_key_set(PASSWORD)
    assert (await jobs.async_info())["key"] is None

    await jobs.async_key_set(PASSWORD)
    old_key = await jobs.async_backup_key()
    backup_id = await _backup(jobs, entry_id)
    with failing, pytest.raises(JobError, match="could not be stored"):
        await jobs.async_key_change(PASSWORD, NEW_PASSWORD)
    # The backup has the new password already, the key still the old one.
    assert await jobs.async_backup_key() == old_key
    assert await BackupManager(hass).async_backup_key() == old_key
    assert await jobs.async_gateway_show(backup_id, NEW_PASSWORD)
    # The same input again finishes the change.
    assert await jobs.async_key_change(PASSWORD, NEW_PASSWORD) == {
        "changed": 1,
        "kept": 0,
    }
    keys.check_key((await jobs.async_backup_key()).key, NEW_PASSWORD)
    assert await BackupManager(hass).async_backup_key() == (
        await jobs.async_backup_key()
    )


async def test_the_page_refuses_a_backup_that_someone_else_made(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """A forged file is refused; one in the folder is neither opened nor written."""
    entry_id = await _bridge(hass, gateway)
    jobs = BackupManager(hass)
    await jobs.async_key_set(PASSWORD)
    genuine = jobs.store.read(await _backup(jobs, entry_id))
    key = keys.key_of(genuine)
    content = json.dumps({"devices": [{"deviceId": DEVICE, "friendlyId": "Fake"}]})
    body = SUITE.encrypt(
        content.encode(), X25519PublicKey.from_public_bytes(key.public), info=key.bound
    )
    forged = genuine[: keys.HEADER_BYTES] + body
    with pytest.raises(store.BackupFileError, match="damaged or was changed"):
        await jobs.async_import(forged, "opus-gateway-20261224-090000-abcd.ogwp")
    backup_id = "gateway-20261224-090000-abcd"
    jobs.store.path(backup_id).write_bytes(forged)
    with pytest.raises(store.BackupFileError, match="not genuine"):
        await jobs.async_gateway_show(backup_id, PASSWORD)
    jobs.async_gateway_check(entry_id, backup_id, PASSWORD, [DEVICE])
    job = await _finish(jobs)
    assert (job["state"], job["result"]) == ("failed", None)
    assert "not genuine" in job["error"]
    assert not [r for r in gateway.requests if r[0] != "GET"]


async def test_a_damaged_key_file_is_not_taken_for_a_missing_password(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """A new password would make the backups so far unreadable for good."""
    await _bridge(hass, gateway)
    await BackupManager(hass).async_key_set(PASSWORD)
    Path(hass.config.path(KEY_FILE)).write_text('{"version": 1, "ke')
    info = (await BackupManager(hass).async_info())["key"]
    assert info is not None and info["unreadable"]


@pytest.mark.parametrize("part", ["public", "locked", "signer"])
async def test_a_changed_part_of_the_key_is_noticed(
    hass: HomeAssistant, gateway: FakeGateway, part: str
) -> None:
    """A backup made with it would count as signed, but no password would open it."""
    await _bridge(hass, gateway)
    await BackupManager(hass).async_key_set(PASSWORD)
    path = Path(hass.config.path(KEY_FILE))
    stored = json.loads(path.read_text())
    value = stored["data"][part]
    stored["data"][part] = ("1" if value[0] == "0" else "0") + value[1:]
    path.write_text(json.dumps(stored))

    damaged = BackupManager(hass)
    with pytest.raises(JobError, match="cannot be read"):
        await damaged.async_backup_key()


async def test_a_key_of_an_earlier_version_gets_its_checksum(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """Its file has none yet."""
    await _bridge(hass, gateway)
    await BackupManager(hass).async_key_set(PASSWORD)
    path = Path(hass.config.path(KEY_FILE))
    stored = json.loads(path.read_text())
    checksum = stored["data"].pop("checksum")
    path.write_text(json.dumps(stored))

    assert await BackupManager(hass).async_backup_key()
    data = json.loads(path.read_text())["data"]
    assert data == {**stored["data"], "checksum": checksum}


def test_a_backup_that_cannot_be_read_is_counted(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """It keeps the old password, so the page must say so."""
    files, ids = _files(tmp_path)
    read = Path.read_bytes

    def fails(path: Path) -> bytes:
        if path.stem == ids["second"]:
            raise OSError(5, "I/O error")
        if path.stem == ids["foreign"]:
            raise FileNotFoundError
        return read(path)

    with patch.object(Path, "read_bytes", fails):
        assert files.relock_all(PASSWORD, NEW_PASSWORD) == (1, 1)
    assert ids["second"] in caplog.text and ids["foreign"] not in caplog.text
    assert store.decrypt(files.read(ids["second"]), PASSWORD)


async def test_no_new_password_while_an_upload_is_stored(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """It would keep the old one without being counted."""
    entry_id = await _bridge(hass, gateway)
    jobs = BackupManager(hass)
    await jobs.async_key_set(PASSWORD)
    data = jobs.store.read(await _backup(jobs, entry_id))
    begun, go_on = asyncio.Event(), threading.Event()
    import_file = jobs.store.import_file

    def slow(content: bytes, name: str) -> str:
        hass.loop.call_soon_threadsafe(begun.set)
        assert go_on.wait(10)
        return import_file(content, name)

    with patch.object(jobs.store, "import_file", slow):
        upload = hass.async_create_task(jobs.async_import(data))
        await begun.wait()
        try:
            with pytest.raises(JobError, match="already running"):
                await jobs.async_key_change(PASSWORD, NEW_PASSWORD)
        finally:
            go_on.set()
        backup_id = await upload
    assert (await jobs.async_key_change(PASSWORD, NEW_PASSWORD))["changed"] == 2
    assert await jobs.async_gateway_show(backup_id, NEW_PASSWORD)
