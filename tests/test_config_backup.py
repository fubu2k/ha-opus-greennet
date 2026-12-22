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
from homeassistant.components.frontend import DATA_PANELS, async_panel_exists
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import category_registry as cr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import floor_registry as fr
from homeassistant.helpers import label_registry as lr
from homeassistant.setup import async_setup_component

from custom_components.opus_greennet.config_backup import (
    DATA_MANAGER,
    PANEL_URL_PATH,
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
from custom_components.opus_greennet.const import CONF_ALLOW_SETTING_WRITES, DOMAIN
from tests.fake_gateway import FakeGateway, device_object
from tests.ha_helpers import configure_bridge, setup_bridge, wait_for_entity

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
        (json.dumps({**MINIMAL, "entry_helpers": 5}).encode(), "entry_helpers"),
        (json.dumps({**MINIMAL, "devices": [{}]}).encode(), "devices"),
        (json.dumps({**MINIMAL, "skipped": 5}).encode(), "skipped"),
        (json.dumps({**MINIMAL, "categories": {"x": 1}}).encode(), "categories"),
        (b"OGWB-DPAPI-1\nxx", "Windows"),
    ],
)
def test_import_refuses_other_files(tmp_path: Path, data: bytes, message: str) -> None:
    """Nothing is written for a file that is not a usable backup."""
    with pytest.raises(BackupFileError, match=message):
        BackupStore(tmp_path / "backups").import_file(data)
    assert not (tmp_path / "backups").exists()


def test_a_damaged_file_does_not_hide_the_others(tmp_path: Path) -> None:
    """One bad file in the folder is listed with its error, not as a crash."""
    files = BackupStore(tmp_path)
    good = files.write("ha", json.dumps(MINIMAL).encode())
    bad = files.write("ha", json.dumps({**MINIMAL, "configs": 5}).encode())
    listed = {entry["id"]: entry.get("error") for entry in files.describe_all()}
    assert listed[good] is None
    assert "configs" in str(listed[bad])


@pytest.mark.parametrize(
    "content", [b"kein json", b'{"format": 1,', b'{"format": "x"}', b"[]"]
)
def test_an_encrypted_file_with_other_content_is_refused(content: bytes) -> None:
    """The right password does not make any content a gateway backup."""
    with pytest.raises(BackupFileError, match="keine Gateway-Sicherung"):
        store.parse_gateway_backup(store.encrypt(content, PASSWORD), PASSWORD)


# -- with a real Home Assistant core and a fake gateway --------------------------


async def test_no_page_without_the_frontend(hass: HomeAssistant) -> None:
    """The integration itself keeps working without a frontend."""
    await async_setup_backup_page(hass)
    assert DATA_MANAGER not in hass.data


async def test_page_follows_the_write_access(
    hass: HomeAssistant, gateway: FakeGateway, admin: User
) -> None:
    """The sidebar entry is there only while a gateway may write settings."""
    hass.config.components.add("frontend")
    entry = await setup_bridge(hass, gateway)
    assert DATA_MANAGER in hass.data
    panel = hass.data[DATA_PANELS][PANEL_URL_PATH]
    assert panel.require_admin

    def allow(value: bool) -> None:
        hass.config_entries.async_update_entry(
            entry, options={CONF_ALLOW_SETTING_WRITES: value}
        )

    allow(False)
    assert not async_panel_exists(hass, PANEL_URL_PATH)
    allow(True)
    assert async_panel_exists(hass, PANEL_URL_PATH)
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert not async_panel_exists(hass, PANEL_URL_PATH)

    # A gateway that was added again starts without write access.
    await configure_bridge(hass, gateway, allow_writes=False)
    await hass.async_block_till_done()
    assert not async_panel_exists(hass, PANEL_URL_PATH)
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    allow(True)
    assert async_panel_exists(hass, PANEL_URL_PATH)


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
        {
            "id": DEVICE,
            "name": "Licht",
            "location": "Bad",
            "eep": "D2-01-0E",
            "parameters": 0,
            "links": 0,
            "present_on": [entry.entry_id],
        }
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


async def test_parts_can_be_left_out(
    hass: HomeAssistant, gateway: FakeGateway, admin: User
) -> None:
    """A backup without helpers says so and compares without false differences."""
    gateway.devices = [device_object(DEVICE, "D2-01-0E", friendly_id="Licht")]
    await setup_bridge(hass, gateway)
    assert await async_setup_component(hass, "input_boolean", {"input_boolean": {}})
    ws = InternalClient(hass, admin)

    def add_helper() -> Any:
        return asyncio.run(ws.ws("input_boolean/create", name="Urlaub"))

    await hass.async_add_executor_job(add_helper)
    manager = BackupManager(hass)
    counts = []
    for skip in ([], ["helpers", "configs", "dashboards"]):
        manager.async_create(admin, everything=True, skip=skip)
        job = await _finish(manager)
        assert job["state"] == "done", job
        backup_id = job["result"]["backup_id"]
        info = next(
            b for b in (await manager.async_info())["backups"] if b["id"] == backup_id
        )
        assert info["skipped"] == sorted(skip)
        counts.append(info["counts"]["helpers"])
        manager.async_compare(admin, backup_id)
        assert (await _finish(manager))["result"]["sections"] == {}
        shown = await manager.async_show(backup_id)
        assert shown["contents"]["Geräte"]
        assert ("Helfer" in shown["contents"]) is not bool(skip)
    assert counts == [1, 0]


# -- gateway restore -------------------------------------------------------------

LINK = {
    "deviceId": "FEF00001",
    "eep": "F6-02-01",
    "parameters": [{"key": "rocker", "value": "A0AI"}],
}
NEW_LINK = {**LINK, "deviceId": "FEF00002"}


def _saved_state(eurid: str) -> dict[str, Any]:
    return device_object(
        DEVICE,
        "D2-05-02",
        friendly_id="Rollo Süd",
        location="Bad",
        remanCode=DEVICE_KEY,
        configuration={
            "parameters": [
                {"key": "verticalMovementTime", "value": 25.5},
                {"key": "routingTime", "value": "off"},
                {"key": "functionRockerA", "value": 0},
                {"key": "lastVerticalMovementTime", "value": 19.1},
            ]
        },
        linkTables={
            "inbound": [LINK],
            "outbound": [{"deviceId": eurid, "eep": "D2-05-02"}],
        },
    )


def _learned_again(eurid: str) -> dict[str, Any]:
    return device_object(
        DEVICE,
        "D2-05-02",
        friendly_id="Neues Gerät",
        configuration={
            "parameters": [
                {"key": "verticalMovementTime", "value": 12.0},
                {"key": "routingTime", "value": "off"},
                {"key": "functionRockerA", "value": "inactive"},
                {"key": "lastVerticalMovementTime", "value": 0.0},
            ]
        },
        linkTables={
            "inbound": [NEW_LINK],
            "outbound": [{"deviceId": eurid, "eep": "D2-05-02"}],
        },
    )


async def _gateway_backup(
    hass: HomeAssistant, gateway: FakeGateway
) -> tuple[BackupManager, str, str]:
    """Back up one device, then delete it on the gateway."""
    gateway.devices = [_saved_state(gateway.eurid)]
    gateway.responses[f"/devices/{DEVICE}/parameters"] = json.loads(
        (ROOT / "tests/fixtures/parameters_d2_05_02.json").read_text()
    )
    entry = await setup_bridge(hass, gateway)
    manager = BackupManager(hass)
    manager.async_gateway_create(entry.entry_id, PASSWORD, radio=True)
    job = await _finish(manager)
    assert job["state"] == "done", job
    gateway.devices.clear()
    gateway.requests.clear()
    return manager, entry.entry_id, job["result"]["backup_id"]


def _writes(gateway: FakeGateway) -> list[tuple[str, str]]:
    return [(m, path) for m, path, _ in gateway.requests if m != "GET"]


async def test_gateway_restore_after_learning_in_again(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """Name, settings and links come back; present links and gateway stay."""
    manager, entry_id, backup_id = await _gateway_backup(hass, gateway)

    manager.async_gateway_check(entry_id, backup_id, PASSWORD, [DEVICE])
    job = await _finish(manager)
    assert job["result"]["missing"] == ["Rollo Süd"] and not job["result"]["devices"]

    gateway.devices.append(_learned_again(gateway.eurid))
    with pytest.raises(JobError, match="mindestens ein"):
        manager.async_gateway_check(entry_id, backup_id, PASSWORD, [])
    check_id = manager.async_gateway_check(entry_id, backup_id, PASSWORD, [DEVICE])
    job = await _finish(manager)
    assert job["state"] == "done", job
    (plan,) = job["result"]["devices"]
    assert plan["changes"] == [
        "Name: Neues Gerät → Rollo Süd",
        "Laufzeit: 12.0 → 25.5",
        "Taster/Sensor FEF00001 (Wippe A0AI) ergänzen",
    ]
    assert len(plan["manual"]) == 2 and not plan["errors"]
    assert DEVICE_KEY not in json.dumps(job)
    assert _writes(gateway) == []

    with pytest.raises(JobError, match="zuerst prüfen"):
        manager.async_gateway_restore("andere")
    manager.async_gateway_restore(check_id)
    job = await _finish(manager)
    assert job["state"] == "done", job
    (result,) = job["result"]["devices"]
    assert not result["errors"] and result["changes"] == plan["changes"]
    device = gateway.devices[0]
    assert device["friendlyId"] == "Rollo Süd"
    assert device["configuration"]["parameters"][0]["value"] == 25.5
    assert device["linkTables"] == {
        "inbound": [NEW_LINK, LINK],
        "outbound": [{"deviceId": gateway.eurid, "eep": "D2-05-02"}],
    }
    # Each write exactly once, and a check is only good for one restore.
    assert _writes(gateway) == [
        ("POST", f"/devices/{DEVICE}"),
        ("PUT", f"/devices/{DEVICE}/configuration"),
        ("PUT", f"/devices/{DEVICE}/linkTables"),
    ]
    with pytest.raises(JobError, match="zuerst prüfen"):
        manager.async_gateway_restore(check_id)
    manager.async_gateway_check(entry_id, backup_id, PASSWORD, [DEVICE])
    assert (await _finish(manager))["result"]["devices"][0]["changes"] == []


async def test_gateway_restore_leaves_a_changed_device_alone(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """What was checked is what gets written, or nothing."""
    manager, entry_id, backup_id = await _gateway_backup(hass, gateway)
    gateway.devices.append(_learned_again(gateway.eurid))
    check_id = manager.async_gateway_check(entry_id, backup_id, PASSWORD, [DEVICE])
    await _finish(manager)
    gateway.devices[0]["linkTables"]["inbound"].clear()
    manager.async_gateway_restore(check_id)
    (result,) = (await _finish(manager))["result"]["devices"]
    assert "seit dem Prüfen" in result["errors"][0] and result["changes"] == []
    assert _writes(gateway) == []


async def test_gateway_restore_reports_a_refused_write(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """A write the gateway ignores or refuses is not reported as done."""
    manager, entry_id, backup_id = await _gateway_backup(hass, gateway)
    gateway.devices.append(_learned_again(gateway.eurid))
    check_id = manager.async_gateway_check(entry_id, backup_id, PASSWORD, [DEVICE])
    await _finish(manager)

    async def refuse(method: str, path: str, body: Any) -> None:
        if method == "PUT" and path.endswith("/linkTables"):
            gateway.status[path] = 400
        else:
            gateway.status.pop(f"/devices/{DEVICE}/linkTables", None)

    gateway.on_request = refuse
    manager.async_gateway_restore(check_id)
    (result,) = (await _finish(manager))["result"]["devices"]
    assert any("Verknüpfungen" in line for line in result["errors"])
    assert any("Nicht übernommen" in line for line in result["errors"])
    assert len(result["changes"]) == 2


async def test_gateway_restore_needs_write_access_and_the_same_profile(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """Write access off and another profile both stop before any write."""
    manager, entry_id, backup_id = await _gateway_backup(hass, gateway)
    gateway.devices.append(_learned_again(gateway.eurid))
    check_id = manager.async_gateway_check(entry_id, backup_id, PASSWORD, [DEVICE])
    await _finish(manager)
    entry = hass.config_entries.async_get_entry(entry_id)
    assert entry is not None
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, "allow_setting_writes": False}
    )
    with pytest.raises(JobError, match="Schreibzugriff"):
        manager.async_gateway_restore(check_id)

    gateway.devices[0]["eeps"][0]["eep"] = "D2-01-01"
    manager.async_gateway_check(entry_id, backup_id, PASSWORD, [DEVICE])
    (plan,) = (await _finish(manager))["result"]["devices"]
    assert "anderen Profil" in plan["errors"][0] and plan["changes"] == []
    assert _writes(gateway) == []


async def test_gateway_restore_never_writes_over_an_unreadable_table(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """Links that cannot be read are an error, not an empty table."""
    manager, entry_id, backup_id = await _gateway_backup(hass, gateway)
    gateway.devices.append(_learned_again(gateway.eurid))
    gateway.responses[f"/devices/{DEVICE}/linkTables"] = {"header": {"httpStatus": 200}}
    manager.async_gateway_check(entry_id, backup_id, PASSWORD, [DEVICE])
    (plan,) = (await _finish(manager))["result"]["devices"]
    assert "nicht lesbar" in plan["errors"][0]
    assert not any("Taster" in line for line in plan["changes"])


async def test_gateway_restore_claims_nothing_when_the_gateway_goes_down(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """Sent but not read back is not reported as written, nor sent again."""
    manager, entry_id, backup_id = await _gateway_backup(hass, gateway)
    gateway.devices.append(_learned_again(gateway.eurid))
    check_id = manager.async_gateway_check(entry_id, backup_id, PASSWORD, [DEVICE])
    await _finish(manager)
    path = f"/devices/{DEVICE}"

    async def power_off(method: str, requested: str, body: Any) -> None:
        if method == "PUT":
            gateway.drop_connection.update(
                {path, f"{path}/configuration", f"{path}/linkTables"}
            )

    gateway.on_request = power_off
    manager.async_gateway_restore(check_id)
    (result,) = (await _finish(manager))["result"]["devices"]
    assert result["changes"] == []
    assert "nicht auslesen" in result["errors"][-1]
    writes = _writes(gateway)
    assert len(writes) == len(set(writes))


async def test_gateway_backup_opens_while_the_gateway_is_off(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """An unreachable gateway is named; its devices are not called missing."""
    manager, entry_id, backup_id = await _gateway_backup(hass, gateway)
    gateway.drop_connection.add("/devices")
    shown = await manager.async_gateway_show(backup_id, PASSWORD)
    assert shown["unreachable"] == [entry_id]
    assert [device["id"] for device in shown["devices"]] == [DEVICE]


async def test_two_gateways_keep_their_own_settings(
    hass: HomeAssistant, gateway: FakeGateway, admin: User
) -> None:
    """Every gateway has the same diagnostic entities; they must not mix."""
    other = FakeGateway(eurid="AABB0022", password="AABB0022")
    await other.start()
    try:
        gateway.devices = [device_object(DEVICE, "D2-01-0E", friendly_id="Eins")]
        other.devices = [device_object(DEVICE, "D2-01-0E", friendly_id="Zwei")]
        await setup_bridge(hass, gateway)
        await setup_bridge(hass, other)
        registry = er.async_get(hass)
        names = {}
        for eurid in (gateway.eurid, other.eurid):
            unique_id = f"{eurid}_gateway_uptime"
            entity_id = await wait_for_entity(hass, "sensor", unique_id)
            names[entity_id] = f"Laufzeit {eurid}"
            registry.async_update_entity(entity_id, name=names[entity_id])

        manager = BackupManager(hass)
        manager.async_create(admin, everything=False)
        backup_id = (await _finish(manager))["result"]["backup_id"]
        manager.async_compare(admin, backup_id)
        assert (await _finish(manager))["result"]["sections"] == {}
        for entity_id in names:
            registry.async_update_entity(entity_id, name=None)
        for apply in (False, True):
            manager.async_restore(admin, backup_id, apply=apply, overwrite=False)
            job = await _finish(manager)
            assert job["state"] == "done" and job["result"]["manual"] == [], job
        assert {e: registry.entities[e].name for e in names} == names

        entry = next(
            e
            for e in hass.config_entries.async_entries("opus_greennet")
            if other.eurid in str(e.unique_id)
        )
        await hass.config_entries.async_remove(entry.entry_id)
        await hass.async_block_till_done()
        manager.async_restore(admin, backup_id, apply=False, overwrite=False)
        (manual,) = (await _finish(manager))["result"]["manual"]
        assert "nicht eingerichtet" in manual
    finally:
        await other.stop()
