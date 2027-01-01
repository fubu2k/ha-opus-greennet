"""Work out how each output can be switched while Home Assistant is down.

Two things keep working on their own: the button on the actuator itself, whose
function is a setting of the actuator, and wall switches in its link table. Both
are known from the device list, so nothing is asked for here. The button on the
actuator may be out of reach or not even mounted, so the last press received of it
is named too. What is not known is named as such.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import datetime
from functools import cache
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import entity_registry as er

from ..alarm_outputs import async_is_alarm_anywhere
from ..const import (
    DOMAIN,
    KEY_FUNCTION_EXTERNAL_INPUT,
    KEY_FUNCTION_ROCKER_A,
    KEY_FUNCTION_ROCKER_B,
    KEY_OPERATION_MODE,
    ROCKER_EEP_PREFIXES,
)
from ..coordinator import OpusGreenNetCoordinator
from ..enocean_device import EnOceanDevice
from ..link_plan.plan import DATA_KEYS, async_build_plan
from ..system_check.checks import OPERATION_MODE_TIMER
from ..told_apart import without_repeat
from .automations import Automations
from .presses import async_last_presses

KINDS = frozenset({"light", "switch", "cover"})
# Window contacts and handles, as in the link tables of a blind.
LOCKING_EEPS = frozenset({"D5-00-01", "F6-10-00"})
OWN_ROCKERS = {"A": KEY_FUNCTION_ROCKER_A, "B": KEY_FUNCTION_ROCKER_B}
# Channels a button or input of the actuator can be set to, counted from 0.
FUNCTION_CHANNELS: dict[object, tuple[int, ...]] = {
    "channel1": (0,),
    "channel2": (1,),
    "channelsAll": (0, 1),
    "inactive": (),
}
UNLOCKED = "unblock"
# What a central command can do, by the role in the link table.
CENTRAL = {
    "centralOn": "on",
    "centralOff": "off",
    "centralUp": "up",
    "centralDown": "down",
}
OPPOSITES = ({"on", "off"}, {"up", "down"})
FULL, AUTOMATIC = "full", "automatic"
WALL = frozenset({"switch", "device"})

type Way = dict[str, Any]
# The last press of each rocker, by the ID of the device.
type Presses = Callable[[str], dict[str, datetime]]


def _way(kind: str, *, sure: bool = True, **details: Any) -> Way:
    # ``pressed`` is the last press; whoever cannot be heard has no ``proof``.
    return {
        "kind": kind,
        "sure": sure,
        "effects": [FULL],
        "proof": True,
        "pressed": None,
        **details,
    }


def _pressed(presses: dict[str, datetime], rocker: str | None) -> dict[str, Any]:
    """Return when a rocker was last pressed; None stands for any of them."""
    at = (
        presses.get(rocker)
        if rocker in ("A", "B", "C", "D")
        else max(presses.values(), default=None)
    )
    return {"proof": at is not None, "pressed": at and at.isoformat()}


def _own_button(
    device: EnOceanDevice, channel: int, presses: dict[str, datetime]
) -> list[Way]:
    """Return what the button on the actuator does with this output."""
    keys = {
        rocker: key
        for rocker, key in OWN_ROCKERS.items()
        if device.reported_settings and key in device.reported_settings
    }
    if not keys:
        if not device.has_secondary_rocker:
            return []
        # Dimmers without such a setting: nothing can take their button away.
        if device.reported_settings and device.entity_type == "light":
            way = _way("own", rocker=None, **_pressed(presses, None))
            return _checked_own(device, [way])
        return [_way("own", sure=False, rocker=None, reason="setting_unknown")]
    values = {rocker: device.setting_reading(key) for rocker, key in keys.items()}
    if ways := [
        _way("own", rocker=rocker, **_pressed(presses, rocker))
        for rocker, value in values.items()
        if channel in FUNCTION_CHANNELS.get(value, ())
    ]:
        return _checked_own(device, ways)
    if any(value not in FUNCTION_CHANNELS for value in values.values()):
        return [_way("own", sure=False, rocker=None, reason="setting_unknown")]
    return []


def _checked_own(device: EnOceanDevice, ways: list[Way]) -> list[Way]:
    """Mark the buttons as uncertain if the actuator reports them as locked."""
    # A setting of the whole device; either channel may report it.
    if any(channel.local_control is False for channel in device.channels.values()):
        return [{**way, "sure": False, "reason": "locked"} for way in ways]
    return ways


def _external_input(device: EnOceanDevice, channel: int) -> list[Way]:
    """Return the input for a wired button; whether one is wired is unknown."""
    value = device.setting_reading(KEY_FUNCTION_EXTERNAL_INPUT)
    if channel not in FUNCTION_CHANNELS.get(value, ()):
        return []
    return [_way("input", sure=False)]


def _effects(link: dict[str, Any], *, sensor: bool) -> list[str]:
    """Return what a link does with the output."""
    roles = {
        *link["roles"],
        # The plan has words for some roles only and passes on the others.
        *(key for key, value in link["other"] if str(value).casefold() == "true"),
    }
    if sensor or "smartMotionSensor" in roles:
        return [AUTOMATIC]
    return [effect for role, effect in CENTRAL.items() if role in roles] or [FULL]


def _linked(
    link: dict[str, Any],
    source: dict[str, Any],
    presses: Presses,
    receivers: frozenset[str],
    *,
    blind: bool,
) -> Way | None:
    """Return what a link table entry contributes, None if it switches nothing."""
    if source["state"] == "base":
        # A gateway or a radio stick, so no button to press.
        return None
    if blind and str(link["eep"]).upper() in LOCKING_EEPS:
        # An open window keeps a blind up; it moves nothing.
        return None
    effects = _effects(link, sensor=source["kind"] in ("sensor", "motion"))
    # A motion detector can send like a wall switch; its role tells.
    sensor = AUTOMATIC in effects
    button = not sensor and (
        source["kind"] == "button" or str(link["eep"]).startswith(ROCKER_EEP_PREFIXES)
    )
    if sensor:
        kind = "sensor"
    elif not button:
        kind = "other"
    else:
        # Actuators send the presses of their own button to others as well.
        kind = "device" if source["actuator"] else "switch"
    # Many wall switches are not listed by the gateway and work all the same. One
    # that actuators report to is no wall switch: it may be an old gateway.
    sure = source["state"] != "deleted" and not (
        source["state"] == "unknown" and source["key"] in receivers
    )
    return _way(
        kind,
        sure=sure and kind != "other",
        effects=effects,
        rocker=link["rocker"],
        source={key: source[key] for key in ("name", "id", "area", "kind", "state")},
        # The gateway does not hear a switch it does not list, even a named one.
        **(
            _pressed(presses(source["key"]), link["rocker"])
            if button and source["state"] == "known"
            else {}
        ),
    )


def _links_of(
    node: dict[str, Any],
    channel: int,
    nodes: dict[str, dict[str, Any]],
    links: Iterable[dict[str, Any]],
    presses: Presses,
    receivers: frozenset[str],
) -> list[Way]:
    """Return the wall switches and sensors linked to one output."""
    ways: list[Way] = []
    for link in links:
        way = _linked(
            link,
            nodes[link["source"]],
            presses,
            receivers,
            blind=node["kind"] == "cover",
        )
        if way is None:
            continue
        if node["channels"] > 1 and link["channel"] != channel + 1:
            if isinstance(link["channel"], int):
                continue
            # The table does not say which of the outputs it is.
            way |= {"sure": False, "reason": "channel_unknown"}
        if way not in ways:
            ways.append(way)
    return ways


def _is_full(effects: set[str]) -> bool:
    return FULL in effects or any(pair <= effects for pair in OPPOSITES)


def _status(ways: list[Way], *, complete: bool, blocked: bool) -> tuple[str, list[str]]:
    """Return how the output can still be switched, and what is certain of it."""
    if blocked and ways:
        return "unsure", []
    known = [way for way in ways if way["sure"]]
    if _is_full({e for way in known if way["kind"] in WALL for e in way["effects"]}):
        return "works", []
    if any(way["kind"] == "own" for way in known):
        return "device", []
    if known:
        effects = {effect for way in known for effect in way["effects"]}
        # That only a sensor switches it is not true next to a button.
        return "partly", sorted(effects - {AUTOMATIC}) or [AUTOMATIC]
    return ("unsure" if ways or not complete else "none"), []


class _Entities:
    """What Home Assistant calls the outputs, and what they are used as."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry[Any],
        coordinator: OpusGreenNetCoordinator,
    ) -> None:
        self._hass = hass
        self._entry = entry
        self._coordinator = coordinator
        self._registry = er.async_get(hass)
        self._areas = ar.async_get(hass)
        # Switches that a helper of Home Assistant shows as a light or blind.
        self._shown_as: dict[str, str] = {}
        self._automations = Automations(hass)
        for helper in hass.config_entries.async_entries("switch_as_x"):
            entity_id = er.async_resolve_entity_id(
                self._registry, str(helper.options.get("entity_id"))
            )
            domain = str(helper.options.get("target_domain"))
            if entity_id is not None and domain in KINDS:
                self._shown_as[entity_id] = domain
                self._automations.add_helper(entity_id, helper.entry_id)

    def describe(
        self, node: dict[str, Any], device: EnOceanDevice, channel: int
    ) -> dict[str, Any] | None:
        """Return name, room and kind; None if the user disabled the output."""
        several = device.channel_count > 1
        unique_id = f"{self._coordinator.eag_id}_{device.device_id}"
        entity_id = self._registry.async_get_entity_id(
            node["kind"], DOMAIN, f"{unique_id}_ch{channel}" if several else unique_id
        )
        entity = self._registry.async_get(entity_id) if entity_id else None
        described = {
            "name": node["name"] or node["id"],
            # Only named where the entity does not tell the outputs apart.
            "channel": channel + 1 if several else None,
            "area": node["area"],
            "kind": node["kind"],
            "alarm": async_is_alarm_anywhere(self._hass, device.device_id, channel),
            "automations": [],
        }
        if entity is None:
            return described
        if entity.disabled:
            return None
        if (state := self._hass.states.get(entity.entity_id)) is not None:
            described |= {"name": without_repeat(state.name), "channel": None}
        area_id = er.async_get_effective_area_id(self._hass, entity)
        if area_id and (area := self._areas.async_get_area(area_id)):
            described["area"] = area.name
        described["kind"] = self._shown_as.get(entity.entity_id, node["kind"])
        described["automations"] = self._automations.of(entity)
        return described


def _receivers(
    hass: HomeAssistant, coordinator: OpusGreenNetCoordinator
) -> frozenset[str]:
    """Return the keys the plan gives to the unknown devices actuators report to."""
    keys = hass.data.get(DATA_KEYS, {})
    return frozenset(
        keys[address]
        for device in coordinator.devices.values()
        if device.link_tables is not None
        for linked in device.link_tables.outbound
        if (address := linked.device_id.casefold()) in keys
    )


def _outputs(
    hass: HomeAssistant, entry: ConfigEntry[Any], plan: dict[str, Any]
) -> list[dict[str, Any]]:
    """Return every output of one gateway."""
    coordinator: OpusGreenNetCoordinator = entry.runtime_data.coordinator
    entities = _Entities(hass, entry, coordinator)

    @cache
    def presses(device_id: str) -> dict[str, datetime]:
        device = coordinator.get_device(device_id)
        return {} if device is None else async_last_presses(hass, entry, device)

    receivers = _receivers(hass, coordinator)
    nodes = {node["key"]: node for node in plan["devices"]}
    listening: dict[str, list[dict[str, Any]]] = {}
    for link in plan["links"]:
        if link["direction"] == "listens":
            listening.setdefault(link["target"], []).append(link)
    outputs = []
    for key, node in nodes.items():
        device = coordinator.get_device(key)
        if device is None or node["kind"] not in KINDS or node["state"] != "known":
            continue
        blocked = any(
            channel.locking_mode not in (None, UNLOCKED)
            for channel in device.channels.values()
        )
        for channel in range(device.channel_count):
            if (described := entities.describe(node, device, channel)) is None:
                continue
            ways = [
                *_own_button(device, channel, presses(key)),
                *_links_of(
                    node, channel, nodes, listening.get(key, []), presses, receivers
                ),
            ]
            complete = node["tables_known"]
            status, effects = _status(ways, complete=complete, blocked=blocked)
            if status not in ("works", "device"):
                # Active on every actuator from the factory, so no reason for hope.
                ways += _external_input(device, channel)
            outputs.append(
                {
                    **described,
                    "key": f"{key}_{channel}",
                    "status": status,
                    "effects": effects,
                    "ways": ways,
                    "links_unknown": not complete,
                    "blocked": blocked,
                    "timer": device.setting_reading(KEY_OPERATION_MODE)
                    == OPERATION_MODE_TIMER,
                }
            )
    return outputs


def _idle_switches(plan: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the wall switches that no actuator listens to directly."""
    used = {link["source"] for link in plan["links"] if link["direction"] == "listens"}
    return [
        {key: node[key] for key in ("key", "name", "id", "area")}
        for node in plan["devices"]
        if node["kind"] == "button"
        and node["state"] == "known"
        and node["key"] not in used
    ]


@callback
def async_outputs(hass: HomeAssistant) -> list[dict[str, Any]]:
    """Return the outputs of every gateway that is set up."""
    gateways = []
    for plan in async_build_plan(hass):
        entry = hass.config_entries.async_get_known_entry(plan["entry_id"])
        outputs = _outputs(hass, entry, plan) if plan["loaded"] else []
        gateways.append(
            {
                **{key: plan[key] for key in ("entry_id", "title", "loaded")},
                "outputs": outputs,
                "idle_switches": _idle_switches(plan),
                "links_missing": any(
                    node["tables_expected"] and not node["tables_known"]
                    for node in plan["devices"]
                ),
                # Rooms with their own controller are not rated.
                "heating": any(node["kind"] == "climate" for node in plan["devices"]),
            }
        )
    return gateways
