"""Find out whether a repeater is worth it, by switching it on and off in turns.

For some days one device repeats on some of them and not on the others. Once an hour
each watched device is asked for its state, and it is counted whether it answered,
how strongly, and whether a repeater passed the answer on. ``evaluation.py`` then
compares the days. Asking on a schedule makes the days comparable: how much a device
sends by itself depends on how it is used.

The gateway does not say which repeater helped. Only one device is therefore changed
at a time, and the trial ends when any other repeater is switched.

The trial is saved before anything is written, so a restart of Home Assistant only
leaves a gap in it, and what the repeater was set to before always comes back.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any, Final, NotRequired, TypedDict

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.util import dt as dt_util

from ..blind_times import DATA_BLIND_TIMES
from ..const import (
    DOMAIN,
    ISSUE_DATA_CONFIG_ENTRY_ID,
    KEY_REPEATER_STATE,
    log_text,
    markdown_text,
)
from ..coordinator import CommandDelivery, certainly_refused
from ..page_log import error_text
from ..protocol import repeater_state_function
from ..radio_path import heard
from ..stores import Store
from ..system_check import gateway_ids
from ..system_check.checks import (
    can_be_watched,
    can_repeat,
    is_weak,
    rated_dbm,
    repeater_of,
)
from ..system_check.reception import device_place
from ..write_access import setting_writes_allowed
from .evaluation import Count, Verdict, evaluate, totals

if TYPE_CHECKING:
    from .. import OpusGreenNetConfigEntry
    from ..coordinator import OpusGreenNetCoordinator
    from ..enocean_device import EnOceanDevice

_LOGGER = logging.getLogger(__name__)

STORE_KEY: Final = f"{DOMAIN}.repeater_trial"
ISSUE_NOT_RESTORED: Final = "repeater_trial_not_restored"
NOTIFICATION: Final = f"{DOMAIN}_repeater_trial"

OFF: Final = "off"
ON_LEVELS: Final = ("level_1", "level_2")
# Days with and without in an order that a slow change of the reception, for
# example by the weather, does not favour: as many of both early and late.
_ORDER: Final = (True, False, False, True, False, True, True, False)
# The short trial does the same within a day, in parts of a day instead of days.
SHORT: Final = 1
PLANS: Final = {
    SHORT: (*_ORDER, *_ORDER[:2]),
    8: _ORDER,
    12: (*_ORDER, *_ORDER[:4]),
}
MOST_WATCHED: Final = 8
# Proposed if nobody is received weakly.
FEW_WATCHED: Final = 3

TICK: Final = timedelta(minutes=10)
ROUND: Final = timedelta(hours=1)
SHORT_ROUND: Final = timedelta(minutes=10)
# Without the hours the gateway is busy. Enough for ten rounds and a late start.
PART_MINUTES: Final = 110
ANSWER_SECONDS = 10.0
REQUEST_SECONDS = 30.0
# The gateway restarts then and reads all its actuators.
BUSY_HOURS: Final = (3, 4, 5)
FIRST_FREE_HOUR: Final = 6

RUNNING, RESTORING, DONE = "running", "restoring", "done"


class Trial(TypedDict):
    """One trial, as it is saved."""

    entry_id: str
    device_id: str
    name: str
    # What the repeater was set to before, and what it is set to when on.
    original: str
    level: str
    # A trial of one day: what is called a day below is then a part of it.
    short: NotRequired[bool]
    # Whether it is on, for each day, and when each day begins and the last ends.
    plan: list[bool]
    times: list[str]
    state: str
    # Why the trial ended; None while it runs.
    outcome: str | None
    # The day the repeater is known to be set for.
    day: int | None
    # Days that were counted by day, then device.
    counts: list[dict[str, Count]]
    watched: dict[str, str]
    # The repeater mode of all other devices, as far as it is known.
    others: dict[str, str | None]
    # When the devices were last asked.
    asked_at: str | None
    # The last attempt to switch the repeater failed.
    problem: bool
    # Whether the repeater is known to be set to what it was before.
    restored: bool
    # What the user chose after the trial.
    chosen: str | None


class TrialError(HomeAssistantError):
    """An action that is not possible now; the page has a text for the code."""

    def __init__(self, code: str) -> None:
        """Remember the code."""
        super().__init__(code)
        self.code = code


def _time(text: str) -> datetime:
    return datetime.fromisoformat(text)


def day_times(start: datetime, days: int) -> list[datetime]:
    """Return when each day begins and the last one ends.

    The repeater is switched at the time of the start, but not while the gateway is
    busy with itself in the early morning.
    """
    local = dt_util.as_local(start)
    clock = local.time()
    if local.hour in BUSY_HOURS:
        clock = clock.replace(hour=FIRST_FREE_HOUR, minute=0, second=0, microsecond=0)
    later = (
        datetime.combine(local.date() + timedelta(days=day), clock, local.tzinfo)
        for day in range(1, days + 1)
    )
    return [start, *(dt_util.as_utc(time) for time in later)]


def part_times(start: datetime, parts: int) -> list[datetime]:
    """Return when each part of a short trial begins and the last one ends.

    The hours in which nothing is asked are not counted.
    """
    times = [start]
    time = start
    for _ in range(parts):
        left = PART_MINUTES
        while left:
            if dt_util.as_local(time).hour not in BUSY_HOURS:
                left -= 1
            time += timedelta(minutes=1)
        times.append(time)
    return times


class RepeaterTrial:
    """Own the trial of this Home Assistant: there is one at a time."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Start without a trial."""
        self.hass = hass
        self.trial: Trial | None = None
        self._store: Store[dict[str, Trial | None]] = Store(hass, 1, STORE_KEY)
        self._listeners: set[Callable[[], None]] = set()
        self._lock = asyncio.Lock()
        self._stop_timer: Callable[[], None] | None = None

    async def async_load(self) -> None:
        """Go on with a trial a restart has interrupted."""
        self.trial = (await self._store.async_load() or {}).get("trial")
        if self.active:
            self._start_timer()

    @property
    def active(self) -> bool:
        """Whether the repeater may be set to something else than before."""
        return self.trial is not None and self.trial["state"] != DONE

    def original_of(self, entry_id: str) -> tuple[str, str] | None:
        """Return the device a trial changes and the mode it had before.

        The nightly look at the gateway takes this for its mode: the changes of the
        trial are no changes to back up or to warn about.
        """
        trial = self.trial
        if trial is None or trial["state"] == DONE or trial["entry_id"] != entry_id:
            return None
        return trial["device_id"], trial["original"]

    # -- the page ------------------------------------------------------------

    @callback
    def async_listen(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Call ``listener`` after every change; returns how to end that."""
        self._listeners.add(listener)
        return lambda: self._listeners.discard(listener)

    @callback
    def async_changed(self) -> None:
        """Tell every open page."""
        if (trial := self.trial) is not None:
            _LOGGER.debug(
                "Repeater trial: %s state=%s %s=%s of %d, set for %s, original=%s "
                "problem=%s outcome=%s",
                log_text(trial["device_id"]),
                trial["state"],
                "part" if trial.get("short") else "day",
                self._day(trial),
                len(trial["plan"]),
                trial["day"],
                log_text(trial["original"]),
                trial["problem"],
                trial["outcome"],
            )
        for listener in list(self._listeners):
            listener()

    @callback
    def async_state(self) -> dict[str, Any]:
        """Return everything the page shows."""
        entries = self._entries()
        return {
            "gateways": [
                self._gateway(entry)
                for entry in entries
                if entry.state is ConfigEntryState.LOADED
            ],
            "starting": any(
                entry.state
                in (ConfigEntryState.NOT_LOADED, ConfigEntryState.SETUP_IN_PROGRESS)
                for entry in entries
            ),
            "days": list(PLANS),
            "most_watched": MOST_WATCHED,
            "trial": self._trial_state(),
        }

    def _entries(self) -> list[OpusGreenNetConfigEntry]:
        entries: list[OpusGreenNetConfigEntry] = self.hass.config_entries.async_entries(
            DOMAIN, include_ignore=False, include_disabled=False
        )
        return entries

    def _devices(self, entry: OpusGreenNetConfigEntry) -> list[EnOceanDevice]:
        coordinator = entry.runtime_data.coordinator
        # A gateway can list itself or another one, whose ID is its first password.
        gateways = gateway_ids(self.hass) | {coordinator.eag_id.upper()}
        return [
            device
            for device_id, device in coordinator.devices.items()
            if device_id.upper() not in gateways
            and device_id not in coordinator.deleted_device_ids
        ]

    def _gateway(self, entry: OpusGreenNetConfigEntry) -> dict[str, Any]:
        """Return who could repeat and who could be watched."""
        coordinator = entry.runtime_data.coordinator
        candidates, watchable = [], []
        weak = []
        for device in self._devices(entry):
            name, room = device_place(self.hass, entry, coordinator.eag_id, device)
            dbm = rated_dbm(device)
            shown: dict[str, Any] = {
                "device_id": device.device_id,
                "name": name,
                "room": room,
                "dbm": dbm,
            }
            if can_repeat(device):
                candidates.append({**shown, "mode": repeater_of(device)})
            if can_be_watched(device):
                watchable.append(shown)
                if dbm is not None and is_weak(device, dbm):
                    weak.append(device.device_id)
        watchable.sort(
            key=lambda item: (
                item["dbm"] is None,
                item["dbm"] or 0,
                item["name"].casefold(),
            )
        )
        candidates.sort(key=lambda item: item["name"].casefold())
        proposed = [item["device_id"] for item in watchable if item["dbm"] is not None]
        return {
            "entry_id": entry.entry_id,
            "title": entry.title,
            "available": coordinator.available,
            "write_access": setting_writes_allowed(entry),
            "candidates": candidates,
            "watchable": watchable,
            "proposed": proposed[: min(len(weak), MOST_WATCHED) or FEW_WATCHED],
        }

    def _trial_state(self) -> dict[str, Any] | None:
        if (trial := self.trial) is None:
            return None
        days = self._known_days(trial)
        verdicts: dict[str, Verdict] = {}
        verdict = None
        # Nobody should stop early because of what the first days look like.
        if trial["state"] == DONE:
            verdict, verdicts = evaluate(days, list(trial["watched"]))
        return {
            "entry_id": trial["entry_id"],
            "name": trial["name"],
            "original": trial["original"],
            "level": trial["level"],
            "short": trial.get("short", False),
            "state": trial["state"],
            "outcome": trial["outcome"],
            "problem": trial["problem"],
            "chosen": trial["chosen"],
            "restored": trial["restored"],
            "missing": trial["state"] != DONE and self._is_missing(trial),
            "waits": None if trial["state"] == DONE else self._waits(trial),
            "asked_at": trial["asked_at"],
            "plan": [
                {
                    "on": on,
                    "from": start,
                    "to": end,
                    "asked": sum(count["asked"] for count in counts.values()),
                }
                for on, start, end, counts in zip(
                    trial["plan"],
                    trial["times"],
                    trial["times"][1:],
                    trial["counts"],
                    strict=False,
                )
            ],
            "day": self._day(trial),
            "set": trial["day"] is not None and trial["day"] == self._day(trial),
            "verdict": verdict,
            "devices": [
                {
                    "device_id": device_id,
                    "name": name,
                    "verdict": verdicts.get(device_id),
                    "on": totals(days, device_id, True),
                    "off": totals(days, device_id, False),
                }
                for device_id, name in trial["watched"].items()
            ],
        }

    def _waits(self, trial: Trial) -> str | None:
        """Return why nothing happens right now; the page has a text for each."""
        try:
            entry, coordinator = self._loaded(trial["entry_id"])
        except TrialError:
            return "later"
        if not setting_writes_allowed(entry):
            return "write_access"
        if self._stream_leaves_out(trial, coordinator):
            return "stream"
        return "later" if self._radio_is_needed(coordinator) else None

    def _is_missing(self, trial: Trial) -> bool:
        """Return whether the gateway is there but does not list the device."""
        try:
            _, coordinator = self._loaded(trial["entry_id"])
        except TrialError:
            return False
        device_id = trial["device_id"]
        return coordinator.available and (
            coordinator.get_device(device_id) is None
            or coordinator.device_deleted_on_gateway(device_id)
        )

    @staticmethod
    def _known_days(trial: Trial) -> list[tuple[bool, dict[str, Count]]]:
        """Return the days that have begun."""
        return [
            (on, counts)
            for on, counts in zip(trial["plan"], trial["counts"], strict=True)
            if counts
        ]

    @staticmethod
    def _day(trial: Trial) -> int:
        """Return the number of the present day; past the last one it is over."""
        now = dt_util.utcnow()
        return sum(_time(end) <= now for end in trial["times"][1:])

    # -- what the user does --------------------------------------------------

    async def async_start(
        self, entry_id: str, device_id: str, watched: Sequence[str], days: int
    ) -> None:
        """Begin; the caller has shown the user what will be written."""
        async with self._lock:
            if self.active:
                raise TrialError("busy")
            entry, coordinator = self._loaded(entry_id)
            if not coordinator.available:
                raise TrialError("unavailable")
            if not setting_writes_allowed(entry):
                raise TrialError("write_access")
            if coordinator.client.stream_framing == "plain":
                raise TrialError("stream")
            devices = {device.device_id: device for device in self._devices(entry)}
            device = devices.get(device_id)
            if device is None or not can_repeat(device):
                raise TrialError("unavailable")
            original = repeater_of(device)
            if original is None:
                raise TrialError("unavailable")
            asked = [key for key in dict.fromkeys(watched) if key != device_id]
            if not 0 < len(asked) <= MOST_WATCHED or not all(
                key in devices and can_be_watched(devices[key]) for key in asked
            ):
                raise TrialError("watched")
            names = {
                key: device_place(self.hass, entry, coordinator.eag_id, one)[0]
                for key, one in devices.items()
            }
            plan = PLANS[days]
            now = dt_util.utcnow()
            times = (
                part_times(now, len(plan)) if days == SHORT else day_times(now, days)
            )
            self.trial = {
                "entry_id": entry_id,
                "device_id": device_id,
                "name": names[device_id],
                "original": original,
                "level": original if original in ON_LEVELS else ON_LEVELS[0],
                "plan": list(plan),
                "short": days == SHORT,
                "times": [time.isoformat() for time in times],
                "state": RUNNING,
                "outcome": None,
                "day": None,
                "counts": [{} for _ in plan],
                "watched": {key: names[key] for key in asked},
                "others": {
                    key: repeater_of(one)
                    for key, one in devices.items()
                    if key != device_id
                },
                "asked_at": None,
                "problem": False,
                "restored": False,
                "chosen": None,
            }
            await self._async_save()
            # A failed save is only logged (see stores.py), so look. Without it
            # a restart would leave the repeater as the trial has set it.
            disk: Store[dict[str, Trial | None]] = Store(self.hass, 1, STORE_KEY)
            if (await disk.async_load() or {}).get("trial") != self.trial:
                self.trial = None
                self.async_changed()
                raise TrialError("disk")
            persistent_notification.async_dismiss(self.hass, NOTIFICATION)
            self._start_timer()
            _LOGGER.debug(
                "Repeater trial: begins with %s, short=%s, plan=%s, times=%s, asks %s",
                log_text(device_id),
                days == SHORT,
                "".join("1" if on else "0" for on in plan),
                self.trial["times"],
                log_text(", ".join(asked)),
            )
        self._tick_soon()

    async def async_cancel(self) -> None:
        """End early and set the repeater back."""
        trial = self.trial
        if trial is None or trial["state"] != RUNNING:
            raise TrialError("not_now")
        await self._async_end(trial, "cancelled")
        self._tick_soon()

    async def async_restore(self) -> None:
        """Try again now to set the repeater back."""
        if self.trial is None or self.trial["state"] != RESTORING:
            raise TrialError("not_now")
        self._tick_soon()

    async def async_forget(self) -> None:
        """Leave the repeater as it is now."""
        trial = self.trial
        if trial is None or trial["state"] != RESTORING:
            raise TrialError("not_now")
        async with self._lock:
            if trial["state"] == RESTORING:
                await self._async_done(trial, restored=False)

    async def async_choose(self, on: bool) -> None:
        """Set the repeater after the trial as the user wants it."""
        async with self._lock:
            trial = self.trial
            if trial is None or trial["state"] != DONE:
                raise TrialError("not_now")
            entry, coordinator = self._loaded(trial["entry_id"])
            if not setting_writes_allowed(entry):
                raise TrialError("write_access")
            mode = trial["level"] if on else OFF
            try:
                await coordinator.async_set_device_option(
                    trial["device_id"], KEY_REPEATER_STATE, mode
                )
            except HomeAssistantError:
                # It may have arrived all the same, so the mode is not known now.
                trial["chosen"] = None
                trial["restored"] = False
                await self._async_save()
                raise
            # Written on this page, so nobody has to be warned about it.
            from ..config_backup import DATA_MANAGER

            if (manager := self.hass.data.get(DATA_MANAGER)) is not None:
                await manager.deviations.async_repeater_set(
                    trial["entry_id"], trial["device_id"], mode
                )
            trial["chosen"] = mode
            await self._async_save()

    async def async_dismiss(self) -> None:
        """Remove the result."""
        async with self._lock:
            if self.trial is None or self.trial["state"] != DONE:
                raise TrialError("not_now")
            self.trial = None
            persistent_notification.async_dismiss(self.hass, NOTIFICATION)
            await self._async_save()

    def _loaded(
        self, entry_id: str
    ) -> tuple[OpusGreenNetConfigEntry, OpusGreenNetCoordinator]:
        entry: OpusGreenNetConfigEntry | None = (
            self.hass.config_entries.async_get_entry(entry_id)
        )
        if (
            entry is None
            or entry.domain != DOMAIN
            or entry.state is not ConfigEntryState.LOADED
        ):
            raise TrialError("unavailable")
        return entry, entry.runtime_data.coordinator

    # -- the clock -----------------------------------------------------------

    @callback
    def _start_timer(self) -> None:
        if self._stop_timer is None:

            async def tick(_now: datetime) -> None:
                await self.async_tick()

            self._stop_timer = async_track_time_interval(
                self.hass, tick, TICK, cancel_on_shutdown=True
            )

    @callback
    def async_stop(self) -> None:
        """Stop the clock."""
        if self._stop_timer is not None:
            self._stop_timer()
            self._stop_timer = None

    @callback
    def _tick_soon(self) -> None:
        self.hass.async_create_background_task(
            self.async_tick(), f"{DOMAIN} repeater trial"
        )

    async def _async_save(self) -> None:
        await self._store.async_save({"trial": self.trial})
        self.async_changed()

    async def async_tick(self) -> None:
        """Do what is due: switch the repeater, ask the devices, or end the trial."""
        async with self._lock:
            trial = self.trial
            if trial is None or trial["state"] == DONE:
                return
            try:
                await self._async_due(trial)
            except TrialError as err:
                _LOGGER.debug(
                    "Repeater trial: waits for the gateway: %s",
                    error_text(self.hass, err),
                )
                # The gateway is not there right now; the next look follows.
                self.async_changed()

    async def _async_due(self, trial: Trial) -> None:
        # Whatever else has to wait: a trial that is over must not go on.
        # The day is looked at once: asking takes a while, and it can end meanwhile.
        day = self._day(trial)
        if trial["state"] == RUNNING and day >= len(trial["plan"]):
            await self._async_end(trial, "finished")
        entry, coordinator = self._loaded(trial["entry_id"])
        if (needed := self._radio_is_needed(coordinator)) or self._stream_leaves_out(
            trial, coordinator
        ):
            _LOGGER.debug(
                "Repeater trial: now is no time to use the radio: %s",
                needed or "the gateway leaves out answers",
            )
            self.async_changed()
            return
        if trial["state"] == RESTORING and self._is_untouched(trial):
            await self._async_done(trial, restored=True)
            return
        device = coordinator.get_device(trial["device_id"])
        if device is None or coordinator.device_deleted_on_gateway(trial["device_id"]):
            _LOGGER.debug(
                "Repeater trial: the gateway does not list %s",
                log_text(trial["device_id"]),
            )
            # It can be listed again later, and then it still has to be set back.
            if trial["state"] == RESTORING:
                self._raise_issue(trial)
            self.async_changed()
            return
        if trial["state"] == RUNNING and self._is_untouched(trial):
            await self._async_read_original(trial, coordinator)
        last = trial["asked_at"]
        # A little early is better than ten minutes late every time.
        pause = SHORT_ROUND if trial.get("short") else ROUND
        due = last is None or dt_util.utcnow() - _time(last) >= pause - TICK / 2
        look = due or trial["state"] == RESTORING or trial["day"] != day
        mode = await self._async_mode_of_somebody(trial, coordinator, device, look)
        if mode is not None:
            _LOGGER.debug(
                "Repeater trial: somebody else has set %s to %s",
                log_text(trial["device_id"]),
                log_text(mode),
            )
            if trial["outcome"] != "finished":
                trial["outcome"] = "changed"
            await self._async_done(trial, restored=mode == trial["original"])
            return
        if trial["state"] == RUNNING and await self._async_other_changed(
            trial, entry, coordinator
        ):
            await self._async_end(trial, "others_changed")
        if trial["state"] == RESTORING:
            await self._async_restore(trial, entry, coordinator)
            return
        if trial["day"] != day and not await self._async_set_for(
            trial, entry, coordinator, day
        ):
            return
        if due:
            await self._async_round(trial, coordinator)

    def _radio_is_needed(self, coordinator: OpusGreenNetCoordinator) -> str | None:
        """Return why now is no time to ask or write, for the debug log."""
        from ..config_backup import DATA_MANAGER

        manager = self.hass.data.get(DATA_MANAGER)
        times = self.hass.data.get(DATA_BLIND_TIMES)
        if dt_util.now().hour in BUSY_HOURS:
            return "the gateway is busy at this hour"
        if not (coordinator.available and coordinator.listening):
            return "the gateway is not connected"
        if manager is not None and manager.running:
            return "a backup job is running"
        if times is not None and times.measuring:
            return "a blind is being measured"
        return None

    @staticmethod
    def _stream_leaves_out(trial: Trial, coordinator: OpusGreenNetCoordinator) -> bool:
        """Return whether answers that repeat what is known are not passed on."""
        return (
            trial["state"] == RUNNING and coordinator.client.stream_framing == "plain"
        )

    # -- the repeater --------------------------------------------------------

    @staticmethod
    def _is_untouched(trial: Trial) -> bool:
        """Return whether the trial has not written to the repeater yet."""
        return trial["day"] is None and not trial["problem"]

    async def _async_read_original(
        self, trial: Trial, coordinator: OpusGreenNetCoordinator
    ) -> None:
        """Ask the device what it is set to, before anything is written.

        The gateway's list can be old, and the repeater would be set back to a
        mode it did not have.
        """
        try:
            function = repeater_state_function(
                await coordinator.async_get_repeater_state(trial["device_id"])
            )
        except HomeAssistantError as err:
            raise TrialError("unavailable") from err
        if function is None or function["value"] not in (OFF, *ON_LEVELS):
            raise TrialError("unavailable")
        mode = str(function["value"])
        trial["original"] = mode
        trial["level"] = mode if mode in ON_LEVELS else ON_LEVELS[0]

    @staticmethod
    def _wanted(trial: Trial, day: int) -> str:
        return trial["level"] if trial["plan"][day] else OFF

    async def _async_mode_of_somebody(
        self,
        trial: Trial,
        coordinator: OpusGreenNetCoordinator,
        device: EnOceanDevice,
        look: bool,
    ) -> str | None:
        """Return the mode of the repeater if the trial did not set it.

        The gateway's list can be older than the last change, so the device itself
        is asked before it is believed. ``look`` asks it in any case: a list with
        the mode from before the last change is taken for an old one for a day.
        """
        if trial["day"] is None or trial["problem"]:
            return None
        expected = self._wanted(trial, trial["day"])
        differs = repeater_of(device) not in (None, expected)
        if not differs and not look:
            return None
        try:
            function = repeater_state_function(
                await coordinator.async_get_repeater_state(trial["device_id"])
            )
        except HomeAssistantError as err:
            if differs and trial["state"] == RUNNING:
                raise TrialError("unavailable") from err
            # Not answering once is no change, and setting it back comes first.
            return None
        if function is None or function["value"] == expected:
            return None
        return str(function["value"])

    async def _async_other_changed(
        self,
        trial: Trial,
        entry: OpusGreenNetConfigEntry,
        coordinator: OpusGreenNetCoordinator,
    ) -> bool:
        """Return whether another repeater was switched, as the device itself says."""
        changed = False
        for device in self._devices(entry):
            mode = repeater_of(device)
            if device.device_id == trial["device_id"] or mode is None:
                continue
            # A device that has been added since can be a repeater as well.
            before = trial["others"].get(device.device_id, OFF)
            if before is None:
                # Only known now; saved with the next round.
                trial["others"][device.device_id] = mode
            elif mode != before:
                # The gateway's list can be older than the start of the trial.
                try:
                    function = repeater_state_function(
                        await coordinator.async_get_repeater_state(device.device_id)
                    )
                except HomeAssistantError:
                    # Asked again with the next round.
                    continue
                if function is None or str(function["value"]) == before:
                    continue
                changed = True
                _LOGGER.debug(
                    "Repeater trial: another repeater %s was switched from %s to %s",
                    log_text(device.device_id),
                    log_text(before),
                    log_text(mode),
                )
        return changed

    async def _async_set_for(
        self,
        trial: Trial,
        entry: OpusGreenNetConfigEntry,
        coordinator: OpusGreenNetCoordinator,
        day: int,
    ) -> bool:
        """Set the repeater for a day; return whether it is known to be set."""
        wanted = self._wanted(trial, day)
        before = trial["day"]
        known = before is not None and not trial["problem"]
        if not known or self._wanted(trial, before or 0) != wanted:
            if not setting_writes_allowed(entry):
                _LOGGER.debug("Repeater trial: waits for write access")
                self.async_changed()
                return False
            # Until the device has confirmed, nothing is known about it.
            trial["problem"] = True
            await self._async_save()
            try:
                await coordinator.async_set_device_option(
                    trial["device_id"], KEY_REPEATER_STATE, wanted
                )
            except HomeAssistantError as err:
                _LOGGER.debug(
                    "The repeater was not switched for the trial: %s",
                    error_text(self.hass, err),
                )
                self.async_changed()
                return False
        trial["problem"] = False
        trial["day"] = day
        await self._async_save()
        return trial["state"] == RUNNING

    async def _async_restore(
        self,
        trial: Trial,
        entry: OpusGreenNetConfigEntry,
        coordinator: OpusGreenNetCoordinator,
    ) -> None:
        """Set the repeater to what it was before the trial."""
        if not self._is_untouched(trial) and (
            trial["problem"]
            or self._wanted(trial, trial["day"] or 0) != trial["original"]
        ):
            if not setting_writes_allowed(entry):
                _LOGGER.debug("Repeater trial: waits for write access to set it back")
                self._raise_issue(trial)
                self.async_changed()
                return
            trial["problem"] = True
            await self._async_save()
            try:
                await coordinator.async_set_device_option(
                    trial["device_id"], KEY_REPEATER_STATE, trial["original"]
                )
            except HomeAssistantError as err:
                _LOGGER.warning(
                    "The repeater of OPUS device %s could not be set back to %s: %s",
                    log_text(trial["device_id"]),
                    log_text(trial["original"]),
                    error_text(self.hass, err),
                )
                self._raise_issue(trial)
                self.async_changed()
                return
        await self._async_done(trial, restored=True)

    @callback
    def _raise_issue(self, trial: Trial) -> None:
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            ISSUE_NOT_RESTORED,
            data={ISSUE_DATA_CONFIG_ENTRY_ID: trial["entry_id"]},
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_NOT_RESTORED,
            translation_placeholders={
                "name": markdown_text(trial["name"]),
                "mode": trial["original"].replace("level_", "Level "),
            },
        )

    async def _async_end(self, trial: Trial, outcome: str) -> None:
        """Stop counting; the repeater still has to be set back."""
        trial["state"] = RESTORING
        trial["outcome"] = outcome
        await self._async_save()

    async def _async_done(self, trial: Trial, *, restored: bool) -> None:
        trial["state"] = DONE
        trial["restored"] = restored
        trial["problem"] = False
        self.async_stop()
        ir.async_delete_issue(self.hass, DOMAIN, ISSUE_NOT_RESTORED)
        if trial["outcome"] != "cancelled":
            # It took days: nobody has the page open.
            german = self.hass.config.language.lower().startswith("de")
            title, text = (
                (
                    "OPUS: Der Repeater-Test ist fertig",
                    "Das Ergebnis für **{name}** steht auf der Seite "
                    "[Repeater testen](/opus-backup/repeater-trial).",
                )
                if german
                else (
                    "OPUS: the repeater trial has ended",
                    "The result for **{name}** is on the page "
                    "[Test a repeater](/opus-backup/repeater-trial).",
                )
            )
            persistent_notification.async_create(
                self.hass,
                text.format(name=markdown_text(trial["name"])),
                title,
                NOTIFICATION,
            )
        await self._async_save()
        # Last, so that nothing depends on it.
        if _LOGGER.isEnabledFor(logging.DEBUG):
            days = self._known_days(trial)
            verdict, verdicts = evaluate(days, list(trial["watched"]))
            _LOGGER.debug(
                "Repeater trial: over, restored=%s verdict=%s", restored, verdict
            )
            for device_id, each in verdicts.items():
                _LOGGER.debug(
                    "Repeater trial: %s verdict=%s with=%s without=%s",
                    log_text(device_id),
                    each,
                    totals(days, device_id, True),
                    totals(days, device_id, False),
                )

    # -- asking --------------------------------------------------------------

    async def _async_round(
        self, trial: Trial, coordinator: OpusGreenNetCoordinator
    ) -> None:
        """Ask every watched device once, one after the other."""
        trial["asked_at"] = dt_util.utcnow().isoformat()
        for device_id in trial["watched"]:
            if (
                trial["state"] != RUNNING
                or self._day(trial) != trial["day"]
                or self._radio_is_needed(coordinator)
                or self._stream_leaves_out(trial, coordinator)
            ):
                _LOGGER.debug("Repeater trial: the round ends before all were asked")
                break
            if coordinator.get_device(
                device_id
            ) is None or coordinator.device_deleted_on_gateway(device_id):
                _LOGGER.debug(
                    "Repeater trial: %s is not asked, the gateway does not list it",
                    log_text(device_id),
                )
                continue
            answer = await self._async_ask(coordinator, device_id)
            _LOGGER.debug(
                "Repeater trial: %s asked, %s",
                log_text(device_id),
                "does not count"
                if answer is None
                else ", ".join(
                    f"{dbm} dBm {'repeater' if way else 'direct'}"
                    for way, dbm in answer
                )
                or "no answer",
            )
            if answer is None:
                continue
            count = trial["counts"][trial["day"] or 0].setdefault(
                device_id, {"asked": 0, "direct": [], "repeater": []}
            )
            count["asked"] += 1
            for way, dbm in answer:
                count["repeater" if way else "direct"].append(dbm)
        await self._async_save()

    async def _async_ask(
        self, coordinator: OpusGreenNetCoordinator, device_id: str
    ) -> list[tuple[int, int]] | None:
        """Ask once; return the answer, none at all, or None if it does not count.

        It does not count if the request did not go out or the gateway was away,
        because that says nothing about the device. Neither does an answer without
        the way it came or its strength.
        """
        answered = asyncio.Event()
        answer: list[tuple[int, int]] = []
        outages = coordinator.outages
        sent = incomplete = False

        def sending() -> bool:
            # What was heard while the request was waiting is no answer to it.
            nonlocal incomplete
            incomplete = False
            answer.clear()
            answered.clear()
            return True

        @callback
        def received(telegram: dict[str, Any]) -> None:
            nonlocal incomplete
            if telegram.get("deviceId") != device_id or answer:
                return
            reading = heard(telegram.get("telegramInfo"))
            if reading is None or reading[0] is None:
                incomplete = True
                return
            answer.append((reading[0], reading[1]))
            answered.set()

        stop = coordinator.async_listen_to_telegrams(received)
        try:
            async with asyncio.timeout(REQUEST_SECONDS):
                delivery = await coordinator.async_query_device_status(
                    device_id, still_needed=sending
                )
            if delivery is not CommandDelivery.SENT:
                _LOGGER.debug("Repeater trial: the request was not sent: %s", delivery)
                return None
            sent = True
            async with asyncio.timeout(ANSWER_SECONDS):
                await answered.wait()
        except HomeAssistantError as err:
            _LOGGER.debug(
                "Repeater trial: the request failed: %s", error_text(self.hass, err)
            )
            if not answer and (
                certainly_refused(err)
                or err.translation_key
                in ("gateway_unavailable", "request_cancelled", "request_timeout")
            ):
                return None
        except TimeoutError:
            if not answer and not sent:
                _LOGGER.debug("Repeater trial: the request did not go out in time")
                return None
        finally:
            stop()
        if not answer and (
            incomplete
            or not (coordinator.available and coordinator.listening)
            or coordinator.outages != outages
        ):
            _LOGGER.debug(
                "Repeater trial: %s",
                "an answer without its strength or way"
                if incomplete
                else "the connection to the gateway was interrupted",
            )
            return None
        return answer

    # -- config entry --------------------------------------------------------

    async def async_entry_removed(self, entry_id: str) -> None:
        """Forget the trial of a removed gateway."""
        if self.trial is None or self.trial["entry_id"] != entry_id:
            return
        if self.active:
            _LOGGER.warning(
                "The gateway was removed during a repeater trial. The repeater of "
                "OPUS device %s was set to %s before and is not set back",
                log_text(self.trial["device_id"]),
                log_text(self.trial["original"]),
            )
        self.trial = None
        self.async_stop()
        ir.async_delete_issue(self.hass, DOMAIN, ISSUE_NOT_RESTORED)
        await self._async_save()
