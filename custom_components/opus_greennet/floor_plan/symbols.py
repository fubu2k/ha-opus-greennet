"""Which symbol a device has on the floor plan.

The page has an icon and a word for each code. A device is told by what it
announces, so that a smoke detector does not look like a window contact.
"""

from __future__ import annotations

from typing import Final

from ..enocean_device import EnOceanDevice

UNKNOWN: Final = "unknown"

# By profile; what is not named here is told by the kind of its entities.
BY_EEP: Final[dict[str, str]] = {
    "A5-04-01": "temperature",
    "A5-04-02": "temperature",
    "A5-04-03": "temperature",
    "A5-07-01": "motion",
    "A5-07-03": "motion",
    "A5-08-01": "motion",
    "A5-20-06": "valve",
    "A5-30-03": "input",
    "A5-38-08": "light",
    "A5-38-09": "light",
    "D1-4B-00": "heating",
    "D1-4B-01": "heating",
    "D1-4B-02": "heating",
    "D1-4B-03": "heating",
    "D1-4B-04": "heating",
    "D1-4B-05": "heating",
    "D1-4B-06": "heating",
    "D1-4B-07": "heating",
    "D1-4B-10": "meter",
    "D1-4B-15": "clamp",
    "D1-4B-50": "control",
    "D2-03-10": "handle",
    "D2-06-40": "handle",
    "D2-11-01": "panel",
    "D2-14-41": "multisensor",
    "D2-14-54": "temperature",
    "D2-32-00": "clamp",
    "D2-32-02": "clamp",
    "D2-34-10": "heating",
    "D2-35-00": "heating",
    "D5-00-01": "contact",
    "F6-05-00": "wind",
    "F6-05-01": "leak",
    "F6-05-02": "smoke",
    "F6-10-00": "handle",
}
# For a profile without a line of its own, and for a device that announces none.
BY_TYPE: Final[dict[str, str]] = {
    "light": "light",
    "switch": "switch",
    "cover": "cover",
    "climate": "heating",
    "event": "button",
    "binary_sensor": "input",
    "lock": "handle",
    "sensor": "sensor",
}
# Products whose profile does not tell what they are, by product ID from the
# product catalog of the OPUS config tool 3.0.5.54: a plug-in socket announces
# the profile of any switching actuator, a time switch that of a wall switch.
BY_PRODUCT: Final[dict[str, str]] = {
    "004000000008": "motion",
    "004000000009": "motion",
    "004000000020": "wind",
    "004000000021": "smoke",
    "004000000022": "input",
    "004000000028": "plug",
    "00401000000B": "timer",
    "004010000028": "leak",
    "004010000042": "plug",
}
# Nothing announces it: the user says that an alarm system hangs on an actuator.
SIREN: Final = "siren"
SYMBOLS: Final = frozenset(
    {*BY_EEP.values(), *BY_TYPE.values(), *BY_PRODUCT.values(), SIREN, UNKNOWN}
)


def symbol_of(eeps: tuple[str, ...], entity_type: str | None) -> str:
    """Return the symbol for these profiles; the first one that has one counts."""
    for eep in eeps:
        if eep in BY_EEP:
            return BY_EEP[eep]
    return BY_TYPE.get(entity_type or "", UNKNOWN)


def symbol(device: EnOceanDevice) -> str:
    """Return the symbol of a device."""
    known = BY_PRODUCT.get(device.product_id.upper())
    if known is not None:
        return known
    if device.is_opus_motion_detector:
        # It announces a rocker and a temperature sensor.
        return "motion"
    return symbol_of(device.eep_names, device.entity_type)
