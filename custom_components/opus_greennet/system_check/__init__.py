"""System check page in the Home Assistant sidebar (administrators only).

The page asks for a check when it is opened. A check reads the device list the
gateway keeps in memory: no radio telegram is sent and nothing is written.
"""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any

import probatio as vol
from homeassistant.components import websocket_api
from homeassistant.config_entries import (
    SIGNAL_CONFIG_ENTRY_CHANGED,
    ConfigEntry,
    ConfigEntryChange,
    ConfigEntryState,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.util import dt as dt_util
from homeassistant.util.hass_dict import HassKey

from ..api import OpusApiError
from ..const import CONF_EAG_ID, DOMAIN
from ..protocol import metadata_text
from ..wire import JsonObject
from .checks import (
    DeviceCheck,
    Status,
    check_device,
    gateway_addresses,
    gateway_facts,
    gateway_time,
    is_actuator,
    last_contact,
    listed_devices,
    missing_device,
    usable_dbm,
)

if TYPE_CHECKING:
    from .. import OpusGreenNetConfigEntry
    from ..coordinator import OpusGreenNetCoordinator

_LOGGER = logging.getLogger(__name__)

DATA_SETUP: HassKey[bool] = HassKey(f"{DOMAIN}_system_check")
COMMAND = f"{DOMAIN}/system_check"
PANEL_URL_PATH = "opus-system-check"
PANEL_ELEMENT = "opus-system-check-panel"
PANEL_FILE = Path(__file__).parent / "frontend" / f"{PANEL_ELEMENT}.js"
STATIC_URL = f"/{DOMAIN}_static/{PANEL_ELEMENT}.js"
STATUS_ORDER = list(Status)


async def async_setup_system_check(hass: HomeAssistant) -> None:
    """Register the command once and show the page while a gateway is set up.

    Without the frontend there is no page.
    """
    if DATA_SETUP in hass.data or not {"frontend", "http"}.issubset(
        hass.config.components
    ):
        return
    hass.data[DATA_SETUP] = True

    # Only importable where the frontend is installed.
    from homeassistant.components.frontend import (
        async_panel_exists,
        async_register_built_in_panel,
        async_remove_panel,
    )
    from homeassistant.components.http import StaticPathConfig

    websocket_api.async_register_command(hass, _handle_check)
    content = await hass.async_add_executor_job(PANEL_FILE.read_bytes)
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(PANEL_FILE), cache_headers=False)]
    )
    version = hashlib.sha256(content).hexdigest()[:12]

    @callback
    def _update_panel() -> None:
        wanted = bool(
            hass.config_entries.async_entries(
                DOMAIN, include_ignore=False, include_disabled=False
            )
        )
        if wanted == async_panel_exists(hass, PANEL_URL_PATH):
            return
        if not wanted:
            async_remove_panel(hass, PANEL_URL_PATH)
            return
        german = hass.config.language.lower().startswith("de")
        async_register_built_in_panel(
            hass,
            component_name="custom",
            sidebar_title="OPUS Anlagen-Check" if german else "OPUS system check",
            sidebar_icon="mdi:clipboard-check-outline",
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

    @callback
    def _entry_changed(change: ConfigEntryChange, entry: ConfigEntry) -> None:
        if entry.domain == DOMAIN:
            _update_panel()

    # Lives as long as Home Assistant, like the command and the static path.
    async_dispatcher_connect(hass, SIGNAL_CONFIG_ENTRY_CHANGED, _entry_changed)
    _update_panel()


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): COMMAND})
@websocket_api.async_response
async def _handle_check(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Check every gateway that is set up."""
    entries: list[OpusGreenNetConfigEntry] = hass.config_entries.async_entries(
        DOMAIN, include_ignore=False, include_disabled=False
    )
    gateways = [await _async_check_gateway(hass, entry) for entry in entries]
    connection.send_result(msg["id"], {"gateways": gateways})


async def _async_check_gateway(
    hass: HomeAssistant, entry: OpusGreenNetConfigEntry
) -> dict[str, object]:
    """Check one gateway; ``devices`` is None when it could not be asked."""
    result: dict[str, object] = {
        "entry_id": entry.entry_id,
        "title": entry.title,
        "checked_at": None,
        "devices": None,
    }
    if entry.state is not ConfigEntryState.LOADED:
        return result
    coordinator = entry.runtime_data.coordinator
    if not coordinator.available:
        return result
    expected = set(coordinator.devices) | coordinator.deleted_device_ids
    try:
        # A device the user deleted in Home Assistant must not come back here.
        document = await coordinator.async_read_device_list(discover=False)
    except OpusApiError as err:
        _LOGGER.debug("System check: no device list: %s", err)
        return result
    listed = listed_devices(document)
    if coordinator.unloaded or (not listed and expected):
        # A gateway that is just starting is no proof that all devices are gone.
        return result

    # Whatever was deleted in Home Assistant in the meantime is not missing.
    missing = (expected - listed.keys()) & (
        coordinator.devices.keys() | coordinator.deleted_device_ids
    )
    now = gateway_time(document) or dt_util.utcnow()
    facts = gateway_facts(
        listed,
        now=now,
        own_ids=gateway_addresses(
            coordinator.eag_id, coordinator.gateway_info.get("baseId")
        ),
        other_gateways=[
            other.data[CONF_EAG_ID]
            for other in hass.config_entries.async_entries(DOMAIN)
            if CONF_EAG_ID in other.data
        ],
        deleted_ids=coordinator.deleted_device_ids | missing,
    )
    devices = [
        _device_result(
            hass, entry, coordinator, device_id, data, check_device(device, data, facts)
        )
        for device_id, data in listed.items()
        # A device that was found but not taken over has a notice of its own.
        if (device := coordinator.get_device(device_id)) is not None
    ]
    devices += [
        _device_result(hass, entry, coordinator, device_id, {}, missing_device())
        for device_id in missing
    ]
    devices.sort(
        key=lambda device: (
            STATUS_ORDER.index(device["status"]),
            device["name"].casefold(),
        )
    )
    result["checked_at"] = now.isoformat()
    result["devices"] = devices
    return result


def _device_result(
    hass: HomeAssistant,
    entry: OpusGreenNetConfigEntry,
    coordinator: OpusGreenNetCoordinator,
    device_id: str,
    data: JsonObject,
    check: DeviceCheck,
) -> dict[str, Any]:
    """Add what the page shows about the device to its result."""
    device = coordinator.get_device(device_id)
    registered = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, f"{coordinator.eag_id}_{device_id}"), entry.entry_id
    )
    gateway_name = device.friendly_id if device else ""
    name = (registered.name_by_user or registered.name) if registered else None
    area = (
        ar.async_get(hass).async_get_area(registered.area_id)
        if registered and registered.area_id
        else None
    )
    contact = last_contact(device) if device else None
    settings_read_at = device.settings_read_at if device else None
    return {
        "device_id": device_id,
        "registry_id": registered.id if registered else None,
        "name": name or gateway_name or device_id,
        "gateway_name": gateway_name,
        "room": area.name if area else metadata_text(data.get("location")),
        "status": check.status,
        "findings": [finding.as_dict() for finding in check.findings],
        "unknown": list(check.unknown),
        "actuator": device is not None and is_actuator(device),
        "dbm": usable_dbm(device) if device else None,
        "last_contact": contact.isoformat() if contact else None,
        "settings_read_at": settings_read_at.isoformat() if settings_read_at else None,
    }
