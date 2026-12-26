"""How long each output was switched on and how often it switched.

It counts like the odometer of a car, from the first time an output is seen. Only
what the devices report anyway is used: no request to the gateway and no radio
telegram. The counts are kept in Home Assistant and survive a restart. Time
without a connection to the gateway is not counted, because nobody saw it.

A light or switch counts the times it was switched on and the time until it was
switched off; a blind counts its runs and the time its motor ran.

Times are seconds of a monotonic clock, except for the start of the counting.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from math import isfinite
from time import monotonic
from typing import Any, Final

from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store

from .const import DOMAIN, KEY_ANGLE, KEY_POSITION
from .last_change import (
    AFTERMATH_SECONDS,
    COVER_KEYS,
    QUERY_SECONDS,
    OutputValue,
    by_channel,
    is_on,
)
from .wire import WireFunction

_LOGGER = logging.getLogger(__name__)

STORE_KEY: Final = f"{DOMAIN}.usage"
STORE_VERSION: Final = 1
# Outputs switch all the time; the file is written at most this often.
SAVE_DELAY: Final = 15 * 60

# Longer than any run of a blind, there and back; the travel time can be set up to
# 655 s. After that the report of its end was missed.
LONGEST_RUN_SECONDS: Final = 1400.0

type StoredUsage = dict[str, dict[str, dict[str, Any]]]


@dataclass(slots=True)
class Usage:
    """What was counted for one output."""

    since: datetime
    cover: bool = False
    switched: int = 0
    seconds: float = 0.0
    # The last known state: of a light or switch, and of a blind.
    on: bool | None = None
    position: float | None = None
    angle: float | None = None
    # Since when the current time is not in ``seconds`` yet.
    running_since: float | None = None
    # When the last run of a blind ended; its aftermath is no new run.
    ended_at: float | None = None
    # The connection was lost during a run that is counted already.
    cut_off: bool = False
    # When a blind was asked for its position, and when it answered during a run.
    queried_at: float | None = None
    answered_at: float | None = None

    def total(self, now: float) -> float:
        """Return the counted seconds, including those under way."""
        return self.seconds + self._current(now)

    def _current(self, now: float) -> float:
        if self.running_since is None:
            return 0.0
        elapsed = max(0.0, now - self.running_since)
        if not self.cover or elapsed <= LONGEST_RUN_SECONDS:
            return elapsed
        # Nobody knows how long the run took, except that it lasted until here.
        return (self.answered_at or self.running_since) - self.running_since

    def stop(self, now: float) -> None:
        """Take the time under way into the total."""
        self.seconds += self._current(now)
        self.running_since = self.answered_at = None

    def interrupt(self, now: float) -> None:
        """Stop the clock, because the connection is gone."""
        if self.cover and self.running_since is not None:
            self.cut_off = True
        self.stop(now)

    def switch(self, on: bool, now: float) -> None:
        """Take the reported state of a light or switch."""
        if not on:
            self.stop(now)
        elif self.running_since is None:
            self.running_since = now
        if on and self.on is False:
            self.switched += 1
        self.on = on

    def start_run(self, now: float) -> None:
        """Take the report that a blind moves."""
        if self.running_since is not None:
            if (
                self.answered_at is None
                and now - self.running_since <= LONGEST_RUN_SECONDS
            ):
                return
            # The end of the last run was missed; it was over at the answer.
            self.stop(now if self.answered_at is None else self.answered_at)
        self.running_since = now
        self.cut_off = False
        self.switched += 1

    def settle(
        self, position: float | None, angle: float | None, now: float, *, telegram: bool
    ) -> None:
        """Take the reported position of a blind that stands still."""
        moved = any(
            before is not None and after is not None and before != after
            for before, after in ((self.position, position), (self.angle, angle))
        )
        queried = self.queried_at is not None and now - self.queried_at <= QUERY_SECONDS
        if telegram:
            self.queried_at = None
        if self.running_since is not None:
            if position is None or (not moved and not telegram):
                # Only the slats, or the gateway passed on where the blind was
                # before it started.
                pass
            elif queried:
                # Some motors answer with their target long before they arrive.
                self.answered_at = now
            else:
                self.stop(now)
                self.ended_at = now
        elif self.cut_off:
            # The end of a run that is counted already.
            self.cut_off = False
            self.ended_at = now
        elif moved and (
            self.ended_at is None or now - self.ended_at > AFTERMATH_SECONDS
        ):
            # Its start was missed: one more run, for an unknown time.
            self.switched += 1
            self.ended_at = now
        if position is not None:
            self.position = position
        if angle is not None:
            self.angle = angle


def usage_store(hass: HomeAssistant, entry_id: str) -> Store[StoredUsage]:
    """Return where the usage of a gateway's devices is saved.

    The file is not named after the gateway's ID: that is its factory password
    and Home Assistant logs the name of a file it cannot write.
    """
    return Store(hass, STORE_VERSION, f"{STORE_KEY}.{entry_id}")


async def async_forget_saved_usage(
    hass: HomeAssistant, entry_id: str, device_id: str
) -> None:
    """Drop the saved usage of a device while its gateway is not loaded."""
    store = usage_store(hass, entry_id)
    try:
        saved = await store.async_load()
        if isinstance(saved, dict) and saved.pop(device_id, None) is not None:
            await store.async_save(saved)
    except (HomeAssistantError, OSError, NotImplementedError) as err:
        _LOGGER.warning(
            "The usage of a removed device could not be deleted: %s",
            type(err).__name__,
        )


class UsageCounter:
    """The usage of all outputs of one gateway."""

    def __init__(self, clock: Callable[[], float] = monotonic) -> None:
        """Start empty; without a store nothing is saved."""
        self._devices: dict[str, dict[int, Usage]] = {}
        self._clock = clock
        self._store: Store[StoredUsage] | None = None
        self._unsaved = False

    async def async_restore(self, store: Store[StoredUsage]) -> None:
        """Go on counting from what was saved before the last restart."""
        try:
            saved = await store.async_load()
        except (HomeAssistantError, OSError, NotImplementedError) as err:
            # A file that a newer version wrote must not be overwritten.
            _LOGGER.warning(
                "The usage of the devices could not be read: %s", type(err).__name__
            )
            return
        self._devices = _from_storage(saved)
        self._store = store

    def of(self, device_id: str) -> dict[int, Usage]:
        """Return the usage of a device by channel."""
        return dict(sorted(self._devices.get(device_id, {}).items()))

    def as_list(self, device_id: str) -> list[dict[str, object]]:
        """Return the usage of a device for the page."""
        now = self._clock()
        return [
            {
                "channel": channel,
                "cover": usage.cover,
                "since": usage.since.isoformat(),
                "switched": usage.switched,
                "seconds": round(usage.total(now)),
            }
            for channel, usage in self.of(device_id).items()
        ]

    @callback
    def reported(
        self,
        device_id: str,
        functions: Sequence[WireFunction],
        at: datetime,
        *,
        telegram: bool = True,
        listed: bool = False,
    ) -> None:
        """Take the state a device reported.

        Without ``telegram`` the gateway passed it on. ``listed`` is the state at
        the start of a connection: when a blind that moves started is not known.
        """
        now = self._clock()
        for channel, values in by_channel(functions).items():
            cover = bool(COVER_KEYS & values.keys())
            on = None if cover else is_on(values)
            if not cover and on is None:
                # Such as a dimmer on its way.
                continue
            usage = self._devices.setdefault(device_id, {}).setdefault(
                channel, Usage(at)
            )
            usage.cover = cover
            if on is not None:
                usage.switch(on, now)
            elif not isinstance(values.get(KEY_POSITION, 0.0), float):
                if not listed:
                    usage.start_run(now)
            else:
                usage.settle(
                    _number(values.get(KEY_POSITION)),
                    _number(values.get(KEY_ANGLE)),
                    now,
                    telegram=telegram,
                )
            self.save_later()

    @callback
    def interrupted(self, device_id: str | None = None) -> None:
        """Stop the clock: from now on nobody sees what the devices do."""
        now = self._clock()
        for key, outputs in self._devices.items():
            if device_id is None or key == device_id:
                for usage in outputs.values():
                    usage.interrupt(now)

    @callback
    def queried(self, device_id: str, channel: int) -> None:
        """Note a status query: its answer does not mean that a blind arrived."""
        if (usage := self._devices.get(device_id, {}).get(channel)) is not None:
            usage.queried_at = self._clock()

    @callback
    def forget(self, device_id: str) -> None:
        """Drop the usage of a device that was removed."""
        if self._devices.pop(device_id, None) is not None:
            self._schedule_save()

    @callback
    def save_later(self) -> None:
        """Save soon; also called regularly for what stays on for days."""
        if self._devices:
            self._schedule_save()

    @callback
    def _schedule_save(self) -> None:
        # Asking again would put the save off, with every report once more.
        if self._store is None or self._unsaved:
            return
        self._unsaved = True

        def data() -> StoredUsage:
            self._unsaved = False
            return self._for_storage()

        self._store.async_delay_save(data, SAVE_DELAY)

    async def async_close(self) -> None:
        """Save the final state; nothing is saved afterwards."""
        self.interrupted()
        store, self._store = self._store, None
        if store is None or not (self._devices or self._unsaved):
            return
        self._unsaved = False
        try:
            await store.async_save(self._for_storage())
        except (HomeAssistantError, OSError) as err:
            _LOGGER.warning(
                "The usage of the devices could not be saved: %s", type(err).__name__
            )

    def _for_storage(self) -> StoredUsage:
        now = self._clock()
        return {
            device_id: {
                str(channel): {
                    "since": usage.since.isoformat(),
                    "cover": usage.cover,
                    "switched": usage.switched,
                    "seconds": round(usage.total(now), 1),
                    "on": usage.on,
                    "position": usage.position,
                    "angle": usage.angle,
                    "cut_off": usage.cut_off
                    or (usage.cover and usage.running_since is not None),
                }
                for channel, usage in outputs.items()
            }
            for device_id, outputs in self._devices.items()
        }


def _from_storage(saved: object) -> dict[str, dict[int, Usage]]:
    """Read the file; whatever is not usable in it is left out."""
    devices: dict[str, dict[int, Usage]] = {}
    for device_id, outputs in _items(saved):
        for channel, stored in _items(outputs):
            if (usage := _usage(stored)) is not None and channel.isdecimal():
                devices.setdefault(device_id, {})[int(channel)] = usage
    return devices


def _usage(stored: object) -> Usage | None:
    values = dict(_items(stored))
    switched, seconds = values.get("switched"), _number(values.get("seconds"))
    try:
        since = datetime.fromisoformat(str(values.get("since")))
    except ValueError:
        return None
    if type(switched) is not int or switched < 0 or seconds is None or seconds < 0:
        return None
    on = values.get("on")
    return Usage(
        since,
        cover=values.get("cover") is True,
        switched=switched,
        seconds=seconds,
        on=on if isinstance(on, bool) else None,
        position=_number(values.get("position")),
        angle=_number(values.get("angle")),
        cut_off=values.get("cut_off") is True,
    )


def _items(value: object) -> list[tuple[str, Any]]:
    return list(value.items()) if isinstance(value, dict) else []


def _number(value: OutputValue | object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value) if isfinite(value) else None
