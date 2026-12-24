"""The parts of the backup page work with the keys and with older backups."""

from __future__ import annotations

import hashlib
from typing import Any
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant

from custom_components.opus_greennet.config_backup import keys, store, undo
from custom_components.opus_greennet.config_backup.history import (
    Choice,
    async_history,
)
from custom_components.opus_greennet.config_backup.manager import (
    BackupManager,
    JobError,
)
from custom_components.opus_greennet.config_backup.store import (
    SAFETY,
    BackupFileError,
    parse_gateway_backup,
)
from custom_components.opus_greennet.config_backup.texts import set_language
from tests.fake_gateway import FakeGateway
from tests.test_backup_restore_races import _restore
from tests.test_config_backup import (
    DEVICE,
    PASSWORD,
    _finish,
    _gateway_backup,
    _learned_again,
)

KEY_PASSWORD = "nur-einmal-festgelegt"
NEW_PASSWORD = "ganz-anderes-kennwort"


@pytest.fixture(autouse=True)
def _english() -> None:
    set_language("en")


@pytest.fixture(autouse=True)
def _quick_scrypt(monkeypatch: pytest.MonkeyPatch) -> None:
    def quick(password: str, salt: bytes) -> bytes:
        return hashlib.scrypt(password.encode(), salt=salt, n=2**4, r=8, p=1, dklen=32)

    monkeypatch.setattr(keys, "password_key", quick)
    monkeypatch.setattr(store, "password_key", quick)


async def _check(
    jobs: BackupManager, entry_id: str, backup_id: str, password: str
) -> str:
    check_id = jobs.async_gateway_check(entry_id, backup_id, password, [DEVICE])
    job = await _finish(jobs)
    assert job["state"] == "done", job
    return check_id


async def _undo_id(jobs: BackupManager, check_id: str) -> str:
    result = await _restore(jobs, check_id)
    assert result["changes"] and not result["errors"], result
    assert jobs.job is not None
    undo_id: str = jobs.job["result"]["undo_id"]
    assert SAFETY in undo_id
    return undo_id


async def _own_and_sealed(
    hass: HomeAssistant, gateway: FakeGateway
) -> tuple[BackupManager, str, str, str]:
    """Return a backup with a password of its own and one made for the keys."""
    jobs, entry_id, own_id = await _gateway_backup(hass, gateway)
    gateway.devices.append(_learned_again(gateway.eurid))
    await jobs.async_key_set(KEY_PASSWORD)
    jobs.async_gateway_create(entry_id, await jobs.async_backup_key(), radio=False)
    job = await _finish(jobs)
    assert job["state"] == "done", job
    return jobs, entry_id, own_id, job["result"]["backup_id"]


async def test_the_state_before_writing_is_made_for_the_keys(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """It opens with the one password, whatever backup was written back."""
    jobs, entry_id, own_id, _ = await _own_and_sealed(hass, gateway)
    check_id = await _check(jobs, entry_id, own_id, PASSWORD)
    with patch.object(jobs.store, "replace", wraps=jobs.store.replace) as replace:
        undo_id = await _undo_id(jobs, check_id)
    assert replace.call_count == 1
    data = jobs.store.read(undo_id)
    assert replace.call_args.args == (undo_id, data)
    # Written twice, before and after the writing; the second one is signed too.
    assert keys.is_sealed(data)
    assert undo.KEY in parse_gateway_backup(data, KEY_PASSWORD)
    assert parse_gateway_backup(data, KEY_PASSWORD)["devices"]
    with pytest.raises(BackupFileError, match="Wrong password"):
        parse_gateway_backup(data, PASSWORD)
    shown = await jobs.async_gateway_show(undo_id, KEY_PASSWORD)
    assert (shown["undo"], shown["signed"]) == (True, True)
    (info,) = [b for b in jobs.store.describe_all() if b["id"] == undo_id]
    assert (info["safety"], info["encryption"]) == (True, "key")

    # The undo runs with the same password and is saved the same way.
    before = dict(gateway.devices[0])
    again = await _undo_id(jobs, await _check(jobs, entry_id, undo_id, KEY_PASSWORD))
    assert gateway.devices[0]["friendlyId"] != before["friendlyId"]
    assert keys.is_sealed(jobs.store.read(again))


async def test_a_new_password_between_check_and_writing_counts(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """The state before writing never gets a password that is no longer valid."""
    jobs, entry_id, own_id, sealed_id = await _own_and_sealed(hass, gateway)
    check_id = await _check(jobs, entry_id, own_id, PASSWORD)
    assert await jobs.async_key_change(KEY_PASSWORD, NEW_PASSWORD) == {
        "changed": 1,
        "kept": 0,
    }
    undo_id = await _undo_id(jobs, check_id)
    assert (await jobs.async_gateway_show(undo_id, NEW_PASSWORD))["undo"] is True
    with pytest.raises(BackupFileError, match="Wrong password"):
        await jobs.async_gateway_show(undo_id, KEY_PASSWORD)
    # The next change takes the state before writing along like any backup.
    assert await jobs.async_key_change(NEW_PASSWORD, KEY_PASSWORD) == {
        "changed": 2,
        "kept": 0,
    }
    for backup_id in (sealed_id, undo_id):
        assert await jobs.async_gateway_show(backup_id, KEY_PASSWORD)


async def test_without_keys_the_state_gets_the_password_of_the_backup(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """As long as no password was set once, nothing else is known."""
    jobs, entry_id, own_id = await _gateway_backup(hass, gateway)
    gateway.devices.append(_learned_again(gateway.eurid))
    undo_id = await _undo_id(jobs, await _check(jobs, entry_id, own_id, PASSWORD))
    assert not keys.is_sealed(jobs.store.read(undo_id))
    shown = await jobs.async_gateway_show(undo_id, PASSWORD)
    assert (shown["undo"], shown["signed"]) == (True, False)
    (info,) = [b for b in jobs.store.describe_all() if b["id"] == undo_id]
    assert info["encryption"] == "password"


async def test_history_sheet_and_list_open_both_kinds(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """A backup for the keys is read like one with a password of its own."""
    jobs, _, own_id, sealed_id = await _own_and_sealed(hass, gateway)
    choices = (Choice(own_id, PASSWORD), Choice(sealed_id, KEY_PASSWORD))
    result: dict[str, Any] = await async_history(jobs, choices)
    assert {result["older"], result["newer"]} == {own_id, sealed_id}
    assert result["items"]
    with pytest.raises(Exception, match="Wrong password"):
        await async_history(jobs, (choices[0], Choice(sealed_id, PASSWORD)))
    for backup_id, password in ((own_id, PASSWORD), (sealed_id, KEY_PASSWORD)):
        sheet = await jobs.async_gateway_sheet(backup_id, password)
        table = await jobs.async_gateway_csv(backup_id, password)
        assert sheet and table
        assert DEVICE in str(sheet) and DEVICE in str(table)
    for method in (jobs.async_gateway_sheet, jobs.async_gateway_csv):
        with pytest.raises(BackupFileError, match="Wrong password"):
            await method(sealed_id, PASSWORD)


async def test_the_state_before_writing_gives_no_sheet_or_list(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """It holds only what was written to and must not pass for all devices."""
    jobs, entry_id, own_id, _ = await _own_and_sealed(hass, gateway)
    undo_id = await _undo_id(jobs, await _check(jobs, entry_id, own_id, PASSWORD))
    for method in (jobs.async_gateway_sheet, jobs.async_gateway_csv):
        with pytest.raises(BackupFileError, match="only the devices"):
            await method(undo_id, KEY_PASSWORD)


async def test_nothing_is_deleted_or_uploaded_while_the_password_changes(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """A file that goes or comes in between would miss the new password."""
    jobs, _, own_id, sealed_id = await _own_and_sealed(hass, gateway)
    data = jobs.store.read(own_id)
    jobs._rekeying = True
    with pytest.raises(JobError, match="Nothing can be deleted"):
        await jobs.async_delete(sealed_id)
    with pytest.raises(BackupFileError, match="already running"):
        await jobs.async_import(data, "gateway.opusgw")
    jobs._rekeying = False
    await jobs.async_delete(sealed_id)
    assert sealed_id not in {b["id"] for b in jobs.store.describe_all()}
