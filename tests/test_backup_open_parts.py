"""Tests for parts of a device that could not be read when it was brought back."""

from __future__ import annotations

import asyncio
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.storage import Store

from custom_components.opus_greennet.api import (
    OpusApiError,
    OpusRateLimitedError,
    OpusResponseError,
    OpusSetupRequiredError,
    OpusTimeoutError,
)
from custom_components.opus_greennet.config_backup.errors import (
    async_only_device_failed,
)
from custom_components.opus_greennet.config_backup.gateway_restore import (
    DevicePlan,
    async_apply,
)
from custom_components.opus_greennet.config_backup.manager import BackupManager
from custom_components.opus_greennet.config_backup.open_parts import OpenParts
from custom_components.opus_greennet.config_backup.saved_device import (
    SavedDevice,
    restore_label,
)
from custom_components.opus_greennet.config_backup.texts import when_text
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
    LINK,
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
    waiting = {backup_id: {entry_id: {DEVICE: ["links"]}}}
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
    opened = await _open(manager)
    assert opened == {backup_id: {entry_id: {DEVICE: ["links", "settings"]}}}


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
    assert list(devices.values()) == [{DEVICE: ["links"]}]


@pytest.mark.parametrize("back", [False, True])
async def test_links_that_fall_silent_before_they_are_sent_stay_open(
    hass: HomeAssistant, gateway: FakeGateway, back: bool
) -> None:
    """Not sent, so neither refused by the device nor unconfirmed."""
    manager, entry_id, backup_id = await _gateway_backup(hass, gateway)
    gateway.devices.append(_learned_again(gateway.eurid))
    check_id, plan = await _check(manager, entry_id, backup_id)
    reads = 0

    async def silent(method: str, path: str, body: Any) -> None:
        nonlocal reads
        if path == LINKS:
            reads += 1
            gateway.status.pop(LINKS, None)
            if reads == 2 or (reads > 2 and not back):
                gateway.status[LINKS] = 504

    gateway.on_request = silent
    result = await _restore(manager, check_id)
    assert result["changes"] == plan["changes"][:2] and not result["errors"]
    assert len(result["open"]) == 1 and ("PUT", LINKS) not in _writes(gateway)
    assert await _open(manager) == {backup_id: {entry_id: {DEVICE: ["links"]}}}


async def test_links_changed_meanwhile_and_silent_afterwards(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    manager, entry_id, backup_id = await _gateway_backup(hass, gateway)
    gateway.devices.append(_learned_again(gateway.eurid))
    check_id, plan = await _check(manager, entry_id, backup_id)
    reads = 0

    async def change(method: str, path: str, body: Any) -> None:
        nonlocal reads
        if path == LINKS:
            reads += 1
            if reads == 2:
                gateway.devices[0]["linkTables"] = {
                    "inbound": [{"deviceId": "0BADCAFE", "eep": "F6-02-01"}],
                    "outbound": [],
                }
            elif reads == 3:
                gateway.status[LINKS] = 504

    gateway.on_request = change
    result = await _restore(manager, check_id)
    assert result["changes"] == plan["changes"][:2] and len(result["open"]) == 1
    (error,) = result["errors"]
    assert "Changed in the meantime" in error


async def test_a_part_that_was_refused_stays_open(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """Also if another part of the device is silent at the same time."""
    manager, entry_id, backup_id = await _gateway_backup(hass, gateway)
    gateway.devices.append(_learned_again(gateway.eurid))
    settings = f"{PATH}/configuration"
    gateway.status |= {LINKS: 504, settings: 504}
    await _check(manager, entry_id, backup_id)
    waiting = await _open(manager)
    assert waiting[backup_id][entry_id][DEVICE] == ["links", "settings"]
    del gateway.status[settings]
    check_id, _ = await _check(manager, entry_id, backup_id)

    async def refuse(method: str, path: str, body: Any) -> None:
        gateway.status.pop(settings, None)
        if method == "PUT":
            gateway.status[settings] = 500

    gateway.on_request = refuse
    result = await _restore(manager, check_id)
    assert any("Not accepted" in line for line in result["errors"])
    assert await _open(manager) == waiting


@pytest.mark.parametrize("status", [401, 403])
async def test_a_refusal_is_no_silent_device(
    hass: HomeAssistant, gateway: FakeGateway, status: int
) -> None:
    """Waiting does not help with it, so it is an error and nothing is offered."""
    manager, entry_id, backup_id = await _gateway_backup(hass, gateway)
    gateway.devices.append(_learned_again(gateway.eurid))
    gateway.status |= {LINKS: status, f"{PATH}/configuration": status}
    _, plan = await _check(manager, entry_id, backup_id)
    assert plan["changes"] == plan["open"] == []
    assert len(plan["errors"]) == 3 and await _open(manager) == {}


@pytest.mark.parametrize(
    ("error", "answer", "silent"),
    [
        (OpusResponseError("odd", 504), None, True),
        (OpusSetupRequiredError("odd", 409), None, False),
        (OpusRateLimitedError("odd", 60), None, False),
        (OpusTimeoutError("odd"), None, True),
        (OpusTimeoutError("odd"), OpusResponseError("odd", 500), True),
        (OpusTimeoutError("odd"), OpusTimeoutError("odd"), False),
    ],
)
async def test_only_a_device_that_fails_alone_is_silent(
    error: OpusApiError, answer: OpusApiError | None, silent: bool
) -> None:
    coordinator = MagicMock(available=True)
    coordinator.client.async_get = AsyncMock(side_effect=answer)
    assert await async_only_device_failed(coordinator, error) is silent
    coordinator.available = False
    assert not await async_only_device_failed(coordinator, error)


async def test_open_parts_belong_to_one_gateway(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Except for an entry that is gone: it is the same gateway, added again."""
    known = {"one": MagicMock(), "two": MagicMock()}
    monkeypatch.setattr(hass.config_entries, "async_get_entry", known.get)
    parts = OpenParts(hass)
    await parts.async_set("b", "one", DEVICE, ["links"])
    await parts.async_set("b", "two", DEVICE, ())
    assert await parts.async_all(["b"]) == {"b": {"one": {DEVICE: ["links"]}}}
    await parts.async_written("b", "two", DEVICE, ["settings"], {"links"})
    both = {"one": {DEVICE: ["links"]}, "two": {DEVICE: ["settings"]}}
    assert await parts.async_all(["b"]) == {"b": both}
    del known["one"]
    await parts.async_written("b", "two", DEVICE, (), {"links"})
    assert await parts.async_all(["b"]) == {"b": {"two": {DEVICE: ["links"]}}}


async def test_two_callers_share_one_list(hass: HomeAssistant) -> None:
    parts = OpenParts(hass)
    await asyncio.gather(
        parts.async_set("a", "one", DEVICE, ["links"]),
        parts.async_set("b", "one", DEVICE, ["links"]),
    )
    assert (await parts.async_all(["a", "b"])).keys() == {"a", "b"}


async def test_an_odd_answer_before_sending_leaves_the_links_open() -> None:
    odd = AsyncMock(return_value={"linkTables": "odd"})
    coordinator = MagicMock(async_get_device_link_tables=odd)
    changes = {"name": "Name", "inbound x": "Link"}
    plan = DevicePlan(DEVICE, "Lampe", changes=changes, tables={"inbound": []})
    assert await async_apply(coordinator, plan, lambda _: None) == []
    assert plan.open == {"links": "Links cannot be read: unexpected answer."}
    assert plan.changes == {"name": "Name"} and not plan.links_sent


@pytest.mark.parametrize(
    ("value", "text"),
    [("2026-01-31T21:12:00+00:00", "2026-01-31 "), (None, "unknown"), ("x", "unknown")],
)
def test_a_time_is_shown_as_the_clock_here(value: str | None, text: str) -> None:
    assert when_text(value).startswith(text) and "+" not in when_text(value)


async def test_an_unreadable_list_does_not_take_the_page_down(
    hass: HomeAssistant,
) -> None:
    with patch.object(Store, "async_load", side_effect=HomeAssistantError("odd")):
        assert await OpenParts(hass).async_all(["b"]) == {}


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
        gateway.devices[0]["linkTables"]["inbound"] = [LINK]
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
    in_ha = restore_label(device, {DEVICE: (None, "Flur")})
    assert in_ha == f"{DEVICE} (in Home Assistant: Flur)"


@pytest.mark.parametrize(
    ("room", "area", "label"),
    [
        (None, "Diele", "Lampe (in Home Assistant: Diele)"),
        ("Flur", "Diele", "Lampe (Flur, in Home Assistant: Diele)"),
        ("Flur", "Flur", "Lampe (Flur)"),
    ],
)
def test_the_room_in_home_assistant_is_named_even_for_the_same_name(
    room: str | None, area: str, label: str
) -> None:
    links: dict[str, Any] = {"inbound": [], "outbound": []}
    device = SavedDevice(DEVICE, "Lampe", room, None, True, {}, links)
    assert restore_label(device, {DEVICE: ("Lampe", area)}) == label
