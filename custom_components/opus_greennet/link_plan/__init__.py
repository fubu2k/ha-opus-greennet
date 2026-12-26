"""Link plan tab: which wall switch or sensor directly controls which actuator.

The tab is for administrators, like the action that reads link tables. It only
shows what the device list of the gateway already contained, and which button was
just pressed. It sends nothing to the gateway. The names people give to unknown
wall switches stay in Home Assistant.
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
from .finder import async_register_finder
from .names import async_register_names
from .plan import async_build_plan

DATA_READY: HassKey[bool] = HassKey(f"{DOMAIN}_link_plan")
COMMAND = f"{DOMAIN}/link_plan/get"
PANEL_ELEMENT = "opus-link-plan"
PANEL_FILE = Path(__file__).parent / "frontend" / f"{PANEL_ELEMENT}.js"


@callback
def _async_register_command(hass: HomeAssistant) -> None:
    # Only importable where the websocket API is installed.
    from homeassistant.components import websocket_api

    @websocket_api.require_admin
    @websocket_api.websocket_command({vol.Required("type"): COMMAND})
    @callback
    @logged
    def get_plan(
        hass: HomeAssistant,
        connection: websocket_api.ActiveConnection,
        msg: dict[str, Any],
    ) -> None:
        """Send the link plan of all gateways."""
        connection.send_result(
            msg["id"], sendable({"gateways": async_build_plan(hass)})
        )

    websocket_api.async_register_command(hass, get_plan)


async def async_setup_link_plan(hass: HomeAssistant) -> None:
    """Register the commands once and add the tab.

    Without the frontend there is no page.
    """
    if DATA_READY in hass.data or not {"frontend", "http"}.issubset(
        hass.config.components
    ):
        return
    hass.data[DATA_READY] = True

    _async_register_command(hass)
    async_register_finder(hass)
    async_register_names(hass)
    async_add_tab(
        hass,
        Tab(
            path="links",
            element=PANEL_ELEMENT,
            module_url=await async_serve_module(hass, PANEL_FILE),
            english="Who controls what",
            german="Wer schaltet was",
        ),
    )
