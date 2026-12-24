"""Tests for parts of a device that could not be read when it was brought back."""

from __future__ import annotations

from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr

from custom_components.opus_greennet.config_backup.manager import BackupManager
from custom_components.opus_greennet.config_backup.saved_device import (
    SavedDevice,
    restore_label,
)
from custom_components.opus_greennet.const import DOMAIN
from tests.fake_gateway import FakeGateway
from tests.test_backup_restore_races import (  # noqa: F401
    PATH,
    Checked,
    _restore,
    checked,
)
from tests.test_config_backup import (
    DEVICE,
    PASSWORD,
    _finish,
    _gateway_backup,
    _learned_again,
    _writes,
)

LINKS = f"{PATH}/linkTables"


async def _check(
    manager: BackupManager, entry_id: str, backup_id: str
) -> tuple[str, dict[str, Any]]:
    check_id = manager.async_gateway_check(entry_id, backup_id, PASSWORD, [DEVICE])
    (plan,) = (await _finish(manager))["result"]["devices"]
    return check_id, plan


async def _open(manager: BackupManager) -> dict[str, Any]:
    opened = (await manager.async_info())["open"]
    assert isinstance(opened, dict)
    return opened


async def test_what_was_out_of_reach_is_written_later(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """The page remembers it, also after a restart, until it has arrived."""
    manager, entry_id, backup_id = await _gateway_backup(hass, gateway)
    gateway.devices.append(_learned_again(gateway.eurid))
    gateway.status[LINKS] = 504
    check_id, plan = await _check(manager, entry_id, backup_id)
    assert len(plan["changes"]) == 2 and len(plan["open"]) == 1
    result = await _restore(manager, check_id)
    assert result["changes"] == plan["changes"] and not result["errors"]
    waiting = {backup_id: {DEVICE: {"entry_id": entry_id, "parts": ["links"]}}}
    assert await _open(manager) == waiting

    # Read, but not written yet.
    del gateway.status[LINKS]
    manager = BackupManager(hass)
    check_id, plan = await _check(manager, entry_id, backup_id)
    assert len(plan["changes"]) == 1 and not plan["open"]
    assert await _open(manager) == waiting
    gateway.requests.clear()
    result = await _restore(manager, check_id)
    assert result["changes"] == plan["changes"] and not result["errors"]
    assert _writes(gateway) == [("PUT", LINKS)]
    assert await _open(manager) == await _open(BackupManager(hass)) == {}


async def test_nothing_is_left_to_write_if_all_of_it_falls_silent(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    manager, entry_id, backup_id = await _gateway_backup(hass, gateway)
    device = _learned_again(gateway.eurid)
    device["friendlyId"] = "Rollo Süd"
    gateway.devices.append(device)
    check_id, plan = await _check(manager, entry_id, backup_id)
    assert len(plan["changes"]) == 2
    gateway.status |= {LINKS: 504, f"{PATH}/configuration": 504}
    result = await _restore(manager, check_id)
    assert result["changes"] == [] and result["errors"] == []
    assert len(result["open"]) == 2 and _writes(gateway) == []
    parts = (await _open(manager))[backup_id][DEVICE]["parts"]
    assert parts == ["settings", "links"]


async def test_what_cannot_be_read_back_is_not_claimed(
    gateway: FakeGateway,
    checked: Checked,  # noqa: F811
) -> None:
    """Sent, but the device fell silent: only the other parts are confirmed."""
    manager, _, check_id = checked

    async def silent(method: str, path: str, body: Any) -> None:
        if method == "GET" and ("PUT", LINKS) in _writes(gateway):
            gateway.status[LINKS] = 504

    gateway.on_request = silent
    result = await _restore(manager, check_id)
    assert len(result["changes"]) == 2 and result["open"] == []
    (error,) = result["errors"]
    assert error.startswith("Links cannot be read") and "not confirmed" in error
    (devices,) = (await _open(manager)).values()
    assert devices[DEVICE]["parts"] == ["links"]


@pytest.mark.parametrize("end", ["delete", "missing", "equal", "refused"])
async def test_open_parts_are_forgotten_when_they_are_settled(
    hass: HomeAssistant, gateway: FakeGateway, end: str
) -> None:
    """Not by a check that stopped before it asked the device."""
    manager, entry_id, backup_id = await _gateway_backup(hass, gateway)
    gateway.devices.append(_learned_again(gateway.eurid))
    gateway.status[LINKS] = 504
    await _check(manager, entry_id, backup_id)
    assert backup_id in await _open(manager)
    del gateway.status[LINKS]
    if end == "delete":
        await manager.async_delete(backup_id)
    elif end == "missing":
        gateway.devices.clear()
        manager.async_gateway_check(entry_id, backup_id, PASSWORD, [DEVICE])
        await _finish(manager)
    elif end == "equal":
        check_id, _ = await _check(manager, entry_id, backup_id)
        await _restore(manager, check_id)
        await _check(manager, entry_id, backup_id)
    else:
        gateway.devices[0]["operable"] = False
        await _check(manager, entry_id, backup_id)
    assert (backup_id in await _open(manager)) is (end == "refused")


async def test_a_check_names_devices_as_in_home_assistant(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """The saved name comes first, it is the one that is written."""
    manager, entry_id, backup_id = await _gateway_backup(hass, gateway)
    gateway.devices.append(_learned_again(gateway.eurid))
    registry = dr.async_get(hass)
    area = ar.async_get(hass).async_create("Flur")
    for device_id, name in ((DEVICE, "Rollo groß"), ("FEF00001", "Taster Tür")):
        device = registry.async_get_or_create(
            config_entry_id=entry_id,
            identifiers={(DOMAIN, f"{gateway.eurid}_{device_id}")},
        )
        registry.async_update_device(device.id, name_by_user=name, area_id=area.id)
    check_id, plan = await _check(manager, entry_id, backup_id)
    assert plan["name"] == "Rollo Süd (Bad, in Home Assistant: Rollo groß (Flur))"
    assert "Taster Tür (Flur), FEF00001 (" in plan["changes"][-1]
    # Renamed meanwhile: still the same link.
    registry.async_update_device(device.id, name_by_user="Taster")
    result = await _restore(manager, check_id)
    assert result["changes"] == plan["changes"] and not result["errors"]


def test_a_device_without_name_and_room_is_called_by_its_id() -> None:
    links: dict[str, Any] = {"inbound": [], "outbound": []}
    device = SavedDevice(DEVICE, None, None, None, True, {}, links)
    assert restore_label(device, {}) == DEVICE
    assert restore_label(device, {DEVICE: (None, "Flur")}) == DEVICE
