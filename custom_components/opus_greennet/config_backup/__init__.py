"""Backup tab of the page in the sidebar (administrators only).

``ha_engine.py`` saves, compares and restores what Home Assistant keeps,
``gateway_engine.py`` reads the gateway and ``gateway_restore.py`` writes back.
``settings_copy.py`` copies settings from one actuator to others the same way,
``device_setup.py`` guides through setting up a new one.
"""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path

from homeassistant.core import HomeAssistant
from homeassistant.util.hass_dict import HassKey

from ..bridge_page import DATA_LINK_MODULE, Tab, async_add_tab
from ..const import DOMAIN
from .manager import BackupManager

_LOGGER = logging.getLogger(__name__)

DATA_MANAGER: HassKey[BackupManager] = HassKey(f"{DOMAIN}_config_backup")
PANEL_ELEMENT = "opus-backup-panel"
PANEL_FILE = Path(__file__).parent / "frontend" / f"{PANEL_ELEMENT}.js"
# The page is written in several files. It fetches them itself.
PAGE_FILES = tuple(
    PANEL_FILE.with_name(name)
    for name in (
        "opus-backup-tools.js",
        "opus-backup-style.js",
        "opus-backup-actions.js",
        "opus-backup-view.js",
        "opus-backup-jobs.js",
    )
)
# Loaded by the page itself when it is needed, from the same address.
HISTORY_FILE = PANEL_FILE.with_name("opus-backup-history.js")
PROJECT_FILE = PANEL_FILE.with_name("opus-project-file.js")
SHEET_FILE = PANEL_FILE.with_name("opus-emergency-sheet.js")
REPLACE_FILE = PANEL_FILE.with_name("opus-backup-replace.js")
COPY_FILE = PANEL_FILE.with_name("opus-settings-copy.js")
LINK_FILE = PANEL_FILE.with_name("opus-link-edit.js")
SETUP_FILE = PANEL_FILE.with_name("opus-device-setup.js")
STATIC_PATH = f"/{DOMAIN}_static"
STATIC_URL = f"{STATIC_PATH}/{PANEL_FILE.name}"
SHEET_URL = f"{STATIC_PATH}/{SHEET_FILE.name}"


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
    await manager.automatic.async_start()
    await manager.deviations.async_start()
    await manager.copies.async_start()
    files = (
        PANEL_FILE,
        *PAGE_FILES,
        HISTORY_FILE,
        PROJECT_FILE,
        SHEET_FILE,
        REPLACE_FILE,
        COPY_FILE,
        LINK_FILE,
        SETUP_FILE,
    )
    content = await hass.async_add_executor_job(
        lambda: b"".join(file.read_bytes() for file in files)
    )
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(f"{STATIC_PATH}/{file.name}", str(file), False)
            for file in files
        ]
    )
    version = hashlib.sha256(content).hexdigest()[:12]
    hass.data[DATA_LINK_MODULE] = f"{STATIC_PATH}/{LINK_FILE.name}?v={version}"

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
