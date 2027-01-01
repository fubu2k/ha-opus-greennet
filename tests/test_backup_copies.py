"""Encrypted backups are copied to a network storage, and nothing else is."""

from __future__ import annotations

import asyncio
import errno
import hashlib
import json
import os
import threading
from collections.abc import AsyncIterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from aiohasupervisor import SupervisorError
from aiohasupervisor.models.mounts import MountsInfo
from homeassistant.auth.models import User
from homeassistant.components import persistent_notification
from homeassistant.core import HomeAssistant, is_callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from custom_components.opus_greennet.config_backup import (
    copies,
    keys,
    storage,
    store,
)
from custom_components.opus_greennet.config_backup import (
    manager as manager_module,
)
from custom_components.opus_greennet.config_backup.errors import JobError
from custom_components.opus_greennet.config_backup.history import (
    Choice,
    async_history,
)
from custom_components.opus_greennet.config_backup.manager import BackupManager
from custom_components.opus_greennet.config_backup.store import (
    FOLDER,
    SAFETY,
    SEALED,
    UPLOADED,
    BackupFileError,
    encrypt,
    kind_of,
    parse_gateway_backup,
    parse_ha_backup,
    seal_ha,
)
from custom_components.opus_greennet.config_backup.texts import set_language
from tests.fake_gateway import FakeGateway
from tests.ha_helpers import setup_bridge, wait_until
from tests.test_backup_api import Login, login, manager
from tests.test_config_backup import MINIMAL, _finish, admin

__all__ = ["admin", "login", "manager"]

PASSWORD = "korrekt-pferd-batterie"
NEW_PASSWORD = "ganz-anderes-kennwort"
NAS = "nas"


def _mount(name: str, usage: str = "share", **fields: Any) -> dict[str, Any]:
    return {
        "name": name,
        "usage": usage,
        "type": "cifs",
        "server": "nas.invalid",
        "share": "backups",
        "state": "active",
        "read_only": False,
        "user_path": f"/share/{name}",
        **fields,
    }


class _Nas:
    """A made-up storage, with the Supervisor that knows it."""

    def __init__(self, share: Path) -> None:
        self.share = share
        self.mounts = [_mount(NAS)]
        self.connected = True
        self.error: Exception | None = None
        (share / NAS).mkdir(parents=True)

    @property
    def folder(self) -> Path:
        return self.share / NAS / FOLDER

    @property
    def files(self) -> list[str]:
        if not self.folder.exists():
            return []
        return sorted(path.name for path in self.folder.iterdir())

    async def info(self) -> MountsInfo:
        if self.error:
            raise self.error
        return MountsInfo.from_dict(
            {"default_backup_mount": None, "mounts": self.mounts}
        )


@pytest.fixture(autouse=True)
def _english() -> None:
    set_language("en")


@pytest.fixture(autouse=True)
def _quick_scrypt(monkeypatch: pytest.MonkeyPatch) -> None:
    def quick(password: str, salt: bytes) -> bytes:
        return hashlib.scrypt(password.encode(), salt=salt, n=2**4, r=8, p=1, dklen=32)

    monkeypatch.setattr(keys, "password_key", quick)
    monkeypatch.setattr(store, "password_key", quick)


@pytest.fixture
def nas(hass: HomeAssistant, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _Nas:
    """Set up a storage; whether it is mounted is the only thing made up."""
    nas = _Nas(tmp_path / "share")
    hass.config.components.add("hassio")
    monkeypatch.setattr(storage, "SHARE", nas.share)
    monkeypatch.setattr(storage, "_is_local", lambda _: not nas.connected)
    monkeypatch.setattr(
        "homeassistant.components.hassio.get_supervisor_client",
        lambda _: SimpleNamespace(mounts=nas),
    )
    return nas


@pytest.fixture
async def ready(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
    nas: _Nas,
) -> AsyncIterator[BackupManager]:
    """A gateway, a password, and the storage chosen."""
    await setup_bridge(hass, gateway)
    manager = BackupManager(hass)  # noqa: F811
    await manager.async_key_set(PASSWORD)
    await manager.copies.async_set(NAS)
    await _copied(manager)
    yield manager
    manager.copies.async_stop()
    manager.automatic.async_stop()


async def _copied(manager: BackupManager) -> dict[str, Any]:  # noqa: F811
    """Wait for the copies and return what the page shows."""
    if (task := manager.copies._task) is not None:
        await asyncio.wait({task}, timeout=20)
    return await manager.copies.async_info()


async def _home_backup(manager: BackupManager, admin: User) -> str:  # noqa: F811
    manager.async_create(admin, everything=False)
    job = await _finish(manager)
    assert job["state"] == "done", job
    await _copied(manager)
    backup_id: str = job["result"]["backup_id"]
    return backup_id


async def _gateway_backup(manager: BackupManager) -> str:  # noqa: F811
    entry_id = manager.gateways()[0]["entry_id"]
    manager.async_gateway_create(
        entry_id, await manager.async_backup_key(), radio=False
    )
    job = await _finish(manager)
    assert job["state"] == "done", job
    await _copied(manager)
    backup_id: str = job["result"]["backup_id"]
    return backup_id


async def _automatic(manager: BackupManager, day: int, month: int = 12) -> str:  # noqa: F811
    """Store an automatic backup that was made on another day."""
    sealing = await manager.async_backup_key()
    backup_id = f"gateway-2026{month:02}{day:02}-053000-00{day:02}-auto"
    data = keys.seal(json.dumps({"day": day}).encode(), sealing)
    manager.store.folder.mkdir(exist_ok=True)
    manager.store.path(backup_id).write_bytes(data)
    known = (await manager.automatic._async_load())["gateways"].setdefault(
        "entry", {"backup_id": backup_id, "made": []}
    )
    known["made"].append(backup_id)
    return backup_id


def _notices(hass: HomeAssistant) -> list[str]:
    found = persistent_notification._async_get_or_create_notifications(hass)
    return [notice["message"] for notice in found.values()]


# -- backups of Home Assistant are encrypted ---------------------------------------


async def test_a_backup_of_home_assistant_is_encrypted_once_there_is_a_password(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
) -> None:
    """One from before stays plain and readable, the new one needs the password."""
    entry = await setup_bridge(hass, gateway)
    manager = BackupManager(hass)  # noqa: F811
    plain_id = await _home_backup(manager, admin)
    await manager.async_key_set(PASSWORD)
    sealed_id = await _home_backup(manager, admin)

    assert SEALED not in plain_id and sealed_id.endswith(SEALED)
    assert manager.store.path(sealed_id).suffix == ".ohap"
    data = manager.store.read(sealed_id)
    assert kind_of(data) == "ha"
    assert entry.title.encode() in manager.store.read(plain_id)
    assert entry.title.encode() not in data and b"entities" not in data

    listed = {b["id"]: b for b in (await manager.async_info())["backups"]}
    assert listed[plain_id]["encryption"] is None
    assert listed[sealed_id]["encryption"] == "key"
    assert "counts" not in listed[sealed_id]

    assert (await manager.async_show(plain_id))["contents"]
    shown = await manager.async_show(sealed_id, PASSWORD)
    assert shown["contents"] and shown["details"]["counts"]["devices"] >= 0
    with pytest.raises(BackupFileError, match="Enter the password"):
        await manager.async_show(sealed_id)
    with pytest.raises(BackupFileError, match="Wrong password"):
        await manager.async_show(sealed_id, "falsches-kennwort")

    for password, state in ((PASSWORD, "done"), (None, "failed")):
        manager.async_compare(admin, sealed_id, password)
        assert (await _finish(manager))["state"] == state

    result = await async_history(
        manager, (Choice(plain_id), Choice(sealed_id, PASSWORD))
    )
    assert result["kind"] == "ha" and result["groups"] == []
    with pytest.raises(JobError, match="Enter the password"):
        await async_history(manager, (Choice(plain_id), Choice(sealed_id)))


async def test_a_restore_asks_for_the_password_only_once(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
) -> None:
    """The check has read the backup; what is saved before writing is encrypted."""
    entry = await setup_bridge(hass, gateway)
    manager = BackupManager(hass)  # noqa: F811
    await manager.async_key_set(PASSWORD)
    hass.config_entries.async_update_entry(entry, title="Mine")
    backup_id = await _home_backup(manager, admin)
    hass.config_entries.async_update_entry(entry, title="Other")

    async def check() -> str:
        check_id = manager.async_restore(
            admin, backup_id, apply=False, overwrite=True, password=PASSWORD
        )
        job = await _finish(manager)
        assert job["state"] == "done", job
        assert job["result"]["ha_version"]
        return check_id

    def restore(check_id: str) -> None:
        manager.async_restore(
            admin, backup_id, apply=True, overwrite=True, check_id=check_id
        )

    # Another file under the same name is not what was checked.
    check_id = await check()
    data = manager.store.read(backup_id)
    manager.store.path(backup_id).write_bytes(data + b"x")
    restore(check_id)
    job = await _finish(manager)
    assert job["state"] == "failed" and "changed since the check" in job["error"]
    manager.store.path(backup_id).write_bytes(data)

    restore(await check())
    job = await _finish(manager)
    assert job["state"] == "done", job
    assert entry.title == "Mine"
    undo_id = job["result"]["undo_id"]
    assert undo_id.endswith(f"{SEALED}{SAFETY}")
    before = parse_ha_backup(manager.store.read(undo_id), PASSWORD)
    assert before["gateways"][0]["title"] == "Other"


async def test_an_unreadable_key_never_leads_to_a_plain_backup(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
) -> None:
    """Rather no backup than one that is unexpectedly readable."""
    await setup_bridge(hass, gateway)
    manager = BackupManager(hass)  # noqa: F811
    with patch.object(
        manager.keys, "async_get", AsyncMock(side_effect=keys.KeyUnreadableError)
    ):
        manager.async_create(admin, everything=False)
        job = await _finish(manager)
    assert job["state"] == "failed" and "key" in job["error"]
    assert manager.store.describe_all() == []


async def test_an_encrypted_backup_can_be_uploaded(tmp_path: Path) -> None:
    """Kind, date and marks come from the file name, as for a gateway backup."""
    sealing = keys.create_key(PASSWORD)
    files = store.BackupStore(tmp_path / "files")
    data = seal_ha(json.dumps(MINIMAL).encode(), sealing)
    name = f"opus-ha-20260102-030405-abcd{SEALED}{SAFETY}.ohap"
    backup_id = files.import_file(data, name.replace(SAFETY, ""))
    assert backup_id.startswith("ha-20260102-030405-")
    assert backup_id.endswith(SEALED)
    # One from before writing is always marked as uploaded, with the time of
    # the upload: an undo does more than a restore.
    backup_id = files.import_file(data, name)
    assert not backup_id.startswith("ha-20260102-")
    assert backup_id.endswith(f"{SEALED}{SAFETY}{UPLOADED}")
    assert parse_ha_backup(files.read(backup_id), PASSWORD)["areas"] == []
    assert files.import_file(data).endswith(f"{SEALED}-upload")
    with pytest.raises(BackupFileError, match="damaged"):
        files.import_file(data[:100])
    # A gateway backup in disguise does not open as one of Home Assistant.
    fake = store.HA_MAGIC + keys.seal(b"\x00", sealing)
    with pytest.raises(BackupFileError, match="JSON"):
        parse_ha_backup(files.read(files.import_file(fake)), PASSWORD)
    # Plain text never gets a name that promises encryption.
    with pytest.raises(ValueError, match="another kind"):
        files.replace(backup_id, b"{}")
    with pytest.raises(BackupFileError, match="Unknown"):
        files.path(f"gateway-20260102-030405-abcd{SEALED}")


# -- which storages can be chosen ---------------------------------------------------


async def test_only_writable_shares_can_be_chosen(
    hass: HomeAssistant,
    admin: User,  # noqa: F811
    nas: _Nas,
) -> None:
    """The others are listed with what they are; addresses are not."""
    disk = {
        "name": "usb",
        "usage": "share",
        "type": "disk",
        "uuid": "1",
        "state": "active",
        "read_only": False,
        "user_path": "/share/usb",
    }
    nas.mounts += [
        _mount("ha_backup", "backup"),
        _mount("films", "media"),
        _mount("archive", read_only=True),
        _mount("../config"),
        disk,
    ]
    manager = BackupManager(hass)  # noqa: F811
    found = await manager.copies.async_options()
    assert {s["name"]: s["usable"] for s in found} == {
        NAS: True,
        "ha_backup": False,
        "films": False,
        "archive": False,
    }
    assert "nas.invalid" not in str(found)
    for name in ("ha_backup", "films", "archive", "../config", "usb", "gone"):
        with pytest.raises(JobError, match="not set up any more"):
            await manager.copies.async_set(name)
    nas.error = SupervisorError("down")
    with pytest.raises(JobError, match="does not tell"):
        await manager.copies.async_options()
    assert (await manager.copies.async_info())["storage"] is None


async def test_without_a_supervisor_there_is_nothing_to_choose(
    hass: HomeAssistant,
    admin: User,  # noqa: F811
) -> None:
    manager = BackupManager(hass)  # noqa: F811
    assert await manager.copies.async_options() == []
    info = await manager.copies.async_info()
    assert info["supported"] is False and info["storage"] is None
    with pytest.raises(JobError):
        await manager.copies.async_set(NAS)
    with pytest.raises(JobError, match="No network storage is chosen"):
        await manager.copies.async_list()
    manager.copies.async_soon()
    assert manager.copies._task is None


async def test_a_storage_that_is_not_mounted_is_refused(
    hass: HomeAssistant,
    admin: User,  # noqa: F811
    nas: _Nas,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Here with the real check: the folder is on the same disk as its parent."""
    monkeypatch.undo()
    monkeypatch.setattr(storage, "SHARE", nas.share)
    for work in (
        lambda: storage.probe(NAS),
        lambda: storage.listing(NAS),
        lambda: storage.write(NAS, "x.ogwp", b"x", None),
    ):
        with pytest.raises(storage.StorageError, match="not connected"):
            work()
    assert list((nas.share / NAS).iterdir()) == []
    with pytest.raises(storage.StorageError, match="cannot be used: No such file"):
        storage.probe("gone")
    with pytest.raises(storage.StorageError, match="Unknown"):
        storage.probe("..")
    (nas.share / "link").symlink_to(nas.share / NAS)
    with pytest.raises(storage.StorageError):
        storage.probe("link")


# -- copying ---------------------------------------------------------------------


async def test_every_encrypted_backup_is_copied_and_no_plain_one(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
    nas: _Nas,
) -> None:
    """Those from before choosing the storage as well."""
    await setup_bridge(hass, gateway)
    manager = BackupManager(hass)  # noqa: F811
    plain_id = await _home_backup(manager, admin)
    own = manager.store.write("gateway", encrypt(b"old format", PASSWORD))
    await manager.async_key_set(PASSWORD)
    first = await _gateway_backup(manager)
    assert nas.files == []
    await manager.copies.async_set(NAS)
    info = await _copied(manager)
    assert (info["missing"], info["error"], info["running"]) == (0, None, False)
    second = await _home_backup(manager, admin)

    names = {manager.store.path(i).name for i in (own, first, second)}
    assert set(nas.files) == names
    assert manager.store.path(plain_id).name not in names
    for name in names:
        copy = nas.folder / name
        assert copy.read_bytes() == (manager.store.folder / name).read_bytes()
        assert copy.stat().st_mode & 0o077 == 0
    # The ID of the gateway is its password: it is neither in a name nor in the notes.
    noted = Path(manager.copies._store.path).read_text()
    assert gateway.eurid.lower() not in (str(names) + noted).lower()
    assert _notices(hass) == []


async def test_a_plain_file_with_the_name_of_an_encrypted_one_is_not_copied(
    ready: BackupManager, nas: _Nas
) -> None:
    """The content counts, not the name."""
    ready.store.folder.mkdir()
    for name in (
        "gateway-20260101-000000-abcd.ogwp",
        f"ha-20260101-000000-abcd{SEALED}.ohap",
    ):
        (ready.store.folder / name).write_text('{"secret": 1}')
    ready.copies.async_soon()
    info = await _copied(ready)
    assert info["error"].count("not encrypted") == 2
    assert nas.files == []


async def test_a_storage_that_is_off_is_made_up_for(
    hass: HomeAssistant,
    ready: BackupManager,
    admin: User,  # noqa: F811
    nas: _Nas,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The backup counts, nothing lands in the empty folder, and it says so once."""
    nas.connected = False
    caplog.clear()
    with patch.object(copies, "async_call_later") as later:
        backup_id = await _home_backup(ready, admin)
        assert ready.store.exists(backup_id)
        assert ready.job is not None and ready.job["state"] == "done"
        # No folder either: this one is on the disk of Home Assistant.
        assert nas.files == []
        info = await ready.copies.async_info()
        assert info["missing"] == 1 and "not connected" in info["error"]
        (text,) = _notices(hass)
        assert "nas" in text and "Nothing was changed" in text
        # Closed by the user: the same reason does not bring it back.
        persistent_notification.async_dismiss(hass, copies.NOTIFICATION)
        for _ in range(3):
            later.call_args.args[2](None)
            await _copied(ready)
        assert _notices(hass) == []
        assert caplog.text.count("could not be copied") == 1
        assert [c.args[1] for c in later.call_args_list] == [300, 1800, 3600, 3600]

        nas.error = SupervisorError("down")
        later.call_args.args[2](None)
        await _copied(ready)
        assert len(_notices(hass)) == 1

        nas.error, nas.connected = None, True
        later.call_args.args[2](None)
        info = await _copied(ready)
    assert (info["missing"], info["error"]) == (0, None)
    assert nas.files == [ready.store.path(backup_id).name]
    assert _notices(hass) == []


@pytest.mark.parametrize(
    ("state", "text"),
    [
        ("failed", "could not connect it"),
        ("inactive", "reported it as not connected"),
        ("deactivating", "reported it as not connected"),
        ("activating", "just connecting it"),
        ("reloading", "just connecting it"),
        ("active", "itself reported it as connected"),
        ("maintenance", None),
        (None, None),
    ],
)
async def test_what_home_assistant_tells_about_the_storage_is_shown(
    ready: BackupManager,
    nas: _Nas,
    caplog: pytest.LogCaptureFixture,
    state: str | None,
    text: str | None,
) -> None:
    """On the card, in the log and in a dialog, next to the reason itself."""
    nas.connected = False
    nas.mounts = [_mount("other", state="failed"), _mount(NAS, state=state)]
    caplog.clear()
    with patch.object(copies, "async_call_later"):
        ready.copies.async_soon()
        info = await _copied(ready)
    assert info["error"] == "The network storage is not connected."
    with pytest.raises(JobError) as refused:
        await ready.copies.async_list()
    told = info["storage_state"]
    if text is None:
        assert told is None
        assert str(refused.value) == info["error"]
    else:
        assert text in told
        assert str(refused.value) == f"{info['error']} {told}"
        assert told in caplog.text
    assert "nas.invalid" not in str(info) + caplog.text

    nas.connected = True
    ready.copies.async_soon()
    info = await _copied(ready)
    assert (info["error"], info["storage_state"]) == (None, None)


async def test_another_state_alone_is_no_news(
    hass: HomeAssistant,
    ready: BackupManager,
    nas: _Nas,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The card follows it, but a notification that was closed stays closed."""
    nas.connected = False
    nas.mounts = [_mount(NAS, state="activating")]
    caplog.clear()
    with patch.object(copies, "async_call_later"):
        ready.copies.async_soon()
        await _copied(ready)
        assert len(_notices(hass)) == 1
        persistent_notification.async_dismiss(hass, copies.NOTIFICATION)
        nas.mounts = [_mount(NAS, state="failed")]
        ready.copies.async_soon()
        info = await _copied(ready)
    assert "could not connect it" in info["storage_state"]
    assert _notices(hass) == []
    assert caplog.text.count("could not be copied") == 1


async def test_the_reason_stays_if_the_state_cannot_be_asked(
    ready: BackupManager, nas: _Nas, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The Supervisor stops answering between the two questions."""

    def off(_: str) -> dict[str, int]:
        nas.error = SupervisorError("down")
        raise storage.StorageAwayError("away")

    monkeypatch.setattr(storage, "listing", off)
    with pytest.raises(JobError, match="^away$"):
        await ready.copies.async_list()


async def test_a_full_storage_is_not_called_disconnected(
    ready: BackupManager, nas: _Nas, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It answers, so its connection is not the question."""
    nas.mounts = [_mount(NAS, state="failed")]

    def full(_: str) -> dict[str, int]:
        raise storage.StorageFileError("full")

    monkeypatch.setattr(storage, "listing", full)
    with patch.object(copies, "async_call_later"):
        ready.copies.async_soon()
        info = await _copied(ready)
    assert (info["error"], info["storage_state"]) == ("full", None)


async def test_a_failure_right_after_the_start_is_not_announced(
    hass: HomeAssistant, ready: BackupManager, nas: _Nas
) -> None:
    """The network can follow later. The choice survives the restart."""
    nas.connected = False
    again = BackupManager(hass)
    with patch.object(copies, "async_call_later") as later:
        with patch.object(copies, "async_at_started", lambda hass, call: call(hass)):
            await again.copies.async_start()
        assert (await _copied(again))["storage"] == NAS
        assert again.copies._error and _notices(hass) == []
        later.call_args.args[2](None)
        await _copied(again)
        assert len(_notices(hass)) == 1


async def test_a_damaged_copy_is_noticed_and_removed(
    ready: BackupManager, nas: _Nas, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The storage says yes, but what it holds is something else."""
    real = storage._read

    def damaged(folder: int, file: str) -> bytes | None:
        data = real(folder, file)
        return data and data[:-1]

    monkeypatch.setattr(storage, "_read", damaged)
    await _gateway_backup(ready)
    info = await ready.copies.async_info()
    assert "damaged" in info["error"] and info["missing"] == 1
    assert nas.files == []
    monkeypatch.setattr(storage, "_read", real)
    ready.copies.async_soon()
    assert (await _copied(ready))["missing"] == 0


@pytest.mark.parametrize("name", ["fsync", "replace", "mkdir"])
async def test_a_full_or_refusing_storage_leaves_nothing_behind(
    ready: BackupManager, nas: _Nas, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    """A failure is told without a path."""

    def full(*_: Any, **__: Any) -> None:
        raise OSError(errno.ENOSPC, "No space left on device", "/share/nas/x")

    nas.folder.rmdir()
    ready.store.folder.mkdir()
    backup_id = await _automatic(ready, 1)
    with monkeypatch.context() as patched:
        patched.setattr(storage.os, name, full)
        ready.copies.async_soon()
        info = await _copied(ready)
    assert info["error"].endswith("No space left on device")
    assert nas.files == []
    ready.copies.async_soon()
    await _copied(ready)
    assert nas.files == [f"{backup_id}.ogwp"]


async def test_files_of_others_are_never_touched(
    ready: BackupManager, nas: _Nas, tmp_path: Path
) -> None:
    """Neither one with the same name nor what a link points to."""
    first, second = await _automatic(ready, 1), await _automatic(ready, 2)
    (nas.folder / f"{first}.ogwp").write_bytes(b"of another installation")
    secret = tmp_path / "secret"
    secret.write_bytes(b"untouched")
    (nas.folder / f"{second}.ogwp").symlink_to(secret)
    (nas.folder / "notes.txt").write_text("mine")
    ready.copies.async_soon()
    info = await _copied(ready)
    assert info["error"].count("another file") == 2
    assert (nas.folder / f"{first}.ogwp").read_bytes() == b"of another installation"
    assert secret.read_bytes() == b"untouched"
    with pytest.raises(JobError, match="another file"):
        ready.store.delete(second)
        await ready.copies.async_fetch(second)
    assert "notes.txt" in nas.files


async def test_a_copy_that_is_gone_or_cut_off_is_noticed(
    ready: BackupManager, nas: _Nas
) -> None:
    """A copy that vanished is made again; a changed one is reported."""
    backup_id = await _gateway_backup(ready)
    copy = nas.folder / f"{backup_id}.ogwp"
    data = copy.read_bytes()
    copy.unlink()
    ready.copies.async_soon()
    await _copied(ready)
    assert copy.read_bytes() == data
    copy.write_bytes(data[:50])
    ready.copies.async_soon()
    assert "another file" in (await _copied(ready))["error"]


async def test_an_interrupted_copy_is_completed(
    ready: BackupManager, nas: _Nas
) -> None:
    """A rest is replaced, and a copy that was never noted counts as ours."""
    first, second = await _automatic(ready, 1), await _automatic(ready, 2)
    (nas.folder / f"{first}.ogwp.part").write_bytes(b"half")
    whole = ready.store.read(second)
    (nas.folder / f"{second}.ogwp").write_bytes(whole)
    ready.copies.async_soon()
    assert (await _copied(ready))["error"] is None
    assert nas.files == [f"{first}.ogwp", f"{second}.ogwp"]
    assert ready.copies._copies(NAS)[second]["content"] == storage.content_digest(whole)


async def test_a_new_password_reaches_the_copies(
    ready: BackupManager,
    admin: User,  # noqa: F811
    nas: _Nas,
) -> None:
    """Both kinds; one that is only there keeps the old password."""
    home_id, gateway_id = await _home_backup(ready, admin), await _gateway_backup(ready)
    gone_id = await _gateway_backup(ready)
    await ready.async_delete(gone_id)
    result = await ready.async_key_change(PASSWORD, NEW_PASSWORD)
    assert result == {"changed": 2, "kept": 0}
    assert (await _copied(ready))["error"] is None
    assert parse_ha_backup((nas.folder / f"{home_id}.ohap").read_bytes(), NEW_PASSWORD)
    copy = (nas.folder / f"{gateway_id}.ogwp").read_bytes()
    assert parse_gateway_backup(copy, NEW_PASSWORD)["devices"] is not None
    copy = (nas.folder / f"{gone_id}.ogwp").read_bytes()
    assert parse_gateway_backup(copy, PASSWORD)["devices"] is not None


async def test_a_thread_that_hangs_is_not_joined_by_others(
    ready: BackupManager, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The page answers although the storage does not."""
    release = threading.Event()
    calls = 0

    def hang(_: str) -> dict[str, int]:
        nonlocal calls
        calls += 1
        release.wait(20)
        return {}

    monkeypatch.setattr(copies, "PATIENCE", 0.05)
    monkeypatch.setattr(storage, "listing", hang)
    try:
        for _ in range(3):
            with pytest.raises(JobError, match="does not answer"):
                await ready.copies.async_list()
        assert calls == 1
        assert (await ready.async_info())["storage_copies"]["storage"] == NAS
    finally:
        release.set()
    assert ready.copies._thread is not None
    await asyncio.wait({ready.copies._thread})
    assert await ready.copies.async_list() == []


async def test_switching_off_stops_copying(
    hass: HomeAssistant, ready: BackupManager, nas: _Nas
) -> None:
    """What was copied stays there, and the notification goes."""
    first = await _gateway_backup(ready)
    nas.connected = False
    await _gateway_backup(ready)
    assert len(_notices(hass)) == 1
    await ready.copies.async_set(None)
    assert _notices(hass) == [] and ready.copies._stop_retry is None
    nas.connected = True
    await _gateway_backup(ready)
    assert nas.files == [f"{first}.ogwp"]


async def test_switching_off_does_not_wait_for_the_remaining_files(
    ready: BackupManager, nas: _Nas, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only the file it is at is still written."""
    for day in (1, 2, 3):
        await _automatic(ready, day)
    begun, release = threading.Event(), threading.Event()
    real = storage.write

    def slow(*args: Any) -> str:
        begun.set()
        release.wait(20)
        return real(*args)

    monkeypatch.setattr(storage, "write", slow)
    ready.copies.async_soon()
    await asyncio.get_running_loop().run_in_executor(None, begun.wait, 20)
    try:
        await asyncio.wait_for(ready.copies.async_set(None), 5)
    finally:
        release.set()
    info = await _copied(ready)
    assert (info["storage"], info["error"]) == (None, None)
    assert len(nas.files) == 1


async def test_without_a_supervisor_nothing_is_tried(
    hass: HomeAssistant, ready: BackupManager
) -> None:
    """The settings can come from an installation that had one."""
    hass.config.components.remove("hassio")
    await _gateway_backup(ready)
    info = await _copied(ready)
    assert (info["supported"], info["error"]) == (False, None)
    assert _notices(hass) == []


async def test_a_copy_with_a_newer_password_is_still_ours(
    ready: BackupManager, nas: _Nas
) -> None:
    """Home Assistant itself was set back to a state before the password change."""
    first, second = [await _gateway_backup(ready) for _ in range(2)]
    before = {i: ready.store.read(i) for i in (first, second)}
    notes = json.loads(json.dumps(ready.copies._data))
    key = await ready.keys.async_get()
    assert key is not None
    await ready.async_key_change(PASSWORD, NEW_PASSWORD)
    await _copied(ready)
    assert (nas.folder / f"{first}.ogwp").read_bytes() != before[first]

    ready.copies._data = notes
    await ready.keys.async_set(key)
    ready.store.path(first).write_bytes(before[first])
    ready.store.delete(second)
    await ready.copies.async_fetch(second)
    info = await _copied(ready)
    assert (info["missing"], info["error"]) == (0, None)
    # The copy keeps the newer password: it may be the only one still known.
    copy = (nas.folder / f"{first}.ogwp").read_bytes()
    assert copy != before[first] and parse_gateway_backup(copy, NEW_PASSWORD)
    assert parse_gateway_backup(ready.store.read(second), NEW_PASSWORD)
    # A later change of the password reaches it again.
    await ready.async_key_change(PASSWORD, "noch-ein-kennwort")
    await _copied(ready)
    assert (nas.folder / f"{first}.ogwp").read_bytes() == ready.store.read(first)


async def test_a_folder_with_the_name_of_a_backup_stops_nothing(
    ready: BackupManager, nas: _Nas
) -> None:
    """It is not ours, and no handle of it stays open."""
    ids = [await _automatic(ready, day) for day in (1, 2, 3)]
    (nas.folder / f"{ids[0]}.ogwp").mkdir()
    (nas.folder / f"{ids[1]}.ogwp.part").mkdir()
    handles = []
    for _ in range(4):
        ready.copies.async_soon()
        info = await _copied(ready)
        handles.append(len(os.listdir("/proc/self/fd")))
    assert info["error"].count("another file") == 2
    assert f"{ids[2]}.ogwp" in nas.files
    assert handles[1:] == handles[:-1]
    ready.store.delete(ids[0])
    with pytest.raises(JobError, match="another file"):
        await ready.copies.async_fetch(ids[0])


async def test_copies_that_vanish_are_noticed_within_a_day(
    ready: BackupManager, nas: _Nas
) -> None:
    """Also when no new backup comes for weeks."""
    backup_id = await _gateway_backup(ready)
    with patch.object(copies, "async_track_time_interval") as track:
        await ready.copies.async_start()
    await _copied(ready)
    (nas.folder / f"{backup_id}.ogwp").unlink()
    assert (await ready.copies.async_info())["missing"] == 0
    look, every = track.call_args.args[1:]
    assert every.days == 1
    # Else Home Assistant would run it in a worker thread.
    assert is_callback(look)
    look(None)
    assert (await _copied(ready))["error"] is None
    assert nas.files == [f"{backup_id}.ogwp"]
    ready.copies.async_shutdown()
    track.return_value.assert_called_once()


async def test_an_encrypted_undo_is_known_by_its_content(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
) -> None:
    """Its name says nothing once the file was renamed outside of Home Assistant."""
    entry = await setup_bridge(hass, gateway)
    jobs = BackupManager(hass)
    await jobs.async_key_set(PASSWORD)
    backup_id = await _home_backup(jobs, admin)
    hass.config_entries.async_update_entry(entry, title="Other")

    async def restore(backup_id: str, overwrite: bool, **more: Any) -> dict[str, Any]:
        jobs.async_restore(admin, backup_id, overwrite=overwrite, **more)
        job = await _finish(jobs)
        assert job["state"] == "done", job
        result: dict[str, Any] = job["result"]
        return {**result, "id": job["id"]}

    check = await restore(backup_id, True, apply=False, password=PASSWORD)
    assert not check["undo"]
    done = await restore(backup_id, True, apply=True, check_id=check["id"])
    undo = jobs.store.read(done["undo_id"])
    renamed = await jobs.async_import(undo, "something.ohap")
    assert SAFETY not in renamed
    assert (await jobs.async_show(renamed, PASSWORD))["details"]["undo"]
    assert not (await jobs.async_show(backup_id, PASSWORD))["details"]["undo"]
    with patch.object(jobs, "_engine_args", wraps=jobs._engine_args) as args:
        check = await restore(renamed, False, apply=False, password=PASSWORD)
    assert check["undo"] and args.call_args.kwargs["overwrite"]
    jobs.copies.async_shutdown()
    jobs.automatic.async_stop()


async def test_files_that_do_not_belong_here_do_not_stop_the_list(
    ready: BackupManager,
) -> None:
    good = await _gateway_backup(ready)
    folder = ready.store.folder
    (folder / f"gateway-20260101-120000-abcd{SEALED}.ogwp").write_bytes(b"x")
    damaged = f"ha-20260101-120000-abcd{SEALED}"
    (folder / f"{damaged}.ohap").write_bytes(b"")
    found = {b["id"]: b for b in ready.store.describe_all()}
    assert set(found) == {good, damaged}
    assert "damaged" in found[damaged]["error"]


async def test_an_opened_backup_is_not_kept_after_its_check(
    ready: BackupManager,
    admin: User,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    backup_id = await _home_backup(ready, admin)

    async def check() -> None:
        ready.async_restore(
            admin, backup_id, apply=False, overwrite=False, password=PASSWORD
        )
        assert (await _finish(ready))["state"] == "done"

    await check()
    assert ready._checked is not None
    monkeypatch.setattr(manager_module, "CHECK_SECONDS", 0.05)
    await check()
    await asyncio.sleep(0.2)
    assert ready._checked is None
    monkeypatch.setattr(manager_module, "CHECK_SECONDS", 900)
    await check()
    await ready.async_delete(backup_id)
    assert ready._checked is None


async def test_unusable_notes_do_not_stop_the_page(
    hass: HomeAssistant, ready: BackupManager
) -> None:
    """Nothing is copied then until a storage is chosen again."""
    path = Path(ready.copies._store.path)
    path.write_text(json.dumps({"version": 1, "key": "x", "data": {"storage": 1}}))
    again = BackupManager(hass)
    assert (await again.copies.async_info())["storage"] is None
    notes = {"storage": NAS, "copies": {NAS: {"a": {"sha256": "1"}, "b": 2}, "x": 3}}
    path.write_text(json.dumps({"version": 1, "key": "x", "data": notes}))
    again = BackupManager(hass)
    assert (await again.copies.async_info())["storage"] == NAS
    assert again.copies._data["copies"] == {NAS: {}}
    path.write_text("{")
    again = BackupManager(hass)
    assert (await again.copies.async_info())["storage"] is None


async def test_an_unexpected_error_is_told(
    ready: BackupManager, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ready.copies, "_async_sync", AsyncMock(side_effect=KeyError))
    ready.copies.async_soon()
    assert "Unexpected error" in (await _copied(ready))["error"]


async def test_a_backup_that_vanishes_or_cannot_be_read_does_not_stop_the_others(
    ready: BackupManager, nas: _Nas
) -> None:
    ids = [await _automatic(ready, day) for day in (1, 2, 3)]
    real = ready.store.read

    def read(backup_id: str) -> bytes:
        if backup_id == ids[2]:
            raise BackupFileError("gone")
        if backup_id == ids[1]:
            raise OSError(errno.EIO, "Input/output error")
        return real(backup_id)

    with patch.object(ready.store, "read", read):
        ready.copies.async_soon()
        info = await _copied(ready)
    assert info["error"].endswith("Input/output error")
    assert nas.files == [f"{ids[0]}.ogwp"]


# -- tidying up ------------------------------------------------------------------


async def _limits(manager: BackupManager, last: int, months: int) -> None:  # noqa: F811
    (await manager.automatic._async_load()).update(keep_last=last, keep_months=months)


async def test_old_automatic_copies_go_and_nothing_else(
    ready: BackupManager, nas: _Nas
) -> None:
    """Only what is not here any more, by the same numbers as here."""
    await _limits(ready, 2, 0)
    by_hand = await _gateway_backup(ready)
    ids = [await _automatic(ready, day, month=1) for day in range(1, 6)]
    ready.copies.async_soon()
    await _copied(ready)
    assert len(nas.files) == 6
    foreign = "gateway-20250101-053000-ffff-auto.ogwp"
    (nas.folder / foreign).write_bytes(ready.store.read(ids[0]))

    # Tidied up here, or deleted by hand: only old ones go there as well.
    for backup_id in (by_hand, ids[0], ids[1], ids[4]):
        ready.store.delete(backup_id)
    ready.copies.async_soon()
    assert (await _copied(ready))["error"] is None
    left = [f"{i}.ogwp" for i in (*ids[2:], by_hand)]
    assert sorted(nas.files) == sorted([*left, foreign])


async def test_copies_of_a_gateway_that_lost_many_devices_stay(
    ready: BackupManager,  # noqa: F811
    nas: _Nas,
) -> None:
    """The fullest backup may only be left on the storage."""
    await _limits(ready, 1, 0)
    ids = [await _automatic(ready, day, month=1) for day in range(1, 4)]
    ready.copies.async_soon()
    await _copied(ready)
    known = (await ready.automatic._async_load())["gateways"]["entry"]
    known["fullest"] = {"backup_id": ids[2], "devices": 9, "short": True}
    for backup_id in ids[:2]:
        ready.store.delete(backup_id)
    ready.copies.async_soon()
    await _copied(ready)
    assert len(nas.files) == 3

    known["fullest"]["short"] = False
    ready.copies.async_soon()
    await _copied(ready)
    assert len(nas.files) == 1


async def test_a_copy_that_was_exchanged_is_not_removed(
    ready: BackupManager, nas: _Nas
) -> None:
    """It is told once and then left alone for good."""
    await _limits(ready, 1, 0)
    old, _ = await _automatic(ready, 1, month=1), await _automatic(ready, 2, month=1)
    ready.copies.async_soon()
    await _copied(ready)
    (nas.folder / f"{old}.ogwp").write_bytes(b"something else")
    ready.store.delete(old)
    ready.copies.async_soon()
    assert "another file" in (await _copied(ready))["error"]
    ready.copies.async_soon()
    assert (await _copied(ready))["error"] is None
    assert f"{old}.ogwp" in nas.files


async def test_incomplete_copies_never_take_the_place_of_complete_ones(
    ready: BackupManager, nas: _Nas
) -> None:
    await _limits(ready, 1, 0)
    ids = [await _automatic(ready, day, month=1) for day in (1, 2, 3)]
    known = (await ready.automatic._async_load())["gateways"]["entry"]
    known["incomplete"] = ids[1:]
    ready.copies.async_soon()
    await _copied(ready)
    for backup_id in ids:
        ready.store.delete(backup_id)
    ready.copies.async_soon()
    await _copied(ready)
    assert nas.files == [f"{ids[0]}.ogwp", f"{ids[2]}.ogwp"]
    # Removed there by the user: no longer noted here either.
    (nas.folder / f"{ids[0]}.ogwp").unlink()
    ready.copies.async_soon()
    await _copied(ready)
    assert list(ready.copies._copies(NAS)) == [ids[2]]


async def test_a_full_storage_is_still_tidied_up(
    ready: BackupManager, nas: _Nas, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Else nothing would ever make room for the next copy."""
    await _limits(ready, 1, 0)
    old, new = [await _automatic(ready, day, month=1) for day in (1, 2)]
    ready.copies.async_soon()
    await _copied(ready)
    ready.store.delete(old)
    newest = [await _automatic(ready, day, month=2) for day in (3, 4)]
    real = os.fsync

    def full(handle: int) -> None:
        there = Path(os.readlink(f"/proc/self/fd/{handle}")).parent == nas.folder
        if there and (nas.folder / f"{old}.ogwp").exists():
            raise OSError(errno.ENOSPC, "No space left on device")
        real(handle)

    monkeypatch.setattr(os, "fsync", full)
    ready.copies.async_soon()
    # Once, not for each file.
    assert (await _copied(ready))["error"].count("No space left") == 1
    assert nas.files == [f"{new}.ogwp"]
    ready.copies.async_soon()
    assert (await _copied(ready))["error"] is None
    assert nas.files == sorted(f"{i}.ogwp" for i in (new, *newest))


async def test_an_automatic_backup_copied_too_early_is_noted_later(
    ready: BackupManager, nas: _Nas
) -> None:
    """The file is there before it is noted as automatic."""
    old = await _automatic(ready, 1, month=1)
    known = (await ready.automatic._async_load())["gateways"].pop("entry")
    ready.copies.async_soon()
    await _copied(ready)
    assert ready.copies._copies(NAS)[old]["made"] is None
    (await ready.automatic._async_load())["gateways"]["entry"] = known
    ready.copies.async_soon()
    await _copied(ready)
    assert ready.copies._copies(NAS)[old]["made"] == ["entry", False]


# -- back from the storage -----------------------------------------------------------


async def test_no_new_password_while_a_backup_comes_back(
    hass: HomeAssistant,
    gateway: FakeGateway,
    manager: BackupManager,  # noqa: F811
) -> None:
    """The backup would keep the old one without being counted."""
    await setup_bridge(hass, gateway)
    await manager.async_key_set(PASSWORD)
    backup_id = await _gateway_backup(manager)
    data = manager.store.read(backup_id)
    manager.store.delete(backup_id)
    started, go_on = threading.Event(), threading.Event()
    adopt = manager.store.adopt

    def slow(*args: Any) -> Any:
        started.set()
        go_on.wait(5)
        return adopt(*args)

    with patch.object(manager.store, "adopt", slow):
        coming = hass.async_create_task(manager.async_adopt(backup_id, data))
        await wait_until(started.is_set)
        try:
            with pytest.raises(JobError, match="already running"):
                await manager.async_key_change(PASSWORD, f"{PASSWORD} new")
        finally:
            go_on.set()
            await coming
    await manager.async_key_change(PASSWORD, f"{PASSWORD} new")


async def test_a_backup_comes_back_under_its_own_name(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
    nas: _Nas,
    manager: BackupManager,  # noqa: F811
    login: Login,  # noqa: F811
) -> None:
    """Over the connection of the page, like after a total loss."""
    await setup_bridge(hass, gateway)
    await manager.async_key_set(PASSWORD)
    browser = await login(admin)
    async with browser.connect() as call:
        assert (await call("storages"))["result"][0]["name"] == NAS
        assert (await call("storage_set", storage=NAS))["success"]
        assert not (await call("storage_set", storage="x" * 65))["success"]
        home_id = await _home_backup(manager, admin)
        gateway_id = await _gateway_backup(manager)
        assert (await call("storage_list"))["result"] == []
        for backup_id in (home_id, gateway_id):
            manager.store.delete(backup_id)
        (nas.folder / "gateway-20261399-000000-abcd.ogwp").write_bytes(b"no such day")
        found = (await call("storage_list"))["result"]
        assert {b["id"]: b["kind"] for b in found} == {
            home_id: "ha",
            gateway_id: "gateway",
        }
        for backup_id in (home_id, gateway_id):
            assert (await call("storage_fetch", backup_id=backup_id))["success"]
        assert (await call("storage_list"))["result"] == []
        shown = await call("show", backup_id=home_id, password=PASSWORD)
        assert shown["result"]["contents"]
        assert (await manager.async_gateway_show(gateway_id, PASSWORD))["signed"]

        # Not twice, not a plain one, and nothing outside of the folder.
        for backup_id, text in (
            (home_id, "already here"),
            ("ha-20260101-000000-abcd", "Unknown"),
            ("../../config/secrets", "Unknown"),
            ("gateway-20260101-000000-abcd", "no longer on"),
        ):
            answer = await call("storage_fetch", backup_id=backup_id)
            assert text in answer["error"]["message"]
        # In step again on its own.
        info = await _copied(manager)
        assert (info["missing"], info["error"]) == (0, None)
        assert (await call("storage_copy"))["success"]
        assert (await _copied(manager))["error"] is None
    manager.copies.async_stop()


async def test_what_is_no_backup_does_not_come_back(
    ready: BackupManager, nas: _Nas
) -> None:
    """The storage is not trusted: neither plain text nor another kind of file."""
    names = {
        "gateway-20260101-000000-abcd": b'{"plain": 1}',
        f"ha-20260101-000000-abcd{SEALED}": keys.seal(
            b"{}", await ready.async_backup_key()
        ),
    }
    for backup_id, data in names.items():
        (nas.folder / ready.store.path(backup_id).name).write_bytes(data)
        with pytest.raises(BackupFileError, match="damaged"):
            await ready.copies.async_fetch(backup_id)
    pipe = "gateway-20260101-000000-aaaa"
    os.mkfifo(nas.folder / f"{pipe}.ogwp")
    with pytest.raises(JobError, match="another file"):
        await ready.copies.async_fetch(pipe)
    with patch.object(storage, "MAX_FILE_BYTES", 5):
        with pytest.raises(JobError, match="another file"):
            await ready.copies.async_fetch("gateway-20260101-000000-abcd")
    assert ready.store.describe_all() == []


async def test_an_exchanged_copy_does_not_come_back(
    ready: BackupManager, nas: _Nas
) -> None:
    """Another genuine backup under this name would open, but it is not this one."""
    first, second = [await _gateway_backup(ready) for _ in range(2)]
    ready.store.delete(second)
    (nas.folder / f"{second}.ogwp").write_bytes(ready.store.read(first))
    with pytest.raises(JobError, match="was changed"):
        await ready.copies.async_fetch(second)
    assert not ready.store.exists(second)


async def test_a_renamed_backup_tells_its_real_date(
    ready: BackupManager,
    admin: User,  # noqa: F811
) -> None:
    """The signature does not cover the name, so the content tells the date."""
    files = ready.store
    home, device = await _home_backup(ready, admin), await _gateway_backup(ready)
    renamed = {
        home: f"ha-20990101-000000-abcd{SEALED}",
        device: "gateway-20990101-000000-abcd",
    }
    for backup_id, other in renamed.items():
        files.path(other).write_bytes(files.read(backup_id))

    async def told(home_id: str, gateway_id: str) -> list[str | None]:
        shown = await ready.async_show(home_id, PASSWORD)
        opened = await ready.async_gateway_show(gateway_id, PASSWORD)
        return [shown["details"]["other_time"], opened["other_time"]]

    assert await told(home, device) == [None, None]
    assert all(await told(*renamed.values()))
    now = dt_util.now()
    # Named after its upload; what it holds can be much older.
    assert store.other_time("ha-20990101-000000-abcd-upload", now)
    assert store.other_time("ha-20991399-000000-abcd", now)
    assert store.created_time({"created_at": "2026-99-01T00:00:00"}) is None


async def test_a_copy_that_was_brought_back_is_still_tidied_up(
    ready: BackupManager, nas: _Nas
) -> None:
    """It stays here until it is deleted, and only then goes there as well."""
    await _limits(ready, 2, 0)
    old, new = [await _automatic(ready, day, month=1) for day in (1, 2)]
    ready.copies.async_soon()
    await _copied(ready)
    ready.store.delete(old)
    known = (await ready.automatic._async_load())["gateways"]["entry"]
    known["made"].remove(old)
    await ready.copies.async_fetch(old)
    assert (await _copied(ready))["error"] is None
    await _limits(ready, 1, 0)
    ready.copies.async_soon()
    await _copied(ready)
    assert f"{old}.ogwp" in nas.files
    ready.store.delete(old)
    ready.copies.async_soon()
    await _copied(ready)
    assert nas.files == [f"{new}.ogwp"]


async def test_a_full_disk_here_is_told(ready: BackupManager, nas: _Nas) -> None:
    backup_id = await _gateway_backup(ready)
    ready.store.delete(backup_id)
    failure = OSError(errno.ENOSPC, "No space left on device")
    with patch.object(store, "_write_whole", side_effect=failure):
        with pytest.raises(BackupFileError, match="cannot be stored"):
            await ready.copies.async_fetch(backup_id)


async def test_only_administrators_reach_the_storage(
    hass: HomeAssistant,
    nas: _Nas,
    manager: BackupManager,  # noqa: F811
    login: Login,  # noqa: F811
) -> None:
    user = await hass.auth.async_create_user("User", group_ids=["system-users"])
    async with (await login(user)).connect() as call:
        for name, fields in {
            "storages": {},
            "storage_set": {"storage": NAS},
            "storage_copy": {},
            "storage_list": {},
            "storage_fetch": {"backup_id": "x"},
        }.items():
            assert (await call(name, **fields))["error"]["code"] == "unauthorized"


def test_file_names_of_encrypted_backups() -> None:
    made = store.is_encrypted_name
    assert made("gateway-20260101-000000-abcd.ogwp")
    assert not made("gateway-20260101-000000-abcd.ohap")
    assert not made("ha-20260101-000000-abcd.json")
    assert not made("notes.txt")


async def test_a_damaged_backup_never_replaces_its_copy(
    ready: BackupManager, nas: _Nas
) -> None:
    """The copy may be the only good one left."""
    backup_id = await _gateway_backup(ready)
    file = ready.store.path(backup_id)
    good = (nas.folder / file.name).read_bytes()
    file.write_bytes(good[:-1])
    ready.copies.async_soon()
    info = await _copied(ready)
    assert info["error"] == f"{file.name} is damaged here and is not copied."
    assert (nas.folder / file.name).read_bytes() == good
    # Deleted here, the good one can be brought back.
    await ready.async_delete(backup_id)
    await ready.copies.async_fetch(backup_id)
    assert ready.store.is_intact(backup_id)


async def test_a_damaged_lock_never_replaces_its_copy(
    ready: BackupManager, nas: _Nas
) -> None:
    """The signature does not cover it, so this shows only when it is opened."""
    backup_id = await _gateway_backup(ready)
    file = ready.store.path(backup_id)
    good = (nas.folder / file.name).read_bytes()
    bad = bytearray(good)
    bad[keys.KEYS_BYTES] ^= 1
    file.write_bytes(bad)
    os.utime(file, ns=(1, 1))
    ready.copies.async_soon()
    assert (await _copied(ready))["missing"] == 0
    assert (nas.folder / file.name).read_bytes() == good
    file.write_bytes(good)
    ready.copies.async_soon()
    await _copied(ready)
    # A new password still gets there, and is not allowed for longer than that.
    await ready.async_key_change(PASSWORD, NEW_PASSWORD)
    await _copied(ready)
    fresh = (nas.folder / file.name).read_bytes()
    assert fresh == file.read_bytes() != good
    file.write_bytes(bad)
    ready.copies.async_soon()
    await _copied(ready)
    assert (nas.folder / file.name).read_bytes() == fresh


@pytest.mark.parametrize("after", ["encrypted_files", "read"])
async def test_a_password_changed_while_copying_reaches_the_copy(
    ready: BackupManager, nas: _Nas, monkeypatch: pytest.MonkeyPatch, after: str
) -> None:
    """What was listed or read before the change does not count as in step."""
    backup_id = await _gateway_backup(ready)
    file = ready.store.path(backup_id)
    if after == "read":
        (nas.folder / file.name).unlink()
    real, moment, changed = ready.async_executor, getattr(ready.store, after), []

    async def slow(target: Any, *args: Any, **kwargs: Any) -> Any:
        result = await real(target, *args, **kwargs)
        if not changed and target == moment:
            changed.append(True)
            await ready.async_key_change(PASSWORD, NEW_PASSWORD)
        return result

    monkeypatch.setattr(ready, "async_executor", slow)
    ready.copies.async_soon()
    info = await _copied(ready)
    assert (changed, info["missing"], info["error"]) == ([True], 0, None)
    assert parse_gateway_backup((nas.folder / file.name).read_bytes(), NEW_PASSWORD)


@pytest.mark.parametrize("changes", [None, "damaged"])
async def test_notes_of_an_older_version_let_the_copy_follow(
    hass: HomeAssistant, ready: BackupManager, nas: _Nas, changes: Any
) -> None:
    """The password was changed with that version while the storage was off."""
    backup_id = await _gateway_backup(ready)
    file = ready.store.path(backup_id)
    notes = json.loads(json.dumps(ready.copies._data))
    notes[copies.CHANGES] = changes
    del notes["copies"][NAS][backup_id][copies.CHANGES]
    nas.connected = False
    await ready.async_key_change(PASSWORD, NEW_PASSWORD)
    await _copied(ready)
    ready.copies.async_stop()
    nas.connected = True
    await ready.copies._store.async_save(notes)
    later = BackupManager(hass)
    await later.copies._async_load()
    later.copies.async_soon()
    await _copied(later)
    later.copies.async_stop()
    assert (nas.folder / file.name).read_bytes() == file.read_bytes()


async def test_a_new_password_keeps_settings_that_cannot_be_read(
    hass: HomeAssistant, ready: BackupManager
) -> None:
    """They may be readable again after the next start."""
    later = BackupManager(hass)
    with patch.object(
        later.copies._store, "async_load", side_effect=HomeAssistantError("disk")
    ):
        await later.copies._async_load()
    with patch.object(later.copies._store, "async_save") as save:
        await later.async_key_change(PASSWORD, NEW_PASSWORD)
    save.assert_not_called()
    again = BackupManager(hass)
    assert (await again.copies.async_info())["storage"] == NAS


async def test_a_password_changed_without_the_notes_reaches_the_copies(
    hass: HomeAssistant, ready: BackupManager, nas: _Nas
) -> None:
    """The count of changes is lost with a run that could not read the notes."""
    backup_id = await _gateway_backup(ready)
    file = ready.store.path(backup_id)
    ready.copies.async_soon()
    await _copied(ready)
    later = BackupManager(hass)
    with patch.object(
        later.copies._store, "async_load", side_effect=HomeAssistantError("disk")
    ):
        await later.copies._async_load()
    await later.async_key_change(PASSWORD, NEW_PASSWORD)
    again = BackupManager(hass)
    await again.copies._async_load()
    with patch.object(again.keys, "async_get", side_effect=keys.KeyUnreadableError):
        again.copies.async_soon()
        info = await _copied(again)
    # Not taken for a new password, nor for a damaged file here.
    assert info["missing"] == 1 and "cannot be read" in info["error"]
    assert parse_gateway_backup((nas.folder / file.name).read_bytes(), PASSWORD)
    again.copies.async_soon()
    info = await _copied(again)
    again.copies.async_stop()
    assert (info["missing"], info["error"]) == (0, None)
    assert (nas.folder / file.name).read_bytes() == file.read_bytes()


@pytest.mark.parametrize("noted", [copies.KEY, copies.CHANGES])
async def test_a_damaged_lock_never_reaches_the_copy_after_an_update(
    ready: BackupManager, nas: _Nas, noted: str
) -> None:
    """Notes from an older version do not tell that no password was changed."""
    backup_id = await _gateway_backup(ready)
    ready.copies.async_soon()
    await _copied(ready)
    file = ready.store.path(backup_id)
    good = file.read_bytes()
    del ready.copies._data["copies"][NAS][backup_id][noted]
    place = keys.KEYS_BYTES + 5
    file.write_bytes(good[:place] + bytes([good[place] ^ 1]) + good[place + 1 :])
    assert keys.is_intact(file.read_bytes())
    ready.copies.async_soon()
    info = await _copied(ready)
    told = noted == copies.CHANGES
    assert info["missing"] == told and ("locked key" in str(info["error"])) == told
    assert (nas.folder / file.name).read_bytes() == good


async def test_an_old_password_on_a_storage_without_notes_is_told(
    ready: BackupManager, nas: _Nas
) -> None:
    """Nothing tells which of the two passwords is the newer one."""
    backup_id = await _gateway_backup(ready)
    ready.copies._data["copies"].clear()
    await ready.async_executor(ready.store.relock_all, PASSWORD, NEW_PASSWORD)
    ready.copies.async_soon()
    info = await _copied(ready)
    assert info["missing"] == 1 and "has another password" in info["error"]
    copy = nas.folder / ready.store.path(backup_id).name
    assert parse_gateway_backup(copy.read_bytes(), PASSWORD)
    copy.unlink()
    ready.copies.async_soon()
    info = await _copied(ready)
    assert (info["missing"], info["error"]) == (0, None)
    assert parse_gateway_backup(copy.read_bytes(), NEW_PASSWORD)
