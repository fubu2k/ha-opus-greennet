"""Tell how each device was received on the last days and what may help.

It works on the telegrams that were counted as they arrived, so nothing is asked
for it. The gateway does not say which repeater passed a telegram on, and nobody
knows where the devices are. What is said about a repeater is therefore a
suggestion, and the page words it like that. The result holds codes and values
only; the page puts them into words.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import TYPE_CHECKING, Any, Final

from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util

from ..const import DOMAIN, SIGNAL_GOOD_DBM, SIGNAL_POOR_DBM
from ..enocean_device import EnOceanDevice
from ..protocol import supports_repeater_state
from ..reception_days import Day, median, together
from .checks import (
    WEAK_ACTUATOR_DBM,
    can_be_watched,
    can_repeat,
    is_actuator,
    is_weak,
)

if TYPE_CHECKING:
    from .. import OpusGreenNetConfigEntry
    from ..coordinator import OpusGreenNetCoordinator

# Only the last days are rated; the page shows more of them.
RATED_DAYS: Final = 7
# One day or a few telegrams say little: reception varies by itself.
FEWEST_DAYS: Final = 3
FEWEST_TELEGRAMS: Final = 5
# On so many days a device has to be weak, or a repeater to help, to count.
DAYS_TO_COUNT: Final = 2
REPEATER_ACTIVE: Final = ("level_1", "level_2")
MOST_CANDIDATES: Final = 2


@dataclass(frozen=True, slots=True)
class Advice:
    """What the last days say about a device, with the values the page shows."""

    code: str
    values: Mapping[str, int | None] = field(default_factory=dict)

    @property
    def wants_repeater(self) -> bool:
        """Return whether a repeater may be worth it."""
        return self.code in ("weak", "repeater_weak")


def advise(device: EnOceanDevice, days: Mapping[date, Day], today: date) -> Advice:
    """Rate the last days of one device."""
    rated = {
        day: readings
        for day, readings in days.items()
        if today - day < timedelta(days=RATED_DAYS)
    }
    direct = together(readings.direct for readings in rated.values())
    repeater = together(readings.repeater for readings in rated.values())
    values: dict[str, int | None] = {
        "days": len(rated),
        "telegrams": direct.total() + repeater.total(),
        "repeated": repeater.total(),
        "direct_dbm": median(direct),
        "repeater_dbm": median(repeater),
        "weak_days": sum(
            (dbm := median(readings.direct)) is not None and is_weak(device, dbm)
            for readings in rated.values()
        ),
    }
    if len(rated) < FEWEST_DAYS or direct.total() + repeater.total() < FEWEST_TELEGRAMS:
        return Advice("too_little", values)
    return Advice(_code(device, rated, values), values)


def _code(
    device: EnOceanDevice,
    rated: Mapping[date, Day],
    values: Mapping[str, int | None],
) -> str:
    alone, passed_on = values["direct_dbm"], values["repeater_dbm"]
    telegrams, repeated = values["telegrams"] or 0, values["repeated"] or 0
    through = passed_on is not None and not is_weak(device, passed_on)
    # A repeater that has been switched off in the meantime helps nobody.
    repeated_on = [day for day, readings in rated.items() if readings.repeater]
    heard_on = [day for day, readings in rated.items() if readings.direct]
    active = len(repeated_on) >= DAYS_TO_COUNT and (
        not heard_on or max(heard_on) - max(repeated_on) < timedelta(days=DAYS_TO_COUNT)
    )
    if not active:
        if telegrams - repeated < FEWEST_TELEGRAMS or len(heard_on) < FEWEST_DAYS:
            # What a repeater passed on before says nothing about today.
            return "too_little"
        if alone is not None and is_weak(device, alone):
            return "weak"
    elif through and (
        alone is None
        or is_weak(device, alone)
        # A few direct telegrams do not make up for all the others.
        or 2 * repeated >= telegrams
        or (values["weak_days"] or 0) >= DAYS_TO_COUNT
    ):
        return "repeater_helps"
    elif alone is None or is_weak(device, alone) or 2 * repeated >= telegrams:
        return "repeater_weak"
    return "varies" if (values["weak_days"] or 0) >= DAYS_TO_COUNT else "good"


def _strengths(readings: Mapping[int, int]) -> dict[str, int | None] | None:
    if not readings:
        return None
    return {
        "count": sum(readings.values()),
        "median": median(readings),
        "weakest": min(readings),
        "strongest": max(readings),
    }


def _repeater_level(device: EnOceanDevice) -> str | None:
    """Return the known repeater mode of a device that has one."""
    channel = device.channels.get(0)
    if channel is None or not supports_repeater_state(device):
        return None
    return channel.repeater


def reception_of(
    hass: HomeAssistant,
    entry: OpusGreenNetConfigEntry,
    coordinator: OpusGreenNetCoordinator,
    gateway_ids: set[str],
) -> dict[str, Any]:
    """Return the last days of all devices of one gateway."""
    today = dt_util.now().date()
    # A gateway can list itself or another one, whose ID is its first password.
    devices = {
        device_id: device
        for device_id, device in coordinator.devices.items()
        if device_id.upper() not in gateway_ids
        # Home Assistant keeps a deleted device until somebody removes it.
        and device_id not in coordinator.deleted_device_ids
    }
    places = {
        device_id: device_place(hass, entry, coordinator.eag_id, device)
        for device_id, device in devices.items()
    }
    days = {
        device_id: coordinator.reception_days.of(device_id, today)
        for device_id in devices
    }
    advice = {
        device_id: advise(device, days[device_id], today)
        for device_id, device in devices.items()
    }

    def candidates(device_id: str) -> list[EnOceanDevice]:
        """Return who in the same room is received well and could repeat."""
        room = places[device_id][1]
        found = [
            (strength, places[other][0].casefold(), other)
            for other, device in devices.items()
            if room
            and other != device_id
            and places[other][1] == room
            and _repeater_level(device) == "off"
            and advice[other].code == "good"
            and (strength := advice[other].values["direct_dbm"]) is not None
            and strength > SIGNAL_GOOD_DBM
        ]
        found.sort(key=lambda item: (-item[0], *item[1:]))
        return [devices[other] for *_, other in found[:MOST_CANDIDATES]]

    helpers = {
        device_id: candidates(device_id)
        for device_id in devices
        if advice[device_id].wants_repeater
    }

    return {
        "today": today.isoformat(),
        "devices": [
            {
                "device_id": device_id,
                "name": places[device_id][0],
                "room": places[device_id][1],
                # From here on, or below it, messages can get lost.
                "weak_dbm": (
                    WEAK_ACTUATOR_DBM if is_actuator(device) else SIGNAL_POOR_DBM
                ),
                "advice": advice[device_id].code,
                "values": dict(advice[device_id].values),
                "candidates": [
                    places[other.device_id][0] for other in helpers.get(device_id, ())
                ],
                # Whether the page that tests a repeater can do what is suggested.
                "testable": device_id in helpers
                and can_be_watched(device)
                and all(map(can_repeat, helpers[device_id])),
                "days": [
                    {
                        "date": day.isoformat(),
                        "direct": _strengths(readings.direct),
                        "repeater": _strengths(readings.repeater),
                    }
                    for day, readings in days[device_id].items()
                ],
            }
            for device_id, device in devices.items()
        ],
        # Known from the device list; which of them helped whom is not.
        "repeaters": sorted(
            (
                places[device_id][0]
                for device_id, device in devices.items()
                if _repeater_level(device) in REPEATER_ACTIVE
            ),
            key=str.casefold,
        ),
    }


def device_place(
    hass: HomeAssistant,
    entry: OpusGreenNetConfigEntry,
    eag_id: str,
    device: EnOceanDevice,
) -> tuple[str, str]:
    """Return the name and the room, as the list of devices shows them."""
    registered = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, f"{eag_id}_{device.device_id}"), entry.entry_id
    )
    name = (registered.name_by_user or registered.name) if registered else None
    area = (
        ar.async_get(hass).async_get_area(registered.area_id)
        if registered and registered.area_id
        else None
    )
    return (
        name or device.friendly_id or device.device_id,
        area.name if area else device.location or "",
    )
