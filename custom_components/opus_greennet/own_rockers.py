"""Recognise the rocker that sits on an actuator.

Such a rocker sends with an address of its own. The actuator lists it in its
link table, but the gateway does not know it as a device, so it looks like a
wall switch that is missing. The gateway reports a press of it as a button of
the actuator. When that happens and the link table of the actuator names exactly
one unknown wall switch for the pressed rocker, that switch is remembered as the
actuator's own rocker.

Nothing is sent for this, and the links themselves are never changed.
"""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store

from .const import (
    BUTTON_KEYS,
    BUTTON_VALUE_PRESSED,
    BUTTON_VALUE_RELEASED,
    CONF_EAG_ID,
    DOMAIN,
    ROCKER_EEP_PREFIXES,
)
from .coordinator import OpusGreenNetCoordinator
from .system_check.checks import gateway_addresses
from .wire import JsonObject, as_object, object_items, string_key

_LOGGER = logging.getLogger(__name__)

STORE_KEY = f"{DOMAIN}.own_rockers"
STORE_VERSION = 1
SAVE_DELAY = 10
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
def own_rocker(
    coordinator: OpusGreenNetCoordinator,
    gateway_ids: frozenset[str],
    telegram: JsonObject,
) -> tuple[str, str] | None:
    """Return the address of a rocker this telegram proves, and its actuator."""
    actuator_id = telegram.get("deviceId")
    if not isinstance(actuator_id, str):
        return None
    device = coordinator.get_device(actuator_id)
    if device is None or device.link_tables is None:
        return None
    # A motion detector sends its motion as a button.
    if device.is_opus_motion_detector:
        return None
    found = button_action(telegram, known=True)
    # The radio telegram of a release names no button, so only a press counts.
    if found is None or found[1] != BUTTON_VALUE_PRESSED:
        return None
    if found[0] is None or found[0] == MULTIPLE_BUTTONS:
        return None
    rocker = LINK_ROCKERS.get(found[0].removeprefix("button")[:1])
    listed = {key.upper() for key in coordinator.devices}
    candidates = {
        linked.device_id.upper()
        for linked in device.link_tables.inbound
        if linked.eep.startswith(ROCKER_EEP_PREFIXES)
        and dict(linked.parameters).get("rocker") == rocker
        and linked.device_id.upper() not in listed | gateway_ids
    }
    # With two of them nothing tells which one was pressed.
    if rocker is None or len(candidates) != 1:
        return None
    return candidates.pop(), actuator_id


async def async_setup_own_rockers(hass: HomeAssistant, entry: ConfigEntry[Any]) -> None:
    """Load the recognised rockers of a gateway and listen for more."""
    coordinator: OpusGreenNetCoordinator = entry.runtime_data.coordinator
    saved = store(hass, entry.data[CONF_EAG_ID])
    stored = await saved.async_load()
    if isinstance(stored, dict):
        coordinator.own_rockers.update(
            {
                address: actuator
                for address, actuator in stored.items()
                if isinstance(address, str) and isinstance(actuator, str)
            }
        )

    @callback
    def heard(telegram: JsonObject) -> None:
        found = own_rocker(coordinator, _async_gateway_ids(hass), telegram)
        if found is None or coordinator.own_rockers.get(found[0]) == found[1]:
            return
        coordinator.own_rockers[found[0]] = found[1]
        saved.async_delay_save(lambda: dict(coordinator.own_rockers), SAVE_DELAY)
        # The address can be that of a stranger's device and is not logged.
        _LOGGER.debug("Recognised a rocker on OPUS actuator %s", found[1])

    stop = coordinator.async_listen_to_telegrams(heard)

    @callback
    def stop_listening() -> None:
        stop()

    entry.async_on_unload(stop_listening)
