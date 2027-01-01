"""Measure how long a blind really travels, with the user watching it.

The user starts each run and taps when the blind has arrived. A travel time
that is stored too short ends a run early, so the time stored on the blind is
raised first and put back when the measuring ends without a new value. The
earlier values are saved on disk before anything is written: also a restart of
Home Assistant in between puts them back.

Only one blind is measured at a time. Every run ends by itself: the blind stops
after its raised time, and a stop command follows when nobody has tapped.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from itertools import count
from math import ceil
from time import monotonic
from typing import TYPE_CHECKING, Any, TypedDict

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.dispatcher import (
    async_dispatcher_connect,
    async_dispatcher_send,
)
from homeassistant.helpers.event import async_call_later

from ..const import (
    BECKER_BLIND_EEP,
    BLIND_TIME_EEPS,
    COVER_END_STOP_GRACE_SECONDS,
    DEFAULT_CHANNEL,
    DOMAIN,
    ISSUE_DATA_CONFIG_ENTRY_ID,
    KEY_MAX_HOLDING_TIME,
    KEY_VERTICAL_MOVEMENT_TIME,
    log_text,
    markdown_text,
)
from ..coordinator import (
    COVER_RUN_TARGET_TOLERANCE,
    SIGNAL_AVAILABILITY_UPDATE,
    SIGNAL_DEVICE_STATE_UPDATE,
    CommandDelivery,
)
from ..page_log import error_text
from ..stores import Store, async_set_aside
from ..travel_time import MAX_LOCAL_TRAVEL_SECONDS, async_store_travel_times
from ..write_access import setting_writes_allowed

if TYPE_CHECKING:
    from .. import OpusGreenNetConfigEntry
    from ..coordinator import OpusGreenNetCoordinator
    from ..enocean_device import EnOceanDevice

_LOGGER = logging.getLogger(__name__)

STORE_KEY = f"{DOMAIN}.blind_times"
ISSUE_NOT_RESTORED = "blind_times_not_restored"

TOP, BOTTOM = "top", "bottom"
UP, DOWN = "up", "down"
# Direction -> (where it starts, where it ends, OPUS position of the end).
RUNS = {UP: (BOTTOM, TOP, 0), DOWN: (TOP, BOTTOM, 100)}

# Added to the longer of both measured times. The tap comes a little late
# anyway; the blind adds about five seconds of its own at an end stop.
SURCHARGE_SECONDS = 0.5
# When a file that could not be written is tried once more.
SAVE_AGAIN_SECONDS = 600
# The OPUS app sets the maximum holding time this much above the travel time.
HOLDING_MARGIN_SECONDS = 3
# How much longer than the stored time a run may last while measuring.
MIN_EXTRA_SECONDS = 5
MAX_LIMIT_SECONDS = 300
# Nobody has tapped this long after the raised time: stop the blind.
STOP_AFTER_SECONDS = 10.0
# A tap this early is a second click on the button that started the run.
MIN_RUN_SECONDS = 2.0
# Sending took longer: the start of the run is not known well enough.
MAX_SEND_SECONDS = 1.5
STOP_ATTEMPTS = 3
# Nothing was done for so long: put the earlier values back.
IDLE_SECONDS = 600.0
RESTORE_DELAYS = (60.0, 300.0)


class Pending(TypedDict):
    """Values of a blind that still have to be put back."""

    entry_id: str
    device_id: str
    name: str
    original: dict[str, float]
    # What the measuring wrote. A value that is neither this nor the original
    # was set by somebody else and stays.
    written: dict[str, list[float]]


def _is_pending(item: object) -> bool:
    """Return whether an item of the file says what to put back on which blind."""

    def is_time(value: object) -> bool:
        return isinstance(value, int | float) and not isinstance(value, bool)

    if not isinstance(item, dict):
        return False
    original, written = item.get("original"), item.get("written")
    return (
        all(isinstance(item.get(key), str) for key in ("entry_id", "device_id", "name"))
        and isinstance(original, dict)
        and all(map(is_time, original.values()))
        and isinstance(written, dict)
        and all(
            isinstance(values, list) and all(map(is_time, values))
            for values in written.values()
        )
    )


class Phase(StrEnum):
    """What the session is doing."""

    EXTENDING = "extending"
    READY = "ready"
    RUNNING = "running"
    # Tapped, but the blind still counts down its raised time.
    SETTLING = "settling"
    STOPPING = "stopping"
    SAVING = "saving"
    RESTORING = "restoring"
    DONE = "done"


class MeasuringError(HomeAssistantError):
    """An action that is not possible now; the page has a text for the code."""

    def __init__(self, code: str) -> None:
        """Remember the code."""
        super().__init__(code)
        self.code = code


@dataclass(eq=False)
class Run:
    """One run of the blind."""

    direction: str
    # The blind starts at the opposite end, so the run covers the whole way.
    full: bool
    started: float
    sent: bool = False
    # When the gateway confirmed the command: the blind started before that.
    confirmed: float | None = None


class StopResult(StrEnum):
    """What became of a stop."""

    SENT = "sent"
    FAILED = "failed"
    # Home Assistant has sent the blind somewhere else since: a stop would end
    # that, and a blind that opens because of wind would stay in it.
    MOVED = "moved"


@dataclass(eq=False)
class Session:
    """The measuring of one blind."""

    number: int
    entry_id: str
    device_id: str
    channel: int
    name: str
    # The time is stored on the blind; otherwise in Home Assistant only.
    on_blind: bool
    limit: float
    old: dict[str, float]
    # What the blind got for measuring, and whether it may have lost that again.
    raised: dict[str, float] = field(default_factory=dict)
    lowered: bool = False
    # The motor reports its arrival, so a run can end without a tap.
    reports_arrival: bool = False
    phase: Phase = Phase.EXTENDING
    position: str | None = None
    run: Run | None = None
    measured: dict[str, float] = field(default_factory=dict)
    # Code of what the user should know about the last step, and the reason.
    notice: str | None = None
    # Number of the last command the measuring sent; None while a run is sent.
    command: int | None = None
    detail: str | None = None
    outcome: str | None = None
    # Somebody else changed a time meanwhile; that value was left alone.
    changed: bool = False
    # The earlier values were put back, or could not be.
    ended: asyncio.Event = field(default_factory=asyncio.Event)

    @property
    def new(self) -> dict[str, float] | None:
        """Return the values to store once both directions were measured."""
        if len(self.measured) < len(RUNS):
            return None
        longest = max(self.measured.values()) + SURCHARGE_SECONDS
        travel = ceil(round(longest * 10, 3)) / 10
        new = {KEY_VERTICAL_MOVEMENT_TIME: travel}
        if (holding := self.old.get(KEY_MAX_HOLDING_TIME)) is not None:
            new[KEY_MAX_HOLDING_TIME] = max(holding, holding_time_for(travel))
        return new


def holding_time_for(travel: float) -> float:
    """Return the shortest holding time that lets a run finish."""
    return float(ceil(travel) + HOLDING_MARGIN_SECONDS)


def _pending_key(entry_id: str, device_id: str) -> str:
    return f"{entry_id}|{device_id}"


def _issue_id(entry_id: str, device_id: str) -> str:
    return f"{ISSUE_NOT_RESTORED}_{entry_id}_{device_id}"


def _same(one: object, other: float) -> bool:
    """Compare as exactly as a written value is compared with the read one."""
    return isinstance(one, int | float) and abs(one - other) <= 0.005


def _is_becker(device: EnOceanDevice) -> bool:
    """Return whether this is a Becker motor.

    Such a motor has no travel time, so there is none to read, and it reports
    when it reaches its own end stop. Others report by a timer of their own.
    """
    return BECKER_BLIND_EEP in device.eep_names


def time_kind(device: EnOceanDevice, channel_id: int) -> str:
    """Return where the travel time of a blind is kept, or why it cannot be set."""
    if device.reported_travel_time(channel_id) is not None:
        if (
            channel_id == DEFAULT_CHANNEL
            and not BLIND_TIME_EEPS.isdisjoint(device.eep_names)
            and device.reports_setting(KEY_VERTICAL_MOVEMENT_TIME)
        ):
            return "blind"
        return "not_writable"
    channel = device.channels.get(channel_id)
    if (
        not BLIND_TIME_EEPS.isdisjoint(device.eep_names)
        and device.reports_setting(KEY_VERTICAL_MOVEMENT_TIME)
        and (channel is None or channel.vertical_movement_time is None)
        and not (_is_becker(device) and device.reported_settings is None)
    ):
        # The blind has the setting, only its value was not read yet.
        return "not_read"
    return "home_assistant"


class BlindTimes:
    """Own the measuring and the values that still have to be put back."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Start without a session."""
        self.hass = hass
        # Whether what a restart left was asked for and the tab was added.
        self.set_up = False
        self.session: Session | None = None
        self.pending: dict[str, Pending] = {}
        self._store: Store[dict[str, Pending]] = Store(hass, 1, STORE_KEY)
        self._listeners: set[Callable[[], None]] = set()
        self._timer: Callable[[], None] | None = None
        self._reports: Callable[[], None] | None = None
        self._numbers = count(1)
        self._restoring = asyncio.Lock()

    async def async_load(self) -> None:
        """Read what a restart left to be put back."""
        saved: object = await self._store.async_load()
        if saved is None:
            return
        found = saved if isinstance(saved, dict) else {}
        self.pending = {key: item for key, item in found.items() if _is_pending(item)}
        if len(self.pending) != len(found) or found is not saved:
            # Written by somebody else, or damaged: what is left still counts.
            await async_set_aside(self.hass, self._store)
            if self.pending:
                await self._store.async_save(self.pending)

    @property
    def measuring(self) -> bool:
        """Whether a blind is being measured: its stored times are raised then."""
        return self.session is not None and self.session.phase is not Phase.DONE

    def not_put_back(self, entry_id: str) -> dict[str, str]:
        """Return the blinds that may still have raised times: ID -> name."""
        return {
            pending["device_id"].upper(): pending["name"]
            for pending in self.pending.values()
            if pending["entry_id"] == entry_id
        }

    # -- the page ------------------------------------------------------------

    @callback
    def async_listen(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Call ``listener`` after every change; returns how to end that."""
        self._listeners.add(listener)
        return lambda: self._listeners.discard(listener)

    @callback
    def async_changed(self) -> None:
        """Tell every open page."""
        if (session := self.session) is not None:
            _LOGGER.debug(
                "Blind times: session %d %s channel=%d phase=%s position=%s "
                "measured=%s notice=%s outcome=%s",
                session.number,
                log_text(session.device_id),
                session.channel,
                session.phase,
                session.position,
                session.measured,
                session.notice,
                session.outcome,
            )
        for listener in list(self._listeners):
            listener()

    @callback
    def async_state(self) -> dict[str, Any]:
        """Return everything the page shows."""
        entries: list[OpusGreenNetConfigEntry] = self.hass.config_entries.async_entries(
            DOMAIN, include_ignore=False, include_disabled=False
        )
        blinds = [
            blind
            for entry in entries
            if entry.state is ConfigEntryState.LOADED
            for blind in self._blinds(entry)
        ]
        blinds.sort(key=lambda blind: (blind["name"].casefold(), blind["channel"]))
        return {
            "blinds": blinds,
            "starting": any(
                entry.state
                in (ConfigEntryState.NOT_LOADED, ConfigEntryState.SETUP_IN_PROGRESS)
                for entry in entries
            ),
            "pending": list(self.pending.values()),
            "session": self._session_state(),
            "max_limit": MAX_LIMIT_SECONDS,
        }

    @callback
    def async_signals(self) -> list[str]:
        """Return what tells that something of the blinds has changed."""
        signals: list[str] = []
        for entry in self.hass.config_entries.async_loaded_entries(DOMAIN):
            coordinator = entry.runtime_data.coordinator
            signals.append(f"{SIGNAL_AVAILABILITY_UPDATE}_{coordinator.eag_id}")
            signals += [
                f"{SIGNAL_DEVICE_STATE_UPDATE}_{coordinator.eag_id}_{device.device_id}"
                for device in coordinator.devices.values()
                if device.is_cover
            ]
        return signals

    def _blinds(self, entry: OpusGreenNetConfigEntry) -> list[dict[str, Any]]:
        coordinator = entry.runtime_data.coordinator
        blinds = []
        for device in coordinator.devices.values():
            if not device.is_cover:
                continue
            name, area = self._names(entry, device)
            for channel_id in range(device.channel_count):
                channel = device.channels.get(channel_id)
                kind = time_kind(device, channel_id)
                old = device.travel_time(channel_id)
                blinds.append(
                    {
                        "entry_id": entry.entry_id,
                        "device_id": device.device_id,
                        "channel": channel_id,
                        "channels": device.channel_count,
                        "name": name,
                        "room": area,
                        "kind": kind,
                        "travel": old,
                        "holding": channel.max_holding_time
                        if channel is not None and kind == "blind"
                        else None,
                        "slats": bool(channel and channel.rotation_time),
                        "limit": suggested_limit(old),
                        "problem": self._problem(entry, device, channel_id),
                    }
                )
        return blinds

    def _names(
        self, entry: OpusGreenNetConfigEntry, device: EnOceanDevice
    ) -> tuple[str, str]:
        registered = dr.async_get(self.hass).async_get_device_by_identifier(
            (DOMAIN, f"{entry.runtime_data.coordinator.eag_id}_{device.device_id}"),
            entry.entry_id,
        )
        name = (registered.name_by_user or registered.name) if registered else None
        area = (
            ar.async_get(self.hass).async_get_area(registered.area_id)
            if registered and registered.area_id
            else None
        )
        return name or device.friendly_id or device.device_id, area.name if area else ""

    def _problem(
        self, entry: OpusGreenNetConfigEntry, device: EnOceanDevice, channel_id: int
    ) -> str | None:
        """Return why a blind cannot be measured now, None if it can."""
        coordinator = entry.runtime_data.coordinator
        kind = time_kind(device, channel_id)
        if kind in ("not_writable", "not_read"):
            return kind
        if _pending_key(entry.entry_id, device.device_id) in self.pending:
            return "not_restored"
        if not coordinator.available or coordinator.device_deleted_on_gateway(
            device.device_id
        ):
            return "unavailable"
        if kind == "blind" and not setting_writes_allowed(entry):
            return "write_access"
        channel = device.channels.get(channel_id)
        if channel is not None and channel.locking_mode in ("block", "alarm"):
            return "blocked"
        return None

    def _session_state(self) -> dict[str, Any] | None:
        if (session := self.session) is None:
            return None
        run = session.run
        remaining = None
        if run is not None and session.phase is Phase.SETTLING:
            remaining = max(0.0, self._settled_at(session, run) - monotonic())
        return {
            "number": session.number,
            "entry_id": session.entry_id,
            "device_id": session.device_id,
            "channel": session.channel,
            "name": session.name,
            "on_blind": session.on_blind,
            "reports_arrival": session.reports_arrival,
            "limit": session.limit,
            "old": session.old,
            "new": session.new,
            "phase": session.phase,
            "position": session.position,
            "run": None
            if run is None
            else {
                "direction": run.direction,
                "full": run.full,
                "sent": run.sent,
                "elapsed": monotonic() - run.started,
            },
            "remaining": remaining,
            "measured": session.measured,
            "notice": session.notice,
            "detail": session.detail,
            "outcome": session.outcome,
            "changed": session.changed,
        }

    # -- steps ---------------------------------------------------------------

    async def async_start(
        self, entry_id: str, device_id: str, channel_id: int, limit: float
    ) -> None:
        """Begin with a blind and raise the time stored on it."""
        if self.measuring:
            raise MeasuringError("busy")
        # Only there once the pages are set up; it imports this package itself.
        from ..config_backup import DATA_MANAGER

        manager = self.hass.data.get(DATA_MANAGER)
        if manager is not None and manager.running:
            raise MeasuringError("backup_running")
        entry, coordinator = self._loaded(entry_id)
        device = coordinator.get_device(device_id)
        if (
            device is None
            or not device.is_cover
            or not 0 <= channel_id < device.channel_count
        ):
            raise MeasuringError("unavailable")
        if (problem := self._problem(entry, device, channel_id)) is not None:
            raise MeasuringError(problem)
        known = device.travel_time(channel_id)
        if limit < (known or 0) + MIN_EXTRA_SECONDS:
            raise MeasuringError("limit_too_short")
        on_blind = time_kind(device, channel_id) == "blind"
        session = self.session = Session(
            next(self._numbers),
            entry_id,
            device_id,
            channel_id,
            self._names(entry, device)[0],
            on_blind,
            limit,
            {} if known is None else {KEY_VERTICAL_MOVEMENT_TIME: known},
            reports_arrival=not on_blind and _is_becker(device),
        )
        self.async_changed()
        if session.on_blind:
            try:
                await self._async_extend(session, coordinator, device)
            except Exception as err:
                if session.phase is not Phase.EXTENDING:
                    return
                if not isinstance(err, HomeAssistantError | OSError):
                    _LOGGER.exception("Unexpected error while preparing a blind")
                code = err.code if isinstance(err, MeasuringError) else "extend_failed"
                await self._async_end(session, code, err)
                return
        if session.phase is Phase.EXTENDING:
            self._ready(session)

    async def _async_extend(
        self,
        session: Session,
        coordinator: OpusGreenNetCoordinator,
        device: EnOceanDevice,
    ) -> None:
        """Read the times from the blind, save them on disk, then raise them."""
        read_at = device.settings_read_at
        await coordinator.async_reread_device_settings(device.device_id)
        if device.settings_read_at == read_at:
            # Another read was going on or a write overlapped this one.
            raise MeasuringError("not_read")
        channel = device.get_or_create_channel(DEFAULT_CHANNEL)
        travel, holding = channel.vertical_movement_time, channel.max_holding_time
        if not travel:
            raise MeasuringError("not_read")
        session.old = {KEY_VERTICAL_MOVEMENT_TIME: travel}
        raised = {KEY_VERTICAL_MOVEMENT_TIME: session.limit}
        if holding is not None and device.reports_setting(KEY_MAX_HOLDING_TIME):
            session.old[KEY_MAX_HOLDING_TIME] = holding
            raised[KEY_MAX_HOLDING_TIME] = max(holding, holding_time_for(session.limit))
        if session.limit < travel + MIN_EXTRA_SECONDS:
            raise MeasuringError("limit_too_short")
        if session.phase is not Phase.EXTENDING:
            return
        session.raised = raised
        self.pending[_pending_key(session.entry_id, session.device_id)] = {
            "entry_id": session.entry_id,
            "device_id": session.device_id,
            "name": session.name,
            "original": dict(session.old),
            "written": {},
        }
        await self._async_write(session, coordinator, raised, Phase.EXTENDING)

    async def _async_write(
        self,
        session: Session,
        coordinator: OpusGreenNetCoordinator,
        times: dict[str, float],
        phase: Phase,
    ) -> None:
        """Write times to the blind, on record before and after.

        Nothing is written once the session has left ``phase``: then the
        earlier values are being put back or are back already.
        """
        key = _pending_key(session.entry_id, session.device_id)
        record = self.pending[key]
        written = record["written"]
        for name, value in times.items():
            written.setdefault(name, []).append(value)
        await self._store.async_save(self.pending)
        # A failed save is only logged (see stores.py), so look.
        disk: Store[dict[str, Pending]] = Store(self.hass, 1, STORE_KEY)
        saved = (await disk.async_load() or {}).get(key) == record

        def _still_wanted() -> None:
            if session.phase is not phase:
                raise MeasuringError("not_now")

        _still_wanted()
        if not saved:
            if phase is Phase.EXTENDING and not session.lowered:
                # Nothing was written to the blind yet.
                del self.pending[key]
            raise MeasuringError("disk")
        try:
            await coordinator.async_set_blind_times(
                session.device_id, times, before_write=_still_wanted
            )
        except HomeAssistantError as err:
            _LOGGER.debug(
                "Blind times: %s did not take %s: %s",
                log_text(session.device_id),
                times,
                error_text(self.hass, err),
            )
            # The blind can have stored another value than it was sent.
            device = coordinator.get_device(session.device_id)
            for name in times:
                value_now = device.setting_reading(name) if device else None
                if isinstance(value_now, int | float):
                    written[name].append(value_now)
            await self._store.async_save(self.pending)
            raise

    def _active(self, number: int, *phases: Phase) -> Session:
        """Return the session if the action belongs to it and is possible now."""
        session = self.session
        if session is None or session.number != number:
            raise MeasuringError("other_session")
        if session.phase not in phases:
            raise MeasuringError("not_now")
        return session

    def _loaded(
        self, entry_id: str
    ) -> tuple[OpusGreenNetConfigEntry, OpusGreenNetCoordinator]:
        entry: OpusGreenNetConfigEntry | None = (
            self.hass.config_entries.async_get_entry(entry_id)
        )
        if (
            entry is None
            or entry.domain != DOMAIN
            or entry.state
            not in (ConfigEntryState.LOADED, ConfigEntryState.UNLOAD_IN_PROGRESS)
        ):
            raise MeasuringError("unavailable")
        return entry, entry.runtime_data.coordinator

    @callback
    def _ready(self, session: Session, notice: str | None = None) -> None:
        """Wait for the user, but not forever."""
        self._clear_timer()
        session.run = None
        session.phase = Phase.READY
        session.notice = notice

        async def _idle(_now: datetime) -> None:
            if self.session is session and session.phase is Phase.READY:
                await self._async_end(session, "idle")

        self._timer = async_call_later(self.hass, IDLE_SECONDS, _idle)
        self.async_changed()

    @callback
    def _clear_timer(self) -> None:
        if self._timer is not None:
            self._timer()
            self._timer = None
        if self._reports is not None:
            self._reports()
            self._reports = None

    @callback
    def async_at(self, number: int, position: str) -> None:
        """Take the user's word that the blind is at an end already."""
        session = self._active(number, Phase.READY)
        session.position = position
        session.detail = None
        self._ready(session)

    async def async_again(self, number: int) -> None:
        """Drop both measured times and go on from where the blind is."""
        session = self._active(number, Phase.READY)
        session.measured.clear()
        if session.lowered:
            # A failed save can have left the new time on it: too short to measure.
            _, coordinator = self._loaded(session.entry_id)
            self._clear_timer()
            session.phase = Phase.EXTENDING
            session.notice = session.detail = None
            self.async_changed()
            try:
                await self._async_write(
                    session, coordinator, session.raised, Phase.EXTENDING
                )
            except (HomeAssistantError, OSError) as err:
                if session.phase is Phase.EXTENDING:
                    await self._async_end(session, "extend_failed", err)
                return
            session.lowered = False
            if session.phase is not Phase.EXTENDING:
                return
        if session.notice != "stop_failed":
            session.notice = session.detail = None
        self._ready(session, session.notice)

    async def async_run(self, number: int, direction: str) -> None:
        """Move the blind to an end."""
        session = self._active(number, Phase.READY)
        _, coordinator = self._loaded(session.entry_id)
        start, _, target = RUNS[direction]
        self._clear_timer()
        run = Run(direction, session.position == start, monotonic())
        session.run = run
        session.phase = Phase.RUNNING
        session.position = session.notice = session.detail = None
        # A long read or write must not keep a stop waiting.
        coordinator.async_commands_only(True)
        self.async_changed()
        error: HomeAssistantError | None = None
        delivery: CommandDelivery | None = None
        before = self._last_command(session, coordinator)
        session.command = None
        sent = False

        def _sending() -> bool:
            nonlocal sent
            sent = True
            return True

        try:
            delivery = await coordinator.async_set_cover_position(
                session.device_id, target, session.channel, still_needed=_sending
            )
        except HomeAssistantError as err:
            error = err
            _LOGGER.debug(
                "Blind times: the run was not sent: %s", error_text(self.hass, err)
            )
        finally:
            # Nothing else gets the radio before this.
            session.command = (
                self._last_command(session, coordinator) if sent else before
            )
        if session.run is not run:
            # Stopped or cancelled in the meantime; the stop went out after this.
            return
        if delivery is not CommandDelivery.SENT:
            # The blind may have got the command all the same.
            await self._async_stop(session, "run_failed")
            session.detail = str(error) if error else None
            self.async_changed()
            return
        run.confirmed = monotonic()
        if run.confirmed - run.started > MAX_SEND_SECONDS:
            run.full = False
            session.notice = "sent_late"
        run.sent = True

        async def _too_long(_now: datetime) -> None:
            if session.run is run and session.phase is Phase.RUNNING:
                await self._async_stop(session, "no_tap")

        self._timer = async_call_later(
            self.hass, session.limit + STOP_AFTER_SECONDS, _too_long
        )
        if session.reports_arrival:
            self._listen_for_arrival(session, run, coordinator)
        self.async_changed()

    @callback
    def _listen_for_arrival(
        self, session: Session, run: Run, coordinator: OpusGreenNetCoordinator
    ) -> None:
        """End a run when the motor itself reports that it has arrived.

        The coordinator times such a run and drops it if somebody asked for the
        status on the way: the answer names the target long before the blind is
        there. Then the user's tap counts.
        """
        start = RUNS[DOWN if run.direction == UP else UP][2]

        @callback
        def _reported(_device: EnOceanDevice) -> None:
            if session.run is not run or session.phase is not Phase.RUNNING:
                return
            timed = coordinator.last_cover_runs.get(
                (session.device_id, session.channel)
            )
            if (
                timed is None
                or timed.seconds is None
                or timed.target != RUNS[run.direction][2]
                or run.confirmed is None
                # Another controller has moved the blind since.
                or not run.started <= timed.started_at <= run.confirmed
                # No blind is that fast. It may still be moving.
                or timed.seconds < MIN_RUN_SECONDS
            ):
                return
            if (
                run.full
                and timed.start_position is not None
                and abs(timed.start_position - start) > COVER_RUN_TARGET_TOLERANCE
            ):
                run.full = False
                session.notice = "not_full"
            self._arrived(session, run, timed.seconds)

        self._reports = async_dispatcher_connect(
            self.hass,
            f"{SIGNAL_DEVICE_STATE_UPDATE}_{coordinator.eag_id}_{session.device_id}",
            _reported,
        )

    def _settled_at(self, session: Session, run: Run) -> float:
        """Return when the blind has ended the run by its own clock."""
        started = run.started if run.confirmed is None else run.confirmed
        return started + session.limit + COVER_END_STOP_GRACE_SECONDS

    @callback
    def async_arrived(self, number: int) -> None:
        """Note that the user saw the blind arrive."""
        now = monotonic()
        session = self._active(number, Phase.RUNNING)
        run = session.run
        if run is None or not run.sent:
            raise MeasuringError("not_now")
        if now - run.started < MIN_RUN_SECONDS:
            raise MeasuringError("too_early")
        self._arrived(session, run, now - run.started)

    @callback
    def _arrived(self, session: Session, run: Run, seconds: float) -> None:
        """Take the time of a run that has reached its end."""
        self._clear_timer()
        if run.full:
            session.measured[run.direction] = round(seconds, 2)
        session.position = RUNS[run.direction][1]
        late = session.notice
        if not session.on_blind:
            self._commands_only_off(session)
            self._ready(session, late)
            return
        # The blind believes it is still on its way. Left alone it ends the run
        # at the target and knows its position again; a stop would leave it with
        # a wrong one and cut the next run short.
        session.phase = Phase.SETTLING

        @callback
        def _settled(_now: datetime) -> None:
            if session.run is run and session.phase is Phase.SETTLING:
                self._commands_only_off(session)
                self._ready(session, late)

        self._timer = async_call_later(
            self.hass, max(0.0, self._settled_at(session, run) - monotonic()), _settled
        )
        self.async_changed()

    @callback
    def _commands_only_off(self, session: Session) -> None:
        try:
            _, coordinator = self._loaded(session.entry_id)
        except MeasuringError:
            return
        coordinator.async_commands_only(False)

    async def async_stop(self, number: int) -> None:
        """Stop the blind; the measuring goes on from an unknown position."""
        session = self.session
        if session is None or session.number != number:
            raise MeasuringError("other_session")
        if session.phase in (Phase.READY, Phase.RUNNING, Phase.SETTLING):
            await self._async_stop(session, "stopped")
        elif session.phase is not Phase.STOPPING:
            # The time is just being written. The blind stands still then, but
            # somebody may have moved it with a wall switch.
            await self._async_send_stop(session, by_user=True)

    async def _async_stop(self, session: Session, notice: str) -> None:
        """Stop the blind and wait for the user again."""
        self._clear_timer()
        session.run = None
        session.position = None
        session.phase = Phase.STOPPING
        self.async_changed()
        result = await self._async_send_stop(session, by_user=notice == "stopped")
        if session.phase is Phase.STOPPING:
            self._ready(
                session,
                {StopResult.FAILED: "stop_failed", StopResult.MOVED: "moved"}.get(
                    result, notice
                ),
            )

    def _last_command(
        self, session: Session, coordinator: OpusGreenNetCoordinator
    ) -> int:
        """Return the number of the last command for the blind."""
        return coordinator.last_command(session.device_id, session.channel)[0]

    async def _async_send_stop(
        self, session: Session, *, by_user: bool = False
    ) -> StopResult:
        """Send the stop command, again if it was not acknowledged.

        It is not repeated once the user has started another run. Only a stop
        somebody pressed ends what was not started here.
        """
        try:
            _, coordinator = self._loaded(session.entry_id)
        except MeasuringError:
            return StopResult.FAILED
        sent = moved = False

        def _own_run() -> bool:
            """Tell right before the sending, when a run that waited is through."""
            nonlocal sent, moved
            moved = self._last_command(session, coordinator) != session.command
            sent = by_user or not moved
            return sent

        try:
            for _ in range(STOP_ATTEMPTS):
                if session.run is not None:
                    return StopResult.FAILED
                if session.command is not None and not _own_run():
                    return StopResult.MOVED
                sent = False
                try:
                    delivery = await coordinator.async_stop_cover(
                        session.device_id, session.channel, still_needed=_own_run
                    )
                except HomeAssistantError as err:
                    if moved and not by_user:
                        return StopResult.MOVED
                    session.detail = str(err)
                    _LOGGER.debug(
                        "Blind times: the stop was not sent: %s",
                        error_text(self.hass, err),
                    )
                    continue
                finally:
                    if sent:
                        session.command = self._last_command(session, coordinator)
                if delivery is CommandDelivery.SENT:
                    session.detail = None
                    return StopResult.SENT
        finally:
            if session.run is None:
                coordinator.async_commands_only(False)
        _LOGGER.warning(
            "OPUS blind %s did not confirm a stop", log_text(session.device_id)
        )
        return StopResult.FAILED

    async def async_save(self, number: int) -> None:
        """Store the measured time."""
        session = self._active(number, Phase.READY)
        if (new := session.new) is None:
            raise MeasuringError("not_now")
        entry, coordinator = self._loaded(session.entry_id)
        self._clear_timer()
        session.phase = Phase.SAVING
        session.notice = session.detail = None
        self.async_changed()
        try:
            if session.on_blind:
                session.lowered = True
                await self._async_write(session, coordinator, new, Phase.SAVING)
                if session.phase is not Phase.SAVING:
                    # Interrupted: the earlier values are being put back.
                    return
                session.outcome = "saved"
                session.phase = Phase.DONE
                await self._async_forget(
                    _pending_key(session.entry_id, session.device_id)
                )
            else:
                device = coordinator.get_device(session.device_id)
                if device is None:
                    raise MeasuringError("unavailable")
                times = dict(device.local_travel_times)
                times[session.channel] = min(
                    new[KEY_VERTICAL_MOVEMENT_TIME], MAX_LOCAL_TRAVEL_SECONDS
                )
                device.local_travel_times = times
                async_store_travel_times(self.hass, entry, session.device_id, times)
                # The number of the device shows it as well.
                async_dispatcher_send(
                    self.hass,
                    f"{SIGNAL_DEVICE_STATE_UPDATE}_{coordinator.eag_id}"
                    f"_{device.device_id}",
                    device,
                )
        except Exception as err:
            if not isinstance(err, HomeAssistantError | OSError):
                _LOGGER.exception("Unexpected error while saving a travel time")
            if session.phase is Phase.SAVING:
                session.detail = str(err)
                self._ready(session, "save_failed")
            return
        session.outcome = "saved"
        session.phase = Phase.DONE
        self.async_changed()

    async def async_cancel(self, number: int) -> None:
        """End without a new value."""
        session = self.session
        if session is None or session.number != number:
            raise MeasuringError("other_session")
        if session.phase in (Phase.EXTENDING, Phase.SAVING, Phase.RESTORING):
            raise MeasuringError("not_now")
        if session.phase is Phase.DONE:
            self.session = None
            self.async_changed()
            return
        await self._async_end(session, "cancelled")

    async def _async_end(
        self, session: Session, outcome: str, error: Exception | None = None
    ) -> None:
        """Stop a run and put the earlier values back."""
        self._clear_timer()
        moving = (
            session.phase in (Phase.RUNNING, Phase.SETTLING, Phase.STOPPING)
            or session.notice == "stop_failed"
        )
        session.run = None
        session.notice = None
        session.phase = Phase.RESTORING
        self.async_changed()
        failed = moving and await self._async_send_stop(session) is StopResult.FAILED
        session.notice = "stop_failed" if failed else None
        if error is not None:
            _LOGGER.debug("Blind times: ended by %s", error_text(self.hass, error))
        if error is not None and not isinstance(error, MeasuringError):
            session.detail = str(error)
        key = _pending_key(session.entry_id, session.device_id)
        try:
            if not await self._async_restore(key):
                self._restore_later(session.entry_id)
        finally:
            session.outcome = outcome
            session.phase = Phase.DONE
            session.ended.set()
        self.async_changed()

    # -- putting the earlier values back -------------------------------------

    async def _async_forget(self, key: str) -> None:
        """Nothing is left to be put back for this blind."""
        if (pending := self.pending.pop(key, None)) is None:
            return
        ir.async_delete_issue(
            self.hass, DOMAIN, _issue_id(pending["entry_id"], pending["device_id"])
        )
        await self._store.async_save(self.pending)
        # A failed save is only logged (see stores.py), so look. Else a restart
        # would put the earlier values back.
        disk: Store[dict[str, Pending]] = Store(self.hass, 1, STORE_KEY)
        try:
            kept = key in (await disk.async_load() or {})
        except HomeAssistantError, OSError:
            # Nothing is wrong with the blind; storing it once more does no harm.
            kept = True
        if kept and key not in self.pending:
            self._store.async_delay_save(lambda: self.pending, SAVE_AGAIN_SECONDS)

    async def async_forget(self, entry_id: str, device_id: str) -> None:
        """Give up putting the earlier values back, on the user's request."""
        session = self.session
        if session is not None and session.phase is not Phase.DONE:
            raise MeasuringError("busy")
        # An attempt that is running would write the earlier values all the same.
        async with self._restoring:
            await self._async_forget(_pending_key(entry_id, device_id))
        self.async_changed()

    async def async_restore(self, entry_id: str, device_id: str) -> None:
        """Try again to put the earlier values back, on the user's request."""
        session = self.session
        if session is not None and session.phase is not Phase.DONE:
            raise MeasuringError("busy")
        restored = await self._async_restore(_pending_key(entry_id, device_id))
        self.async_changed()
        if not restored:
            raise MeasuringError("restore_failed")

    async def _async_restore(self, key: str) -> bool:
        """Write the earlier values; return whether nothing is left to do."""
        async with self._restoring:
            if (pending := self.pending.get(key)) is None:
                return True
            values: dict[str, float] = {}
            sent = False
            try:
                _, coordinator = self._loaded(pending["entry_id"])
                device = coordinator.get_device(pending["device_id"])
                if device is None:
                    raise MeasuringError("unavailable")
                values = self._to_put_back(pending, device)
                if len(values) < len(pending["original"]):
                    # Changed by somebody else, or only an old value from the
                    # gateway's device list: the blind itself decides.
                    read_at = device.settings_read_at
                    await coordinator.async_reread_device_settings(device.device_id)
                    if device.settings_read_at == read_at:
                        raise MeasuringError("not_read")
                    values = self._to_put_back(pending, device)
                    session = self.session
                    if (
                        len(values) < len(pending["original"])
                        and session is not None
                        and _pending_key(session.entry_id, session.device_id) == key
                    ):
                        session.changed = True
                        session.notice = session.notice or "changed"
                _LOGGER.debug(
                    "Blind times: %s gets back %s",
                    log_text(pending["device_id"]),
                    values or "nothing",
                )
                if values:
                    sent = True
                    await coordinator.async_set_blind_times(
                        pending["device_id"], values
                    )
                await self._async_forget(key)
            except (HomeAssistantError, OSError) as err:
                if sent:
                    await self._async_note_readings(pending, values)
                _LOGGER.warning(
                    "The travel time of OPUS blind %s could not be put back: %s",
                    log_text(pending["device_id"]),
                    error_text(self.hass, err),
                )
                self._raise_issue(pending)
                return False
            return True

    async def _async_note_readings(
        self, pending: Pending, names: Iterable[str]
    ) -> None:
        """Keep what the blind shows after a failed write as written by us.

        The blind can have stored another value than it was sent. Without this
        the next attempt would take that value for somebody else's.
        """
        try:
            _, coordinator = self._loaded(pending["entry_id"])
        except MeasuringError:
            return
        device = coordinator.get_device(pending["device_id"])
        added = False
        for name in names:
            now = device.setting_reading(name) if device else None
            known = pending["written"].setdefault(name, [])
            if isinstance(now, int | float) and not any(_same(now, v) for v in known):
                known.append(now)
                added = True
        if added:
            await self._store.async_save(self.pending)

    def _to_put_back(self, pending: Pending, device: EnOceanDevice) -> dict[str, float]:
        """Return the earlier values, without those somebody else has changed."""
        values = {}
        for name, value in pending["original"].items():
            now = device.setting_reading(name)
            known = (value, *pending["written"].get(name, ()))
            if now is None or any(_same(now, one) for one in known):
                values[name] = value
        return values

    @callback
    def _raise_issue(self, pending: Pending) -> None:
        original = pending["original"]
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            _issue_id(pending["entry_id"], pending["device_id"]),
            data={ISSUE_DATA_CONFIG_ENTRY_ID: pending["entry_id"]},
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_NOT_RESTORED,
            translation_placeholders={
                "name": markdown_text(pending["name"]),
                "travel": str(original[KEY_VERTICAL_MOVEMENT_TIME]),
                "holding": str(original.get(KEY_MAX_HOLDING_TIME, "-")),
            },
        )

    @callback
    def _restore_later(self, entry_id: str) -> None:
        """Try twice more; after that the page and the notice remain."""
        entry = self.hass.config_entries.async_get_entry(entry_id)
        if entry is None or entry.state is not ConfigEntryState.LOADED:
            return
        entry.async_create_background_task(
            self.hass,
            self._async_restore_all(entry_id, RESTORE_DELAYS),
            f"{DOMAIN} blind times",
        )

    async def _async_restore_all(
        self, entry_id: str, delays: tuple[float, ...]
    ) -> None:
        for delay in delays:
            await asyncio.sleep(delay)
            open_ = [
                key
                for key, pending in self.pending.items()
                if pending["entry_id"] == entry_id and not self._in_use(pending)
            ]
            if not open_:
                return
            for key in open_:
                await self._async_restore(key)
            self.async_changed()

    def _in_use(self, pending: Pending) -> bool:
        """Return whether the running session still needs the raised values."""
        session = self.session
        return (
            session is not None
            and session.phase is not Phase.DONE
            and session.entry_id == pending["entry_id"]
            and session.device_id == pending["device_id"]
        )

    # -- config entry and Home Assistant -------------------------------------

    @callback
    def async_entry_loaded(self, entry: OpusGreenNetConfigEntry) -> None:
        """Put back what an interrupted measuring left on a blind."""
        if any(p["entry_id"] == entry.entry_id for p in self.pending.values()):
            entry.async_create_background_task(
                self.hass,
                self._async_restore_loaded(entry),
                f"{DOMAIN} blind times",
            )

    async def _async_restore_loaded(self, entry: OpusGreenNetConfigEntry) -> None:
        """Wait for the end of the setup; before it nothing can be sent."""
        changed = asyncio.Event()
        end = entry.async_on_state_change(changed.set)
        try:
            while entry.state is ConfigEntryState.SETUP_IN_PROGRESS:
                await changed.wait()
                changed.clear()
        finally:
            end()
        await self._async_restore_all(entry.entry_id, (0.0, *RESTORE_DELAYS))

    async def async_end_session(self, entry_id: str | None = None) -> None:
        """End a session because its gateway or Home Assistant goes down.

        What cannot be put back in time is put back at the next start.
        """
        session = self.session
        if (
            session is None
            or session.phase is Phase.DONE
            or entry_id not in (None, session.entry_id)
        ):
            return
        try:
            # Home Assistant gives its shutdown jobs 20 seconds.
            async with asyncio.timeout(15):
                if session.phase is Phase.RESTORING:
                    await session.ended.wait()
                else:
                    await self._async_end(session, "interrupted")
        except TimeoutError:
            if session.outcome is None:
                # Not ended by another task in the meantime.
                session.outcome = "interrupted"
            session.phase = Phase.DONE
            session.ended.set()
            self.async_changed()

    async def async_entry_removed(self, entry_id: str) -> None:
        """Forget what belongs to a removed gateway."""
        for key, pending in list(self.pending.items()):
            if pending["entry_id"] == entry_id:
                await self._async_forget(key)


def suggested_limit(travel: float | None) -> int:
    """Return how long a run may take while measuring: clearly longer than now."""
    if travel is None:
        return 90
    return min(MAX_LIMIT_SECONDS, ceil(max(travel * 1.5, travel + 20)))
