"""Find a wall switch: tell the page which button is being pressed.

The search only listens to the telegrams the coordinator receives anyway. It
sends nothing, and it ends by itself.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

import probatio as vol
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.event import async_call_later, async_track_time_interval
from homeassistant.util import dt as dt_util

from ..const import (
    BUTTON_VALUE_PRESSED,
    DOMAIN,
)
from ..coordinator import OpusGreenNetCoordinator
from ..own_rockers import MULTIPLE_BUTTONS, button_action
from ..wire import JsonObject, sendable
from .plan import async_describe_sender

COMMAND_FIND = f"{DOMAIN}/link_plan/find_button"
SEARCH_SECONDS = 60
# How often to check that telegrams still arrive.
CHECK_INTERVAL = timedelta(seconds=1)


def _connection_mark(entry: ConfigEntry[Any]) -> object:
    """Return a value that changes when telegrams may have been missed."""
    if entry.state is not ConfigEntryState.LOADED:
        return None
    coordinator: OpusGreenNetCoordinator = entry.runtime_data.coordinator
    if not coordinator.listening:
        return None
    return coordinator, coordinator.stream_connects


@callback
def async_find_button(
    hass: HomeAssistant,
    entry: ConfigEntry[Any],
    send: Callable[[dict[str, Any]], None],
) -> CALLBACK_TYPE:
    """Report every pressed button until the time is up or the result is called.

    The search also ends when the connection to the gateway is interrupted.
    """
    coordinator: OpusGreenNetCoordinator = entry.runtime_data.coordinator
    mark = _connection_mark(entry)
    # Whose press was reported: a release from there is no press of its own.
    pressed: set[str] = set()
    # Keys of senders that are in no link table, for this search only.
    heard_keys: dict[str, str] = {}

    @callback
    def heard(telegram: JsonObject) -> None:
        address = telegram.get("deviceId")
        if not isinstance(address, str) or entry.state is not ConfigEntryState.LOADED:
            return
        device = coordinator.get_device(address)
        # A motion detector sends its motion as a button.
        if device is not None and device.is_opus_motion_detector:
            return
        if (found := button_action(telegram, known=device is not None)) is None:
            return
        button, action = found
        if action == BUTTON_VALUE_PRESSED:
            pressed.add(address)
        elif address in pressed:
            return
        else:
            # A release alone still shows the switch: its press was not
            # received, and the radio telegram of a release names no button.
            button = None
            pressed.add(address)
        sender = async_describe_sender(hass, entry, address, heard_keys)
        if sender is None:
            return
        several = button == MULTIPLE_BUTTONS
        # "buttonA0" is one side of rocker A.
        side = None if button is None or several else button.removeprefix("button")
        send(
            {
                "event": "press",
                "at": dt_util.utcnow().isoformat(),
                "device": sender,
                "rocker": "several" if several else side and side[0],
                "button": side,
            }
        )

    @callback
    def stop() -> None:
        stop_listening()
        cancel_timer()
        cancel_check()

    @callback
    def end(_now: datetime) -> None:
        stop()
        send({"event": "end", "interrupted": _connection_mark(entry) != mark})

    @callback
    def check(now: datetime) -> None:
        if _connection_mark(entry) != mark:
            end(now)

    stop_listening = coordinator.async_listen_to_telegrams(heard)
    cancel_timer = async_call_later(hass, SEARCH_SECONDS, end)
    cancel_check = async_track_time_interval(hass, check, CHECK_INTERVAL)
    send({"event": "start", "seconds": SEARCH_SECONDS})
    return stop


@callback
def async_register_finder(hass: HomeAssistant) -> None:
    """Register the command that starts a search."""
    # Only importable where the websocket API is installed.
    from homeassistant.components import websocket_api

    @websocket_api.require_admin
    @websocket_api.websocket_command(
        {vol.Required("type"): COMMAND_FIND, vol.Required("entry_id"): str}
    )
    @callback
    def find_button(
        hass: HomeAssistant,
        connection: websocket_api.ActiveConnection,
        msg: dict[str, Any],
    ) -> None:
        """Send every button that is pressed within the next minute."""
        entry = hass.config_entries.async_get_entry(msg["entry_id"])
        if entry is None or entry.domain != DOMAIN or _connection_mark(entry) is None:
            connection.send_error(
                msg["id"], "not_connected", "The gateway is not connected"
            )
            return

        @callback
        def send(event: dict[str, Any]) -> None:
            connection.send_event(msg["id"], sendable(event))

        connection.send_result(msg["id"])
        connection.subscriptions[msg["id"]] = async_find_button(hass, entry, send)

    websocket_api.async_register_command(hass, find_button)
