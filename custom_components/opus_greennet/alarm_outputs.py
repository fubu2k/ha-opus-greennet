"""Outputs that an alarm system or a siren is connected to.

A switching actuator does not tell what hangs on it, so the user says it. They
are kept in the options of the config entry, as device ID and channel. Nothing
here ever switches them, and what looks for or chooses many actuators at once
leaves them out.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Final

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback

from .const import DOMAIN

CONF_ALARM_OUTPUTS: Final = "alarm_outputs"
_OUTPUT_RE = re.compile(r"[0-9A-F]{8}_\d{1,3}")


def valid_outputs(value: object) -> set[str]:
    """Return what names an output; a file can hold anything."""
    if not isinstance(value, list | tuple | set | frozenset):
        return set()
    return {
        key.upper()
        for key in value
        if isinstance(key, str) and _OUTPUT_RE.fullmatch(key.upper())
    }


def alarm_outputs(entry: ConfigEntry) -> set[str]:
    """Return the outputs with an alarm system, with upper-case device IDs."""
    return valid_outputs(entry.options.get(CONF_ALARM_OUTPUTS))


def is_alarm(entry: ConfigEntry, device_id: str, channel: int | None) -> bool:
    """Return whether an alarm system hangs on this output."""
    return f"{device_id.upper()}_{channel}" in alarm_outputs(entry)


@callback
def async_alarm_outputs_anywhere(hass: HomeAssistant) -> set[str]:
    """Return the marked outputs of all gateways.

    Two gateways can know the same actuator, and the user says it only once.
    """
    return {
        output
        for entry in hass.config_entries.async_entries(DOMAIN)
        for output in alarm_outputs(entry)
    }


@callback
def async_is_alarm_anywhere(
    hass: HomeAssistant, device_id: str, channel: int | None
) -> bool:
    """Return whether an alarm system hangs on this output, whoever switches it."""
    return f"{device_id.upper()}_{channel}" in async_alarm_outputs_anywhere(hass)


@callback
def async_store_alarms(
    hass: HomeAssistant, entry: ConfigEntry, outputs: Iterable[str]
) -> None:
    """Replace the outputs with an alarm system."""
    options = {k: v for k, v in entry.options.items() if k != CONF_ALARM_OUTPUTS}
    if chosen := valid_outputs(set(outputs)):
        options[CONF_ALARM_OUTPUTS] = sorted(chosen)
    if options != dict(entry.options):
        hass.config_entries.async_update_entry(entry, options=options)


@callback
def async_forget_alarms(
    hass: HomeAssistant, entry: ConfigEntry, device_id: str
) -> None:
    """Forget what hangs on a device that is removed."""
    prefix = f"{device_id.upper()}_"
    left = {key for key in alarm_outputs(entry) if not key.startswith(prefix)}
    async_store_alarms(hass, entry, left)
