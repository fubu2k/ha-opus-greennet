"""The commands of this integration, to tell their echo from other commands."""

from __future__ import annotations

import math
from collections.abc import Sequence

from .. import protocol
from ..last_change import same_targets
from ..wire import WireFunction

# The gateway echoes every command it sends as a "to" telegram. The echo of
# this integration's own command can arrive just after the HTTP
# acknowledgement; within this time an echo with the same content is not
# mistaken for a command from another controller.
OWN_COMMAND_ECHO_SECONDS = 2.0


class SentCommands:
    """Know which commands the gateway will report although they are ours."""

    def __init__(self) -> None:
        """Initialize without a command."""
        # Devices with a request of ours that has no answer yet.
        self._waiting: set[str] = set()
        # The last command sent to each device and until when it can have an echo.
        self._last: dict[str, tuple[Sequence[WireFunction], float]] = {}
        self._echoes: dict[str, list[tuple[float, frozenset[object]]]] = {}

    def diagnostics(self) -> dict[str, object]:
        """Return counts of what this part holds: no identifier, no request."""
        return {
            "requests_on_their_way": len(self._waiting),
            "last_commands": len(self._last),
            "devices_with_echoes": len(self._echoes),
        }

    def is_waiting(self, device_id: str) -> bool:
        """Return whether a request to the device has no answer yet."""
        return device_id in self._waiting

    def request_started(self, device_id: str) -> None:
        """Note that a request to the device is about to be sent."""
        self._waiting.add(device_id)

    def request_ended(self, device_id: str) -> None:
        """Note that a request to the device was answered or given up."""
        self._waiting.discard(device_id)

    def sending(self, device_id: str, functions: Sequence[WireFunction]) -> None:
        """Note a command right before it is sent."""
        self._last[device_id] = (functions, math.inf)

    def was_sent(
        self,
        device_id: str,
        functions: Sequence[WireFunction],
        now: float,
        *,
        is_query: bool,
    ) -> None:
        """Expect the echo of a request that ended, for a short time."""
        self._expect_echo(device_id, functions, now)
        if not is_query:
            self._last[device_id] = (functions, now + OWN_COMMAND_ECHO_SECONDS)

    def is_from_elsewhere(
        self, device_id: str, functions: Sequence[WireFunction], now: float
    ) -> bool:
        """Return whether another controller sent this command.

        A telegram that asks for the same as our last command is taken for its
        echo, also if the gateway writes it in another way.
        """
        own, until = self._last.get(device_id, ((), 0.0))
        if now <= until and same_targets(own, functions):
            return False
        if until != math.inf:
            # Ours is over; the same once more is no echo of it.
            self._last.pop(device_id, None)
        return True

    def forget(self, device_id: str) -> None:
        """Expect no echo from a device any more."""
        self._echoes.pop(device_id, None)

    def _expect_echo(
        self,
        device_id: str,
        functions: Sequence[WireFunction],
        now: float,
    ) -> None:
        """Remember an outbound target command briefly to ignore its echo."""
        signature = protocol.command_signature(functions)
        if not signature:
            return
        sent = [entry for entry in self._echoes.get(device_id, []) if entry[0] > now]
        sent.append((now + OWN_COMMAND_ECHO_SECONDS, signature))
        self._echoes[device_id] = sent

    def is_echo(
        self, device_id: str, functions: Sequence[WireFunction], now: float
    ) -> bool:
        """Consume a recent own command whose echo these functions are."""
        sent = [entry for entry in self._echoes.get(device_id, []) if entry[0] > now]
        signature = protocol.command_signature(functions)
        match = next((entry for entry in sent if entry[1] == signature), None)
        if match is not None:
            sent.remove(match)
        if sent:
            self._echoes[device_id] = sent
        else:
            self._echoes.pop(device_id, None)
        return match is not None
