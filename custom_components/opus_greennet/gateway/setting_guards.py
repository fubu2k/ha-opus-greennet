"""The protection of confirmed settings against an older copy of the gateway."""

from __future__ import annotations

import logging
import math
from collections.abc import Mapping
from dataclasses import dataclass
from time import monotonic, time
from typing import TypedDict

from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store

from ..const import SETTING_CACHE_GUARD_SECONDS, SETTING_GUARD_SAVE_DELAY
from ..enocean_device import EnOceanDevice
from ..wire import WireFunction

_LOGGER = logging.getLogger(__name__)

# Older values a confirmed setting keeps for the protection, at most.
_SETTING_GUARD_STALE_VALUES = 4


@dataclass(slots=True)
class SettingGuard:
    """A confirmed setting and the older values the gateway's cache may repeat.

    The device list carries the gateway's cached copy of the configuration. It
    is not necessarily refreshed by a write, so a list that arrives after a
    confirmed write can show the value from before it.
    """

    stale: tuple[float | str, ...]
    written: float | str
    at: float


class StoredSettingGuard(TypedDict):
    """One protection as it is saved (see ``SettingGuard``)."""

    stale: list[float | str]
    written: float | str
    written_at: float


class StoredSettingGuards(TypedDict):
    """Saved protections by device ID and setting key.

    This describes what the integration writes. A loaded file can hold anything
    and is checked field by field in ``guards_from_storage``.
    """

    guards: dict[str, dict[str, StoredSettingGuard]]


def _stored_setting_value(value: object) -> float | str | None:
    """Return a saved setting value, or ``None`` if it is not one."""
    if isinstance(value, str):
        return value
    if isinstance(value, int | float) and not isinstance(value, bool):
        return float(value) if math.isfinite(value) else None
    return None


def guards_to_storage(
    guards: Mapping[str, Mapping[str, SettingGuard]],
    now_monotonic: float,
    now_wall: float,
) -> StoredSettingGuards:
    """Return the protection as saved data; times are wall-clock seconds.

    A ``monotonic`` time means nothing after a restart, so each protection is
    saved with the time of the write it belongs to. Only this bookkeeping is
    saved, never a device value Home Assistant shows.
    """
    return {
        "guards": {
            device_id: {
                key: {
                    "stale": list(guard.stale),
                    "written": guard.written,
                    "written_at": now_wall - (now_monotonic - guard.at),
                }
                for key, guard in device_guards.items()
            }
            for device_id, device_guards in guards.items()
        }
    }


def guards_from_storage(
    saved: object, now_monotonic: float, now_wall: float
) -> dict[str, dict[str, SettingGuard]]:
    """Return the protections that are still running in saved data.

    Anything malformed or older than ``SETTING_CACHE_GUARD_SECONDS`` is left
    out: without protection the gateway's list is applied as before. A saved
    time in the future (clock set back) counts as just written.
    """
    restored: dict[str, dict[str, SettingGuard]] = {}
    guards = saved.get("guards") if isinstance(saved, dict) else None
    if not isinstance(guards, dict):
        return restored
    for device_id, device_guards in guards.items():
        if not isinstance(device_id, str) or not isinstance(device_guards, dict):
            continue
        for key, entry in device_guards.items():
            if not isinstance(key, str) or not isinstance(entry, dict):
                continue
            written = _stored_setting_value(entry.get("written"))
            written_at = entry.get("written_at")
            stale_list = entry.get("stale")
            if (
                written is None
                or isinstance(written_at, bool)
                or not isinstance(written_at, int | float)
                or not math.isfinite(written_at)
                or not isinstance(stale_list, list)
            ):
                continue
            stale = tuple(
                value
                for item in stale_list[:_SETTING_GUARD_STALE_VALUES]
                if (value := _stored_setting_value(item)) is not None
            )
            age = max(0.0, now_wall - written_at)
            if not stale or age > SETTING_CACHE_GUARD_SECONDS:
                continue
            restored.setdefault(device_id, {})[key] = SettingGuard(
                stale, written, now_monotonic - age
            )
    return restored


def _setting_number(value: object) -> float | None:
    """Return a reported setting as a number; ``noRotation`` is zero."""
    if isinstance(value, str) and value.strip() == "noRotation":
        return 0.0
    number = EnOceanDevice._parse_number(value)
    return None if number is None else float(number)


def _same_setting(left: object, right: object) -> bool:
    """Return whether two reports of a setting mean the same value."""
    left_number, right_number = _setting_number(left), _setting_number(right)
    if left_number is not None and right_number is not None:
        return abs(left_number - right_number) <= 1e-6
    return (
        isinstance(left, str)
        and isinstance(right, str)
        and left.strip() == right.strip()
    )


class SettingGuards:
    """Own the protection of confirmed settings, per device and setting.

    It keeps the gateway's cached copy of the configuration in a device list from
    bringing back a value from before a write (see ``SettingGuard``).
    """

    def __init__(self) -> None:
        """Protect nothing yet, and save nothing until ``async_restore``."""
        self._guards: dict[str, dict[str, SettingGuard]] = {}
        # Where the protection is saved so a restart keeps it.
        self._store: Store[StoredSettingGuards] | None = None
        self._changed = False

    def diagnostics(self) -> dict[str, object]:
        """Return counts of what this part holds: no identifier, no request."""
        return {
            "devices": len(self._guards),
            "guards": sum(len(guards) for guards in self._guards.values()),
            "unsaved": self._changed,
        }

    async def async_restore(self, store: Store[StoredSettingGuards]) -> None:
        """Take the protection saved before the last restart, and keep it saved.

        Called before the first device list: that list is the one that would
        bring back the gateway's older cached value after a restart. A saved
        protection ends like any other (see ``SettingGuard``), after
        ``SETTING_CACHE_GUARD_SECONDS`` at the latest, counted from the write.
        """
        self._store = store
        try:
            saved = await store.async_load()
        except (HomeAssistantError, OSError, ValueError) as err:
            _LOGGER.warning(
                "The saved protection of confirmed settings could not be read "
                "(%s); device lists are applied without it",
                err,
            )
            return
        self._guards = guards_from_storage(saved, monotonic(), time())

    async def async_close(self) -> None:
        """Save what is not saved yet, for unloading."""
        if self._store is not None and self._changed:
            # A reload within the save delay must not start from older data.
            try:
                await self._store.async_save(self._for_storage())
            except (HomeAssistantError, OSError) as err:
                _LOGGER.warning(
                    "The protection of confirmed settings could not be saved: %s", err
                )

    def forget(self, device_id: str) -> None:
        """End the protection of a removed device."""
        if self._guards.pop(device_id, None):
            self._save()

    def release(self, device_id: str, functions: list[WireFunction]) -> None:
        """End the protection of settings the device itself has just reported."""
        if guards := self._guards.get(device_id):
            released = [
                key
                for function in functions
                if isinstance(key := function.get("key"), str)
                and guards.pop(key, None) is not None
            ]
            if not guards:
                self._guards.pop(device_id, None)
            if released:
                self._save()

    def protect(
        self,
        device_id: str,
        key: str,
        previous: float | str | None,
        written: float | str,
    ) -> None:
        """Remember what a device list must not bring back after a confirmed write.

        ``previous`` is the value Home Assistant showed before. Earlier values
        of a guard that still runs stay protected, so several changes in a row
        do not let the oldest cached value return.
        """
        guards = self._guards.setdefault(device_id, {})
        older = guards.get(key)
        candidates: list[float | str] = [] if previous is None else [previous]
        if older is not None:
            candidates.extend(older.stale)
        stale: list[float | str] = []
        for value in candidates:
            if not _same_setting(value, written) and not any(
                _same_setting(value, known) for known in stale
            ):
                stale.append(value)
        if not stale:
            released = guards.pop(key, None) is not None
            if not guards:
                self._guards.pop(device_id, None)
            if released:
                self._save()
            return
        guards[key] = SettingGuard(
            tuple(stale[:_SETTING_GUARD_STALE_VALUES]), written, monotonic()
        )
        self._save()

    def without_stale(
        self, device_id: str, functions: list[WireFunction]
    ) -> list[WireFunction]:
        """Drop settings of a device list that repeat the value from before a write.

        A value that differs from the older ones, or equals the written one, is
        the gateway's current copy or a change made elsewhere: it is applied and
        ends the protection of that setting. Everything else is kept unchanged.
        """
        guards = self._guards.get(device_id)
        if not guards:
            return functions
        now = monotonic()
        kept: list[WireFunction] = []
        released = False
        for function in functions:
            key = function.get("key")
            if not isinstance(key, str):
                kept.append(function)
                continue
            guard = guards.get(key)
            if guard is None:
                kept.append(function)
                continue
            value = function.get("value")
            if now - guard.at <= SETTING_CACHE_GUARD_SECONDS and (
                not _same_setting(value, guard.written)
                and any(_same_setting(value, old) for old in guard.stale)
            ):
                _LOGGER.debug(
                    "Ignored %s of device %s in a device list: it repeats the "
                    "value from before a confirmed write",
                    key,
                    device_id,
                )
                continue
            del guards[key]
            released = True
            kept.append(function)
        if not guards:
            self._guards.pop(device_id, None)
        if released:
            self._save()
        return kept

    def _for_storage(self) -> StoredSettingGuards:
        """Return the protection as it is when it is saved."""
        return guards_to_storage(self._guards, monotonic(), time())

    @callback
    def _save(self) -> None:
        """Save the protection a few seconds from now (changes are coalesced)."""
        if self._store is None:
            return
        self._changed = True
        self._store.async_delay_save(self._for_storage, SETTING_GUARD_SAVE_DELAY)
