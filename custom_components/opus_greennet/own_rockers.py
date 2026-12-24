"""Recognise the rocker that sits on an actuator.

Such a rocker sends with an address of its own. The actuator lists it in its
link table, but the gateway does not know it as a device, so it looks like a
wall switch that is missing. The gateway reports a press of it as a button of
the actuator. When that happens and the link table of the actuator names a single
wall switch for the pressed rocker, one nobody knows, that switch is remembered
as the actuator's own rocker.

Nothing is sent for this, and the links themselves are never changed.
"""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store

from .const import (
    BUTTON_KEYS,
    BUTTON_VALUE_PRESSED,
    BUTTON_VALUE_RELEASED,
    CONF_EAG_ID,
    DOMAIN,
    ISSUE_DATA_DEVICE_ID,
    ISSUE_NEW_DEVICE,
    ROCKER_EEP_PREFIXES,
)
from .coordinator import OpusGreenNetCoordinator
from .system_check.checks import gateway_addresses
from .wire import JsonObject, as_object, object_items, string_key

_LOGGER = logging.getLogger(__name__)

STORE_KEY = f"{DOMAIN}.own_rockers"
STORE_VERSION = 1
# Saved instead of an actuator for a switch that more than one reported.
SEVERAL_ACTUATORS = ""
# Addresses in a link table that stand for no single device.
NO_DEVICE = frozenset({"00000000", "FFFFFFFF"})
MULTIPLE_BUTTONS = "multipleButtons"
# Radio telegram type of wall switches, also used by window handles. Without a
# profile the gateway cannot say which button it was.
ROCKER_RORG = "F6"
# How a link table names the rocker of a button, for example "buttonA0".
LINK_ROCKERS = {"A": "A0AI", "B": "B0BI", "C": "C0CI", "D": "D0DI"}

type StoredRockers = dict[str, str]


def button_action(
    telegram: JsonObject, *, known: bool
) -> tuple[str | None, str] | None:
    """Return the button of a telegram and what was done with it.

    The button is None where the gateway does not say which one it was.
    """
    raw = telegram.get("functions")
    single = as_object(raw)
    functions = [single] if single is not None else object_items(raw)
    for function in functions:
        key, value = function.get("key"), function.get("value")
        if (
            isinstance(key, str)
            and key in BUTTON_KEYS
            and value in (BUTTON_VALUE_PRESSED, BUTTON_VALUE_RELEASED)
        ):
            return key, str(value)
    info = as_object(telegram.get("telegramInfo")) or {}
    if known or functions or (string_key(info, "rorg") or "").upper() != ROCKER_RORG:
        return None
    # The data of a release is zero.
    released = not (string_key(info, "data") or "1").strip("0")
    return None, BUTTON_VALUE_RELEASED if released else BUTTON_VALUE_PRESSED


def store(hass: HomeAssistant, eag_id: str) -> Store[StoredRockers]:
    """Return where the recognised rockers of a gateway are saved."""
    return Store(hass, STORE_VERSION, f"{STORE_KEY}.{eag_id}")


@callback
def _async_gateway_ids(hass: HomeAssistant) -> frozenset[str]:
    """Return the addresses of all gateways; none of them is a rocker."""
    return frozenset(
        address
        for entry in hass.config_entries.async_entries(DOMAIN, include_ignore=False)
        for address in gateway_addresses(
            entry.data[CONF_EAG_ID],
            entry.runtime_data.coordinator.gateway_info.get("baseId")
            if entry.state is ConfigEntryState.LOADED
            else None,
        )
    )


@callback
def _async_is_device(
    hass: HomeAssistant, entry: ConfigEntry[Any], address: str
) -> bool:
    """Return whether an address was a device here once or waits to be added."""
    folded = address.casefold()
    identifier = f"{entry.data[CONF_EAG_ID]}_{address}".casefold()
    return any(
        domain == DOMAIN and value.casefold() == identifier
        for device in dr.async_entries_for_config_entry(
            dr.async_get(hass), entry.entry_id
        )
        for domain, value in device.identifiers
    ) or any(
        issue.domain == DOMAIN
        and issue.translation_key == ISSUE_NEW_DEVICE
        and str((issue.data or {}).get(ISSUE_DATA_DEVICE_ID)).casefold() == folded
        for issue in ir.async_get(hass).issues.values()
    )


@callback
def own_rocker(
    hass: HomeAssistant, entry: ConfigEntry[Any], telegram: JsonObject
) -> tuple[str, str] | None:
    """Return the address of a rocker this telegram proves, and its actuator."""
    coordinator: OpusGreenNetCoordinator = entry.runtime_data.coordinator
    actuator_id = telegram.get("deviceId")
    if not isinstance(actuator_id, str):
        return None
    device = coordinator.get_device(actuator_id)
    # A motion detector sends its motion as a button.
    if device is None or device.link_tables is None or device.is_opus_motion_detector:
        return None
    found = button_action(telegram, known=True)
    # The radio telegram of a release names no button, so only a press counts.
    if found is None or found[1] != BUTTON_VALUE_PRESSED:
        return None
    if found[0] is None or found[0] == MULTIPLE_BUTTONS:
        return None
    rocker = LINK_ROCKERS.get(found[0].removeprefix("button")[:1])
    if rocker is None:
        return None
    # Every wall switch that may have been the one pressed, with its rocker.
    others = {rocker_id for rocker_id in LINK_ROCKERS.values() if rocker_id != rocker}
    candidates = {
        (linked.device_id.upper(), named)
        for linked in device.link_tables.inbound
        if linked.eep.startswith(ROCKER_EEP_PREFIXES)
        and (named := dict(linked.parameters).get("rocker")) not in others
    }
    # With two of them nothing tells which one was pressed.
    if len(candidates) != 1:
        return None
    address, named = candidates.pop()
    if (
        named != rocker
        or address in NO_DEVICE
        or address in {key.upper() for key in coordinator.devices}
        or address in _async_gateway_ids(hass)
        or _async_is_device(hass, entry, address)
    ):
        return None
    return address, actuator_id


async def async_setup_own_rockers(hass: HomeAssistant, entry: ConfigEntry[Any]) -> None:
    """Load the recognised rockers of a gateway and listen for more."""
    coordinator: OpusGreenNetCoordinator = entry.runtime_data.coordinator
    rockers = coordinator.own_rockers
    saved = store(hass, entry.data[CONF_EAG_ID])
    stored = await saved.async_load()
    if isinstance(stored, dict):
        rockers.update(
            {
                address: actuator
                for address, actuator in stored.items()
                if isinstance(address, str) and isinstance(actuator, str)
            }
        )

    @callback
    def heard(telegram: JsonObject) -> None:
        found = own_rocker(hass, entry, telegram)
        if found is None:
            return
        address, actuator = found
        if rockers.get(address) in (actuator, SEVERAL_ACTUATORS):
            return
        # A rocker sits on one actuator. If a second one reports it as well, it
        # is a wall switch of its own after all.
        if address in coordinator.confirmed_rockers():
            actuator = SEVERAL_ACTUATORS
        rockers[address] = actuator
        # Saved at once, as a task of the entry: unloading waits for it, so
        # nothing is lost on a reload or written after the entry was removed.
        entry.async_create_task(hass, saved.async_save(dict(rockers)))
        # The address can be that of a stranger's device and is not logged.
        _LOGGER.debug("Recognised a rocker on OPUS actuator %s", found[1])

    stop = coordinator.async_listen_to_telegrams(heard)

    @callback
    def stop_listening() -> None:
        stop()

    entry.async_on_unload(stop_listening)
