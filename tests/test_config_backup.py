"""Tests for the backup page (custom_components/opus_greennet/config_backup)."""

from __future__ import annotations

import asyncio
import json
import socket
import stat
from pathlib import Path
from typing import Any

import pytest
from homeassistant.auth import auth_manager_from_config
from homeassistant.auth.models import User
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import category_registry as cr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import floor_registry as fr
from homeassistant.helpers import label_registry as lr
from homeassistant.setup import async_setup_component

from custom_components.opus_greennet.config_backup import (
    DATA_MANAGER,
    async_setup_backup_page,
    store,
)
from custom_components.opus_greennet.config_backup.client import InternalClient
from custom_components.opus_greennet.config_backup.ha_engine import HAError
from custom_components.opus_greennet.config_backup.manager import (
    BackupManager,
    JobError,
)
from custom_components.opus_greennet.config_backup.store import (
    BackupFileError,
    BackupStore,
)
from tests.fake_gateway import FakeGateway, device_object
from tests.ha_helpers import setup_bridge, wait_for_entity

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "custom_components/opus_greennet/config_backup"
PASSWORD = "korrekt-pferd-batterie"
DEVICE = "0511A001"
DEVICE_KEY = "DEADBEEF"

MINIMAL = {
    "format": "ha-integration-backup",
    "format_version": 1,
    "integration": "opus_greennet",
    "gateways": [],
    "areas": [],
    "devices": [],
    "entities": [],
}


@pytest.mark.parametrize(
    ("copy", "original"),
    [
        ("ha_engine.py", "ha_integration_backup.py"),
        ("gateway_engine.py", "gateway_backup.py"),
    ],
)
def test_engines_match_the_stand_alone_tool(copy: str, original: str) -> None:
    """Both programs read and write the same files, so the code is the same."""
    assert (PACKAGE / copy).read_bytes() == (
        ROOT / "tools/ha_backup" / original
    ).read_bytes(), f"copy tools/ha_backup/{original} to config_backup/{copy}"


# -- files ---------------------------------------------------------------------


def test_encryption_needs_the_right_password_and_an_untouched_file() -> None:
    """A wrong password, a changed header and a changed body are all refused."""
    data = store.encrypt(b"geheim", PASSWORD)
    assert b"geheim" not in data
    assert store.decrypt(data, PASSWORD) == b"geheim"
    assert store.encrypt(b"geheim", PASSWORD) != data
    with pytest.raises(BackupFileError, match="Falsches Passwort"):
        store.decrypt(data, PASSWORD + "x")
    for index in (len(store.MAGIC), len(data) - 1):
        changed = bytearray(data)
        changed[index] ^= 1
        with pytest.raises(BackupFileError, match="Falsches Passwort"):
            store.decrypt(bytes(changed), PASSWORD)
    with pytest.raises(BackupFileError, match="keine verschlüsselte"):
        store.decrypt(data[:30], PASSWORD)
    with pytest.raises(BackupFileError, match="mindestens 12"):
        store.encrypt(b"geheim", "zu kurz")


@pytest.mark.parametrize(
    "backup_id",
    ["", "../secrets", "ha-20260101-000000-abcd/../x", "ha-20260101-000000-abcd\n"],
)
def test_only_backup_ids_become_paths(tmp_path: Path, backup_id: str) -> None:
    """Nothing outside the folder can be named."""
    with pytest.raises(BackupFileError, match="Unbekannte Sicherung"):
        BackupStore(tmp_path).path(backup_id)


def test_store_round_trip(tmp_path: Path) -> None:
    """Files are private, listed newest first and can be deleted."""
    files = BackupStore(tmp_path / "backups")
    assert files.describe_all() == []
    first = files.import_file(json.dumps(MINIMAL).encode())
    second = files.import_file(store.encrypt(b"{}", PASSWORD))
    assert stat.S_IMODE(files.path(first).stat().st_mode) == 0o600
    assert stat.S_IMODE(files.folder.stat().st_mode) == 0o700
    (files.folder / "fremd.json").write_text("{}")
    (files.folder / "ha-20250101-000000-abcd.json").write_text("kaputt")
    listed = files.describe_all()
    assert {b["id"] for b in listed[:2]} == {first, second}
    assert listed[2]["error"] == "Die Datei ist kein gültiges JSON."
    assert len(listed) == 3
    assert files.describe_all() == listed
    files.delete(first)
    for action in (files.delete, files.read):
        with pytest.raises(BackupFileError, match="nicht mehr"):
            action(first)


def test_symlinks_are_not_followed(tmp_path: Path) -> None:
    """A link in the folder never exposes another file."""
    files = BackupStore(tmp_path)
    secret = tmp_path / "secret"
    secret.write_text(json.dumps(MINIMAL))
    backup_id = "ha-20250101-000000-abcd"
    files.path(backup_id).symlink_to(secret)
    assert files.describe_all() == []
    with pytest.raises(BackupFileError, match="nicht lesbar"):
        files.read(backup_id)


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"kein json", "JSON"),
        (b"{}", "keine OPUS-Sicherung"),
        (json.dumps({**MINIMAL, "format_version": 2}).encode(), "neueren"),
        (json.dumps({**MINIMAL, "integration": "hue"}).encode(), "anderen"),
        (json.dumps({**MINIMAL, "areas": "x"}).encode(), "unvollständig"),
        (b"OGWB-DPAPI-1\nxx", "Windows"),
    ],
)
def test_import_refuses_other_files(tmp_path: Path, data: bytes, message: str) -> None:
    """Nothing is written for a file that is not a usable backup."""
    with pytest.raises(BackupFileError, match=message):
        BackupStore(tmp_path / "backups").import_file(data)
    assert not (tmp_path / "backups").exists()


# -- with a real Home Assistant core and a fake gateway --------------------------


async def test_no_page_without_the_frontend(hass: HomeAssistant) -> None:
    """The integration itself keeps working without a frontend."""
    await async_setup_backup_page(hass)
    assert DATA_MANAGER not in hass.data


async def _finish(manager: BackupManager) -> dict[str, Any]:
    async with asyncio.timeout(20):
        while manager.running:
            await asyncio.sleep(0.02)
    assert manager.job is not None
    return manager.job


@pytest.fixture
async def admin(hass: HomeAssistant) -> User:
    """Set up the ``config`` API and return an administrator."""
    hass.auth = await auth_manager_from_config(hass, [], [])
    for registry in (cr, fr, lr):
        await registry.async_load(hass, load_empty=True)
    with socket.create_server(("127.0.0.1", 0)) as free:
        port = free.getsockname()[1]
    assert await async_setup_component(
        hass, "http", {"http": {"server_host": "127.0.0.1", "server_port": port}}
    )
    assert await async_setup_component(hass, "websocket_api", {})
    assert await async_setup_component(hass, "config", {})
    return await hass.auth.async_create_user("Admin", group_ids=["system-admin"])


async def test_backup_delete_gateway_and_restore(
    hass: HomeAssistant, gateway: FakeGateway, admin: User
) -> None:
    """Names, entity IDs and areas come back after the gateway was added again."""
    gateway.devices = [device_object(DEVICE, "D2-01-0E", friendly_id="Licht")]
    entry = await setup_bridge(hass, gateway)
    unique_id = f"{gateway.eurid}_{DEVICE}_ch0"
    registry = er.async_get(hass)
    entity_id = next(
        e.entity_id
        for e in er.async_entries_for_config_entry(registry, entry.entry_id)
        if e.domain == "switch"
    )
    unique_id = registry.entities[entity_id].unique_id
    area = ar.async_get(hass).async_create("Werkstatt")
    registry.async_update_entity(
        entity_id, new_entity_id="switch.werkbank", name="Werkbank", area_id=area.id
    )

    manager = BackupManager(hass)
    manager.async_create(admin, everything=False)
    with pytest.raises(JobError, match="läuft schon"):
        manager.async_create(admin, everything=False)
    job = await _finish(manager)
    assert job["state"] == "done", job
    backup_id = job["result"]["backup_id"]

    with pytest.raises(JobError, match="zuerst prüfen"):
        manager.async_restore(admin, backup_id, apply=True, overwrite=False)

    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert "switch.werkbank" not in registry.entities
    manager.async_compare(admin, backup_id)
    assert "kein OPUS-Gateway" in (await _finish(manager))["error"]
    manager.async_restore(admin, backup_id, apply=False, overwrite=False)
    assert (await _finish(manager))["result"]["manual"]
    with pytest.raises(JobError, match="nicht verbunden"):
        manager.async_restore(admin, backup_id, apply=True, overwrite=False)

    # Home Assistant remembers removed entities; a fresh one proves the restore.
    registry.deleted_entities.clear()
    await setup_bridge(hass, gateway)
    assert await wait_for_entity(hass, "switch", unique_id) != "switch.werkbank"
    manager.async_restore(admin, backup_id, apply=False, overwrite=False)
    assert (await _finish(manager))["result"]["counts"]["Entitäten umbenannt"] == 1
    assert "switch.werkbank" not in registry.entities
    with pytest.raises(JobError, match="zuerst prüfen"):
        manager.async_restore(admin, backup_id, apply=True, overwrite=True)
    manager.async_restore(admin, backup_id, apply=True, overwrite=False)
    job = await _finish(manager)
    assert job["state"] == "done" and not job["result"]["errors"], job
    restored = registry.entities["switch.werkbank"]
    assert (restored.name, restored.area_id) == ("Werkbank", area.id)

    manager.async_compare(admin, backup_id)
    assert (await _finish(manager))["result"]["sections"] == {}


async def test_restore_refuses_a_file_changed_after_the_check(
    hass: HomeAssistant, gateway: FakeGateway, admin: User
) -> None:
    """What was checked is what gets restored."""
    await setup_bridge(hass, gateway)
    manager = BackupManager(hass)
    backup_id = await manager.async_import(json.dumps(MINIMAL).encode())
    manager.async_restore(admin, backup_id, apply=False, overwrite=False)
    job = await _finish(manager)
    assert job["state"] == "done", job["error"]
    manager.store.path(backup_id).write_text(json.dumps({**MINIMAL, "x": 1}))
    manager.async_restore(admin, backup_id, apply=True, overwrite=False)
    assert "geändert" in (await _finish(manager))["error"]


async def test_gateway_backup_is_encrypted_and_only_reads(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """Device keys are in the encrypted file only and nothing is written."""
    gateway.devices = [
        device_object(
            DEVICE,
            "D2-01-0E",
            friendly_id="Licht",
            location="Bad",
            remanCode=DEVICE_KEY,
            linkTables={"inbound": []},
        )
    ]
    entry = await setup_bridge(hass, gateway)
    manager = BackupManager(hass)
    with pytest.raises(JobError, match="mindestens 12"):
        manager.async_gateway_create(entry.entry_id, "kurz", radio=False)
    with pytest.raises(JobError, match="nicht verbunden"):
        manager.async_gateway_create("unbekannt", PASSWORD, radio=False)
    gateway.requests.clear()
    manager.async_gateway_create(entry.entry_id, PASSWORD, radio=True)
    job = await _finish(manager)
    assert job["state"] == "done", job
    assert {method for method, _, _ in gateway.requests} == {"GET"}
    assert gateway.requests_to("GET", f"/devices/{DEVICE}/configuration")
    assert DEVICE_KEY not in json.dumps(job)
    backup_id = job["result"]["backup_id"]
    data = manager.store.read(backup_id)
    assert DEVICE_KEY.encode() not in data
    assert DEVICE_KEY.encode() in store.decrypt(data, PASSWORD)

    shown = await manager.async_gateway_show(backup_id, PASSWORD)
    assert shown["devices"] == [
        {"id": DEVICE, "name": "Licht", "location": "Bad", "eeps": ["D2-01-0E"]}
    ]
    assert DEVICE_KEY not in json.dumps(shown)
    await manager.async_delete(backup_id)
    assert (await manager.async_info())["backups"] == []


async def test_internal_client_keeps_permission_checks(
    hass: HomeAssistant, admin: User
) -> None:
    """The user's rights decide, not the fact that the call is internal."""
    guest = await hass.auth.async_create_user("Gast", group_ids=["system-users"])
    flow = ("POST", "/api/config/config_entries/flow", {"handler": "group"})

    async def calls(client: InternalClient) -> tuple[Any, int]:
        try:
            created: Any = await client.ws("config/area_registry/create", name="Neu")
        except HAError as err:
            created = str(err)
        return created, (await client.rest(*flow))[0]

    def run(user: User) -> tuple[Any, int]:
        return asyncio.run(calls(InternalClient(hass, user)))

    created, status = await hass.async_add_executor_job(run, guest)
    assert "unauthorized" in created and status == 401
    assert ar.async_get(hass).async_get_area_by_name("Neu") is None
    created, status = await hass.async_add_executor_job(run, admin)
    assert created["name"] == "Neu" and status != 401
