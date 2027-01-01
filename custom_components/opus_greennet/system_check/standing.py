"""What stands out in the installation, without every short dropout.

A check is a snapshot: a reception near the limit comes and goes. Something is
only reported once two checks in a row found it, and if it comes back within a
day it counts as the same as before. That is kept over a restart, so nothing is
reported twice.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Final

from homeassistant.util import dt as dt_util

from .accepted import LINKS
from .checks import Status, parse_time

CHECK_EVERY: Final = timedelta(minutes=30)
# A little less than the time between two checks.
SETTLE: Final = timedelta(minutes=25)
SAME_WITHIN: Final = timedelta(hours=24)
# What counts; everything else is fine or not known.
REPORTED: Final = (Status.PROBLEM, Status.ATTENTION)
# A problem that takes the place of a milder finding. That one still counts, so
# nothing looks fine while the problem has only been found once.
INCLUDES: Final = {
    "reception_unusable": "reception_weak",
    "device_fault": "device_notice",
}


@dataclass(slots=True)
class Item:
    """One thing that stands out."""

    name: str
    status: Status
    first: datetime
    last: datetime
    # Since when it is reported; None while only one check has found it.
    since: datetime | None = None
    present: bool = True

    @property
    def shown(self) -> bool:
        """Return whether it is reported right now."""
        return self.present and self.since is not None


def findings(
    devices: Iterable[Mapping[str, Any]], *, ticks_known: bool = True
) -> dict[str, tuple[str, Status]]:
    """Return name and status of what stands out in a result, by a stable key.

    ``devices`` is what ``async_check_gateway`` returns. What the user ticked off
    is left out. If that is not known, everything that can be ticked off is.
    """
    found: dict[str, tuple[str, Status]] = {}
    for device in devices:
        for finding in device["findings"]:
            status = Status(finding["status"])
            if finding["accepted"] or status not in REPORTED:
                continue
            if not ticks_known and finding["acceptable"]:
                continue
            code = finding["code"]
            if (milder := INCLUDES.get(code)) is not None:
                found[f"{device['device_id']}/{milder}"] = (
                    device["name"],
                    Status.ATTENTION,
                )
            if code in LINKS:
                # Another unknown switch is news; one that was deleted and is then
                # forgotten is still the same.
                code = f"link_{finding['values'].get('id_end')}"
            found[f"{device['device_id']}/{code}"] = (device["name"], status)
    return found


class Standing:
    """Everything that stands out now or did so within the last day."""

    def __init__(self) -> None:
        """Start with nothing."""
        self.items: dict[str, Item] = {}

    def update(self, found: Mapping[str, tuple[str, Status]], now: datetime) -> None:
        """Take over the result of a check that was made at ``now``."""
        for key, (name, status) in found.items():
            item = self.items.get(key)
            # Without any check for a day, it is still stored but new again.
            if item is None or (not item.present and now - item.last >= SAME_WITHIN):
                self.items[key] = Item(name, status, now, now)
                continue
            item.name, item.status, item.last, item.present = name, status, now, True
            if item.since is None and now - item.first >= SETTLE:
                item.since = now
        for key, item in list(self.items.items()):
            if key in found:
                continue
            item.present = False
            # Seen only once, or gone for good.
            if item.since is None or now - item.last >= SAME_WITHIN:
                del self.items[key]

    def _shown(self, only: Status | None) -> list[Item]:
        return [
            item
            for item in self.items.values()
            if item.shown and only in (None, item.status)
        ]

    def names(self, only: Status | None = None) -> list[str]:
        """Return the devices that are reported, those with a problem first."""
        shown = sorted(
            self._shown(only),
            key=lambda item: (REPORTED.index(item.status), item.name.casefold()),
        )
        return list(dict.fromkeys(item.name for item in shown))

    @property
    def status(self) -> Status:
        """Return the worst that is reported."""
        shown = {item.status for item in self._shown(None)}
        return next((status for status in REPORTED if status in shown), Status.OK)

    def since(self, only: Status | None = None) -> datetime | None:
        """Return when something was reported that was not there before."""
        return max(
            (item.since for item in self._shown(only) if item.since), default=None
        )

    def each(self, only: Status | None = None) -> list[dict[str, str]]:
        """Return the time of everything that is reported, the newest last."""
        shown = [item for item in self._shown(only) if item.since]
        return [
            {"name": item.name, "since": item.since.isoformat()}
            for item in sorted(shown, key=lambda item: (item.since, item.name))
            if item.since
        ]

    def as_dict(self) -> dict[str, Any]:
        """Return everything for the time after a restart."""
        return {
            key: {
                "name": item.name,
                "status": item.status.value,
                "first": item.first.isoformat(),
                "last": item.last.isoformat(),
                "since": item.since.isoformat() if item.since else None,
                "present": item.present,
            }
            for key, item in self.items.items()
        }

    def restore(self, saved: object) -> None:
        """Take over what was saved; a part that cannot be used is left out."""
        now = dt_util.utcnow()
        for key, item in saved.items() if isinstance(saved, dict) else ():
            if not isinstance(item, dict):
                continue
            first, last = parse_time(item.get("first")), parse_time(item.get("last"))
            name, status = item.get("name"), item.get("status")
            if (
                first is None
                or last is None
                or not isinstance(name, str)
                or status not in REPORTED
            ):
                continue
            since = parse_time(item.get("since"))
            self.items[str(key)] = Item(
                name,
                Status(status),
                # Never later than now, else it would never settle.
                min(first, now),
                min(last, now),
                min(since, now) if since else None,
                item.get("present") is True,
            )
