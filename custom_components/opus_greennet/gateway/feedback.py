"""What a command should have done, until the device reports what it did.

Estimates never replace a report: each one ends with the report of its own
channel and field, or expires. Nothing here sends a command, and a check asks
for the status only.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable, Coroutine, Sequence
from dataclasses import dataclass
from datetime import datetime
from time import monotonic

from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_call_later

from .. import protocol
from ..const import (
    COVER_END_STOP_GRACE_SECONDS,
    COVER_MOVEMENT_GRACE_SECONDS,
    COVER_RECONCILIATION_DELAYS,
    DOMAIN,
    KEY_DIMMER,
    KEY_POSITION,
    KEY_REPOSITIONING,
    KEY_STOP,
    KEY_SWITCH,
    log_eurid,
    log_text,
)
from ..enocean_device import EnOceanDevice
from ..wire import WireFunction
from .cover_runs import REFERENCE_RUN_ENDS, CoverRunTimer
from .errors import SUPERSEDED
from .radio_journal import RadioJournal

_LOGGER = logging.getLogger(__name__)

OUTBOUND_STATE_RECONCILIATION_DELAYS = (5.0, 20.0)
# Give the second radio status check time to return before withdrawing an
# unconfirmed on/off or dimmer estimate.
SWITCH_ESTIMATE_TIMEOUT = 30.0
DIM_ESTIMATE_TIMEOUT = 30.0
# The same for a cover position, counted from the end of the travel estimate.
COVER_ESTIMATE_TIMEOUT = 30.0
# Without a configured travel time the end of the run is unknown: a full run
# must be able to finish and report first.
COVER_ESTIMATE_TIMEOUT_UNKNOWN_TRAVEL = 120.0


@dataclass
class CoverMovement:
    """One channel's replaceable travel estimate and cancellation handle."""

    start_position: float | None
    target: int
    started_at: float
    travel: float
    cancel: Callable[[], None] | None = None
    accepted: bool = True
    elapsed: bool = False
    # End position a reference run drives to first.
    via: int | None = None

    def position_at(self, now: float) -> float | None:
        """Return the estimated position, None without a known start."""
        if self.start_position is None:
            return None
        via = self.target if self.via is None else self.via
        first_leg = abs(via - self.start_position)
        distance = first_leg + abs(self.target - via)
        progress = min(1.0, max(0.0, (now - self.started_at) / self.travel))
        covered = progress * distance
        if covered < first_leg:
            return self.start_position + (via - self.start_position) * (
                covered / first_leg
            )
        if self.target == via:
            return self.target
        return via + (self.target - via) * (
            (covered - first_leg) / abs(self.target - via)
        )

    @property
    def grace(self) -> float:
        """Return the extra seconds allowed after the estimated travel."""
        if self.target in (0, 100):
            return COVER_END_STOP_GRACE_SECONDS
        return COVER_MOVEMENT_GRACE_SECONDS

    @property
    def ends_at(self) -> float:
        """Return the monotonic time at which the movement is over."""
        return self.started_at + self.travel + self.grace


@dataclass(slots=True)
class _StoppedRun:
    """What a stop ended that has not been acknowledged yet."""

    movement: CoverMovement | None = None
    # The fields whose status checks were cancelled.
    fields: frozenset[str] = frozenset()


class CommandFeedback:
    """Own the estimates of commands and the checks that follow them."""

    def __init__(
        self,
        hass: HomeAssistant,
        eag_id: str,
        journal: RadioJournal,
        runs: CoverRunTimer,
        *,
        get_device: Callable[[str], EnOceanDevice | None],
        is_available: Callable[[], bool],
        show: Callable[[EnOceanDevice], None],
        query_status: Callable[[str, int, Callable[[], bool]], Awaitable[object]],
        on_goals_changed: Callable[[], None],
        on_command_answer: Callable[[str, int, bool], None],
    ) -> None:
        """Initialize without an estimate.

        ``is_available`` tells whether the gateway answers. ``show`` tells the
        entities of a device. ``query_status`` asks a channel for its status
        when nothing else waits for the radio, unless the function it gets
        returns False right before sending.

        ``on_goals_changed`` is called when a blind starts for a position or
        its movement is over. ``on_command_answer`` is called with True when a
        device reported after a command, and with False when it did not until
        the estimate was withdrawn.
        """
        self._hass = hass
        self._eag_id = eag_id
        self._journal = journal
        self._runs = runs
        self._get_device = get_device
        self._is_available = is_available
        self._show = show
        self._query_status = query_status
        self._on_goals_changed = on_goals_changed
        self._on_command_answer = on_command_answer
        self._cover_movements: dict[tuple[str, int], CoverMovement] = {}
        self._stopped_runs: dict[tuple[str, int], _StoppedRun] = {}
        # Origin and value of each cover position at the moment the integration
        # set it (diagnostics only). A position that differs from the recorded
        # value was written by an entity estimate.
        self._position_origins: dict[tuple[str, int], tuple[str, int]] = {}
        self._pending_reconciliation_queries: dict[
            tuple[str, int], list[Callable[[], None]]
        ] = {}
        self._pending_reconciliation_fields: dict[tuple[str, int], set[str]] = {}
        # A failed status request can stop further checks while the estimate
        # still needs to expire.
        self._switch_estimate_timeouts: dict[tuple[str, int], Callable[[], None]] = {}
        self._dim_estimate_timeouts: dict[tuple[str, int], Callable[[], None]] = {}
        self._cover_estimate_timeouts: dict[tuple[str, int], Callable[[], None]] = {}
        self._feedback_revisions: dict[tuple[str, int, str], int] = {}
        self._reconciling: set[tuple[str, int]] = set()
        # Channels whose delayed status check is still wanted. A queued
        # background check is sent only while its channel is listed here;
        # feedback or a newer command removes it before the request is sent.
        self._reconcile_needed: set[tuple[str, int]] = set()
        self._tasks: set[asyncio.Task[None]] = set()

    def diagnostics(self) -> dict[str, object]:
        """Return counts of what this part holds: no identifier, no request."""
        return {
            "cover_movements": len(self._cover_movements),
            "switch_estimates": len(self._switch_estimate_timeouts),
            "dim_estimates": len(self._dim_estimate_timeouts),
            "cover_estimates": len(self._cover_estimate_timeouts),
            "channels_with_checks": len(self._pending_reconciliation_queries),
            "checks_waiting_for_the_radio": len(self._reconcile_needed),
            "checks_running": len(self._reconciling),
        }

    def close(self) -> None:
        """Drop every estimate and check, for unloading."""
        self.drop_estimates()
        for task in self._tasks:
            task.cancel()

    async def async_close(self) -> None:
        """Close, and wait until every check has ended."""
        self.close()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
            self._tasks.clear()

    def forget(self, device_id: str) -> None:
        """Drop everything about a device."""
        self.cancel(device_id)
        for key in [key for key in self._position_origins if key[0] == device_id]:
            del self._position_origins[key]

    def revision(self, device_id: str, channel_id: int, field: str) -> int:
        """Return a counter that changes with every device report of a field."""
        return self._feedback_revisions.get((device_id, channel_id, field), 0)

    def accept_movement(
        self, device_id: str, channel_id: int, movement: CoverMovement
    ) -> None:
        """Let a movement end at its target: the gateway took the command."""
        movement.accepted = True
        if movement.elapsed:
            self._finish_movement(device_id, channel_id, movement)

    def withdraw_movement(
        self, device_id: str, channel_id: int, movement: CoverMovement
    ) -> bool:
        """End a movement whose command did not go out, unless a newer one runs."""
        if self._cover_movements.get((device_id, channel_id)) is not movement:
            return False
        self.end_movement(device_id, channel_id)
        return True

    @callback
    def drop_estimates(self) -> None:
        """Drop estimates and delayed checks that assume a working gateway."""
        self._stopped_runs.clear()
        for device_id, channel_id in list(self._cover_movements):
            self.end_movement(device_id, channel_id, notify=False)
        for device_id, channel_id in list(self._pending_reconciliation_queries):
            self.cancel_checks(device_id, channel_id)
        for key in list(self._switch_estimate_timeouts):
            self._clear_switch_estimate(key, notify=False)
        for key in list(self._dim_estimate_timeouts):
            self._clear_dim_estimate(key, notify=False)
        for key in list(self._cover_estimate_timeouts):
            self._clear_cover_estimate(key, notify=False)
        self._reconcile_needed.clear()

    def cancel(self, device_id: str) -> None:
        """Drop the estimates of a device and everything that waits for its reports."""
        for stopped_key in [key for key in self._stopped_runs if key[0] == device_id]:
            del self._stopped_runs[stopped_key]
        for did, channel_id in list(self._cover_movements):
            if did == device_id:
                self.end_movement(did, channel_id, notify=False)
        self.cancel_checks(device_id)
        for switch_key in list(self._switch_estimate_timeouts):
            if switch_key[0] == device_id:
                self._cancel_switch_estimate_timeout(switch_key)
        for dim_key in list(self._dim_estimate_timeouts):
            if dim_key[0] == device_id:
                self._cancel_dim_estimate_timeout(dim_key)
        for cover_key in list(self._cover_estimate_timeouts):
            if cover_key[0] == device_id:
                self._cancel_cover_estimate_timeout(cover_key)
        for key in list(self._feedback_revisions):
            if key[0] == device_id:
                self._feedback_revisions.pop(key)

    @property
    def goals(self) -> dict[tuple[str, int], int]:
        """Return how far open (100 = fully) each moving blind is to be, by channel."""
        return {
            key: 100 - movement.target
            for key, movement in self._cover_movements.items()
        }

    @callback
    def note_position(
        self, device: EnOceanDevice, functions: Sequence[WireFunction], origin: str
    ) -> None:
        """Record the origin of every position in ``functions``.

        A numeric position records its origin. ``unknown`` keeps the last
        known position (``EnOceanDevice.update_from_telegram``) and so its
        origin as well. Diagnostics only.
        """
        default = protocol.channel_from_functions(functions)
        for function in functions:
            if function.get("key") != KEY_POSITION:
                continue
            if (
                EnOceanDevice._parse_number(
                    function.get("value"), minimum=0, maximum=100
                )
                is None
            ):
                continue
            channel_id = protocol.function_channel(function, default)
            channel = (
                device.channels.get(channel_id) if channel_id is not None else None
            )
            if channel_id is None or channel is None or channel.position is None:
                continue
            self._position_origins[(device.device_id, channel_id)] = (
                origin,
                channel.position,
            )

    def position_origin(self, device_id: str, channel_id: int) -> str | None:
        """Return where a channel's current position came from (diagnostics).

        ``device list`` (a snapshot), ``reported`` (device report),
        ``assumed`` (end of a travel estimate), ``restored`` (last reported
        position after an unconfirmed command) or ``estimated``
        (acknowledged command or a foreign command telegram). None without a
        position. Never used for state, timers or queries.
        """
        device = self._get_device(device_id)
        channel = device.channels.get(channel_id) if device is not None else None
        if channel is None or channel.position is None:
            return None
        recorded = self._position_origins.get((device_id, channel_id))
        if recorded is None or recorded[1] != channel.position:
            return "estimated"
        return recorded[0]

    def end_movement(
        self, device_id: str, channel_id: int, *, notify: bool = True
    ) -> None:
        """Drop the movement of a blind; ``notify`` tells its entities."""
        movement = self._cover_movements.pop((device_id, channel_id), None)
        if movement is None:
            return
        self._on_goals_changed()
        if movement.cancel is not None:
            movement.cancel()
        if (device := self._get_device(device_id)) is not None:
            device.get_or_create_channel(channel_id).movement = None
            if notify:
                self._show(device)

    def stop_movement(self, device_id: str, channel_id: int) -> None:
        """End a movement at its estimated position until the blind reports.

        The last reported position is where the run started. Showing it again
        would, for example, report a blind stopped on its way up as closed.
        """
        self._runs.stopped(device_id, channel_id)
        movement = self._cover_movements.get((device_id, channel_id))
        device = self._get_device(device_id)
        if movement is None or device is None:
            return
        position = movement.position_at(monotonic())
        self.end_movement(device_id, channel_id, notify=False)
        if position is not None:
            channel = device.get_or_create_channel(channel_id)
            device.set_cover_estimate(channel, round(position))
            channel.state_revision += 1
            # Without an acknowledged command nothing else ends the estimate.
            if (device_id, channel_id) not in self._cover_estimate_timeouts:
                self._schedule_cover_estimate_timeout((device_id, channel_id))
        self._show(device)

    def prepare_stop(self, device_id: str, channel_id: int) -> None:
        """Show a blind as stopped before the gateway has taken the stop.

        ``stop_failed`` brings back what this ends, ``stop_accepted`` does not.
        """
        key = (device_id, channel_id)
        run = self._stopped_runs.setdefault(key, _StoppedRun())
        run.movement = self._cover_movements.get(key) or run.movement
        run.fields |= self._pending_reconciliation_fields.get(key, frozenset())
        self.stop_movement(device_id, channel_id)
        self.cancel_checks(device_id, channel_id)

    def stop_accepted(self, device_id: str, channel_id: int) -> None:
        """Forget what a stop ended: the gateway took it."""
        self._stopped_runs.pop((device_id, channel_id), None)

    def stop_failed(self, device_id: str, channel_id: int) -> None:
        """Watch the run again that a failed stop may not have ended.

        The blind can go on to its target. Without the checks a lost report
        would leave it where it was at the stop.
        """
        run = self._stopped_runs.pop((device_id, channel_id), None)
        device = self._get_device(device_id)
        if run is None or device is None or not self._is_available():
            return
        if (stopped := run.movement) is not None and stopped.accepted:
            movement = self._start_movement(
                device, channel_id, stopped.target, stopped.via
            )
            if movement is not None:
                run.fields |= {KEY_POSITION}
        if run.fields:
            self.expect(device_id, channel_id, fields=set(run.fields))

    def _start_movement(
        self,
        device: EnOceanDevice,
        channel_id: int,
        target: int,
        via: int | None = None,
    ) -> CoverMovement | None:
        # Not created here: the entity's estimate of a blind without a travel
        # time only applies while the channel is the one it saw before.
        known = device.channels.get(channel_id)
        key = (device.device_id, channel_id)
        self._stopped_runs.pop(key, None)
        previous = self._cover_movements.get(key)
        if previous is not None and previous.target == target and previous.via == via:
            # An outbound echo must not extend the same movement's deadline.
            # A repeated local request must also suppress the entity's target
            # assignment after its acknowledgement, like the first request.
            device.get_or_create_channel(channel_id).state_revision += 1
            return previous
        current: float | None = known.position if known is not None else None
        now = monotonic()
        if previous is not None:
            current = previous.position_at(now)
        self.end_movement(device.device_id, channel_id, notify=False)
        full_time = device.travel_time(channel_id)
        if full_time is None:
            return None
        channel = device.get_or_create_channel(channel_id)
        if via is not None:
            # Reference run: first to the end position ``via``, then back.
            first_leg = (
                full_time if current is None else abs(via - current) / 100 * full_time
            )
            travel = first_leg + abs(target - via) / 100 * full_time
        else:
            travel = (
                full_time
                if current is None
                else abs(target - current) / 100 * full_time
            )
        if travel == 0:
            self._show(device)
            return None
        # A replacement must stop old status queries before waiting for its
        # acknowledgement. Keep other unconfirmed fields (e.g. tilt).
        pending = self._pending_reconciliation_fields.get(key, set())
        self.cancel_checks(device.device_id, channel_id)
        if pending:
            self._pending_reconciliation_fields[key] = pending
            self._pending_reconciliation_queries[key] = []
        first_target = target if via is None else via
        channel.movement = (
            "closing"
            if (first_target > 50 if current is None else first_target > current)
            else "opening"
        )
        # Prevent an entity awaiting its acknowledgement from replacing the
        # last reported position with the target while the cover travels.
        channel.state_revision += 1
        movement = CoverMovement(current, target, now, travel, via=via)
        self._cover_movements[key] = movement
        self._on_goals_changed()

        @callback
        def finished(_now: datetime) -> None:
            self._finish_movement(device.device_id, channel_id, movement)

        movement.cancel = async_call_later(
            self._hass, travel + movement.grace, finished
        )
        self._show(device)
        return movement

    def _finish_movement(
        self, device_id: str, channel_id: int, movement: CoverMovement
    ) -> None:
        if self._cover_movements.get((device_id, channel_id)) is not movement:
            return
        movement.elapsed = True
        # Very short travel can end before the acknowledgement arrives. Keep
        # the estimate cancellable and never assume an unaccepted target.
        if not movement.accepted:
            return
        device = self._get_device(device_id)
        self.end_movement(device_id, channel_id, notify=False)
        if device is not None:
            channel = device.get_or_create_channel(channel_id)
            # Assumed, not physical feedback.
            device.set_cover_estimate(channel, movement.target)
            channel.state_revision += 1
            self._position_origins[(device_id, channel_id)] = (
                "assumed",
                movement.target,
            )
            self._show(device)

    def start_movements(
        self,
        device: EnOceanDevice | None,
        functions: Sequence[WireFunction],
        *,
        only_new: bool = False,
    ) -> dict[int, CoverMovement]:
        """Start or stop the movements a command asks for, and return them by channel.

        ``only_new`` leaves out those that were on the way there already.
        """
        started: dict[int, CoverMovement] = {}
        if device is None or device.entity_type != "cover":
            return started
        default = protocol.channel_from_functions(functions)
        repositioning = next(
            (
                function.get("value")
                for function in functions
                if function.get("key") == KEY_REPOSITIONING
            ),
            None,
        )
        via = REFERENCE_RUN_ENDS.get(
            repositioning if isinstance(repositioning, str) else ""
        )
        for function in functions:
            channel_id = protocol.function_channel(function, default)
            if channel_id is None:
                continue
            if function.get("key") == KEY_STOP and function.get("value") == "true":
                if only_new:
                    self.prepare_stop(device.device_id, channel_id)
                else:
                    self.stop_movement(device.device_id, channel_id)
                    self.cancel_checks(device.device_id, channel_id)
            elif function.get("key") == KEY_POSITION:
                target = EnOceanDevice._parse_integer(
                    function.get("value"), minimum=0, maximum=100
                )
                if target is not None:
                    existing = self._cover_movements.get((device.device_id, channel_id))
                    movement = self._start_movement(device, channel_id, target, via)
                    if movement is not None and (
                        not only_new or movement is not existing
                    ):
                        started[channel_id] = movement
        return started

    def confirm(self, device_id: str, functions: Sequence[WireFunction]) -> bool:
        """Confirm only reported fields on their own channel."""
        self._runs.finish(device_id, functions)
        confirmed = protocol.confirmed_fields_by_channel(functions)
        for channel_id, fields in confirmed.items():
            if KEY_POSITION in fields:
                self._stopped_runs.pop((device_id, channel_id), None)
                self._runs.position_reported(device_id, channel_id)
                self.end_movement(device_id, channel_id, notify=False)
                self._cancel_cover_estimate_timeout((device_id, channel_id))
            for field in fields:
                key = (device_id, channel_id, field)
                self._feedback_revisions[key] = self._feedback_revisions.get(key, 0) + 1
            pending_key = (device_id, channel_id)
            if KEY_SWITCH in fields:
                self._cancel_switch_estimate_timeout(pending_key)
            if KEY_DIMMER in fields:
                self._cancel_dim_estimate_timeout(pending_key)
            expected = self._pending_reconciliation_fields.get(pending_key)
            if expected is not None:
                if awaited := sorted(expected & fields):
                    # The device reported what a command of ours was waiting
                    # for: the only evidence beyond the gateway's acknowledgement.
                    self._journal.note(
                        device_id,
                        "feedback",
                        channel=channel_id,
                        outcome="confirmed",
                        fields=awaited,
                    )
                    self._on_command_answer(*pending_key, True)
                    _LOGGER.debug(
                        "OPUS device %s channel %s reported %s",
                        device_id,
                        channel_id,
                        awaited,
                    )
                expected.difference_update(fields)
            if not expected:
                self.cancel_checks(device_id, channel_id)
        return bool(confirmed)

    def cancel_checks(self, device_id: str, channel_id: int | None = None) -> None:
        """Cancel delayed status queries for one device or channel."""
        keys = [
            key
            for key in self._pending_reconciliation_queries
            if key[0] == device_id and (channel_id is None or key[1] == channel_id)
        ]
        for key in keys:
            self._pending_reconciliation_fields.pop(key, None)
            for cancel in self._pending_reconciliation_queries.pop(key, []):
                cancel()
        # A check already waiting in the queue is superseded as well; it is
        # dropped before sending unless a later timer wants it again.
        self._reconcile_needed.difference_update(
            {
                key
                for key in self._reconcile_needed
                if key[0] == device_id and (channel_id is None or key[1] == channel_id)
            }
        )

    def _cancel_switch_estimate_timeout(self, key: tuple[str, int]) -> None:
        if (cancel := self._switch_estimate_timeouts.pop(key, None)) is not None:
            cancel()

    def _expire_reconciliation_field(self, key: tuple[str, int], field: str) -> None:
        # A check waiting for the radio still needs this field. Otherwise
        # unrelated feedback (e.g. tilt instead of position) can cancel it.
        if key in self._reconcile_needed:
            return
        if expected := self._pending_reconciliation_fields.get(key):
            expected.discard(field)
            if not expected:
                self.cancel_checks(*key)

    def _clear_switch_estimate(self, key: tuple[str, int], *, notify: bool) -> None:
        self._cancel_switch_estimate_timeout(key)
        self._expire_reconciliation_field(key, KEY_SWITCH)
        device_id, channel_id = key
        device = self._get_device(device_id)
        if device is not None and device.expire_switch_estimate(channel_id) and notify:
            _LOGGER.warning(
                "OPUS device %s channel %s did not confirm its switch state",
                log_text(device_id),
                channel_id,
            )
            self._show(device)
            self._on_command_answer(*key, False)

    def _schedule_switch_estimate_timeout(self, key: tuple[str, int]) -> None:
        self._cancel_switch_estimate_timeout(key)

        @callback
        def expire(_now: datetime) -> None:
            if self._switch_estimate_timeouts.get(key) is cancel:
                self._clear_switch_estimate(key, notify=True)

        cancel = async_call_later(self._hass, SWITCH_ESTIMATE_TIMEOUT, expire)
        self._switch_estimate_timeouts[key] = cancel

    def _cancel_dim_estimate_timeout(self, key: tuple[str, int]) -> None:
        if (cancel := self._dim_estimate_timeouts.pop(key, None)) is not None:
            cancel()

    def _clear_dim_estimate(self, key: tuple[str, int], *, notify: bool) -> None:
        self._cancel_dim_estimate_timeout(key)
        self._expire_reconciliation_field(key, KEY_DIMMER)
        device_id, channel_id = key
        device = self._get_device(device_id)
        if device is not None and device.expire_dim_estimate(channel_id) and notify:
            _LOGGER.warning(
                "OPUS device %s channel %s did not confirm its dimmer state",
                log_text(device_id),
                channel_id,
            )
            self._show(device)
            self._on_command_answer(*key, False)

    def _schedule_dim_estimate_timeout(self, key: tuple[str, int]) -> None:
        self._cancel_dim_estimate_timeout(key)

        @callback
        def expire(_now: datetime) -> None:
            if self._dim_estimate_timeouts.get(key) is cancel:
                self._clear_dim_estimate(key, notify=True)

        cancel = async_call_later(self._hass, DIM_ESTIMATE_TIMEOUT, expire)
        self._dim_estimate_timeouts[key] = cancel

    def _cancel_cover_estimate_timeout(self, key: tuple[str, int]) -> None:
        if (cancel := self._cover_estimate_timeouts.pop(key, None)) is not None:
            cancel()

    def _clear_cover_estimate(self, key: tuple[str, int], *, notify: bool) -> None:
        """Show the last reported position again; nothing is sent."""
        self._cancel_cover_estimate_timeout(key)
        self._expire_reconciliation_field(key, KEY_POSITION)
        device_id, channel_id = key
        device = self._get_device(device_id)
        if device is None or not device.expire_cover_estimate(channel_id):
            return
        position = device.channels[channel_id].position
        if position is not None:
            self._position_origins[key] = ("restored", position)
        if notify:
            _LOGGER.warning(
                "OPUS device %s channel %s did not confirm its position",
                log_text(device_id),
                channel_id,
            )
            self._show(device)
            self._on_command_answer(*key, False)

    def _schedule_cover_estimate_timeout(self, key: tuple[str, int]) -> None:
        self._cancel_cover_estimate_timeout(key)
        delay = COVER_ESTIMATE_TIMEOUT_UNKNOWN_TRAVEL
        if (movement := self._cover_movements.get(key)) is not None:
            remaining = max(0.0, movement.ends_at - monotonic())
            delay = remaining + COVER_ESTIMATE_TIMEOUT

        @callback
        def expire(_now: datetime) -> None:
            if self._cover_estimate_timeouts.get(key) is cancel:
                self._clear_cover_estimate(key, notify=True)

        cancel = async_call_later(self._hass, delay, expire)
        self._cover_estimate_timeouts[key] = cancel

    def expect(
        self, device_id: str, channel_id: int, *, fields: set[str] | None = None
    ) -> None:
        """Schedule delayed status checks after an optimistic state update."""
        key = (device_id, channel_id)
        # Position and tilt commands can overlap. A later command must not
        # discard an earlier field whose final reading is still unknown.
        expected = self._pending_reconciliation_fields.get(key, set()).union(
            fields or ()
        )
        self.cancel_checks(device_id, channel_id)
        self._pending_reconciliation_queries[key] = []
        if expected:
            self._pending_reconciliation_fields[key] = expected

        delays: tuple[float, ...] = OUTBOUND_STATE_RECONCILIATION_DELAYS
        if KEY_POSITION in expected and (movement := self._cover_movements.get(key)):
            remaining = max(0.0, movement.ends_at - monotonic())
            delays = tuple(remaining + delay for delay in COVER_RECONCILIATION_DELAYS)
        for delay in delays:

            @callback
            def query_callback(
                _now: datetime,
                did: str = device_id,
                channel: int = channel_id,
                seconds: float = delay,
            ) -> None:
                _LOGGER.debug(
                    "Querying OPUS status for %s channel %s %.0fs after command",
                    did,
                    channel,
                    seconds,
                )
                if not self._is_available():
                    return
                self._reconcile_needed.add((did, channel))
                if (did, channel) in self._reconciling:
                    # Coalesce: one queued background query per channel.
                    return
                self._create_task(
                    self._async_check_status(did, channel), "status check"
                )

            self._pending_reconciliation_queries[key].append(
                async_call_later(self._hass, delay, query_callback)
            )
        if fields is not None and KEY_SWITCH in fields:
            self._schedule_switch_estimate_timeout(key)
        if fields is not None and KEY_DIMMER in fields:
            self._schedule_dim_estimate_timeout(key)
        if fields is not None and KEY_POSITION in fields:
            self._schedule_cover_estimate_timeout(key)

    async def _async_check_status(self, device_id: str, channel_id: int) -> None:
        if self._get_device(device_id) is None:
            return
        key = (device_id, channel_id)
        self._reconciling.add(key)

        def still_needed() -> bool:
            # Evaluated once, immediately before sending. Consuming the flag
            # lets a timer firing during the in-flight query start a new one.
            if key not in self._reconcile_needed:
                return False
            self._reconcile_needed.discard(key)
            return True

        try:
            await self._query_status(device_id, channel_id, still_needed)
        except HomeAssistantError as err:
            if (err.translation_placeholders or {}).get("reason") == SUPERSEDED:
                _LOGGER.debug(
                    "Dropped superseded OPUS status check for %s channel %s",
                    device_id,
                    channel_id,
                )
            else:
                _LOGGER.debug("Could not reconcile OPUS state for %s", device_id)
                self._forget_expired_reconciliation_fields(key)
        finally:
            self._reconciling.discard(key)
            if key in self._reconcile_needed and self._is_available():
                # A timer fired while this check was in flight and found the
                # channel busy: its check is sent now instead of being lost.
                self._create_task(
                    self._async_check_status(device_id, channel_id),
                    "status check",
                )

    def _forget_expired_reconciliation_fields(self, key: tuple[str, int]) -> None:
        """Stop waiting for feedback whose estimate expired behind a failed check.

        An expiry leaves its field pending while a check waits for the radio.
        When that check fails, no answer will follow: later, unrelated reports
        must not be recorded as the feedback of the expired command.
        """
        if key not in self._switch_estimate_timeouts:
            self._expire_reconciliation_field(key, KEY_SWITCH)
        if key not in self._dim_estimate_timeouts:
            self._expire_reconciliation_field(key, KEY_DIMMER)
        if key not in self._cover_estimate_timeouts:
            self._expire_reconciliation_field(key, KEY_POSITION)

    def _create_task(
        self, coroutine: Coroutine[object, object, None], name: str
    ) -> asyncio.Task[None]:
        """Own every background operation until unload."""
        task = self._hass.async_create_background_task(
            coroutine, f"{DOMAIN} {log_eurid(self._eag_id)} {name}"
        )
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task
