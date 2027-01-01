"""The page "Calibrate a blind" in the sidebar (administrators only).

It measures how long a blind really travels and stores the result. The blind
only moves, and a value is only written, when the user presses a button.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import probatio as vol
from homeassistant.components import websocket_api
from homeassistant.config_entries import SIGNAL_CONFIG_ENTRY_CHANGED
from homeassistant.core import Event, HassJob, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.util.hass_dict import HassKey

from ..admin_stream import async_still_admin
from ..bridge_page import Tab, async_add_tab, async_serve_module, async_tabs_changed
from ..const import DOMAIN
from ..listeners import async_listen_while_set_up
from ..page_log import logged, logged_async
from ..wire import sendable
from .measuring import (
    BOTTOM,
    DOWN,
    MAX_LIMIT_SECONDS,
    MIN_EXTRA_SECONDS,
    TOP,
    UP,
    BlindTimes,
    MeasuringError,
)

DATA_BLIND_TIMES: HassKey[BlindTimes] = HassKey(f"{DOMAIN}_blind_times")
COMMAND = f"{DOMAIN}/blind_times"
PANEL_ELEMENT = "opus-blind-times-panel"
PANEL_FILE = Path(__file__).parent / "frontend" / f"{PANEL_ELEMENT}.js"

_BLIND: dict[str | vol.Marker, Any] = {
    vol.Required("entry_id"): str,
    vol.Required("device_id"): str,
}
_SESSION: dict[str | vol.Marker, Any] = {vol.Required("session"): int}


@callback
def async_blind_times(hass: HomeAssistant) -> BlindTimes:
    """Return the measuring of this Home Assistant."""
    if DATA_BLIND_TIMES not in hass.data:
        hass.data[DATA_BLIND_TIMES] = BlindTimes(hass)
    return hass.data[DATA_BLIND_TIMES]


@callback
def async_tab_wanted(hass: HomeAssistant) -> bool:
    """Return whether a gateway has a blind, or values still have to go back.

    Asked of the entities Home Assistant has stored, not of the gateway: the tab
    stays while a gateway cannot be reached.
    """
    times = async_blind_times(hass)
    if times.pending or times.session is not None:
        return True
    registry = er.async_get(hass)
    return any(
        entity.domain == "cover" and entity.platform == DOMAIN
        for entry in hass.config_entries.async_entries(
            DOMAIN, include_ignore=False, include_disabled=False
        )
        for entity in er.async_entries_for_config_entry(registry, entry.entry_id)
    )


async def async_setup_blind_times(hass: HomeAssistant) -> None:
    """Load what has to be put back and add the tab.

    Without the frontend there is no page, but values are still put back.
    """
    times = async_blind_times(hass)
    # A page can have asked before, so that it is there does not tell anything.
    if times.set_up:
        return
    times.set_up = True
    await times.async_load()

    # Runs before Home Assistant tells everybody that it stops: at that moment
    # the integration logs out of newer gateways and nothing can be sent.
    hass.async_add_shutdown_job(HassJob(times.async_end_session))
    if not {"frontend", "http"}.issubset(hass.config.components):
        return
    for command in (
        _handle_subscribe,
        _handle_start,
        _handle_at,
        _handle_run,
        _handle_step,
        _handle_pending,
    ):
        websocket_api.async_register_command(hass, command)
    async_add_tab(
        hass,
        Tab(
            path="blind-times",
            element=PANEL_ELEMENT,
            module_url=await async_serve_module(hass, PANEL_FILE),
            english="Calibrate a blind",
            german="Jalousie einmessen",
            wanted=async_tab_wanted,
            # Reached from the start page and from each blind in the devices.
            nav=False,
            parent="devices",
        ),
    )

    @callback
    def _entity_changed(event: Event[er.EventEntityRegistryUpdatedData]) -> None:
        # A blind was paired or removed. Other changes of entities do not count.
        if event.data["action"] != "update" and event.data["entity_id"].startswith(
            "cover."
        ):
            async_tabs_changed(hass)

    async_listen_while_set_up(
        hass,
        lambda: hass.bus.async_listen(
            er.EVENT_ENTITY_REGISTRY_UPDATED, _entity_changed
        ),
    )
    times.async_listen(lambda: async_tabs_changed(hass))


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): f"{COMMAND}/subscribe"})
@callback
@logged
def _handle_subscribe(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Send the blinds and the measuring, again after every change."""
    times = async_blind_times(hass)

    following: list[Callable[[], None]] = []
    sent: dict[str, Any] | None = None

    @callback
    def _send(*_args: object) -> None:
        nonlocal sent
        if not async_still_admin(connection, msg["id"]):
            return
        sent = times.async_state()
        connection.send_event(msg["id"], sendable(sent))

    @callback
    def _look(*_args: object) -> None:
        # Blinds report often, and most of it is not on the page.
        if times.async_state() != sent:
            _send()

    @callback
    def _follow(*_args: object) -> None:
        while following:
            following.pop()()
        following.extend(
            async_dispatcher_connect(hass, signal, _look)
            for signal in times.async_signals()
        )

    @callback
    def _entry_changed(*_args: object) -> None:
        if async_still_admin(connection, msg["id"]):
            _follow()
            _send()

    ends = (
        times.async_listen(_send),
        async_dispatcher_connect(hass, SIGNAL_CONFIG_ENTRY_CHANGED, _entry_changed),
    )
    _follow()

    @callback
    def _end() -> None:
        for end in (*ends, *following):
            end()
        following.clear()

    connection.subscriptions[msg["id"]] = _end
    connection.send_result(msg["id"])
    _send()


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{COMMAND}/start",
        **_BLIND,
        vol.Required("channel"): vol.All(int, vol.Range(min=0)),
        vol.Required("limit"): vol.All(
            vol.Coerce(float), vol.Range(min=MIN_EXTRA_SECONDS, max=MAX_LIMIT_SECONDS)
        ),
    }
)
@websocket_api.async_response
@logged_async
async def _handle_start(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Begin with a blind."""
    try:
        await async_blind_times(hass).async_start(
            msg["entry_id"], msg["device_id"], msg["channel"], msg["limit"]
        )
    except MeasuringError as err:
        connection.send_error(msg["id"], err.code, err.code)
        return
    connection.send_result(msg["id"])


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{COMMAND}/at",
        **_SESSION,
        vol.Required("position"): vol.In((TOP, BOTTOM)),
    }
)
@callback
@logged
def _handle_at(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Note where the user sees the blind."""
    try:
        async_blind_times(hass).async_at(msg["session"], msg["position"])
    except MeasuringError as err:
        connection.send_error(msg["id"], err.code, err.code)
        return
    connection.send_result(msg["id"])


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{COMMAND}/run",
        **_SESSION,
        vol.Required("direction"): vol.In((UP, DOWN)),
    }
)
@websocket_api.async_response
@logged_async
async def _handle_run(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Move the blind."""
    try:
        await async_blind_times(hass).async_run(msg["session"], msg["direction"])
    except MeasuringError as err:
        connection.send_error(msg["id"], err.code, err.code)
        return
    connection.send_result(msg["id"])


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{COMMAND}/step",
        **_SESSION,
        vol.Required("step"): vol.In(("arrived", "stop", "again", "save", "cancel")),
    }
)
@websocket_api.async_response
@logged_async
async def _handle_step(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Do what one of the plain buttons says."""
    times = async_blind_times(hass)
    try:
        match msg["step"]:
            case "arrived":
                times.async_arrived(msg["session"])
            case "stop":
                await times.async_stop(msg["session"])
            case "again":
                await times.async_again(msg["session"])
            case "save":
                await times.async_save(msg["session"])
            case _:
                await times.async_cancel(msg["session"])
    except MeasuringError as err:
        connection.send_error(msg["id"], err.code, err.code)
        return
    connection.send_result(msg["id"])


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{COMMAND}/pending",
        **_BLIND,
        vol.Required("action"): vol.In(("restore", "forget")),
    }
)
@websocket_api.async_response
@logged_async
async def _handle_pending(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Put the earlier values of a blind back, or give up on it."""
    times = async_blind_times(hass)
    act = times.async_restore if msg["action"] == "restore" else times.async_forget
    try:
        await act(msg["entry_id"], msg["device_id"])
    except MeasuringError as err:
        connection.send_error(msg["id"], err.code, err.code)
        return
    connection.send_result(msg["id"])
