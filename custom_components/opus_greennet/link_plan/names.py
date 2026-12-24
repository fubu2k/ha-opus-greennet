"""Names people give to wall switches the gateway does not know.

An actuator can be linked to a wall switch that is no device of the gateway, so
nothing has a name for it. The names are kept in Home Assistant only; nothing
is sent to the gateway and no link is changed.
"""

from __future__ import annotations

from typing import Any

import probatio as vol
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store

from ..const import CONF_EAG_ID, DOMAIN
from ..coordinator import OpusGreenNetCoordinator
from .plan import async_unknown_switch

COMMAND_NAME = f"{DOMAIN}/link_plan/name_switch"
STORE_KEY = f"{DOMAIN}.switch_names"
STORE_VERSION = 1
MAX_NAME_LENGTH = 60


def store(hass: HomeAssistant, eag_id: str) -> Store[dict[str, str]]:
    """Return where the names of a gateway are saved."""
    return Store(hass, STORE_VERSION, f"{STORE_KEY}.{eag_id}")


def clean_name(value: object) -> str:
    """Return a name on one line, without characters nobody can see."""
    if not isinstance(value, str):
        raise vol.Invalid("expected a text")
    name = " ".join("".join(c if c.isprintable() else " " for c in value).split())
    if len(name) > MAX_NAME_LENGTH:
        raise vol.Invalid("the name is too long")
    return name


async def async_load_names(hass: HomeAssistant, entry: ConfigEntry[Any]) -> None:
    """Load the names of a gateway. Until then none can be given."""
    stored = await store(hass, entry.data[CONF_EAG_ID]).async_load()
    coordinator: OpusGreenNetCoordinator = entry.runtime_data.coordinator
    coordinator.switch_names = {
        address: name
        for address, name in (stored if isinstance(stored, dict) else {}).items()
        if isinstance(address, str) and isinstance(name, str) and name
    }


@callback
def async_register_names(hass: HomeAssistant) -> None:
    """Register the command that names a wall switch."""
    # Only importable where the websocket API is installed.
    from homeassistant.components import websocket_api

    @websocket_api.require_admin
    @websocket_api.websocket_command(
        {
            vol.Required("type"): COMMAND_NAME,
            vol.Required("entry_id"): str,
            vol.Required("key"): str,
            vol.Required("name"): clean_name,
        }
    )
    @websocket_api.async_response
    async def name_switch(
        hass: HomeAssistant,
        connection: websocket_api.ActiveConnection,
        msg: dict[str, Any],
    ) -> None:
        """Save the name of an unknown wall switch; an empty one removes it."""
        entry = hass.config_entries.async_get_entry(msg["entry_id"])
        if (
            entry is None
            or entry.domain != DOMAIN
            or entry.state is not ConfigEntryState.LOADED
            or (names := entry.runtime_data.coordinator.switch_names) is None
        ):
            connection.send_error(msg["id"], "not_loaded", "The gateway is not ready")
            return
        # The page only has a random key, never the address.
        address = async_unknown_switch(hass, entry, msg["key"])
        if address is None:
            connection.send_error(
                msg["id"], websocket_api.ERR_NOT_FOUND, "No such unknown switch"
            )
            return
        if msg["name"]:
            names[address] = msg["name"]
        else:
            names.pop(address, None)
        await store(hass, entry.data[CONF_EAG_ID]).async_save(dict(names))
        connection.send_result(msg["id"])

    websocket_api.async_register_command(hass, name_switch)
