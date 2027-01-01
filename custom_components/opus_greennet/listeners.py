"""Listeners that are only needed while a gateway is set up."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from homeassistant.config_entries import (
    SIGNAL_CONFIG_ENTRY_CHANGED,
    ConfigEntry,
    ConfigEntryChange,
)
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN


@dataclass(slots=True)
class _Listeners:
    """What starts them, and what ends those that run."""

    starts: list[Callable[[], CALLBACK_TYPE]] = field(default_factory=list)
    stops: list[CALLBACK_TYPE] = field(default_factory=list)


DATA_LISTENERS: HassKey[_Listeners] = HassKey(f"{DOMAIN}_listeners")


@callback
def async_listen_while_set_up(
    hass: HomeAssistant, start: Callable[[], CALLBACK_TYPE]
) -> None:
    """Listen from the first gateway until the last one is removed.

    ``start`` returns what ends the listening. A gateway that is only disabled or
    not loaded still counts: a device can be renamed meanwhile.
    """
    listeners = hass.data.get(DATA_LISTENERS) or _Listeners()

    @callback
    def update() -> None:
        wanted = bool(hass.config_entries.async_entries(DOMAIN, include_ignore=False))
        if wanted and not listeners.stops:
            listeners.stops = [begin() for begin in listeners.starts]
        elif not wanted:
            for stop in listeners.stops:
                stop()
            listeners.stops = []

    @callback
    def entry_changed(change: ConfigEntryChange, entry: ConfigEntry) -> None:
        if entry.domain == DOMAIN:
            update()

    if DATA_LISTENERS not in hass.data:
        hass.data[DATA_LISTENERS] = listeners
        async_dispatcher_connect(hass, SIGNAL_CONFIG_ENTRY_CHANGED, entry_changed)
    listeners.starts.append(start)
    if listeners.stops:
        listeners.stops.append(start())
    else:
        update()
