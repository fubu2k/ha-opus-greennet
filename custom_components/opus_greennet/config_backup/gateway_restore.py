"""Write names, settings and links from a gateway backup back to devices.

The gateway cannot create a device from a backup: a deleted device has to be
learned in again first. After that this module compares it with the backup and
writes only what differs. Every write is sent once, never repeated, and read
back afterwards. Settings and links are read by radio on their own: one that does
not answer stays open, the name and the other one are written all the same.

Link tables are merged, never replaced: what the device holds now stays exactly
as it is, saved links are added. The gateway replaces each list that is sent, so
a list always has to be complete (measured with firmware 1.21.30). Only an undo
takes links away, namely those that a restore has added, and a replacement: links
to the old device then lead to the new one. Links that were chosen on the page are
added and taken away as well, see ``LinkEdit``.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Collection, Hashable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from typing import Any

from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from ..api import OpusApiError, OpusGatewayClient
from ..const import (
    KEY_CHANNEL,
    KEY_FUNCTION_ROCKER_A,
    KEY_FUNCTION_ROCKER_B,
    SETTING_CONSTRAINTS,
)
from ..coordinator import OpusGreenNetCoordinator
from ..protocol import room_text
from .errors import async_error_text, async_only_device_failed
from .gateway_engine import (
    DEVICE_ID_RE,
    as_object,
    as_objects,
    device_id,
    first_eep,
    has_wrong_code,
    strip_envelope,
)
from .saved_device import (
    MAX_LINKS,
    READ_ONLY_PARAMETERS,
    SIDES,
    Link,
    LinkEdit,
    SavedDevice,
    Undo,
    describe_link,
    is_unused,
    link_name,
    link_parameters,
    name_text,
    parameter_name,
    parameter_units,
    parameter_values,
    plain_link,
    setting_text,
    value_text,
)
from .texts import GOOD, tr

# What the rocker of an actuator itself switches.
OWN_ROCKERS = frozenset({KEY_FUNCTION_ROCKER_A, KEY_FUNCTION_ROCKER_B})

type Say = Callable[[str], None]
type Labels = Mapping[str, str]

# The parts of a device that are written each on their own, see ``part_of``.
PARTS = frozenset({"name", "settings", "links"})
EEP_RE = re.compile(r"[0-9A-F]{2}-[0-9A-F]{2}-[0-9A-F]{2}", re.IGNORECASE)
# Fields of a link and of its parameters that are written, and those that only
# explain a value. A link with any other field is left to the user.
LINK_FIELDS = frozenset({"deviceId", "eep", "channel", "parameters"})
LINK_NOTES = frozenset({"friendlyId"})
LINK_PARAMETER_FIELDS = frozenset({"key", "value"})
LINK_PARAMETER_NOTES = frozenset({"description", "meaning", "unit"})
# Profiles of wall switches: only their links have a rocker.
ROCKER_EEPS = ("F6-02-", "F6-03-")
# A text that begins with an address: nothing says yet what it belongs to.
UNNAMED_RE = re.compile(r"([0-9A-F]{8}|…[0-9A-F]{4})\b", re.IGNORECASE)
# Only one sensor can have this function at an actuator, for one channel or both.
ONLY_ONCE = "illuminationThreshold"


@dataclass
class DevicePlan:
    """What a restore would write to one device.

    ``changes`` and ``manual`` hold the text for the page by a key that names
    the value meant. The key stays the same when the device changes, so a plan
    made after writing tells what has arrived.
    """

    device_id: str
    label: str
    # Names of the linked devices, by ID.
    labels: Labels = field(default_factory=dict)
    name: str | None = None
    parameters: dict[str, Any] = field(default_factory=dict)
    tables: dict[str, list[Link]] | None = None
    changes: dict[str, str] = field(default_factory=dict)
    manual: dict[str, str] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    # What to know before writing.
    notes: list[str] = field(default_factory=list)
    # "settings" or "links" that could not be read, with the reason. Nothing of
    # them is known, so nothing of them is written or claimed.
    open: dict[str, str] = field(default_factory=dict)
    # The links the device had for this plan. ``tables`` holds them as well, so
    # it must not be sent to a device that has other ones by now.
    links: dict[str, list[Any]] | None = None
    # Read once more right before writing.
    links_now: dict[str, list[Any]] | None = None
    # Side and identity of the links only the gateway lists, see ``_only_listed``.
    only_listed: frozenset[tuple[str, Hashable]] = frozenset()
    # The parts whose request has left; without an answer that is not certain.
    sent: set[str] = field(default_factory=set)
    # The settings only fit once the links are there: without the link, a device
    # that lets go of its own rocker could not be switched at the wall any more.
    links_first: bool = False
    # All else the device has, by the keys of ``changes``: its name and value.
    present: dict[str, tuple[str, Any]] = field(default_factory=dict)
    # The step the device rounds a setting to.
    steps: dict[str, float] = field(default_factory=dict)
    # The device as the gateway listed it, and what it answered, for saving it.
    read: dict[str, Any] = field(default_factory=dict)

    # Name, value before and value after of a change that sets a value, by key.
    values: dict[str, tuple[str, str, str]] = field(default_factory=dict)
    # Name and place on their own; ``label`` is both in one line.
    title: str = ""
    place: str = ""
    # The gateway lists a wrong secure code: waiting does not help then.
    wrong_code: bool = False
    # The device has no link yet: an undo cannot take this one back completely.
    first_link: bool = False

    def set_value(self, key: str, name: str, before: str, after: str) -> None:
        """Note a value that is to be written."""
        self.values[key] = name, before, after
        self.changes[key] = f"{name}: {before} → {after}"

    def without(self, parts: Iterable[str]) -> DevicePlan:
        """Return this plan with nothing to write in these parts."""
        left = replace(self, changes=dict(self.changes))
        if "settings" in parts:
            left.parameters = {}
        if "links" in parts:
            left.tables = None
        for key in self.changes:
            if part_of(key) in parts:
                del left.changes[key]
        return left

    @property
    def writes(self) -> tuple[Any, ...]:
        """Everything that would be sent, for comparing two plans."""
        return (self.name, self.parameters, _without_notes(self.tables))

    def as_dict(self) -> dict[str, Any]:
        """Return what the page shows."""
        return {
            "id": self.device_id,
            "name": self.label,
            "title": self.title or self.label,
            "place": self.place,
            # Lets the page show such a line of ``changes`` as a table.
            "values": [
                {
                    "text": line,
                    "name": name,
                    "before": before,
                    "after": after,
                    # What an undo adds, see ``_note_undo``.
                    "note": line.removeprefix(f"{name}: {before} → {after}").strip(),
                }
                for key, line in self.changes.items()
                if key in self.values
                for name, before, after in [self.values[key]]
            ],
            "changes": list(self.changes.values()),
            "manual": list(self.manual.values()),
            "errors": self.errors,
            "notes": self.notes,
            "open": list(self.open.values()),
            "wrong_code": self.wrong_code,
            "first_link": self.first_link,
        }


def part_of(key: str) -> str:
    """Return the part of a device that a key of ``changes`` belongs to."""
    kind = key.partition(" ")[0]
    if kind in SIDES:
        return "links"
    return "settings" if kind == "parameter" else kind


def has_saved_link(saved: SavedDevice, plan: DevicePlan) -> bool:
    """Return whether a button or sensor of the backup controls the device already."""
    there = _functions_there((plan.links or {}).get("inbound", []))
    return any(
        _functions(link) in there.get(_identity_key(link), [])
        for link in saved.links["inbound"]
    )


def _without_notes(tables: dict[str, list[Any]] | None) -> dict[str, Any] | None:
    """Return links without the notes, such as the name of the other device.

    A restore can rename that one while the links are compared.
    """
    return tables and {
        side: [
            {key: value for key, value in link.items() if key not in LINK_NOTES}
            if isinstance(link, dict)
            else link
            for link in links
        ]
        for side, links in tables.items()
    }


def _link_identity(link: Any) -> tuple[Any, ...] | None:
    """Tell links apart: a wall switch may be linked once per rocker."""
    if not isinstance(link, dict) or not isinstance(link.get("deviceId"), str):
        return None
    parameters = link_parameters(link)
    # The gateway names the channel among the parameters. One button can be linked
    # to both channels of an actuator.
    channel = link.get("channel", parameters.get(KEY_CHANNEL))
    eep = str(link.get("eep")).casefold()
    rocker = parameters.get("rocker")
    if not eep.upper().startswith(ROCKER_EEPS):
        rocker = None
    # Written in another way it is still the same link, not a second one.
    return (
        link["deviceId"].casefold(),
        eep,
        "0" if channel is None else str(channel).casefold(),
        rocker.casefold() if isinstance(rocker, str) else rocker,
    )


def _functions(link: Link) -> list[tuple[str, str]]:
    """Return what a link does, without what is part of its identity.

    A function that is off can be missing: the gateway stores it as off then.
    """
    return sorted(
        (key, str(value).casefold())
        for key, value in link_parameters(link).items()
        if key not in ("rocker", KEY_CHANNEL) and not is_unused(value)
    )


def _identity_key(link: Any) -> Hashable:
    """Return the identity of a link for a lookup, whatever values it holds."""
    identity = _link_identity(link)
    try:
        hash(identity)
    except TypeError:
        return repr(identity)
    return identity


def _slot(link: Any) -> tuple[Any, ...] | None:
    """Return button and channel of a link: whatever else it holds, only one counts.

    One wall switch can be linked with either of two profiles.
    """
    if (identity := _link_identity(link)) is None:
        return None
    return identity[0], *identity[2:]


def link_key(link: Any) -> str:
    """Name a link with all its values, for comparing whole tables."""
    if (identity := _link_identity(link)) is None:
        return repr(link)
    return f"{identity} {_functions(link)}"


def _clean_link(link: Link) -> Link | None:
    """Return a saved link with checked fields only, None if it is unusual."""
    parameters = link.get("parameters", [])
    if (
        link.keys() - LINK_FIELDS - LINK_NOTES
        or not DEVICE_ID_RE.fullmatch(link["deviceId"])
        or not isinstance(link.get("eep"), str)
        or not EEP_RE.fullmatch(link["eep"])
        or not isinstance(link.get("channel", 0), (int, str))
        or not isinstance(parameters, list)
    ):
        return None
    for entry in parameters:
        if (
            not isinstance(entry, dict)
            or entry.keys() - LINK_PARAMETER_FIELDS - LINK_PARAMETER_NOTES
            or not isinstance(entry.get("key"), str)
            or not isinstance(entry.get("value"), (str, int, float))
        ):
            return None
    clean: Link = {
        key: link[key] for key in ("deviceId", "eep", "channel") if key in link
    }
    if "parameters" in link:
        clean["parameters"] = [
            {"key": entry["key"], "value": entry["value"]} for entry in parameters
        ]
    return clean


def _functions_there(
    links: Iterable[Any],
) -> dict[Hashable, list[list[tuple[str, str]]]]:
    """Return what the links with the same identity do."""
    found: dict[Hashable, list[list[tuple[str, str]]]] = {}
    for link in links:
        if _link_identity(link) is not None:
            found.setdefault(_identity_key(link), []).append(_functions(link))
    return found


def merge_links(
    current: Iterable[Any],
    saved: Iterable[Link],
    labels: Labels | None = None,
    side: str = "inbound",
) -> tuple[list[Any], dict[str, str], dict[str, str]]:
    """Add saved links to the current ones, which stay as they are.

    Returns the links, what was added and what is left to the user.
    """
    merged = list(current)
    # What the links to each button do that are there already.
    there = _functions_there(merged)
    changes: dict[str, str] = {}
    manual: dict[str, str] = {}
    for link in saved:
        key = link_key(link)
        same = there.get(_identity_key(link))
        if same and _functions(link) in same:
            continue
        if (clean := _clean_link(link)) is None:
            manual[key] = tr(
                "{deviceid} has unknown details, please link it by hand.",
                deviceid=link_name(link, labels, side),
            )
        elif same:
            manual[key] = tr(
                "{describe_link} is already linked with other values, "
                "please check by hand.",
                describe_link=describe_link(clean, labels, side),
            )
        else:
            merged.append(clean)
            there[_identity_key(clean)] = [_functions(clean)]
            changes[key] = tr(
                "{describe_link}: add", describe_link=describe_link(clean, labels, side)
            )
    return merged, changes, manual


def remove_links(
    current: Iterable[Any],
    added: Iterable[Link],
    before: Iterable[Link] = (),
    labels: Labels | None = None,
    side: str = "inbound",
) -> tuple[list[Any], dict[str, str], dict[str, str]]:
    """Take links away that a restore has added; all others stay as they are.

    As many stay as there were ``before``. One from before with other values, such as
    the function a rocker had, is what an undo brings back and no change to report.
    Returns the links, what was removed and what is left to the user.
    """
    current = list(current)
    added = list(added)
    old = Counter(map(link_key, before))
    keys = [link_key(link) for link in current]
    # How often each link is left, by what it has in common with others.
    left: dict[Hashable, Counter[str]] = {}
    for link, key in zip(current, keys, strict=True):
        left.setdefault(_identity_key(link), Counter())[key] += 1
    gone: Counter[str] = Counter()
    count = Counter(keys)
    count.subtract(old)
    # One that is there more often than that was linked by hand since.
    more = count - Counter(map(link_key, added))
    changes: dict[str, str] = {}
    manual: dict[str, str] = {}
    for link in added:
        key = link_key(link)
        name = describe_link(link, labels, side)
        alike = left.get(_identity_key(link), Counter())
        if count[key] > 0 and key not in more:
            gone[key] += 1
            alike[key] -= 1
            count[key] -= 1
            changes[f"remove {key}"] = tr("{describe_link}: remove", describe_link=name)
        elif key in more or any(
            number > 0 and other != key and other not in old
            for other, number in alike.items()
        ):
            manual[f"remove {key}"] = tr(
                "{describe_link} was changed since it was added, please remove it "
                "by hand.",
                describe_link=name,
            )
    stay = []
    for link, key in zip(current, keys, strict=True):
        # The first ones of several that are the same.
        if gone[key]:
            gone[key] -= 1
        else:
            stay.append(link)
    return stay, changes, manual


def edited_links(
    current: Iterable[Any], edit: LinkEdit
) -> tuple[list[Link], list[Link]]:
    """Return the links to take away and those to add, by what the device has now.

    Both are empty once the device has what is wanted.
    """
    current = list(current)
    gone = {_slot(link) for link in edit.remove}
    remove = [link for link in current if _slot(link) in gone]
    add = []
    for link in edit.add:
        same = [m for m in current if _slot(m) == _slot(link)]
        if len(same) == 1 and _functions(same[0]) == _functions(link):
            continue
        if same:
            # Known to work with this device and this button.
            link = {**link, "eep": same[0]["eep"]}
        remove += same
        add.append(link)
    return remove, add


def _refused(links: list[Any], edit: LinkEdit) -> str | None:
    """Say why the actuator cannot hold these links, None if it can."""
    if edit.size is not None and len(links) > edit.size:
        return tr(
            "All {number} places for buttons and sensors are taken. Remove a link "
            "first.",
            number=edit.size,
        )
    deciding = {
        identity[0]
        for link in links
        if (identity := _link_identity(link)) and ONLY_ONCE in dict(_functions(link))
    }
    if len(deciding) > 1:
        return tr(
            "Another sensor already decides whether it is dark enough. Only one can."
        )
    return None


def _receiver_links(
    current: Iterable[Any], edit: LinkEdit, labels: Labels | None
) -> tuple[list[Link], dict[str, str]]:
    """Return the links to a receiver nobody uses, and why they cannot be removed.

    An actuator that does not report to the gateway in use would look dead in Home
    Assistant, so nothing is taken away unless a link to that gateway stays.
    """
    if edit.receiver is None:
        return [], {}
    address = edit.receiver.casefold()
    linked = [
        (link, identity[0])
        for link in current
        if (identity := _link_identity(link)) is not None
    ]
    gone = [link for link, receiver in linked if receiver == address]
    if not gone:
        return [], {}
    name = describe_link(gone[0], labels, "outbound")
    own = {address.casefold() for address in edit.own}
    if address in own or not any(receiver in own for _, receiver in linked):
        reason = tr(
            "{describe_link} stays: this device names no link to the gateway in use, "
            "so removing this one could cut it off.",
            describe_link=name,
        )
    elif any(_clean_link(link) is None for link in gone):
        # An undo could not add it again.
        reason = tr(
            "{describe_link} has unknown details, please remove it by hand.",
            describe_link=name,
        )
    else:
        return gone, {}
    return [], {"receiver": reason}


def _last_links(
    links: Iterable[Link], labels: Labels | None, side: str
) -> dict[str, str]:
    """Leave links to the user because the list would be empty without them.

    The ConfigTool of the manufacturer never writes an empty list: some actuators
    then send their answer to a wrong address. Whether that also happens through
    the gateway is not known, so the page does not write one either.
    """
    return {
        f"remove {link_key(link)}": tr(
            "{describe_link}: please remove it by hand, for example with the OPUS "
            "ConfigTool. Until then this link keeps working. The list would be empty "
            "without it, and the page writes no empty list because some actuators may "
            "answer wrongly after that.",
            describe_link=describe_link(link, labels, side),
        )
        for link in links
    }


def swap_links(
    current: Iterable[Any],
    old: str,
    new: str,
    labels: Labels | None = None,
    side: str = "inbound",
    not_with: frozenset[str] = frozenset(),
) -> tuple[list[Any], dict[str, str], dict[str, str]]:
    """Let links to the device ``old`` lead to ``new``; all others stay as they are.

    Links with a profile in ``not_with`` stay as well: ``new`` does not have it.
    Returns the links, what was changed and what is left to the user. The key of a
    change is that of the new link, as if it was added.
    """
    current = list(current)
    there = _functions_there(current)
    left: list[Any] = []
    changes: dict[str, str] = {}
    manual: dict[str, str] = {}
    for link in current:
        identity = _link_identity(link)
        if identity is None or identity[0] != old.casefold():
            left.append(link)
            continue
        name = describe_link(link, labels, side)
        if (clean := _clean_link(link)) is None:
            left.append(link)
            manual[link_key(link)] = tr(
                "{describe_link} has unknown details. Please link the replacement "
                "by hand.",
                describe_link=name,
            )
            continue
        if str(clean["eep"]).upper() in not_with:
            left.append(link)
            manual[link_key(link)] = tr(
                "{describe_link}: the replacement does not use this profile. "
                "Please link it by hand.",
                describe_link=name,
            )
            continue
        moved = {**clean, "deviceId": new}
        same = there.get(_identity_key(moved), [])
        if same and any(functions != _functions(moved) for functions in same):
            left.append(link)
            manual[link_key(link)] = tr(
                "{describe_link} is already linked with other values, "
                "please check by hand.",
                describe_link=describe_link(moved, labels, side),
            )
        elif same or moved in left:
            changes[f"remove {link_key(link)}"] = tr(
                "{describe_link}: remove", describe_link=name
            )
        else:
            left.append(moved)
            changes[link_key(moved)] = tr(
                "{describe_link}: now {name}",
                describe_link=name,
                name=link_name(moved, labels, side),
            )
    return left, changes, manual


def unexpected_links(now: DevicePlan, after: DevicePlan) -> list[str]:
    """Compare the whole tables that were sent with what the device holds.

    That a saved link has arrived says nothing about the others: the gateway may
    have dropped one that was there before, or stored one twice. A saved link
    that is missing or has other values is reported by the plan ``after``.
    """
    if "links" not in now.sent or after.links is None:
        return []
    errors = []
    for side in SIDES:
        before = (now.links or {}).get(side, [])
        sent = (now.tables or {}).get(side, [])
        read = (after.links or {}).get(side, [])
        text = {
            link_key(link): str(link)
            if _link_identity(link) is None
            else describe_link(link, now.labels, side)
            for link in (*before, *read)
        }
        sent_keys, read_keys = (Counter(map(link_key, t)) for t in (sent, read))
        # One of two that were the same is no loss, and an undo removes some.
        lost = dict.fromkeys(
            k for k in map(link_key, before) if k not in read_keys and k in sent_keys
        )
        removed = Counter(map(link_key, before)) - sent_keys
        # A list, because an unusual link can hold values that no set takes.
        reported = [
            _link_identity(link)
            for link in sent
            if (key := link_key(link)) not in read_keys and key not in lost
        ]
        extra = Counter(
            link_key(link) for link in read if _link_identity(link) not in reported
        )
        # One that was to be removed and is still there: also in the plan ``after``.
        extra -= removed
        lines = {
            key: tr("The link {link} is now there more than once.", link=text[key])
            if key in sent_keys
            else tr("The link {link} is now there, but was not sent.", link=text[key])
            for key in extra - sent_keys
        }
        errors += [
            tr("The link {link} was there before and is now missing.", link=text[key])
            for key in lost
        ]
        errors += lines.values()
    return errors


def side_effects(now: DevicePlan, after: DevicePlan) -> list[str]:
    """Name what is different after writing although it was not written."""
    return [
        tr(
            "{name} is now {new}, before it was {old}.",
            name=name,
            new="-" if new is None else new,
            old="-" if old is None else old,
        )
        for key, (name, old) in now.present.items()
        if key not in now.changes
        and not same_value(new := after.present.get(key, (name, old))[1], old)
    ]


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def same_value(one: Any, other: Any, step: float = 0.0) -> bool:
    """Whether two values are equal, numbers within half a step."""
    if _is_number(one) and _is_number(other):
        return bool(abs(one - other) <= max(step / 2, 1e-6))
    return type(one) is type(other) and bool(one == other)


def accepts(value: Any, choices: list[dict[str, Any]]) -> tuple[bool, float]:
    """Return whether the catalog lists ``value``, and the step of its range."""
    for choice in choices:
        area = as_object(choice.get("range"))
        low, high = area.get("min"), area.get("max")
        if (
            _is_number(value)
            and isinstance(low, (int, float))
            and isinstance(high, (int, float))
            and low <= value <= high
        ):
            step = area.get("step")
            return True, float(step) if isinstance(step, (int, float)) else 0.0
        if "value" in choice and same_value(choice["value"], value):
            return True, 0.0
    return False, 0.0


async def _note_wrong_code(
    coordinator: OpusGreenNetCoordinator, plan: DevicePlan
) -> None:
    """Ask why a part stayed open: the failed read itself can have told it."""
    try:
        device = await async_present_device(coordinator, plan.device_id)
    except OpusApiError:
        return
    if device is not None and "remanState" in device:
        plan.wrong_code = has_wrong_code(device)


async def async_plan(
    coordinator: OpusGreenNetCoordinator,
    saved: SavedDevice,
    present: dict[str, Any],
    written: Iterable[str] = (),
    *,
    label: str | None = None,
    labels: Labels | None = None,
    skip: Mapping[str, str] | None = None,
    known: Collection[str] | None = None,
) -> DevicePlan:
    """Compare one device with the backup; reads only.

    ``present`` is the device object the gateway lists now. ``written`` names
    the settings that a restore has just written. Parts in ``skip`` are open
    already: they are not asked again, their reason is kept. ``known`` are the IDs of
    the devices that the gateway or Home Assistant knows, if the links come from a
    backup.
    """
    raw_id = str(present["deviceId"])
    plan = DevicePlan(raw_id, label or saved.name or raw_id, labels or {})
    plan.wrong_code = has_wrong_code(present)
    plan.open.update(skip or {})
    plan.read["device"] = present
    if present.get("operable") is False:
        # Listed, but its own path still answers 404 until it has been read in.
        plan.errors.append(
            tr(
                "The gateway is still reading in this device. Wait about a "
                "minute, then check again. If it stays like this, learn it "
                "in once more."
            )
        )
        return plan
    eep = first_eep(present)
    if not EEP_RE.fullmatch(eep or "") or not EEP_RE.fullmatch(saved.eep or ""):
        plan.errors.append(
            tr("The device profile is missing or invalid. Nothing is written.")
        )
        return plan
    if saved.eep != eep:
        plan.errors.append(
            tr(
                "The device is learned in with another profile ({eep}) than "
                "in the backup ({eep_2}). Nothing is written.",
                eep=eep,
                eep_2=saved.eep,
            )
        )
        return plan
    name = name_text(present.get("friendlyId"))
    plan.present["name"] = ("Name", name)
    room = room_text(present.get("location"))
    plan.present["location"] = (tr("Room"), room or None)
    if saved.name and saved.name != name:
        plan.name = saved.name
        plan.set_value("name", "Name", name or "-", saved.name)
    if saved.location and saved.location != room:
        plan.manual["location"] = tr(
            "Set the room “{location}” in the gateway by hand, the "
            "gateway does not accept it here.",
            location=saved.location,
        )
    if saved.actuator:
        if "settings" not in plan.open:
            await _plan_parameters(coordinator, saved, plan, written)
        if "links" not in plan.open:
            await _plan_links(coordinator, saved, plan, known)
        plan.links_first = saved.edit is not None and bool(saved.edit.add)
        if (
            saved.edit is not None
            and saved.edit.add
            and ("links" in plan.open or "inbound refused" in plan.manual)
        ):
            # They belong to the link: without it the own rocker must go on working.
            plan.parameters = {}
            plan.changes = plan.without(["settings"]).changes
        if plan.open.keys() - (skip or {}).keys():
            await _note_wrong_code(coordinator, plan)
    elif saved.parameters:
        plan.manual["settings"] = tr(
            "Check the settings of this sensor by hand: it sleeps most "
            "of the time and cannot be reached reliably over the radio."
        )
    if saved.undo is not None:
        _note_undo(plan, saved.undo)
    if plan.errors and plan.changes:
        # The gateway itself is in trouble, so nothing is offered.
        plan.name, plan.parameters, plan.tables = None, {}, None
        plan.changes = {}
        plan.notes.clear()
        plan.first_link = False
        plan.errors.append(tr("Nothing is written to this device. Please check again."))
    return plan


def _note_undo(plan: DevicePlan, undo: Undo) -> None:
    """Say what an undo cannot set back, and what was changed after the restore."""
    name = plan.present["name"][1]
    if undo.name and undo.label is None and name == undo.name:
        plan.manual["name"] = tr(
            "The device had no name before. The page cannot remove one, please do "
            "it by hand."
        )
    drifted = {"name"} if plan.name and name != undo.name else set()
    for key, (title, value) in plan.present.items():
        setting = key.removeprefix("parameter ")
        if setting == key or setting not in undo.before:
            continue
        step = plan.steps.get(setting, 0.0)
        if key in plan.changes:
            if not same_value(value, undo.parameters.get(setting), step):
                drifted.add(key)
        elif key not in plan.manual and not same_value(
            value, undo.before[setting], step
        ):
            plan.manual[key] = tr(
                "{name} is now {new}, before it was {old}. The page did not write "
                "this, please check by hand.",
                name=title,
                new=setting_text(setting, value),
                old=setting_text(setting, undo.before[setting]),
            )
    for key in drifted:
        plan.changes[key] += tr(" (not the value that was written back)")


async def _note_unread(
    coordinator: OpusGreenNetCoordinator,
    plan: DevicePlan,
    part: str,
    text: str,
    err: Exception,
) -> None:
    """Leave a part open if only the device is silent, else it is an error."""
    if await async_only_device_failed(coordinator, err):
        plan.open[part] = text
    else:
        plan.errors.append(text)


async def _plan_parameters(
    coordinator: OpusGreenNetCoordinator,
    saved: SavedDevice,
    plan: DevicePlan,
    written: Iterable[str],
) -> None:
    if not saved.parameters:
        return
    try:
        answer = await coordinator.async_read_and_show_settings(plan.device_id, written)
        plan.read["configuration"] = strip_envelope(answer)
        current, units = parameter_values(answer), saved.units | parameter_units(answer)
        plan.present |= {
            f"parameter {key}": (parameter_name(key), value)
            for key, value in current.items()
            if key.partition("#")[0] not in READ_ONLY_PARAMETERS
        }
        different = {
            key: value
            for key, value in saved.parameters.items()
            if key.partition("#")[0] not in READ_ONLY_PARAMETERS
            and not (key in current and same_value(current[key], value))
        }
        if not different:
            return
        document = await coordinator.async_get_device_parameters(plan.device_id)
    except (HomeAssistantError, OpusApiError) as err:
        text = await async_error_text(coordinator.hass, coordinator, err)
        text = tr("Settings cannot be read: {err}", err=text)
        await _note_unread(coordinator, plan, "settings", text, err)
        return
    catalog = {
        key: as_objects(entry.get("values"))
        for entry in as_objects(document.get("parameters"))
        if isinstance(key := entry.get("key"), str)
    }
    # Which channel a written value is for cannot be said, so nothing is written
    # to a device that keeps settings for each channel.
    channels = any("#" in key for key in (*saved.parameters, *current))
    for key, value in different.items():
        name = parameter_name(key)
        allowed, step = accepts(value, catalog.get(key, []))
        plan.steps[key] = step
        if channels:
            plan.manual[f"parameter {key}"] = tr(
                "{name} = {value}: the device has settings for each channel, "
                "please set it by hand.",
                name=name,
                value=setting_text(key, value, saved.units),
            )
        elif key not in current or not allowed:
            plan.manual[f"parameter {key}"] = tr(
                "{name} = {value}: the device does not accept this, "
                "please check by hand.",
                name=name,
                value=setting_text(key, value, saved.units),
            )
        elif not same_value(current[key], value, step):
            plan.parameters[key] = value
            before, after = (setting_text(key, v, units) for v in (current[key], value))
            plan.set_value(f"parameter {key}", name, before, after)
    _leave_out_conflicts(saved, plan, current)


def _gap(values: dict[str, Any], larger: str, smaller: str) -> float | None:
    """Return by how much one setting is above the other, if both are numbers."""
    high, low = values.get(larger), values.get(smaller)
    if not isinstance(high, (int, float)) or not isinstance(low, (int, float)):
        return None
    return high - low


def _leave_out_conflicts(
    saved: SavedDevice, plan: DevicePlan, current: dict[str, Any]
) -> None:
    """Do not write a value that contradicts one that stays as it is.

    If of two limits only one can be written, the lower one may end up above the
    upper one. The user then sets both. Two that were saved together are fine.
    """
    # Leaving one out can bring it into conflict with a third one.
    for _ in SETTING_CONSTRAINTS:
        after = current | plan.parameters
        for _, larger, smaller in SETTING_CONSTRAINTS:
            pair = (larger, smaller)
            gap, before = _gap(after, *pair), _gap(current, *pair)
            if (
                gap is None
                or gap >= 0
                or (before is not None and gap >= before)
                or all(after[key] == saved.parameters.get(key) for key in pair)
            ):
                continue
            for key, other in (pair, pair[::-1]):
                if key not in plan.parameters:
                    continue
                value = plan.parameters.pop(key)
                del plan.changes[f"parameter {key}"]
                plan.manual[f"parameter {key}"] = tr(
                    "{name} = {value}: does not go together with {other}, "
                    "please set both by hand.",
                    name=parameter_name(key),
                    value=value_text(value),
                    other=parameter_name(other),
                )


async def _read_links(
    coordinator: OpusGreenNetCoordinator, raw_id: str
) -> dict[str, list[Any]] | None:
    """Return the links as the device holds them, nothing left out.

    A side the device does not name is missing. None if the answer is not a table, or
    one with more links than any device can hold.
    """
    document = await coordinator.async_get_device_link_tables(raw_id, mask=False)
    block: Any = as_object(document.get("linkTables"))
    read = {side: block[side] for side in SIDES if side in block}
    if not read or not all(
        isinstance(links, list) and len(links) <= MAX_LINKS for links in read.values()
    ):
        return None
    return read


async def _is_empty(
    coordinator: OpusGreenNetCoordinator, plan: DevicePlan, side: str
) -> bool:
    """Ask what the gateway has stored for a side the device did not name."""
    try:
        present = await async_present_device(coordinator, plan.device_id)
    except OpusApiError:
        return False
    stored = (present or {}).get("linkTables")
    return isinstance(stored, dict) and stored.get(side, []) == []


async def _only_listed(
    coordinator: OpusGreenNetCoordinator,
    device_id: str,
    read: dict[str, list[Any]],
    sides: Iterable[str],
) -> dict[tuple[str, Hashable], Any]:
    """Return the links the gateway has stored but its answer leaves out (no radio).

    It replaces the lists it gets, so they would be gone. A list that is not sent
    stays as it is and does not matter.
    """
    present = await async_present_device(coordinator, device_id)
    stored = as_object((present or {}).get("linkTables"))
    found = {}
    for side in sides:
        links = stored.get(side)
        held = {_identity_key(link) for link in read.get(side, [])}
        for link in links if isinstance(links, list) else ():
            if (key := _identity_key(link)) not in held:
                found[side, key] = link
    return found


def _note_only_listed(
    plan: DevicePlan,
    only: Mapping[tuple[str, Hashable], Any],
    tables: Mapping[str, list[Any]],
) -> None:
    """Name the links that the gateway lists but the device does not have.

    It can have been reset, or the button was unlinked at the device itself.
    """
    plan.only_listed = frozenset(only)
    written = {(side, _identity_key(m)) for side in tables for m in tables[side]}
    names = [
        str(link)
        if _link_identity(link) is None
        else describe_link(link, plan.labels, key[0])
        for key, link in only.items()
        if key not in written
    ]
    if names:
        plan.notes.append(
            tr(
                "The gateway still lists links that the device itself does not have: "
                "{names}. They are not written.",
                names="; ".join(names),
            )
        )


def _note_strangers(
    plan: DevicePlan, added: Iterable[Link], known: Collection[str]
) -> None:
    """Warn of a transmitter that only a backup names.

    Its ID is cut off: one that could be a gateway is hidden in the other texts.
    """
    strangers = {link["deviceId"].upper() for link in added} - {*known}
    if strangers:
        plan.notes.append(
            tr(
                "Neither the gateway nor Home Assistant knows these buttons or "
                "sensors: {names}. Once linked, they control this device directly by "
                "radio. Only go on if you know them.",
                names=", ".join(f"…{key[-4:]}" for key in sorted(strangers)),
            )
        )


async def _plan_links(
    coordinator: OpusGreenNetCoordinator,
    saved: SavedDevice,
    plan: DevicePlan,
    known: Collection[str] | None = None,
) -> None:
    remove = saved.undo.remove if saved.undo else {}
    before = saved.undo.links if saved.undo else {}
    wanted = (*saved.links.values(), *remove.values(), saved.swap, saved.edit)
    if not any(wanted):
        return
    try:
        read = await _read_links(coordinator, plan.device_id)
    except (HomeAssistantError, OpusApiError) as err:
        text = await async_error_text(coordinator.hass, coordinator, err)
        text = tr("Links cannot be read: {err}", err=text)
        await _note_unread(coordinator, plan, "links", text, err)
        return
    if read is None:
        # Not read yet is not the same as empty: never write over it.
        text = tr("unexpected answer.")
        plan.open["links"] = tr("Links cannot be read: {err}", err=text)
        return
    plan.links = read
    plan.read["linkTables"] = {"linkTables": read}
    current = {side: read.get(side, []) for side in SIDES}
    add = saved.links
    if saved.edit is not None:
        gone, new = edited_links(current["inbound"], saved.edit)
        idle, kept = _receiver_links(current["outbound"], saved.edit, plan.labels)
        remove = {"inbound": gone, "outbound": idle}
        add = {**saved.links, "inbound": new}
        plan.manual |= kept
    tables: dict[str, list[Link]] = {}
    changed = False
    for side, title in zip(SIDES, (tr("Button/sensor"), tr("Receiver")), strict=True):
        if saved.swap is not None:
            # A link names the profile of its sender, which is the replaced device
            # on this side only.
            lost = saved.swap_not if side == "inbound" else frozenset()
            left, changes, manual = swap_links(
                current[side], *saved.swap, plan.labels, side, lost
            )
        else:
            left, changes, manual = remove_links(
                current[side],
                remove.get(side, []),
                before.get(side, []),
                plan.labels,
                side,
            )
        links, added, unclear = merge_links(left, add[side], plan.labels, side)
        changes |= added
        manual |= unclear
        if known is not None and side == "inbound":
            # The gateway can control a device like a button does.
            own = coordinator.eag_id.upper()
            _note_strangers(plan, links[len(left) :], {*known, own})
        if (
            saved.edit is not None
            and changes
            and (reason := _refused(links, saved.edit)) is not None
        ):
            plan.manual[f"{side} refused"] = reason
            links, changes = current[side], {}
        elif saved.edit is not None and changes and not current[side]:
            # Said before writing: this cannot be taken back completely.
            plan.first_link = True
            plan.notes.append(
                tr(
                    "This is the first link of this device. The page cannot take it "
                    "back completely: it writes no empty list, because some devices "
                    "may answer wrongly after that. Only the OPUS ConfigTool can "
                    "remove the last link."
                )
            )
        if current[side] and not links:
            links, changes = current[side], {}
            manual |= _last_links(links, plan.labels, side)
        if (
            side not in read
            and changes
            and not await _is_empty(coordinator, plan, side)
        ):
            # The gateway replaces a list it gets, so unknown links would be lost.
            text = tr("the answer leaves out links the gateway knows.")
            plan.open["links"] = tr("Links cannot be read: {err}", err=text)
            _drop_links(plan)
            return
        # Links chosen on the page only touch the list they are in.
        needed = side in read and saved.edit is None
        if links and (needed or changes):
            # A side the device did not name is only sent if a link is added. An
            # empty one is left out: the gateway keeps a list it does not get.
            tables[side] = links
        if saved.edit is not None and side == "inbound":
            texts = _edit_texts(remove[side], add[side], plan.labels, saved.eep)
            changes = {key: texts.get(key, text) for key, text in changes.items()}
        for found, lines in ((plan.changes, changes), (plan.manual, manual)):
            for key, text in lines.items():
                # "Button/sensor Switch hall" would say the same twice.
                bare = side == "inbound" and not UNNAMED_RE.match(text)
                found[f"{side} {key}"] = text if bare else f"{title} {text}"
        changed = changed or bool(changes)
    if not changed:
        return
    unread: str | None = None
    try:
        only = await _only_listed(coordinator, plan.device_id, read, tables)
        if only:
            # Once more: an answer can be cut off. The same one twice is what the
            # device holds, for example after it was reset.
            again = await _read_links(coordinator, plan.device_id)
            if _without_notes(again) != _without_notes(read):
                unread = tr("the answer leaves out links the gateway knows.")
            else:
                only = await _only_listed(coordinator, plan.device_id, read, tables)
                _note_only_listed(plan, only, tables)
    except (HomeAssistantError, OpusApiError) as err:
        unread = await async_error_text(coordinator.hass, coordinator, err)
    if unread is not None:
        plan.open["links"] = tr("Links cannot be read: {err}", err=unread)
        _drop_links(plan)
        return
    plan.tables = tables


def _edit_texts(
    gone: Iterable[Link], new: Iterable[Link], labels: Labels | None, eep: str | None
) -> dict[str, str]:
    """Return what was chosen on the page in plain words, by the key of the change."""
    blind = (eep or "").upper().startswith("D2-05-")
    return {
        f"remove {link_key(link)}": tr(
            "Removed: {link}", link=plain_link(link, labels, blind=blind)
        )
        for link in gone
    } | {
        link_key(link): tr("New: {link}", link=plain_link(link, labels, blind=blind))
        for link in new
    }


def _drop_links(plan: DevicePlan) -> None:
    """Leave the links of a device alone."""
    plan.tables = None
    plan.changes = plan.without(["links"]).changes
    plan.notes.clear()
    plan.first_link = False


async def async_apply(
    coordinator: OpusGreenNetCoordinator, plan: DevicePlan, say: Say
) -> list[str]:
    """Write one checked plan; return what failed. Nothing is repeated."""
    errors: list[str] = []

    async def write(part: str, title: str, request: Any) -> None:
        plan.sent.add(part)
        try:
            await request
        except (HomeAssistantError, OpusApiError) as err:
            if isinstance(err, ServiceValidationError):
                # Refused here, before anything has left.
                plan.sent.discard(part)
            text = await async_error_text(coordinator.hass, coordinator, err)
            errors.append(f"{title}: {text}")
        else:
            say(f"  {GOOD}{tr('{title} sent', title=title)}")

    device = plan.device_id
    if plan.name is not None:
        rename = coordinator.async_rename_gateway_device(device, plan.name)
        await write("name", "Name", rename)

    async def write_settings() -> None:
        parameters: list[Any] = [
            {"key": key, "value": value} for key, value in plan.parameters.items()
        ]
        await write(
            "settings",
            tr("Settings"),
            coordinator.async_set_device_configuration(
                device, {"configuration": {"parameters": parameters}}
            ),
        )

    links_first = plan.links_first and plan.tables is not None
    settings_failed = False
    if plan.parameters and not links_first:
        before = len(errors)
        await write_settings()
        settings_failed = len(errors) > before
    linked = False
    if (
        settings_failed
        and OWN_ROCKERS & plan.parameters.keys()
        and any(key.startswith("inbound remove ") for key in plan.changes)
    ):
        # The device did not get its own rocker back. Without that and without the
        # link it could not be switched at the wall any more.
        errors.append(
            tr("The links were not sent, because the settings are not written.")
        )
        plan.tables = None
    if plan.tables is not None and await _links_readable(coordinator, plan, errors):
        before = len(errors)
        links = _write_links(coordinator, plan, plan.tables)
        await write("links", tr("Links"), links)
        linked = len(errors) == before
    if plan.parameters and links_first:
        if linked:
            await write_settings()
        else:
            errors.append(
                tr("The settings were not sent, because the links are not written.")
            )
    return errors


async def _links_readable(
    coordinator: OpusGreenNetCoordinator, plan: DevicePlan, errors: list[str]
) -> bool:
    """Read the links once more; if that fails they are not sent."""
    trouble = False
    try:
        read = await _read_links(coordinator, plan.device_id)
        only = (
            await _only_listed(coordinator, plan.device_id, read, plan.tables or {})
            if read is not None
            else {}
        )
    except (HomeAssistantError, OpusApiError) as err:
        text = await async_error_text(coordinator.hass, coordinator, err)
        trouble = not await async_only_device_failed(coordinator, err)
    else:
        if read is not None:
            plan.links_now = read
            if only.keys() - plan.only_listed:
                # Listed since the check, and nobody was told.
                text = tr("Changed in the meantime, so they were not sent.")
                errors.append(f"{tr('Links')}: {text}")
                return False
            return True
        text = tr("unexpected answer.")
    text = tr("Links cannot be read: {err}", err=text)
    if trouble:
        errors.append(text)
    else:
        plan.open["links"] = text
    _drop_links(plan)
    return False


async def _write_links(
    coordinator: OpusGreenNetCoordinator,
    plan: DevicePlan,
    tables: dict[str, list[Link]],
) -> None:
    """Send the links unless the device has got other ones since the check.

    The gateway replaces the lists it gets. A button that was linked while the
    name and the settings were written would then be lost.
    """
    if _without_notes(plan.links_now) != _without_notes(plan.links):
        raise ServiceValidationError(
            tr("Changed in the meantime, so they were not sent.")
        )
    complete: dict[str, Any] = dict(tables)
    await coordinator.async_set_device_link_tables(plan.device_id, complete)


async def async_present_device(
    coordinator: OpusGreenNetCoordinator, raw_id: str
) -> dict[str, Any] | None:
    """Return one device as the gateway lists it now (no radio)."""
    document: dict[str, Any] = dict(
        await coordinator.client.async_get(OpusGatewayClient.device_path(raw_id))
    )
    device = as_object(document.get("device"))
    # Do not let a stale reply redirect a write or confirm the wrong device.
    return device if device_id(device) == raw_id.upper() else None
