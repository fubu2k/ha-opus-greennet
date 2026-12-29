"""Backup tab of the page in the sidebar (administrators only).

``ha_engine.py`` saves, compares and restores what Home Assistant keeps,
``gateway_engine.py`` reads the gateway and ``gateway_restore.py`` writes back.
"""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path

from homeassistant.core import HomeAssistant
from homeassistant.util.hass_dict import HassKey

from ..bridge_page import Tab, async_add_tab
from ..const import DOMAIN
from .manager import BackupManager

_LOGGER = logging.getLogger(__name__)

DATA_MANAGER: HassKey[BackupManager] = HassKey(f"{DOMAIN}_config_backup")
PANEL_ELEMENT = "opus-backup-panel"
PANEL_FILE = Path(__file__).parent / "frontend" / f"{PANEL_ELEMENT}.js"
STATIC_URL = f"/{DOMAIN}_static/{PANEL_ELEMENT}.js"


async def async_setup_backup_page(hass: HomeAssistant) -> None:
    """Register the commands and the download view once and add the tab.

    Whether a gateway may be written to does not matter. Without the frontend
    (or without the ``config`` component it works through)
    there is no page.
    """
    if DATA_MANAGER in hass.data or not {"config", "frontend", "http"}.issubset(
        hass.config.components
    ):
        return

    # Only importable where the frontend is installed.
    from homeassistant.components.http import StaticPathConfig

    from .api import async_register_api

    hass.data[DATA_MANAGER] = manager = BackupManager(hass)
    async_register_api(hass, manager)
    content = await hass.async_add_executor_job(PANEL_FILE.read_bytes)
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(PANEL_FILE), cache_headers=False)]
    )
    version = hashlib.sha256(content).hexdigest()[:12]

    async_add_tab(
        hass,
        Tab(
            path="backup",
            element=PANEL_ELEMENT,
            module_url=f"{STATIC_URL}?v={version}",
            english="Backup",
            german="Sicherung",
        ),
    )
    _LOGGER.debug("Backup page set up")
