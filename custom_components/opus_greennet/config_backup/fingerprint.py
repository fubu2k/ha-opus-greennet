"""Tells whether a gateway was changed since its last backup, without opening it.

Home Assistant cannot read its own gateway backups: that takes the password. So it
remembers a fingerprint of what the last one held: per device its name, and a hash
of the room, the profiles and each setting, of the links and of the repeater mode.
States, reception and other measured values are not in it, and neither is any device
key or the ID of the gateway.

Most values come from what the gateway has stored. An actuator that was out of reach
keeps its old values there, so it does not look changed or removed.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from ..protocol import NO_ROOM
from .errors import sendable
from .gateway_engine import (
    CLOCK_TOLERANCE,
    Places,
    as_object,
    as_objects,
    device_id,
    firmware,
    source_eurid,
)
from .gateway_history import DeviceState, created_at, device_states, link_identity
from .saved_device import READ_ONLY_PARAMETERS, SIDES, link_parameters

type Fingerprint = dict[str, Any]

# What the gateway keeps itself: never older than the backup.
OWN = "device"


@dataclass
class Changes:
    """What is different on a gateway since its last backup, by name."""

    new: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)
    # The firmware before and now, if it is another one.
    firmware: list[str] = field(default_factory=list)
    # The gateway has something again that the last backup lacks.
    filled: bool = False
    # By device ID: values that differ, but are no newer than the known ones. Only
    # for the debug log.
    held: dict[str, list[str]] = field(default_factory=dict)

    def __bool__(self) -> bool:
        """Return whether there is anything to back up."""
        return self.filled or any(self.as_dict().values())

    def as_dict(self) -> dict[str, list[str]]:
        """Return what the page shows."""
        return {
            "new": self.new,
            "removed": self.removed,
            "changed": self.changed,
            "firmware": self.firmware,
        }


def _plain(value: Any) -> Any:
    """Return 1 and 1.0 as the same value, but true as another one."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return value
    return round(float(value), 6)


def hashed(value: Any) -> str:
    """Return a short hash of a value, the same one after every restart."""
    text = json.dumps(value, sort_keys=True, ensure_ascii=True, default=str)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _links(links: list[dict[str, Any]]) -> str:
    """Return a hash of a link table, whatever its order."""
    return hashed(
        sorted(
            json.dumps(
                [
                    link_identity(link),
                    {k: _plain(v) for k, v in link_parameters(link).items()},
                ],
                sort_keys=True,
                default=str,
            )
            for link in links
        )
    )


def _times(state: DeviceState, created: datetime | None) -> dict[str, str]:
    """Return how old each part is, as far as the gateway tells.

    For links and the repeater mode it only does so when asked by radio. It reads them
    together with the settings, so their time is used for all, to compare the times of
    two backups by the same clock. Nothing is newer than the backup:
    with a gateway clock that was wrong once, all later values would look old.
    """
    settings = state.origin.get("settings")
    hint = settings.time if settings else None
    times = {}
    for part, origin in state.origin.items():
        time = origin.time or (created if origin.read else None)
        if hint and not (origin.read and settings and not settings.read):
            # Else the device answered this, but not for its settings.
            time = hint
        if time is not None:
            times[part] = (min(time, created) if created else time).isoformat()
    return times


def _device(
    state: DeviceState, places: Places, created: datetime | None, found: bool
) -> dict[str, Any]:
    parts: dict[str, dict[str, str]] = {
        OWN: {
            "name": hashed(state.name),
            "room": hashed(state.location),
            "eeps": hashed(state.eeps),
        }
    }
    if "settings" in state.origin:
        parts["settings"] = {
            sendable(key): hashed(_plain(value))
            for key, value in state.settings.items()
            if key.partition("#")[0] not in READ_ONLY_PARAMETERS
        }
    for side in SIDES:
        if side in state.origin:
            parts[side] = {"": _links(state.links[side])}
    if "repeater" in state.origin:
        parts["repeater"] = {"": hashed(state.repeater)}
    name, _ = places.get(state.device_id, (None, None))
    return {
        "name": sendable(state.name or name or state.device_id),
        "parts": parts,
        "times": _times(state, created),
        # Listed without a usable value, which is not the same as gone.
        "unread": sorted(map(sendable, state.unread)),
        # What the backup itself lacks and is only known from before, see ``merge``.
        "carried": [],
        # The gateway only received it, nobody has taken it over.
        "found": found,
    }


def _clock_is_right(created: datetime | None, gateway_time: str | None) -> bool:
    """Tell whether the gateway's times can be compared with earlier ones.

    Without its time nothing speaks against it.
    """
    try:
        time = datetime.fromisoformat(gateway_time) if gateway_time else None
    except ValueError:
        return True
    if time is None or time.tzinfo is None or created is None:
        return True
    return abs(created - time) <= CLOCK_TOLERANCE


def fingerprint(
    backup: Mapping[str, Any], places: Places, gateway_time: str | None = None
) -> Fingerprint:
    """Return what tells this state of a gateway from another one.

    ``gateway_time`` is what the gateway takes for the present time.
    """
    created = created_at(backup)
    found = {
        device_id(device)
        for device in as_objects(backup.get("devices"))
        if device.get("operable") is False
    }
    return {
        "firmware": firmware(backup),
        # With a wrong clock, a changed value would look older than the saved one.
        "clock": _clock_is_right(created, gateway_time),
        # Entries without a valid ID: a device that is missing can be one of them.
        "complete": not any(
            error.get("path") == "/devices"
            for error in as_objects(backup.get("errors"))
        ),
        "devices": {
            key: _device(state, places, created, key in found)
            for key, state in device_states(backup).items()
            if key != source_eurid(backup)
        },
    }


def forget_no_room(state: object) -> None:
    """Correct a stored fingerprint that has the name for no room as a room.

    Earlier versions took it for one. Without this, every such device would look
    changed once.
    """
    for device in as_object(as_object(state).get("devices")).values():
        own = as_object(as_object(as_object(device).get("parts")).get(OWN))
        if own.get("room") == hashed(NO_ROOM):
            own["room"] = hashed(None)


def _is_older(before: Mapping[str, Any], now: Mapping[str, Any], part: str) -> bool:
    """Tell whether the gateway's value is known to be no newer than the saved one.

    If an actuator does not answer at night, firmware 1.21.30 can show another value
    for a setting than the one it read, with the time of the earlier reading. So
    settings only count once their time moves on. Links and the repeater mode have no
    time of their own, they can change without it.
    """
    one, other = (as_object(d.get("times")).get(part) for d in (before, now))
    if not one or not other:
        return False
    saved, present = datetime.fromisoformat(one), datetime.fromisoformat(other)
    return present < saved or (part == "settings" and present == saved)


def _merge_device(
    before: dict[str, Any], now: dict[str, Any], clock: bool
) -> tuple[bool, bool, list[str]]:
    """Fill ``now`` with what is only known from before.

    Return whether it differs, whether it has what the last backup lacks, and which
    values are left out because they are no newer.
    """
    differs = False
    held: list[str] = []
    parts = now["parts"]
    carried = set(now["carried"])
    for part, old in before["parts"].items():
        if part not in parts or (
            clock and part != OWN and _is_older(before, now, part)
        ):
            # Not readable at the moment, or an older state than the saved one.
            if (values := parts.get(part)) != old:
                carried.add(part)
                held += [
                    f"{part} {key}".rstrip()
                    for key in sorted({*old, *(values or {})})
                    if values is not None and old.get(key) != values.get(key)
                ]
            parts[part] = old
            if time := before["times"].get(part):
                now["times"][part] = time
        elif part == "settings":
            for key in now["unread"]:
                if key in old and key not in parts[part]:
                    parts[part][key] = old[key]
                    carried.add(f"{part} {key}")
    for part, values in parts.items():
        differs = differs or values != before["parts"].get(part)
    now["carried"] = sorted(carried)
    # With all settings missing, so is each of them.
    whole = {name for name in carried if " " not in name}
    filled = any(
        name not in carried and name.partition(" ")[0] not in whole
        for name in before.get("carried", [])
    )
    return differs, filled, held


def device_count(state: Fingerprint) -> int:
    """Return how many devices the gateway listed, without those of an earlier state."""
    return len(state["devices"].keys() - set(state.get("unlisted", [])))


def merge(before: Fingerprint | None, now: Fingerprint) -> Changes:
    """Compare two fingerprints and complete the later one.

    What the gateway does not deliver at the moment, or only an older state of, is
    taken over from ``before`` into ``now``. It then counts as a change once the
    gateway has read it again, and not twice. As a backup made now lacks it, it is
    noted as ``carried``.

    Devices the gateway only found come and go. They are left out until they are taken
    over.
    """
    changes = Changes()
    saved = before["devices"] if before else {}
    for key in [
        k for k, d in now["devices"].items() if d.get("found") and k not in saved
    ]:
        del now["devices"][key]
    if before is None:
        return changes
    devices = now["devices"]
    for key, device in devices.items():
        if (old := saved.get(key)) is None:
            changes.new.append(device["name"])
            continue
        differs, filled, held = _merge_device(old, device, now.get("clock", True))
        if held:
            changes.held[key] = held
        changes.filled |= filled
        if differs:
            changes.changed.append(device["name"])
    for key, old in saved.items():
        if key in devices:
            continue
        if now["complete"]:
            changes.removed.append(old["name"])
        else:
            devices[key] = {**old, "carried": sorted(old["parts"])}
            now.setdefault("unlisted", []).append(key)
    if now["firmware"] is None:
        now["firmware"] = before["firmware"]
    elif before["firmware"] not in (None, now["firmware"]):
        changes.firmware = [before["firmware"], now["firmware"]]
    for names in (changes.new, changes.removed, changes.changed):
        names.sort(key=str.casefold)
    return changes
