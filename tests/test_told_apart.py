"""Devices with the same name in the same room, and lamps at switches."""

from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from custom_components.opus_greennet.const import DOMAIN
from custom_components.opus_greennet.link_plan.plan import async_build_plan
from custom_components.opus_greennet.system_check import async_check_gateway
from custom_components.opus_greennet.told_apart import (
    is_disabled,
    output_names,
    without_repeat,
)
from custom_components.opus_greennet.without_ha.outputs import async_outputs
from tests.fake_gateway import EURID, FakeGateway, device_object
from tests.ha_helpers import setup_bridge

ONE, TWO, THREE = "019D5001", "019D5002", "019D5003"
SWITCH = ["D2-01-01", "F6-03-01"]


@pytest.mark.parametrize(
    ("name", "shown"),
    [
        ("Front door Front door", "Front door"),
        ("Lamp Lamp", "Lamp"),
        ("Lamp South", "Lamp South"),
        ("Lamp", "Lamp"),
        ("", ""),
    ],
)
def test_an_output_called_like_its_device_is_named_once(name: str, shown: str) -> None:
    assert without_repeat(name) == shown


async def _garden(hass: HomeAssistant, gateway: FakeGateway) -> list[dr.DeviceEntry]:
    """Set up two switches called Light in the garden and one elsewhere."""
    gateway.devices = [device_object(key, SWITCH) for key in (ONE, TWO, THREE)]
    await setup_bridge(hass, gateway)
    devices, entities = dr.async_get(hass), er.async_get(hass)
    rooms = [ar.async_get(hass).async_create(name).id for name in ("Garden", "Hall")]
    (entry,) = hass.config_entries.async_entries(DOMAIN)
    found = []
    for key, room, output in (
        (ONE, rooms[0], "Beds"),
        (TWO, rooms[0], "Terrace"),
        (THREE, rooms[1], "Ceiling"),
    ):
        device = devices.async_get_device_by_identifier(
            (DOMAIN, f"{EURID}_{key}"), entry.entry_id
        )
        assert device is not None
        devices.async_update_device(device.id, area_id=room, name_by_user="Light")
        entity_id = entities.async_get_entity_id("switch", DOMAIN, f"{EURID}_{key}")
        assert entity_id is not None
        entities.async_update_entity(entity_id, name=output)
        found.append(device)
    await hass.async_block_till_done()
    return found


async def test_only_devices_that_look_alike_name_their_outputs(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    one, two, three = await _garden(hass, gateway)
    expected = {ONE: "Beds", TWO: "Terrace", THREE: None}
    (plan,) = async_build_plan(hass)
    assert {node["key"]: node["outputs"] for node in plan["devices"]} == expected
    (entry,) = hass.config_entries.async_entries(DOMAIN)
    result = await async_check_gateway(hass, entry)
    assert {
        item["device_id"]: item["outputs"] for item in result["devices"]
    } == expected
    # A device that is not in Home Assistant still counts as one of the same name.
    assert output_names(hass, [(one.id, "Light", "Garden"), (None, "light", "Garden")])
    assert not output_names(
        hass, [(one.id, "Light", "Garden"), (three.id, "Light", "Hall")]
    )
    # "Lights" only begins like "Light"; it is a word of its own.
    entity_id = er.async_get(hass).async_get_entity_id(
        "switch", DOMAIN, f"{EURID}_{TWO}"
    )
    assert entity_id is not None
    hass.states.async_set(entity_id, "on", {"friendly_name": "Lights"})
    same = [(one.id, "Light", "Garden"), (two.id, "Light", "Garden")]
    assert output_names(hass, same) == {one.id: "Beds", two.id: "Lights"}
    # An output called like its device adds nothing.
    hass.states.async_set(entity_id, "on", {"friendly_name": "Light"})
    assert output_names(hass, same) == {one.id: "Beds"}


async def test_a_lamp_at_a_switch_and_a_siren_have_their_own_symbol(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    one, _, _ = await _garden(hass, gateway)
    er.async_get(hass).async_get_or_create(
        "light", "switch_as_x", "helper", device_id=one.id
    )
    (entry,) = hass.config_entries.async_entries(DOMAIN)
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, "alarm_outputs": [f"{THREE}_0"]}
    )
    await hass.async_block_till_done()
    (plan,) = async_build_plan(hass)
    symbols = {node["key"]: node["symbol"] for node in plan["devices"]}
    assert symbols == {ONE: "light", TWO: "switch", THREE: "siren"}
    # What it is stays the same: the links depend on it.
    assert {node["kind"] for node in plan["devices"]} == {"switch"}
    (answer,) = async_outputs(hass)
    assert {item["key"]: item["alarm"] for item in answer["outputs"]} == {
        f"{ONE}_0": False,
        f"{TWO}_0": False,
        f"{THREE}_0": True,
    }


async def test_a_disabled_device_is_told_in_the_plan(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """The device itself counts, and an actuator whose outputs are all disabled."""
    one, two, three = await _garden(hass, gateway)
    (plan,) = async_build_plan(hass)
    assert not any(node["disabled"] for node in plan["devices"])
    user = dr.DeviceEntryDisabler.USER
    dr.async_get(hass).async_update_device(one.id, disabled_by=user)
    entities = er.async_get(hass)
    output = entities.async_get_entity_id("switch", DOMAIN, f"{EURID}_{TWO}")
    assert output is not None
    entities.async_update_entity(output, disabled_by=er.RegistryEntryDisabler.USER)
    assert is_disabled(hass, one.id)
    assert is_disabled(hass, two.id)
    assert not is_disabled(hass, three.id)
    assert not is_disabled(hass, None)
