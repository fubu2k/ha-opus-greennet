"""How strongly each device was received on each of the last days.

Every telegram that arrives anyway is counted by its signal strength, apart for
those heard directly and those a repeater passed on. Nothing is asked for it: no
request to the gateway and no radio telegram. The counts are kept in Home
Assistant and survive a restart. Days without a telegram are simply missing.
"""

from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, Final

from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError

from .const import DOMAIN
from .radio_path import DBM_RANGE, heard
from .stores import Store

_LOGGER = logging.getLogger(__name__)

STORE_KEY: Final = f"{DOMAIN}.reception_days"
STORE_VERSION: Final = 1
# Telegrams arrive all the time; the whole file is written at most this often, as
# many homes run on an SD card. A crash can lose as much.
SAVE_DELAY: Final = 6 * 60 * 60
# A deleted device must not come back with the file after a crash.
FORGET_DELAY: Final = 60
KEPT_DAYS: Final = 30

type StoredDays = dict[str, dict[str, dict[str, dict[str, int]]]]


@dataclass(slots=True)
class Day:
    """How many telegrams arrived with which signal strength on one day."""

    direct: Counter[int] = field(default_factory=Counter)
    repeater: Counter[int] = field(default_factory=Counter)


def median(strengths: Mapping[int, int]) -> int | None:
    """Return the typical signal strength of counted telegrams."""
    total = sum(strengths.values())
    if not total:
        return None
    # The two in the middle; for an odd number they are the same one.
    places = ((total - 1) // 2, total // 2)
    middle = []
    passed = 0
    for dbm in sorted(strengths):
        before, passed = passed, passed + strengths[dbm]
        middle += [dbm for place in places if before <= place < passed]
    return round(sum(middle) / 2)


def together(counters: Iterable[Counter[int]]) -> Counter[int]:
    """Return the telegrams of several days as one."""
    result: Counter[int] = Counter()
    for counter in counters:
        result.update(counter)
    return result


def reception_store(hass: HomeAssistant, entry_id: str) -> Store[StoredDays]:
    """Return where the days of a gateway's devices are saved.

    The file is not named after the gateway's ID: that is its factory password
    and Home Assistant logs the name of a file it cannot write.
    """
    return Store(hass, STORE_VERSION, f"{STORE_KEY}.{entry_id}")


async def async_forget_saved(
    hass: HomeAssistant, entry_id: str, device_id: str
) -> None:
    """Drop the saved days of a device while its gateway is not loaded."""
    store = reception_store(hass, entry_id)
    try:
        saved = await store.async_load()
        if isinstance(saved, dict) and saved.pop(device_id, None) is not None:
            await store.async_save(saved)
    except (HomeAssistantError, OSError, NotImplementedError) as err:
        # The device goes anyway; its days are too old after a month.
        _LOGGER.warning(
            "The reception of a removed device could not be deleted: %s",
            type(err).__name__,
        )


class ReceptionDays:
    """The last days of all devices of one gateway."""

    def __init__(self) -> None:
        """Start empty; without a store nothing is saved."""
        self._days: dict[str, dict[date, Day]] = {}
        self._store: Store[StoredDays] | None = None
        self._unsaved = False

    async def async_restore(self, store: Store[StoredDays]) -> None:
        """Take the days saved before the last restart, and keep them saved."""
        try:
            saved = await store.async_load()
        except (HomeAssistantError, OSError, NotImplementedError) as err:
            # A file that a newer version wrote must not be overwritten.
            _LOGGER.warning(
                "The reception of the last days could not be read: %s",
                type(err).__name__,
            )
            return
        self._days = _from_storage(saved)
        self._store = store

    def of(self, device_id: str, today: date) -> dict[date, Day]:
        """Return the days of a device that are still of interest, oldest first."""
        return dict(
            sorted(
                (day, readings)
                for day, readings in self._days.get(device_id, {}).items()
                if timedelta() <= today - day < timedelta(days=KEPT_DAYS)
            )
        )

    @callback
    def add(self, device_id: str, telegram_info: object, today: date) -> None:
        """Count a received telegram whose way is known."""
        if (reading := heard(telegram_info)) is None or reading[0] is None:
            return
        level, dbm = reading
        day = self._days.setdefault(device_id, {}).setdefault(today, Day())
        (day.repeater if level else day.direct)[dbm] += 1
        self._save_later(today)

    @callback
    def forget(self, device_id: str, today: date) -> None:
        """Drop the days of a device that was deleted."""
        if self._days.pop(device_id, None) is not None:
            self._save_later(today, FORGET_DELAY)

    @callback
    def _save_later(self, today: date, delay: int = SAVE_DELAY) -> None:
        # Asking again would put the save off, with every telegram once more.
        if self._store is None or (self._unsaved and delay == SAVE_DELAY):
            return
        self._unsaved = True

        def data() -> StoredDays:
            self._unsaved = False
            return self._for_storage(today)

        self._store.async_delay_save(data, delay)

    async def async_close(self, today: date) -> None:
        """Save what is not saved yet; nothing is saved afterwards."""
        store, self._store = self._store, None
        if store is None or not self._unsaved:
            return
        self._unsaved = False
        try:
            await store.async_save(self._for_storage(today))
        except (HomeAssistantError, OSError) as err:
            _LOGGER.warning(
                "The reception of the last days could not be saved: %s",
                type(err).__name__,
            )

    def _for_storage(self, today: date) -> StoredDays:
        """Return the days for the file and drop those that are too old.

        By the number of days and not by today's date: a clock that is wrong for a
        while, as after a power cut, would make all of them too old at once. Days
        after today are counted apart, so they take no place of the others.
        """
        found = sorted({day for days in self._days.values() for day in days})
        past = [day for day in found if day <= today]
        ahead = [day for day in found if day > today]
        kept = {*past[-KEPT_DAYS:], *ahead[-KEPT_DAYS:]}
        self._days = {
            device_id: recent
            for device_id, days in self._days.items()
            if (recent := {day: r for day, r in days.items() if day in kept})
        }
        return {
            device_id: {
                day.isoformat(): {
                    way: {str(dbm): count for dbm, count in strengths.items()}
                    for way, strengths in (
                        ("direct", readings.direct),
                        ("repeater", readings.repeater),
                    )
                    if strengths
                }
                for day, readings in days.items()
            }
            for device_id, days in self._days.items()
        }


def _from_storage(saved: object) -> dict[str, dict[date, Day]]:
    """Read the file; whatever is not usable in it is left out."""
    devices: dict[str, dict[date, Day]] = {}
    for device_id, days in _items(saved):
        for text, ways in _items(days):
            try:
                day = date.fromisoformat(text)
            except ValueError:
                continue
            found = dict(_items(ways))
            readings = Day(
                _strengths(found.get("direct")), _strengths(found.get("repeater"))
            )
            if readings.direct or readings.repeater:
                devices.setdefault(device_id, {})[day] = readings
    return devices


def _items(value: object) -> list[tuple[str, Any]]:
    return list(value.items()) if isinstance(value, dict) else []


def _strengths(value: object) -> Counter[int]:
    strengths: Counter[int] = Counter()
    for text, count in _items(value):
        try:
            dbm = int(text)
        except ValueError:
            continue
        if dbm in DBM_RANGE and type(count) is int and count > 0:
            strengths[dbm] += count
    return strengths
