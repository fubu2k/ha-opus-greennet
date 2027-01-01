"""Every backup is read back and checked, and the page says what that tells."""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from homeassistant.auth.models import User
from homeassistant.core import HomeAssistant
from homeassistant.helpers.json import json_bytes

from custom_components.opus_greennet.config_backup import (
    gateway_engine,
    ha_engine,
    keys,
    store,
)
from custom_components.opus_greennet.config_backup.manager import (
    BackupManager,
    JobError,
)
from custom_components.opus_greennet.config_backup.store import (
    BackupFileError,
    BackupStore,
)
from tests.fake_gateway import FakeGateway
from tests.test_backup_automatic import KEEP, _night, ready
from tests.test_backup_keys import (
    NEW_PASSWORD,
    PASSWORD,
    _backup,
    _bridge,
    _english,
    _quick_scrypt,
)
from tests.test_config_backup import MINIMAL, _finish, admin

__all__ = ["_english", "_quick_scrypt", "admin", "ready"]

GATEWAY = {"format": gateway_engine.FORMAT_NAME, "version": 1, "devices": []}
PLAIN = json.dumps(MINIMAL).encode()
CHECKED = "Read back from the disk and checked"
NOT_CHECKED = "Not checked: whether your password opens it"


@pytest.fixture
def sealing() -> keys.SealingKey:
    """Return the keys of one Home Assistant."""
    return keys.create_key(PASSWORD)


@pytest.fixture
def files(tmp_path: Path) -> BackupStore:
    """Return an empty backup folder."""
    return BackupStore(tmp_path / "backups")


def _flip(path: Path, at: int) -> None:
    """Change one bit of a file, but neither its size nor its time."""
    stat, data = path.stat(), bytearray(path.read_bytes())
    data[at] ^= 1
    path.write_bytes(data)
    store.os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))


def _spoiled(real: Any) -> Any:
    """Return a ``read_bytes`` for a disk that spoils what was just written."""

    def read(path: Path) -> bytes:
        data: bytes = real(path)
        return data[:-1] if path.suffix == store.PART else data

    return read


def test_the_list_says_what_the_check_can_tell(
    files: BackupStore, sealing: keys.SealingKey
) -> None:
    """Without the password a signature tells most, a password of its own nothing."""
    ids = {
        files.write("gateway", keys.seal(b"{}", sealing)): "signed",
        files.write("ha", store.seal_ha(PLAIN, sealing)): "signed",
        files.write("ha", PLAIN): "readable",
        files.write("gateway", store.encrypt(b"{}", PASSWORD)): "unknown",
    }
    found = {b["id"]: b for b in files.describe_all()}
    assert {key: b["check"]["result"] for key, b in found.items()} == ids
    assert all(b["check"]["at"].endswith("+00:00") for b in found.values())


@pytest.mark.parametrize("kind", ["ha", "gateway"])
def test_damage_is_found_without_the_password(
    files: BackupStore, sealing: keys.SealingKey, kind: Any
) -> None:
    """One wrong bit is enough, also if neither size nor time tell of it."""
    seal = store.seal_ha if kind == "ha" else keys.seal
    good = files.write(kind, seal(PLAIN, sealing))
    bad = files.write(kind, seal(PLAIN, sealing))
    _flip(files.path(bad), -1)
    assert files.is_intact(good)
    assert not files.is_intact(bad)
    found = {b["id"]: b for b in BackupStore(files.folder).describe_all()}
    assert "error" not in found[good]
    assert "damaged or was changed" in found[bad]["error"]
    assert "check" not in found[bad]
    # Cut off, as after a power cut.
    files.path(bad).write_bytes(b"")
    assert "damaged" in {b["id"]: b for b in files.describe_all()}[bad]["error"]


def test_a_check_counts_for_a_day(
    files: BackupStore, sealing: keys.SealingKey, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Damage that changes neither time nor size is found the next day."""
    backup_id = files.write("gateway", keys.seal(b"{}", sealing))
    assert "check" in files.describe_all()[0]
    _flip(files.path(backup_id), -1)
    assert "check" in files.describe_all()[0]
    monkeypatch.setattr(store, "CHECK_AGAIN", timedelta(seconds=-5))
    assert "error" in files.describe_all()[0]


def test_a_backup_that_the_disk_fails_to_read_stays_in_the_list(
    files: BackupStore, sealing: keys.SealingKey
) -> None:
    """It is not left out, and looked at again the next time."""
    backup_id = files.write("gateway", keys.seal(b"{}", sealing))
    with patch.object(Path, "read_bytes", side_effect=OSError(5, "I/O error")):
        assert not files.is_intact(backup_id)
        (found,) = files.describe_all()
    assert found["error"] == "The backup cannot be read."
    (found,) = files.describe_all()
    assert found["check"]["result"] == "signed"


def test_a_backup_deleted_meanwhile_is_no_damage(
    files: BackupStore, sealing: keys.SealingKey
) -> None:
    """It just is not listed any more."""
    backup_id = files.write("gateway", keys.seal(b"{}", sealing))
    real = BackupStore.read

    def read(self: BackupStore, backup_id: str) -> bytes:
        self.path(backup_id).unlink()
        return real(self, backup_id)

    with patch.object(BackupStore, "read", read):
        assert files.describe_all() == []
    assert not files.is_intact(backup_id)


def test_a_file_that_the_disk_damages_is_not_kept(
    files: BackupStore, sealing: keys.SealingKey
) -> None:
    """The backup that was there before stays."""
    before = keys.seal(b"{}", sealing)
    backup_id = files.write("gateway", before)
    with patch.object(Path, "read_bytes", _spoiled(Path.read_bytes)):
        with pytest.raises(BackupFileError, match="damaged while it was written"):
            files.write("gateway", keys.seal(b"{}", sealing))
        with pytest.raises(BackupFileError, match="damaged while it was written"):
            files.replace(backup_id, keys.seal(b"[]", sealing))
    assert [path.stem for path in files.folder.iterdir()] == [backup_id]
    assert files.read(backup_id) == before


def test_where_the_system_cannot_drop_its_memory(
    files: BackupStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The check still runs, for example on macOS."""
    monkeypatch.delattr(store.os, "posix_fadvise", raising=False)
    assert files.write("ha", PLAIN)


def test_a_damaged_copy_does_not_come_back(
    files: BackupStore, sealing: keys.SealingKey
) -> None:
    """Neither from the network storage nor by an upload."""
    # Flipped, not replaced: the last byte is random and could be the new one already.
    damaged = bytearray(keys.seal(b"{}", sealing))
    damaged[-1] ^= 1
    data = bytes(damaged)
    with pytest.raises(BackupFileError, match="damaged or was changed"):
        files.adopt("gateway-20261225-053000-abcd", data)
    with pytest.raises(BackupFileError, match="damaged or was changed"):
        files.import_file(data)
    assert files.describe_all() == []


async def test_the_log_says_what_was_checked(
    hass: HomeAssistant, gateway: FakeGateway, admin: User
) -> None:
    """The password is only mentioned where there is one."""
    entry_id = await _bridge(hass, gateway)
    jobs = BackupManager(hass)
    jobs.async_create(admin, everything=False)
    lines = (await _finish(jobs))["lines"]
    assert any(line.startswith(f"✓ {CHECKED}") for line in lines)
    assert not any(NOT_CHECKED in line for line in lines)

    await jobs.async_key_set(PASSWORD)
    jobs.async_create(admin, everything=False)
    sealed = (await _finish(jobs))["lines"]
    await _backup(jobs, entry_id)
    assert jobs.job is not None
    for lines in (sealed, jobs.job["lines"]):
        assert any(line.startswith(f"✓ {CHECKED}") for line in lines)
        assert any(line.startswith(NOT_CHECKED) for line in lines)
    assert {b["check"]["result"] for b in (await jobs.async_info())["backups"]} == {
        "signed",
        "readable",
    }


async def test_a_backup_that_fails_the_check_is_a_failure(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """It neither says that it worked nor leaves a file behind."""
    entry_id = await _bridge(hass, gateway)
    jobs = BackupManager(hass)
    await jobs.async_key_set(PASSWORD)
    with patch.object(Path, "read_bytes", _spoiled(Path.read_bytes)):
        jobs.async_gateway_create(entry_id, await jobs.async_backup_key(), radio=False)
        job = await _finish(jobs)
    assert job["state"] == "failed"
    assert "damaged while it was written" in job["error"]
    assert not any(CHECKED in line for line in job["lines"])
    assert (await jobs.async_info())["backups"] == []


async def test_what_could_not_be_opened_later_is_not_saved(
    hass: HomeAssistant, gateway: FakeGateway, admin: User
) -> None:
    """The content is checked before it is encrypted: later nobody can look."""
    await _bridge(hass, gateway)
    jobs = BackupManager(hass)
    await jobs.async_key_set(PASSWORD)

    async def broken(*_: Any, **__: Any) -> dict[str, Any]:
        return {**MINIMAL, "devices": None, "warnings": []}

    with patch.object(ha_engine, "build_backup", broken):
        jobs.async_create(admin, everything=False)
        job = await _finish(jobs)
    assert job["state"] == "failed"
    assert "incomplete (devices)" in job["error"]
    assert jobs.store.describe_all() == []


async def test_a_disk_error_does_not_change_the_password(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """The backups still open with the old one."""
    entry_id = await _bridge(hass, gateway)
    jobs = BackupManager(hass)
    await jobs.async_key_set(PASSWORD)
    backup_id = await _backup(jobs, entry_id)
    with (
        patch.object(Path, "read_bytes", _spoiled(Path.read_bytes)),
        pytest.raises(JobError, match="could not be stored completely"),
    ):
        await jobs.async_key_change(PASSWORD, NEW_PASSWORD)
    assert await jobs.async_gateway_show(backup_id, PASSWORD)


async def test_a_damaged_last_backup_is_made_again_at_night(
    ready: BackupManager,
) -> None:
    """Nothing has changed at the gateway, but there is no good backup of it."""
    await ready.automatic.async_set(True, **KEEP)
    assert (await _night(ready))["outcome"] == "unchanged"
    (backup,) = ready.store.describe_all()
    _flip(ready.store.path(backup["id"]), -1)
    assert "error" not in ready.store.describe_all()[0]
    result = await _night(ready)
    assert result["outcome"] == "saved"
    assert result["changed"] == result["new"] == []
    assert ready.job is not None
    assert "the last one is damaged" in ready.job["lines"][0]
    # The page does not go on calling it checked.
    found = {b["id"]: b for b in ready.store.describe_all()}
    assert "damaged or was changed" in found[backup["id"]]["error"]
    assert (await _night(ready))["outcome"] == "unchanged"


@pytest.mark.parametrize(
    "odd",
    [
        {"ha_version": "\ud800"},
        {"skipped": ["\ud800"]},
        {"gateways": [{"title": "\ud800"}]},
        {"created_at": 10**30},
        {"created_at": json.loads("[" * 2000 + "]" * 2000)},
    ],
    ids=["version", "skipped", "title", "number", "nested"],
)
def test_an_uploaded_file_cannot_keep_the_list_from_the_page(
    files: BackupStore, odd: dict[str, Any]
) -> None:
    """Home Assistant can send the list whatever a file holds."""
    good = files.write("ha", PLAIN)
    uploaded = files.import_file(json.dumps(MINIMAL | odd).encode())
    listed = json.loads(json_bytes(files.describe_all()))
    assert {backup["id"] for backup in listed} == {good, uploaded}


def test_a_file_with_an_extreme_date_does_not_cost_the_list(
    files: BackupStore,
) -> None:
    good = files.write("ha", PLAIN)
    (files.folder / "ha-99991231-000000-abcd-before.json").write_bytes(PLAIN)
    assert [backup["id"] for backup in files.describe_all()] == [good]


def test_many_short_ids_do_not_blow_up_a_title(files: BackupStore) -> None:
    """What stands for one ID is not searched for the next one."""
    title = "gateway-id"
    gateways = [{"title": title, "prefix": letter} for letter in title]
    files.import_file(json.dumps(MINIMAL | {"gateways": gateways}).encode())
    (backup,) = files.describe_all()
    assert backup["gateways"] == ["<gateway-id>" * len(title)] * len(title)


async def test_a_backup_with_half_an_emoji_can_be_opened(ready: BackupManager) -> None:
    odd = MINIMAL | {"skipped": ["\ud83d"]}
    backup_id = ready.store.import_file(json.dumps(odd).encode())
    shown = await ready.async_show(backup_id)
    assert json.loads(json_bytes(shown))["skipped"] == ["?"]
