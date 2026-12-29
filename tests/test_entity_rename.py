"""A renamed entity keeps running instead of being removed and added again.

Home Assistant 2026.11 calls ``async_entity_id_changed``; entities without it
are removed and added again, which Home Assistant ends with 2027.11.
"""

from __future__ import annotations

import importlib
import pkgutil

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_platform
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity import Entity

import custom_components.opus_greennet as component
from custom_components.opus_greennet.const import DOMAIN
from tests.fake_gateway import FakeGateway, device_object, telegram
from tests.ha_helpers import setup_bridge, wait_for_entity, wait_until

ADD_OR_REMOVE = {
    "async_prepare_to_add_to_hass",
    "async_added_to_hass",
    "async_will_remove_from_hass",
}


def _entity_classes() -> list[type[Entity]]:
    for module in pkgutil.iter_modules(component.__path__):
        importlib.import_module(f"{component.__name__}.{module.name}")
    found: set[type[Entity]] = set()
    waiting: list[type[Entity]] = [Entity]
    while waiting:
        for one in waiting.pop().__subclasses__():
            if one not in found:
                found.add(one)
                waiting.append(one)
    return sorted(
        (one for one in found if one.__module__.startswith(component.__name__)),
        key=lambda one: one.__name__,
    )


def test_every_class_with_an_add_step_takes_a_new_entity_id() -> None:
    """Home Assistant asks each class that has an add or remove step for it."""
    classes = _entity_classes()
    assert len(classes) > 30
    own_step = [one for one in classes if ADD_OR_REMOVE & one.__dict__.keys()]
    assert own_step
    assert [
        one.__name__
        for one in own_step
        if "async_entity_id_changed" not in one.__dict__
    ] == []


async def test_a_renamed_entity_keeps_running(
    hass: HomeAssistant, gateway: FakeGateway, monkeypatch: pytest.MonkeyPatch
) -> None:
    """All entities of an entry are renamed; none is taken out, reports arrive."""
    gateway.devices = [
        device_object(
            "AABB1122",
            "D2-01-00",
            friendly_id="Desk switch",
            states=[{"key": "switch", "value": "off"}],
        ),
        device_object(
            "AABB3344",
            "D1-4B-05",
            friendly_id="Heating",
            states=[{"key": "temperature", "value": 20}],
        ),
    ]
    entry = await setup_bridge(hass, gateway)
    await wait_for_entity(hass, "switch", "AABB0011_AABB1122")
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    running = {
        entity.unique_id: entity
        for platform in entity_platform.async_get_platforms(hass, DOMAIN)
        for entity in platform.entities.values()
    }
    assert {"switch", "climate", "sensor"} <= {
        entity.entity_id.split(".")[0] for entity in running.values()
    }
    removed: list[str] = []

    async def remove(self: Entity, **_: object) -> None:
        removed.append(self.entity_id)

    before = len(gateway.requests)
    old_ids = {entity.entity_id for entity in running.values()}
    with monkeypatch.context() as patched:
        patched.setattr(Entity, "async_remove", remove)
        for entity_id in sorted(old_ids):
            registry.async_update_entity(entity_id, new_entity_id=f"{entity_id}_new")
        await hass.async_block_till_done()

    assert removed == []
    assert len(gateway.requests) == before
    assert {entity.entity_id for entity in running.values()} == {
        f"{old}_new" for old in old_ids
    }
    for old in old_ids:
        assert hass.states.get(old) is None
        assert hass.states.get(f"{old}_new") is not None

    # A report of the gateway reaches the switch once, under its new name.
    switch = running["AABB0011_AABB1122"]
    await gateway.push(telegram("AABB1122", [{"key": "switch", "value": "on"}]))
    await wait_until(lambda: hass.states.get(switch.entity_id).state == "on")

    # Nothing stays behind once the entry is unloaded and set up again.
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert await wait_for_entity(hass, "switch", "AABB0011_AABB1122") == (
        switch.entity_id
    )
    assert all(hass.states.get(old) is None for old in old_ids)
