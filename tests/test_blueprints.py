"""Blueprints shipped in ``blueprints/automation/opus_greennet``.

The blueprints are not loaded by the integration; users import them. These
tests keep them valid: the files satisfy Home Assistant's blueprint schema, use
only declared inputs, point at this repository, and behave as described when
Home Assistant runs them as automations.
"""

from __future__ import annotations

import asyncio
import json
import shutil
from collections.abc import Callable
from datetime import timedelta
from hashlib import md5
from pathlib import Path
from types import MappingProxyType
from typing import Any
from unittest.mock import AsyncMock, patch

import probatio as vol
import pytest
from homeassistant.components.blueprint.models import Blueprint
from homeassistant.components.blueprint.schemas import BLUEPRINT_SCHEMA
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CoreState, HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import condition, template, translation, trigger
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from homeassistant.util.yaml import extract_inputs, load_yaml_dict

from custom_components.opus_greennet.const import BUTTON_KEYS, markdown_text
from tests.ha_helpers import wait_until

ROOT = Path(__file__).resolve().parents[1]
BLUEPRINT_DIR = ROOT / "blueprints/automation/opus_greennet"
BLUEPRINTS = sorted(BLUEPRINT_DIR.glob("*.yaml"))
SOURCE_PREFIX = (
    "https://github.com/kegelmeier/ha-opus-greennet/blob/main/"
    "blueprints/automation/opus_greennet/"
)
WATER_LEAK = ["water_leak_warning.yaml", "water_leak_warning_de.yaml"]
HANDLE_POSITIONS = {"open", "closed", "tilted"}


def _version(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in text.split("."))


def test_the_expected_blueprints_exist() -> None:
    assert {path.name for path in BLUEPRINTS} == {
        "button_to_light.yaml",
        "simple_sun_shading.yaml",
        "simple_sun_shading.de.yaml",
        "health_notification.yaml",
        "health_notification_de.yaml",
        "water_leak_warning.yaml",
        "water_leak_warning_de.yaml",
        "window_handle_blind_up.yaml",
        "window_handle_notification.yaml",
    }


@pytest.mark.parametrize("path", BLUEPRINTS, ids=lambda path: path.name)
def test_blueprint_is_valid_and_uses_only_declared_inputs(path: Path) -> None:
    data = load_yaml_dict(str(path))
    blueprint = Blueprint(
        data, path=path.name, expected_domain="automation", schema=BLUEPRINT_SCHEMA
    )

    assert extract_inputs(data) <= set(blueprint.inputs)
    metadata = data["blueprint"]
    assert metadata["source_url"] == SOURCE_PREFIX + path.name
    assert metadata["name"].startswith("Opus GreenNet: ")
    hacs = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))
    assert _version(metadata["homeassistant"]["min_version"]) <= _version(
        hacs["homeassistant"]
    )


@pytest.mark.parametrize("path", BLUEPRINTS, ids=lambda path: path.name)
def test_entity_pickers_are_limited_to_this_integration(path: Path) -> None:
    """Pickers of Opus GreenNet entities filter by integration."""
    inputs = load_yaml_dict(str(path))["blueprint"]["input"]
    for name, definition in inputs.items():
        entity = (definition.get("selector") or {}).get("entity")
        # Blinds, sensors and the helper of the sun shading may come from any brand.
        if entity is None or name in {
            "blinds",
            "cover",
            "pause_helper",
            "temperature_sensor",
            "lux_sensor",
            "door_contacts",
        }:
            continue
        assert all(f.get("integration") == "opus_greennet" for f in entity["filter"])


def test_button_choices_are_buttons_the_integration_reports() -> None:
    data = load_yaml_dict(str(BLUEPRINT_DIR / "button_to_light.yaml"))
    options = data["blueprint"]["input"]["button"]["selector"]["select"]["options"]
    values = {option["value"] for option in options}
    assert values <= set(BUTTON_KEYS)
    assert data["blueprint"]["input"]["button"]["default"] in values


@pytest.mark.parametrize(
    "name", ["window_handle_notification.yaml", "window_handle_blind_up.yaml"]
)
def test_handle_choices_are_positions_the_sensor_reports(name: str) -> None:
    inputs = load_yaml_dict(str(BLUEPRINT_DIR / name))["blueprint"]["input"]
    options = inputs["handle_states"]["selector"]["select"]["options"]
    values = {option["value"] for option in options}
    assert values <= HANDLE_POSITIONS
    assert set(inputs["handle_states"]["default"]) <= values


# ── behaviour in a running automation ──────────────────────────────────────


async def _use(
    hass: HomeAssistant,
    name: str,
    inputs: dict[str, Any],
    state: CoreState = CoreState.running,
) -> None:
    """Install a blueprint into the test config directory and use it."""
    # The shared hass fixture starts only the managers the integration needs.
    hass.set_state(state)
    template.async_setup(hass)
    translation.async_setup(hass)
    await asyncio.gather(condition.async_setup(hass), trigger.async_setup(hass))
    target = Path(hass.config.path("blueprints/automation/opus_greennet"))
    target.mkdir(parents=True, exist_ok=True)
    shutil.copy(BLUEPRINT_DIR / name, target / name)
    assert await async_setup_component(
        hass,
        "automation",
        {
            "automation": {
                "use_blueprint": {"path": f"opus_greennet/{name}", "input": inputs}
            }
        },
    )
    await hass.async_block_till_done()


def _record(hass: HomeAssistant, domain: str, service: str) -> list[ServiceCall]:
    calls: list[ServiceCall] = []
    hass.services.async_register(domain, service, calls.append)
    return calls


async def test_rocker_button_toggles_the_light_on_every_press(
    hass: HomeAssistant,
) -> None:
    calls = _record(hass, "light", "toggle")
    await _use(
        hass,
        "button_to_light.yaml",
        {
            "button_event": "event.hall_rocker",
            "button": "buttonAI",
            "light_target": {"entity_id": "light.hall"},
            "light_action": "toggle",
        },
    )

    async def fire(event_type: str, stamp: str) -> None:
        hass.states.async_set("event.hall_rocker", stamp, {"event_type": event_type})
        await hass.async_block_till_done()

    await fire("buttonAI_pressed", "2026-11-05T10:00:00.000+00:00")
    assert [call.data["entity_id"] for call in calls] == [["light.hall"]]
    await fire("buttonAI_released", "2026-11-05T10:00:01.000+00:00")
    await fire("buttonA0_pressed", "2026-11-05T10:00:02.000+00:00")
    assert len(calls) == 1
    # The same button pressed again is its own event.
    await fire("buttonAI_pressed", "2026-11-05T10:00:03.000+00:00")
    assert len(calls) == 2
    # Returning from a gateway outage restores the old timestamp without firing.
    hass.states.async_set("event.hall_rocker", "unavailable")
    await hass.async_block_till_done()
    await fire("buttonAI_pressed", "2026-11-05T10:00:03.000+00:00")
    assert len(calls) == 2


async def test_a_press_during_a_slow_command_counts_too(hass: HomeAssistant) -> None:
    toggles: list[ServiceCall] = []

    async def toggle(call: ServiceCall) -> None:
        toggles.append(call)
        await asyncio.sleep(0.2)

    hass.services.async_register("light", "toggle", toggle)
    hass.states.async_set("event.hall_rocker", "unknown")
    await _use(
        hass,
        "button_to_light.yaml",
        {
            "button_event": "event.hall_rocker",
            "light_target": {"entity_id": "light.hall"},
        },
    )
    for second in range(2):
        hass.states.async_set(
            "event.hall_rocker",
            f"2026-11-05T10:00:0{second}.000+00:00",
            {"event_type": "buttonAI_pressed"},
        )
        await asyncio.sleep(0.05)
    assert len(toggles) == 1
    await hass.async_block_till_done()
    assert len(toggles) == 2


async def test_rocker_button_fires_on_first_press_from_unknown(
    hass: HomeAssistant,
) -> None:
    calls = _record(hass, "light", "toggle")
    hass.states.async_set("event.hall_rocker", "unknown")
    await _use(
        hass,
        "button_to_light.yaml",
        {
            "button_event": "event.hall_rocker",
            "button": "buttonAI",
            "light_target": {"entity_id": "light.hall"},
            "light_action": "toggle",
        },
    )
    hass.states.async_set(
        "event.hall_rocker",
        "2026-11-05T10:00:00.000+00:00",
        {"event_type": "buttonAI_pressed"},
    )
    await hass.async_block_till_done()
    assert len(calls) == 1


async def test_rocker_button_can_switch_on_instead_of_toggling(
    hass: HomeAssistant,
) -> None:
    toggled = _record(hass, "light", "toggle")
    switched_on = _record(hass, "light", "turn_on")
    await _use(
        hass,
        "button_to_light.yaml",
        {
            "button_event": "event.hall_rocker",
            "button": "buttonB0",
            "light_target": {"entity_id": "light.hall"},
            "light_action": "turn_on",
        },
    )
    hass.states.async_set(
        "event.hall_rocker", "2026-11-05T10:00:00.000+00:00", {"event_type": "x"}
    )
    hass.states.async_set(
        "event.hall_rocker",
        "2026-11-05T10:00:01.000+00:00",
        {"event_type": "buttonB0_pressed"},
    )
    await hass.async_block_till_done()
    assert len(switched_on) == 1
    assert not toggled


async def test_tilted_window_handle_sends_the_notification(
    hass: HomeAssistant,
) -> None:
    messages = _record(hass, "persistent_notification", "create")
    hass.states.async_set("sensor.window_handle_position", "closed")
    await _use(
        hass,
        "window_handle_notification.yaml",
        {
            "handle_sensor": "sensor.window_handle_position",
            "handle_states": ["tilted"],
            "stays_for": {"hours": 0, "minutes": 0, "seconds": 0},
        },
    )

    for state in ("open", "unavailable", "unknown", "closed"):
        hass.states.async_set("sensor.window_handle_position", state)
        await hass.async_block_till_done()
    assert not messages

    hass.states.async_set("sensor.window_handle_position", "tilted")
    await hass.async_block_till_done()
    assert len(messages) == 1
    assert messages[0].data["title"] == "Window"

    # Returning to tilted after a gateway outage does not send a second alert.
    hass.states.async_set("sensor.window_handle_position", "unavailable")
    await hass.async_block_till_done()
    hass.states.async_set("sensor.window_handle_position", "tilted")
    await hass.async_block_till_done()
    assert len(messages) == 1


_HANDLE = "sensor.window_handle_position"


async def _handle_waits(hass: HomeAssistant) -> list[ServiceCall]:
    """Notify about a handle that stays tilted for a second."""
    messages = _record(hass, "persistent_notification", "create")
    await _use(
        hass,
        "window_handle_notification.yaml",
        {"handle_sensor": _HANDLE, "stays_for": {"seconds": 1}},
    )
    return messages


async def test_a_short_outage_does_not_hide_a_window_left_tilted(
    hass: HomeAssistant,
) -> None:
    hass.states.async_set(_HANDLE, "closed")
    messages = await _handle_waits(hass)
    hass.states.async_set(_HANDLE, "tilted")
    await _settle()
    hass.states.async_set(_HANDLE, "unavailable")
    await asyncio.sleep(0.8)
    assert not messages
    hass.states.async_set(_HANDLE, "tilted")
    await _settle()
    assert len(messages) == 1

    # Another outage does not send it again.
    hass.states.async_set(_HANDLE, "unavailable")
    await _settle()
    hass.states.async_set(_HANDLE, "tilted")
    await asyncio.sleep(1.2)
    assert len(messages) == 1

    hass.states.async_set(_HANDLE, "closed")
    await _settle()
    hass.states.async_set(_HANDLE, "tilted")
    await asyncio.sleep(1.2)
    assert len(messages) == 2
    hass.states.async_set(_HANDLE, "closed")
    await _settle()


@pytest.mark.parametrize("after", ["closed", "open"])
async def test_a_window_closed_within_the_waiting_time_sends_nothing(
    hass: HomeAssistant, after: str
) -> None:
    hass.states.async_set(_HANDLE, "closed")
    messages = await _handle_waits(hass)
    hass.states.async_set(_HANDLE, "tilted")
    await _settle()
    hass.states.async_set(_HANDLE, "unavailable")
    await _settle()
    hass.states.async_set(_HANDLE, after)
    await asyncio.sleep(1.2)
    assert not messages


@pytest.mark.parametrize(
    ("stays_for", "told"),
    [({"seconds": 1}, "0:00:01 (1.0)"), ({"seconds": 0}, "0:00:00 (0.0)")],
)
async def test_the_message_can_name_the_waiting_time(
    hass: HomeAssistant, stays_for: dict[str, int], told: str
) -> None:
    hass.states.async_set(_HANDLE, "closed")
    messages = _record(hass, "notify", "phone")
    text = "{{ waiting_time }} ({{ waiting_seconds }})"
    await _use(
        hass,
        "window_handle_notification.yaml",
        {
            "handle_sensor": _HANDLE,
            "stays_for": stays_for,
            "notification": [{"action": "notify.phone", "data": {"message": text}}],
        },
    )
    hass.states.async_set(_HANDLE, "tilted")
    await wait_until(lambda: bool(messages))
    assert messages[0].data["message"] == told
    hass.states.async_set(_HANDLE, "closed")
    await _settle()


async def test_a_window_tilted_during_an_outage_is_noticed_after_it(
    hass: HomeAssistant,
) -> None:
    hass.states.async_set(_HANDLE, "unavailable")
    messages = await _handle_waits(hass)
    hass.states.async_set(_HANDLE, "tilted")
    await _settle()
    assert not messages
    await asyncio.sleep(1)
    assert len(messages) == 1
    hass.states.async_set(_HANDLE, "closed")
    await _settle()


async def test_opened_window_handle_moves_only_blinds_that_are_not_fully_open(
    hass: HomeAssistant,
) -> None:
    opened = _record(hass, "cover", "open_cover")
    hass.states.async_set("sensor.window_handle_position", "closed")
    hass.states.async_set("cover.closed_blind", "closed", {"current_position": 0})
    hass.states.async_set("cover.half_blind", "open", {"current_position": 40})
    hass.states.async_set("cover.open_blind", "open", {"current_position": 100})
    hass.states.async_set("cover.opening_blind", "opening", {"current_position": 30})
    hass.states.async_set("cover.offline_blind", "unavailable")
    await _use(
        hass,
        "window_handle_blind_up.yaml",
        {
            "handle_sensor": "sensor.window_handle_position",
            "handle_states": ["open", "tilted"],
            "blinds": [
                "cover.closed_blind",
                "cover.half_blind",
                "cover.open_blind",
                "cover.opening_blind",
                "cover.offline_blind",
            ],
        },
    )

    # Returning from a gateway outage does not open blinds.
    hass.states.async_set("sensor.window_handle_position", "unavailable")
    await hass.async_block_till_done()
    hass.states.async_set("sensor.window_handle_position", "tilted")
    await hass.async_block_till_done()
    assert not opened

    hass.states.async_set("sensor.window_handle_position", "closed")
    await hass.async_block_till_done()
    hass.states.async_set("sensor.window_handle_position", "tilted")
    await hass.async_block_till_done()
    assert [call.data["entity_id"] for call in opened] == [
        ["cover.closed_blind"],
        ["cover.half_blind"],
    ]


async def test_a_blind_that_does_not_answer_does_not_hold_back_the_others(
    hass: HomeAssistant,
) -> None:
    opened: list[str] = []

    async def open_cover(call: ServiceCall) -> None:
        opened.extend(call.data["entity_id"])
        if call.data["entity_id"] == ["cover.a"]:
            raise HomeAssistantError("no answer")

    hass.services.async_register("cover", "open_cover", open_cover)
    hass.states.async_set("sensor.handle", "closed")
    for blind in ("cover.a", "cover.b"):
        hass.states.async_set(blind, "closed", {"current_position": 0})
    await _use(
        hass,
        "window_handle_blind_up.yaml",
        {"handle_sensor": "sensor.handle", "blinds": ["cover.a", "cover.b"]},
    )
    hass.states.async_set("sensor.handle", "open")
    await hass.async_block_till_done()
    assert opened == ["cover.a", "cover.b"]


async def test_water_leak_warns_once_and_not_on_an_outage(
    hass: HomeAssistant,
) -> None:
    messages = _record(hass, "persistent_notification", "create")
    hass.states.async_set("binary_sensor.basement_water_leak", "off")
    await _use(
        hass,
        "water_leak_warning.yaml",
        {
            "leak_sensors": ["binary_sensor.basement_water_leak"],
            "repeat_minutes": 0,
        },
    )

    hass.states.async_set("binary_sensor.basement_water_leak", "unavailable")
    await hass.async_block_till_done()
    assert not messages

    hass.states.async_set("binary_sensor.basement_water_leak", "on")
    await hass.async_block_till_done()
    assert len(messages) == 1
    assert messages[0].data["title"] == "Water leak"


async def test_a_water_leak_switches_off_a_socket(hass: HomeAssistant) -> None:
    """The warning takes any action, in both languages."""
    switched = _record(hass, "switch", "turn_off")
    hass.states.async_set("binary_sensor.basement_water_leak", "off")
    await _use(
        hass,
        "water_leak_warning_de.yaml",
        {
            "leak_sensors": ["binary_sensor.basement_water_leak"],
            "warning": [
                {
                    "action": "switch.turn_off",
                    "target": {"entity_id": "switch.washing_machine"},
                }
            ],
        },
    )

    hass.states.async_set("binary_sensor.basement_water_leak", "on")
    await hass.async_block_till_done()
    assert [call.data["entity_id"] for call in switched] == [["switch.washing_machine"]]


def test_both_languages_of_the_water_leak_do_the_same() -> None:
    def without_texts(node: Any) -> Any:
        if isinstance(node, dict):
            return {
                key: without_texts(value)
                for key, value in _without_texts(node).items()
                if key not in {"title", "message"}
            }
        if isinstance(node, list):
            return [without_texts(item) for item in node]
        return node

    english, german = (load_yaml_dict(str(BLUEPRINT_DIR / name)) for name in WATER_LEAK)
    for data in (english, german):
        (warning,) = data["blueprint"]["input"]["warning"]["default"]
        assert set(warning["data"]) == {"title", "message"}
    assert without_texts(english) == without_texts(german)


LEAK, SECOND_LEAK = "binary_sensor.basement", "binary_sensor.kitchen"
ROUND = 2.1


def _runs(hass: HomeAssistant) -> int:
    """Return how many runs of the only automation are active."""
    (automation,) = hass.states.async_all("automation")
    return int(automation.attributes["current"])


@pytest.fixture
def seconds_for_minutes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Let the next round of the water leak warning come after a second."""
    for name in WATER_LEAK:
        text = (BLUEPRINT_DIR / name).read_text(encoding="utf-8")
        assert text.count(' minutes: "{{') == 1
        (tmp_path / name).write_text(
            text.replace(' minutes: "{{', ' seconds: "{{'), encoding="utf-8"
        )
    monkeypatch.setattr("tests.test_blueprints.BLUEPRINT_DIR", tmp_path)


@pytest.mark.usefixtures("seconds_for_minutes")
@pytest.mark.parametrize("name", WATER_LEAK)
async def test_a_failing_message_neither_stops_the_siren_nor_the_repeats(
    hass: HomeAssistant, name: str
) -> None:
    siren = _record(hass, "siren", "turn_on")
    notes = _record(hass, "persistent_notification", "create")

    async def fail(call: ServiceCall) -> None:
        raise HomeAssistantError("the phone is away")

    hass.services.async_register("notify", "phone", fail)
    hass.states.async_set(LEAK, "off")
    await _use(
        hass,
        name,
        {
            "leak_sensors": [LEAK],
            "warning": [{"action": "notify.phone", "data": {"message": "x"}}],
            "protection": [
                {"action": "siren.turn_on", "target": {"entity_id": "siren.a"}}
            ],
            "repeat_minutes": 2,
        },
    )
    hass.states.async_set(LEAK, "on")
    await _settle()
    assert len(siren) == 1
    assert _runs(hass) == 1
    assert len(notes) == 1

    await asyncio.sleep(ROUND)
    assert len(siren) == 2

    hass.states.async_set(LEAK, "off")
    await _settle()
    assert _runs(hass) == 0


@pytest.mark.usefixtures("seconds_for_minutes")
@pytest.mark.parametrize("name", WATER_LEAK)
@pytest.mark.parametrize("event", ["homeassistant_started", "automation_reloaded"])
async def test_a_leak_reported_before_the_start_is_warned_about(
    hass: HomeAssistant, name: str, event: str
) -> None:
    messages = _record(hass, "persistent_notification", "create")
    hass.states.async_set(LEAK, "on", {"friendly_name": "Basement"})
    hass.states.async_set(SECOND_LEAK, "on", {"friendly_name": "Kitchen"})
    hass.states.async_set("binary_sensor.attic", "unavailable")
    sensors = [LEAK, SECOND_LEAK, "binary_sensor.attic"]
    if event == "homeassistant_started":
        await _use(
            hass,
            name,
            {"leak_sensors": sensors, "repeat_minutes": 2},
            state=CoreState.starting,
        )
        hass.bus.async_fire("homeassistant_started")
    else:
        await _use(hass, name, {"leak_sensors": sensors, "repeat_minutes": 2})
        hass.bus.async_fire(event)
    await _settle()
    assert len(messages) == 1
    # The notification is Markdown and shows the comma alone.
    assert "Basement\\, Kitchen" in messages[0].data["message"]

    # Another reload leaves the warning to the run that is active.
    hass.bus.async_fire("automation_reloaded")
    hass.states.async_set(LEAK, "off")
    await _settle()
    assert len(messages) == 1
    assert _runs(hass) == 1
    await asyncio.sleep(ROUND)
    assert len(messages) == 2
    assert "Basement" not in messages[1].data["message"]
    hass.states.async_set(SECOND_LEAK, "off")
    await _settle()
    assert _runs(hass) == 0


@pytest.mark.parametrize("name", WATER_LEAK)
async def test_a_message_of_your_own_also_works_at_the_start(
    hass: HomeAssistant, name: str
) -> None:
    """What a trigger of a sensor offers is there after a start, too."""
    messages = _record(hass, "notify", "phone")
    notes = _record(hass, "persistent_notification", "create")
    hass.states.async_set(
        LEAK, "on", {"friendly_name": "Oma's cellar", "device_class": "moisture"}
    )
    texts = {
        "name": "{{ trigger.to_state.attributes.friendly_name }}",
        "kind": "{{ trigger.to_state.attributes.device_class }}",
        "changed": "{{ trigger.to_state.last_changed | as_timestamp }}",
        "updated": "{{ (trigger.to_state.last_updated | as_datetime).isoformat() }}",
    }
    await _use(
        hass,
        name,
        {
            "leak_sensors": [LEAK],
            "warning": [{"action": "notify.phone", "data": texts}],
        },
        state=CoreState.starting,
    )
    hass.bus.async_fire("homeassistant_started")
    await _settle()
    assert not notes
    (message,) = messages
    state = hass.states.get(LEAK)
    assert state is not None
    assert message.data["name"] == "Oma's cellar"
    assert message.data["kind"] == "moisture"
    assert message.data["changed"] == pytest.approx(state.last_changed.timestamp())
    assert message.data["updated"] == state.last_updated.isoformat()


async def test_a_reload_does_not_repeat_a_warning_that_was_given_once(
    hass: HomeAssistant,
) -> None:
    messages = _record(hass, "persistent_notification", "create")
    hass.states.async_set(LEAK, "off")
    await _use(hass, WATER_LEAK[0], {"leak_sensors": [LEAK]})
    hass.states.async_set(LEAK, "on")
    await _settle()
    hass.bus.async_fire("automation_reloaded")
    await _settle()
    assert len(messages) == 1


async def test_outages_during_a_leak_do_not_hide_a_second_leak(
    hass: HomeAssistant,
) -> None:
    messages = _record(hass, "persistent_notification", "create")
    hass.states.async_set(LEAK, "off")
    hass.states.async_set(SECOND_LEAK, "off")
    await _use(
        hass,
        WATER_LEAK[0],
        {"leak_sensors": [LEAK, SECOND_LEAK], "repeat_minutes": 5},
    )
    hass.states.async_set(LEAK, "on")
    await _settle()
    for _ in range(30):
        hass.states.async_set(LEAK, "unavailable")
        await asyncio.sleep(0.02)
        assert _runs(hass) == 1
        warned = len(messages)
        hass.states.async_set(LEAK, "on")
        # The new run warns, and the one before it ends.
        await wait_until(
            lambda warned=warned: len(messages) > warned and _runs(hass) == 1
        )
    before = len(messages)
    hass.states.async_set(SECOND_LEAK, "on")
    await _settle()
    assert len(messages) == before + 1
    assert _runs(hass) == 2
    hass.states.async_set(LEAK, "off")
    hass.states.async_set(SECOND_LEAK, "off")
    await _settle()
    assert _runs(hass) == 0


# ── simple sun shading ─────────────────────────────────────────────────────

# Texts a user reads. Everything else must be identical in both languages.
_TEXT_KEYS = {"name", "description", "alias", "label", "source_url", "stop"}


def _without_texts(node: Any) -> Any:
    if isinstance(node, dict):
        return {
            key: _without_texts(value)
            for key, value in node.items()
            if key not in _TEXT_KEYS
        }
    if isinstance(node, list):
        return [_without_texts(item) for item in node]
    return node


def test_the_german_sun_shading_only_differs_in_its_texts() -> None:
    english = load_yaml_dict(str(BLUEPRINT_DIR / "simple_sun_shading.yaml"))
    german = load_yaml_dict(str(BLUEPRINT_DIR / "simple_sun_shading.de.yaml"))
    assert _without_texts(german) == _without_texts(english)
    assert german["blueprint"]["name"] != english["blueprint"]["name"]


def test_sun_shading_never_closes_the_blind_completely() -> None:
    inputs = load_yaml_dict(str(BLUEPRINT_DIR / "simple_sun_shading.yaml"))[
        "blueprint"
    ]["input"]
    shade = inputs["basic_section"]["input"]["shade_position"]
    assert shade["selector"]["number"]["min"] >= 10
    assert 25 <= shade["default"] <= 30


_SHADING = {
    "cover": "cover.blind",
    "pause_helper": "input_datetime.pause",
    "manual_events": ["event.rocker"],
    "use_time": False,
    "lux_sensor": "sensor.lux",
    "lux_threshold": 20000,
    "start_delay": {"hours": 0, "minutes": 0, "seconds": 0},
    "end_delay": {"hours": 0, "minutes": 0, "seconds": 0},
}


async def _settle() -> None:
    """Let runs progress. A shading run waits for ever, so no block_till_done."""
    await asyncio.sleep(0.4)


async def _shading_setup(
    hass: HomeAssistant, name: str, position: int, **inputs: Any
) -> list[int]:
    """Use the blueprint; return the list of positions the blind was sent to."""
    sent: list[int] = []

    @callback
    def set_position(call: ServiceCall) -> None:
        sent.append(call.data["position"])
        hass.states.async_set(
            "cover.blind",
            "open" if call.data["position"] else "closed",
            {"current_position": call.data["position"]},
        )

    hass.services.async_register("cover", "set_cover_position", set_position)
    hass.services.async_register("cover", "stop_cover", lambda call: None)
    hass.states.async_set("cover.blind", "open", {"current_position": position})
    hass.states.async_set("sensor.lux", "100", {"unit_of_measurement": "lx"})
    hass.states.async_set("sun.sun", "above_horizon", {"azimuth": 180, "elevation": 40})
    hass.states.async_set("event.rocker", "2026-11-14T10:00:00.000+00:00", {})
    assert await async_setup_component(
        hass,
        "input_datetime",
        {"input_datetime": {"pause": {"has_date": True, "initial": "2020-01-01"}}},
    )
    await _use(hass, name, {**_SHADING, **inputs})
    return sent


def _bright(hass: HomeAssistant, lux: str) -> None:
    hass.states.async_set("sensor.lux", lux, {"unit_of_measurement": "lx"})


@pytest.mark.parametrize(
    "name", ["simple_sun_shading.yaml", "simple_sun_shading.de.yaml"]
)
async def test_sun_shading_closes_to_the_shade_position_and_goes_back(
    hass: HomeAssistant, name: str
) -> None:
    sent = await _shading_setup(hass, name, 80)

    _bright(hass, "30000")
    await _settle()
    assert sent == [30]

    _bright(hass, "100")
    await _settle()
    assert sent == [30, 80]


async def test_sun_shading_keeps_shading_in_the_hysteresis_band(
    hass: HomeAssistant,
) -> None:
    sent = await _shading_setup(hass, "simple_sun_shading.yaml", 80)
    _bright(hass, "30000")
    await _settle()
    # 17000 is below the start limit but above the lowered keep limit (15000).
    _bright(hass, "17000")
    await _settle()
    assert sent == [30]


@pytest.fixture
def short_wait(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Let the look after a start or a reload come at once, not after a minute."""
    for path in BLUEPRINT_DIR.glob("simple_sun_shading*.yaml"):
        text = path.read_text(encoding="utf-8")
        assert text.count("| float, 60] | max") == 1
        (tmp_path / path.name).write_text(
            text.replace("| float, 60] | max", "| float, 1] | max"), encoding="utf-8"
        )
    monkeypatch.setattr("tests.test_blueprints.BLUEPRINT_DIR", tmp_path)


@pytest.mark.usefixtures("short_wait")
@pytest.mark.parametrize(
    "name", ["simple_sun_shading.yaml", "simple_sun_shading.de.yaml"]
)
@pytest.mark.parametrize("starts", ["before", "meanwhile"])
async def test_a_reload_leaves_the_blind_to_the_run_that_is_active(
    hass: HomeAssistant, name: str, starts: str
) -> None:
    """Whoever opened the blind by hand meanwhile does not see it close again."""
    sent = await _shading_setup(hass, name, 80)
    if starts == "meanwhile":
        hass.bus.async_fire("automation_reloaded")
        await _settle()
    _bright(hass, "30000")
    await _settle()
    assert sent == [30]
    hass.states.async_set("cover.blind", "open", {"current_position": 100})
    if starts == "before":
        hass.bus.async_fire("automation_reloaded")
    await asyncio.sleep(1.5)
    assert sent == [30]


@pytest.mark.usefixtures("short_wait")
async def test_a_reload_alone_shades_when_it_is_time(hass: HomeAssistant) -> None:
    sent = await _shading_setup(
        hass,
        "simple_sun_shading.yaml",
        80,
        start_delay={"hours": 0, "minutes": 0, "seconds": 0},
    )
    # Bright already while Home Assistant starts, so the trigger does not fire.
    await hass.services.async_call(
        "automation",
        "turn_off",
        {"entity_id": "all", "stop_actions": True},
        blocking=True,
    )
    _bright(hass, "30000")
    await _settle()
    await hass.services.async_call(
        "automation", "turn_on", {"entity_id": "all"}, blocking=True
    )
    await _settle()
    assert not sent
    hass.bus.async_fire("automation_reloaded")
    # Due after a second; a busy computer may need longer.
    for _ in range(100):
        if sent:
            break
        await asyncio.sleep(0.1)
    assert sent == [30]


async def test_a_press_on_the_chosen_rocker_pauses_the_day(
    hass: HomeAssistant,
) -> None:
    sent = await _shading_setup(hass, "simple_sun_shading.yaml", 80)

    for kind, extra in (
        ("buttonBI_pressed", {}),
        ("buttonAI_released", {}),
        ("buttonAI_pressed", {"channel": 1}),
    ):
        hass.states.async_set(
            "event.rocker",
            f"2026-11-14T10:00:0{len(extra)}.{len(kind)}+00:00",
            {"event_type": kind, **extra},
        )
        await _settle()
    assert hass.states.get("input_datetime.pause").state == "2020-01-01"

    hass.states.async_set(
        "event.rocker",
        "2026-11-14T10:01:00.000+00:00",
        {"event_type": "buttonAI_pressed"},
    )
    await _settle()
    assert hass.states.get("input_datetime.pause").state == dt_util.now().strftime(
        "%Y-%m-%d"
    )

    _bright(hass, "30000")
    await _settle()
    assert not sent


@pytest.mark.parametrize(
    ("name", "rockers", "event_type"),
    [
        ("simple_sun_shading.yaml", ["A"], "buttonAI_pressed"),
        ("simple_sun_shading.de.yaml", ["A", "B"], "buttonBI_pressed"),
    ],
)
async def test_a_press_during_shading_cancels_the_return_drive(
    hass: HomeAssistant, name: str, rockers: list[str], event_type: str
) -> None:
    sent = await _shading_setup(hass, name, 80, manual_rockers=rockers)
    _bright(hass, "30000")
    await _settle()
    hass.states.async_set(
        "event.rocker",
        "2026-11-14T10:01:00.000+00:00",
        {"event_type": event_type},
    )
    await _settle()
    _bright(hass, "100")
    await _settle()
    assert sent == [30]


@pytest.mark.parametrize(
    ("previous", "paused"), [("unknown", True), ("unavailable", False)]
)
async def test_shading_distinguishes_first_press_from_reconnect(
    hass: HomeAssistant, previous: str, paused: bool
) -> None:
    """A first press pauses shading, but a restored event must not."""
    sent = await _shading_setup(hass, "simple_sun_shading.yaml", 80)
    hass.states.async_set("event.rocker", previous)
    await _settle()
    hass.states.async_set(
        "event.rocker",
        "2026-11-14T10:01:00.000+00:00",
        {"event_type": "buttonAI_pressed"},
    )
    await _settle()
    _bright(hass, "30000")
    await _settle()
    assert sent == ([] if paused else [30])


@pytest.mark.parametrize("contact", ["on", "unknown", "unavailable"])
async def test_shading_requests_stop_when_contact_no_longer_reports_closed(
    hass: HomeAssistant, contact: str
) -> None:
    """An interrupted drive must not send a second move when the sun fades."""
    door = "binary_sensor.door"
    hass.states.async_set(door, "off")
    await _shading_setup(hass, "simple_sun_shading.yaml", 80, door_contacts=[door])
    calls: list[tuple[str, list[str]]] = []

    @callback
    def track_drive(call: ServiceCall) -> None:
        calls.append((call.service, call.data["entity_id"]))
        if call.service == "set_cover_position":
            hass.states.async_set("cover.blind", "closing", {"current_position": 60})
        else:
            hass.states.async_set("cover.blind", "open", {"current_position": 30})

    hass.services.async_register("cover", "set_cover_position", track_drive)
    hass.services.async_register("cover", "stop_cover", track_drive)
    _bright(hass, "30000")
    await wait_until(lambda: len(calls) == 1)
    hass.states.async_set(door, contact)
    await wait_until(lambda: len(calls) >= 2, timeout=2)
    _bright(hass, "100")
    await _settle()
    assert calls == [
        ("set_cover_position", ["cover.blind"]),
        ("stop_cover", ["cover.blind"]),
    ]


@pytest.mark.parametrize("contact", ["on", "unknown", "unavailable"])
async def test_shading_waits_for_confirmed_closed_contact(
    hass: HomeAssistant, contact: str
) -> None:
    hass.states.async_set("binary_sensor.door", contact)
    sent = await _shading_setup(
        hass, "simple_sun_shading.yaml", 80, door_contacts=["binary_sensor.door"]
    )
    _bright(hass, "30000")
    await _settle()
    assert not sent

    hass.states.async_set("binary_sensor.door", "off")
    await _settle()
    assert sent == [30]


@pytest.mark.parametrize(
    "name", ["simple_sun_shading.yaml", "simple_sun_shading.de.yaml"]
)
@pytest.mark.parametrize("moves", [True, False])
async def test_a_lost_answer_does_not_end_the_watch_over_the_door(
    hass: HomeAssistant, name: str, moves: bool
) -> None:
    """The blind may move although the command reports an error."""
    door = "binary_sensor.door"
    hass.states.async_set(door, "off")
    await _shading_setup(hass, name, 80, door_contacts=[door])
    calls: list[str] = []

    async def drive(call: ServiceCall) -> None:
        calls.append(call.service)
        if call.service == "set_cover_position":
            if moves:
                hass.states.async_set(
                    "cover.blind", "closing", {"current_position": 60}
                )
            raise HomeAssistantError("no answer")

    hass.services.async_register("cover", "set_cover_position", drive)
    hass.services.async_register("cover", "stop_cover", drive)
    _bright(hass, "30000")
    await wait_until(lambda: calls == ["set_cover_position"])
    hass.states.async_set(door, "on")
    await _settle()
    _bright(hass, "100")
    await _settle()
    assert calls == ["set_cover_position", "stop_cover"]


@pytest.mark.parametrize(
    "name", ["simple_sun_shading.yaml", "simple_sun_shading.de.yaml"]
)
@pytest.mark.parametrize("returns", ["cover.blind", "sensor.lux"])
async def test_an_outage_does_not_close_a_blind_that_was_opened_meanwhile(
    hass: HomeAssistant, name: str, returns: str
) -> None:
    sent = await _shading_setup(hass, name, 80)
    _bright(hass, "30000")
    await _settle()
    assert sent == [30]
    hass.states.async_set("cover.blind", "open", {"current_position": 100})
    await _settle()

    before = hass.states.get(returns)
    assert before is not None
    hass.states.async_set(returns, "unavailable")
    await _settle()
    hass.states.async_set(returns, before.state, before.attributes)
    await _settle()
    assert sent == [30]


async def test_shading_starts_when_the_blind_comes_back_and_no_run_is_active(
    hass: HomeAssistant,
) -> None:
    sent = await _shading_setup(hass, "simple_sun_shading.yaml", 80)
    hass.states.async_set("cover.blind", "unavailable")
    _bright(hass, "30000")
    await _settle()
    assert not sent
    hass.states.async_set("cover.blind", "open", {"current_position": 80})
    await _settle()
    assert sent == [30]


async def test_sun_shading_neither_closes_fully_nor_raises_a_closed_blind(
    hass: HomeAssistant,
) -> None:
    # A value below the minimum, written into the file by hand, is lifted to 10.
    sent = await _shading_setup(hass, "simple_sun_shading.yaml", 100, shade_position=0)
    _bright(hass, "30000")
    await _settle()
    assert sent == [10]

    # Another automation closes the blind completely: it is not raised again.
    hass.states.async_set("cover.blind", "closed", {"current_position": 0})
    _bright(hass, "100")
    await _settle()
    assert sent == [10]


# ── the message to the phone ───────────────────────────────────────────────

SYSTEM, BACKUP = "sensor.opus_system_state", "sensor.opus_backup_state"
PLATFORM = (
    "homeassistant.components.device_automation.{}.async_get_device_automation_platform"
)


class _MobileApp:
    """Stands in for the phone's integration, which needs packages of its own."""

    ACTION_SCHEMA = cv.DEVICE_ACTION_BASE_SCHEMA.extend(
        {
            vol.Required("type"): "notify",
            vol.Required("message"): cv.template,
            vol.Optional("title"): cv.template,
            vol.Optional("data"): cv.template_complex,
        }
    )

    def __init__(self) -> None:
        self.messages: list[dict[str, Any]] = []

    async def async_call_action_from_config(
        self, hass: HomeAssistant, config: Any, variables: Any, context: Any
    ) -> None:
        self.messages.append(
            {
                key: template.render_complex(config[key], variables)
                for key in ("title", "message", "data")
            }
        )


def _ago(minutes: float) -> str:
    return (dt_util.utcnow() - timedelta(minutes=minutes)).isoformat()


def _system(hass: HomeAssistant, state: str, since: float = 0, **names: Any) -> None:
    """Show a system state whose latest part was added ``since`` minutes ago."""
    attributes = {"devices": [], "problems": [], "unexpected_changes": [], **names}
    shown = _ago(since) if state != "ok" else None
    attributes["since"] = shown
    attributes["problem_since"] = shown if attributes["problems"] else None
    for kind, called in (
        ("devices", "devices"),
        ("problems", "problems"),
        ("changes", "unexpected_changes"),
    ):
        attributes.setdefault(
            f"{kind}_since",
            [{"name": name, "since": shown} for name in attributes[called] if shown],
        )
    hass.states.async_set(SYSTEM, state, attributes)


@pytest.fixture
async def phone(hass: HomeAssistant) -> Any:
    """Use the blueprint with a phone; returns what starts it and the messages."""
    app = _MobileApp()
    entry = ConfigEntry(
        data={},
        discovery_keys=MappingProxyType({}),
        domain="mobile_app",
        minor_version=1,
        options={},
        source="user",
        subentries_data=(),
        title="Phone",
        unique_id=None,
        version=1,
    )
    hass.config_entries._entries[entry.entry_id] = entry
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={("mobile_app", "phone")}
    )

    async def use(
        name: str = "health_notification.yaml", **inputs: Any
    ) -> list[dict[str, Any]]:
        await _use(
            hass,
            name,
            {
                "phone": device.id,
                "system_state": SYSTEM,
                "backup_state": BACKUP,
                **inputs,
            },
        )
        return app.messages

    with (
        patch(PLATFORM.format("helpers"), AsyncMock(return_value=app)),
        patch(PLATFORM.format("action"), AsyncMock(return_value=app)),
    ):
        yield use


async def _look(hass: HomeAssistant) -> None:
    """Let the automation look, as it does every few minutes."""
    await hass.async_block_till_done()
    await hass.services.async_call(
        "automation",
        "trigger",
        {"entity_id": hass.states.async_entity_ids(["automation"])[0]}
        | {"skip_condition": False},
        blocking=True,
    )
    await hass.async_block_till_done()


async def _look_at(hass: HomeAssistant, **problems: float) -> None:
    """Show backup problems that began so many minutes ago, then look."""
    since = {state: _ago(minutes) for state, minutes in problems.items()}
    hass.states.async_set(BACKUP, next(iter(since), "ok"), {"problems": since})
    await _look(hass)


async def test_the_phone_is_told_once_about_each_thing(
    hass: HomeAssistant, phone: Callable[..., Any]
) -> None:
    _system(hass, "ok")
    hass.states.async_set(BACKUP, "ok", {"problems": {}})
    messages = await phone("health_notification_de.yaml")

    # Not long enough yet.
    _system(hass, "attention", 5, devices=["Dose"])
    await _look(hass)
    assert not messages
    _system(hass, "attention", 16, devices=["Dose"], unexpected_changes=["Licht"])
    await _look(hass)
    assert len(messages) == 1
    assert messages[0]["title"] == "OPUS: bitte ansehen"
    assert messages[0]["message"] == (
        "Diese Geräte fallen auf: Dose\nUnerwartet geändert: Licht"
    )
    assert messages[0]["data"]["clickAction"] == "/opus-backup/start"

    # Gone for a moment, a reload, a restart: nothing new was added.
    for state in ("ok", "attention", "unavailable", "attention"):
        if state == "unavailable":
            hass.states.async_set(SYSTEM, state)
        else:
            _system(hass, state, 16, devices=["Dose"])
        await _look(hass)
    assert len(messages) == 1


async def test_a_device_name_is_no_markup_on_the_phone(
    hass: HomeAssistant, phone: Callable[..., Any]
) -> None:
    """Phones show HTML in a message as formatted text or as a link."""
    _system(hass, "ok")
    hass.states.async_set(BACKUP, "ok", {"problems": {}})
    messages = await phone()
    name = "<a href='https://example.com'>Lamp</a>"
    _system(hass, "attention", 16, devices=[name], unexpected_changes=[name])
    await _look(hass)
    assert messages[0]["message"].count("Lamp") == 2
    assert "<" not in messages[0]["message"]


async def test_a_short_outage_is_not_reported(
    hass: HomeAssistant, phone: Callable[..., Any]
) -> None:
    hass.states.async_set(SYSTEM, "ok")
    hass.states.async_set(BACKUP, "ok")
    messages = await phone()
    hass.states.async_set(SYSTEM, "offline")
    await _look(hass)
    assert not messages
    hass.states.async_set(SYSTEM, "ok")
    await _look(hass)
    long_ago = (dt_util.utcnow() - timedelta(minutes=16)).timestamp()
    hass.states.async_set(SYSTEM, "offline", timestamp=long_ago)
    await _look(hass)
    (message,) = messages
    assert message["message"] == ("Home Assistant has no connection to the gateway.")


async def test_an_outage_hides_nothing_and_a_short_one_is_not_named(
    hass: HomeAssistant, phone: Callable[..., Any]
) -> None:
    _system(hass, "ok")
    hass.states.async_set(BACKUP, "ok", {"problems": {}})
    messages = await phone()
    # The device is due during an outage that is not worth a message yet.
    _system(hass, "offline", 16, devices=["Dose"])
    await _look(hass)
    assert [m["message"] for m in messages] == ["These devices stand out: Dose"]
    # Later both have lasted, a backup that has just failed has not.
    hass.states.async_set(BACKUP, "failed", {"problems": {"failed": _ago(1)}})
    known = hass.states.get(SYSTEM)
    assert known is not None
    _system(hass, "ok")
    long_ago = (dt_util.utcnow() - timedelta(minutes=15)).timestamp()
    hass.states.async_set(SYSTEM, "offline", known.attributes, timestamp=long_ago)
    await _look(hass)
    assert messages[1:] and messages[1]["message"] == (
        "Home Assistant has no connection to the gateway.\n"
        "These devices stand out: Dose"
    )


async def test_a_backup_that_failed_is_reported_with_the_text_of_its_state(
    hass: HomeAssistant, phone: Callable[..., Any]
) -> None:
    hass.states.async_set(SYSTEM, "ok")
    messages = await phone(gateway="House")
    # Whoever makes no backups is not told, but is told that nothing is copied.
    await _look_at(hass, missing=60)
    assert not messages
    await _look_at(hass, missing=60, not_copied=16)
    assert [m["message"] for m in messages] == [
        "The backups are not copied to the network storage."
    ]
    assert messages[0]["title"] == "House: please have a look"
    # Another one comes and goes: the first is not new because of that.
    await _look_at(hass, failed=1, not_copied=30)
    await _look_at(hass, not_copied=30)
    assert len(messages) == 1


async def test_each_automation_has_a_message_of_its_own(
    hass: HomeAssistant, phone: Callable[..., Any]
) -> None:
    _system(hass, "problem", 60, devices=["Dose"], problems=["Dose"])
    messages = await phone()
    await _look(hass)
    (entity_id,) = hass.states.async_entity_ids(["automation"])
    tag = messages[0]["data"]["tag"]
    assert tag == f"opus_greennet_{md5(entity_id.encode()).hexdigest()}"
    # Apple refuses the whole message above that.
    assert len(tag) <= 64


def test_the_phone_message_is_the_same_in_both_languages() -> None:
    """The files differ in their texts only, so that a fix reaches both."""

    def without_texts(name: str) -> tuple[Any, set[str]]:
        data = load_yaml_dict(str(BLUEPRINT_DIR / name))
        texts = data["variables"].pop("text")
        for key in ("name", "description", "source_url"):
            del data["blueprint"][key]
        for field in data["blueprint"]["input"].values():
            del field["name"], field["description"]
        for step in (*data["conditions"], *data["actions"]):
            del step["alias"]
        return data, set(texts)

    english = without_texts("health_notification.yaml")
    assert english == without_texts("health_notification_de.yaml")


def test_the_phone_message_does_not_wait_for_a_change() -> None:
    """What became due unseen, before a start or while switched off, is found."""
    data = load_yaml_dict(str(BLUEPRINT_DIR / "health_notification.yaml"))
    assert data["triggers"] == [{"trigger": "time_pattern", "minutes": "/5"}]


async def test_only_problems_if_that_is_chosen(
    hass: HomeAssistant, phone: Callable[..., Any]
) -> None:
    _system(hass, "ok")
    hass.states.async_set(BACKUP, "ok")
    messages = await phone(attention=False)
    _system(hass, "attention", 16, devices=["Dose"])
    await _look(hass)
    assert not messages
    names = [f"Lampe {number}" for number in range(7)]
    _system(
        hass,
        "problem",
        16,
        devices=[*names, "Dose"],
        problems=names,
        unexpected_changes=["Licht"],
    )
    await _look(hass)
    (message,) = messages
    assert message["message"] == (
        "These devices stand out: Lampe 0, Lampe 1, Lampe 2, Lampe 3, Lampe 4 "
        "and 2 more"
    )


async def test_a_new_finding_does_not_hold_up_an_older_one(
    hass: HomeAssistant, phone: Callable[..., Any]
) -> None:
    """With a device that comes and goes, no message would ever be sent."""
    _system(hass, "ok")
    hass.states.async_set(BACKUP, "ok", {"problems": {}})
    messages = await phone()
    since = [{"name": "Dose", "since": _ago(16)}, {"name": "Lampe", "since": _ago(1)}]
    _system(hass, "attention", 1, devices=["Dose", "Lampe"], devices_since=since)
    await _look(hass)
    assert [m["message"] for m in messages] == ["These devices stand out: Dose"]


@pytest.mark.parametrize(
    ("name", "inputs", "expected"),
    [
        (
            "water_leak_warning.yaml",
            {"leak_sensors": ["sensor.named"]},
            "{} reports a water leak.",
        ),
        (
            "water_leak_warning_de.yaml",
            {"leak_sensors": ["sensor.named"]},
            "{} meldet Wasser.",
        ),
        (
            "window_handle_notification.yaml",
            {"handle_sensor": "sensor.named", "handle_states": ["on"]},
            "{}: on",
        ),
    ],
)
async def test_a_device_name_is_no_markdown_in_the_notification(
    hass: HomeAssistant, name: str, inputs: dict[str, Any], expected: str
) -> None:
    messages = _record(hass, "persistent_notification", "create")
    shown = "Küche 1 [x](http://192.0.2.1) ![](a) <b>*_`~\\"
    hass.states.async_set("sensor.named", "off", {"friendly_name": shown})
    await _use(hass, name, inputs)
    hass.states.async_set("sensor.named", "on", {"friendly_name": shown})
    await wait_until(lambda: messages)
    assert messages[0].data["message"] == expected.format(markdown_text(shown))
