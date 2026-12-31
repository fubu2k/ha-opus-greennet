"""How strongly a device is received, directly and through a repeater.

Every radio telegram carries the number of repeaters that passed it on. The
signal strength of a repeated telegram is that of the repeater, not of the
device, so both kinds are kept apart. The gateway names no repeater, and its
device list has a signal strength without this number: that value belongs to
neither side here.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from statistics import median
from typing import Final

from .wire import WireMapping, as_object

# Single telegrams of one switch press differ by up to 10 dB, so a rating needs
# several; more than this many or older than this say little about today.
KEPT_READINGS: Final = 20
KEPT_FOR: Final = timedelta(days=7)
# So many telegrams in a row that are all this much stronger or weaker than every
# one before: the gateway or the device stands somewhere else now.
MOVED_AFTER: Final = 5
MOVED_BY: Final = 10
# Weaker or stronger than this is no signal strength (a sent telegram has 0).
DBM_RANGE: Final = range(-150, 0)
# A repeater that passed nothing on for this long while the device was heard
# directly may be switched off.
REPEATER_SILENT_AFTER: Final = timedelta(days=1)
# The lower four bits of the telegram status count the repeaters.
REPEATER_BITS: Final = 0x0F
MOST_REPEATERS: Final = 2


def repeater_level(info: WireMapping) -> int | None:
    """Return how many repeaters passed a telegram on, 0 for a direct one.

    ``status`` is the status byte as hexadecimal text, for example "30" for a
    wall switch heard directly. Anything else is unknown, never direct.
    """
    status = info.get("status")
    if not isinstance(status, str) or not 1 <= len(status) <= 2:
        return None
    try:
        level = int(status, 16) & REPEATER_BITS
    except ValueError:
        return None
    return level if level <= MOST_REPEATERS else None


def heard(telegram_info: object) -> tuple[int | None, int] | None:
    """Return the repeaters and the strength of a received telegram.

    None stands for a telegram without a signal strength. The number of
    repeaters is None where the gateway does not tell it.
    """
    if (info := as_object(telegram_info)) is None:
        return None
    dbm = info.get("dbm")
    if isinstance(dbm, bool) or not isinstance(dbm, int) or dbm not in DBM_RANGE:
        return None
    return repeater_level(info), dbm


@dataclass(frozen=True, slots=True)
class Reading:
    """The signal strength of one telegram."""

    dbm: int
    at: datetime


@dataclass(slots=True)
class PathReadings:
    """The latest telegrams that came one way."""

    readings: deque[Reading] = field(
        default_factory=lambda: deque(maxlen=KEPT_READINGS)
    )

    @property
    def last(self) -> Reading | None:
        """Return the newest telegram."""
        return self.readings[-1] if self.readings else None

    def forget_former_place(self) -> None:
        """Drop what was heard before the reception changed for good."""
        values = [reading.dbm for reading in self.readings]
        before, now = values[:-MOVED_AFTER], values[-MOVED_AFTER:]
        if before and (
            min(now) - max(before) >= MOVED_BY or min(before) - max(now) >= MOVED_BY
        ):
            for _ in before:
                self.readings.popleft()

    @property
    def median(self) -> int | None:
        """Return the typical signal strength."""
        if not self.readings:
            return None
        return round(median(reading.dbm for reading in self.readings))


@dataclass(slots=True)
class Reception:
    """What the telegrams since the start of Home Assistant tell."""

    direct: PathReadings = field(default_factory=PathReadings)
    repeated: PathReadings = field(default_factory=PathReadings)
    # Way of the last telegram: "direct" or "repeater"; None if it is unknown.
    last_path: str | None = None

    @property
    def repeater_active(self) -> bool:
        """Return whether a repeater still passes telegrams of the device on."""
        direct, repeated = self.direct.last, self.repeated.last
        return repeated is not None and (
            direct is None or direct.at - repeated.at <= REPEATER_SILENT_AFTER
        )

    def add(self, telegram_info: object, at: datetime) -> None:
        """Take the signal strength of a received telegram."""
        if (reading := heard(telegram_info)) is None:
            # The last one came now, and which way is not known.
            self.last_path = None
            return
        level, dbm = reading
        if level is None:
            self.last_path = None
            return
        self.last_path = "repeater" if level else "direct"
        side = self.repeated if level else self.direct
        side.readings.append(Reading(dbm, at))
        side.forget_former_place()
        for readings in (self.direct.readings, self.repeated.readings):
            while readings and at - readings[0].at > KEPT_FOR:
                readings.popleft()
