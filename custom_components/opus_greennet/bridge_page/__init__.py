"""The one page of the integration in the sidebar (administrators only).

Each part of the page is a tab with a custom element of its own. A part serves
its element with ``async_serve_module``, adds itself with ``async_add_tab`` and
has a ``<slot name="tabs">`` below its title bar, where the tabs are shown.
``async_setup_bridge_page`` then shows the page with all tabs.
"""

from __future__ import annotations

import hashlib
import logging
from dataclasses import asdict, dataclass
from pathlib import Path

from homeassistant.config_entries import (
    SIGNAL_CONFIG_ENTRY_CHANGED,
    ConfigEntry,
    ConfigEntryChange,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.util.hass_dict import HassKey

from ..const import DOMAIN

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class Tab:
    """One part of the page."""

    # Address below the page. The first tab also gets every address that
    # belongs to no other tab.
    path: str
    element: str
    module_url: str
    english: str
    german: str


DATA_TABS: HassKey[list[Tab]] = HassKey(f"{DOMAIN}_bridge_page_tabs")
DATA_SHOWN: HassKey[bool] = HassKey(f"{DOMAIN}_bridge_page")
PANEL_URL_PATH = "opus-backup"
PANEL_ELEMENT = "opus-bridge-panel"
PANEL_FILE = Path(__file__).parent / "frontend" / f"{PANEL_ELEMENT}.js"


@callback
def async_add_tab(hass: HomeAssistant, tab: Tab) -> None:
    """Add a tab after those that are there; call it before the page is set up."""
    hass.data.setdefault(DATA_TABS, []).append(tab)


async def async_serve_module(hass: HomeAssistant, file: Path) -> str:
    """Serve a script and return its address, which changes with its content."""
    from homeassistant.components.http import StaticPathConfig

    content = await hass.async_add_executor_job(file.read_bytes)
    url = f"/{DOMAIN}_static/{file.name}"
    await hass.http.async_register_static_paths(
        [StaticPathConfig(url, str(file), cache_headers=False)]
    )
    return f"{url}?v={hashlib.sha256(content).hexdigest()[:12]}"


@callback
def _async_page_wanted(hass: HomeAssistant) -> bool:
    """Return whether a gateway is set up."""
    return bool(
        hass.config_entries.async_entries(
            DOMAIN, include_ignore=False, include_disabled=False
        )
    )


async def async_setup_bridge_page(hass: HomeAssistant) -> None:
    """Show the page while a gateway is set up.

    The sidebar entry appears with the first gateway and goes with the last one,
    without a restart. Without the frontend there are no tabs and no page.
    """
    tabs = hass.data.get(DATA_TABS)
    if not tabs or DATA_SHOWN in hass.data:
        return
    hass.data[DATA_SHOWN] = True

    # Only importable where the frontend is installed.
    from homeassistant.components.frontend import (
        async_panel_exists,
        async_register_built_in_panel,
        async_remove_panel,
    )

    module_url = await async_serve_module(hass, PANEL_FILE)

    @callback
    def _update_panel() -> None:
        wanted = _async_page_wanted(hass)
        if wanted == async_panel_exists(hass, PANEL_URL_PATH):
            return
        if not wanted:
            async_remove_panel(hass, PANEL_URL_PATH)
            return
        async_register_built_in_panel(
            hass,
            component_name="custom",
            sidebar_title="Opus GreenNet Bridge",
            sidebar_icon="mdi:shield-home",
            frontend_url_path=PANEL_URL_PATH,
            config={
                "_panel_custom": {
                    "name": PANEL_ELEMENT,
                    "embed_iframe": False,
                    "trust_external": False,
                    "module_url": module_url,
                },
                "tabs": [asdict(tab) for tab in tabs],
            },
            require_admin=True,
        )

    @callback
    def _entry_changed(change: ConfigEntryChange, entry: ConfigEntry) -> None:
        if entry.domain == DOMAIN:
            _update_panel()

    # Lives as long as Home Assistant, like the commands and the static paths.
    async_dispatcher_connect(hass, SIGNAL_CONFIG_ENTRY_CHANGED, _entry_changed)
    _update_panel()
    _LOGGER.debug("Page set up with %d tabs", len(tabs))
