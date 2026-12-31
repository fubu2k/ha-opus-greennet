"""How long blinds take to reach their target, measured from their reports."""

from __future__ import annotations

import logging
import math
from collections.abc import Sequence
from dataclasses import dataclass
from time import monotonic

from homeassistant.util import dt as dt_util

from .. import protocol
from ..const import (
    KEY_POSITION,
    KEY_REPOSITIONING,
    KEY_STOP,
    REPOSITIONING_FIRST_DOWN,
    REPOSITIONING_FIRST_UP,
    log_text,
)
from ..enocean_device import EnOceanDevice
from ..wire import WireFunction

_LOGGER = logging.getLogger(__name__)

# A run without a matching end report is dropped after this many seconds.
COVER_RUN_TIMEOUT_SECONDS = 300.0
# Reported end positions within this distance of the target finish a run.
COVER_RUN_TARGET_TOLERANCE = 2
# End position a reference run drives to first (OPUS 0 = top). Every other
# drive mode is an ordinary run.
REFERENCE_RUN_ENDS = {REPOSITIONING_FIRST_UP: 0, REPOSITIONING_FIRST_DOWN: 100}


@dataclass
class CoverRun:
    """Measured travel of one cover command, from sending to the end report.

    ``seconds`` stays None until the device reports a position at the target.
    A status query sent meanwhile makes the measurement unusable: its answer
    tells the position, not when the blind arrived.
    """

    start_position: int | None
    target: int
    repositioning: str | None
    started_at: float
    seconds: float | None = None
    finished_at: str | None = None
    queried: bool = False

    @property
    def direction(self) -> str:
        """Return up/down, or the reference run direction (OPUS 0 = top)."""
        if self.repositioning == REPOSITIONING_FIRST_UP:
            return "reference_up"
        if self.repositioning == REPOSITIONING_FIRST_DOWN:
            return "reference_down"
        if self.start_position is not None and self.target < self.start_position:
            return "up"
        return "down" if self.start_position is not None else "unknown"

    @property
    def full_travel(self) -> bool:
        """Return whether the run covered the whole height without detour."""
        return self.repositioning in (None, "direct") and {
            self.start_position,
            self.target,
        } == {0, 100}


class CoverRunTimer:
    """Time the runs of blinds. It only measures: nothing is shown or sent."""

    def __init__(self) -> None:
        """Initialize without a run."""
        # Cover runs being timed and the last completed one per channel.
        self._running: dict[tuple[str, int], CoverRun] = {}
        self._last: dict[tuple[str, int], CoverRun] = {}
        # When a channel was last asked for its status, by whomever.
        self._queried_at: dict[tuple[str, int], float] = {}
        # Blinds that have not reported their position since the last stop.
        self._stopped: set[tuple[str, int]] = set()

    def diagnostics(self) -> dict[str, object]:
        """Return counts of what this part holds: no identifier, no request."""
        return {
            "running": len(self._running),
            "measured": len(self._last),
            "stopped": len(self._stopped),
        }

    @property
    def last(self) -> dict[tuple[str, int], CoverRun]:
        """Return the last completed run by device and channel."""
        return self._last

    def stopped(self, device_id: str, channel_id: int) -> None:
        """Note a stop: where the blind is, only its next report tells."""
        self._stopped.add((device_id, channel_id))

    def position_reported(self, device_id: str, channel_id: int) -> None:
        """Note that a blind told where it is."""
        self._stopped.discard((device_id, channel_id))

    def reports_missed(self) -> None:
        """Note that a report may have been missed: no run has a known end."""
        for run in self._running.values():
            run.queried = True

    def cancel(self, device_id: str) -> None:
        """Stop timing the runs of a device."""
        for key in [key for key in self._running if key[0] == device_id]:
            del self._running[key]

    def forget(self, device_id: str) -> None:
        """Drop everything about a device."""
        self.cancel(device_id)
        for table in (self._last, self._queried_at):
            for key in [key for key in table if key[0] == device_id]:
                del table[key]
        self._stopped = {key for key in self._stopped if key[0] != device_id}

    def start(
        self,
        device: EnOceanDevice | None,
        functions: Sequence[WireFunction],
        started_at: float,
    ) -> None:
        """Start timing every cover position command in ``functions``.

        A stop ends the timing without a result; a new target replaces it. A
        command to the position already shown is no run: the next report, even
        an unchanged one, would finish it at once with a wrong time. That also
        drops the timing of a blind sent back to its last position on the way:
        its start is not known, and neither is it between a stop and the next
        report. A reference run is timed if it leaves the position on its way.
        """
        if device is None or device.entity_type != "cover":
            return
        default = protocol.channel_from_functions(functions)
        repositioning = next(
            (
                value
                for function in functions
                if function.get("key") == KEY_REPOSITIONING
                and isinstance(value := function.get("value"), str)
            ),
            None,
        )
        for function in functions:
            channel_id = protocol.function_channel(function, default)
            if channel_id is None:
                continue
            key = (device.device_id, channel_id)
            if function.get("key") == KEY_STOP:
                self._running.pop(key, None)
            elif (
                function.get("key") == KEY_POSITION
                and (
                    target := EnOceanDevice._parse_integer(
                        function.get("value"), minimum=0, maximum=100
                    )
                )
                is not None
            ):
                channel = device.channels.get(channel_id)
                start = channel.position if channel is not None else None
                via = REFERENCE_RUN_ENDS.get(repositioning or "", target)
                if (
                    start is not None
                    and all(
                        abs(end - target) <= COVER_RUN_TARGET_TOLERANCE
                        for end in (start, via)
                    )
                ) or key in self._stopped:
                    self._running.pop(key, None)
                    continue
                self._running[key] = CoverRun(
                    start,
                    target,
                    repositioning,
                    started_at,
                    # Asked while the command waited for its acknowledgement.
                    queried=self._queried_at.get(key, -math.inf) >= started_at,
                )

    def mark_queried(self, device_id: str, channel_id: int, asked_at: float) -> None:
        """Mark a timed run as queried: the answer is no arrival time."""
        self._queried_at[device_id, channel_id] = asked_at
        if (run := self._running.get((device_id, channel_id))) is not None:
            run.queried = True

    def finish(self, device_id: str, functions: Sequence[WireFunction]) -> None:
        """Finish timed runs with a reported position at their target."""
        if not self._running:
            return
        now = monotonic()
        default = protocol.channel_from_functions(functions)
        for function in functions:
            if function.get("key") != KEY_POSITION:
                continue
            channel_id = protocol.function_channel(function, default)
            position = EnOceanDevice._parse_integer(
                function.get("value"), minimum=0, maximum=100
            )
            if channel_id is None or position is None:
                continue
            key = (device_id, channel_id)
            run = self._running.get(key)
            if run is None:
                continue
            seconds = now - run.started_at
            if seconds > COVER_RUN_TIMEOUT_SECONDS:
                del self._running[key]
                continue
            if abs(position - run.target) > COVER_RUN_TARGET_TOLERANCE:
                continue  # an intermediate report, e.g. at a reference end
            del self._running[key]
            if run.queried:
                _LOGGER.debug(
                    "OPUS cover %s channel %s reached %s %% after a status "
                    "query; no run time recorded",
                    device_id,
                    key[1],
                    position,
                )
                continue
            run.seconds = round(seconds, 2)
            run.finished_at = dt_util.utcnow().isoformat()
            self._last[key] = run
            _LOGGER.info(
                "OPUS cover %s channel %s: %s run from %s %% to %s %% took %.1f s",
                log_text(device_id),
                key[1],
                run.direction,
                "?" if run.start_position is None else run.start_position,
                position,
                run.seconds,
            )
