"""Link wall switches and sensors directly to actuators, or take links away.

Such a link works without Home Assistant and without the gateway. What can be
chosen comes from the link plan, which causes no radio traffic. Checking, saving
the state before, writing and reading back are those of the restore: each actuator
gets a plan that holds nothing but the chosen links.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er

from ..alarm_outputs import async_is_alarm_anywhere
from ..const import (
    CONF_EAG_ID,
    CONF_FIND_EXCLUDED,
    DEVICE_SETTINGS,
    DOMAIN,
    KEY_CHANNEL,
    KEY_FUNCTION_ROCKER_A,
    KEY_FUNCTION_ROCKER_B,
    KEY_ILLUMINATION_THRESHOLD,
    KEY_OPERATION_MODE,
    KEY_SWITCH_OFF_WARNING,
    KEY_TIMER,
)
from ..coordinator import OpusGreenNetCoordinator
from ..enocean_device import EnOceanDevice
from ..link_plan.plan import DATA_KEYS, async_build_plan
from ..system_check.checks import gateway_addresses, is_base_address
from .errors import JobError
from .gateway_engine import as_object, as_objects
from .saved_device import LOCKING_EEPS, Link, LinkEdit
from .texts import tr

# What actuators listen to, as three types of them name it with firmware 1.21.30.
# Only for the choice on the page: each actuator is asked again before writing.
WALL_SWITCHES = ("F6-02-01", "F6-03-01")
# F6-05-02 is a smoke detector, F6-05-00 a wind sensor.
_WITH_SMOKE = (*WALL_SWITCHES, "F6-05-02")
_MOTION = (
    *("A5-07-01", "A5-07-02", "A5-07-03"),
    *("A5-08-01", "A5-08-02", "A5-08-03"),
)
LINKABLE = frozenset({*_WITH_SMOKE, "F6-05-00", *LOCKING_EEPS, *_MOTION})
ACCEPTED = {
    "D2-01-01": frozenset({*_WITH_SMOKE, *_MOTION}),
    "D2-01-11": frozenset({*_WITH_SMOKE, *_MOTION}),
    "D2-01-03": frozenset(_WITH_SMOKE),
    "D2-05-02": frozenset({*_WITH_SMOKE, "F6-05-00", *LOCKING_EEPS}),
}
ROCKERS = ("A0AI", "B0BI", "C0CI", "D0DI", "all")
# Only a switch with four rockers has these.
MORE_ROCKERS = frozenset({"C0CI", "D0DI"})
ROLES = (
    "centralOn",
    "centralOff",
    "centralUp",
    "centralDown",
    "illuminationThreshold",
    "smartMotionSensor",
)
# What can be set along with a link. These are settings of the switch, not of the
# link, so all its senders and channels share them. With the lowest and highest value.
SWITCH_SETTINGS = {
    key: DEVICE_SETTINGS[key][1:]
    for key in (KEY_ILLUMINATION_THRESHOLD, KEY_TIMER, KEY_SWITCH_OFF_WARNING)
}
OPERATION_MODES = ("timer", "toggle")
# The profiles of the switches that have them.
SWITCH_EEPS = ("D2-01-01", "D2-01-11")
OWN_ROCKERS = (KEY_FUNCTION_ROCKER_A, KEY_FUNCTION_ROCKER_B)
INACTIVE, BOTH_CHANNELS = "inactive", "channelsAll"
ADDRESS_RE = re.compile(r"[0-9A-F]{8}", re.IGNORECASE)
# States of a device in the link plan that can be a sender.
SENDER_STATES = ("known", "unknown", "named", "waiting", "deleted")


@dataclass(frozen=True)
class Output:
    """An output of an actuator; the channel is None if there is only one."""

    device_id: str
    channel: int | None


@dataclass(frozen=True)
class Rules:
    """What an actuator says about the links it can hold."""

    keys: Mapping[str, list[dict[str, Any]]]
    eeps: frozenset[str]
    size: int | None


@dataclass(frozen=True)
class Sender:
    """A wall switch or sensor, with the profiles it can be linked with."""

    address: str
    eeps: tuple[str, ...]


def _plan(hass: HomeAssistant, entry_id: str) -> dict[str, Any]:
    for plan in async_build_plan(hass):
        if plan["entry_id"] == entry_id and plan["loaded"]:
            return plan
    raise JobError(tr("The gateway is not connected."))


def _home_rocker(channel: int, several: bool) -> str:
    """Return the rocker that belongs to a channel; a single switch has only B."""
    return OWN_ROCKERS[0] if several and channel == 0 else OWN_ROCKERS[1]


def own_rocker(
    values: Mapping[str, Any], channel: int | None, several: bool
) -> str | None:
    """Return whether its own rocker switches a channel: on, off or not known."""
    number = channel or 0
    if any(
        values.get(k) in (f"channel{number + 1}", BOTH_CHANNELS) for k in OWN_ROCKERS
    ):
        return "on"
    return "off" if values.get(_home_rocker(number, several)) == INACTIVE else None


def rocker_settings(
    values: Mapping[str, Any],
    uncouple: Iterable[int | None],
    couple: Iterable[int | None],
    several: bool,
) -> dict[str, str]:
    """Return what to write so that the own rockers let go of channels or take them.

    A rocker that does so already is left as it is.
    """
    after = {key: values.get(key) for key in OWN_ROCKERS}
    for channel in (number or 0 for number in uncouple):
        name, other = f"channel{channel + 1}", f"channel{2 - channel}"
        for key, value in after.items():
            if value == name:
                after[key] = INACTIVE
            elif value == BOTH_CHANNELS:
                after[key] = other if several else INACTIVE
    for channel in (number or 0 for number in couple):
        if own_rocker(after, channel, several) == "off":
            after[_home_rocker(channel, several)] = f"channel{channel + 1}"
    return {
        key: value
        for key, value in after.items()
        if isinstance(value, str) and value != values.get(key)
    }


def _own_eeps(device: EnOceanDevice) -> list[str]:
    """Return the profiles a known device can control others with."""
    names = (str(eep.get("eep")).upper() for eep in device.eeps)
    return [name for name in names if name in LINKABLE]


@callback
def async_choice(hass: HomeAssistant, entry: ConfigEntry[Any]) -> dict[str, Any]:
    """Return the senders, the outputs and the links between them (no radio)."""
    coordinator: OpusGreenNetCoordinator = entry.runtime_data.coordinator
    plan = _plan(hass, entry.entry_id)
    excluded = entry.options.get(CONF_FIND_EXCLUDED) or ()
    links = [link for link in plan["links"] if link["direction"] == "listens"]
    linked = {link["source"] for link in links}
    senders: list[dict[str, Any]] = []
    outputs: list[dict[str, Any]] = []
    for node in plan["devices"]:
        device = coordinator.get_device(node["key"])
        eeps = _own_eeps(device) if device is not None else []
        shown = {key: node[key] for key in ("key", "id", "name", "area", "kind")}
        if node["state"] in SENDER_STATES and (eeps or node["key"] in linked):
            used = {
                link["eep"].upper() for link in links if link["source"] == shown["key"]
            }
            every = {*eeps, *used}
            senders.append(
                {
                    **shown,
                    "state": node["state"],
                    "eeps": sorted(every),
                    "buttons": any(eep in WALL_SWITCHES for eep in every),
                    # An actuator has two rockers at most, whatever its profile.
                    "four": "F6-03-01" in every and not node["actuator"],
                }
            )
        if device is None or node["state"] != "known" or not node["tables_known"]:
            continue
        accepted = ACCEPTED.get((device.primary_eep or "").upper())
        several = device.channel_count > 1
        # Dimmers have other settings, and blinds are left alone.
        switch = (device.primary_eep or "").upper() in SWITCH_EEPS
        readings = {
            key: value
            for key in (*SWITCH_SETTINGS, KEY_OPERATION_MODE, *OWN_ROCKERS)
            if switch and (value := device.setting_reading(key)) is not None
        }
        outputs.extend(
            {
                **shown,
                "channel": channel + 1 if several else None,
                "output": _output_name(hass, entry, device, channel)
                if several
                else None,
                "writable": not device.read_only,
                "eeps": sorted(accepted) if accepted is not None else None,
                # Never chosen together with all others, a siren for example.
                "excluded": f"{device.device_id}_{channel}" in excluded
                or async_is_alarm_anywhere(hass, device.device_id, channel),
                "switch": switch,
                "settings": {
                    key: value
                    for key, value in readings.items()
                    if key not in OWN_ROCKERS
                },
                "own_rocker": own_rocker(readings, channel, several)
                if switch
                else None,
            }
            for channel in range(device.channel_count)
        )
    return {
        "receivers": async_receivers(hass, entry.entry_id),
        "senders": senders,
        "outputs": outputs,
        "links": [
            {key: link[key] for key in ("source", "target", "rocker", "channel")}
            # The page only knows how to set these.
            | {"roles": [role for role in ROLES if role in link["roles"]]}
            for link in links
        ],
    }


def _output_name(
    hass: HomeAssistant, entry: ConfigEntry[Any], device: EnOceanDevice, channel: int
) -> str | None:
    """Return the name the user gave to the entity of a channel."""
    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id(
        device.entity_type or "",
        DOMAIN,
        f"{entry.data[CONF_EAG_ID]}_{device.device_id}_ch{channel}",
    )
    entity = registry.async_get(entity_id) if entity_id else None
    return entity.name if entity else None


@callback
def async_sender(
    hass: HomeAssistant, entry: ConfigEntry[Any], key: str | None, address: str | None
) -> Sender:
    """Return the sender that was chosen or whose address was typed."""
    coordinator: OpusGreenNetCoordinator = entry.runtime_data.coordinator
    known = {device_id.upper(): device_id for device_id in coordinator.devices}
    if address is not None:
        address = "".join(address.split()).replace(":", "").upper()
        _check_address(hass, address)
        key = known.get(address)
    else:
        nodes = {node["key"] for node in _plan(hass, entry.entry_id)["devices"]}
        hidden = hass.data.get(DATA_KEYS, {})
        address = next(
            (folded.upper() for folded, random in hidden.items() if random == key),
            None if key is None else known.get(key.upper(), "").upper() or None,
        )
        if key not in nodes or address is None:
            raise JobError(tr("The wall switch or sensor is not known any more."))
    used: Counter[str] = Counter(
        linked.eep.upper()
        for other in coordinator.devices.values()
        if other.link_tables is not None
        for linked in other.link_tables.inbound
        if linked.device_id.upper() == address
    )
    device = coordinator.get_device(key) if key is not None else None
    eeps = [eep for eep, _ in used.most_common()]
    # Nothing says which of the two a wall switch has that no device knows.
    eeps += _own_eeps(device) if device is not None else ([] if eeps else WALL_SWITCHES)
    return Sender(address, tuple(dict.fromkeys(eeps)))


def _check_address(hass: HomeAssistant, address: str) -> None:
    """Refuse what cannot be a wall switch, above all a gateway."""
    if not ADDRESS_RE.fullmatch(address) or not int(address, 16):
        raise JobError(
            tr("An address has eight characters, 0 to 9 and A to F, as on its label.")
        )
    own = {
        known
        # An ignored gateway has no data.
        for entry in hass.config_entries.async_entries(DOMAIN, include_ignore=False)
        for known in gateway_addresses(entry.data[CONF_EAG_ID], None)
    }
    if is_base_address(address) or address in own:
        raise JobError(tr("This is the address of a gateway, not of a wall switch."))


@callback
def async_receivers(hass: HomeAssistant, entry_id: str) -> list[dict[str, Any]]:
    """Return who else actuators report to, for example a former gateway.

    No device of this gateway and no gateway of Home Assistant is among them. As long
    as the base ID of any of these gateways is not known, one of them could be it.
    """
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None or any(
        other.state is not ConfigEntryState.LOADED or not own_addresses(other)
        for other in hass.config_entries.async_entries(DOMAIN, include_ignore=False)
    ):
        return []
    plan = _plan(hass, entry_id)
    nodes = {node["key"]: node for node in plan["devices"]}
    found: dict[str, dict[str, dict[str, Any]]] = {
        # A former gateway can also be among the senders of an actuator.
        key: {}
        for key, node in nodes.items()
        if node["state"] in ("receiver", "unknown", "base")
    }
    coordinator: OpusGreenNetCoordinator = entry.runtime_data.coordinator
    keys = hass.data.get(DATA_KEYS, {})
    for device in coordinator.devices.values():
        source = nodes.get(device.device_id)
        if source is None or device.link_tables is None:
            continue
        for linked in device.link_tables.outbound:
            if (key := keys.get(linked.device_id.casefold())) not in found:
                continue
            found[key][source["key"]] = {
                **{name: source[name] for name in ("key", "name", "area", "kind")},
                "writable": not device.read_only,
            }
    return [
        {"key": key, "id": nodes[key]["id"], "devices": list(devices.values())}
        for key, devices in found.items()
        if devices
    ]


def own_addresses(entry: ConfigEntry[Any]) -> frozenset[str]:
    """Return all addresses of the gateway, none if its base ID is not known."""
    base_id = entry.runtime_data.coordinator.gateway_info.get("baseId")
    own = gateway_addresses(entry.data[CONF_EAG_ID], base_id)
    return own if len(own) > 1 else frozenset()


@callback
def async_receiver_edit(
    hass: HomeAssistant, entry: ConfigEntry[Any], key: str
) -> LinkEdit:
    """Return the change that takes a receiver out of an actuator."""
    if not any(one["key"] == key for one in async_receivers(hass, entry.entry_id)):
        raise JobError(tr("No device reports to this receiver any more."))
    address = next(
        folded for folded, random in hass.data[DATA_KEYS].items() if random == key
    )
    return LinkEdit(receiver=address.upper(), own=own_addresses(entry))


def keeps_receivers(document: Any) -> bool:
    """Tell whether an actuator says that its list of receivers cannot be written."""
    metadata = as_object(as_object(document).get("linkTablesMetadata"))
    return as_object(metadata.get("outbound")).get("linkTableSupported") is False


def read_rules(document: Any) -> Rules | None:
    """Read what an actuator accepts as inbound link, None if it accepts none."""
    metadata = as_object(as_object(document).get("linkTablesMetadata"))
    table = as_object(metadata.get("inbound"))
    size = table.get("maxSize")
    if table.get("linkTableSupported") is not True or size == 0:
        return None
    eeps = table.get("supportedEeps")
    return Rules(
        keys={
            key: as_objects(entry.get("values"))
            for entry in as_objects(table.get("parameters"))
            if isinstance(key := entry.get("key"), str)
        },
        eeps=frozenset(
            eep.upper()
            for eep in (eeps if isinstance(eeps, list) else ())
            if isinstance(eep, str)
        ),
        size=size if isinstance(size, int) and not isinstance(size, bool) else None,
    )


def _choose_eep(sender: Sender, rocker: str | None, rules: Rules) -> str:
    """Return the profile to link with; the one already in use comes first."""
    fitting = [eep for eep in sender.eeps if not rules.eeps or eep in rules.eeps]
    if rocker is not None:
        fitting = [eep for eep in fitting if eep in WALL_SWITCHES]
        if rocker in MORE_ROCKERS and fitting:
            # Only this profile has a second pair of rockers.
            if "F6-03-01" not in fitting:
                raise JobError(tr("This device only knows rocker A and B."))
            return "F6-03-01"
    else:
        # A motion detector that also sends like a wall switch is meant as detector.
        fitting = [eep for eep in fitting if eep not in WALL_SWITCHES] or fitting
    if not fitting:
        raise JobError(
            tr("This device cannot be linked to this wall switch or sensor.")
        )
    return fitting[0]


def _new_link(
    sender: Sender,
    rocker: str | None,
    roles: Iterable[str],
    channel: int | None,
    rules: Rules,
) -> Link:
    """Return a complete link: what is left out, the gateway would set to 0."""
    roles = set(roles)
    parameters: list[dict[str, Any]] = []
    if missing := roles - rules.keys.keys():
        raise JobError(
            tr("This device does not know this function: {name}", name=missing.pop())
        )
    if rocker is not None:
        if rocker not in {entry.get("value") for entry in rules.keys.get("rocker", ())}:
            raise JobError(tr("This device does not know this rocker."))
        parameters.append({"key": "rocker", "value": rocker})
    parameters += [
        {"key": role, "value": "true" if role in roles else "false"}
        for role in ROLES
        if role in rules.keys
    ]
    if channel is not None or KEY_CHANNEL in rules.keys:
        # A device with one output has channel 0, if its links name a channel.
        number = 0 if channel is None else channel
        if not _is_channel(number, rules.keys.get(KEY_CHANNEL)):
            raise JobError(tr("The channels of this device are not as expected."))
        parameters.append({"key": KEY_CHANNEL, "value": number})
    eep = _choose_eep(sender, rocker, rules)
    if rocker is None and eep in WALL_SWITCHES:
        # Without a rocker the gateway would decide which one is meant.
        raise JobError(tr("Choose a rocker of the wall switch."))
    return {"deviceId": sender.address, "eep": eep, "parameters": parameters}


def _is_channel(number: int, values: list[dict[str, Any]] | None) -> bool:
    """Tell whether an actuator lists this channel for its links."""
    for entry in values or ():
        span = as_object(entry.get("range"))
        low, high = span.get("min"), span.get("max")
        if isinstance(low, int) and isinstance(high, int) and low <= number <= high:
            return True
        if entry.get("value") == number:
            return True
    return False


def link_edit(
    sender: Sender,
    rocker: str | None,
    roles: Iterable[str],
    add: Iterable[int | None],
    remove: Iterable[int | None],
    rules: Rules | None,
) -> LinkEdit:
    """Return what is to be changed at one actuator; the channels count from 0.

    ``rules`` are only needed to add something.
    """
    add = tuple(add)
    if add and rules is None:
        raise JobError(tr("This device cannot be linked to a wall switch or sensor."))
    return LinkEdit(
        add=tuple(
            _new_link(sender, rocker, roles, channel, rules)
            for channel in add
            if rules is not None
        ),
        remove=tuple(
            {
                "deviceId": sender.address,
                "eep": WALL_SWITCHES[0] if rocker is not None else "",
                "parameters": [
                    *([{"key": "rocker", "value": rocker}] if rocker else []),
                    *([] if n is None else [{"key": KEY_CHANNEL, "value": n}]),
                ],
            }
            for n in remove
        ),
        size=rules.size if rules is not None else None,
    )
