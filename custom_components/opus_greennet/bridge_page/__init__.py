"""The one page of the integration in the sidebar (administrators only).

Each part of the page is a tab with a custom element of its own. The first one
is the start page, which leads to the others by what the user wants to do. A part serves
its element with ``async_serve_module``, adds itself with ``async_add_tab`` and
has a ``<slot name="tabs">`` below its title bar, where the tabs are shown.
``async_setup_bridge_page`` then shows the page with all tabs.

A tab can say with ``wanted`` whether it has anything to show, for example only
while a device of its kind is paired. It calls ``async_tabs_changed`` when the
answer may have changed; the page follows without a restart.
"""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Callable
from dataclasses import dataclass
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
from ..page_log import async_register_page_log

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
    # Whether the tab is shown now; without it always. It has to answer from
    # what Home Assistant has stored, so that a gateway that cannot be reached
    # for a while does not take the tab away.
    wanted: Callable[[HomeAssistant], bool] | None = None
    # Without an entry in the row of tabs the tab is reached through links on
    # the other tabs. While it is open, the entry of ``parent`` is marked.
    nav: bool = True
    parent: str = ""

    def as_config(self) -> dict[str, str | bool]:
        """Return what the page needs to show the tab."""
        return {
            "path": self.path,
            "element": self.element,
            "module_url": self.module_url,
            "english": self.english,
            "german": self.german,
            "nav": self.nav,
            "parent": self.parent,
        }


DATA_TABS: HassKey[list[Tab]] = HassKey(f"{DOMAIN}_bridge_page_tabs")
DATA_SHOWN: HassKey[Callable[[], None]] = HassKey(f"{DOMAIN}_bridge_page")
# The address of the script that knows what a wall switch can do, for other tabs.
DATA_LINK_MODULE: HassKey[str] = HassKey(f"{DOMAIN}_link_module")
PANEL_URL_PATH = "opus-backup"
PANEL_ELEMENT = "opus-bridge-panel"
PANEL_FILE = Path(__file__).parent / "frontend" / f"{PANEL_ELEMENT}.js"


@callback
def async_add_tab(hass: HomeAssistant, tab: Tab) -> None:
    """Add a tab after those that are there; call it before the page is set up."""
    hass.data.setdefault(DATA_TABS, []).append(tab)


@callback
def async_tabs_changed(hass: HomeAssistant) -> None:
    """Show and hide tabs after what ``Tab.wanted`` looks at has changed."""
    if (update := hass.data.get(DATA_SHOWN)) is not None:
        update()


async def async_serve_module(hass: HomeAssistant, file: Path, *parts: Path) -> str:
    """Serve a script and return its address, which changes with its content.

    ``parts`` are files that the script loads itself, from the same address.
    """
    from homeassistant.components.http import StaticPathConfig

    content = await hass.async_add_executor_job(
        lambda: b"".join(one.read_bytes() for one in (file, *parts))
    )
    url = f"/{DOMAIN}_static/{file.name}"
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(
                f"/{DOMAIN}_static/{one.name}", str(one), cache_headers=False
            )
            for one in (file, *parts)
        ]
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

    # Only importable where the frontend is installed.
    from homeassistant.components.frontend import (
        async_panel_exists,
        async_register_built_in_panel,
        async_remove_panel,
    )

    # Set before the first wait, so that a second call does nothing.
    hass.data[DATA_SHOWN] = lambda: None
    async_register_page_log(hass)
    module_url = await async_serve_module(hass, PANEL_FILE)
    shown: list[str] = []

    @callback
    def _update_panel() -> None:
        exists = async_panel_exists(hass, PANEL_URL_PATH)
        if not _async_page_wanted(hass):
            if exists:
                async_remove_panel(hass, PANEL_URL_PATH)
            return
        now = [tab for tab in tabs if tab.wanted is None or tab.wanted(hass)]
        paths = [tab.path for tab in now]
        if exists and paths == shown:
            return
        shown[:] = paths
        _LOGGER.debug("Page shown with the tabs %s", ", ".join(paths))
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
                "tabs": [tab.as_config() for tab in now],
            },
            require_admin=True,
            update=exists,
        )

    @callback
    def _entry_changed(change: ConfigEntryChange, entry: ConfigEntry) -> None:
        if entry.domain == DOMAIN:
            _update_panel()

    # Lives as long as Home Assistant, like the commands and the static paths.
    async_dispatcher_connect(hass, SIGNAL_CONFIG_ENTRY_CHANGED, _entry_changed)
    hass.data[DATA_SHOWN] = _update_panel
    _update_panel()
    _LOGGER.debug("Page set up with %d tabs", len(tabs))
