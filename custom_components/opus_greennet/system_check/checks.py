"""Rate the devices of one gateway from what the gateway already knows.

Everything here works on the gateway's device list and on the device model. No
function sends a request, and nothing is written. What is not known is named as
unknown and never rated as a fault. The result holds codes and values only; the
page puts them into words.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Final

from homeassistant.components.binary_sensor.const import BinarySensorDeviceClass

from ..binary_sensor_descriptions import BINARY_SENSOR_DESCRIPTIONS
from ..const import (
    DEFAULT_CHANNEL,
    KEY_MAX_HOLDING_TIME,
    KEY_OPERATION_MODE,
    KEY_TIMER,
    KEY_TIMER_LONG,
    KEY_VERTICAL_MOVEMENT_TIME,
    LINKABLE_ENTITY_TYPES,
    SETTING_CONSTRAINTS,
    SIGNAL_POOR_DBM,
)
from ..enocean_device import EnOceanDevice
from ..protocol import metadata_text, supports_repeater_state
from ..radio_path import DBM_RANGE
from ..readings import CHANNEL_READINGS, READINGS
from ..wire import JsonObject, as_object, object_items, string_key

# The gateway refuses to configure a device that is received weaker than this
# (REST API 1.0, section 5.7).
UNUSABLE_DBM: Final = -95
# On one installation (firmware 1.21.30, 35 actuators, 2026-12-23) every failed
# radio read came from the five actuators with an average of -82 dBm or weaker.
# Other devices only send; they are weak where the signal quality sensor says
# "poor" (SIGNAL_POOR_DBM).
WEAK_ACTUATOR_DBM: Final = -82
# So many direct telegrams make a median that stands for the device.
TYPICAL_READINGS: Final = 5
# The gateway reads its actuators every night and may miss one for some nights.
SILENT_AFTER: Final = timedelta(days=7)
# Mains powered actuators that answer the gateway. Everything else may run on a
# battery or without one, or only sends when used: silence says nothing there.
ACTUATOR_EEP_PREFIXES: Final = ("D2-01-", "D2-05-")
# A gateway sends with its own address or with one of 128 from its base ID on.
SENDER_ADDRESSES: Final = 128
BROADCAST_ID: Final = "FFFFFFFF"
# EnOcean keeps these addresses for the base IDs of gateways and radio sticks. A
# wall switch or sensor never sends from one of them.
BASE_ID_RANGE: Final = range(0xFF800000, 0xFFFFFFFF)
# More than this between the clocks of gateway and Home Assistant: times are
# not compared.
CLOCK_TOLERANCE: Final = timedelta(hours=1)
# Larger numbers cannot be sent to the page.
LARGEST_NUMBER: Final = 2**53
OPERATION_MODE_TIMER: Final = "timer"
# Some devices report a level instead of a low battery.
LOW_BATTERY_PERCENT: Final = 10
# Problem sensors that tell of a condition or a past event, not of a defect.
NOTICE_SENSORS: Final = frozenset(
    {"actuator_deactivated", "missing_temperature", "power_failure"}
)
# Rated by the signal strength itself.
RECEPTION_SENSOR: Final = "radio_signal_weak"
ERROR_CODE_SENSOR: Final = "error_code"


class Status(StrEnum):
    """How a device is doing, worst first."""

    PROBLEM = "problem"
    ATTENTION = "attention"
    UNKNOWN = "unknown"
    OK = "ok"


@dataclass(frozen=True, slots=True)
class Finding:
    """One thing that stands out, with the values the page shows."""

    code: str
    status: Status
    values: Mapping[str, float | str | None] = field(default_factory=dict)

    def as_dict(self) -> dict[str, object]:
        """Return the finding for the page."""
        values = {
            key: None
            if isinstance(value, (int, float)) and abs(value) > LARGEST_NUMBER
            else value
            for key, value in self.values.items()
        }
        return {"code": self.code, "status": self.status, "values": values}


@dataclass(frozen=True, slots=True)
class DeviceCheck:
    """The result for one device."""

    status: Status
    findings: tuple[Finding, ...]
    # Checks that apply to the device but lack data.
    unknown: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class GatewayFacts:
    """What the checks need to know about the whole gateway."""

    now: datetime
    # Addresses of this gateway, and every other address that is accounted for.
    own_ids: frozenset[str]
    base_id_known: bool
    known_ids: frozenset[str]
    deleted_ids: frozenset[str]
    # Product and profile of the devices that name the gateway in their link table.
    reporting_types: frozenset[tuple[str, str]]
    # Whether the clocks of gateway and Home Assistant agree.
    clock_trusted: bool = True


def gateway_time(document: JsonObject) -> datetime | None:
    """Return the gateway's clock at the time of its answer."""
    header = as_object(document.get("header")) or {}
    return parse_time(header.get("timestamp"))


def parse_time(value: object) -> datetime | None:
    """Read an ISO 8601 time with a UTC offset; anything else is unknown."""
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else None


def listed_devices(document: JsonObject) -> dict[str, JsonObject]:
    """Return the device objects of a device list by their ID."""
    devices: dict[str, JsonObject] = {}
    for entry in object_items(document.get("devices")):
        data = as_object(entry.get("device", entry))
        if data is not None and (device_id := string_key(data, "deviceId")):
            devices[device_id] = data
    return devices


def gateway_addresses(eag_id: str, base_id: object) -> frozenset[str]:
    """Return every address a gateway itself uses."""
    addresses = {eag_id.upper()}
    if isinstance(base_id, str):
        try:
            first = int(base_id, 16)
        except ValueError:
            return frozenset(addresses)
        addresses.update(f"{first + i:08X}" for i in range(SENDER_ADDRESSES))
    return frozenset(addresses)


def _table(data: JsonObject, side: str) -> list[JsonObject] | None:
    """Return one side of a link table, None if the gateway has not listed it."""
    tables = as_object(data.get("linkTables")) or {}
    entries = tables.get(side)
    return object_items(entries) if isinstance(entries, list) else None


def _linked_ids(entries: Iterable[JsonObject]) -> list[str]:
    """Return the addresses of link table entries once each, in their order.

    An entry with the address 00000000 is a free place.
    """
    ids = (string_key(entry, "deviceId") or "" for entry in entries)
    return list(dict.fromkeys(link.upper() for link in ids if link.strip("0")))


def _type(data: JsonObject) -> tuple[str, str]:
    eeps = object_items(data.get("eeps"))
    return (
        metadata_text(data.get("productId")),
        (string_key(eeps[0], "eep") or "") if eeps else "",
    )


def gateway_facts(
    devices: Mapping[str, JsonObject],
    *,
    now: datetime,
    own_ids: frozenset[str],
    other_gateways: Collection[str] = (),
    named_ids: Collection[str] = (),
    deleted_ids: Collection[str] = (),
    clock_trusted: bool = True,
) -> GatewayFacts:
    """Collect what the check of a single device needs from all of them."""
    deleted = frozenset(device_id.upper() for device_id in deleted_ids)
    return GatewayFacts(
        now=now,
        own_ids=own_ids,
        base_id_known=len(own_ids) > 1,
        known_ids=frozenset(
            address.upper()
            for address in (
                *own_ids,
                *other_gateways,
                # Unless it was a device in the meantime and has been deleted.
                *(address for address in named_ids if address.upper() not in deleted),
                *devices,
                BROADCAST_ID,
            )
        ),
        deleted_ids=deleted,
        reporting_types=frozenset(
            _type(data)
            for data in devices.values()
            if own_ids.intersection(_linked_ids(_table(data, "outbound") or []))
        ),
        clock_trusted=clock_trusted,
    )


def is_base_address(address: str) -> bool:
    """Return whether a gateway or radio stick sends from this address."""
    try:
        return int(address, 16) in BASE_ID_RANGE
    except ValueError:
        return False


def is_actuator(device: EnOceanDevice) -> bool:
    """Return whether the device is a mains powered actuator."""
    return (device.primary_eep or "").startswith(ACTUATOR_EEP_PREFIXES)


# Heating zones are actuators too, but the gateway may keep no table for them.
ACTUATOR_TYPES = LINKABLE_ENTITY_TYPES | {"climate"}


def device_kind(device: EnOceanDevice) -> str:
    """Return what the device is, as a code the page has a word for."""
    if device.is_opus_motion_detector or device.is_presence_detector:
        return "motion"
    entity_type = device.entity_type
    if entity_type == "event":
        return "button"
    if entity_type in ACTUATOR_TYPES:
        return str(entity_type)
    return "sensor"


def usable_dbm(device: EnOceanDevice) -> int | None:
    """Return the signal strength; the gateway reports 0 when it has none."""
    return device.dbm if device.dbm in DBM_RANGE else None


def is_weak(device: EnOceanDevice, dbm: int) -> bool:
    """Return whether messages of the device can get lost at this strength."""
    if is_actuator(device):
        return dbm <= WEAK_ACTUATOR_DBM
    return dbm < SIGNAL_POOR_DBM


def rated_dbm(device: EnOceanDevice) -> int | None:
    """Return the strength to rate: heard directly, else the last known one."""
    direct = device.reception.direct.median
    return usable_dbm(device) if direct is None else direct


def helped_by_repeater(device: EnOceanDevice) -> bool:
    """Return whether a device that is weak itself arrives well by a repeater."""
    direct = device.reception.direct.median
    repeated = device.reception.repeated.median
    return (
        direct is not None
        and repeated is not None
        and device.reception.repeater_active
        and is_weak(device, direct)
        and not is_weak(device, repeated)
    )


def last_contact(device: EnOceanDevice) -> datetime | None:
    """Return when the gateway last heard or read the device."""
    times = [parse_time(device.last_seen), device.settings_read_at]
    return max((time for time in times if time is not None), default=None)


def check_device(
    device: EnOceanDevice, data: JsonObject, facts: GatewayFacts
) -> DeviceCheck:
    """Rate one listed device."""
    findings: list[Finding] = []
    unknown: list[str] = []
    checked = 0

    results = [("reception", _check_reception(device))]
    links = _check_links(data, facts)
    if is_actuator(device):
        results += [
            ("contact", _check_contact(device, facts)),
            ("gateway_link", _check_gateway_link(device, data, facts)),
            ("links", links),
            ("times", _check_times(device)),
        ]
    elif links is not None:
        # Heating zones list links too; a sensor has none, which is no gap.
        results.append(("links", links))
    for name, result in results:
        if result is None:
            unknown.append(name)
            continue
        checked += 1
        findings += result
    # Most devices never report a fault or its absence, so that is no gap.
    if (reported := _reported_faults(device)) is not None:
        checked += 1
        findings += reported

    if findings:
        status = min((f.status for f in findings), key=list(Status).index)
    else:
        status = Status.OK if checked else Status.UNKNOWN
    findings.sort(key=lambda finding: list(Status).index(finding.status))
    return DeviceCheck(status, tuple(findings), tuple(unknown))


def _check_reception(device: EnOceanDevice) -> list[Finding] | None:
    if (dbm := rated_dbm(device)) is None:
        return None
    if helped_by_repeater(device):
        # Worth knowing, but nothing is lost: it does not count as a fault.
        values = {"dbm": dbm, "repeater_dbm": device.reception.repeated.median}
        return [Finding("reception_by_repeater", Status.OK, values)]
    if dbm < UNUSABLE_DBM:
        return [Finding("reception_unusable", Status.PROBLEM, {"dbm": dbm})]
    if is_weak(device, dbm):
        # Whether the value stands for several telegrams, not for a single one.
        typical = len(device.reception.direct.readings) >= TYPICAL_READINGS
        values = {"dbm": dbm, "typical": typical}
        return [Finding("reception_weak", Status.ATTENTION, values)]
    return []


def _check_contact(device: EnOceanDevice, facts: GatewayFacts) -> list[Finding] | None:
    # The last contact is partly on the gateway's clock, partly on ours.
    if (seen := last_contact(device)) is None or not facts.clock_trusted:
        return None
    if (silence := facts.now - seen) <= SILENT_AFTER:
        return []
    values: dict[str, float | str | None] = {
        "days": silence.days,
        "since": seen.isoformat(),
    }
    return [Finding("silent", Status.ATTENTION, values)]


def _check_gateway_link(
    device: EnOceanDevice, data: JsonObject, facts: GatewayFacts
) -> list[Finding] | None:
    if (outbound := _table(data, "outbound")) is None:
        return None
    linked = _linked_ids(outbound)
    if facts.own_ids.intersection(linked):
        return []
    if outbound and not linked:
        # Entries without an address say nothing.
        return None
    # A broadcast reaches the gateway too, and without its base ID one of the
    # other addresses can be the gateway's.
    if BROADCAST_ID in linked or (linked and not facts.base_id_known):
        return None
    # Some devices have no such table and always list it empty. An empty one
    # counts only where a device of the same type does name the gateway.
    # Without a product ID the type is not known.
    kind = _type(data)
    if not outbound and (not kind[0] or kind not in facts.reporting_types):
        return None
    return [Finding("gateway_link_missing", Status.PROBLEM)]


def _check_links(data: JsonObject, facts: GatewayFacts) -> list[Finding] | None:
    inbound = _table(data, "inbound")
    outbound = _table(data, "outbound")
    if inbound is None and outbound is None:
        return None
    known = facts.known_ids
    listening = [link for link in _linked_ids(inbound or []) if link not in known]
    # An unknown receiver can be a second gateway or a service tool, so it only
    # counts when it is a device that was deleted.
    reporting = [link for link in _linked_ids(outbound or []) if link not in known]
    findings = []
    for link in dict.fromkeys(listening + reporting):
        # The address may be another gateway's, whose ID is its first password.
        values = {"id_end": link[-4:]}
        if link in facts.deleted_ids:
            findings.append(Finding("link_deleted", Status.ATTENTION, values))
        # One of those is this gateway, another one or a service tool.
        elif link in listening and not is_base_address(link):
            findings.append(Finding("link_unknown", Status.ATTENTION, values))
    return findings


def _check_times(device: EnOceanDevice) -> list[Finding] | None:
    """Compare stored settings; None while an actuator's are not known."""
    # An empty list is a configuration the gateway has not read yet.
    if not device.reported_settings or (
        device.is_cover and not device.setting_reading(KEY_VERTICAL_MOVEMENT_TIME)
    ):
        return None
    pairs = {name: (larger, smaller) for name, larger, smaller in SETTING_CONSTRAINTS}
    findings = []
    for name in device.setting_conflicts():
        larger, smaller = pairs[name]
        # The timer settings do nothing in every other operating mode.
        if (
            larger in (KEY_TIMER, KEY_TIMER_LONG)
            and device.setting_reading(KEY_OPERATION_MODE) != OPERATION_MODE_TIMER
        ):
            continue
        values = {
            "larger": device.setting_reading(larger),
            "smaller": device.setting_reading(smaller),
        }
        # A blind time of zero was never set.
        if larger == KEY_MAX_HOLDING_TIME and not values["larger"]:
            continue
        findings.append(Finding(name, Status.ATTENTION, values))
    return findings


def _reported_faults(device: EnOceanDevice) -> list[Finding] | None:
    """Return what the device itself reports; None if it reported nothing.

    The warnings of heating units about a battery are left out: units without a
    battery send them too.
    """
    channels = device.channels.values()
    batteries = [c.battery_low for c in channels if c.battery_low is not None]
    # Some detectors report it as one of their readings, a wind detector for example.
    batteries += [
        bool(low)
        for spec in (
            *READINGS.get(device.primary_eep or "", ()),
            *CHANNEL_READINGS.get(device.primary_eep or "", ()),
        )
        if spec.kind == "bool" and spec.device_class == "battery"
        for channel in channels
        if (low := channel.readings.get(spec.key)) is not None
    ]
    if not is_actuator(device) and not device.is_climate:
        batteries += [
            channel.battery_level <= LOW_BATTERY_PERCENT
            for channel in channels
            if channel.battery_level is not None
        ]
    mechanics = [c.mechanics_fault for c in channels if c.mechanics_fault is not None]
    sensors = {
        sensor.key: value
        for sensor in BINARY_SENSOR_DESCRIPTIONS
        if sensor.device_class is BinarySensorDeviceClass.PROBLEM
        and sensor.key != RECEPTION_SENSOR
        and sensor.applies_to(device)
        and (value := sensor.value_fn(device)) is not None
        # This one says "no fault" even when nothing was ever reported.
        and (
            sensor.key != ERROR_CODE_SENSOR
            or any(channel.error_code is not None for channel in channels)
        )
    }
    if not (batteries or mechanics or sensors):
        return None
    findings = []
    if any(batteries):
        findings.append(Finding("battery_low", Status.ATTENTION))
    faults = {key for key, value in sensors.items() if value}
    if faults - NOTICE_SENSORS or any(mechanics):
        findings.append(Finding("device_fault", Status.PROBLEM))
    elif faults:
        findings.append(Finding("device_notice", Status.ATTENTION))
    return findings


def new_device() -> DeviceCheck:
    """Return the result for a listed device Home Assistant has not added yet."""
    return DeviceCheck(
        Status.UNKNOWN, (Finding("not_added", Status.UNKNOWN),), unknown=()
    )


def missing_device() -> DeviceCheck:
    """Return the result for a device the gateway no longer lists."""
    return DeviceCheck(
        Status.PROBLEM, (Finding("not_listed", Status.PROBLEM),), unknown=()
    )


def repeater_of(device: EnOceanDevice) -> str | None:
    """Return the known repeater mode of a device that has one."""
    channel = device.channels.get(DEFAULT_CHANNEL)
    if channel is None or not supports_repeater_state(device):
        return None
    return channel.repeater


def can_repeat(device: EnOceanDevice) -> bool:
    """Return whether a trial may switch the repeater of a device.

    Blinds have one too, but they are left alone: a trial writes to the device many
    times, and theirs is hardly tested.
    """
    return (
        repeater_of(device) in ("off", "level_1", "level_2")
        and is_actuator(device)
        and not device.is_cover
    )


def can_be_watched(device: EnOceanDevice) -> bool:
    """Return whether a device answers when it is asked for its state."""
    return is_actuator(device) and device.entity_type in ("switch", "light", "cover")
