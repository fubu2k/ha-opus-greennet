"""The devices of a gateway backup as a CSV file that Excel opens directly.

Like the emergency sheet it holds no key, no password and no whole gateway ID, and
Home Assistant does not store it. The backup is not trusted here either: a device
can be named like a formula.
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Callable, Collection, Mapping
from typing import Any

from .emergency_sheet import (
    article,
    id_ending,
    link_text,
    name_and_room,
    natural_key,
    settings_text,
    strangers,
    type_text,
)
from .gateway_engine import (
    STORED_TIME_RE,
    Places,
    as_objects,
    as_text,
    device_id,
)
from .saved_device import device_labels, saved_devices
from .texts import LANGUAGE, tr

# Excel takes the encoding from it.
BOM = "\ufeff"
# What starts a formula, also in the wide letters of East Asian keyboards.
FORMULA_STARTS = ("=", "+", "-", "@", "\uff1d", "\uff0b", "\uff0d", "\uff20")
# An Excel of another language splits at the other separator and only heeds the quotes
# of the first column. The rest of a text then begins a cell of its own.
SPLIT_FORMULA_RE = re.compile(
    rf"([;,][\s\"']*)(?=[{re.escape(''.join(FORMULA_STARTS))}])"
)
# Excel turns a digit with nothing but these words into a number, a date or a time,
# for example 007, 1-2, 05E00001 or "5. Mai", and these words alone into a value.
VALUE_WORDS = frozenset(
    [
        "e",
        "am",
        "pm",
        "jan",
        "januar",
        "january",
        "feb",
        "februar",
        "february",
        "mrz",
        "mar",
        "m\u00e4r",
        "m\u00e4rz",
        "march",
        "apr",
        "april",
        "mai",
        "may",
        "jun",
        "juni",
        "june",
        "jul",
        "juli",
        "july",
        "aug",
        "august",
        "sep",
        "sept",
        "september",
        "okt",
        "oct",
        "oktober",
        "october",
        "nov",
        "november",
        "dez",
        "dec",
        "dezember",
        "december",
    ]
)
BOOLEANS = frozenset(("true", "false", "wahr", "falsch"))
WORD_RE = re.compile(r"[^\W\d_]+")
CONTROL_RE = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]+")


def _literal(text: str) -> str:
    """Return a cell that Excel shows exactly like this; quotes cannot end it."""
    escaped = text.replace('"', '""')
    return f'="{escaped}"'


def _is_converted(text: str) -> bool:
    """Tell whether Excel would show something else than this text."""
    words = {word.casefold() for word in WORD_RE.findall(text)}
    return text.casefold() in BOOLEANS or (
        any(char.isdecimal() for char in text) and words <= VALUE_WORDS
    )


def text_cell(text: str) -> str:
    """Return a text as a cell that is neither run nor converted."""
    text = CONTROL_RE.sub(" ", text).strip()
    text = SPLIT_FORMULA_RE.sub(r"\1'", text)
    if text.startswith(FORMULA_STARTS):
        return f"'{text}"
    return _literal(text) if _is_converted(text) else text


def _signal_cell(device: Mapping[str, Any], *, german: bool) -> str:
    """Return the strength of the last telegram as a number, empty if unknown."""
    dbm = device.get("dbm")
    # 0 stands for "no value", as everywhere in this protocol.
    if isinstance(dbm, bool) or not isinstance(dbm, (int, float)) or not dbm:
        return ""
    return f"{dbm:g}".replace(".", ",") if german else f"{dbm:g}"


def _last_seen_cell(device: Mapping[str, Any]) -> str:
    """Return the gateway's own time in the form every Excel reads as a date."""
    time = STORED_TIME_RE.match(as_text(device.get("lastSeen")) or "")
    return " ".join(time.groups()) if time else ""


def device_csv(
    backup: Mapping[str, Any],
    places: Places,
    gateways: Collection[str],
    mask: Callable[[str], str],
    notes: Mapping[str, str] | None = None,
) -> dict[str, str]:
    """Return the content of the file, in the language of the request.

    ``mask`` hides whole gateway IDs in texts such as names. ``notes`` are those of
    today in Home Assistant, by upper-case device ID.
    """
    notes = notes or {}
    german = LANGUAGE.get() == "de"
    found = saved_devices(backup)
    labels = device_labels(found, places)
    unknown = strangers(found, labels)
    raw = {device_id(d): d for d in as_objects(backup.get("devices"))}
    rows = []
    for key, device in found.items():
        name, room = name_and_room(device, places)
        links = [
            f"{title}: {link_text(link, side, labels, gateways, unknown)}"
            for side, title in (
                ("inbound", tr("Switched by")),
                ("outbound", tr("Reports to")),
            )
            for link in device.links[side]
        ]
        texts = (type_text(device.eep), settings_text(device), " · ".join(links))
        kind, settings, linked = (text_cell(mask(text)) for text in texts)
        cells = [
            text_cell(mask(name)),
            text_cell(mask(room)),
            kind,
            *map(text_cell, article(device)),
            # The gateway itself can be in the list.
            _literal(key) if mask(key) == key else id_ending(key),
            _last_seen_cell(raw[key]),
            _signal_cell(raw[key], german=german),
            settings,
            linked,
            text_cell(mask(notes.get(key.upper(), ""))),
        ]
        rows.append(((not room, natural_key(room), natural_key(name)), cells))
    rows.sort(key=lambda row: row[0])
    # A German Excel splits at semicolons, an English one at commas.
    output = io.StringIO()
    # All in quotes: then most programs do not split a name.
    writer = csv.writer(output, delimiter=";" if german else ",", quoting=csv.QUOTE_ALL)
    writer.writerow(
        [
            tr("Name"),
            tr("Room"),
            tr("Type"),
            tr("Article number"),
            tr("Product status"),
            tr("Device ID"),
            tr("Last message"),
            tr("Signal (dBm)"),
            tr("Settings"),
            tr("Links"),
            tr("Your note"),
        ]
    )
    writer.writerows(cells for _, cells in rows)
    return {"content": BOM + output.getvalue()}
