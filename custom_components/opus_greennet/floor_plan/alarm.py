"""How an actuator with an alarm system or a siren is shown.

The floor plan and the list of devices use the same rule.
"""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er

from ..alarm_outputs import is_alarm
from ..const import DOMAIN
from ..enocean_device import EnOceanDevice
from ..find_actuator import supports_finding
from .symbols import SIREN, symbol


def can_be_alarm(device: EnOceanDevice) -> bool:
    """Return whether the device switches whatever hangs on it."""
    return supports_finding(device) and device.entity_type == "switch"


def shown_symbol(entry: ConfigEntry[Any], device: EnOceanDevice) -> str:
    """Return the symbol of a device, also for what the user said about it."""
    if can_be_alarm(device) and any(
        is_alarm(entry, device.device_id, channel)
        for channel in range(device.channel_count)
    ):
        return SIREN
    return symbol(device)


@callback
def async_alarm_choice(
    hass: HomeAssistant, entry: ConfigEntry[Any], eag_id: str, device: EnOceanDevice
) -> list[dict[str, Any]]:
    """Return each output with its switch in Home Assistant and what was chosen."""
    if not can_be_alarm(device):
        return []
    entities = er.async_get(hass)
    several = device.channel_count > 1
    return [
        {
            "channel": channel,
            "entity": entities.async_get_entity_id(
                "switch",
                DOMAIN,
                f"{eag_id}_{device.device_id}" + (f"_ch{channel}" if several else ""),
            ),
            "alarm": is_alarm(entry, device.device_id, channel),
        }
        for channel in range(device.channel_count)
    ]
