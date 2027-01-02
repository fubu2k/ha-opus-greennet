"""Put a new device in the place of a broken one.

Name, settings and links of the old device come from a gateway backup and are
written to the new one like to a device that was learned in again. Links of other
actuators that still lead to the old device are changed to the new one. The old
device's ID and keys are never transferred.

This module only checks. ``manager.async_gateway_restore`` writes, after it has
saved the state before, and lets the new device take over the entities in Home
Assistant (``replace_home.py``).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import replace
from time import monotonic
from typing import Any

from homeassistant.core import callback

from ..const import SUCCESSOR_EEP, SUCCESSOR_PRODUCT_IDS
from ..protocol import room_text
from . import gateway_engine, gateway_restore, undo
from .errors import JobError, sendable
from .gateway_engine import (
    Places,
    as_object,
    as_objects,
    as_text,
    device_id,
    first_eep,
    is_actuator,
    place_text,
    source_eurid,
)
from .gateway_restore import DevicePlan
from .manager import (
    BackupManager,
    Replacement,
    Say,
    _masked,
    _say_home,
    _say_plan,
)
from .saved_device import (
    READ_ONLY_PARAMETERS,
    SIDES,
    SavedDevice,
    async_places,
    async_present_devices,
    describe_link,
    device_labels,
    links_of,
    name_text,
    parameter_name,
    restore_label,
    saved_devices,
    setting_text,
    unknown_receivers,
)
from .store import BackupFileError, Seal, parse_gateway_backup, sealer
from .texts import LANGUAGE, tr

type Device = Mapping[str, Any]


def same_type(one: Device, other: Device) -> bool:
    """Tell whether two devices are of the same type.

    All profiles have to be the same, and the product as far as both name it. A
    newer model that may follow an old one is told by ``is_successor``.
    """
    profiles = [
        sorted(str(eep.get("eep")).upper() for eep in as_objects(device.get("eeps")))
        for device in (one, other)
    ]
    if not profiles[0] or profiles[0] != profiles[1]:
        return False
    for key in ("productId", "physicalDevice"):
        products = [as_text(device.get(key)) for device in (one, other)]
        if all(products):
            return products[0] == products[1]
    return True


def is_successor(old: Device, new: Device) -> bool:
    """Tell whether a device is a newer product that can follow an old one."""
    before, after = (as_text(d.get("productId")) or "" for d in (old, new))
    follow = SUCCESSOR_PRODUCT_IDS.get(before.upper())
    return (
        follow is not None
        and after.upper() in follow
        and SUCCESSOR_EEP in _profiles(old) & _profiles(new)
    )


def _profiles(device: Device) -> frozenset[str]:
    return frozenset(
        str(eep.get("eep")).upper() for eep in as_objects(device.get("eeps"))
    )


def _firmware(device: Device) -> str | None:
    return name_text(device.get("softwareRevision"))


def _label(device: Device, places: Places) -> str:
    """Name a device of the gateway with its room and ID."""
    key = str(device_id(device))
    here, area = places.get(key, (None, None))
    name = name_text(device.get("friendlyId")) or here
    label = place_text(name, room_text(device.get("location")) or area)
    return f"{label}, {key}" if label and name != key else key


def _linked(tables: Any) -> set[str]:
    """Return the devices that link tables lead to, by upper-case ID."""
    return {
        str(link.get("deviceId")).upper()
        for side in SIDES
        for link in as_objects(as_object(tables).get(side))
    }


def linked_actuators(
    old: str,
    new: str,
    saved: Mapping[str, SavedDevice],
    present: Mapping[str, Device],
) -> list[str]:
    """Return the present actuators that may still lead to the old device.

    Either the gateway or the backup says so, or the old device was linked to them.
    The check then reads each one by radio.
    """
    partners = _linked(saved[old].links)
    return [
        key
        for key, device in present.items()
        if key not in (old, new)
        and is_actuator(dict(device))
        and (
            key in partners
            or old in _linked(device.get("linkTables"))
            or (key in saved and old in _linked(saved[key].links))
        )
    ]


async def _async_load(
    manager: BackupManager, backup_id: str, password: str, old: str
) -> tuple[dict[str, Any], dict[str, SavedDevice], dict[str, Any]]:
    """Return a backup, its devices and the old one as the gateway listed it."""

    def load() -> tuple[dict[str, Any], dict[str, SavedDevice]]:
        backup = parse_gateway_backup(manager.store.read(backup_id), password)
        return backup, saved_devices(backup)

    backup, saved = await manager.async_executor(load)
    if undo.is_undo(backup):
        raise BackupFileError(
            tr("This backup holds only the devices that were written to.")
        )
    raw = next((d for d in as_objects(backup["devices"]) if device_id(d) == old), None)
    if raw is None:
        raise JobError(tr("A selected device is not in the backup."))
    if not saved[old].actuator:
        raise JobError(tr("Only actuators can be replaced here."))
    return backup, saved, raw


async def async_candidates(
    manager: BackupManager, entry_id: str, backup_id: str, password: str, old: str
) -> list[dict[str, Any]]:
    """Return the devices that can replace one of a backup; no radio."""
    old = old.upper()
    coordinator = manager._coordinator(entry_id)
    backup, saved, raw = await _async_load(manager, backup_id, password, old)
    present = await manager._async_gateway_call(
        coordinator, async_present_devices(coordinator)
    )
    places = async_places(manager.hass, entry_id)
    mask = manager._mask(coordinator, source_eurid(backup))
    found = [
        {
            "id": key,
            "name": _label(device, places),
            # In use when the backup was made, so hardly the new one.
            "known": key in saved,
            "successor": not same_type(raw, device),
        }
        for key, device in present.items()
        if key != old
        and is_actuator(device)
        and (same_type(raw, device) or is_successor(raw, device))
    ]
    found.sort(
        key=lambda item: (
            item["known"],
            item["successor"],
            str(item["name"]).casefold(),
        )
    )
    # Not a job, whose result is made sendable anyway.
    return sendable(_masked(found, mask))


def _notes(
    raw: Device, device: Device, new_known: bool, old_present: bool, successor: bool
) -> list[str]:
    """Return what to look at before anything is written."""
    notes = []
    before, now = _firmware(raw), _firmware(device)
    if successor:
        notes.append(
            tr(
                "The replacement is the successor model. Name and links are "
                "transferred, settings are not: it has other ones. Before you switch "
                "it on, check that its dimming principle and load limits suit your "
                "lamps, and set it up with the help of the values listed below."
            )
        )
    elif before != now and (before or now):
        notes.append(
            tr(
                "The devices have different firmware (old: {old}, new: {new}). "
                "Settings can have another meaning. Look at the values closely.",
                old=before or tr("unknown"),
                new=now or tr("unknown"),
            )
        )
    if new_known and successor:
        notes.append(
            tr(
                "The replacement was already there when the backup was made. Its "
                "name is overwritten, its links stay."
            )
        )
    elif new_known:
        notes.append(
            tr(
                "The replacement was already there when the backup was made. Its "
                "name and settings are overwritten, its links stay."
            )
        )
    if old_present:
        notes.append(
            tr(
                "The old device is still at the gateway. Delete it there once "
                "everything works, else it gets new entities in Home Assistant."
            )
        )
    return notes


def _repeater_note(plan: DevicePlan, saved: SavedDevice, device: Device) -> None:
    """Leave the repeater mode to the user; a new device has it off."""
    now = as_text(device.get("repeaterState"))
    if saved.repeater and saved.repeater != (now or "off"):
        plan.manual["repeater"] = tr(
            "Set the repeater mode by hand: {value}.", value=saved.repeater
        )


def _settings_notes(plan: DevicePlan, saved: SavedDevice) -> None:
    """Name the settings of the old device, for setting up its successor."""
    for key, value in saved.parameters.items():
        if key.partition("#")[0] in READ_ONLY_PARAMETERS:
            continue
        plan.manual[f"old {key}"] = tr(
            "The old device had {name} = {value}. Set what fits at the replacement.",
            name=parameter_name(key),
            value=setting_text(key, value, saved.units),
        )


def _name_note(
    name: str | None, old: str, new: str, present: Mapping[str, Device], places: Places
) -> str | None:
    """Say why the name cannot be given yet: the gateway allows each only once."""
    holder = next(
        (
            key
            for key, device in present.items()
            if key != new and name and name_text(device.get("friendlyId")) == name
        ),
        None,
    )
    if holder is None:
        return None
    if holder == old:
        return tr(
            "The name “{name}” still belongs to the old device, and the gateway "
            "allows each name only once. Delete the old device at the gateway, then "
            "choose the same two actuators here again: the name is written then.",
            name=name,
        )
    return tr(
        "The name “{name}” belongs to {device}, and the gateway allows each name only "
        "once. Rename that device, then choose the same two actuators here again.",
        name=name,
        device=_label(present[holder], places),
    )


def _note_lost(
    plan: DevicePlan,
    saved: SavedDevice | None,
    old: str,
    new: str,
    not_with: frozenset[str],
) -> None:
    """Name links to the old device that another one had in the backup only.

    Somebody may have removed them on purpose, so they are not added unasked.
    """
    if saved is None or plan.links is None:
        return
    for side in SIDES:
        there = {
            identity[1:]
            for link in plan.links.get(side, [])
            if (identity := gateway_restore._link_identity(link)) is not None
            and identity[0].upper() in (old, new.upper())
        }
        for link in saved.links[side]:
            identity = gateway_restore._link_identity(link)
            if (
                identity is None
                or not _leads_to(link, old)
                or str(link.get("eep")).upper() in not_with
                or identity[1:] in there
            ):
                continue
            plan.manual[f"lost {side} {gateway_restore.link_key(link)}"] = tr(
                "{describe_link} was in the backup and is gone. Please link the "
                "replacement by hand if you still need it.",
                describe_link=describe_link(link, plan.labels, side),
            )


def _leads_to(link: Mapping[str, Any], device: str) -> bool:
    return str(link.get("deviceId")).upper() == device


def _swapped(links: Iterable[dict[str, Any]], old: str, new: str) -> list[Any]:
    """Change links of a device to itself, for example to its own rocker."""
    return [
        {**link, "deviceId": new} if link["deviceId"].upper() == old else link
        for link in links
    ]


@callback
def async_replace_check(
    manager: BackupManager,
    entry_id: str,
    backup_id: str,
    password: str,
    old: str,
    new: str,
    *,
    entities: bool = True,
) -> str:
    """Show what replacing a device would change; writes nothing."""
    coordinator = manager._coordinator(entry_id)
    old, new = old.upper(), new.upper()
    if old == new:
        raise JobError(tr("Choose another device as the replacement."))

    async def work(say: Say) -> dict[str, Any]:
        manager._async_hold()
        own = await manager._async_key() is None
        backup, saved, raw = await _async_load(manager, backup_id, password, old)
        seal: Seal | None = (
            await manager.async_executor(sealer, password) if own else None
        )
        source = source_eurid(backup)
        mask = manager._mask(coordinator, source)
        present = await manager._async_gateway_call(
            coordinator, async_present_devices(coordinator)
        )
        if (device := present.get(new)) is None:
            raise JobError(
                tr("The replacement is not at the gateway. Learn it in first.")
            )
        successor = not same_type(raw, device)
        if (successor and not is_successor(raw, device)) or not is_actuator(device):
            raise JobError(
                tr("The replacement is of another type. Nothing can be transferred.")
            )
        places = async_places(manager.hass, manager._entry_of(source) or entry_id)
        named = coordinator.switch_names or {}
        known = {*present, *places, *named}
        labels = (
            undo.marked_labels(
                undo.known_labels(backup, device_labels(saved, places), present), known
            )
            | named
        )
        # The name and room the gateway has for the new device, not those of a backup.
        labels[new] = place_text(
            name_text(device.get("friendlyId")), room_text(device.get("location"))
        ) or labels.get(new, "")
        tables = [
            *(links_of(d) for d in present.values()),
            *(item.links for item in saved.values()),
        ]
        mask = manager._mask(coordinator, source, *unknown_receivers(tables, labels))
        old_label = f"{restore_label(saved[old], places)}, {old}"
        new_label = _label(device, places)

        raw_new = str(device["deviceId"])
        wanted = saved[old].links
        # Profiles the successor does not have, such as that of the own rocker.
        lost = _profiles(raw) - _profiles(device) if successor else frozenset()
        # A wall switch with such a profile is another device: it goes on working.
        kept = {
            side: [
                link
                for link in wanted[side]
                if str(link.get("eep")).upper() not in lost
                or (side == "inbound" and not _leads_to(link, old))
            ]
            for side in SIDES
        }
        first = replace(
            saved[old],
            device_id=new,
            links={
                # A link to the replacement itself would make it its own partner.
                side: _swapped(
                    (link for link in kept[side] if not _leads_to(link, new)),
                    old,
                    raw_new,
                )
                for side in SIDES
            },
        )
        if successor:
            first = replace(first, eep=first_eep(device), parameters={})
        name_note = _name_note(saved[old].name, old, new, present, places)
        if name_note:
            first = replace(first, name=None)
        others = linked_actuators(old, new, saved, present)
        total = len(others) + 1
        say(f"[1/{total}] {mask(new_label)}")
        plan = await gateway_restore.async_plan(
            coordinator,
            first,
            device,
            label=mask(new_label),
            labels=labels,
            known={*known, old},
        )
        if name_note:
            plan.manual = {"name": name_note, **plan.manual}
        _repeater_note(plan, saved[old], device)
        if successor:
            _settings_notes(plan, saved[old])
        if any(len(kept[side]) < len(wanted[side]) for side in SIDES):
            plan.manual["own"] = tr(
                "The rocker at the old device was linked itself. The one at the "
                "replacement uses another profile. Please link it by hand."
            )
        if any(_leads_to(link, new) for side in SIDES for link in wanted[side]):
            plan.manual["partner"] = tr(
                "The old device was linked with the replacement itself. That link "
                "is not transferred."
            )
        if old in _linked(plan.links):
            plan.manual["old"] = tr(
                "The replacement is still linked with the old device. Remove that "
                "link by hand."
            )
        _say_plan(lambda line: say(mask(line)), plan)
        planned = [(first, plan)]
        home = None
        if not plan.errors:
            for number, key in enumerate(others, start=2):
                label = mask(_label(present[key], places))
                say(f"[{number}/{total}] {label}")
                other = _only_links(present[key], key, (old, raw_new), lost)
                plan = await gateway_restore.async_plan(
                    coordinator, other, present[key], label=label, labels=labels
                )
                _note_lost(plan, saved.get(key), old, new, lost)
                _say_plan(lambda line: say(mask(line)), plan)
                if plan.changes or plan.manual or plan.open or plan.errors:
                    planned.append((_with_links(other, plan), plan))
            if entities:
                home = manager._home_plan(entry_id, old, raw_new, successor=successor)
                _say_home(lambda line: say(mask(line)), home)
        shown = {
            "old": old_label,
            "new": new_label,
            "notes": _notes(raw, device, new in saved, old in present, successor),
        }
        replacement = Replacement(home, shown)
        assert manager.job is not None
        manager._async_hold(
            manager.job["id"],
            entry_id,
            monotonic(),
            planned,
            [],
            LANGUAGE.get(),
            backup_id,
            None,
            mask,
            seal,
            replacement,
            None,
        )
        return _masked(
            {
                "entry_id": entry_id,
                "devices": [plan.as_dict() for _, plan in planned],
                "missing": [],
                "firmware": gateway_engine.firmware(backup),
                "undo": False,
                "replace": shown,
                "home": home.as_dict() if home else None,
            },
            mask,
        )

    return manager._start("gateway_check", work, backup_id)


def _only_links(
    device: Device, key: str, swap: tuple[str, str], swap_not: frozenset[str]
) -> SavedDevice:
    """Return another actuator with nothing to write but the links to the old one."""
    return SavedDevice(
        device_id=key,
        name=None,
        location=None,
        eep=gateway_engine.first_eep(device),
        actuator=True,
        parameters={},
        links={side: [] for side in SIDES},
        swap=swap,
        swap_not=swap_not,
    )


def _with_links(other: SavedDevice, plan: DevicePlan) -> SavedDevice:
    """Expect the new links from now on: after writing they have to be there."""
    before = plan.links or {}
    return replace(
        other,
        links={
            side: undo.only_in((plan.tables or {}).get(side, []), before.get(side, []))
            for side in SIDES
        },
    )
