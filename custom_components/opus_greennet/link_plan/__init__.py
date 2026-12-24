"""Link plan page: which wall switch or sensor directly controls what.

The page is for administrators, like the action that reads link tables. It only
shows what the device list of the gateway already contained: it sends nothing to
the gateway and changes nothing.
"""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from typing import Any

import probatio as vol
from homeassistant.config_entries import (
    SIGNAL_CONFIG_ENTRY_CHANGED,
    ConfigEntry,
    ConfigEntryChange,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.util.hass_dict import HassKey

from ..const import DOMAIN
from .plan import async_build_plan

_LOGGER = logging.getLogger(__name__)

DATA_READY: HassKey[bool] = HassKey(f"{DOMAIN}_link_plan")
COMMAND = f"{DOMAIN}/link_plan/get"
PANEL_URL_PATH = "opus-links"
PANEL_ELEMENT = "opus-link-plan"
PANEL_FILE = Path(__file__).parent / "frontend" / f"{PANEL_ELEMENT}.js"
STATIC_URL = f"/{DOMAIN}_static/{PANEL_ELEMENT}.js"


@callback
def _async_register_command(hass: HomeAssistant) -> None:
    # Only importable where the websocket API is installed.
    from homeassistant.components import websocket_api

    @websocket_api.require_admin
    @websocket_api.websocket_command({vol.Required("type"): COMMAND})
    @callback
    def get_plan(
        hass: HomeAssistant,
        connection: websocket_api.ActiveConnection,
        msg: dict[str, Any],
    ) -> None:
        """Send the link plan of all gateways."""
        connection.send_result(msg["id"], {"gateways": async_build_plan(hass)})

    websocket_api.async_register_command(hass, get_plan)


async def async_setup_link_plan(hass: HomeAssistant) -> None:
    """Register the command and show the page while a gateway is set up.

    Without the frontend there is no page. The sidebar entry appears with the
    first gateway and goes with the last one, without a restart.
    """
    if DATA_READY in hass.data or not {"frontend", "http"}.issubset(
        hass.config.components
    ):
        return
    hass.data[DATA_READY] = True

    # Only importable where the frontend is installed.
    from homeassistant.components.frontend import (
        async_panel_exists,
        async_register_built_in_panel,
        async_remove_panel,
    )
    from homeassistant.components.http import StaticPathConfig

    _async_register_command(hass)
    content = await hass.async_add_executor_job(PANEL_FILE.read_bytes)
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(PANEL_FILE), cache_headers=False)]
    )
    version = hashlib.sha256(content).hexdigest()[:12]
    shown = False

    @callback
    def _update_panel() -> None:
        nonlocal shown
        wanted = bool(
            hass.config_entries.async_entries(
                DOMAIN, include_ignore=False, include_disabled=False
            )
        )
        if wanted == shown:
            return
        if not wanted:
            async_remove_panel(hass, PANEL_URL_PATH)
            shown = False
            return
        if async_panel_exists(hass, PANEL_URL_PATH):
            # A dashboard of the user has this address; it stays untouched.
            _LOGGER.warning(
                "The link plan page is not shown: the address /%s is taken",
                PANEL_URL_PATH,
            )
            return
        # The sidebar has one title for all users; the page itself follows the
        # language of each user.
        german = hass.config.language.casefold().split("-")[0] == "de"
        async_register_built_in_panel(
            hass,
            component_name="custom",
            sidebar_title="OPUS Verknüpfungen" if german else "OPUS links",
            sidebar_icon="mdi:transit-connection-variant",
            frontend_url_path=PANEL_URL_PATH,
            config={
                "_panel_custom": {
                    "name": PANEL_ELEMENT,
                    "embed_iframe": False,
                    "trust_external": False,
                    "module_url": f"{STATIC_URL}?v={version}",
                }
            },
            require_admin=True,
        )
        shown = True

    @callback
    def _entry_changed(change: ConfigEntryChange, entry: ConfigEntry) -> None:
        if entry.domain == DOMAIN:
            _update_panel()

    # Lives as long as Home Assistant, like the command and the static path.
    async_dispatcher_connect(hass, SIGNAL_CONFIG_ENTRY_CHANGED, _entry_changed)
    _update_panel()
    _LOGGER.debug("Link plan page set up")
