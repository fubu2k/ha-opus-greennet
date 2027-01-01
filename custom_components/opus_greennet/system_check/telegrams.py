"""Prepare the radio log of one device for the page.

The gateway keeps the telegrams since its last restart, oldest first. Reading them
sends nothing over the radio. The result holds codes and values only; the page puts
them into words.
"""

from __future__ import annotations

from collections.abc import Iterable
from statistics import median
from typing import Any, Final

from ..const import (
    KEY_CHANNEL,
    KEY_QUERY,
    KEY_REPOSITIONING,
    KEY_STOP,
    KNOWN_STATE_KEYS,
)
from ..protocol import metadata_text, reman_session_end
from ..radio_path import DBM_RANGE, repeater_level
from ..wire import JsonObject, as_object, object_items, string_key
from .checks import gateway_time, parse_time

# A busy device can have thousands; the page shows the newest.
MOST_ENTRIES: Final = 500
MOST_FUNCTIONS: Final = 12
MOST_CHARACTERS: Final = 40
# Every report of a switch says that its rocker works; that is no news.
KEY_LOCAL_CONTROL: Final = "localControl"
# Other functions are named without their value: it could be a code.
SHOWN_KEYS: Final = KNOWN_STATE_KEYS | {
    KEY_QUERY,
    KEY_REPOSITIONING,
    KEY_STOP,
}


def telegram_log(document: JsonObject) -> dict[str, Any] | None:
    """Return the telegrams, newest first, and what they say about the reception.

    None stands for an answer without a list.
    """
    if not isinstance(document.get("telegrams"), list):
        return None
    # The oldest are dropped first; an entry without a time cannot be placed.
    entries = [
        entry
        for telegram in object_items(document.get("telegrams"))
        if (entry := _entry(telegram)) is not None
    ]
    entries.sort(key=lambda entry: entry["at"], reverse=True)
    now = gateway_time(document)
    return {
        "read_at": now.isoformat() if now else None,
        "since": entries[-1]["at"].isoformat() if entries else None,
        "total": len(entries),
        "ways": _ways(entries),
        "telegrams": [
            {**entry, "at": entry["at"].isoformat()} for entry in entries[:MOST_ENTRIES]
        ],
    }


def _entry(telegram: JsonObject) -> dict[str, Any] | None:
    direction = telegram.get("direction")
    at = parse_time(telegram.get("timestamp"))
    if at is None or direction not in ("from", "to"):
        return None
    entry: dict[str, Any] = {"at": at, "sent": direction == "to"}
    if (session := reman_session_end(telegram)) is not None:
        # Its status is the result, not the number of repeaters.
        return entry | {
            "functions": [],
            "session": session.result or "unknown",
            "level": None,
            "dbm": session.dbm if session.dbm in DBM_RANGE else None,
        }
    info = as_object(telegram.get("telegramInfo")) or {}
    dbm = info.get("dbm")
    # A sent telegram has a strength of 0 and has not been anywhere yet.
    heard = not entry["sent"] and isinstance(dbm, int) and dbm in DBM_RANGE
    return entry | {
        "functions": _functions(telegram),
        "session": None,
        "level": repeater_level(info) if heard else None,
        "dbm": dbm if heard else None,
    }


def _functions(telegram: JsonObject) -> list[dict[str, Any]]:
    """Return what the telegram says, as far as the page may show it."""
    functions = object_items(telegram.get("functions"))
    if any(function.get("key") != KEY_LOCAL_CONTROL for function in functions):
        functions = [
            function
            for function in functions
            if (function.get("key"), function.get("value")) != (KEY_LOCAL_CONTROL, "on")
        ]
    default = next(
        (f.get("value") for f in functions if f.get("key") == KEY_CHANNEL), None
    )
    return [
        {
            "key": metadata_text(key)[:MOST_CHARACTERS],
            "value": _value(function.get("value")) if key in SHOWN_KEYS else None,
            "unit": metadata_text(function.get("unit"))[:MOST_CHARACTERS],
            "channel": _channel(function.get("channel", default)),
        }
        for function in functions
        if (key := string_key(function, "key")) and key != KEY_CHANNEL
    ][:MOST_FUNCTIONS]


def _value(value: object) -> str | float | None:
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, (int, float)):
        return value
    return metadata_text(value)[:MOST_CHARACTERS] or None


def _channel(value: object) -> int | None:
    """Return the output counted from 1, like the entities."""
    text = str(value)
    return (
        int(text) + 1 if text.isascii() and text.isdigit() and len(text) < 3 else None
    )


def _ways(entries: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return how the received telegrams came, one line per number of repeaters."""
    levels: dict[int | None, list[int]] = {}
    for entry in entries:
        if entry["dbm"] is not None and entry["session"] is None:
            levels.setdefault(entry["level"], []).append(entry["dbm"])
    return [
        {
            "level": level,
            "count": len(values),
            "median": round(median(values)),
            "weakest": min(values),
        }
        for level, values in sorted(
            levels.items(), key=lambda item: 9 if item[0] is None else item[0]
        )
    ]
