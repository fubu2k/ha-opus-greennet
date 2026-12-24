"""Find a wall switch: tell the page which button is being pressed.

The search only listens to the telegrams the coordinator receives anyway. It
sends nothing, and it ends by itself.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

import probatio as vol
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.event import async_call_later
from homeassistant.util import dt as dt_util

from ..const import (
    BUTTON_KEYS,
    BUTTON_VALUE_PRESSED,
    BUTTON_VALUE_RELEASED,
    DOMAIN,
)
from ..coordinator import OpusGreenNetCoordinator
from ..wire import JsonObject, as_object, object_items, sendable, string_key
from .plan import async_describe_sender

COMMAND_FIND = f"{DOMAIN}/link_plan/find_button"
SEARCH_SECONDS = 60
MULTIPLE_BUTTONS = "multipleButtons"
# Radio telegram type of wall switches. Without a profile the gateway cannot say
# which button it was.
ROCKER_RORG = "F6"


def button_action(
    telegram: JsonObject, *, known: bool
) -> tuple[str | None, str] | None:
    """Return the button of a telegram and what was done with it.

    The button is None where the gateway does not say which one it was.
    """
    raw = telegram.get("functions")
    single = as_object(raw)
    functions = [single] if single is not None else object_items(raw)
    for function in functions:
        key, value = function.get("key"), function.get("value")
        if (
            isinstance(key, str)
            and key in BUTTON_KEYS
            and value in (BUTTON_VALUE_PRESSED, BUTTON_VALUE_RELEASED)
        ):
            return key, str(value)
    info = as_object(telegram.get("telegramInfo")) or {}
    if known or functions or (string_key(info, "rorg") or "").upper() != ROCKER_RORG:
        return None
    # The data of a release is zero.
    released = not (string_key(info, "data") or "1").strip("0")
    return None, BUTTON_VALUE_RELEASED if released else BUTTON_VALUE_PRESSED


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
    """Report every pressed button until the time is up or the result is called."""
    coordinator: OpusGreenNetCoordinator = entry.runtime_data.coordinator
    mark = _connection_mark(entry)
    # Whose release belongs to a press that was already reported.
    pressed: set[str] = set()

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
            pressed.remove(address)
            return
        # A release alone still shows the switch: its press was not received.
        if (sender := async_describe_sender(hass, entry, address)) is None:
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

    @callback
    def time_is_up(_now: datetime) -> None:
        stop_listening()
        send({"event": "end", "interrupted": _connection_mark(entry) != mark})

    stop_listening = coordinator.async_listen_to_telegrams(heard)
    cancel_timer = async_call_later(hass, SEARCH_SECONDS, time_is_up)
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
