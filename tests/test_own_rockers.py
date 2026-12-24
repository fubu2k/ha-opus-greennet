"""The rocker on an actuator: recognised by a press, remembered, never guessed."""

from __future__ import annotations

import dataclasses
import json
import logging
from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import issue_registry as ir

from custom_components.opus_greennet.const import (
    DOMAIN,
    ISSUE_DATA_CONFIG_ENTRY_ID,
    ISSUE_DATA_DEVICE_ID,
    ISSUE_NEW_DEVICE,
)
from custom_components.opus_greennet.link_plan.plan import async_build_plan
from custom_components.opus_greennet.own_rockers import SEVERAL_ACTUATORS, store
from custom_components.opus_greennet.system_check import _async_check_gateway
from custom_components.opus_greennet.system_check.checks import (
    check_device,
    gateway_addresses,
    gateway_facts,
)
from tests.fake_gateway import EURID, FakeGateway, device_object, telegram
from tests.ha_helpers import setup_bridge, wait_until
from tests.test_link_plan import ACTUATOR, SWITCH, _actuator, _entry
from tests.test_system_check import NOW

ROCKER = "FE0099AA"
OTHER = "FE0077BB"
SECOND = "019D5002"


def _press(device_id: str, button: str = "buttonBI", value: str = "pressed") -> Any:
    return telegram(device_id, [{"key": button, "value": value}])


async def _setup(hass: HomeAssistant, gateway: FakeGateway, *devices: Any) -> Any:
    gateway.devices = list(devices)
    entry = await setup_bridge(hass, gateway)
    await gateway.wait_for_stream()
    return entry.runtime_data.coordinator


def _states(hass: HomeAssistant) -> dict[str, str]:
    (plan,) = async_build_plan(hass)
    return {device["id"]: device["state"] for device in plan["devices"]}


async def test_a_press_reported_by_the_actuator_names_its_rocker(
    hass: HomeAssistant, gateway: FakeGateway, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger="custom_components.opus_greennet")
    coordinator = await _setup(
        hass,
        gateway,
        _actuator(_entry(ROCKER.lower(), rocker="B0BI"), _entry(SWITCH, rocker="A0AI")),
        _actuator(_entry(ROCKER, rocker="B0BI"), device_id=SECOND),
        device_object(SWITCH, "F6-02-01"),
    )
    assert _states(hass)["…99aa"] == "unknown"
    registry = dr.async_get(hass)
    (entry,) = hass.config_entries.async_entries(DOMAIN)
    (device,) = (
        item
        for item in dr.async_entries_for_config_entry(registry, entry.entry_id)
        if (DOMAIN, f"{EURID}_{ACTUATOR}") in item.identifiers
    )
    area = ar.async_get(hass).async_create("Bedroom")
    registry.async_update_device(device.id, area_id=area.id, name_by_user="Lamp")
    gateway.requests.clear()

    # Rocker A is not the one the unknown switch is linked with.
    await gateway.push(_press(ACTUATOR, "buttonA0"))
    await gateway.push(_press(ACTUATOR, value="released"))
    assert coordinator.own_rockers == {}
    await gateway.push(_press(ACTUATOR))
    await wait_until(lambda: bool(coordinator.own_rockers))
    assert coordinator.own_rockers == {ROCKER: ACTUATOR}

    (plan,) = async_build_plan(hass)
    (rocker,) = (d for d in plan["devices"] if d["state"] == "own_rocker")
    assert (rocker["id"], rocker["of"], rocker["of_name"], rocker["area"]) == (
        "…99aa",
        ACTUATOR,
        "Lamp",
        "Bedroom",
    )
    assert rocker["kind"] == "button"
    # Both actuators are linked to the same rocker.
    assert {
        link["target"] for link in plan["links"] if link["source"] == rocker["key"]
    } == {ACTUATOR, SECOND}
    assert ROCKER not in json.dumps(plan).upper()
    assert ROCKER not in caplog.text.upper()
    # Nothing was asked for it; only the regular health check may run.
    assert {path for _, path, _ in gateway.requests} <= {"/system/uptime"}


@pytest.mark.parametrize(
    "inbound",
    [
        # Two unknown switches: nothing tells which one was pressed.
        (_entry(ROCKER, rocker="B0BI"), _entry(OTHER, rocker="B0BI")),
        # A second switch on this rocker, or one that may be on it.
        (_entry(ROCKER, rocker="B0BI"), _entry(SWITCH, rocker="B0BI")),
        (_entry(ROCKER, rocker="B0BI"), _entry(SWITCH, rocker="all")),
        (_entry(ROCKER, rocker="B0BI"), _entry(SWITCH)),
        # Not said to be this rocker.
        (_entry(ROCKER),),
        (_entry(ROCKER, rocker="all"),),
        (_entry(ROCKER, rocker="A0AI"),),
        # No wall switch.
        (_entry(ROCKER, "A5-38-08", rocker="B0BI"),),
        # Known to the gateway, or the gateway itself.
        (_entry(SWITCH, rocker="B0BI"),),
        (_entry(EURID, rocker="B0BI"),),
        (_entry("FFFFFFFF", rocker="B0BI"),),
    ],
)
async def test_what_is_not_certain_is_not_recognised(
    hass: HomeAssistant, gateway: FakeGateway, inbound: tuple[Any, ...]
) -> None:
    coordinator = await _setup(
        hass, gateway, _actuator(*inbound), device_object(SWITCH, "F6-02-01")
    )
    await gateway.push(_press(ACTUATOR))
    await gateway.push(_press(ACTUATOR, "multipleButtons"))
    # The press of a wall switch says nothing about itself, nor one of a
    # device without links or one nobody knows.
    await gateway.push(_press(SWITCH))
    await gateway.push(_press("FE0000EE"))
    await gateway.push(telegram(ACTUATOR, [{"key": "switch", "value": "on"}]))
    await wait_until(lambda: coordinator.devices[ACTUATOR].channels[0].is_on)
    assert coordinator.own_rockers == {}


async def test_a_motion_detector_has_no_rocker(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    detector = device_object(
        "0181AA01",
        ["A5-04-01", "F6-02-01"],
        linkTables={"inbound": [_entry(ROCKER, rocker="B0BI")], "outbound": []},
    )
    coordinator = await _setup(hass, gateway, detector, _actuator())
    await gateway.push(_press("0181AA01"))
    await gateway.push(telegram(ACTUATOR, [{"key": "switch", "value": "on"}]))
    await wait_until(lambda: coordinator.devices[ACTUATOR].channels[0].is_on)
    assert coordinator.own_rockers == {}


async def _codes(hass: HomeAssistant) -> set[str]:
    """Return what the system check says about links, through its real entry point."""
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    result = await _async_check_gateway(hass, entry)
    return {
        finding["code"]
        for device in result["devices"]
        for finding in device["findings"]
        if finding["code"].startswith("link_")
    }


async def test_it_survives_a_reload_and_goes_with_the_gateway(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    coordinator = await _setup(hass, gateway, _actuator(_entry(ROCKER, rocker="B0BI")))
    (entry,) = hass.config_entries.async_entries(DOMAIN)
    assert "link_unknown" in await _codes(hass)
    await gateway.push(_press(ACTUATOR))
    await wait_until(lambda: bool(coordinator.own_rockers))
    assert "link_unknown" not in await _codes(hass)

    # Right after the press, without waiting for anything to be saved.
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert not coordinator._telegram_listeners
    coordinator = entry.runtime_data.coordinator
    assert coordinator.own_rockers == {ROCKER: ACTUATOR}
    assert _states(hass)["…99AA"] == "own_rocker"

    # A press just before the removal leaves nothing behind.
    coordinator.own_rockers.clear()
    await gateway.wait_for_stream()
    await gateway.push(_press(ACTUATOR))
    await wait_until(lambda: bool(coordinator.own_rockers))
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert await store(hass, EURID).async_load() is None


async def test_only_what_the_link_tables_still_say_counts(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    coordinator = await _setup(
        hass,
        gateway,
        _actuator(_entry(ROCKER, rocker="B0BI")),
        _actuator(_entry(ROCKER, rocker="B0BI"), device_id=SECOND),
    )
    coordinator.own_rockers[ROCKER] = ACTUATOR
    assert coordinator.confirmed_rockers() == {ROCKER: ACTUATOR}

    # The actuator is gone, but another unknown switch has its address.
    gone = coordinator.devices.pop(ACTUATOR)
    assert coordinator.confirmed_rockers() == {}
    assert "own_rocker" not in _states(hass).values()
    coordinator.devices[ACTUATOR] = gone

    # It no longer lists the rocker, or its table is unknown.
    tables = gone.link_tables
    gone.link_tables = dataclasses.replace(tables, inbound=())
    assert coordinator.confirmed_rockers() == {}
    gone.link_tables = None
    assert coordinator.confirmed_rockers() == {}
    gone.link_tables = tables

    # The switch has become a device of its own.
    coordinator.devices[ROCKER.lower()] = gone
    assert coordinator.confirmed_rockers() == {}


async def test_a_switch_two_actuators_report_is_no_rocker_of_either(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    coordinator = await _setup(
        hass,
        gateway,
        _actuator(_entry(ROCKER, rocker="B0BI")),
        _actuator(_entry(ROCKER, rocker="B0BI"), device_id=SECOND),
    )
    await gateway.push(_press(ACTUATOR))
    await wait_until(lambda: coordinator.confirmed_rockers() == {ROCKER: ACTUATOR})
    await gateway.push(_press(SECOND))
    await wait_until(lambda: coordinator.confirmed_rockers() == {})
    await gateway.push(_press(ACTUATOR))
    await gateway.push(telegram(ACTUATOR, [{"key": "switch", "value": "on"}]))
    await wait_until(lambda: coordinator.devices[ACTUATOR].channels[0].is_on)
    assert coordinator.own_rockers == {ROCKER: SEVERAL_ACTUATORS}
    assert _states(hass)["…99AA"] == "unknown"


@pytest.mark.parametrize("known_as", ["registered", "waiting"])
async def test_a_device_known_otherwise_is_no_rocker(
    hass: HomeAssistant, gateway: FakeGateway, known_as: str
) -> None:
    coordinator = await _setup(hass, gateway, _actuator(_entry(ROCKER, rocker="B0BI")))
    (entry,) = hass.config_entries.async_entries(DOMAIN)
    if known_as == "registered":
        dr.async_get(hass).async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={(DOMAIN, f"{EURID}_{ROCKER}")},
            name="Old switch",
        )
    else:
        ir.async_create_issue(
            hass,
            DOMAIN,
            "found",
            data={
                ISSUE_DATA_CONFIG_ENTRY_ID: entry.entry_id,
                ISSUE_DATA_DEVICE_ID: ROCKER,
            },
            is_fixable=True,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_NEW_DEVICE,
            translation_placeholders={"name": "New switch"},
        )
    await gateway.push(_press(ACTUATOR))
    await gateway.push(telegram(ACTUATOR, [{"key": "switch", "value": "on"}]))
    await wait_until(lambda: coordinator.devices[ACTUATOR].channels[0].is_on)
    assert coordinator.own_rockers == {}
    # Not even if it was taken for one before.
    coordinator.own_rockers[ROCKER] = ACTUATOR
    assert "own_rocker" not in _states(hass).values()


async def test_saved_data_of_another_shape_is_ignored(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    await store(hass, EURID).async_save({ROCKER: ACTUATOR, OTHER: 5})  # type: ignore[dict-item]
    coordinator = await _setup(hass, gateway, _actuator())
    assert coordinator.own_rockers == {ROCKER: ACTUATOR}


async def test_a_failure_to_load_does_not_stop_the_gateway(
    hass: HomeAssistant,
    gateway: FakeGateway,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    async def broken(*_args: Any) -> None:
        raise OSError("disk")

    monkeypatch.setattr(
        "custom_components.opus_greennet.async_setup_own_rockers", broken
    )
    coordinator = await _setup(hass, gateway, _actuator())
    assert coordinator.available
    assert "could not be loaded" in caplog.text


def test_the_system_check_does_not_flag_the_rocker() -> None:
    data = _actuator(_entry(ROCKER, rocker="B0BI"), _entry(OTHER, rocker="A0AI"))
    from custom_components.opus_greennet.enocean_device import EnOceanDevice

    device = EnOceanDevice(device_id=ACTUATOR, friendly_id="x", eeps=data["eeps"])
    facts = gateway_facts(
        {ACTUATOR: data},
        now=NOW,
        own_ids=gateway_addresses(EURID, None),
        own_rockers=[ROCKER.lower()],
    )
    check = check_device(device, data, facts)
    assert [
        (finding.code, finding.values.get("id_end"))
        for finding in check.findings
        if finding.code.startswith("link_")
    ] == [("link_unknown", "77BB")]
