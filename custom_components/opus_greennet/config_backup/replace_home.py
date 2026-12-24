"""Let a replacement take over the entities of the old device in Home Assistant.

The registry entries of the old device stay and get the ID of the new one. So
entity IDs, names, areas, labels, history, helpers and device automations go on
as before; no automation has to be changed. The entries Home Assistant has made
for the replacement in the meantime are removed.

The gateway's entry is unloaded for that and loaded again. An undo is the same
the other way round.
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
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir

from ..const import CONF_EAG_ID, DOMAIN
from ..coordinator import ISSUE_DEVICE_DELETED
from .texts import tr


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


def _moved(hass: HomeAssistant, entry: ConfigEntry, now: str, before: str) -> _Entries:
    """Return the entities of ``now`` that ``before`` had until they were moved."""
    prefix = f"{entry.data[CONF_EAG_ID]}_{before}"
    return {
        key: item
        for key, item in _entries(hass, entry, now).items()
        if _suffix(item.previous_unique_id, prefix) is not None
    }


def _theirs(
    hass: HomeAssistant, entry: ConfigEntry, old: str, new: str, undo: bool
) -> _Entries:
    """Return the entities that go from ``old`` to ``new``."""
    return _moved(hass, entry, old, new) if undo else _entries(hass, entry, old)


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
    hass: HomeAssistant, entry: ConfigEntry, old: str, new: str, *, undo: bool = False
) -> HomePlan:
    """Say what ``new`` would take over from ``old``; changes nothing.

    An undo only goes back from a device that has taken over before.
    """
    source = _device(hass, entry, old)
    if undo and not _moved(hass, entry, old, new):
        return HomePlan(old, new, undo=True)
    if not undo and _moved(hass, entry, new, old):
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
    plan = HomePlan(
        old,
        new,
        kept=sorted(item.entity_id for item in theirs.values()),
        dropped=sorted(item.entity_id for item in dropped),
        undo=undo,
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


@callback
def _move(hass: HomeAssistant, entry: ConfigEntry, plan: HomePlan) -> None:
    """Give the entries of the old device to the new one, all in one go."""
    entities, devices = er.async_get(hass), dr.async_get(hass)
    source = _device(hass, entry, plan.old)
    if source is None:
        return
    device, identifier = source
    theirs = _theirs(hass, entry, plan.old, plan.new, plan.undo)
    own = _entries(hass, entry, plan.new)
    for key, item in _entries(hass, entry, plan.old).items():
        if key not in theirs:
            # Only the replacement has it. Home Assistant remembers it and brings it
            # back with the replacement.
            entities.async_remove(item.entity_id)
    for key, item in own.items():
        if key in theirs:
            entities.async_remove(item.entity_id)
        else:
            # Only the replacement has it: it stays, at the device that stays.
            entities.async_update_entity(item.entity_id, device_id=device.id)
    if target := _device(hass, entry, plan.new):
        devices.async_remove_device(target[0].id)
    eag_id = entry.data[CONF_EAG_ID]
    devices.async_update_device(
        device.id,
        new_identifiers=(device.identifiers - {identifier})
        | {(DOMAIN, f"{eag_id}_{plan.new}")},
    )
    for (_, suffix), item in theirs.items():
        entities.async_update_entity(
            item.entity_id, new_unique_id=f"{eag_id}_{plan.new}{suffix}"
        )
    options = _renamed(dict(entry.options), plan.old, plan.new)
    if options != dict(entry.options):
        hass.config_entries.async_update_entry(entry, options=options)
    # The notice that the old device is missing has no device any more.
    ir.async_delete_issue(hass, DOMAIN, f"{ISSUE_DEVICE_DELETED}_{eag_id}_{plan.old}")


async def async_take_over(
    hass: HomeAssistant, entry: ConfigEntry, plan: HomePlan
) -> tuple[bool, str | None]:
    """Carry out a plan; return whether it is done and what went wrong."""
    failed = tr("The gateway could not be unloaded in Home Assistant.")
    try:
        if not await hass.config_entries.async_unload(entry.entry_id):
            return False, failed
    except OperationNotAllowed:
        return False, failed
    done = False
    error = None
    try:
        # Without a pause after unloading, so nothing can load it in between.
        _move(hass, entry, plan)
        done = True
    except (HomeAssistantError, ValueError) as err:
        error = str(err)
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
