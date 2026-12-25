"""Start tab of the page in the sidebar: what waits, and what the user can do.

It has no commands of its own. It reads what the other tabs read and leads to
them, so that nobody has to know which tab a task belongs to.
"""

from __future__ import annotations

from pathlib import Path

from homeassistant.core import HomeAssistant
from homeassistant.util.hass_dict import HassKey

from ..bridge_page import Tab, async_add_tab, async_serve_module
from ..const import DOMAIN

DATA_SETUP: HassKey[bool] = HassKey(f"{DOMAIN}_start_page")
PANEL_ELEMENT = "opus-start-panel"
PANEL_FILE = Path(__file__).parent / "frontend" / f"{PANEL_ELEMENT}.js"


async def async_setup_start_page(hass: HomeAssistant) -> None:
    """Add the tab once. Without the frontend there is no page."""
    if DATA_SETUP in hass.data or not {"frontend", "http"}.issubset(
        hass.config.components
    ):
        return
    hass.data[DATA_SETUP] = True
    async_add_tab(
        hass,
        Tab(
            path="start",
            element=PANEL_ELEMENT,
            module_url=await async_serve_module(hass, PANEL_FILE),
            english="Start",
            german="Start",
        ),
    )
