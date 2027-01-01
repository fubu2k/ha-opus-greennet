"""Which automation switches what, for the lines on the house dashboard.

Only read, and only from the settings that Home Assistant has loaded. A target
that a template works out when the automation runs cannot be told in advance;
such an automation is marked as not fully known.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from typing import Any, Final

from homeassistant.auth.models import User
from homeassistant.auth.permissions.const import POLICY_READ
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import (
    area_registry as ar,
)
from homeassistant.helpers import (
    device_registry as dr,
)
from homeassistant.helpers import (
    entity_registry as er,
)

_ENTITY: Final = re.compile(r"\b[a-z_]+\.[a-z0-9_]+\b")
_VARIABLE: Final = re.compile(r"\{\{\s*(\w+)\s*\}\}")
_TARGETS: Final = ("entity_id", "device_id", "area_id", "floor_id", "label_id")
# Steps with further steps in them, and those that only ask for something.
_NESTED: Final = ("sequence", "then", "else", "default", "parallel", "choose", "repeat")
_DEEPEST: Final = 30


class _Found:
    """What one automation names."""

    def __init__(self, hass: HomeAssistant, variables: Mapping[str, Any]) -> None:
        self.hass = hass
        self.variables = variables
        self.partly = False

    def texts(self, value: object, deep: int = 0) -> Iterator[str]:
        """Return the IDs in a value, also through a variable that holds them."""
        if isinstance(value, list | tuple | set):
            for item in value:
                yield from self.texts(item, deep)
            return
        text = getattr(value, "template", value)
        if not isinstance(text, str):
            return
        if "{" not in text:
            yield from (part.strip() for part in text.split(",") if part.strip())
            return
        found = _VARIABLE.fullmatch(text.strip())
        if found and found[1] in self.variables and deep < 4:
            yield from self.texts(self.variables[found[1]], deep + 1)
            return
        self.partly = True

    def targets(self, config: Mapping[str, Any]) -> tuple[set[str], set[str]]:
        """Return the entities and devices that a trigger or an action names."""
        entities: set[str] = set()
        devices: set[str] = set()
        places: dict[str, set[str]] = {name: set() for name in _TARGETS}
        for part in (
            config,
            config.get("target"),
            config.get("data"),
            config.get("event_data"),
        ):
            if isinstance(part, Mapping):
                for name in _TARGETS:
                    places[name].update(self.texts(part.get(name)))
            elif isinstance(part, str):
                self.partly = True
        entities |= places["entity_id"] - {"all", "none"}
        devices |= places["device_id"]
        self._add_areas(config, places, entities)
        entities = self._expanded(entities)
        self._leave_out(config, entities, devices)
        return entities, devices

    def _leave_out(
        self, config: Mapping[str, Any], entities: set[str], devices: set[str]
    ) -> None:
        """Take out what the target excludes, for example one lamp of a room."""
        excluded = _mapping(_mapping(config.get("target")).get("exclude"))
        if not excluded:
            return
        without = {name: set(self.texts(excluded.get(name))) for name in _TARGETS}
        out = set(without["entity_id"])
        self._add_areas(config, without, out)
        out = self._expanded(out)
        for entity in er.async_get(self.hass).entities.values():
            if entity.device_id in without["device_id"]:
                out.add(entity.entity_id)
        entities -= out
        devices -= without["device_id"]

    def _add_areas(
        self, config: Mapping[str, Any], places: dict[str, set[str]], out: set[str]
    ) -> None:
        """Add the entities of whole areas, floors and labels."""
        areas = set(places["area_id"])
        labels = places["label_id"]
        if not (areas or labels or places["floor_id"]):
            return
        for room in ar.async_get(self.hass).async_list_areas():
            if room.floor_id in places["floor_id"] or labels & room.labels:
                areas.add(room.id)
        # "light.turn_on" for a room switches its lights only.
        action = str(config.get("action") or config.get("service") or "")
        domain = action.partition(".")[0]
        entities = er.async_get(self.hass)
        devices = dr.async_get(self.hass)
        for entity in entities.entities.values():
            if entity.entity_category or entity.hidden_by or entity.disabled_by:
                continue
            if domain not in ("", "homeassistant", entity.domain):
                continue
            device = devices.async_get(entity.device_id) if entity.device_id else None
            area = entity.area_id or (device.area_id if device else None)
            tagged = entity.labels | (device.labels if device else set())
            if area in areas or labels & tagged:
                out.add(entity.entity_id)

    def _expanded(self, entities: set[str]) -> set[str]:
        """Add the members of groups and scenes."""
        found = set(entities)
        for entity_id in entities:
            state = self.hass.states.get(entity_id)
            members = state.attributes.get("entity_id") if state else None
            if isinstance(members, list | tuple | set):
                found.update(str(member) for member in members)
        return found

    def _is_off(self, item: Mapping[str, Any]) -> bool:
        """Tell whether a trigger or a step is switched off in the editor."""
        enabled = item.get("enabled", True)
        enabled = getattr(enabled, "template", enabled)
        if isinstance(enabled, str) and "{" in enabled:
            self.partly = True
            return False
        return str(enabled).casefold() in ("false", "no", "off", "0")

    def triggers(self, config: object) -> tuple[set[str], set[str]]:
        """Return what starts the automation."""
        entities: set[str] = set()
        devices: set[str] = set()
        for item in config if isinstance(config, list) else [config]:
            if not isinstance(item, Mapping) or self._is_off(item):
                continue
            own = self.targets(item)
            entities |= own[0]
            devices |= own[1]
            if "triggers" in item:
                nested = self.triggers(item["triggers"])
                entities |= nested[0]
                devices |= nested[1]
            template = item.get("value_template")
            template = getattr(template, "template", template)
            if isinstance(template, str):
                entities |= {
                    name
                    for name in _ENTITY.findall(template)
                    if self.hass.states.get(name) is not None
                }
        return entities, devices

    def actions(self, config: object, deep: int = 0) -> tuple[set[str], set[str]]:
        """Return what the automation switches; conditions and pauses are left out."""
        entities: set[str] = set()
        devices: set[str] = set()
        if deep > _DEEPEST:
            return entities, devices
        for item in config if isinstance(config, list) else [config]:
            if not isinstance(item, Mapping) or self._is_off(item):
                continue
            parts = [
                self.actions(item[name], deep + 1) for name in _NESTED if name in item
            ]
            action = item.get("action", item.get("service"))
            if isinstance(action, str):
                if "{" in action:
                    self.partly = True
                own = self.targets(item)
                if action.startswith("script.") and action.partition(".")[2] not in (
                    "turn_on",
                    "turn_off",
                    "toggle",
                    "reload",
                ):
                    own[0].add(action)
                parts += [own, (self._in_scripts(own[0]), set())]
            elif "device_id" in item and "condition" not in item and "type" in item:
                parts.append(self._device_action(item))
            elif "scene" in item:
                parts.append((self._expanded(set(self.texts(item["scene"]))), set()))
            for part in parts:
                entities |= part[0]
                devices |= part[1]
        return entities, devices

    def _device_action(self, item: Mapping[str, Any]) -> tuple[set[str], set[str]]:
        entities = er.async_get(self.hass)
        # A device action may name its entity by the ID in the registry.
        named = {
            entity.entity_id if (entity := entities.async_get(name)) else name
            for name in self.texts(item.get("entity_id"))
        }
        return named, set(self.texts(item["device_id"]))

    def _in_scripts(self, entities: set[str]) -> set[str]:
        scripts = {name for name in entities if name.startswith("script.")}
        if not scripts or "script" not in self.hass.config.components:
            return set()
        from homeassistant.components.script import entities_in_script

        return {name for one in scripts for name in entities_in_script(self.hass, one)}


def _part(config: Mapping[str, Any], name: str) -> object:
    """Return the triggers or actions, under their new or their former name."""
    return config.get(f"{name}s", config.get(name))


@callback
def async_automations(hass: HomeAssistant, user: User) -> list[dict[str, Any]]:
    """Return the automations with what starts them and what they switch."""
    # Home Assistant offers no other way to the loaded settings.
    from homeassistant.components.automation import (  # type: ignore[attr-defined]
        DATA_COMPONENT,
    )

    component = hass.data.get(DATA_COMPONENT)
    if component is None:
        return []

    def readable(entity_id: str) -> bool:
        return user.permissions.check_entity(entity_id, POLICY_READ)

    registry = er.async_get(hass)

    def current(names: set[str]) -> list[str]:
        """Return the entities the page can find, by the ID they have now."""
        found = {
            entity.entity_id if (entity := registry.async_get(name)) else name
            for name in names
        }
        return sorted(
            name
            for name in found
            if hass.states.get(name) is not None and readable(name)
        )

    found: list[dict[str, Any]] = []
    for automation in component.entities:
        config = automation.raw_config
        if not isinstance(config, Mapping) or not readable(automation.entity_id):
            continue
        variables = {
            **_mapping(config.get("trigger_variables")),
            **_mapping(config.get("variables")),
        }
        names = _Found(hass, variables)
        starts = names.triggers(_part(config, "trigger"))
        switches = names.actions(_part(config, "action"))
        found.append(
            {
                "entity_id": automation.entity_id,
                # Only an administrator can open the editor.
                "edit": automation.unique_id if user.is_admin else None,
                "from": [current(starts[0]), sorted(starts[1])],
                "to": [current(switches[0]), sorted(switches[1])],
                "partly": names.partly,
            }
        )
    return found


def _mapping(value: object) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}
