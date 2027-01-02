"""Compare two gateway backups, device by device and without any radio request.

``device_states`` keeps what is compared: names, rooms, profiles, settings, links,
repeater mode and heating calendars, and where each of them came from. It holds no
device key. ``compare_states`` then tells three things apart:

* a change: the newer value was read after the older one
* a doubtful one (``Change.doubt``): one of the two values is only what the gateway
  had stored, so it can be older than its backup
* an unknown part: one of the backups does not hold it, which is not "removed"
"""

from __future__ import annotations

import json
from collections.abc import Collection, Iterable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Any, Literal

from ..const import KEY_CHANNEL
from ..protocol import MASKED_GATEWAY_ID, room_text
from .gateway_engine import (
    CLOCK_TOLERANCE,
    STORED_MAX_AGE,
    as_object,
    as_objects,
    as_text,
    device_id,
    is_actuator,
    source_eurid,
)
from .saved_device import (
    READ_ONLY_PARAMETERS,
    SENDER_EEPS,
    SIDES,
    VALUE_NAMES,
    Link,
    describe_link,
    link_parameters,
    name_text,
    parameter_name,
    parameter_units,
    parameter_values,
    parameters_without_value,
    value_text,
)
from .texts import tr, when_text

type Status = Literal["new", "removed", "changed"]
type Doubt = Literal["older", "newer"]
type Labels = Mapping[str, str]


@dataclass(frozen=True)
class Origin:
    """Where a value of a backup came from and how old it can be."""

    # Read from the device itself while the backup was made.
    read: bool
    # When the gateway got it, None if it does not say.
    time: datetime | None = None
    # Whether it was recent when the backup was made, None if unknown.
    recent: bool | None = None


@dataclass
class DeviceState:
    """What one backup knows about a device; a missing part is not in ``origin``."""

    device_id: str
    name: str | None
    location: str | None
    eeps: tuple[str, ...]
    actuator: bool
    settings: dict[str, Any] = field(default_factory=dict)
    # Listed by the device, but without a value that can be compared.
    unread: set[str] = field(default_factory=set)
    units: dict[str, str] = field(default_factory=dict)
    links: dict[str, list[Link]] = field(default_factory=dict)
    repeater: str | None = None
    calendar: str | None = None
    # By part: "settings", "inbound", "outbound", "repeater", "calendar".
    origin: dict[str, Origin] = field(default_factory=dict)


@dataclass(frozen=True)
class Change:
    """One difference; ``part`` and ``key`` name the value in any language."""

    part: str
    key: str
    status: Status
    name: str
    old: str | None = None
    new: str | None = None
    # Which of the two backups may hold an older state of the gateway.
    doubt: Doubt | None = None
    # When the gateway had got that value, if it says so.
    doubt_time: datetime | None = None


@dataclass
class DeviceChange:
    """Everything that is different about one device."""

    state: DeviceState
    status: Status
    changes: list[Change] = field(default_factory=list)
    # Parts that only one or none of the backups holds.
    unknown: dict[str, tuple[bool, bool]] = field(default_factory=dict)


# --------------------------------------------------------------------------
# Reading a backup
# --------------------------------------------------------------------------


def _time(value: Any) -> datetime | None:
    """Return a time with its zone; without one it cannot be compared."""
    try:
        time = datetime.fromisoformat(value) if isinstance(value, str) else None
        # Also raises for a time that no other zone can express.
        return time.astimezone() if time and time.tzinfo else None
    except ValueError, OverflowError:
        return None


def created_at(backup: Mapping[str, Any]) -> datetime | None:
    """Return when a gateway backup was made."""
    return _time(backup.get("created"))


def _origin(block: Any, created: datetime | None, *, read: bool) -> Origin:
    """Tell how old a value is that the gateway gave out.

    A device out of reach can be answered with the last known values. Their time
    then says so, also where the device itself was asked.
    """
    time = _time(as_object(block).get("lastUpdateTime"))
    if time is None or created is None:
        return Origin(read, time)
    age = created - time
    if read and age <= CLOCK_TOLERANCE:
        return Origin(True, time, True)
    return Origin(False, time, -CLOCK_TOLERANCE <= age <= STORED_MAX_AGE)


def _calendar(document: Any) -> str:
    """Return a heating calendar as comparable text, without the time of reading."""

    def clean(value: Any) -> Any:
        if isinstance(value, dict):
            return {k: clean(v) for k, v in value.items() if k != "lastUpdateTime"}
        return [clean(v) for v in value] if isinstance(value, list) else value

    return json.dumps(clean(document), sort_keys=True)


def _read_settings(
    state: DeviceState, device: Any, read: Any, created: datetime | None
) -> None:
    """Take the settings the device answered, else those the gateway had stored."""
    for document, radio in ((read, True), (device, False)):
        if not (values := parameter_values(document)):
            continue
        block = as_object(document).get("configuration")
        state.settings = values
        state.units = parameter_units(document)
        # One without a usable value must not look as if it were gone.
        state.unread = parameters_without_value(document)
        state.origin["settings"] = _origin(block, created, read=radio)
        return


def _read_links(
    state: DeviceState, device: Any, read: Any, created: datetime | None
) -> None:
    """Take each side from the device, else as stored, else as empty.

    A table that leaves one side out has no such links, as long as the gateway
    does not know of any either.
    """
    tables = [
        (block, radio)
        for document, radio in ((read, True), (device, False))
        if (block := as_object(as_object(document).get("linkTables")))
    ]
    for side in SIDES:
        named = [t for t in tables if isinstance(t[0].get(side), list)]
        for block, radio in named or tables:
            state.links[side] = [
                link
                for link in as_objects(block.get(side))
                if as_text(link.get("deviceId"))
            ]
            state.origin[side] = _origin(block, created, read=radio)
            break


def device_states(backup: Mapping[str, Any]) -> dict[str, DeviceState]:
    """Return what a backup knows about each device, by upper-case device ID."""
    created = created_at(backup)
    radio = as_object(backup.get("radio_reads"))
    calendars = as_object(backup.get("calendars"))
    own = {MASKED_GATEWAY_ID, (source_eurid(backup) or MASKED_GATEWAY_ID).casefold()}
    states: dict[str, DeviceState] = {}
    for device in as_objects(backup.get("devices")):
        if (key := device_id(device)) is None:
            continue
        read = as_object(radio.get(key))
        profiles = [as_text(e.get("eep")) for e in as_objects(device.get("eeps"))]
        state = states[key] = DeviceState(
            device_id=key,
            name=name_text(device.get("friendlyId")),
            location=room_text(device.get("location")) or None,
            eeps=tuple(sorted({eep for eep in profiles if eep})),
            actuator=is_actuator(device),
        )
        _read_settings(state, device, read.get("configuration"), created)
        if state.actuator:
            _read_links(state, device, read.get("linkTables"), created)
        for links in state.links.values():
            for number, link in enumerate(links):
                if link["deviceId"].casefold() in own:
                    # Its ID is a password, and another gateway has another one.
                    links[number] = {**link, "deviceId": MASKED_GATEWAY_ID}
        answered = as_text(as_object(read.get("repeaterState")).get("repeaterState"))
        if repeater := answered or as_text(device.get("repeaterState")):
            state.repeater = repeater
            state.origin["repeater"] = Origin(answered is not None)
        if key in calendars:
            state.calendar = _calendar(calendars[key])
            state.origin["calendar"] = Origin(True)
    return states


# --------------------------------------------------------------------------
# Comparing
# --------------------------------------------------------------------------


def _doubt(
    before: DeviceState, after: DeviceState, part: str, created: datetime | None
) -> Doubt | None:
    """Tell which value may be older than its backup, None if the change is certain.

    ``created`` is when the older backup was made.
    """
    old, new = before.origin[part], after.origin[part]
    if new.read:
        return None if old.read or old.recent else "older"
    if old.read:
        later = new.time and created and new.time > created
        return None if later else "newer"
    if old.time and new.time and new.time <= old.time:
        return "newer"
    # The gateway only replaces what it has stored by something it got later. So
    # the new value is the later one, but the old one may have been outdated. For
    # links and the repeater the time of the settings is the only hint.
    hint = old if old.recent is not None else before.origin.get("settings", old)
    # The settings were read for that backup, but this part did not answer.
    silent = hint.read and not old.read
    return "older" if silent or hint.recent is False else None


def _same(one: Any, other: Any) -> bool:
    if isinstance(one, (int, float)) and isinstance(other, (int, float)):
        return isinstance(one, bool) == isinstance(other, bool) and (
            abs(one - other) < 1e-6
        )
    return bool(one == other)


def _value(value: Any, unit: str | None = None) -> str:
    """Return a value in plain words, with its unit."""
    words = {
        "all": tr("all"),
        "false": tr("no"),
        "green": tr("green"),
        "inactive": tr("inactive"),
        "level_1": tr("level 1"),
        "level_2": tr("level 2"),
        "off": tr("off"),
        "on": tr("on"),
        "red": tr("red"),
        "true": tr("yes"),
    }
    text = value_text(value)
    text = words.get(text.casefold(), text)
    return f"{text} {unit}" if unit else text


def _setting(key: str, value: Any, unit: str | None) -> str:
    """Return the value of a setting in the words the rest of the page uses."""
    names = VALUE_NAMES.get(key.partition("#")[0], {})
    if isinstance(value, str) and value in names:
        return tr(names[value])
    return _value(value, unit)


def _link_identity(link: Link) -> tuple[str, ...]:
    """Tell links apart: a wall switch may be linked once per rocker and channel."""
    parameters = link_parameters(link)
    return tuple(
        str(value).casefold()
        for value in (
            link["deviceId"],
            link.get("eep"),
            link.get("channel"),
            parameters.get(KEY_CHANNEL),
            parameters.get("rocker"),
        )
    )


def _receivers(states: Mapping[str, DeviceState]) -> set[str]:
    """Return the IDs, in upper case, that the devices of a backup report to."""
    return {
        str(link["deviceId"]).upper()
        for state in states.values()
        for link in state.links.get("outbound", [])
    }


def _link_text(
    link: Link, side: str, labels: Labels, receivers: Collection[str] = ()
) -> str:
    """Describe a link; ``receivers`` are the IDs that devices report to.

    An unknown one of them may be a gateway that is no longer in use, also where
    it is linked like a button.
    """
    linked = link["deviceId"]
    if linked == MASKED_GATEWAY_ID:
        link = {**link, "deviceId": tr("this gateway")}
    elif linked.upper() not in labels and not (
        side == "inbound"
        and linked.upper() not in receivers
        and str(link.get("eep")).startswith(SENDER_EEPS)
    ):
        ending = f"…{linked[-4:]}"
        link = {**link, "deviceId": tr("unknown device ({ending})", ending=ending)}
    return describe_link(link, labels, side)


def _status(old: Any, new: Any) -> Status:
    return "new" if old is None else "removed" if new is None else "changed"


def _link_changes(
    before: list[Link],
    after: list[Link],
    side: str,
    labels: Labels,
    receivers: Collection[str] = (),
) -> Iterator[tuple[str, Status, str | None, str | None]]:
    """Yield key, status, old and new text of each link that is different."""
    sides: tuple[dict[tuple[str, ...], list[Link]], ...] = ({}, {})
    for found, links in zip(sides, (before, after), strict=True):
        for link in links:
            found.setdefault(_link_identity(link), []).append(link)
    for identity in dict.fromkeys((*sides[0], *sides[1])):
        old, new = (list(found.get(identity, [])) for found in sides)
        # The same link can be there twice: pair off what is equal first.
        for link in list(old):
            values = link_parameters(link)
            same = (n for n, o in enumerate(new) if link_parameters(o) == values)
            if (match := next(same, None)) is not None:
                old.remove(link)
                del new[match]
        for number in range(max(len(old), len(new))):
            texts = [
                _link_text(links[number], side, labels, receivers)
                if number < len(links)
                else None
                for links in (old, new)
            ]
            key = "|".join((*identity, str(number)))
            yield key, _status(*texts), texts[0], texts[1]


def _part_changes(
    before: DeviceState,
    after: DeviceState,
    part: str,
    labels: Labels,
    receivers: Collection[str] = (),
) -> Iterator[Change]:
    """Yield what is different in a part that both backups hold."""
    if part in SIDES:
        name = tr("Button/sensor") if part == "inbound" else tr("Receiver")
        for key, status, one, other in _link_changes(
            before.links[part], after.links[part], part, labels, receivers
        ):
            yield Change(part, key, status, name, one, other)
    elif part == "calendar":
        if before.calendar != after.calendar:
            yield Change(part, "", "changed", tr("Heating calendar"))
    elif part == "repeater":
        if before.repeater != after.repeater:
            texts = (_value(before.repeater), _value(after.repeater))
            yield Change(part, "", "changed", tr("Repeater"), *texts)
    else:
        for key in dict.fromkeys((*before.settings, *after.settings)):
            if key.partition("#")[0] in READ_ONLY_PARAMETERS:
                continue
            if key in before.unread | after.unread:
                continue
            old, new = before.settings.get(key), after.settings.get(key)
            if _same(old, new):
                continue
            yield Change(
                part,
                key,
                _status(old, new),
                parameter_name(key),
                None if old is None else _setting(key, old, before.units.get(key)),
                None if new is None else _setting(key, new, after.units.get(key)),
            )


def _expected(before: DeviceState, after: DeviceState) -> list[str]:
    """Return the parts to compare; not every device has all of them."""
    parts = []
    if before.actuator or after.actuator:
        parts += ["settings", *SIDES]
    elif "settings" in before.origin | after.origin:
        parts.append("settings")
    return parts + [
        part
        for part in ("repeater", "calendar")
        if part in before.origin | after.origin
    ]


def compare_states(
    old: Mapping[str, DeviceState],
    new: Mapping[str, DeviceState],
    created: datetime | None,
    labels: Labels | None = None,
) -> list[DeviceChange]:
    """Compare two backups of a gateway; ``created`` is the time of the older one.

    Devices without any difference or unknown part are left out.
    """
    found = []
    receivers = _receivers(old) | _receivers(new)
    for key in dict.fromkeys((*new, *old)):
        before, after = old.get(key), new.get(key)
        if before is None or after is None:
            state = after or before
            assert state is not None
            found.append(DeviceChange(state, _status(before, after)))
            continue
        entry = DeviceChange(after, "changed")
        for part, name, *values in (
            ("name", "Name", before.name, after.name),
            ("location", tr("Room"), before.location, after.location),
            ("eep", tr("Profile"), *(", ".join(s.eeps) for s in (before, after))),
        ):
            one, other = (value or None for value in values)
            if one != other:
                # The gateway knows these itself, so they are never outdated.
                status = _status(one, other)
                entry.changes.append(Change(part, "", status, name, one, other))
        for part in _expected(before, after):
            known = (part in before.origin, part in after.origin)
            if not all(known):
                entry.unknown[part] = known
                continue
            doubt = _doubt(before, after, part, created)
            side = before if doubt == "older" else after
            for change in _part_changes(before, after, part, labels or {}, receivers):
                time = side.origin[part].time if doubt else None
                entry.changes.append(replace(change, doubt=doubt, doubt_time=time))
        if entry.changes or entry.unknown:
            found.append(entry)
    return found


# --------------------------------------------------------------------------
# Texts
# --------------------------------------------------------------------------


def doubt_text(change: Change) -> str:
    """Say why a difference may be none."""
    if (time := change.doubt_time) is not None:
        when = when_text(time.isoformat())
        if change.doubt == "older":
            return tr(
                "The older backup holds what the gateway had stored on {when}. It can "
                "have changed before that backup already.",
                when=when,
            )
        return tr(
            "The newer backup holds what the gateway had stored on {when}. It can be "
            "older than the other value.",
            when=when,
        )
    if change.doubt == "older":
        return tr(
            "The device was not read for the older backup. It can have changed before "
            "that backup already."
        )
    return tr(
        "The device was not read for the newer backup. The value can be older than "
        "the other one."
    )


def _part_text(part: str) -> str:
    return {
        "settings": tr("settings"),
        "inbound": tr("links to buttons and sensors"),
        "outbound": tr("links to receivers"),
        "repeater": tr("repeater mode"),
        "calendar": tr("heating calendar"),
    }[part]


def unknown_texts(unknown: Mapping[str, tuple[bool, bool]]) -> list[str]:
    """Say which parts could not be compared, and why."""
    parts: dict[tuple[bool, bool], list[str]] = {}
    for part, known in unknown.items():
        parts.setdefault(known, []).append(_part_text(part))
    texts = {
        (False, True): tr("not in the older backup"),
        (True, False): tr("not in the newer backup"),
        (False, False): tr("in neither backup"),
    }
    return [f"{', '.join(names)}: {texts[known]}" for known, names in parts.items()]


def comparison_notes(old: Mapping[str, Any], new: Mapping[str, Any]) -> Iterable[str]:
    """Name what has to be known about the two backups as a whole."""
    ids = source_eurid(old), source_eurid(new)
    if all(ids) and ids[0] != ids[1]:
        yield tr("The backups come from two different gateways.")
    if not (old.get("radio") and new.get("radio")):
        yield tr(
            "At least one backup was made without asking the devices. It holds what "
            "the gateway had stored, and no heating calendars."
        )
    if old.get("interrupted") or new.get("interrupted"):
        yield tr("At least one backup is incomplete.")
    if any(
        error.get("path") == "/devices"
        for backup in (old, new)
        for error in as_objects(backup.get("errors"))
    ):
        yield tr(
            "The gateway listed entries without a valid device ID. A device shown as "
            "new or removed can be one of them."
        )
