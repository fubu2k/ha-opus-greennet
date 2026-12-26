"""Service package: one report about a gateway for the people who can help.

It is made for the support of the manufacturer or an electrician, with technical
details for the developers of the gateway behind it. The tab is for
administrators. Making a report reads what the gateway keeps in memory: no radio
telegram is sent, nothing is changed, stored or sent to anybody. The user looks
at the report and passes it on.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

import probatio as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant
from homeassistant.util.hass_dict import HassKey

from ..bridge_page import Tab, async_add_tab, async_serve_module
from ..const import DOMAIN
from ..wire import sendable
from .report import async_service_report

if TYPE_CHECKING:
    from .. import OpusGreenNetConfigEntry

DATA_SETUP: HassKey[bool] = HassKey(f"{DOMAIN}_service_report")
COMMAND = f"{DOMAIN}/service_report"
PANEL_ELEMENT = "opus-service-report"
PANEL_FILE = Path(__file__).parent / "frontend" / f"{PANEL_ELEMENT}.js"


async def async_setup_service_report(hass: HomeAssistant) -> None:
    """Register the command once and add the tab.

    Without the frontend there is no page.
    """
    if DATA_SETUP in hass.data or not {"frontend", "http"}.issubset(
        hass.config.components
    ):
        return
    hass.data[DATA_SETUP] = True
    websocket_api.async_register_command(hass, _handle_report)
    async_add_tab(
        hass,
        Tab(
            path="service",
            element=PANEL_ELEMENT,
            module_url=await async_serve_module(hass, PANEL_FILE),
            english="Service package",
            german="Servicepaket",
            # Reached from the start page.
            nav=False,
            parent="start",
        ),
    )


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): COMMAND,
        vol.Required("entry_id"): str,
        vol.Optional("language"): str,
        # Lengths are cut in the report: Home Assistant logs what a schema refuses.
        vol.Optional("device_ids", default=list): [str],
        vol.Optional("problem", default=""): str,
        vol.Optional("contact", default=""): str,
    }
)
@websocket_api.async_response
async def _handle_report(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Make the report for this answer only."""
    entry: OpusGreenNetConfigEntry | None = hass.config_entries.async_get_entry(
        msg["entry_id"]
    )
    if entry is None or entry.domain != DOMAIN:
        connection.send_error(
            msg["id"], websocket_api.const.ERR_NOT_FOUND, "Unknown gateway"
        )
        return
    report = await async_service_report(
        hass,
        entry,
        language=msg.get("language"),
        device_ids=msg["device_ids"],
        problem=msg["problem"],
        contact=msg["contact"],
    )
    connection.send_result(msg["id"], sendable(report))
