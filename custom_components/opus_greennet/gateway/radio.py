"""The radio of the gateway: one request at a time, commands first."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Coroutine, Mapping
from dataclasses import dataclass
from time import monotonic
from typing import Final

from homeassistant.exceptions import HomeAssistantError

from ..api import PRIORITY_COMMAND, BlindMove, OpusApiError, PriorityLock, RadioHold
from ..wire import JsonObject
from .errors import request_error
from .radio_journal import RadioJournal

_LOGGER = logging.getLogger(__name__)

# A command given by hand that had to wait longer than this for something the
# integration read or wrote is not sent any more: nobody expects it that late.
COMMAND_MAX_QUEUE_SECONDS = 8.0
# More waiting commands given by hand than this come from something that runs wild,
# a program with a login of its own for example. Automations are not counted.
MAX_WAITING_COMMANDS = 500
# Requests that occupy the radio for a moment only. The others talk to the
# device itself (ReCom) or change the gateway's device list.
SHORT_REQUEST_KINDS: Final = frozenset({"command", "status_query"})
# Requests that change what the gateway has stored about its devices.
CHANGING_REQUEST_KINDS: Final = frozenset(
    {
        "configuration_write",
        "device_adoption",
        "device_delete",
        "device_rename",
        "link_tables_write",
        "repeater_state_write",
    }
)


@dataclass(frozen=True, slots=True)
class RequestValidity:
    """Tell whether a request is still wanted; both raise if it is not."""

    # Called when the request is queued and again right before it is sent.
    before_sending: Callable[[], None]
    # Called when the gateway has answered.
    after_answer: Callable[[], None]


class RadioChannel:
    """Own the single request in flight of one gateway and the queue behind it.

    It knows neither devices nor entities: a device ID is only a name for
    messages and for ``validity``.
    """

    def __init__(
        self,
        journal: RadioJournal,
        *,
        validity: Callable[[str], RequestValidity],
        translate_error: Callable[[OpusApiError, str], HomeAssistantError],
    ) -> None:
        """Initialize a free channel.

        ``validity`` is asked once for every request, when it is queued.
        ``translate_error`` turns a failed request into the error for the user.
        """
        self._journal = journal
        self._validity = validity
        self._translate_error = translate_error
        # One radio request in flight at a time, dispatched by priority.
        self._queue = PriorityLock()
        # Cleared while only commands may be sent, see ``commands_only``.
        self._slow_requests_allowed = asyncio.Event()
        self._slow_requests_allowed.set()
        # How long requests other than commands have held it, and since when one
        # does. A command compares both to tell what it waited for.
        self._other_seconds = 0.0
        self._other_since: float | None = None
        self._waiting_commands = 0
        # Counts up when a request that changes something stored is sent and again
        # when it is over: an odd number tells that one is on its way.
        self._stored_changes = 0
        self._closed = False

    def diagnostics(self) -> dict[str, object]:
        """Return counts of what this part holds: no identifier, no request."""
        return {
            "queue_depth": self._queue.queue_depth,
            "waiting_commands": self._waiting_commands,
            "commands_only": not self._slow_requests_allowed.is_set(),
            "stored_changes": self._stored_changes,
            "closed": self._closed,
        }

    def close(self) -> None:
        """Let go of what is held back, for unloading.

        Requests that still wait are not sent: their ``validity`` ends them.
        """
        self._closed = True
        self._slow_requests_allowed.set()

    @property
    def queue_depth(self) -> int:
        """Return the number of requests that wait for the slot."""
        return self._queue.queue_depth

    @property
    def stored_changes(self) -> int:
        """Return a counter that is odd while a change of stored data is on its way."""
        return self._stored_changes

    def validity(self, device_id: str) -> RequestValidity:
        """Return what tells later whether work for a device is still wanted."""
        return self._validity(device_id)

    def set_hold(self, hold: RadioHold) -> None:
        """Hold back requests that would delay a command that must follow soon.

        A settings read or write can occupy the radio for 45 seconds.
        """
        self._queue.set_hold(hold)

    def commands_only(self, active: bool) -> None:
        """Hold back everything but commands while a blind moves on request.

        Reading or writing the settings of a device can take 45 seconds, and a
        stop command would have to wait for it. A request that is already on
        its way is not interrupted.
        """
        if active and not self._closed:
            self._slow_requests_allowed.clear()
        else:
            self._slow_requests_allowed.set()

    async def _async_take_slot(
        self,
        priority: int,
        *,
        long: bool,
        urgency: int,
        device_id: str,
        move: BlindMove,
    ) -> None:
        """Wait for the single in-flight slot."""
        while True:
            # Taking over or deleting a device has the priority of a command, but
            # can take as long as reading its settings.
            slow = long or priority > PRIORITY_COMMAND
            if slow:
                await self._slow_requests_allowed.wait()
            await self._queue.acquire(
                priority, long=long, urgency=urgency, device_id=device_id, move=move
            )
            if not slow or self._slow_requests_allowed.is_set():
                return
            # Held back while it was queued: let the commands behind it pass.
            self._queue.release()

    async def async_request(
        self,
        device_id: str,
        request: Callable[[], Coroutine[object, object, JsonObject]],
        *,
        priority: int,
        kind: str,
        values: Mapping[str, object] | None = None,
        before_send: Callable[[], None] | None = None,
        expires: bool = False,
        urgency: int = 0,
        move: BlindMove = BlindMove.NONE,
        sent_late: Callable[[], bool] = lambda: False,
    ) -> JsonObject:
        """Run one radio request while owning the single in-flight slot.

        ``kind`` and ``values`` (what is sent, key and value) are recorded in the
        diagnostics journal and the debug log; ``kind`` also tells a command from
        everything else. ``expires`` drops a command that waited too long behind
        something else than other commands. ``urgency`` lets it overtake others of
        the same priority, except earlier ones for the same device. ``move`` lets a
        blind that opens go before those that move elsewhere. ``sent_late`` tells
        before the sending whether it must go out although it waited too long.
        """
        validity = self._validity(device_id)
        validity.before_sending()
        if expires and self._waiting_commands >= MAX_WAITING_COMMANDS:
            raise request_error("gateway_busy", device_id)
        others = self.seconds_of_others()
        queued_at = monotonic()
        self._waiting_commands += expires
        try:
            await self._async_take_slot(
                priority,
                long=kind not in SHORT_REQUEST_KINDS,
                urgency=urgency,
                device_id=device_id,
                move=move,
            )
        finally:
            self._waiting_commands -= expires
        try:
            waited = monotonic() - queued_at
            if waited > 1.0:
                _LOGGER.debug(
                    "OPUS request for %s waited %.2fs in the queue "
                    "(priority %d, %d still queued)",
                    device_id,
                    waited,
                    priority,
                    self._queue.queue_depth,
                )
            validity.before_sending()
            if (
                expires
                and self.seconds_of_others() - others > COMMAND_MAX_QUEUE_SECONDS
                and not sent_late()
            ):
                raise request_error("command_expired", device_id)
            if before_send is not None:
                before_send()
            if kind != "command":
                self._other_since = monotonic()
            self._stored_changes += kind in CHANGING_REQUEST_KINDS
            started = monotonic()
            try:
                result = await request()
            except OpusApiError as err:
                self._journal.record(
                    device_id,
                    kind,
                    priority,
                    values,
                    waited=waited,
                    started=started,
                    error=err,
                )
                raise self._translate_error(err, device_id) from err
            except asyncio.CancelledError as err:
                # The request may have reached the gateway: recorded, not undone.
                self._journal.record(
                    device_id,
                    kind,
                    priority,
                    values,
                    waited=waited,
                    started=started,
                    error=err,
                )
                raise
            self._journal.record(
                device_id,
                kind,
                priority,
                values,
                waited=waited,
                started=started,
                result=result,
            )
            validity.after_answer()
            return result
        finally:
            # Only whoever holds the slot sets these.
            self._stored_changes += self._stored_changes % 2
            self._other_seconds = self.seconds_of_others()
            self._other_since = None
            self._queue.release()

    def seconds_of_others(self) -> float:
        """Return how long the slot was held by anything but commands so far."""
        if self._other_since is None:
            return self._other_seconds
        return self._other_seconds + monotonic() - self._other_since
