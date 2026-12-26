"""Find the automations that an output misses while Home Assistant is down."""

from __future__ import annotations

from homeassistant.components.automation import (
    automations_with_device,
    automations_with_entity,
)
from homeassistant.const import ATTR_ENTITY_ID, CONF_ENTITIES, STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

GROUP_DOMAINS = ("group", "light", "switch", "cover")


class Automations:
    """The automations that name an output, its helper or a group with it.

    One that names only a room, a label or a script is not found.
    """

    def __init__(self, hass: HomeAssistant) -> None:
        """Look up the groups once for all outputs."""
        self._hass = hass
        # Groups and helpers that stand for an entity.
        self._stand_ins: dict[str, set[str]] = {}
        for state in hass.states.async_all(GROUP_DOMAINS):
            members = state.attributes.get(ATTR_ENTITY_ID)
            if isinstance(members, (list, tuple, set)):
                for member in members:
                    self._stand_ins.setdefault(str(member), set()).add(state.entity_id)
        # A group does not name its members while none of them is available.
        registry = er.async_get(hass)
        for entry in hass.config_entries.async_entries("group"):
            for member in entry.options.get(CONF_ENTITIES) or ():
                if entity_id := er.async_resolve_entity_id(registry, str(member)):
                    self.add_helper(entity_id, entry.entry_id)

    def add_helper(self, entity_id: str, entry_id: str) -> None:
        """Add the entities of a helper that stands for the output."""
        for helper in er.async_entries_for_config_entry(
            er.async_get(self._hass), entry_id
        ):
            self._stand_ins.setdefault(entity_id, set()).add(helper.entity_id)

    def of(self, entity: er.RegistryEntry) -> list[str]:
        """Return the names of the automations that are switched on."""
        names: set[str] = set()
        seen: set[str] = set()
        waiting = [entity.entity_id]
        while waiting:
            if (entity_id := waiting.pop()) in seen:
                continue
            seen.add(entity_id)
            waiting += self._stand_ins.get(entity_id, ())
            names |= self._names(automations_with_entity(self._hass, entity_id))
        if entity.device_id:
            names |= self._names(automations_with_device(self._hass, entity.device_id))
        return sorted(names, key=str.casefold)

    def _names(self, automations: list[str]) -> set[str]:
        states = map(self._hass.states.get, automations)
        return {state.name for state in states if state and state.state == STATE_ON}
