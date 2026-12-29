"""System check tab of the page in the sidebar (administrators only).

The tab asks for a check when it is opened. A check reads the device list the
gateway keeps in memory: no radio telegram is sent and nothing is written.
Notes about devices and accepted findings are kept in Home Assistant only.
"""

from __future__ import annotations

import logging
from collections import Counter
from pathlib import Path
from typing import TYPE_CHECKING, Any

import probatio as vol
from homeassistant.components import websocket_api
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util
from homeassistant.util.hass_dict import HassKey

from ..api import OpusApiError
from ..bridge_page import Tab, async_add_tab, async_serve_module
from ..const import CONF_EAG_ID, DEFAULT_CHANNEL, DOMAIN
from ..device_notes import (
    MAX_NOTE_LENGTH,
    async_set_note,
    clean_note,
    device_notes,
)
from ..floor_plan.alarm import async_alarm_choice, shown_symbol
from ..floor_plan.heating import heating_state
from ..floor_plan.symbols import UNKNOWN as UNKNOWN_SYMBOL
from ..page_log import error_text, logged, logged_async
from ..protocol import metadata_text
from ..told_apart import output_names
from ..wire import JsonObject, sendable
from .accepted import ACCEPTABLE, async_register_accept, is_accepted
from .checks import (
    CLOCK_TOLERANCE,
    DeviceCheck,
    Status,
    check_device,
    device_kind,
    gateway_addresses,
    gateway_facts,
    gateway_time,
    is_actuator,
    last_contact,
    listed_devices,
    missing_device,
    new_device,
    usable_dbm,
)
from .reception import reception_of
from .telegrams import telegram_log

if TYPE_CHECKING:
    from .. import OpusGreenNetConfigEntry
    from ..coordinator import OpusGreenNetCoordinator

_LOGGER = logging.getLogger(__name__)

DATA_SETUP: HassKey[bool] = HassKey(f"{DOMAIN}_system_check")
COMMAND = f"{DOMAIN}/system_check"
COMMAND_TELEGRAMS = f"{COMMAND}/telegrams"
COMMAND_NOTE = f"{COMMAND}/note"
COMMAND_RECEPTION = f"{COMMAND}/reception"
PANEL_ELEMENT = "opus-system-check-panel"
PANEL_FILE = Path(__file__).parent / "frontend" / f"{PANEL_ELEMENT}.js"
RECEPTION_FILE = PANEL_FILE.with_name("opus-reception-days.js")
DATA_RECEPTION_URL: HassKey[str] = HassKey(f"{DOMAIN}_reception_days_url")
STATUS_ORDER = list(Status)
# LED colours the page shows on a device that is on.
LED_SHOWN = frozenset({"green", "red"})


async def async_setup_system_check(hass: HomeAssistant) -> None:
    """Register the command once and add the tab.

    Without the frontend there is no page.
    """
    if DATA_SETUP in hass.data or not {"frontend", "http"}.issubset(
        hass.config.components
    ):
        return
    hass.data[DATA_SETUP] = True

    websocket_api.async_register_command(hass, _handle_check)
    websocket_api.async_register_command(hass, _handle_telegrams)
    websocket_api.async_register_command(hass, _handle_note)
    hass.data[DATA_RECEPTION_URL] = await async_serve_module(hass, RECEPTION_FILE)
    websocket_api.async_register_command(hass, _handle_reception)
    async_register_accept(hass)
    async_add_tab(
        hass,
        Tab(
            path="devices",
            element=PANEL_ELEMENT,
            module_url=await async_serve_module(hass, PANEL_FILE),
            english="Devices",
            german="Geräte",
        ),
    )


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): COMMAND, vol.Optional("entry_ids"): [str]}
)
@websocket_api.async_response
@logged_async
async def _handle_check(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Check every gateway that is set up, or only those in ``entry_ids``."""
    entries: list[OpusGreenNetConfigEntry] = hass.config_entries.async_entries(
        DOMAIN, include_ignore=False, include_disabled=False
    )
    wanted = msg.get("entry_ids")
    gateways = [
        await async_check_gateway(hass, entry)
        for entry in entries
        if wanted is None or entry.entry_id in wanted
    ]
    connection.send_result(msg["id"], sendable({"gateways": gateways}))


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): COMMAND_TELEGRAMS,
        vol.Required("entry_id"): str,
        vol.Required("device_id"): str,
    }
)
@websocket_api.async_response
@logged_async
async def _handle_telegrams(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Read the radio log of one device from the gateway's memory."""
    entry: OpusGreenNetConfigEntry | None = hass.config_entries.async_get_entry(
        msg["entry_id"]
    )
    if (
        entry is None
        or entry.domain != DOMAIN
        or entry.state is not ConfigEntryState.LOADED
        or entry.runtime_data.coordinator.get_device(msg["device_id"]) is None
    ):
        connection.send_error(
            msg["id"], websocket_api.const.ERR_NOT_FOUND, "Unknown device"
        )
        return
    try:
        document = await entry.runtime_data.coordinator.async_read_telegrams(
            msg["device_id"]
        )
    except OpusApiError as err:
        _LOGGER.debug(
            "Could not read the radio log: %s",
            entry.runtime_data.coordinator.mask_gateway_identifiers(str(err)),
        )
        log = None
    else:
        log = telegram_log(document)
    if log is None:
        connection.send_error(msg["id"], "unavailable", "No answer from the gateway")
        return
    connection.send_result(msg["id"], sendable(log))


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): COMMAND_NOTE,
        vol.Required("entry_id"): str,
        vol.Required("device_id"): str,
        # Its length is checked below: Home Assistant logs what a schema refuses.
        vol.Required("note"): str,
    }
)
@callback
@logged
def _handle_note(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Keep a note about a device in Home Assistant; an empty one removes it."""
    entry: OpusGreenNetConfigEntry | None = hass.config_entries.async_get_entry(
        msg["entry_id"]
    )
    device_id = msg["device_id"]
    if (
        entry is None
        or entry.domain != DOMAIN
        or entry.state is not ConfigEntryState.LOADED
        or (
            entry.runtime_data.coordinator.get_device(device_id) is None
            and device_id.upper() not in device_notes(entry)
        )
    ):
        connection.send_error(
            msg["id"], websocket_api.const.ERR_NOT_FOUND, "Unknown device"
        )
        return
    note = clean_note(msg["note"])
    if len(note) > MAX_NOTE_LENGTH:
        connection.send_error(msg["id"], "too_long", "The note is too long")
        return
    async_set_note(hass, entry, device_id, note)
    connection.send_result(msg["id"], {"note": note})


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): COMMAND_RECEPTION})
@callback
@logged
def _handle_reception(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Send how the devices were received on the last days, without any request."""
    entries: list[OpusGreenNetConfigEntry] = hass.config_entries.async_entries(
        DOMAIN, include_ignore=False, include_disabled=False
    )
    gateways = [
        {
            "entry_id": entry.entry_id,
            "title": entry.title,
            **reception_of(
                hass, entry, entry.runtime_data.coordinator, gateway_ids(hass)
            ),
        }
        for entry in entries
        if entry.state is ConfigEntryState.LOADED
    ]
    # The page says that they are missing and asks again.
    missing = [
        entry.title for entry in entries if entry.state is not ConfigEntryState.LOADED
    ]
    # The script that draws this answer, in the version that goes with it.
    module_url = hass.data[DATA_RECEPTION_URL]
    connection.send_result(
        msg["id"],
        sendable({"module_url": module_url, "gateways": gateways, "missing": missing}),
    )


async def async_check_gateway(
    hass: HomeAssistant, entry: OpusGreenNetConfigEntry
) -> dict[str, object]:
    """Check one gateway as the page shows it; an error gives no result either.

    Reads the device list the gateway keeps in memory. Findings the user ticked
    off are marked and do not count for the status of their device; see
    ``accepted.signal_accepted`` for when that changes.
    """
    try:
        return await _async_check_gateway(hass, entry)
    except Exception:
        _LOGGER.exception("System check failed for %s", entry.title)
        return {
            "entry_id": entry.entry_id,
            "title": entry.title,
            "checked_at": None,
            "devices": None,
            "reason": "failed",
        }


async def _async_check_gateway(
    hass: HomeAssistant, entry: OpusGreenNetConfigEntry
) -> dict[str, object]:
    """Check one gateway.

    ``devices`` is None when it could not be asked, and ``reason`` says why.
    """
    result: dict[str, object] = {
        "entry_id": entry.entry_id,
        "title": entry.title,
        "checked_at": None,
        "devices": None,
        "reason": _why_not_asked(hass, entry),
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
        _LOGGER.debug("System check: no device list: %s", error_text(hass, err))
        result["reason"] = _why_not_asked(hass, entry)
        return result
    if coordinator.unloaded:
        result["reason"] = "starting"
        return result
    listed = listed_devices(document)
    if not listed and expected - coordinator.deleted_device_ids:
        # A gateway that is just starting is no proof that all devices are gone.
        result["reason"] = "empty"
        return result

    own_ids = gateway_addresses(
        coordinator.eag_id, coordinator.gateway_info.get("baseId")
    )
    gateways = gateway_ids(hass) | {coordinator.eag_id.upper()}
    # The ID of a gateway is its first password and never goes to the page.
    for device_id in listed.keys() | expected:
        if device_id.upper() in gateways:
            listed.pop(device_id, None)
            expected.discard(device_id)
    # The answer can be older than a deletion that was reported in the meantime.
    for device_id in coordinator.deleted_device_ids & coordinator.devices.keys():
        listed.pop(device_id, None)
    # Whatever was deleted in Home Assistant in the meantime is not missing.
    missing = (expected - listed.keys()) & (
        coordinator.devices.keys() | coordinator.deleted_device_ids
    )
    local_now = dt_util.utcnow()
    now = gateway_time(document) or local_now
    facts = gateway_facts(
        listed,
        now=now,
        own_ids=own_ids,
        other_gateways=gateways,
        named_ids=coordinator.switch_names or (),
        deleted_ids=coordinator.deleted_device_ids | missing,
        clock_trusted=abs(now - local_now) <= CLOCK_TOLERANCE,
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
    devices += [
        _device_result(hass, entry, coordinator, device_id, data, new_device())
        for device_id, data in listed.items()
        # What was known when the check began was just deleted in Home Assistant.
        if coordinator.get_device(device_id) is None
        and device_id not in expected
        and data.get("operable") is not False
    ]
    names = output_names(
        hass, [(item["registry_id"], item["name"], item["room"]) for item in devices]
    )
    for item in devices:
        item["outputs"] = names.get(item["registry_id"])
    devices.sort(
        key=lambda device: (
            STATUS_ORDER.index(device["status"]),
            device["name"].casefold(),
        )
    )
    counts = Counter(str(device["status"]) for device in devices)
    _LOGGER.debug(
        "System check: listed=%d expected=%d missing=%d %s",
        len(listed),
        len(expected),
        len(missing),
        " ".join(f"{status}={count}" for status, count in counts.items()),
    )
    result["reason"] = None
    result["checked_at"] = now.isoformat()
    result["devices"] = devices
    return result


def _why_not_asked(hass: HomeAssistant, entry: OpusGreenNetConfigEntry) -> str:
    """Return why a gateway gives no result; the page has a text for each."""
    if any(entry.async_get_active_flows(hass, {SOURCE_REAUTH})):
        return "login"
    if entry.state in (
        ConfigEntryState.NOT_LOADED,
        ConfigEntryState.SETUP_IN_PROGRESS,
    ):
        # After a restart of Home Assistant the gateways follow later than the page.
        return "starting"
    if entry.state in (ConfigEntryState.LOADED, ConfigEntryState.SETUP_RETRY):
        return "unavailable"
    return "setup_failed"


def _led_color(device: Any) -> str | None:
    """Return the colour the LED of the device is set to, if it is red or green.

    The page shows a device that is on in this colour. Any other setting, and
    a device that never reported one, keeps the usual look.
    """
    channel = device.channels.get(DEFAULT_CHANNEL) if device else None
    color = getattr(channel, "led_color", None)
    return color if color in LED_SHOWN else None


def gateway_ids(hass: HomeAssistant) -> set[str]:
    """Return the IDs of all gateways that are set up here."""
    return {
        entry.data[CONF_EAG_ID].upper()
        for entry in hass.config_entries.async_entries(DOMAIN)
        if CONF_EAG_ID in entry.data
    }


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
    gateway_name = (
        device.friendly_id if device else metadata_text(data.get("friendlyId"))
    )
    name = (registered.name_by_user or registered.name) if registered else None
    area = (
        ar.async_get(hass).async_get_area(registered.area_id)
        if registered and registered.area_id
        else None
    )
    accepted = (coordinator.accepted_findings or {}).get(device_id.upper(), ())
    findings = [
        {
            **(shown := finding.as_dict()),
            "acceptable": (can := finding.code in ACCEPTABLE),
            "accepted": can and is_accepted(shown, accepted),
        }
        for finding in check.findings
    ]
    status = check.status
    if any(finding["accepted"] for finding in findings):
        # What the user called fine does not count any more.
        rest = [
            f.status
            for f, shown in zip(check.findings, findings, strict=True)
            if not shown["accepted"]
        ]
        status = min(rest, key=STATUS_ORDER.index, default=Status.OK)
    contact = last_contact(device) if device else None
    settings_read_at = device.settings_read_at if device else None
    return {
        "device_id": device_id,
        "registry_id": registered.id if registered else None,
        "name": name or gateway_name or device_id,
        "gateway_name": gateway_name,
        "note": device_notes(entry).get(device_id.upper(), ""),
        "room": area.name if area else metadata_text(data.get("location")),
        "has_area": area is not None,
        "status": status,
        "findings": findings,
        "unknown": list(check.unknown),
        "actuator": device is not None and is_actuator(device),
        # What it is, for its icon and the filter; unknown if not taken over yet.
        "kind": device_kind(device) if device else "unknown",
        "dbm": usable_dbm(device) if device else None,
        "direct_dbm": device.reception.direct.median if device else None,
        "repeater_dbm": device.reception.repeated.median if device else None,
        "last_contact": contact.isoformat() if contact else None,
        # How long each output was on and how often it switched.
        "usage": coordinator.usage.as_list(device_id),
        "led_color": _led_color(device),
        # What it is and whether it heats, told the same way as on the floor plan.
        "symbol": shown_symbol(entry, device) if device else UNKNOWN_SYMBOL,
        # The switches of an alarm system: it is raised while one of them is on.
        "alarm_entities": [
            output["entity"]
            for output in (
                async_alarm_choice(hass, entry, coordinator.eag_id, device)
                if device
                else []
            )
            if output["alarm"] and output["entity"]
        ],
        "heating": heating_state(device) if device else None,
        "settings_read_at": settings_read_at.isoformat() if settings_read_at else None,
    }
