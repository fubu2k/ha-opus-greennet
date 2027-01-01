"""Test a repeater: part of the page in the sidebar (administrators only).

One device repeats on some days and not on others, and the page says whether that
made a difference. Nothing is written before the user has started a trial.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import probatio as vol
from homeassistant.components import websocket_api
from homeassistant.config_entries import SIGNAL_CONFIG_ENTRY_CHANGED
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.util.hass_dict import HassKey

from ..admin_stream import async_still_admin
from ..bridge_page import Tab, async_add_tab, async_serve_module
from ..const import DOMAIN
from ..page_log import logged, logged_async
from ..wire import sendable
from .trial import PLANS, RepeaterTrial, TrialError

DATA_REPEATER_TRIAL: HassKey[RepeaterTrial] = HassKey(f"{DOMAIN}_repeater_trial")
COMMAND = f"{DOMAIN}/repeater_trial"
PANEL_ELEMENT = "opus-repeater-trial-panel"
PANEL_FILE = Path(__file__).parent / "frontend" / f"{PANEL_ELEMENT}.js"


@callback
def async_repeater_trial(hass: HomeAssistant) -> RepeaterTrial:
    """Return the trial of this Home Assistant."""
    if DATA_REPEATER_TRIAL not in hass.data:
        hass.data[DATA_REPEATER_TRIAL] = RepeaterTrial(hass)
    return hass.data[DATA_REPEATER_TRIAL]


async def async_setup_repeater_trial(hass: HomeAssistant) -> None:
    """Go on with a trial and add the tab.

    Without the frontend there is no page, but a trial still ends as planned.
    """
    if DATA_REPEATER_TRIAL in hass.data:
        return
    await async_repeater_trial(hass).async_load()
    if not {"frontend", "http"}.issubset(hass.config.components):
        return
    for command in (_handle_subscribe, _handle_start, _handle_step):
        websocket_api.async_register_command(hass, command)
    async_add_tab(
        hass,
        Tab(
            path="repeater-trial",
            element=PANEL_ELEMENT,
            module_url=await async_serve_module(hass, PANEL_FILE),
            english="Test a repeater",
            german="Repeater testen",
            # Reached from the start page and from the reception.
            nav=False,
            parent="devices",
        ),
    )


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): f"{COMMAND}/subscribe"})
@callback
@logged
def _handle_subscribe(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Send the devices and the trial, again after every change."""
    trial = async_repeater_trial(hass)

    @callback
    def _send(*_args: object) -> None:
        if not async_still_admin(connection, msg["id"]):
            return
        connection.send_event(msg["id"], sendable(trial.async_state()))

    ends = (
        trial.async_listen(_send),
        async_dispatcher_connect(hass, SIGNAL_CONFIG_ENTRY_CHANGED, _send),
    )

    @callback
    def _end() -> None:
        for end in ends:
            end()

    connection.subscriptions[msg["id"]] = _end
    connection.send_result(msg["id"])
    _send()


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{COMMAND}/start",
        vol.Required("entry_id"): str,
        vol.Required("device_id"): str,
        vol.Required("watched"): [str],
        vol.Required("days"): vol.In(tuple(PLANS)),
    }
)
@websocket_api.async_response
@logged_async
async def _handle_start(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Begin a trial."""
    try:
        await async_repeater_trial(hass).async_start(
            msg["entry_id"], msg["device_id"], msg["watched"], msg["days"]
        )
    except TrialError as err:
        connection.send_error(msg["id"], err.code, err.code)
        return
    connection.send_result(msg["id"])


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{COMMAND}/step",
        vol.Required("step"): vol.In(
            ("cancel", "restore", "forget", "keep_on", "keep_off", "dismiss")
        ),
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
    trial = async_repeater_trial(hass)
    try:
        match msg["step"]:
            case "cancel":
                await trial.async_cancel()
            case "restore":
                await trial.async_restore()
            case "forget":
                await trial.async_forget()
            case "dismiss":
                await trial.async_dismiss()
            case step:
                await trial.async_choose(step == "keep_on")
    except TrialError as err:
        connection.send_error(msg["id"], err.code, err.code)
        return
    except HomeAssistantError:
        # The device did not confirm; what it has now is not known.
        connection.send_error(msg["id"], "not_switched", "not_switched")
        return
    connection.send_result(msg["id"])
