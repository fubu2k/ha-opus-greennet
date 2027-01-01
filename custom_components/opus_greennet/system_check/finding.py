"""Find an actuator from its card on the page (administrators only).

The card asks first and names the device. Everything that decides whether and how
it is switched is in ``find_actuator``, the same as for the search under Settings.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import probatio as vol
from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback

from ..const import DOMAIN
from ..find_actuator import Output
from ..page_log import logged_async

if TYPE_CHECKING:
    from .. import OpusGreenNetConfigEntry

COMMAND_FIND = f"{DOMAIN}/system_check/find"


@callback
def async_register_find(hass: HomeAssistant) -> None:
    """Register the command of the page."""
    websocket_api.async_register_command(hass, _handle_find)


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): COMMAND_FIND,
        vol.Required("entry_id"): str,
        vol.Required("device_id"): str,
        vol.Required("channel"): vol.All(int, vol.Range(min=0)),
    }
)
@websocket_api.async_response
@logged_async
async def _handle_find(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Switch an output over briefly and say how that ended."""
    entry: OpusGreenNetConfigEntry | None = hass.config_entries.async_get_entry(
        msg["entry_id"]
    )
    if (
        entry is None
        or entry.domain != DOMAIN
        or entry.state is not ConfigEntryState.LOADED
        or entry.runtime_data.coordinator.get_device(msg["device_id"]) is None
    ):
        connection.send_error(
            msg["id"], websocket_api.const.ERR_NOT_FOUND, "Unknown device"
        )
        return
    result = await entry.runtime_data.finder.async_find(
        Output(msg["device_id"], msg["channel"])
    )
    connection.send_result(msg["id"], {"result": result})
