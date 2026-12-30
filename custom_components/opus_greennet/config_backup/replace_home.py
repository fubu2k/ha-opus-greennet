"""Let a replacement take over the entities of the old device in Home Assistant.

The registry entries of the old device stay and get the ID of the new one. So
entity IDs, names, areas, labels, history, helpers and device automations go on
as before; no automation has to be changed. The entries Home Assistant has made
for the replacement in the meantime are removed.

The gateway's entry is unloaded for that and loaded again. An undo is the same
the other way round. Each entry that was taken over notes in its options which
device it came from, so an undo finds it and gives it its former ID back.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any

from homeassistant.components.automation import (
    automations_with_device,
    automations_with_entity,
)
from homeassistant.components.script import scripts_with_device, scripts_with_entity
from homeassistant.config_entries import ConfigEntry, OperationNotAllowed
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers import label_registry as lr
from homeassistant.helpers.storage import Store

from ..const import CONF_EAG_ID, DOMAIN
from ..coordinator import ISSUE_DEVICE_DELETED
from ..device_notes import CONF_DEVICE_NOTES, device_notes, valid_notes
from ..entity import OUTPUT_DOMAINS
from ..floor_plan.store import async_rename_device
from .gateway_engine import as_object
from .texts import tr

type _Kept = dict[str, Any]


def replaced_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, _Kept]]:
    """Return what the replacements of a gateway had before, for an undo."""
    return Store(hass, 1, f"{DOMAIN}.replaced.{entry_id}")


@dataclass(frozen=True)
class HomePlan:
    """Which entities go from one device to the other, by device ID."""

    old: str
    new: str
    # Entity IDs that go on with the new device, and those of it that go.
    kept: list[str] = field(default_factory=list)
    dropped: list[str] = field(default_factory=list)
    manual: list[str] = field(default_factory=list)
    # Why nothing is taken over.
    blocked: list[str] = field(default_factory=list)
    # The entities have been taken over before.
    done: bool = False
    undo: bool = False
    # The new device is a newer model with other settings.
    successor: bool = False

    @property
    def ready(self) -> bool:
        """Whether there is something to take over."""
        return bool(self.kept) and not self.blocked

    def as_dict(self) -> dict[str, Any]:
        """Return what the page shows."""
        return {
            "kept": self.kept if self.ready else [],
            "dropped": self.dropped if self.ready else [],
            "manual": self.manual if self.ready else [],
            "blocked": self.blocked,
            "done": self.done,
        }


def _suffix(unique_id: str | None, prefix: str) -> str | None:
    """Return what follows the ID of the device, None for another device."""
    rest = (unique_id or "")[len(prefix) :]
    if not (unique_id or "").casefold().startswith(prefix.casefold()):
        return None
    return rest if not rest or rest.startswith("_") else None


# In the options of an entity, under the domain: the device it was taken over from
# and the end its unique ID had there.
MARK = "replaced"
# The end of the unique ID of a single output, and of the first of several.
_FIRST_OUTPUT = {"": "_ch0", "_ch0": ""}

type _Entries = dict[tuple[str, str], er.RegistryEntry]


def _entries(hass: HomeAssistant, entry: ConfigEntry, device_id: str) -> _Entries:
    """Return the entities of a device by domain and end of their unique ID."""
    prefix = f"{entry.data[CONF_EAG_ID]}_{device_id}"
    return {
        (item.domain, suffix): item
        for item in er.async_entries_for_config_entry(
            er.async_get(hass), entry.entry_id
        )
        if item.platform == DOMAIN
        and (suffix := _suffix(item.unique_id, prefix)) is not None
    }


def _device(
    hass: HomeAssistant, entry: ConfigEntry, device_id: str
) -> tuple[dr.DeviceEntry, tuple[str, str]] | None:
    """Return a device of a gateway with the identifier that names it."""
    wanted = f"{entry.data[CONF_EAG_ID]}_{device_id}".casefold()
    for device in dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id):
        for identifier in device.identifiers:
            if identifier[0] == DOMAIN and identifier[1].casefold() == wanted:
                return device, (identifier[0], identifier[1])
    return None


def _mark(item: er.RegistryEntry) -> tuple[str, str, bool] | None:
    """Return where an entity was before: device, end of its ID there, and how.

    The last part tells an entity that an undo gave back from one that was taken
    over. Both can go the way back, but only the second one is a replacement.
    """
    options: Mapping[str, Any] = item.options.get(DOMAIN) or {}
    mark = options.get(MARK)
    if not isinstance(mark, Mapping):
        return None
    device, suffix = mark.get("device"), mark.get("suffix")
    if not isinstance(device, str) or not isinstance(suffix, str):
        return None
    return device, suffix, mark.get("back") is True


def _moved(
    hass: HomeAssistant, entry: ConfigEntry, now: str, before: str, *, back: bool
) -> _Entries:
    """Return the entities ``now`` has from ``before``.

    They are named by domain and the end of the unique ID they had there. With
    ``back`` those count as well that an undo gave back to ``now``.
    """
    return {
        (item.domain, mark[1]): item
        for item in _entries(hass, entry, now).values()
        if (mark := _mark(item))
        and mark[0].casefold() == before.casefold()
        and (back or not mark[2])
    }


def _fitted(theirs: _Entries, own: _Entries) -> _Entries:
    """Name a switch or light of an earlier release as the replacement names it.

    A single output had no channel in its unique ID once, the first of several
    had. Taken over as it is, such an entry would be removed as obsolete when
    the gateway is loaded again.
    """
    fitted = {}
    for key, item in theirs.items():
        other = (key[0], _FIRST_OUTPUT.get(key[1], key[1]))
        if (
            key[0] in OUTPUT_DOMAINS
            and key not in own
            and other in own
            and other not in theirs
        ):
            key = other
        fitted[key] = item
    return fitted


def _theirs(
    hass: HomeAssistant, entry: ConfigEntry, old: str, new: str, undo: bool
) -> _Entries:
    """Return the entities that go from ``old`` to ``new``."""
    if undo:
        return _moved(hass, entry, old, new, back=True)
    return _fitted(_entries(hass, entry, old), _entries(hass, entry, new))


def _stays(hass: HomeAssistant, entry: ConfigEntry, plan: HomePlan) -> _Entries:
    """Return the entities the replacement has for itself: an undo removes them."""
    theirs = _theirs(hass, entry, plan.old, plan.new, plan.undo)
    kept = {item.entity_id for item in theirs.values()}
    return {
        key: item
        for key, item in _entries(hass, entry, plan.old).items()
        if item.entity_id not in kept
    }


def _texts(value: Any) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, Mapping):
        for part in value.values():
            yield from _texts(part)
    elif isinstance(value, (list, tuple, set, frozenset)):
        for part in value:
            yield from _texts(part)


def _helpers_with(hass: HomeAssistant, dropped: list[er.RegistryEntry]) -> list[str]:
    """Name the helpers that are built on one of these entities.

    One like "Switch as X" is deleted together with its switch.
    """
    names = [re.escape(n) for item in dropped for n in (item.entity_id, item.id)]
    if not names:
        return []
    pattern = re.compile(rf"(?<![\w.])(?:{'|'.join(names)})(?!\w)")
    return sorted(
        entry.title
        for entry in hass.config_entries.async_entries()
        if entry.domain != DOMAIN
        and any(pattern.search(text) for text in _texts([entry.data, entry.options]))
    )


@callback
def async_plan(
    hass: HomeAssistant,
    entry: ConfigEntry,
    old: str,
    new: str,
    *,
    undo: bool = False,
    successor: bool = False,
) -> HomePlan:
    """Say what ``new`` would take over from ``old``; changes nothing.

    A ``successor`` has other settings, so some entities have no use any more. They
    are moved as well: an undo then finds them again. An undo only goes back from a
    device that has taken over before.
    """
    source = _device(hass, entry, old)
    if undo and not _moved(hass, entry, old, new, back=True):
        return HomePlan(old, new, undo=True)
    if not undo and _moved(hass, entry, new, old, back=False):
        # The old device is still at the gateway and has got new entities: taking
        # those over as well would delete the right ones.
        return HomePlan(old, new, done=True)
    if source is None:
        text = tr(
            "The old device is not in Home Assistant, so there are no entity IDs to "
            "take over."
        )
        return HomePlan(old, new, blocked=[text], undo=undo)
    # As the gateway spells it, for an undo.
    old = source[1][1].rpartition("_")[2]
    theirs, own = _theirs(hass, entry, old, new, undo), _entries(hass, entry, new)
    dropped = [item for key, item in own.items() if key in theirs]
    # After an undo the replacement is a device of its own again and gets new
    # entities; those it has only for itself cannot stay with the old device.
    dropped += _stays(hass, entry, HomePlan(old, new, undo=undo)).values()
    plan = HomePlan(
        old,
        new,
        kept=sorted(item.entity_id for item in theirs.values()),
        dropped=sorted(item.entity_id for item in dropped),
        undo=undo,
        successor=successor,
    )
    outputs = any(key[0] in OUTPUT_DOMAINS for key in own)
    plan.blocked.extend(
        tr(
            "{entity_id} comes from an earlier version and has no counterpart at "
            "the replacement. Delete it in Home Assistant, then check again.",
            entity_id=item.entity_id,
        )
        for key, item in theirs.items()
        if outputs and not undo and key[0] in OUTPUT_DOMAINS and key not in own
    )
    plan.blocked.extend(
        tr(
            "The helper “{name}” is built on an entity of the replacement that would "
            "go. Change or delete it first, then check again.",
            name=name,
        )
        for name in _helpers_with(hass, dropped)
    )
    users = {
        user
        for entity_id in plan.dropped
        for find in (automations_with_entity, scripts_with_entity)
        for user in find(hass, entity_id)
    }
    if target := _device(hass, entry, new):
        for find in (automations_with_device, scripts_with_device):
            users.update(find(hass, target[0].id))
    plan.manual.extend(
        tr(
            "{name} already uses the replacement under its present ID. Please adjust "
            "it afterwards.",
            name=name,
        )
        for name in sorted(users)
    )
    if not undo and {old.upper(), new.upper()} <= device_notes(entry).keys():
        plan.manual.append(
            tr(
                "The replacement has a note of its own. That of the old device takes "
                "its place; an undo brings it back."
            )
        )
    unused = sorted(item.entity_id for key, item in theirs.items() if key not in own)
    # Without any entities yet, nothing is known about what fits.
    if successor and unused and own:
        plan.manual.append(
            tr(
                "The successor model has no counterpart for these entities so far: "
                "{entities}. If they stay unavailable and you do not want to go "
                "back, delete them in Home Assistant.",
                entities=", ".join(unused),
            )
        )
    return plan


def _renamed(value: Any, old: str, new: str) -> Any:
    """Put the ID ``new`` wherever ``old`` names a device in options.

    That is a key or a text of its own, or one with a channel behind it.
    """
    token = re.compile(rf"{re.escape(old)}(?![0-9A-Za-z])", re.IGNORECASE)

    def text(part: str) -> str:
        return new + part[len(old) :] if token.match(part) else part

    if isinstance(value, str):
        return text(value)
    if isinstance(value, Mapping):
        # What was set for the old device wins over the same for the new one.
        moved = {
            text(key): _renamed(part, old, new)
            for key, part in value.items()
            if text(key) != key
        }
        rest = {k: _renamed(v, old, new) for k, v in value.items() if text(k) == k}
        return rest | moved
    if isinstance(value, (list, tuple)):
        items = [_renamed(part, old, new) for part in value]
        return [item for i, item in enumerate(items) if item not in items[:i]]
    return value


def _parts(options: Mapping[str, Any], device_id: str) -> dict[str, Any]:
    """Return what the options of a gateway say about one device."""
    token = re.compile(rf"{re.escape(device_id)}(?![0-9A-Za-z])", re.IGNORECASE)
    found: dict[str, Any] = {}
    for name, value in options.items():
        part: Any = None
        if isinstance(value, Mapping):
            part = {key: v for key, v in value.items() if token.match(key)}
        elif isinstance(value, (list, tuple)):
            part = [v for v in value if isinstance(v, str) and token.match(v)]
        if part:
            found[name] = part
    return found


def _own_again(
    options: dict[str, Any], kept: _Kept, old: str, new: str
) -> dict[str, Any]:
    """Give ``old``, a former replacement, the options back that were its own.

    ``options`` are already those of ``new``. What came along from the replacement
    and is still the same goes; what somebody changed since stays.
    """
    mine, theirs = as_object(kept.get("options")), as_object(kept.get("theirs"))
    for name, part in mine.items():
        moved, had, now = _renamed(part, old, new), theirs.get(name), options.get(name)
        if isinstance(part, dict) and isinstance(now, Mapping | None):
            left = {
                key: value
                for key, value in (now or {}).items()
                if key in (had or ()) or key not in moved or moved[key] != value
            }
            options[name] = left | part
        elif isinstance(part, list) and isinstance(now, list | tuple | None):
            left_items = [v for v in now or () if v in (had or ()) or v not in moved]
            options[name] = [*left_items, *part]
    return options


def _note_moves(notes: Mapping[str, str], old: str, earlier: _Kept) -> bool:
    """Tell whether the note of ``old`` goes along.

    A replacement that had the only note keeps it: it was not taken over.
    """
    key = old.upper()
    own = valid_notes({key: earlier.get("note")})
    return key in notes and not (own and earlier.get("note_moved") is False)


async def _async_keep_own(
    hass: HomeAssistant, entry: ConfigEntry, plan: HomePlan
) -> _Kept:
    """Note what the device that takes over has; return what the other one had."""
    store = replaced_store(hass, entry.entry_id)
    try:
        loaded = await store.async_load()
    except HomeAssistantError:
        loaded = None
    known = loaded if isinstance(loaded, dict) else {}
    earlier: _Kept = {}
    if plan.undo:
        # A former version noted some of it at the entities.
        theirs = _theirs(hass, entry, plan.old, plan.new, plan.undo)
        earlier = {**_place_before(theirs), **as_object(known.get(plan.old.upper()))}
    notes = device_notes(entry)
    options = {k: v for k, v in entry.options.items() if k != CONF_DEVICE_NOTES}
    known[plan.new.upper()] = {
        "options": _parts(options, plan.new),
        "theirs": _parts(options, plan.old),
        # Not at the entities: everybody could read it there.
        "note": notes.get(plan.new.upper()),
        "note_moved": _note_moves(notes, plan.old, earlier),
    }
    await store.async_save(known)
    return earlier


def _place_before(theirs: _Entries) -> Mapping[str, Any]:
    """Return what a former replacement had, noted when it took over."""
    place: Mapping[str, Any] = {}
    for item in theirs.values():
        options: Mapping[str, Any] = item.options.get(DOMAIN) or {}
        mark = options.get(MARK)
        if isinstance(mark, Mapping) and isinstance(mark.get("place"), Mapping):
            place = mark["place"]
    return place


@callback
def _place_again(
    hass: HomeAssistant, entry: ConfigEntry, device_id: str, theirs: _Entries
) -> None:
    """Give a former replacement its area, name and labels back.

    ``theirs`` are the entities it had taken over, as they were before the undo.
    """
    place = _place_before(theirs)
    area, name, labels = (place.get(key) for key in ("area", "name", "labels"))
    if not isinstance(area, str) or ar.async_get(hass).async_get_area(area) is None:
        area = None
    if not isinstance(name, str):
        name = None
    known = lr.async_get(hass)
    kept = (
        {i for i in labels if known.async_get_label(str(i))}
        if isinstance(labels, list)
        else set()
    )
    if not (area or name or kept):
        return
    devices = dr.async_get(hass)
    # The integration finds it by its identifier once the gateway is loaded.
    device = devices.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, f"{entry.data[CONF_EAG_ID]}_{device_id}")},
    )
    devices.async_update_device(device.id, area_id=area, name_by_user=name, labels=kept)


@callback
def _check(hass: HomeAssistant, entry: ConfigEntry, plan: HomePlan) -> None:
    """Raise ValueError if an ID the entities are to get belongs to another one."""
    entities = er.async_get(hass)
    theirs = _theirs(hass, entry, plan.old, plan.new, plan.undo)
    own = _entries(hass, entry, plan.new)
    for key, item in theirs.items():
        unique_id = f"{entry.data[CONF_EAG_ID]}_{plan.new}{key[1]}"
        taken = entities.async_get_entity_id(key[0], DOMAIN, unique_id)
        if taken not in (
            None,
            item.entity_id,
            own[key].entity_id if key in own else None,
        ):
            raise ValueError(
                tr(
                    "{entity_id} already has the ID that {other} would get. "
                    "Nothing was changed.",
                    entity_id=taken,
                    other=item.entity_id,
                )
            )


@callback
def _move(hass: HomeAssistant, entry: ConfigEntry, plan: HomePlan, kept: _Kept) -> None:
    """Give the entries of the old device to the new one, all in one go."""
    entities, devices = er.async_get(hass), dr.async_get(hass)
    source = _device(hass, entry, plan.old)
    if source is None:
        return
    device, identifier = source
    eag_id = entry.data[CONF_EAG_ID]
    theirs = _theirs(hass, entry, plan.old, plan.new, plan.undo)
    own = _entries(hass, entry, plan.new)
    for item in _stays(hass, entry, plan).values():
        # Only the replacement has it. Home Assistant remembers it and brings it
        # back with the replacement.
        entities.async_remove(item.entity_id)
    for key, item in own.items():
        if key in theirs:
            entities.async_remove(item.entity_id)
        else:
            # Only the replacement has it: it stays, at the device that stays.
            entities.async_update_entity(item.entity_id, device_id=device.id)
    # Area, name and labels the user gave the device that goes. Home Assistant
    # forgets them as soon as its identifier belongs to the other one.
    place: dict[str, Any] = {}
    if target := _device(hass, entry, plan.new):
        place = {
            "area": target[0].area_id,
            "name": target[0].name_by_user,
            "labels": sorted(target[0].labels),
        }
        devices.async_remove_device(target[0].id)
    notes = device_notes(entry)
    old_id, new_id = plan.old.upper(), plan.new.upper()
    # Only one can stay; an undo gives the other one back.
    if _note_moves(notes, plan.old, kept):
        notes[new_id] = notes.pop(old_id)
    if kept.get("note_moved"):
        # Also if the one that took its place was deleted since.
        notes |= valid_notes({old_id: kept.get("note")})
    devices.async_update_device(
        device.id,
        new_identifiers=(device.identifiers - {identifier})
        | {(DOMAIN, f"{eag_id}_{plan.new}")},
    )
    for (_, suffix), item in theirs.items():
        before = _suffix(item.unique_id, f"{eag_id}_{plan.old}") or ""
        entities.async_update_entity(
            item.entity_id, new_unique_id=f"{eag_id}_{plan.new}{suffix}"
        )
        # An undo finds the entity by this note. One that an undo gives back is no
        # replacement; undone once more, it is one again.
        was = _mark(item)
        back = plan.undo and not (was and was[2])
        mark = {"device": plan.old, "suffix": before, "back": back, "place": place}
        entities.async_update_entity_options(item.entity_id, DOMAIN, {MARK: mark})
    if plan.undo:
        _place_again(hass, entry, plan.old, theirs)
    options = _renamed(
        {k: v for k, v in entry.options.items() if k != CONF_DEVICE_NOTES},
        plan.old,
        plan.new,
    )
    options = _own_again(options, kept, plan.old, plan.new)
    if notes:
        # Only the device has changed, not what somebody wrote about it.
        options[CONF_DEVICE_NOTES] = notes
    if options != dict(entry.options):
        hass.config_entries.async_update_entry(entry, options=options)
    # The notice that the old device is missing has no device any more.
    ir.async_delete_issue(hass, DOMAIN, f"{ISSUE_DEVICE_DELETED}_{eag_id}_{plan.old}")


async def async_take_over(
    hass: HomeAssistant, entry: ConfigEntry, plan: HomePlan
) -> tuple[bool, str | None]:
    """Carry out a plan; return whether anything was changed and what went wrong."""
    failed = tr("The gateway could not be unloaded in Home Assistant.")
    kept = await _async_keep_own(hass, entry, plan)
    try:
        if not await hass.config_entries.async_unload(entry.entry_id):
            return False, failed
    except OperationNotAllowed:
        return False, failed
    done = False
    error = None
    try:
        # Without a pause after unloading, so nothing can load it in between.
        _check(hass, entry, plan)
        # From here on an undo is needed, also if it stops halfway.
        done = True
        _move(hass, entry, plan, kept)
        # The place on the floor plan goes along, also back with an undo.
        await async_rename_device(hass, entry.entry_id, plan.old, plan.new)
    except (HomeAssistantError, ValueError) as err:
        error = str(err)
    finally:
        # Whatever happened, the gateway must not stay unloaded.
        try:
            loaded = await hass.config_entries.async_setup(entry.entry_id)
        except OperationNotAllowed:
            # Something else loads it already.
            loaded = True
    if not loaded:
        error = error or tr(
            "The gateway could not be loaded again right away. Home Assistant keeps "
            "trying; if it stays like this, reload the integration."
        )
    return done, error
