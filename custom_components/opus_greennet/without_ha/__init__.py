"""Page that tells what can still be switched while Home Assistant is down.

It belongs to the tab with the link plan and is for administrators, like that
one. It only reads what Home Assistant knows already: nothing is sent to the
gateway, and nothing is changed.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import probatio as vol
from homeassistant.core import HomeAssistant, callback
from homeassistant.util.hass_dict import HassKey

from ..bridge_page import Tab, async_add_tab, async_serve_module
from ..const import DOMAIN
from ..page_log import logged
from ..wire import sendable
from .outputs import async_outputs

DATA_READY: HassKey[bool] = HassKey(f"{DOMAIN}_without_ha")
COMMAND = f"{DOMAIN}/without_ha/get"
PANEL_ELEMENT = "opus-without-ha"
PANEL_FILE = Path(__file__).parent / "frontend" / f"{PANEL_ELEMENT}.js"


@callback
def _async_register_command(hass: HomeAssistant) -> None:
    # Only importable where the websocket API is installed.
    from homeassistant.components import websocket_api

    @websocket_api.require_admin
    @websocket_api.websocket_command({vol.Required("type"): COMMAND})
    @callback
    @logged
    def get_outputs(
        hass: HomeAssistant,
        connection: websocket_api.ActiveConnection,
        msg: dict[str, Any],
    ) -> None:
        """Send every output of all gateways and how it can be switched."""
        connection.send_result(msg["id"], sendable({"gateways": async_outputs(hass)}))

    websocket_api.async_register_command(hass, get_outputs)


async def async_setup_without_ha(hass: HomeAssistant) -> None:
    """Register the command once and add the page.

    Without the frontend there is no page.
    """
    if DATA_READY in hass.data or not {"frontend", "http"}.issubset(
        hass.config.components
    ):
        return
    hass.data[DATA_READY] = True

    _async_register_command(hass)
    async_add_tab(
        hass,
        Tab(
            path="without-ha",
            element=PANEL_ELEMENT,
            module_url=await async_serve_module(hass, PANEL_FILE),
            english="Without Home Assistant",
            german="Ohne Home Assistant",
            # Reached from the start page and from the link plan.
            nav=False,
            parent="links",
        ),
    )
