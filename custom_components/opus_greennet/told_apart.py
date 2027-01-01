"""Tell devices apart that have the same name in the same room.

Two actuators called "Light" outside look alike in a list. Their outputs mostly
have names of their own, so those are shown next to the name.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN

OUTPUT_DOMAINS = frozenset({"light", "switch", "cover"})


def without_repeat(name: str) -> str:
    """Return the name of an output called like its device only once."""
    words = name.split()
    half = len(words) // 2
    return " ".join(words[:half]) if half and words[:half] == words[half:] else name


def _own_part(device: str, output: str) -> str:
    """Return the name of an output without the name of its device before it."""
    if output == device:
        return ""
    return output.removeprefix(f"{device} ").strip()


@callback
def is_shown_as_light(hass: HomeAssistant, registry_id: str | None) -> bool:
    """Return whether Home Assistant shows a switch of this device as a light."""
    return registry_id is not None and any(
        entity.platform == "switch_as_x" and entity.domain == "light"
        for entity in er.async_entries_for_device(er.async_get(hass), registry_id)
    )


@callback
def is_disabled(hass: HomeAssistant, registry_id: str | None) -> bool:
    """Return whether the device or every output of it is disabled."""
    if registry_id is None:
        return False
    device = dr.async_get(hass).async_get(registry_id)
    if device is not None and device.disabled_by is not None:
        return True
    outputs = [
        entity.disabled
        for entity in er.async_entries_for_device(
            er.async_get(hass), registry_id, include_disabled_entities=True
        )
        if entity.platform == DOMAIN
        and entity.domain in OUTPUT_DOMAINS
        and entity.entity_category is None
    ]
    return bool(outputs) and all(outputs)


@callback
def output_names(
    hass: HomeAssistant, devices: Iterable[tuple[str | None, str, str | None]]
) -> dict[str, str]:
    """Return the names of the outputs, by registry ID, where they are needed.

    Each device comes as its registry ID, name and room.
    """
    known = list(devices)
    count = Counter((name.casefold(), room) for _, name, room in known)
    entities = er.async_get(hass)
    found = {}
    for registry_id, name, room in known:
        if registry_id is None or count[name.casefold(), room] < 2:
            continue
        own = [
            _own_part(name, state.name)
            for entity in er.async_entries_for_device(entities, registry_id)
            if entity.platform == DOMAIN
            and entity.domain in OUTPUT_DOMAINS
            and entity.entity_category is None
            and (state := hass.states.get(entity.entity_id)) is not None
        ]
        if text := ", ".join(sorted({part for part in own if part})):
            found[registry_id] = text
    return found
