"""Says how the backups of one gateway are doing, for its sensors.

Only from what is stored in Home Assistant: the gateway is not asked.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from homeassistant.util import dt as dt_util

if TYPE_CHECKING:
    from .manager import BackupManager


class BackupState(StrEnum):
    """How the backups are doing. The first one that applies counts."""

    DAMAGED = "damaged"
    FAILED = "failed"
    INCOMPLETE = "incomplete"
    MISSING = "missing"
    NOT_COPIED = "not_copied"
    OK = "ok"


@dataclass(frozen=True, slots=True)
class BackupHealth:
    """What is known about the backups right now."""

    state: BackupState
    # The latest complete backups, None if there is none.
    gateway: datetime | None
    home_assistant: datetime | None
    # An attempt is running or follows soon, so these cannot be told yet.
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
    lacking = await manager.automatic.async_incomplete()
    intact = [backup for backup in backups if "error" not in backup]
    # The name of a file does not tell that parts of the gateway are missing.
    gateway = _latest([b for b in intact if b["id"] not in lacking], "gateway")
    found: set[BackupState] = set()
    undecided: set[BackupState] = set()

    if any("error" in (_latest(backups, kind) or {}) for kind in ("gateway", "ha")):
        found.add(BackupState.DAMAGED)
    outcome = await manager.automatic.async_outcome(entry_id)
    if outcome is None:
        undecided |= {BackupState.FAILED, BackupState.INCOMPLETE}
    elif outcome != "ok":
        found.add(BackupState(outcome))
    if gateway is None:
        found.add(BackupState.MISSING)
    if (failing := manager.copies.failing) is None:
        undecided.add(BackupState.NOT_COPIED)
    elif failing:
        found.add(BackupState.NOT_COPIED)
    return BackupHealth(
        state=next((state for state in BackupState if state in found), BackupState.OK),
        gateway=_made(gateway),
        home_assistant=_made(_latest(intact, "ha")),
        undecided=frozenset(undecided),
    )
