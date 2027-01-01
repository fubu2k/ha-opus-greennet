"""What the floor plan shows of the heating: temperatures, valves and warmth.

A heating counts as warm only when the device itself tells so: a valve that is
open, or an electric heating with power on. A heating mode says no more than
that heating is allowed, so it moves nothing on the plan.
"""

from __future__ import annotations

from typing import Any, Final

from ..enocean_device import EnOceanChannel, EnOceanDevice
from .symbols import symbol

# Symbols of the devices that belong to a heating.
HEATING: Final = frozenset({"valve", "heating", "panel", "temperature"})


def _number(channel: EnOceanChannel, *names: str) -> float | None:
    """Return the first of these fields or readings that has a number."""
    for name in names:
        value = getattr(channel, name, None)
        if value is None:
            value = channel.readings.get(name)
        if isinstance(value, int | float) and not isinstance(value, bool):
            return round(float(value), 1)
    return None


def _warm(eep: str | None, channel: EnOceanChannel, valve: float | None) -> bool | None:
    """Return whether the device heats now, None if it does not tell."""
    if eep == "D1-4B-07":
        return {"active": True, "inactive": False}.get(channel.power_state or "")
    if eep == "D2-35-00":
        load = _number(channel, "nominalValue", "power")
        return None if load is None else load > 0
    if eep == "A5-20-06":
        return None if valve is None else valve > 0
    return None


def heating_state(device: EnOceanDevice) -> dict[str, Any] | None:
    """Return what a device of the heating reports, None for any other device."""
    if symbol(device) not in HEATING:
        return None
    channel = device.channels.get(0)
    if channel is None:
        return {}
    eep = device.primary_eep
    # The valve of another heating area is a plan of the control unit for the next hour.
    valve = _number(channel, "valve") if eep == "A5-20-06" else None
    values = {
        "temperature": _number(channel, "temperature"),
        "target": _number(
            channel, "temperature_setpoint", "temperatureSetpoint", "baseSetpoint"
        ),
        "valve": valve,
        "warm": _warm(eep, channel, valve),
    }
    return {key: value for key, value in values.items() if value is not None}
