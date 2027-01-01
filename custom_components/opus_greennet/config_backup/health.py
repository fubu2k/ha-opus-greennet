"""Says how the backups of one gateway are doing, for its sensors.

Only from what is stored in Home Assistant: the gateway is not asked.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from homeassistant.util import dt as dt_util

from .store import is_ahead

if TYPE_CHECKING:
    from .manager import BackupManager


class BackupState(StrEnum):
    """How the backups are doing. The first one that applies is shown."""

    DAMAGED = "damaged"
    FAILED = "failed"
    INCOMPLETE = "incomplete"
    MISSING = "missing"
    NOT_COPIED = "not_copied"
    OK = "ok"


@dataclass(frozen=True, slots=True)
class BackupHealth:
    """What is known about the backups right now."""

    # Everything that is not all right.
    found: frozenset[BackupState]
    # The latest complete backups, None if there is none.
    gateway: datetime | None
    home_assistant: datetime | None
    # An attempt is running or follows soon, so these are as they were before.
    undecided: frozenset[BackupState]


def _latest(backups: list[dict[str, Any]], kind: str) -> dict[str, Any] | None:
    """Return the latest complete backup of a kind that was made here.

    Not one from right before writing: the page made it for the way back.
    """
    own = (
        backup
        for backup in backups
        if backup["kind"] == kind
        and not (backup["uploaded"] or backup["partial"] or backup["safety"])
    )
    return max(own, key=lambda backup: str(backup["stored_at"]), default=None)


def _made(backup: Mapping[str, Any] | None) -> datetime | None:
    if backup is None:
        return None
    return datetime.fromisoformat(backup["stored_at"]).replace(
        tzinfo=dt_util.get_default_time_zone()
    )


async def async_backup_health(manager: BackupManager, entry_id: str) -> BackupHealth:
    """Return how the backups of this gateway are doing."""
    made_here = await manager.automatic.async_made_here()
    backups = [
        backup
        for backup in await manager.async_executor(manager.store.describe_all)
        # A file does not tell its gateway. Only of automatic ones it is known.
        if made_here.get(backup["id"], (entry_id, False))[0] == entry_id
    ]
    # One from a time when the clock was wrong would always be the latest one.
    now = dt_util.now().replace(tzinfo=None)
    backups = [
        backup
        for backup in backups
        if not is_ahead(datetime.fromisoformat(backup["stored_at"]), now)
    ]
    lacking = await manager.automatic.async_incomplete()
    uploads = await manager.automatic.async_uploads()
    backups = [backup for backup in backups if backup["id"] not in uploads]
    intact = [backup for backup in backups if "error" not in backup]
    # The name of a file does not tell that parts of the gateway are missing.
    gateway = _latest([b for b in intact if b["id"] not in lacking], "gateway")
    found: set[BackupState] = set()
    undecided: set[BackupState] = set()

    if any("error" in (_latest(backups, kind) or {}) for kind in ("gateway", "ha")):
        found.add(BackupState.DAMAGED)
    if (outcome := await manager.automatic.async_outcome(entry_id)) is None:
        undecided.add(BackupState.FAILED)
    elif outcome == "failed":
        found.add(BackupState.FAILED)
    if (_latest(intact, "gateway") or {}).get("id") in lacking:
        found.add(BackupState.INCOMPLETE)
    elif gateway is None:
        found.add(BackupState.MISSING)
    if (failing := manager.copies.failing) is None:
        undecided.add(BackupState.NOT_COPIED)
    elif failing:
        found.add(BackupState.NOT_COPIED)
    return BackupHealth(
        found=frozenset(found),
        gateway=_made(gateway),
        home_assistant=_made(_latest(intact, "ha")),
        undecided=frozenset(undecided),
    )


async def async_backup_troubles(
    manager: BackupManager, entry_ids: Iterable[str]
) -> list[BackupState]:
    """Return what is wrong with the backups of these gateways, for the page.

    The same as the sensors tell. Without any backup the page says that itself.
    """
    found: set[BackupState] = set()
    for entry_id in entry_ids:
        found |= (await async_backup_health(manager, entry_id)).found
    return [
        state
        for state in BackupState
        if state in found and state is not BackupState.MISSING
    ]
