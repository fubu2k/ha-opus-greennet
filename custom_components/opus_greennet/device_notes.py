"""Notes people write about their devices, such as where an actuator is built in.

They are kept in the options of the config entry, by device ID. Nothing here is
sent to the gateway, and a note is never logged or part of the diagnostics.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback

CONF_DEVICE_NOTES = "device_notes"
MAX_NOTE_LENGTH = 500
_DEVICE_ID_RE = re.compile("[0-9A-Fa-f]{8}")
_JOINERS = "\u200c\u200d"


def clean_note(text: str) -> str:
    """Return a note without characters nobody can see; line breaks stay."""
    lines = re.sub(r"\r\n?", "\n", text).replace("\t", " ").split("\n")
    shown = (
        # The joiners hold some letters and emojis together.
        "".join(
            c if c.isprintable() or c in _JOINERS else " "
            for c in line
            if c.isprintable() or c in _JOINERS or c.isspace()
        ).rstrip()
        for line in lines
    )
    return "\n".join(shown).strip()


def valid_notes(value: Any) -> dict[str, str]:
    """Return the usable notes by device ID; a file can hold anything."""
    return {
        device_id: note
        for device_id, text in (value if isinstance(value, Mapping) else {}).items()
        if isinstance(device_id, str)
        and _DEVICE_ID_RE.fullmatch(device_id)
        and isinstance(text, str)
        and (note := clean_note(text))
        and len(note) <= MAX_NOTE_LENGTH
    }


def device_notes(entry: ConfigEntry) -> dict[str, str]:
    """Return the notes of a gateway's devices, by upper-case device ID."""
    notes = valid_notes(entry.options.get(CONF_DEVICE_NOTES))
    return {device_id.upper(): note for device_id, note in notes.items()}


@callback
def async_store_notes(
    hass: HomeAssistant, entry: ConfigEntry, notes: Mapping[str, str]
) -> None:
    """Replace all notes of a gateway's devices."""
    options = {k: v for k, v in entry.options.items() if k != CONF_DEVICE_NOTES}
    if notes:
        options[CONF_DEVICE_NOTES] = dict(notes)
    hass.config_entries.async_update_entry(entry, options=options)


@callback
def async_set_note(
    hass: HomeAssistant, entry: ConfigEntry, device_id: str, note: str
) -> None:
    """Keep the note of one device; an empty one removes it."""
    notes = device_notes(entry)
    notes.pop(device_id.upper(), None)
    if note:
        notes[device_id.upper()] = note
    async_store_notes(hass, entry, notes)
