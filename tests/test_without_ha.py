"""The page that tells what can still be switched without Home Assistant."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from types import MappingProxyType
from typing import Any
from unittest.mock import patch

import pytest
from homeassistant.auth.models import User
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import condition, trigger
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util

from custom_components.opus_greennet.const import DOMAIN
from custom_components.opus_greennet.without_ha import (
    COMMAND,
    DATA_READY,
    async_setup_without_ha,
)
from custom_components.opus_greennet.without_ha.automations import Automations
from custom_components.opus_greennet.without_ha.outputs import async_outputs
from custom_components.opus_greennet.without_ha.presses import (
    ButtonPresses,
    async_forget_presses,
    async_forget_saved_presses,
    async_presses,
    async_remove_presses,
    store,
)
from tests.fake_gateway import EURID, FakeGateway, device_object, telegram
from tests.ha_helpers import setup_bridge, wait_until
from tests.test_link_plan import _entry, _socket, admin

__all__ = ["admin"]

BUTTONS = "F6-03-01"
WALL = "FE001001"
OLD_GATEWAY = "05AABB01"
ONE, TWO, THREE, FOUR = "019D5001", "019D5002", "019D5003", "019D5004"
ONE_CHANNEL = ["D2-01-01", BUTTONS]
TWO_CHANNELS = ["D2-01-11", BUTTONS]
DIMMER = ["D2-01-03", BUTTONS]
BLIND = ["D2-05-02", BUTTONS]


def _actuator(
    device_id: str,
    eep: list[str],
    *inbound: dict[str, Any],
    settings: dict[str, Any] | None = None,
    linked: bool = True,
    **fields: Any,
) -> dict[str, Any]:
    """Return an actuator with its links and settings as the gateway lists them."""
    if linked:
        fields["linkTables"] = {
            "inbound": list(inbound),
            "outbound": [{"deviceId": EURID, "eep": eep[0]}],
        }
    if settings is not None:
        fields["configuration"] = {
            "parameters": [{"key": k, "value": v} for k, v in settings.items()]
        }
    return device_object(device_id, eep, **fields)


def _helper(hass: HomeAssistant, domain: str, options: dict[str, Any]) -> ConfigEntry:
    """Add a helper of Home Assistant without setting it up."""
    helper = ConfigEntry(
        version=1,
        minor_version=1,
        domain=domain,
        title="Ceiling",
        data={},
        source="user",
        unique_id=None,
        options=options,
        discovery_keys=MappingProxyType({}),
        subentries_data=None,
    )
    hass.config_entries._entries[helper.entry_id] = helper
    return helper


def _shown_as_light(hass: HomeAssistant, entity_id: str) -> ConfigEntry:
    """Add the helper that shows a switch as a light."""
    options = {"entity_id": entity_id, "target_domain": "light"}
    return _helper(hass, "switch_as_x", options)


def _off(**settings: Any) -> dict[str, Any]:
    """Return settings with every button of the actuator switched off."""
    return {
        "functionRockerA": "inactive",
        "functionRockerB": "inactive",
        "functionExternalInput": "inactive",
        **settings,
    }


async def _outputs(
    hass: HomeAssistant, gateway: FakeGateway, *devices: dict[str, Any]
) -> dict[str, dict[str, Any]]:
    """Set up a gateway with these devices and return its outputs by key."""
    gateway.devices = list(devices)
    await setup_bridge(hass, gateway)
    (answer,) = async_outputs(hass)
    assert answer["loaded"]
    return {output["key"]: output for output in answer["outputs"]}


def _ways(output: dict[str, Any]) -> list[tuple[str, str | None, bool]]:
    return [(way["kind"], way["rocker"], way["sure"]) for way in output["ways"]]


# ── The button on the actuator ───────────────────────────────────────────────


async def test_the_own_button_is_a_setting_of_the_actuator(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    outputs = await _outputs(
        hass,
        gateway,
        # As every switch of one installation reports it: 0 is no listed value.
        _actuator(
            ONE,
            ONE_CHANNEL,
            settings={"functionRockerA": 0, "functionRockerB": "channel1"},
        ),
        _actuator(
            TWO,
            TWO_CHANNELS,
            settings=_off(functionRockerA="channelsAll", functionRockerB="channel2"),
        ),
        _actuator(THREE, BLIND, settings=_off()),
    )
    assert {key: (o["status"], _ways(o)) for key, o in outputs.items()} == {
        f"{ONE}_0": ("device", [("own", "B", True)]),
        f"{TWO}_0": ("device", [("own", "A", True)]),
        f"{TWO}_1": ("device", [("own", "A", True), ("own", "B", True)]),
        f"{THREE}_0": ("none", []),
    }


async def test_a_window_contact_does_not_move_a_blind(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """It only keeps the blind up while the window is open."""
    contacts = (_entry("0190BB01", "D5-00-01"), _entry("0190BB02", "F6-10-00"))
    outputs = await _outputs(
        hass, gateway, _actuator(ONE, BLIND, *contacts, settings=_off())
    )
    assert outputs[f"{ONE}_0"]["status"] == "none"
    assert _ways(outputs[f"{ONE}_0"]) == []


async def test_a_window_contact_can_switch_a_lamp(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """Only a blind takes it as a lock."""
    contact = _entry("0190BB01", "D5-00-01")
    outputs = await _outputs(
        hass, gateway, _actuator(ONE, ONE_CHANNEL, contact, settings=_off())
    )
    (way,) = outputs[f"{ONE}_0"]["ways"]
    assert way["source"]["id"].endswith("BB01")
    assert outputs[f"{ONE}_0"]["status"] != "none"


async def test_a_button_whose_function_is_not_known_is_not_counted(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    outputs = await _outputs(
        hass,
        gateway,
        # Not read yet, a value nobody knows, and a device without buttons.
        _actuator(ONE, ONE_CHANNEL),
        _actuator(TWO, ONE_CHANNEL, settings=_off(functionRockerA=0)),
        _actuator(THREE, ["D2-01-01"], settings={"ledColor": "red"}),
    )
    assert {key: o["status"] for key, o in outputs.items()} == {
        f"{ONE}_0": "unsure",
        f"{TWO}_0": "unsure",
        f"{THREE}_0": "none",
    }
    for key in (f"{ONE}_0", f"{TWO}_0"):
        (way,) = outputs[key]["ways"]
        assert (way["kind"], way["reason"]) == ("own", "setting_unknown")


async def test_a_dimmer_without_such_a_setting_keeps_its_button(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """These dimmers list settings, but none that takes the button away."""
    outputs = await _outputs(
        hass, gateway, _actuator(ONE, DIMMER, settings={"rampingTime": 2.0})
    )
    output = outputs[f"{ONE}_0"]
    assert (output["status"], output["kind"]) == ("device", "light")
    assert _ways(output) == [("own", None, True)]


async def test_a_locked_actuator_is_not_certain(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    outputs = await _outputs(
        hass,
        gateway,
        _actuator(
            ONE,
            ONE_CHANNEL,
            settings=_off(functionRockerB="channel1"),
            states=[{"key": "localControl", "value": "off"}],
        ),
        _actuator(
            TWO,
            BLIND,
            settings=_off(functionRockerB="channel1"),
            states=[{"key": "lockingMode", "value": "block"}],
        ),
    )
    assert outputs[f"{ONE}_0"]["status"] == "unsure"
    assert outputs[f"{ONE}_0"]["ways"][0]["reason"] == "locked"
    assert (outputs[f"{TWO}_0"]["status"], outputs[f"{TWO}_0"]["blocked"]) == (
        "unsure",
        True,
    )


async def test_a_wired_button_is_only_a_possibility(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    outputs = await _outputs(
        hass,
        gateway,
        _actuator(ONE, ONE_CHANNEL, settings=_off(functionExternalInput="channel1")),
        _actuator(
            TWO,
            ONE_CHANNEL,
            settings=_off(
                functionRockerB="channel1",
                functionExternalInput="channel1",
                operationMode="timer",
            ),
        ),
    )
    first, second = outputs[f"{ONE}_0"], outputs[f"{TWO}_0"]
    # The input is active from the factory, so it promises nothing.
    assert first["status"] == "none"
    assert [way["kind"] for way in first["ways"]] == ["input"]
    # Not worth a word where a button works anyway.
    assert [way["kind"] for way in second["ways"]] == ["own"]
    assert (first["timer"], second["timer"]) == (False, True)


# ── Linked wall switches and sensors ─────────────────────────────────────────


@pytest.mark.parametrize(
    ("links", "status", "effects"),
    [
        ([_entry(WALL, rocker="A0AI", centralOff="false")], "works", []),
        ([_entry(WALL, rocker="A0AI", centralOff="true")], "partly", ["off"]),
        (
            [
                _entry(WALL, rocker="A0AI", centralOff="true"),
                _entry(WALL, rocker="B0BI", centralOn="true"),
            ],
            "works",
            [],
        ),
        ([_entry(WALL, rocker="A0AI", centralDown="true")], "partly", ["down"]),
        ([_entry("0181AA01", "A5-07-03")], "partly", ["automatic"]),
        # A motion detector that sends like a wall switch.
        ([_entry(WALL, smartMotionSensor="true")], "partly", ["automatic"]),
        # A button next to a sensor: it is not only the sensor.
        (
            [
                _entry(WALL, rocker="A0AI", centralOff="true"),
                _entry("0181AA01", "A5-07-03"),
            ],
            "partly",
            ["off"],
        ),
        # Neither a button nor a sensor.
        ([_entry(FOUR, "D2-01-01")], "unsure", []),
        # Not listed by the gateway, like many wall switches.
        ([_entry("FE0099AA", rocker="A0AI")], "works", []),
        # Actuators report to it: an old gateway learned in like a button.
        ([_entry(OLD_GATEWAY, rocker="A0AI")], "unsure", []),
        # A gateway or a radio stick.
        ([_entry("FF9B0001", rocker="A0AI")], "none", []),
    ],
)
async def test_what_a_link_can_do(
    hass: HomeAssistant,
    gateway: FakeGateway,
    links: list[dict[str, Any]],
    status: str,
    effects: list[str],
) -> None:
    outputs = await _outputs(
        hass,
        gateway,
        _actuator(ONE, ONE_CHANNEL, *links, settings=_off()),
        _actuator(
            FOUR,
            ["D2-01-01"],
            settings=_off(),
            linkTables={"outbound": [{"deviceId": OLD_GATEWAY, "eep": "D2-01-01"}]},
            linked=False,
        ),
        device_object(WALL, "F6-02-01", friendly_id="Hall"),
        device_object("0181AA01", "A5-07-03"),
    )
    output = outputs[f"{ONE}_0"]
    assert (output["status"], output["effects"]) == (status, effects)


async def test_the_button_of_another_actuator_is_named(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    outputs = await _outputs(
        hass,
        gateway,
        _actuator(
            ONE,
            ONE_CHANNEL,
            _entry(TWO, BUTTONS, rocker="A0AI"),
            _entry(TWO, BUTTONS, rocker="A0AI"),
            settings=_off(),
        ),
        _actuator(TWO, BLIND, settings=_off(), friendly_id="Blind"),
    )
    output = outputs[f"{ONE}_0"]
    assert output["status"] == "works"
    # The same link twice in the table is one button.
    (way,) = output["ways"]
    assert (way["kind"], way["rocker"], way["source"]["name"]) == (
        "device",
        "A",
        "Blind",
    )


async def test_a_link_belongs_to_its_channel(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    outputs = await _outputs(
        hass,
        gateway,
        _actuator(
            ONE, TWO_CHANNELS, _entry(WALL, rocker="A0AI", channel=1), settings=_off()
        ),
        _actuator(TWO, TWO_CHANNELS, _entry(WALL, rocker="B0BI"), settings=_off()),
        device_object(WALL, "F6-02-01"),
    )
    assert {key: o["status"] for key, o in outputs.items()} == {
        f"{ONE}_0": "none",
        f"{ONE}_1": "works",
        f"{TWO}_0": "unsure",
        f"{TWO}_1": "unsure",
    }
    assert outputs[f"{TWO}_1"]["ways"][0]["reason"] == "channel_unknown"


async def test_missing_link_tables_are_no_missing_switches(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    gateway.devices = [
        _actuator(ONE, ONE_CHANNEL, settings=_off(), linked=False),
        device_object(WALL, "F6-02-01", friendly_id="Hall"),
        device_object("05110001", "D1-4B-04"),
    ]
    await setup_bridge(hass, gateway)
    (answer,) = async_outputs(hass)
    # Heating zones regulate on their own and are not rated.
    (output,) = answer["outputs"]
    assert (output["status"], output["links_unknown"]) == ("unsure", True)
    assert answer["links_missing"]
    assert answer["heating"]
    assert [switch["name"] for switch in answer["idle_switches"]] == ["Hall"]


async def test_a_linked_switch_does_not_need_home_assistant(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    await _outputs(
        hass,
        gateway,
        _actuator(ONE, ONE_CHANNEL, _entry(WALL, rocker="A0AI"), settings=_off()),
        device_object(WALL, "F6-02-01"),
    )
    (answer,) = async_outputs(hass)
    assert answer["idle_switches"] == []
    assert not answer["links_missing"]


@pytest.mark.parametrize("own", [False, True])
async def test_a_sensor_or_a_central_command_does_not_replace_a_button(
    hass: HomeAssistant, gateway: FakeGateway, own: bool
) -> None:
    settings = _off(functionRockerB="channel1") if own else _off()
    outputs = await _outputs(
        hass,
        gateway,
        _actuator(
            ONE,
            ONE_CHANNEL,
            _entry(WALL, rocker="A0AI", centralOff="true"),
            settings=settings,
        ),
        device_object(WALL, "F6-02-01"),
    )
    assert outputs[f"{ONE}_0"]["status"] == ("device" if own else "partly")


# ── The last press ───────────────────────────────────────────────────────────


def _press(device_id: str, button: str) -> Any:
    return telegram(device_id, [{"key": button, "value": "pressed"}])["telegram"]


async def test_the_last_press_is_named_and_survives_a_restart(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    gateway.devices = [
        _actuator(
            ONE,
            TWO_CHANNELS,
            settings=_off(functionRockerA="channel1", functionRockerB="channel2"),
        )
    ]
    entry = await setup_bridge(hass, gateway)

    def pressed() -> list[bool]:
        ((one, two),) = (item["outputs"] for item in async_outputs(hass))
        return [output["ways"][0]["pressed"] is not None for output in (one, two)]

    assert pressed() == [False, False]
    coordinator = entry.runtime_data.coordinator
    coordinator._telegrams._report_telegram(_press(ONE, "buttonA0"))
    assert pressed() == [True, False]
    # Two buttons at once name no rocker, a stranger no device.
    coordinator._telegrams._report_telegram(_press(ONE, "multipleButtons"))
    coordinator._telegrams._report_telegram(_press("019D5999", "buttonB0"))
    assert pressed() == [True, False]

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert pressed() == [True, False]

    # Removed while the gateway is not loaded.
    assert await hass.config_entries.async_unload(entry.entry_id)
    await async_forget_saved_presses(hass, entry.entry_id, ONE)
    assert await store(hass, entry.entry_id).async_load() == {}
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert pressed() == [False, False]
    entry.runtime_data.coordinator._telegrams._report_telegram(_press(ONE, "buttonA0"))
    assert pressed() == [True, False]
    async_forget_presses(hass, entry.entry_id, ONE)
    assert async_presses(hass, entry.entry_id).of(ONE) == {}
    await async_remove_presses(hass, entry.entry_id)
    assert async_presses(hass, entry.entry_id).of(ONE) == {}
    assert await store(hass, entry.entry_id).async_load() is None


async def test_the_event_entity_remembers_a_press_from_before(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    await _outputs(
        hass,
        gateway,
        _actuator(ONE, ONE_CHANNEL, settings=_off(functionRockerB="channel1")),
    )
    entity_id = er.async_get(hass).async_get_entity_id(
        "event", DOMAIN, f"{EURID}_{ONE}_buttons"
    )
    assert entity_id is not None
    at = "2026-12-24T14:05:00+00:00"
    hass.states.async_set(entity_id, at, {"event_type": "buttonBI_released"})
    ((output,),) = (item["outputs"] for item in async_outputs(hass))
    (way,) = output["ways"]
    assert (way["proof"], way["pressed"]) == (True, at)


async def test_odd_or_unreadable_files_do_no_harm(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    saved = store(hass, "odd")
    good = "2026-12-24T14:05:00+00:00"
    odd: Any = {ONE: {"A": good, "B": "x", "Z": good, "C": 5}, TWO: []}
    await saved.async_save(odd)
    presses = ButtonPresses()
    await presses.async_restore(saved)
    assert list(presses.of(ONE)) == ["A"]
    assert presses.of(TWO) == {}
    # An older press changes nothing, and one on the same day is not worth saving.
    at = presses.of(ONE)["A"]
    presses.add(ONE, "A", at - timedelta(days=3))
    assert presses.of(ONE)["A"] == at
    presses.add(ONE, "A", at + timedelta(hours=1))
    assert not presses._unsaved
    presses.add(ONE, "A", at + timedelta(days=2))
    presses.add(ONE, "B", at)
    with patch.object(saved, "async_save", side_effect=OSError("disk")):
        await presses.async_close()
    assert "could not be saved: OSError" in caplog.text
    # Nothing is left to save, and nothing to save it in.
    await presses.async_close()


async def test_a_button_pressed_all_the_time_is_saved_every_day(
    hass: HomeAssistant,
) -> None:
    saved = store(hass, "often")
    presses = ButtonPresses()
    await presses.async_restore(saved)
    start = datetime(2026, 12, 1, 8, tzinfo=UTC)
    with patch.object(saved, "async_delay_save") as delay:
        for hour in range(0, 72, 6):
            presses.add(ONE, "A", start + timedelta(hours=hour))
            if presses._unsaved:
                delay.call_args.args[0]()
    assert delay.call_count == 4


async def test_presses_that_cannot_be_deleted_are_reported(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    with patch(
        "custom_components.opus_greennet.without_ha.presses.Store.async_load",
        side_effect=NotImplementedError,
    ):
        await async_forget_saved_presses(hass, "entry", ONE)
    assert "could not be deleted: NotImplementedError" in caplog.text


async def test_a_press_is_saved_after_a_while(hass: HomeAssistant) -> None:
    saved = store(hass, "later")
    presses = ButtonPresses()
    await presses.async_restore(saved)
    with patch.object(saved, "async_delay_save") as delay:
        presses.add(ONE, "A", dt_util.utcnow())
        presses.add(ONE, "B", dt_util.utcnow())
    delay.assert_called_once()
    assert set(delay.call_args.args[0]()[ONE]) == {"A", "B"}
    assert not presses._unsaved


async def test_a_file_that_cannot_be_read_does_not_stop_the_setup(
    hass: HomeAssistant, gateway: FakeGateway, caplog: pytest.LogCaptureFixture
) -> None:
    with patch.object(
        ButtonPresses, "async_restore", side_effect=NotImplementedError("newer")
    ):
        await _outputs(hass, gateway, _actuator(ONE, ONE_CHANNEL, settings=_off()))
    assert "could not be read: NotImplementedError" in caplog.text


# ── Automations ──────────────────────────────────────────────────────────────


async def test_the_automations_that_are_missing_are_named(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    await _outputs(
        hass,
        gateway,
        _actuator(ONE, ONE_CHANNEL, settings=_off()),
        _actuator(TWO, ONE_CHANNEL, settings=_off()),
    )
    registry = er.async_get(hass)
    switch = registry.async_get_entity_id("switch", DOMAIN, f"{EURID}_{ONE}")
    assert switch is not None
    entity = registry.async_get(switch)
    assert entity is not None
    assert entity.device_id is not None

    def action(target: dict[str, str]) -> dict[str, Any]:
        return {"action": "homeassistant.turn_on", "target": target}

    hass.states.async_set("group.odd", "on", {"entity_id": switch})
    # Groups can contain each other.
    hass.states.async_set("group.house", "on", {"entity_id": ["group.all"]})
    hass.states.async_set("group.all", "on", {"entity_id": [switch, "group.house"]})
    # Home Assistant does this at its start.
    await trigger.async_setup(hass)
    await condition.async_setup(hass)
    event = {"trigger": "event", "event_type": "test"}
    targets: dict[str, dict[str, Any]] = {
        "Evening": {"entity_id": switch},
        "all off": {"entity_id": "group.house"},
        "By device": {"device_id": entity.device_id},
        "Other": {"entity_id": "light.other"},
        "Paused": {"entity_id": switch},
        "Lamp": {"entity_id": "light.switch_as_x_lamp"},
    }
    assert await async_setup_component(
        hass,
        "automation",
        {
            "automation": [
                {
                    "alias": name,
                    "id": name,
                    "initial_state": name != "Paused",
                    "triggers": [event],
                    "actions": [action(target)],
                }
                for name, target in targets.items()
            ]
        },
    )
    await hass.async_block_till_done()
    # "Show as light" of Home Assistant stands for the switch.
    lamp = registry.async_get_or_create(
        "light", "switch_as_x", "lamp", config_entry=_shown_as_light(hass, switch)
    )
    hass.states.async_set("group.lamps", "on", {"entity_id": [lamp.entity_id]})
    found = Automations(hass)
    found.add_helper(switch, str(lamp.config_entry_id))
    assert found._stand_ins[switch] == {"group.all", lamp.entity_id}
    ((one, two),) = (item["outputs"] for item in async_outputs(hass))
    assert one["automations"] == ["all off", "By device", "Evening", "Lamp"]
    assert two["automations"] == []


async def test_a_group_counts_while_the_gateway_is_away(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """Without an available member the state of a group does not name them."""
    await _outputs(hass, gateway, _actuator(ONE, ONE_CHANNEL, settings=_off()))
    registry = er.async_get(hass)
    switch = registry.async_get_entity_id("switch", DOMAIN, f"{EURID}_{ONE}")
    assert switch is not None
    entity = registry.async_get(switch)
    assert entity is not None
    helper = _helper(hass, "group", {"entities": [entity.id, "light.other"]})
    group = registry.async_get_or_create(
        "switch", "group", "all", config_entry=helper
    ).entity_id
    hass.states.async_set(group, "unavailable")
    assert Automations(hass)._stand_ins[switch] == {group}


# ── Names ────────────────────────────────────────────────────────────────────


async def test_outputs_are_called_and_shown_as_in_home_assistant(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    await _outputs(
        hass, gateway, _actuator(ONE, TWO_CHANNELS, settings=_off(), states=[])
    )
    registry = er.async_get(hass)
    first, second = (
        registry.async_get_entity_id("switch", DOMAIN, f"{EURID}_{ONE}_ch{channel}")
        for channel in range(2)
    )
    assert first is not None
    assert second is not None
    area = ar.async_get(hass).async_create("Kitchen")
    registry.async_update_entity(first, area_id=area.id)
    hass.states.async_set(first, "on", {"friendly_name": "Ceiling"})
    hass.states.async_remove(second)
    # "Show as light" of Home Assistant.
    _shown_as_light(hass, first)

    ((one, two),) = (gateway["outputs"] for gateway in async_outputs(hass))
    assert (one["name"], one["channel"], one["area"], one["kind"]) == (
        "Ceiling",
        None,
        "Kitchen",
        "light",
    )
    # Without a state the device and the channel have to do.
    assert (two["name"], two["channel"], two["area"], two["kind"]) == (
        f"Device {ONE}",
        2,
        None,
        "switch",
    )

    # An output that is switched off in Home Assistant is not in use.
    registry.async_update_entity(second, disabled_by=er.RegistryEntryDisabler.USER)
    ((only,),) = (gateway["outputs"] for gateway in async_outputs(hass))
    assert only["name"] == "Ceiling"
    registry.async_remove(first)
    ((again,),) = (gateway["outputs"] for gateway in async_outputs(hass))
    assert (again["name"], again["channel"]) == (f"Device {ONE}", 1)


# ── Command ──────────────────────────────────────────────────────────────────


async def test_no_page_without_the_frontend(hass: HomeAssistant) -> None:
    await async_setup_without_ha(hass)
    assert DATA_READY not in hass.data


async def test_only_administrators_see_it_and_nothing_is_sent(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
) -> None:
    gateway.devices = [
        _actuator(ONE, ONE_CHANNEL, _entry("05AABBCC", rocker="A0AI"), settings=_off())
    ]
    entry = await setup_bridge(hass, gateway)
    await hass.http.start()
    await wait_until(lambda: gateway.stream_count == 1)
    # The first user owns the instance and always counts as an administrator.
    user = await hass.auth.async_create_user("User", group_ids=["system-users"])
    gateway.requests.clear()

    async def ask(who: User) -> dict[str, Any]:
        async with _socket(hass, who) as ws:
            await ws.send_json({"id": 1, "type": COMMAND})
            answer: dict[str, Any] = await ws.receive_json(timeout=10)
            return answer

    answer = await ask(admin)
    ((output,),) = (item["outputs"] for item in answer["result"]["gateways"])
    assert output["ways"][0]["source"]["id"] == "…BBCC"
    # An unknown address may be the password of another gateway.
    assert "05AABBCC" not in json.dumps(answer).upper()
    assert (await ask(user))["error"]["code"] == "unauthorized"
    # Only the regular health check may run in the meantime.
    assert {path for _, path, _ in gateway.requests} <= {"/system/uptime"}

    await hass.config_entries.async_unload(entry.entry_id)
    (gone,) = (await ask(admin))["result"]["gateways"]
    assert (gone["loaded"], gone["outputs"]) == (False, [])
