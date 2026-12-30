"""What changed between two stored backups of the same kind.

Everything comes from the two files: nothing is asked of the gateway or of Home
Assistant, and nothing is written. ``gateway_history.py`` and ``ha_history.py``
compare, this module opens the files and prepares the answer for the page.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.util import dt as dt_util

from ..const import CONF_EAG_ID, DOMAIN
from ..coordinator import mask_gateway_identifiers
from . import gateway_engine, ha_engine, undo, undo_home
from .errors import JobError, sendable
from .gateway_engine import source_eurid
from .gateway_history import (
    Change,
    DeviceChange,
    DeviceState,
    compare_states,
    comparison_notes,
    created_at,
    device_states,
    doubt_text,
    unknown_texts,
)
from .ha_history import compare_ha_backups
from .manager import BackupManager, _load_blueprint, _masked
from .saved_device import async_places, device_labels, saved_devices
from .store import STAMP, BackupFileError, parse_gateway_backup, parse_ha_backup
from .texts import tr

# A placeholder such as "0" for the serial number is also in dates and IDs.
MIN_SERIAL = 6

type Places = Mapping[str, tuple[str | None, str | None]]


@dataclass(frozen=True)
class Choice:
    """One of the two backups, with its password if it is encrypted."""

    backup_id: str
    password: str | None = None

    @property
    def kind(self) -> str:
        """Return whether it is a backup of Home Assistant or of a gateway."""
        return self.backup_id.partition("-")[0]


def _when(backup_id: str) -> str:
    """Return the date in the name of a backup, to tell the two apart."""
    try:
        made = datetime.strptime("-".join(backup_id.split("-")[1:3]), STAMP)
    except ValueError:
        return backup_id
    return f"{made:%Y-%m-%d %H:%M}"


def _opened(
    manager: BackupManager,
    choice: Choice,
    parse: Callable[[bytes, Choice], dict[str, Any]],
) -> dict[str, Any]:
    """Read one file; an error names the backup it is about."""
    try:
        return parse(manager.store.read(choice.backup_id), choice)
    except BackupFileError as err:
        raise JobError(
            tr("Backup of {when}: {err}", when=_when(choice.backup_id), err=err)
        ) from err


def _in_order(
    choices: tuple[Choice, Choice],
    backups: list[dict[str, Any]],
    times: Iterable[datetime | None],
) -> tuple[tuple[Choice, dict[str, Any]], tuple[Choice, dict[str, Any]]]:
    """Return the older backup first, whichever was chosen first."""
    first, second = zip(choices, backups, strict=True)
    one, other = times
    return (second, first) if one and other and one > other else (first, second)


def _device(state: DeviceState, places: Places) -> dict[str, str | None]:
    """Name a device with its room, as on the gateway, else as in Home Assistant."""
    name, area = places.get(state.device_id, (None, None))
    return {
        "id": state.device_id,
        "name": state.name or name or state.device_id,
        "room": state.location or area,
    }


def _shown(change: Change) -> dict[str, str | None]:
    return {
        "name": change.name,
        "status": change.status,
        "old": change.old,
        "new": change.new,
        "reason": doubt_text(change) if change.doubt else None,
    }


def _gateway_result(
    found: list[DeviceChange], places: Places
) -> dict[str, list[dict[str, Any]]]:
    """Sort the differences into certain ones, doubtful ones and unknown parts."""
    result: dict[str, list[dict[str, Any]]] = {
        "items": [],
        "doubtful": [],
        "unknown": [],
    }
    for entry in found:
        device = _device(entry.state, places)
        certain = [_shown(c) for c in entry.changes if c.doubt is None]
        doubtful = [_shown(c) for c in entry.changes if c.doubt is not None]
        if certain or entry.status != "changed":
            result["items"].append(
                {**device, "status": entry.status, "changes": certain}
            )
        if doubtful:
            result["doubtful"].append(
                {**device, "status": "changed", "changes": doubtful}
            )
        if entry.unknown:
            result["unknown"].append({**device, "texts": unknown_texts(entry.unknown)})
    for items in result.values():
        items.sort(key=lambda i: (i["name"].casefold(), i["id"]))
    return result


def _identifiers(backup: Mapping[str, Any]) -> list[Any]:
    """Return what must not be shown of the gateway a backup came from."""
    info = gateway_engine.as_object(
        gateway_engine.as_object(backup.get("system_info")).get("systemInfo")
    )
    serial = gateway_engine.as_text(info.get("serialNumber")) or ""
    return [source_eurid(backup), serial if len(serial) >= MIN_SERIAL else None]


async def _async_gateway(
    manager: BackupManager, choices: tuple[Choice, Choice]
) -> dict[str, Any]:
    if not all(choice.password for choice in choices):
        raise JobError(tr("Enter the password of both backups."))
    entries = manager.hass.config_entries.async_entries(DOMAIN)
    hidden = [entry.data.get(CONF_EAG_ID) for entry in entries]
    all_places = {
        str(entry.data.get(CONF_EAG_ID)).upper(): async_places(
            manager.hass, entry.entry_id
        )
        for entry in entries
    }
    any_place = async_places(manager.hass, None)

    def compare() -> dict[str, Any]:
        def parse(data: bytes, choice: Choice) -> dict[str, Any]:
            backup = parse_gateway_backup(data, choice.password or "")
            if undo.is_undo(backup):
                # Everything else would pass for removed.
                raise BackupFileError(
                    tr("This backup holds only the devices that were written to.")
                )
            return backup

        backups = [_opened(manager, choice, parse) for choice in choices]
        (older, old), (newer, new) = _in_order(
            choices, backups, map(created_at, backups)
        )
        places = all_places.get(source_eurid(new) or "", any_place)
        labels = device_labels(saved_devices(old), {}) | device_labels(
            saved_devices(new), places
        )
        states = device_states(old), device_states(new)
        found = compare_states(*states, created_at(old), labels)
        result = {
            "kind": "gateway",
            "older": older.backup_id,
            "newer": newer.backup_id,
            "firmware": [gateway_engine.firmware(b) for b in (old, new)],
            "notes": list(comparison_notes(old, new)),
            "compared": len(states[0].keys() & states[1].keys()),
            **_gateway_result(found, places),
        }
        ids = [*hidden, *_identifiers(old), *_identifiers(new)]
        return _masked(result, lambda text: mask_gateway_identifiers(text, *ids))

    return await manager.async_executor(compare)


async def _async_home_assistant(
    manager: BackupManager, choices: tuple[Choice, Choice]
) -> dict[str, Any]:
    entries = manager.hass.config_entries.async_entries(DOMAIN)
    hidden = {str(entry.data.get(CONF_EAG_ID) or "") for entry in entries}

    def created(backup: Mapping[str, Any]) -> datetime | None:
        try:
            time = dt_util.parse_datetime(str(backup.get("created_at")))
        except ValueError:
            return None
        return time if time and time.tzinfo else None

    def compare() -> dict[str, Any]:
        def parse(data: bytes, _: Choice) -> dict[str, Any]:
            backup = parse_ha_backup(data)
            if undo_home.KEY in backup:
                raise BackupFileError(tr("This backup holds only what was changed."))
            return backup

        backups = [_opened(manager, choice, parse) for choice in choices]
        (older, old), (newer, new) = _in_order(choices, backups, map(created, backups))
        ids = hidden | ha_engine.gateway_ids(old) | ha_engine.gateway_ids(new)

        def mask(text: str) -> str:
            return mask_gateway_identifiers(text, *ids)

        items, notes = compare_ha_backups(old, new, _load_blueprint, mask)
        result = {
            "kind": "ha",
            "older": older.backup_id,
            "newer": newer.backup_id,
            "notes": notes,
            "groups": [{"title": title, "items": i} for title, i in items.items()],
        }
        return _masked(result, mask)

    return await manager.async_executor(compare)


async def async_history(
    manager: BackupManager, choices: tuple[Choice, Choice]
) -> dict[str, Any]:
    """Compare two stored backups; reads only the two files."""
    first, second = choices
    if first.backup_id == second.backup_id:
        raise JobError(tr("Select two different backups."))
    if first.kind != second.kind:
        raise JobError(tr("Select two backups of the same kind."))
    compare = _async_gateway if first.kind == "gateway" else _async_home_assistant
    try:
        return sendable(await compare(manager, choices))
    except (
        AttributeError,
        LookupError,
        RecursionError,
        TypeError,
        ValueError,
    ) as err:
        # Of the right format, but not written by this page.
        raise JobError(tr("One of the backups is damaged.")) from err
