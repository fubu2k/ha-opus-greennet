"""Compare a project file of the ConfigTool (.viactp) with a gateway.

The file holds device keys in clear text, so it never gets here: the page reads it in
the browser and sends only what is compared, see ``frontend/opus-project-file.js``.
That is names, rooms, the settings of ``FIELDS`` and link tables. Of a linked address
that is not a device of the file it sends the last four characters, because it may be
a gateway, whose ID is its password.

The gateway answers from what it has stored: one request, no radio, nothing written.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Any, Final

import probatio as vol
from homeassistant.util import dt as dt_util

from ..const import (
    CONF_EAG_ID,
    DOMAIN,
    KEY_ALIVE_CYCLE,
    KEY_LED_COLOR,
    KEY_OPERATION_MODE,
    KEY_PIR_OFF_TIME,
    KEY_RAMPING_TIME_1,
    KEY_RAMPING_TIME_2,
    KEY_RAMPING_TIME_3,
    KEY_RAMPING_TIME_SWITCH,
    KEY_RECOM_READY_TIME,
)
from ..coordinator import mask_gateway_identifiers
from ..protocol import MASKED_GATEWAY_ID
from .errors import JobError, sendable
from .gateway_engine import DEVICE_ID_RE, GatewayError
from .gateway_history import (
    Change,
    DeviceChange,
    DeviceState,
    Origin,
    compare_states,
    device_states,
)
from .manager import BackupManager, _masked
from .saved_device import (
    READ_ONLY_PARAMETERS,
    SIDES,
    Link,
    async_places,
    async_present_devices,
    device_labels,
    link_parameters,
    parameter_name,
    saved_devices,
)
from .texts import tr, when_text

MAX_DEVICES: Final = 2000
MAX_LINKS: Final = 256
MAX_TEXT: Final = 200
KNOWN_VERSION: Final = "V01."

type Value = str | float


def _scaled(divisor: int) -> Callable[[int], Value | None]:
    return lambda number: number / divisor


def _coded(*names: str | None) -> Callable[[int], Value | None]:
    """Return what a number stands for, None for one that nobody has checked."""
    return lambda number: names[number] if number < len(names) else None


def _routing(milliseconds: int) -> Value:
    return milliseconds / 1000 if milliseconds else "off"


_OUTPUT = _coded("channel1", "channel2")
# Field of the file, setting of the gateway and how to read the number. Times are in
# seconds. The codes were checked against a gateway with the same devices; one that did
# not occur there is not guessed. "rockerB" and "externalInput" are not named in the
# file, the page takes them from the values that were last sent to a switch.
FIELDS: Final[dict[str, tuple[str, Callable[[int], Value | None]]]] = {
    "iBetriebsart": (KEY_OPERATION_MODE, _coded("toggle", None, None, "timer")),
    "iNachlaufZeit": ("timer", _scaled(1)),
    "iReinigungsZeit": ("timerLong", _scaled(1)),
    "iAbschaltwarnungZeit": ("switchOffWarning", _scaled(1)),
    "iAbschaltwarnungDauer": ("switchOffWarningSignal", _scaled(1000)),
    "iHelligkeitsschwelle": ("illuminationThreshold", _scaled(1)),
    "iLedFarbe": (KEY_LED_COLOR, _coded("off", "green", "red")),
    "iViNET": ("routingTime", _routing),
    "rockerB": ("functionRockerB", _OUTPUT),
    "externalInput": ("functionExternalInput", _OUTPUT),
    "iFahrzeit100Prozent_10ms": ("verticalMovementTime", _scaled(100)),
    "iRotationszeit100Prozent_10ms": ("rotationTime", _scaled(100)),
    "iMaximaleHaltezeit_s": ("maxHoldingTime", _scaled(1)),
    "iRampenZeit1_100ms": (KEY_RAMPING_TIME_1, _scaled(10)),
    "iRampenZeit2_100ms": (KEY_RAMPING_TIME_2, _scaled(10)),
    "iRampenZeit3_100ms": (KEY_RAMPING_TIME_3, _scaled(10)),
    "iRampenZeitSchalt_100ms": (KEY_RAMPING_TIME_SWITCH, _scaled(10)),
    "iDimLimitUnten": ("lowerLimit", _scaled(1)),
    "iDimLimitOben": ("upperLimit", _scaled(1)),
    "iPIR_AliveZyklus_s": (KEY_ALIVE_CYCLE, _scaled(1)),
    "iPIR_ZeitBisPIROffGemeldetWird_s": (KEY_PIR_OFF_TIME, _scaled(1)),
    "iReCOM_ZykluszeitReComBereitschaft_s": (KEY_RECOM_READY_TIME, _scaled(1)),
}
REPEATER_FIELD: Final = "iRepeater"
REPEATER = _coded("off", "level_1", "level_2")
# What one second is in the other units that gateways use for a setting.
PER_SECOND: Final = {"": 1, "s": 1, "min": 1 / 60, "10ms": 100}
# Numbers of the file that are no time, so the unit of the gateway does not matter.
NO_TIMES: Final = frozenset({"illuminationThreshold", "lowerLimit", "upperLimit"})
# A serial number is hidden only if it looks like one: a placeholder such as "0"
# would be replaced all over the answer.
MIN_SERIAL: Final = 6
ROCKERS: Final = ("A0AI", "B0BI", "C0CI", "D0DI")
ROCKER_EEPS: Final = ("F6-02-", "F6-03-")

_TEXT = vol.All(str, vol.Length(max=MAX_TEXT))
_NUMBER = vol.All(vol.Any(int, msg="not a number"), vol.Range(min=0, max=2**32 - 1))
_LINKS = vol.All(
    [
        vol.ExactSequence(
            [vol.Match(r"^(?:[0-9A-F]{4}|[0-9A-F]{8})\Z"), _NUMBER, _NUMBER]
        )
    ],
    vol.Length(max=MAX_LINKS),
)
_PROJECT = vol.Schema(
    {
        vol.Required("version"): _TEXT,
        vol.Required("modified"): vol.All(str, vol.Length(max=40)),
        vol.Required("gateways"): vol.All(
            [vol.Match(r"^[0-9A-F]{4}\Z")], vol.Length(max=MAX_DEVICES)
        ),
        vol.Required("unassigned"): vol.All([_TEXT], vol.Length(max=MAX_DEVICES)),
        vol.Required("devices"): vol.All(
            [
                {
                    vol.Required("id"): vol.Match(r"^[0-9A-F]{8}\Z"),
                    vol.Required("name"): _TEXT,
                    vol.Required("room"): _TEXT,
                    vol.Required("fields"): {
                        vol.In((*FIELDS, REPEATER_FIELD)): _NUMBER
                    },
                    vol.Optional("inbound"): _LINKS,
                    vol.Optional("outbound"): _LINKS,
                }
            ],
            vol.Length(min=1, max=MAX_DEVICES),
        ),
    }
)


def _checked(project: Any) -> tuple[dict[str, Any], datetime]:
    """Return what the page sent; the error never repeats any of it."""
    try:
        found: dict[str, Any] = _PROJECT(project)
        modified = dt_util.parse_datetime(found["modified"], raise_on_error=True)
        if modified.tzinfo is None:
            raise ValueError
        return found, modified.astimezone()
    except (vol.Invalid, ValueError, OverflowError) as err:
        raise JobError(tr("The project file could not be read.")) from err


def _eep(number: int) -> str:
    text = f"{number:06X}"
    return f"{text[:2]}-{text[2:4]}-{text[4:]}"


def _settings(fields: Mapping[str, int], now: DeviceState) -> dict[str, Any]:
    """Return the settings of the file that the gateway lists too, in its units."""
    settings: dict[str, Any] = {}
    for field, (key, read) in FIELDS.items():
        if (number := fields.get(field)) is None or key not in now.settings:
            continue
        value, there = read(number), now.settings[key]
        if value == "off" and there == 0:
            # The same, written as a number.
            value = there
        if isinstance(value, float):
            factor = 1 if key in NO_TIMES else PER_SECOND.get(now.units.get(key, ""))
            if factor is None:
                # A unit nobody has seen yet is not taken for seconds.
                continue
            value = round(value * factor, 6)
            if isinstance(there, int) and value == int(value):
                # 60 instead of 60.0, where the gateway writes it like that.
                value = int(value)
        # Some firmware gives a bare number for a choice, which says nothing. Only
        # the routing time is a number or a word.
        both = isinstance(value, str) == isinstance(there, str)
        if value is not None and (both or key == "routingTime"):
            settings[key] = value
    return settings


def _linked(target: str, own: str) -> str:
    """Return the linked device as the gateway names it, else the end of its ID."""
    if own.endswith(target):
        return MASKED_GATEWAY_ID
    return target if len(target) == 8 else f"…{target}"


def _leads_to(link: Link, other: Link, listed: Mapping[str, Any]) -> bool:
    """Return whether a link of the file can be this one of the gateway."""
    if link["eep"] != str(other.get("eep")).upper():
        return False
    here, there = str(link["deviceId"]).upper(), str(other["deviceId"]).upper()
    if here.startswith("…"):
        # The page only cuts off what is not a device of the file.
        return there.endswith(here[1:]) and there not in listed
    return here == there


def _rocker(link: Link) -> Any:
    return link_parameters(link).get("rocker")


def _file_links(
    rows: list[tuple[str, int, int]],
    present: list[Link],
    own: str,
    listed: Mapping[str, Any],
    others: list[str],
) -> tuple[list[Link], list[tuple[Link, Any, Any]]]:
    """Return the links of the file, as the gateway writes them where they fit.

    The file does not say which output a link switches, so that is not compared. The
    second list holds links that are there on both sides, but with another rocker.
    ``listed`` are the devices of the file, ``others`` those only the gateway has.
    """
    links: list[Link] = []
    for target, eep, channel in rows:
        link: Link = {
            "deviceId": _linked(target, own),
            "eep": _eep(eep),
        }
        if link["eep"].startswith(ROCKER_EEPS) and channel < len(ROCKERS):
            link["parameters"] = [{"key": "rocker", "value": ROCKERS[channel]}]
        links.append(link)
    left = list(present)
    moved = []

    def pair(*, equal: bool = False, differing: bool = False) -> None:
        for number, link in enumerate(links):
            if any(link is other for other in present):
                continue
            for other in left:
                if not _leads_to(link, other, listed):
                    continue
                rockers = _rocker(link), _rocker(other)
                differ = all(rockers) and rockers[0] != rockers[1]
                if (equal and not all(rockers)) or (differ and not differing):
                    continue
                if differ:
                    moved.append((other, *rockers))
                links[number] = other
                del left[next(n for n, o in enumerate(left) if o is other)]
                break

    # First what is equal: a button can be linked with both of its rockers. Then
    # what says nothing about the rocker, so that it takes no link another row needs.
    pair(equal=True)
    pair()
    pair(differing=True)
    for link in links:
        # Only devices of the gateway: anything else can be another gateway.
        if link["deviceId"].startswith("…"):
            ending = link["deviceId"][1:]
            if len(found := [i for i in others if i.endswith(ending)]) == 1:
                link["deviceId"] = found[0]
    return links, moved


def _file_state(
    device: Mapping[str, Any],
    now: DeviceState,
    own: str,
    listed: Mapping[str, Any],
    others: list[str],
    modified: datetime,
) -> tuple[DeviceState, list[Change]]:
    """Return a device of the file in the form of a backup, to compare it."""
    origin = Origin(True, modified, True)
    fields = device["fields"]
    settings = _settings(fields, now)
    state = DeviceState(
        device_id=now.device_id,
        name=device["name"].strip() or None,
        location=device["room"].strip() or None,
        # The file does not name the profiles.
        eeps=now.eeps,
        # The gateway may have nothing stored that shows it.
        actuator=now.actuator or any(side in device for side in SIDES),
        settings=settings,
        unread=now.settings.keys() - settings.keys(),
        # A word has no unit.
        units={
            k: u for k, u in now.units.items() if not isinstance(settings.get(k), str)
        },
    )
    if any(field in fields for field in FIELDS):
        state.origin["settings"] = origin
    moved: list[Change] = []
    for side in SIDES:
        if side not in device:
            continue
        present = now.links.get(side, [])
        state.links[side], other = _file_links(
            device[side], present, own, listed, others
        )
        state.origin[side] = origin
        for link, before, after in other:
            linked = link["deviceId"].upper()
            moved.append(Change(side, linked, "changed", "", before, after, "newer"))
    # Not every device has such a mode, but the file has the field for all.
    if now.repeater and REPEATER_FIELD in fields:
        repeater = REPEATER(fields[REPEATER_FIELD])
        if repeater is not None:
            state.repeater = str(repeater)
            state.origin["repeater"] = origin
    return state, moved


def _reason(change: Change) -> str | None:
    """Say why the gateway's value may be older than the file."""
    if change.doubt is None:
        return None
    if change.doubt_time is None:
        return tr("The gateway does not say when it got this.")
    return tr(
        "The gateway got this on {when}, before the date of the file. The device may "
        "have another value by now.",
        when=when_text(change.doubt_time.isoformat()),
    )


def _shown(change: Change, name: str, reason: str | None) -> dict[str, Any]:
    return {
        "name": name,
        "file": change.old,
        "gateway": change.new,
        "reason": reason,
        # Only says what the device is called, not what it does.
        "label": change.part in ("name", "location"),
    }


def _missing(part: str) -> str:
    return {
        "settings": tr("settings"),
        "inbound": tr("links to buttons and sensors"),
        "outbound": tr("links to receivers"),
        "repeater": tr("repeater mode"),
    }[part]


def _unknown_texts(entry: DeviceChange) -> list[str]:
    """Name what only the file holds; what only the gateway holds is no gap."""
    return [
        tr("{part}: not stored on the gateway", part=_missing(part))
        for part, (in_file, on_gateway) in entry.unknown.items()
        if in_file and not on_gateway
    ]


def compare_project(
    project: Mapping[str, Any],
    modified: datetime,
    devices: list[dict[str, Any]],
    own: str,
    places: Mapping[str, tuple[str | None, str | None]],
) -> dict[str, Any]:
    """Compare a checked project with the devices a gateway has stored."""
    backup = {
        "eurid": own,
        "created": dt_util.utcnow().isoformat(),
        "devices": devices,
    }
    gateway = device_states(backup)
    named = {
        device["id"]: device["name"].strip() for device in reversed(project["devices"])
    }
    labels = named | {
        key: label or named.get(key, "")
        for key, label in device_labels(saved_devices(backup), places).items()
    }
    others = [key for key in gateway if key not in named]
    file: dict[str, DeviceState] = {}
    moved: dict[str, list[Change]] = {}
    twice: list[str] = []
    for device in project["devices"]:
        key = device["id"]
        if key == own:
            continue
        if key in file:
            twice.append(named[key] or key)
            continue
        now = gateway.get(key) or DeviceState(key, None, None, (), actuator=False)
        file[key], moved[key] = _file_state(device, now, own, named, others, modified)

    found = {
        entry.state.device_id: entry
        for entry in compare_states(file, gateway, modified, labels)
    }
    items, unknown = [], []
    for key in dict.fromkeys((*file, *gateway)):
        state = gateway.get(key) or file[key]
        name, area = places.get(key, (None, None))
        device = {
            "id": key,
            "name": state.name or named.get(key) or name or key,
            "room": state.location
            or (file[key].location if key in file else None)
            or area,
        }
        changes = [
            _shown(change, change.name, _reason(change))
            for change in (found[key].changes if key in found else [])
        ] + [
            _shown(
                change,
                tr("Rocker of {device}", device=label)
                if (label := labels.get(change.key))
                else tr("Rocker of a linked button"),
                tr(
                    "The file holds only a number for the rocker. Check this one in "
                    "the ConfigTool."
                ),
            )
            for change in moved.get(key, [])
        ]
        where = (
            "file" if key not in gateway else "gateway" if key not in file else "both"
        )
        if changes or where != "both":
            items.append({**device, "where": where, "changes": changes})
        if key in found and (texts := _unknown_texts(found[key])):
            unknown.append({**device, "texts": texts})
    for entries in (items, unknown):
        entries.sort(key=lambda entry: (entry["name"].casefold(), entry["id"]))
    shared = file.keys() & gateway.keys()
    skipped = {
        parameter_name(name.partition("#")[0])
        for key in shared
        for name in file[key].unread | gateway[key].unread
        if name.partition("#")[0] not in READ_ONLY_PARAMETERS
    }
    # What puts the whole result in question; the page shows it first.
    warnings = []
    if own[-4:] not in project["gateways"]:
        warnings.append(
            tr(
                "This gateway is not in the project file. The file probably belongs to "
                "another gateway. Check that you chose the right file."
            )
        )
    if not project["version"].startswith(KNOWN_VERSION):
        warnings.append(
            tr(
                "The file comes from a ConfigTool version whose format this page does "
                "not know yet. The comparison may be incomplete."
            )
        )
    notes = []
    if project["unassigned"]:
        notes.append(
            tr(
                "Planned in the file, but without a device ID and so not compared: "
                "{names}",
                names=", ".join(
                    sorted(n.strip() or "?" for n in project["unassigned"])
                ),
            )
        )
    if twice:
        notes.append(
            tr(
                "More than once in the file, only the first one was compared: {names}",
                names=", ".join(sorted(twice)),
            )
        )
    if skipped:
        notes.append(
            tr(
                "Settings that cannot be compared, at least for some devices: {names}",
                names=", ".join(sorted(skipped, key=str.casefold)),
            )
        )
    return {
        "modified": when_text(project["modified"]),
        "compared": len(shared),
        "items": items,
        "unknown": unknown,
        "warnings": warnings,
        "notes": notes,
    }


async def async_compare_project(
    manager: BackupManager, entry_id: str, project: Any
) -> dict[str, Any]:
    """Compare what the page read from a file with a gateway; writes nothing."""
    checked, modified = _checked(project)
    coordinator = manager._coordinator(entry_id)
    entry = manager.hass.config_entries.async_get_entry(entry_id)
    own = str(entry.data.get(CONF_EAG_ID) if entry else "").upper()
    if not DEVICE_ID_RE.fullmatch(own):
        raise JobError(tr("The gateway is not connected."))
    try:
        present = await manager._async_gateway_call(
            coordinator, async_present_devices(coordinator)
        )
    except GatewayError as err:
        # Its answer was not a device list.
        raise JobError(str(err)) from err
    places = async_places(manager.hass, entry_id)
    result = await manager.async_executor(
        compare_project, checked, modified, list(present.values()), own, places
    )
    serial = coordinator.gateway_info.get("serialNumber")
    if not (
        isinstance(serial, str)
        and len(serial) >= MIN_SERIAL
        and any(sign.isdigit() for sign in serial)
    ):
        serial = None
    entries = manager.hass.config_entries.async_entries(DOMAIN)
    hidden = [own, serial, *(entry.data.get(CONF_EAG_ID) for entry in entries)]
    return sendable(
        _masked(result, lambda text: mask_gateway_identifiers(text, *hidden))
    )
