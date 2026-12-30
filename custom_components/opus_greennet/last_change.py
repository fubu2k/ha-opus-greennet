"""Work out who switched an output last.

The gateway does not name the cause of a change. It shows in the order of the
telegrams (firmware 1.21.30): a press of the actuator's own rocker arrives under
the actuator's address right before its new state, and a command through the
gateway is listed before the state it causes. A change with neither came from a
wall switch linked directly to the actuator or from a timer inside it; those two
look the same.

Times are seconds of a monotonic clock, except for the time that is shown.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from enum import StrEnum
from math import inf
from typing import Any, Final

from .const import (
    BUTTON_KEYS,
    BUTTON_VALUE_PRESSED,
    KEY_ANGLE,
    KEY_DIMMER,
    KEY_POSITION,
    KEY_REPOSITIONING,
    KEY_STOP,
    KEY_SWITCH,
    REPOSITIONING_FIRST_DOWN,
    REPOSITIONING_FIRST_UP,
)
from .enocean_device import EnOceanDevice
from .protocol import channel_from_functions, function_channel
from .wire import WireFunction

type OutputKey = tuple[str, int]
type OutputValue = float | str

STATE_KEYS: Final = frozenset({KEY_SWITCH, KEY_DIMMER, KEY_POSITION, KEY_ANGLE})
COVER_KEYS: Final = frozenset({KEY_POSITION, KEY_ANGLE})
COVER_ENDS: Final = (0.0, 100.0)
# The end a reference run drives to first.
REFERENCE_ENDS: Final = {REPOSITIONING_FIRST_UP: 0.0, REPOSITIONING_FIRST_DOWN: 100.0}
# How long a cause can wait for the report of the new state. A blind reports at
# the end of its run; its start report settles the cause much earlier.
COMMAND_SECONDS: Final = 10.0
DIMMING_SECONDS: Final = 60.0
PRESS_SECONDS: Final = 2.0
LONGEST_PRESS_SECONDS: Final = 60.0
RUN_SECONDS: Final = 300.0
# A blind reports right after it starts.
START_SECONDS: Final = 5.0
# The radio can deliver a command or a report late.
LATE_START_SECONDS: Final = 15.0
# Further reports of the same change, such as the slats after the blind.
AFTERMATH_SECONDS: Final = 5.0
QUERY_SECONDS: Final = 5.0
# A blind or dimmer can end this close to the level it was asked for.
TARGET_TOLERANCE: Final = 2.0


class ChangeSource(StrEnum):
    """What switched an output."""

    DEVICE_BUTTON = "device_button"
    HOME_ASSISTANT = "home_assistant"
    OTHER_CONTROLLER = "other_controller"
    WIRELESS_OR_TIMER = "wireless_or_timer"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class LastChange:
    """The last change of an output; the time is None if nobody saw it."""

    source: ChangeSource
    at: datetime | None


@dataclass(frozen=True, slots=True)
class _Command:
    source: ChangeSource
    at: float
    targets: Mapping[str, OutputValue]
    # Set once the output has settled: only the aftermath may follow.
    until: float = inf
    reference_end: float | None = None

    def explains(
        self, changed: Mapping[str, OutputValue], before: Mapping[str, OutputValue]
    ) -> bool:
        """Return whether the command can have led to these values."""
        levels = [values.get(KEY_DIMMER) for values in (before, changed, self.targets)]
        # A dimmer can report levels on its way.
        numbers = [level for level in levels if isinstance(level, float)]
        if len(numbers) == len(levels) and sorted(numbers)[1] == numbers[1]:
            return True
        target, result = _is_on(self.targets), _is_on(changed)
        return target is None or result is None or target is result

    def answered(self, values: Mapping[str, OutputValue], now: float) -> float:
        """Return until when the command counts, given the state of the output."""
        targets = _readings(self.targets)
        if all(values.get(key) == target for key, target in targets.items()):
            return now
        if all(_near(values.get(key), target) for key, target in targets.items()):
            # Either the end or the last step before it.
            return min(self.until, now + AFTERMATH_SECONDS)
        return self.until


@dataclass(frozen=True, slots=True)
class _Press:
    # When the button was pressed, and its last telegram.
    since: float
    at: float
    held: bool
    # It has already stopped or moved a blind.
    used: bool = False

    def active(self, now: float, seconds: float) -> bool:
        if self.held:
            seconds = LONGEST_PRESS_SECONDS
        elif self.used:
            seconds = min(seconds, AFTERMATH_SECONDS)
        return now - self.at <= seconds


@dataclass(frozen=True, slots=True)
class _Run:
    """A change under way whose cause is settled."""

    source: ChangeSource
    at: float
    until: float
    # False once the end was reported and only its aftermath may follow.
    moving: bool = True


@dataclass(slots=True)
class ChangeTracker:
    """The last change of every output of one gateway."""

    changes: dict[OutputKey, LastChange] = field(default_factory=dict)
    _values: dict[OutputKey, dict[str, OutputValue]] = field(default_factory=dict)
    _commands: dict[OutputKey, _Command] = field(default_factory=dict)
    _replaced: dict[OutputKey, _Command | None] = field(default_factory=dict)
    _runs: dict[OutputKey, _Run] = field(default_factory=dict)
    _presses: dict[str, _Press] = field(default_factory=dict)
    _queries: dict[OutputKey, float] = field(default_factory=dict)
    # Changes that a passed on state showed before any telegram did.
    _passed_on: dict[OutputKey, float] = field(default_factory=dict)
    _connected_at: float | None = None

    def values(self, output: OutputKey) -> dict[str, OutputValue]:
        """Return the state the device reported last."""
        return dict(self._values.get(output, {}))

    def restore(
        self, output: OutputKey, change: LastChange, values: Mapping[str, OutputValue]
    ) -> None:
        """Take over what was known before a restart, unless it is outdated."""
        if output in self.changes:
            return
        known = self._values.setdefault(output, dict(values))
        if _changed(known, values):
            change = LastChange(ChangeSource.UNKNOWN, None)
        self.changes[output] = change

    def forget(self, device_id: str) -> None:
        """Drop a device that is gone."""
        tables: tuple[dict[OutputKey, Any], ...] = (
            self.changes,
            self._values,
            self._commands,
            self._replaced,
            self._runs,
            self._queries,
            self._passed_on,
        )
        for table in tables:
            for output in [key for key in table if key[0] == device_id]:
                del table[output]
        self._presses.pop(device_id, None)

    def connected(self, now: float) -> None:
        """Start over after telegrams may have been missed.

        Commands stay: they were noted when they were sent.
        """
        self._connected_at = now
        self._runs.clear()
        self._presses.clear()
        self._queries.clear()
        self._passed_on.clear()

    def commanded(
        self,
        device_id: str,
        functions: Sequence[WireFunction],
        source: ChangeSource,
        now: float,
    ) -> None:
        """Note a command on its way to the device."""
        end = next(
            (
                REFERENCE_ENDS.get(str(function.get("value")))
                for function in functions
                if function.get("key") == KEY_REPOSITIONING
            ),
            None,
        )
        for channel, targets in _by_channel(functions).items():
            output = (device_id, channel)
            self._replaced[output] = self._commands.get(output)
            self._commands[output] = _Command(source, now, targets, reference_end=end)

    def refused(
        self, device_id: str, functions: Sequence[WireFunction], sent_at: float
    ) -> None:
        """Drop a command the device never got; the one before may still count."""
        for channel in _by_channel(functions):
            output = (device_id, channel)
            command = self._commands.get(output)
            previous = self._replaced.get(output)
            if command is not None and command.at == sent_at:
                del self._commands[output]
                if previous is not None:
                    self._commands[output] = previous
                self._replaced.pop(output, None)
            elif previous is not None and previous.at == sent_at:
                # Another controller sent a newer one meanwhile.
                del self._replaced[output]

    def queried(self, device_id: str, channel: int, now: float) -> None:
        """Note a status query: what it finds may have changed long ago."""
        self._queries[device_id, channel] = now

    def reported(
        self,
        device_id: str,
        functions: Sequence[WireFunction],
        now: float,
        at: datetime,
        *,
        telegram: bool = True,
    ) -> None:
        """Take a report of the device.

        Without ``telegram`` it is a state the gateway passed on, which says
        nothing about a wall switch or a timer.
        """
        buttons = [f.get("value") for f in functions if f.get("key") in BUTTON_KEYS]
        if buttons:
            held = BUTTON_VALUE_PRESSED in buttons
            last = self._presses.get(device_id)
            if not held and last is not None and last.held:
                # Letting go of a button is no second press.
                self._presses[device_id] = replace(last, at=now, held=False)
            else:
                self._presses[device_id] = _Press(now, now, held)
        for channel, values in _by_channel(functions).items():
            output = (device_id, channel)
            if not isinstance(values.get(KEY_POSITION, 0.0), float):
                # A blind that moves reports its position as "unknown".
                self._started(output, now, RUN_SECONDS, telegram=telegram)
                continue
            # A dimmer reports "invalid" until it has reached its new level.
            fading = not isinstance(values.get(KEY_DIMMER, 0.0), float)
            if fading:
                self._started(output, now, DIMMING_SECONDS, telegram=telegram)
            if values := _readings(values):
                self._settled(output, values, now, at, telegram=telegram, fading=fading)
                if telegram:
                    # The query is answered; what follows is new.
                    self._queries.pop(output, None)

    def listed(
        self,
        device_id: str,
        functions: Sequence[WireFunction],
        now: float,
        at: datetime,
    ) -> None:
        """Take the state at the start of a connection."""
        for channel, values in _by_channel(functions).items():
            if not isinstance(values.get(KEY_POSITION, 0.0), float):
                # It moves: the report at the end of the run tells the rest.
                continue
            output = (device_id, channel)
            known = self._values.setdefault(output, {})
            usable = _readings(values)
            if changed := _changed(known, usable):
                self.changes[output] = self._missed(output, changed, now, at)
            known.update(usable)

    def _missed(
        self,
        output: OutputKey,
        changed: Mapping[str, OutputValue],
        now: float,
        at: datetime,
    ) -> LastChange:
        """Return a change from an interruption; only a command can explain it."""
        command = self._commands.get(output)
        # Others can follow, such as the slats of a blind.
        asked = {} if command is None else changed.keys() & command.targets.keys()
        if (
            command is None
            or not asked
            or now > command.until
            or now - command.at > RUN_SECONDS
            or not all(_near(changed[key], command.targets[key]) for key in asked)
            or not command.explains(changed, {})
        ):
            return LastChange(ChangeSource.UNKNOWN, None)
        del self._commands[output]
        self._replaced.pop(output, None)
        return LastChange(command.source, at - timedelta(seconds=now - command.at))

    def _started(
        self, output: OutputKey, now: float, seconds: float, *, telegram: bool
    ) -> None:
        cause = self._newest_cause(output, now, START_SECONDS, START_SECONDS, {}, {})
        if cause is None:
            run = self._runs.get(output)
            if (
                run is not None
                and now <= run.until
                and (run.moving or not telegram or output in self._commands)
                # A telegram tells more than the state passed on before it.
                and not (
                    telegram
                    and run.source is ChangeSource.UNKNOWN
                    and now - run.at <= START_SECONDS
                )
            ):
                # Another report of a run that is known already, or its next part.
                return
            connected = self._connected_at
            missed = connected is not None and now - connected <= COMMAND_SECONDS
            # The report can be late, or the first one was missed.
            late = seconds if missed else LATE_START_SECONDS
            cause = self._newest_cause(output, now, late, 0.0, {}, {}) or (
                self._unseen(output, now, COMMAND_SECONDS, telegram=telegram),
                now,
            )
        self._runs[output] = _Run(*cause, until=now + seconds)

    def _settled(
        self,
        output: OutputKey,
        values: Mapping[str, OutputValue],
        now: float,
        at: datetime,
        *,
        telegram: bool,
        fading: bool = False,
    ) -> None:
        known = self._values.setdefault(output, {})
        before = dict(known)
        changed = _changed(known, values)
        known.update(values)
        cover = bool(COVER_KEYS & values.keys())
        run = self._runs.get(output)
        if run is not None and now > run.until:
            run = None
        # A blind can be moved and end up where it was.
        moved = cover and run is not None and run.moving
        # The gateway can pass on the new state before the telegram.
        passed_on = self._passed_on.pop(output, None)
        late = (
            telegram
            and not changed
            and passed_on is not None
            and now - passed_on <= AFTERMATH_SECONDS
        )
        if late and run is not None and run.source is ChangeSource.UNKNOWN:
            run = None
        if changed or moved or late:
            if cover:
                command_seconds, press_seconds = RUN_SECONDS, RUN_SECONDS
            elif KEY_DIMMER in changed:
                command_seconds, press_seconds = DIMMING_SECONDS, PRESS_SECONDS
            else:
                command_seconds, press_seconds = COMMAND_SECONDS, PRESS_SECONDS
            cause = self._newest_cause(
                output, now, command_seconds, press_seconds, changed, before
            )
            if run is not None and (cause is None or run.at >= cause[1]):
                cause = (run.source, run.at)
            source = (
                self._unseen(output, now, command_seconds, telegram=telegram)
                if cause is None
                else cause[0]
            )
            self.changes[output] = LastChange(source, at)
            if not telegram and source is ChangeSource.UNKNOWN:
                self._passed_on[output] = now
            if cause is not None and (cover or KEY_DIMMER in changed):
                self._answered(output, cause[1], now, ended=cover)
            if cover:
                since = now if cause is None else cause[1]
                self._runs[output] = _Run(
                    source, since, now + AFTERMATH_SECONDS, moving=False
                )
            elif not fading:
                self._runs.pop(output, None)
        elif cover or KEY_DIMMER in values:
            # A blind did not move, or a dimmer came back to where it was. The end
            # of a run can be reported twice; its cause still counts then.
            if run is None or run.moving:
                self._runs.pop(output, None)
            idle = self._commands.get(output)
            if telegram and idle is not None and now - idle.at > LATE_START_SECONDS:
                # The command was lost on the way.
                del self._commands[output]
                self._replaced.pop(output, None)
        press = self._presses.get(output[0])
        if cover and press is not None:
            if press.held:
                self._presses[output[0]] = replace(press, used=True)
            else:
                del self._presses[output[0]]
        command = self._commands.get(output)
        if command is None:
            return
        if (until := command.answered(known, now)) <= now:
            del self._commands[output]
            self._replaced.pop(output, None)
        else:
            self._commands[output] = replace(command, until=until)

    def _answered(
        self, output: OutputKey, cause_at: float, now: float, *, ended: bool
    ) -> None:
        """Keep a command that is over from explaining a later change."""
        command = self._commands.get(output)
        if command is None or cause_at < command.at:
            return
        # The one before is over in any case.
        self._replaced.pop(output, None)
        if command.at < cause_at:
            # Something newer took over, such as a button that stopped the blind.
            del self._commands[output]
        elif ended and not self._at_reference_end(output):
            until = min(command.until, now + AFTERMATH_SECONDS)
            self._commands[output] = replace(command, until=until)

    def _at_reference_end(self, output: OutputKey) -> bool:
        """Return whether a blind reached only the first end of a reference run."""
        command = self._commands[output]
        target = command.targets.get(KEY_POSITION)
        position = self._values[output].get(KEY_POSITION)
        if not isinstance(target, float) or position == target:
            return False
        # The actuator can be set to make a reference run on its own.
        return position == command.reference_end or (
            target not in COVER_ENDS and position in COVER_ENDS
        )

    def _newest_cause(
        self,
        output: OutputKey,
        now: float,
        command_seconds: float,
        press_seconds: float,
        changed: Mapping[str, OutputValue],
        before: Mapping[str, OutputValue],
    ) -> tuple[ChangeSource, float] | None:
        """Return the last command or press that can be behind a report."""
        causes: list[tuple[ChangeSource, float]] = []
        # The report of a command can arrive after the next one was sent.
        for command in (self._commands.get(output), self._replaced.get(output)):
            if (
                command is not None
                and now - command.at <= command_seconds
                and now <= command.until
                and command.explains(changed, before)
            ):
                causes.append((command.source, command.at))
                break
        press = self._presses.get(output[0])
        if press is not None and press.active(now, press_seconds):
            causes.append((ChangeSource.DEVICE_BUTTON, press.since))
        return max(causes, key=lambda cause: cause[1], default=None)

    def _unseen(
        self, output: OutputKey, now: float, gap: float, *, telegram: bool
    ) -> ChangeSource:
        """Return the source of a change that nothing announced.

        ``gap`` is how long after the connection the announcement may have been
        sent before it.
        """
        queried = self._queries.get(output)
        if (
            not telegram
            or (queried is not None and now - queried <= QUERY_SECONDS)
            or (self._connected_at is not None and now - self._connected_at <= gap)
        ):
            return ChangeSource.UNKNOWN
        return ChangeSource.WIRELESS_OR_TIMER


def same_targets(first: Sequence[WireFunction], second: Sequence[WireFunction]) -> bool:
    """Return whether two commands ask for the same, so far as they tell."""
    one, other = _by_channel(first), _by_channel(second)
    if one.keys() != other.keys():
        return False
    for channel, targets in one.items():
        shared = targets.keys() & other[channel].keys()
        if not shared and (targets or other[channel]):
            return False
        if any(not _near(targets[key], other[channel][key]) for key in shared):
            return False
    return True


def _near(value: OutputValue | None, target: OutputValue) -> bool:
    if isinstance(value, float) and isinstance(target, float):
        return abs(value - target) <= TARGET_TOLERANCE
    return value == target


def _readings(values: Mapping[str, OutputValue]) -> dict[str, OutputValue]:
    """Return what is a real state; the gateway can also list "unknown" or null."""
    return {
        key: value
        for key, value in values.items()
        if (value in ("on", "off") if key == KEY_SWITCH else isinstance(value, float))
    }


def _is_on(values: Mapping[str, OutputValue]) -> bool | None:
    """Return whether these values mean on; None if they do not tell."""
    if isinstance(level := values.get(KEY_DIMMER), float):
        return level > 0
    return {"on": True, "off": False}.get(str(values.get(KEY_SWITCH)))


def _changed(
    known: Mapping[str, OutputValue], values: Mapping[str, OutputValue]
) -> dict[str, OutputValue]:
    """Return the values that differ; one seen for the first time is no change."""
    return {
        key: value
        for key, value in values.items()
        if key in known and known[key] != value
    }


def _by_channel(
    functions: Sequence[WireFunction],
) -> dict[int, dict[str, OutputValue]]:
    """Return the output values of a message; a stop command has none."""
    default = channel_from_functions(functions)
    outputs: dict[int, dict[str, OutputValue]] = {}
    for function in functions:
        key = function.get("key")
        if not isinstance(key, str) or (key not in STATE_KEYS and key != KEY_STOP):
            continue
        if (channel := function_channel(function, default)) is None:
            continue
        values = outputs.setdefault(channel, {})
        if key == KEY_STOP:
            continue
        if (value := function.get("value")) is None:
            # The gateway knows no value; that is no movement either.
            continue
        number = None if key == KEY_SWITCH else EnOceanDevice._parse_number(value)
        values[key] = str(value) if number is None else float(number)
    return outputs


def stored_change(
    change: LastChange, values: Mapping[str, OutputValue]
) -> dict[str, Any]:
    """Return a change in the form Home Assistant keeps over a restart."""
    return {
        "source": change.source.value,
        "at": None if change.at is None else change.at.isoformat(),
        "values": dict(values),
    }


def restored_change(
    data: Mapping[str, Any],
) -> tuple[LastChange, dict[str, OutputValue]] | None:
    """Read a stored change back; None if it is not usable."""
    values = data.get("values")
    at = data.get("at")
    try:
        source = ChangeSource(str(data.get("source")))
        time = None if at is None else datetime.fromisoformat(at)
    except TypeError, ValueError:
        return None
    if not isinstance(values, dict):
        return None
    return LastChange(source, time), values
