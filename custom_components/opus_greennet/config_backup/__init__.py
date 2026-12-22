"""Backup page in the Home Assistant sidebar (administrators only).

``ha_engine.py`` and ``gateway_engine.py`` are identical copies of
``tools/ha_backup/ha_integration_backup.py`` and ``gateway_backup.py``: the
stand-alone tool and this page share one format and one behaviour.
``tests/test_config_backup.py`` fails when they drift apart.
"""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path

from homeassistant.core import HomeAssistant
from homeassistant.util.hass_dict import HassKey

from ..const import DOMAIN
from .manager import BackupManager

_LOGGER = logging.getLogger(__name__)

DATA_MANAGER: HassKey[BackupManager] = HassKey(f"{DOMAIN}_config_backup")
PANEL_URL_PATH = "opus-backup"
PANEL_ELEMENT = "opus-backup-panel"
PANEL_FILE = Path(__file__).parent / "frontend" / f"{PANEL_ELEMENT}.js"
STATIC_URL = f"/{DOMAIN}_static/{PANEL_ELEMENT}.js"


async def async_setup_backup_page(hass: HomeAssistant) -> None:
    """Register the page, its commands and the download view once.

    Nothing belongs to a config entry, so the page stays usable while the
    gateway is deleted and added again. Without the frontend (or without the
    ``config`` component it works through) there is no page.
    """
    if DATA_MANAGER in hass.data or not {"config", "frontend", "http"}.issubset(
        hass.config.components
    ):
        return

    # Only importable where the frontend is installed.
    from homeassistant.components.frontend import async_register_built_in_panel
    from homeassistant.components.http import StaticPathConfig

    from .api import async_register_api

    hass.data[DATA_MANAGER] = manager = BackupManager(hass)
    async_register_api(hass, manager)
    content = await hass.async_add_executor_job(PANEL_FILE.read_bytes)
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(PANEL_FILE), cache_headers=False)]
    )
    version = hashlib.sha256(content).hexdigest()[:12]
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
                "module_url": f"{STATIC_URL}?v={version}",
            }
        },
        require_admin=True,
    )
    _LOGGER.debug("Backup page registered")
