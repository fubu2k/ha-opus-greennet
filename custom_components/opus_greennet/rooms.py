"""Suggest the gateway's rooms as areas of Home Assistant.

The gateway stores a free text location per device (REST API 5.4). The options
dialog offers it as the area of the device. ``suggested_area`` of the device
information is not used on purpose: Home Assistant would create and assign the
areas on its own as soon as a device is added.

Nothing here talks to the gateway, and nothing changes before
``async_apply_changes`` gets the devices the user selected.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Collection, Iterable, Iterator, Mapping
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Final

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.normalized_name_base_registry import normalize_name

from .const import DOMAIN
from .coordinator import OpusGreenNetCoordinator
from .protocol import clean_text

# Two words count as the same with a typo from this ratio on ("Wohnzimer" and
# "Wohnzimmer"), but not "Esszimmer" and "Lesezimmer" (0.84).
_TYPO_RATIO: Final = 0.85
# A shorter beginning ("Ba") says nothing about a longer name.
_MIN_PREFIX_LENGTH: Final = 3
# Comparing letter by letter takes its time: no longer words, and no names at all
# in a home with more rooms at one gateway than this.
_MAX_TYPO_LENGTH: Final = 40
MAX_COMPARED_ROOMS: Final = 150
# Floors, by abbreviation and written out: two rooms on different floors are not
# the same room, however similar the words look.
_FLOORS: Final = {
    "eg": "eg",
    "erdgeschoss": "eg",
    "og": "og",
    "obergeschoss": "og",
    "dg": "dg",
    "dachgeschoss": "dg",
    # Both name the basement.
    "ug": "ug",
    "untergeschoss": "ug",
    "kg": "ug",
    "kellergeschoss": "ug",
}
# One device in an area may be there by mistake.
_MIN_PRESELECT_DEVICES: Final = 2
_UMLAUTS: Final = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue"})
_MARKDOWN: Final = re.compile(r"([!-/:-@\[-`{-~])")

# Symbols instead of words: the form texts are translated in the frontend, the
# rows are not. The step description explains them.
_NONE: Final = "–"  # noqa: RUF001 - the dash is meant
_MATCHES: Final = "✓"


@dataclass(frozen=True, slots=True)
class RoomDevice:
    """One device with its room on the gateway and its area today."""

    registry_id: str
    name: str
    # Empty when the gateway stores none.
    room: str
    area_id: str | None


@dataclass(frozen=True, slots=True)
class RoomTarget:
    """The area suggested for a room; without an ID it would be created."""

    area_id: str | None
    name: str

    @property
    def label(self) -> str:
        """Return the name, marked with a plus when the area is new."""
        return self.name if self.area_id else f"+ {self.name}"


@dataclass(frozen=True, slots=True)
class RoomQuestion:
    """A room without an area of its name, but with areas that may be meant."""

    key: str
    room: str
    candidates: tuple[RoomTarget, ...]
    # The area with more than half of the devices of the room, if there is one.
    preselected: int | None
    # Where the devices are today: "Kitchen: 3, Hall: 1".
    areas_today: str


@dataclass(frozen=True, slots=True)
class RoomChange:
    """The suggested new area of one device."""

    device: RoomDevice
    target: RoomTarget


@dataclass(frozen=True, slots=True)
class RoomPlan:
    """What the dialog shows: the next question, or rows and changes."""

    question: RoomQuestion | None
    # Markdown table rows: device, gateway room, area today, suggestion.
    rows: str = ""
    changes: tuple[RoomChange, ...] = ()


@dataclass(frozen=True, slots=True)
class RoomResult:
    """How many devices and areas were changed."""

    assigned: int
    created: int
    skipped: int


def _words(name: str) -> tuple[list[str], list[str]]:
    """Split a name into its long words and its markers (numbers, floors).

    Both in the order of the name, with repetitions: "1. OG Zimmer 1" has two
    numbers.
    """
    # Compose first, so that a decomposed umlaut is written out as well.
    text = unicodedata.normalize("NFC", name.casefold()).translate(_UMLAUTS)
    text = "".join(
        char
        for char in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(char)
    )
    words = re.findall(r"[^\W\d_]+|\d+", text)
    names: list[str] = []
    markers: list[str] = []
    for word in words:
        if word.isdigit():
            # "Zimmer 01" is "Zimmer 1".
            markers.append(word.lstrip("0") or "0")
        elif word in _FLOORS:
            markers.append(_FLOORS[word])
        else:
            names.append(word)
    return names, markers


def similar_names(left: str, right: str) -> bool:
    """Return whether two names may mean the same room.

    True for "Wohnzimmer" and "Wohnzimmer EG", "Kueche" and "Küche" or a typo;
    false when both name a different floor or number ("Flur EG", "Flur OG").
    """
    left_words, left_list = _words(left)
    right_words, right_list = _words(right)
    left_markers, right_markers = Counter(left_list), Counter(right_list)
    if not (left_markers <= right_markers or right_markers <= left_markers):
        return False
    if not left_words or not right_words:
        # Only markers, such as "EG" and "Erdgeschoss".
        return not left_words and not right_words and bool(left_markers & right_markers)
    shorter, longer = sorted(("".join(left_words), "".join(right_words)), key=len)
    if len(shorter) >= _MIN_PREFIX_LENGTH and longer.startswith(shorter):
        return True
    if set(left_words) <= set(right_words) or set(right_words) <= set(left_words):
        return True
    return len(left_words) == len(right_words) and all(
        one == other
        or (
            max(len(one), len(other)) <= _MAX_TYPO_LENGTH
            and SequenceMatcher(None, one, other).ratio() >= _TYPO_RATIO
        )
        for one, other in zip(left_words, right_words, strict=True)
    )


def _differs_by_marker_only(left: str, right: str) -> bool:
    """Return whether two similar names have the same words ("Bad", "Bad EG").

    With numbers in both names, the numbers and floors must be the same in the
    same order: the "1" of "Zimmer 1" may be the floor in "1. OG Zimmer".
    """
    left_words, left_markers = _words(left)
    right_words, right_markers = _words(right)
    if sorted(left_words) != sorted(right_words) or not similar_names(left, right):
        return False
    return left_markers == right_markers or not (
        any(map(str.isdigit, left_markers)) and any(map(str.isdigit, right_markers))
    )


def _names_contradict(left: str, right: str) -> bool:
    """Return whether two names speak against being the same room.

    True for another floor or number ("Bad OG", "Badezimmer EG"), and for names
    that share a word without being similar ("Kinderzimmer Max", "Kinderzimmer
    Mia"). False for unrelated names such as "HWR" and "Hauswirtschaftsraum".
    """
    left_words, left_list = _words(left)
    right_words, right_list = _words(right)
    left_markers, right_markers = Counter(left_list), Counter(right_list)
    if not (left_markers <= right_markers or right_markers <= left_markers):
        return True
    return bool(set(left_words) & set(right_words)) and not similar_names(left, right)


@callback
def async_room_devices(
    hass: HomeAssistant, entry: ConfigEntry, coordinator: OpusGreenNetCoordinator
) -> list[RoomDevice]:
    """Return the registered devices of a gateway, sorted by room and name."""
    registry = dr.async_get(hass)
    devices: list[RoomDevice] = []
    for device in coordinator.devices.values():
        registered = registry.async_get_device_by_identifier(
            (DOMAIN, f"{coordinator.eag_id}_{device.device_id}"), entry.entry_id
        )
        if registered is None or coordinator.device_deleted_on_gateway(
            device.device_id
        ):
            continue
        devices.append(
            RoomDevice(
                registry_id=registered.id,
                name=clean_text(registered.name_by_user or registered.name or "")
                or device.device_id,
                room=device.location or "",
                area_id=registered.area_id,
            )
        )
    # Devices without a room come last.
    devices.sort(key=lambda d: (not d.room, d.room.casefold(), d.name.casefold()))
    return devices


def _exact_area(key: str, areas: Collection[ar.AreaEntry]) -> ar.AreaEntry | None:
    """Return the area with this name, or the only one with this alias."""
    for area in areas:
        if area.normalized_name == key:
            return area
    by_alias = [
        area for area in areas if key in {normalize_name(a) for a in area.aliases}
    ]
    return by_alias[0] if len(by_alias) == 1 else None


def _candidates(
    room: str,
    areas: Collection[ar.AreaEntry],
    planned: Iterable[RoomTarget | None],
    today: Counter[str | None],
    *,
    by_name: bool,
) -> tuple[RoomTarget, ...]:
    """Return the areas that may be meant by a room.

    First the ones its devices are in (``today``), the fullest first, then, with
    ``by_name``, the existing and the planned areas whose name resembles the room.
    """
    found = sorted(
        (RoomTarget(area.id, area.name) for area in areas if today[area.id]),
        key=lambda target: -today[target.area_id],
    )
    if not by_name:
        return tuple(found)
    found += [
        RoomTarget(area.id, area.name)
        for area in areas
        if any(similar_names(room, name) for name in (area.name, *area.aliases))
    ]
    found += [
        target
        for target in planned
        if target is not None
        and target.area_id is None
        and similar_names(room, target.name)
    ]
    return tuple(dict.fromkeys(found))


def _other_names(
    targets: Iterable[RoomTarget], areas: Collection[ar.AreaEntry]
) -> Iterator[str]:
    """Yield the names and aliases of some candidates."""
    aliases = {area.id: area.aliases for area in areas}
    for target in targets:
        yield target.name
        yield from aliases.get(target.area_id or "", ())


def _question(
    key: str,
    room: str,
    candidates: tuple[RoomTarget, ...],
    today: Counter[str | None],
    areas: Collection[ar.AreaEntry],
) -> RoomQuestion:
    """Return the question which of the candidates a room is."""
    counts = [
        today[candidate.area_id] if candidate.area_id else 0 for candidate in candidates
    ]
    # The fullest area comes first. It is only preselected when several devices
    # and more than half of the room's are there, when its name does not speak
    # against it, and when no other area or planned area resembles the room.
    first, *others = candidates
    clear = (
        counts[0] >= _MIN_PRESELECT_DEVICES
        and counts[0] * 2 > today.total()
        and not _names_contradict(room, first.name)
        and not any(similar_names(room, name) for name in _other_names(others, areas))
    )
    places = [
        f"{escape_markdown(candidate.name)}: {count}"
        for candidate, count in zip(candidates, counts, strict=True)
        if count
    ]
    if today[None]:
        places.append(f"{_NONE}: {today[None]}")
    return RoomQuestion(key, room, candidates, 0 if clear else None, ", ".join(places))


@callback
def async_plan_rooms(
    hass: HomeAssistant,
    devices: Collection[RoomDevice],
    answers: Mapping[str, RoomTarget | None],
) -> RoomPlan:
    """Return the next open question, or the suggestions for all devices.

    ``answers`` holds the area the user chose for a room, by the room's
    normalized name; None leaves the room out.
    """
    registry = ar.async_get(hass)
    areas = sorted(registry.async_list_areas(), key=lambda area: area.name.casefold())
    rooms: dict[str, list[RoomDevice]] = {}
    for device in devices:
        if device.room:
            rooms.setdefault(normalize_name(device.room), []).append(device)

    targets: dict[str, RoomTarget | None] = {}
    # Rooms whose devices all sit in an area with the same name except for a floor
    # or number. Any other similar area may be the wrong one, so it is asked about.
    settled: set[str] = set()
    for key, members in rooms.items():
        room = members[0].room
        if key in answers:
            targets[key] = answers[key]
        elif area := _exact_area(key, areas):
            targets[key] = RoomTarget(area.id, area.name)
        elif not (
            candidates := _candidates(
                room,
                areas,
                targets.values(),
                today := Counter(member.area_id for member in members),
                by_name=len(rooms) <= MAX_COMPARED_ROOMS,
            )
        ):
            targets[key] = RoomTarget(None, room)
        elif set(today) <= {
            candidate.area_id
            for candidate in candidates
            if candidate.area_id and _differs_by_marker_only(room, candidate.name)
        }:
            targets[key] = None
            settled.add(key)
        else:
            return RoomPlan(_question(key, room, candidates, today, areas))

    rows: list[str] = []
    changes: list[RoomChange] = []
    for device in devices:
        key = normalize_name(device.room)
        target = targets.get(key)
        if key in settled or (target and target.area_id == device.area_id):
            # An area to be created has no ID, a device without area neither.
            matches = device.area_id is not None
        else:
            matches = False
        if matches:
            suggestion = _MATCHES
        elif target is None:
            suggestion = _NONE
        else:
            suggestion = target.label
            changes.append(RoomChange(device, target))
        cells = (
            device.name,
            device.room or _NONE,
            area_name(hass, device.area_id) or _NONE,
            suggestion,
        )
        rows.append(f"| {' | '.join(map(escape_markdown, cells))} |")
    return RoomPlan(None, "\n".join(rows), tuple(changes))


def escape_markdown(text: str) -> str:
    """Return a text that Markdown shows as it is, also inside a table."""
    return _MARKDOWN.sub(r"\\\1", text)


@callback
def area_name(hass: HomeAssistant, area_id: str | None) -> str:
    """Return the name of an area, empty without one."""
    area = ar.async_get(hass).async_get_area(area_id) if area_id else None
    return area.name if area else ""


@callback
def async_apply_changes(
    hass: HomeAssistant, changes: Iterable[RoomChange]
) -> RoomResult:
    """Assign the selected devices and create the areas they need.

    A device whose area is no longer the one that was shown is left alone, and
    so is one whose suggested area was deleted in the meantime.
    """
    area_registry = ar.async_get(hass)
    device_registry = dr.async_get(hass)
    assigned = created = skipped = 0
    for change in changes:
        registered = device_registry.async_get(change.device.registry_id)
        if registered is None or registered.area_id != change.device.area_id:
            skipped += 1
            continue
        if change.target.area_id:
            area = area_registry.async_get_area(change.target.area_id)
        else:
            area = area_registry.async_get_area_by_name(change.target.name)
            if area is None:
                area = area_registry.async_create(change.target.name)
                created += 1
        if area is None:
            skipped += 1
            continue
        device_registry.async_update_device(registered.id, area_id=area.id)
        assigned += 1
    return RoomResult(assigned, created, skipped)
