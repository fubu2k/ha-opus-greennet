"""What was sent over the radio and how the gateway answered, for diagnostics."""

from __future__ import annotations

import asyncio
import logging
from collections import deque
from collections.abc import Callable, Mapping
from time import monotonic

from homeassistant.util import dt as dt_util

from ..api import (
    PRIORITY_BACKGROUND,
    PRIORITY_COMMAND,
    PRIORITY_QUERY,
    OpusAuthError,
    OpusConnectionError,
    OpusResponseError,
    OpusTimeoutError,
    response_status,
)
from ..const import SOFT_SMART_ACK_STATUS, TARGET_STATE_STATUS
from ..wire import JsonObject, object_items

_LOGGER = logging.getLogger(__name__)

# Radio requests (and the feedback that confirmed a command) kept for the
# diagnostics download, oldest dropped first. Memory only, never persisted.
RADIO_JOURNAL_SIZE = 300
# Longest gateway text and string value kept in one journal entry.
JOURNAL_TEXT_LENGTH = 200
JOURNAL_VALUE_LENGTH = 64
JOURNAL_VALUE_COUNT = 20
_PRIORITY_NAMES = {
    PRIORITY_COMMAND: "command",
    PRIORITY_QUERY: "query",
    PRIORITY_BACKGROUND: "background",
}


def journal_values(items: object) -> dict[str, object]:
    """Return ``{key: value}`` of ``[{"key": ..., "value": ...}]`` for the journal.

    Only what the integration sends itself is of interest, so scalars are kept
    (strings shortened) and any other value is replaced by its type name. A
    value of a malformed list is skipped.
    """
    values: dict[str, object] = {}
    for item in object_items(items)[:JOURNAL_VALUE_COUNT]:
        key = item.get("key")
        if not isinstance(key, str):
            continue
        value = item.get("value")
        if isinstance(value, str):
            values[key] = value[:JOURNAL_VALUE_LENGTH]
        elif isinstance(value, bool | int | float) or value is None:
            values[key] = value
        else:
            values[key] = f"<{type(value).__name__}>"
    return values


class RadioJournal:
    """Own the last radio requests of one gateway.

    Memory only. Nothing reads it to decide anything.
    """

    def __init__(self, mask: Callable[[str], str]) -> None:
        """Start empty. ``mask`` hides the identifiers of the gateway in a text."""
        self._mask = mask
        self._entries: deque[dict[str, object]] = deque(maxlen=RADIO_JOURNAL_SIZE)
        self._seq = 0

    def diagnostics(self) -> dict[str, object]:
        """Return counts of what this part holds: no identifier, no request."""
        return {"entries": len(self._entries), "recorded": self._seq}

    def entries(self) -> list[dict[str, object]]:
        """Return a copy of the entries, oldest first."""
        return [dict(entry) for entry in self._entries]

    def note(self, device_id: str, kind: str, **fields: object) -> dict[str, object]:
        """Add an entry and return it."""
        self._seq += 1
        entry: dict[str, object] = {
            "seq": self._seq,
            "at": dt_util.utcnow().isoformat(),
            "device_id": device_id,
            "request": kind,
            **fields,
        }
        self._entries.append(entry)
        return entry

    def record(
        self,
        device_id: str,
        kind: str,
        priority: int,
        values: Mapping[str, object] | None,
        *,
        waited: float,
        started: float,
        result: JsonObject | None = None,
        error: BaseException | None = None,
    ) -> None:
        """Record how one request that reached the radio slot ended.

        The gateway's answer is not the device's state: ``ok`` only says that
        the gateway accepted the request, ``deferred`` that it stored it for a
        sleeping device. Gateway texts are untrusted data and kept short.
        """
        http_status: int | None = None
        gateway_status: int | None = None
        gateway_code: int | None = None
        message: str | None = None
        if error is None:
            outcome = "ok"
            try:
                gateway_status = response_status(result) if result else None
            except ValueError:
                gateway_status = None
            if gateway_status in (SOFT_SMART_ACK_STATUS, TARGET_STATE_STATUS):
                outcome = "deferred"
        elif isinstance(error, asyncio.CancelledError):
            outcome = "cancelled"
        elif isinstance(error, OpusAuthError):
            outcome = "auth_rejected"
        elif isinstance(error, OpusTimeoutError):
            outcome = "timeout"
        elif isinstance(error, OpusConnectionError):
            outcome = "connection_error"
        elif isinstance(error, OpusResponseError):
            outcome = "rejected"
            http_status = error.http_status
            gateway_status = error.gateway_status
            gateway_code = error.gateway_code
            message = self._mask(error.reason)[:JOURNAL_TEXT_LENGTH]
        else:
            outcome = "error"
        if message is None and error is not None:
            message = self._mask(str(error))[:JOURNAL_TEXT_LENGTH] or None
        duration_ms = round((monotonic() - started) * 1000, 1)
        waited_ms = round(waited * 1000, 1)
        priority_name = _PRIORITY_NAMES.get(priority, str(priority))
        entry = self.note(
            device_id,
            kind,
            priority=priority_name,
            outcome=outcome,
            http_status=http_status,
            gateway_status=gateway_status,
            gateway_code=gateway_code,
            message=message,
            duration_ms=duration_ms,
            waited_ms=waited_ms,
        )
        if values:
            entry["values"] = dict(values)
        _LOGGER.debug(
            "OPUS radio request: device=%s request=%s priority=%s outcome=%s "
            "http_status=%s gateway_status=%s duration_ms=%s waited_ms=%s "
            "values=%s message=%r",
            device_id,
            kind,
            priority_name,
            outcome,
            http_status,
            gateway_status,
            duration_ms,
            waited_ms,
            dict(values) if values else None,
            message,
        )
