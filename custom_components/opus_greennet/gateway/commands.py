"""The commands to the devices: switching, dimming, moving blinds, heating.

A command is sent once. After an unclear result it is never sent again: it may
have reached the device.
"""

from __future__ import annotations

import asyncio
import itertools
import logging
from collections.abc import Callable, Sequence
from contextvars import ContextVar
from dataclasses import dataclass, field
from enum import StrEnum
from time import monotonic
from typing import Final

from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError

from .. import protocol
from ..api import (
    PRIORITY_BACKGROUND,
    PRIORITY_COMMAND,
    PRIORITY_QUERY,
    BlindMove,
    OpusApiError,
    OpusAuthError,
    OpusGatewayClient,
    OpusPermissionError,
    OpusResponseError,
    OpusTokenExpiredError,
    response_status,
)
from ..const import (
    DEFAULT_CHANNEL,
    KEY_ANGLE,
    KEY_CHANNEL,
    KEY_DIMMER,
    KEY_HEATER_MODE,
    KEY_LOCKING_MODE,
    KEY_POSITION,
    KEY_QUERY,
    KEY_RAMPING_MODE,
    KEY_REPOSITIONING,
    KEY_STOP,
    KEY_SWITCH,
    KEY_TEMPERATURE_SETPOINT,
    KEY_UNLOCK,
    LOCKING_MODE_BLOCK,
    RAMPING_MODE_FADE,
    RAMPING_MODE_SWITCH,
    SOFT_SMART_ACK_STATUS,
    TARGET_STATE_STATUS,
    UNLOCK_ALLOWED,
    UNLOCK_NOT_ALLOWED,
    log_text,
)
from ..enocean_device import EnOceanDevice
from ..last_change import ChangeSource, ChangeTracker
from ..usage import UsageCounter
from ..wire import JsonObject, WireFunction
from . import radio
from .cover_runs import CoverRunTimer
from .errors import REQUEST_REJECTED_KEYS, SUPERSEDED, request_error
from .feedback import CommandFeedback, CoverMovement
from .radio import RadioChannel
from .radio_journal import journal_values
from .sent_commands import SentCommands

_LOGGER = logging.getLogger(__name__)

# Whether the command being sent was given by somebody at Home Assistant, not by
# an automation. The entities set it for each action.
COMMANDED_BY_HAND: ContextVar[bool] = ContextVar(
    "opus_greennet_commanded_by_hand", default=False
)
# Gateway codes for a device that answered wrongly, not at all or too weakly.
RADIO_FAILURE_CODES: Final = frozenset({4000, 4001, 4002})


# What goes before the other commands that wait: a stop first, then what keeps a
# blind from moving.
URGENCY_STOP: Final = 2
URGENCY_PROTECT: Final = 1

# What a newer command of the same kind makes pointless.
_MOVES_OR_SWITCHES: Final = frozenset(
    {
        KEY_POSITION,
        KEY_ANGLE,
        KEY_STOP,
        KEY_SWITCH,
        KEY_DIMMER,
        KEY_TEMPERATURE_SETPOINT,
        KEY_HEATER_MODE,
    }
)


class CommandDelivery(StrEnum):
    """How the gateway handled an accepted state command."""

    SENT = "sent"  # 200: the telegram went out over the radio.
    # 201 (SoftSmartAck): queued until the sleeping device wakes up and asks
    # for it; 202: stored as the device's target state for its next request.
    # The device has not received anything yet.
    DEFERRED = "deferred"
    # Not sent: it was late, and a newer command for the same output waited.
    REPLACED = "replaced"


# The device has received nothing of it, so there is nothing to show yet.
NOT_RECEIVED: Final = frozenset({CommandDelivery.DEFERRED, CommandDelivery.REPLACED})


class _Replaced(Exception):
    """A newer command makes this one pointless."""


def certainly_refused(err: HomeAssistantError) -> bool:
    """Return whether the request certainly did not reach the device.

    The gateway refused it, or it never got there.
    """
    cause = err.__cause__
    if err.translation_key in ("command_expired", "gateway_busy"):
        return True
    if isinstance(cause, OpusApiError) and cause.not_sent:
        return True
    return isinstance(
        cause, OpusAuthError | OpusTokenExpiredError | OpusPermissionError
    ) or (
        isinstance(cause, OpusResponseError)
        and cause.status is not None
        and 400 <= cause.status < 500
        # The telegram went out; only the device's answer is missing or wrong.
        and cause.gateway_code not in RADIO_FAILURE_CODES
    )


def command_urgency(functions: Sequence[WireFunction]) -> int:
    """Return how urgent a command is among those that wait."""
    sent = {(function.get("key"), str(function.get("value"))) for function in functions}
    if (KEY_STOP, "true") in sent:
        return URGENCY_STOP
    if (KEY_LOCKING_MODE, LOCKING_MODE_BLOCK) in sent:
        return URGENCY_PROTECT
    return 0


def blind_move(functions: Sequence[WireFunction]) -> BlindMove:
    """Return whether a command moves a blind, and whether it opens it fully."""
    sent = {function.get("key"): str(function.get("value")) for function in functions}
    if sent.get(KEY_POSITION) == "0":
        return BlindMove.OPENS
    return BlindMove.MOVES if {KEY_POSITION, KEY_ANGLE} & set(sent) else BlindMove.NONE


def command_replaces(
    newer: Sequence[WireFunction], older: Sequence[WireFunction]
) -> bool:
    """Return whether nothing of an older command is left after a newer one.

    Both are for the same output. What blocks, unblocks or stops is never
    replaced, and neither is a brightness by switching on. Opening a blind is not
    either: it can be for the wind or a door, and the newer one can still fail.
    """
    if blind_move(older) is BlindMove.OPENS:
        return False
    new = {function.get("key"): function.get("value") for function in newer}
    old = {function.get("key") for function in older} - {KEY_CHANNEL}
    if new.get(KEY_STOP) == "true":
        return old <= {KEY_POSITION, KEY_ANGLE, KEY_REPOSITIONING}
    if KEY_DIMMER in new or new.get(KEY_SWITCH) == "off":
        return old <= {KEY_SWITCH, KEY_DIMMER, KEY_RAMPING_MODE}
    return old <= set(new) & {
        KEY_POSITION,
        KEY_ANGLE,
        KEY_REPOSITIONING,
        KEY_SWITCH,
        KEY_TEMPERATURE_SETPOINT,
        KEY_HEATER_MODE,
    }


def output_value(functions: Sequence[WireFunction]) -> str | None:
    """Return the on/off state or percentage a command sets, if any."""
    return next(
        (
            str(function["value"])
            for function in functions
            if function.get("key") in (KEY_SWITCH, KEY_DIMMER)
        ),
        None,
    )


@dataclass(eq=False)
class _Sending:
    """One request to a device, from its preparation to its result."""

    # Counts up with every request.
    number: int
    device_id: str
    device: EnOceanDevice | None
    functions: Sequence[WireFunction]
    is_query: bool
    # The fields the command sets, by channel; their reports are its feedback.
    fields_by_channel: dict[int, set[str]]
    still_needed: Callable[[], bool] | None
    # How long the radio was held by anything but commands when it was queued.
    others: float
    # It is the newer one of two for an output, and the older one was late.
    send_late: bool = False
    # Called when the request goes out, not while it waits.
    on_sending: Callable[[], None] | None = None
    # How often each of these fields had been reported right before sending.
    revisions: dict[tuple[int, str], int] = field(default_factory=dict)
    # The movements of blinds this request started, by channel.
    movements: dict[int, CoverMovement] = field(default_factory=dict)
    # What ``last_command`` returned before, to put back after a refusal.
    previous_commands: dict[int, tuple[int, str | None]] = field(default_factory=dict)
    # When the request got the radio; None while it waits and if it was dropped.
    sent_at: float | None = None
    # Whether the request was counted as started, which has to be taken back.
    in_flight: bool = False


@dataclass(eq=False)
class _Shared:
    """A stop or status query that everybody who asks for it waits for."""

    sending: _Sending
    priority: int
    # Raises if the request would not be sent any more.
    still_valid: Callable[[], None]
    task: asyncio.Task[CommandDelivery]
    callers: int = 0


class DeviceCommands:
    """Send state commands and status queries, one after the other."""

    def __init__(
        self,
        client: OpusGatewayClient,
        radio: RadioChannel,
        feedback: CommandFeedback,
        runs: CoverRunTimer,
        sent: SentCommands,
        *,
        changes: ChangeTracker,
        usage: UsageCounter,
        get_device: Callable[[str], EnOceanDevice | None],
        show: Callable[[EnOceanDevice], None],
        read_unlock_answer: Callable[[str], None],
    ) -> None:
        """Initialize without a command. ``show`` tells the entities of a device."""
        self._client = client
        self._radio = radio
        self._feedback = feedback
        self._runs = runs
        self._sent = sent
        self._changes = changes
        self._usage = usage
        self._get_device = get_device
        self._show = show
        self._read_unlock_answer = read_unlock_answer
        # Number and value of the last command sent, by device and channel.
        self._last_commands: dict[tuple[str, int], tuple[int, str | None]] = {}
        # The commands that wait for the radio or are on their way, oldest first.
        self._pending: dict[str, list[_Sending]] = {}
        # The stops and status queries that somebody waits for (``_same_waiting``).
        self._shared: dict[str, list[_Shared]] = {}
        self._request_numbers = itertools.count(1)
        # Never reused, also not after a refused command.
        self._command_numbers = itertools.count(1)

    def diagnostics(self) -> dict[str, object]:
        """Return counts of what this part holds: no identifier, no request."""
        return {
            "outputs_commanded": len(self._last_commands),
            "pending_commands": sum(map(len, self._pending.values())),
        }

    async def async_send_command(
        self,
        device_id: str,
        functions: Sequence[WireFunction],
        *,
        background: bool = False,
        urgent: bool = False,
        still_needed: Callable[[], bool] | None = None,
        on_sending: Callable[[], None] | None = None,
    ) -> CommandDelivery:
        """Send state functions to a device and wait for the acknowledgement.

        ``background`` marks delayed reconciliation queries, which are only
        sent when no user command or interactive query is waiting. ``urgent``
        gives a query the priority of a command.
        ``still_needed`` is checked right before sending; a superseded request
        is dropped without being sent. ``on_sending`` is called when it goes out.
        A command given by hand that waited too long behind a long request is
        dropped. One of an automation and a stop are sent late rather than never,
        unless a newer command for the same output waits by then: that one is sent
        instead, whoever gave it.

        A stop or a status query is not queued a second time while the same one
        waits: it ends with that one.

        A deferred command (status 201) gets no estimate and no status
        queries: until the device fetches the telegram, a query would be
        deferred as well, and the stream delivers the device's report later.
        """
        keys = {function.get("key") for function in functions}
        if background:
            priority = PRIORITY_BACKGROUND
        elif KEY_QUERY in keys and not urgent:
            priority = PRIORITY_QUERY
        else:
            priority = PRIORITY_COMMAND
        # One with a condition of its own stands for itself only.
        if (
            still_needed is not None
            or on_sending is not None
            or not keys & {KEY_STOP, KEY_QUERY}
        ):
            sending = self._prepare(device_id, functions, still_needed)
            sending.on_sending = on_sending
            return await self._async_run(sending, priority)
        shared = self._same_waiting(device_id, functions, priority)
        if shared is None:
            sending = self._prepare(device_id, functions, None)
            # Queued at once, like a command without a task of its own.
            task = asyncio.create_task(
                self._async_run(sending, priority), eager_start=True
            )
            shared = _Shared(
                sending, priority, self._radio.validity(device_id).before_sending, task
            )
            self._shared.setdefault(device_id, []).append(shared)
        return await self._async_result(shared)

    async def _async_result(self, shared: _Shared) -> CommandDelivery:
        """Wait for a request together with everybody else who asked for it.

        It keeps its place while anybody waits for it, whoever asked first.
        """
        shared.callers += 1
        try:
            await asyncio.wait({shared.task})
        finally:
            shared.callers -= 1
            if not shared.callers:
                self._forget(shared)
                if shared.task.cancel():
                    await asyncio.wait({shared.task})
        return shared.task.result()

    def _forget(self, shared: _Shared) -> None:
        device_id = shared.sending.device_id
        left = [one for one in self._shared[device_id] if one is not shared]
        if left:
            self._shared[device_id] = left
        else:
            del self._shared[device_id]

    def _same_waiting(
        self, device_id: str, functions: Sequence[WireFunction], priority: int
    ) -> _Shared | None:
        """Return the same stop or status query if that still waits for the radio.

        After a command that was given in between it would come too early, and one
        from before an outage is not sent any more.
        """
        pending = self._pending.get(device_id)
        newest = pending[-1].number if pending else 0
        for shared in self._shared.get(device_id, ()):
            sending = shared.sending
            if (
                sending.number >= newest
                and not sending.in_flight
                and not shared.task.done()
                and shared.priority == priority
                and list(sending.functions) == list(functions)
            ):
                try:
                    shared.still_valid()
                except HomeAssistantError:
                    continue
                return shared
        return None

    async def _async_run(self, sending: _Sending, priority: int) -> CommandDelivery:
        """Queue one request, send it and note what came of it."""
        device_id, functions = sending.device_id, sending.functions
        if not sending.is_query:
            self._pending.setdefault(device_id, []).append(sending)
        try:
            try:
                response = await self._async_send(sending, priority)
            except _Replaced:
                _LOGGER.debug(
                    "A late command to OPUS device %s was replaced by a newer one",
                    device_id,
                )
                return CommandDelivery.REPLACED
            except HomeAssistantError as err:
                self._note_failure(sending, err)
                raise
            for channel_id in protocol.stopped_channels(functions):
                self._feedback.stop_accepted(device_id, channel_id)
            delivery = self._classify(sending, response)
            self._plan_checks(sending, delivery)
        except BaseException:
            self._withdraw(sending)
            raise
        else:
            return delivery
        finally:
            self._finish(sending)

    def _prepare(
        self,
        device_id: str,
        functions: Sequence[WireFunction],
        still_needed: Callable[[], bool] | None,
    ) -> _Sending:
        """Work out what the request is and whose feedback it will need."""
        device = self._get_device(device_id)
        return _Sending(
            next(self._request_numbers),
            device_id,
            device,
            functions,
            any(function.get("key") == KEY_QUERY for function in functions),
            protocol.command_fields_by_channel(functions, device),
            still_needed,
            self._radio.seconds_of_others(),
        )

    def _is_replaced(self, sending: _Sending) -> bool:
        """Return whether a newer command is to be sent instead of a late one.

        The newer ones for the output must not expire then: an older command
        would have the last word.
        """
        waited = self._radio.seconds_of_others() - sending.others
        if sending.is_query or waited <= radio.COMMAND_MAX_QUEUE_SECONDS:
            return False
        pending = self._pending[sending.device_id]
        channel = protocol.channel_from_functions(sending.functions)
        newer = [
            other
            for other in pending[pending.index(sending) + 1 :]
            if protocol.channel_from_functions(other.functions) == channel
            # Dropped without a word if it is not wanted any more by then.
            and other.still_needed is None
        ]
        for other in newer:
            other.send_late = True
        if sending.still_needed is not None:
            return False
        for other in newer:
            if command_replaces(other.functions, sending.functions):
                return True
            # Blocked or released in between: the order matters.
            if not _MOVES_OR_SWITCHES & {item.get("key") for item in other.functions}:
                return False
        return False

    @callback
    def _remember_feedback(self, sending: _Sending) -> None:
        """Note the request and the feedback so far, right before it is sent.

        Runs while owning the request slot. Feedback for an earlier queued
        command cannot confirm this one.
        """
        device_id, functions = sending.device_id, sending.functions
        if sending.still_needed is not None and not sending.still_needed():
            raise request_error("request_cancelled", device_id, SUPERSEDED)
        if self._is_replaced(sending):
            raise _Replaced
        sending.in_flight = True
        self._sent.request_started(device_id)
        sending.sent_at = sent_at = monotonic()
        if sending.on_sending is not None:
            sending.on_sending()
        if sending.is_query:
            default = protocol.channel_from_functions(functions)
            if default is not None:
                self._runs.mark_queried(device_id, default, sent_at)
                self._changes.queried(device_id, default, sent_at)
                self._usage.queried(device_id, default)
        else:
            # Recorded before the answer: a command without one may have
            # reached the device.
            for channel_id in sending.fields_by_channel:
                sending.previous_commands[channel_id] = self.last_command(
                    device_id, channel_id
                )
                self._last_commands[device_id, channel_id] = (
                    next(self._command_numbers),
                    output_value(functions),
                )
            self._sent.sending(device_id, functions)
            self._changes.commanded(
                device_id, functions, ChangeSource.HOME_ASSISTANT, sent_at
            )
        sending.movements.update(
            self._feedback.start_movements(sending.device, functions, only_new=True)
        )
        for movement in sending.movements.values():
            movement.accepted = False
        sending.revisions.update(
            {
                (channel_id, name): self._feedback.revision(device_id, channel_id, name)
                for channel_id, names in sending.fields_by_channel.items()
                for name in names
            }
        )

    async def _async_send(self, sending: _Sending, priority: int) -> JsonObject:
        """Send the request once, when the radio is free for it."""
        device_id, functions = sending.device_id, sending.functions
        body = {"state": {"functions": list(functions)}}
        _LOGGER.debug("Sending command to OPUS device %s: %s", device_id, body)
        return await self._radio.async_request(
            device_id,
            lambda: self._client.async_put(
                OpusGatewayClient.device_path(device_id, "state"), body
            ),
            priority=priority,
            kind="status_query" if sending.is_query else "command",
            values=journal_values(functions),
            before_send=lambda: self._remember_feedback(sending),
            urgency=command_urgency(functions),
            move=blind_move(functions),
            sent_late=lambda: sending.send_late,
            expires=COMMANDED_BY_HAND.get()
            and not any(
                function.get("key") in (KEY_QUERY, KEY_STOP) for function in functions
            ),
        )

    def _note_failure(self, sending: _Sending, err: HomeAssistantError) -> None:
        """Take back what a refusal made untrue, and show a rejection."""
        device_id, device = sending.device_id, sending.device
        if sending.sent_at is not None and certainly_refused(err):
            # The device never got it. The radio slot was held since
            # the entry was made, so no newer one can be lost.
            self._changes.refused(device_id, sending.functions, sending.sent_at)
            for channel_id, previous in sending.previous_commands.items():
                self._last_commands[device_id, channel_id] = previous
        if err.translation_key in REQUEST_REJECTED_KEYS and device is not None:
            device.last_command_error = (err.translation_placeholders or {}).get(
                "reason"
            ) or "rejected"
            # A rejected cover command can repeat an accepted move.
            # ``_withdraw`` cleans up only moves this request started. Keep
            # checks for earlier moves intact.
            if device.entity_type != "cover" or sending.is_query:
                self._feedback.cancel_checks(device_id)
            self._show(device)
        elif err.translation_key == "request_timeout":
            # A missing acknowledgement only fails this entity action.
            _LOGGER.warning(
                "OPUS device %s did not acknowledge a %s within the timeout",
                log_text(device_id),
                "status query" if sending.is_query else "command",
            )

    def _classify(self, sending: _Sending, response: JsonObject) -> CommandDelivery:
        """Tell a command that went out from one the gateway keeps for later.

        A deferred command gets no estimate and no status checks.
        """
        if response_status(response) not in (
            SOFT_SMART_ACK_STATUS,
            TARGET_STATE_STATUS,
        ):
            return CommandDelivery.SENT
        device_id = sending.device_id
        _LOGGER.debug(
            "OPUS gateway queued the command for %s until the device "
            "wakes up (SoftSmartAck)",
            device_id,
        )
        for channel_id, movement in sending.movements.items():
            self._feedback.withdraw_movement(device_id, channel_id, movement)
        sending.movements.clear()
        sending.fields_by_channel = {}
        return CommandDelivery.DEFERRED

    def _plan_checks(self, sending: _Sending, delivery: CommandDelivery) -> None:
        """Wait for the reports an accepted command still owes."""
        device_id, device = sending.device_id, sending.device
        if device is None:
            return
        if delivery is CommandDelivery.SENT and sending.sent_at is not None:
            self._runs.start(device, sending.functions, sending.sent_at)
        if device.last_command_error is not None:
            device.last_command_error = None
            self._show(device)
        for channel_id, names in sending.fields_by_channel.items():
            unconfirmed = {
                name
                for name in names
                if self._feedback.revision(device_id, channel_id, name)
                == sending.revisions[channel_id, name]
            }
            if unconfirmed:
                self._feedback.expect(device_id, channel_id, fields=unconfirmed)
        for channel_id, movement in sending.movements.items():
            self._feedback.accept_movement(device_id, channel_id, movement)

    def _withdraw(self, sending: _Sending) -> None:
        """End the movements of a request that failed, with their checks."""
        device_id = sending.device_id
        for channel_id, movement in sending.movements.items():
            if self._feedback.withdraw_movement(device_id, channel_id, movement):
                self._feedback.cancel_checks(device_id, channel_id)
        for channel_id in protocol.stopped_channels(sending.functions):
            self._feedback.stop_failed(device_id, channel_id)

    def _finish(self, sending: _Sending) -> None:
        """Expect the echo of a request that got the radio, however it ended."""
        if not sending.is_query:
            pending = self._pending[sending.device_id]
            pending.remove(sending)
            if not pending:
                del self._pending[sending.device_id]
        if sending.sent_at is not None:
            self._sent.was_sent(
                sending.device_id,
                sending.functions,
                monotonic(),
                is_query=sending.is_query,
            )
        if sending.in_flight:
            self._sent.request_ended(sending.device_id)

    def _with_channel_if_needed(
        self,
        device_id: str,
        functions: Sequence[WireFunction],
        channel: int,
    ) -> list[WireFunction]:
        """Prepend the mandatory selector for multi-channel actuator commands."""
        device = self._get_device(device_id)
        if channel > 0 or (device is not None and device.channel_count > 1):
            return [{"key": KEY_CHANNEL, "value": str(channel)}, *functions]
        return list(functions)

    def _dim_functions(
        self, device_id: str, dim_value: int, *, transition: bool
    ) -> list[WireFunction]:
        """Return a dim command, with the ramping mode where the device has one."""
        functions: list[WireFunction] = [{"key": KEY_DIMMER, "value": str(dim_value)}]
        device = self._get_device(device_id)
        if device is not None and device.supports_ramping_mode:
            functions.append(
                {
                    "key": KEY_RAMPING_MODE,
                    "value": RAMPING_MODE_FADE if transition else RAMPING_MODE_SWITCH,
                }
            )
        return functions

    def output_command(
        self, device_id: str, channel: int, level: bool | int
    ) -> list[WireFunction]:
        """Return the command for one output: on/off, or a dimmer's percentage."""
        functions: list[WireFunction]
        if isinstance(level, bool):
            functions = [{"key": KEY_SWITCH, "value": "on" if level else "off"}]
        else:
            functions = self._dim_functions(device_id, level, transition=False)
        return self._with_channel_if_needed(device_id, functions, channel)

    def last_command(self, device_id: str, channel: int) -> tuple[int, str | None]:
        """Return the rising number and the output value of the last command sent."""
        return self._last_commands.get((device_id, channel), (0, None))

    async def async_turn_on(
        self,
        device_id: str,
        channel: int = 0,
        brightness: int | None = None,
        is_dimmable: bool = False,
        *,
        transition: bool = False,
    ) -> CommandDelivery:
        """Turn on a switch or light.

        Dimmers use dimValue, not switch (OPUS reference section 5.3).
        ``transition`` keeps the dimmer's own fade instead of switching at once.
        """
        functions: list[WireFunction]
        if brightness is not None or is_dimmable:
            functions = self._dim_functions(
                device_id,
                100 if brightness is None else brightness,
                transition=transition,
            )
        else:
            functions = [{"key": "switch", "value": "on"}]
        return await self.async_send_command(
            device_id, self._with_channel_if_needed(device_id, functions, channel)
        )

    async def async_turn_off(
        self,
        device_id: str,
        channel: int = 0,
        is_dimmable: bool = False,
        *,
        transition: bool = False,
    ) -> CommandDelivery:
        """Turn off a switch or light (dimmers: dimValue 0)."""
        functions: list[WireFunction]
        if is_dimmable:
            functions = self._dim_functions(device_id, 0, transition=transition)
        else:
            functions = [{"key": "switch", "value": "off"}]
        return await self.async_send_command(
            device_id, self._with_channel_if_needed(device_id, functions, channel)
        )

    async def async_set_cover_position(
        self,
        device_id: str,
        position: int,
        channel: int = 0,
        repositioning: str | None = None,
        angle: int | None = None,
        *,
        still_needed: Callable[[], bool] | None = None,
    ) -> CommandDelivery:
        """Set OPUS position (0 = open, 100 = closed).

        ``repositioning`` (D2-05 "Go to Position and Angle") makes the blind
        drive to an end position first (``firstUp``/``firstDown``) and so
        recalibrates its position tracking; ``direct`` is the default.
        ``angle`` (0-100) is sent in the same command, so the blind receives
        position and slat angle in one telegram.
        """
        functions: list[WireFunction] = [{"key": "position", "value": str(position)}]
        if angle is not None:
            functions.append({"key": KEY_ANGLE, "value": str(angle)})
        if repositioning is not None:
            functions.append({"key": KEY_REPOSITIONING, "value": repositioning})
        return await self.async_send_command(
            device_id,
            self._with_channel_if_needed(device_id, functions, channel),
            still_needed=still_needed,
        )

    async def async_set_handle_unlock(
        self,
        device_id: str,
        *,
        allowed: bool,
    ) -> CommandDelivery:
        """Unlock (``allowed``) or lock (``notAllowed``) a HOPPE AutoLock handle.

        The handle sleeps between uses; the gateway then queues the answer
        (201, SoftSmartAck) until the handle wakes up, e.g. when its button
        is pressed.

        Other reports of the handle say nothing about the stored answer. Without
        a clear result it is unknown until the gateway was asked: an unlocked
        handle must not look locked.
        """
        functions: list[WireFunction] = [
            {
                "key": KEY_UNLOCK,
                "value": UNLOCK_ALLOWED if allowed else UNLOCK_NOT_ALLOWED,
            }
        ]
        device = self._get_device(device_id)
        if device is None:
            return await self.async_send_command(device_id, functions)
        channel = device.get_or_create_channel(DEFAULT_CHANNEL)
        sent_with: float | None = None

        def sending() -> None:
            nonlocal sent_with
            sent_with = channel.unlock_allowed_at

        try:
            delivery = await self.async_send_command(
                device_id, functions, on_sending=sending
            )
        except (HomeAssistantError, asyncio.CancelledError) as err:
            if sent_with is not None and not (
                isinstance(err, HomeAssistantError) and certainly_refused(err)
            ):
                channel.set_unlock_allowed(None)
                self._read_unlock_answer(device_id)
            raise
        # The gateway stores the answer at once (200/201/202), even while the
        # handle sleeps; it takes effect at the handle's next request.
        if sent_with is None or sent_with == channel.unlock_allowed_at:
            channel.set_unlock_allowed(allowed)
        else:
            # It reported one meanwhile, and only it knows which was later.
            self._read_unlock_answer(device_id)
        return delivery

    async def async_set_cover_locking_mode(
        self,
        device_id: str,
        locking_mode: str,
        channel: int = 0,
    ) -> CommandDelivery:
        """Set the blockage of a blind (``block`` or ``unblock``).

        Position and angle keep their profile default ``noChange``.
        """
        functions: list[WireFunction] = [
            {"key": KEY_LOCKING_MODE, "value": locking_mode}
        ]
        return await self.async_send_command(
            device_id, self._with_channel_if_needed(device_id, functions, channel)
        )

    async def async_set_cover_tilt(
        self,
        device_id: str,
        tilt: int,
        channel: int = 0,
    ) -> CommandDelivery:
        """Set cover tilt angle."""
        functions: list[WireFunction] = [{"key": "angle", "value": str(tilt)}]
        return await self.async_send_command(
            device_id, self._with_channel_if_needed(device_id, functions, channel)
        )

    async def async_stop_cover(
        self,
        device_id: str,
        channel: int = 0,
        *,
        still_needed: Callable[[], bool] | None = None,
    ) -> CommandDelivery:
        """Stop cover movement.

        Only for a stop nobody pressed: ``still_needed`` tells right before the
        sending whether the blind is still on the run that is to be stopped.
        """
        self._feedback.prepare_stop(device_id, channel)
        functions: list[WireFunction] = [{"key": KEY_STOP, "value": "true"}]
        return await self.async_send_command(
            device_id,
            self._with_channel_if_needed(device_id, functions, channel),
            still_needed=still_needed,
        )

    async def async_query_device_status(
        self,
        device_id: str,
        channel: int = 0,
        *,
        background: bool = False,
        urgent: bool = False,
        still_needed: Callable[[], bool] | None = None,
    ) -> CommandDelivery:
        """Query the current device status."""
        functions: list[WireFunction] = [{"key": KEY_QUERY, "value": "status"}]
        return await self.async_send_command(
            device_id,
            self._with_channel_if_needed(device_id, functions, channel),
            background=background,
            urgent=urgent,
            still_needed=still_needed,
        )

    async def async_set_climate_setpoint(
        self,
        device_id: str,
        temperature: float,
    ) -> CommandDelivery:
        """Set the temperature setpoint for a climate device."""
        return await self.async_send_command(
            device_id, [{"key": "temperatureSetpoint", "value": str(temperature)}]
        )

    async def async_set_climate_mode(
        self,
        device_id: str,
        mode: str,
    ) -> CommandDelivery:
        """Set the heater mode for a climate device."""
        return await self.async_send_command(
            device_id, [{"key": "heaterMode", "value": mode}]
        )
