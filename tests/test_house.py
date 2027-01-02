"""House dashboard: for every user, and nothing of OPUS can be changed from it."""

from __future__ import annotations

import asyncio
import base64
import json
import re
import shutil
import subprocess
from pathlib import Path
from types import MappingProxyType
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from homeassistant.auth.models import Group, User
from homeassistant.components.frontend import async_panel_exists
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigEntryDisabler,
    ConfigEntryState,
)
from homeassistant.core import CoreState, HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import condition, trigger
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store
from homeassistant.setup import async_setup_component

from custom_components.opus_greennet.config_backup.client import InternalClient
from custom_components.opus_greennet.const import DOMAIN
from custom_components.opus_greennet.floor_plan import COMMAND as PLAN
from custom_components.opus_greennet.floor_plan import PAGE_FILES
from custom_components.opus_greennet.floor_plan import PANEL_FILE as PLAN_FILE
from custom_components.opus_greennet.floor_plan import store as plan_store
from custom_components.opus_greennet.floor_plan.store import FloorPlanError
from custom_components.opus_greennet.house import (
    COMMAND,
    PANEL_FILE,
    PANEL_URL_PATH,
    TITLES,
    _goals,
)
from custom_components.opus_greennet.house.automations import async_automations
from custom_components.opus_greennet.house.store import (
    DATA_HOUSE,
    STORE_KEY,
    STORE_VERSION,
    HouseError,
    HouseStore,
)
from tests.fake_gateway import EURID, FakeGateway, device_object, telegram
from tests.ha_helpers import setup_bridge
from tests.test_system_check import admin, page  # noqa: F401

DEVICE = "0581AB01"
OTHER = "0581AB02"


def plan_text() -> str:
    """The script of the floor plan, with the parts it is written in."""
    files = (*PAGE_FILES, PLAN_FILE)
    return "".join(file.read_text(encoding="utf-8") for file in files)


@pytest.fixture
async def entry(hass: HomeAssistant, gateway: FakeGateway, admin: User) -> Any:  # noqa: F811
    gateway.devices = [
        device_object(DEVICE, "D2-01-01", friendly_id="Dose", dbm=-60),
        device_object(OTHER, "D2-01-01", friendly_id="Licht", dbm=-84),
    ]
    return await setup_bridge(hass, gateway)


@pytest.fixture
async def ask(entry: Any, page: Any) -> Any:  # noqa: F811
    async with page() as call:

        async def send(command: str, **fields: Any) -> Any:
            answer = await call(type=command, **fields)
            return answer["result"] if answer["success"] else answer["error"]["code"]

        yield send


@pytest.fixture
async def floor(entry: Any, ask: Any) -> str:
    """Return a floor with one device of the gateway, on the shown page."""
    target = {"entry_id": entry.entry_id}
    saved = await ask(f"{PLAN}/save_floor", name="Ground floor", **target)
    place = {"floor_id": saved["floor_id"], "device_id": DEVICE, "at": [0.2, 0.3]}
    assert await ask(f"{PLAN}/place", **place, **target) is None
    assert await ask(f"{COMMAND}/show", on=True) == {"shown": True}
    return str(saved["floor_id"])


def _id(hass: HomeAssistant, address: str) -> str:
    return next(
        device.id
        for device in dr.async_get(hass).devices
        if any(address in str(one).upper() for one in device.identifiers)
    )


def _foreign(hass: HomeAssistant, entry: ConfigEntry[Any], name: str = "lamp") -> str:
    """Return the ID of a device that no gateway knows."""
    return (
        dr.async_get(hass)
        .async_get_or_create(
            config_entry_id=entry.entry_id, identifiers={("other", name)}, name=name
        )
        .id
    )


async def test_the_page_is_off_until_an_administrator_shows_it(
    hass: HomeAssistant, entry: Any, ask: Any
) -> None:
    assert not async_panel_exists(hass, PANEL_URL_PATH)
    for command, fields in (
        ("get", {}),
        ("image", {"image_id": "x"}),
        ("automations", {}),
        ("share_automations", {"on": True}),
        ("place", {"floor_id": "x", "places": {}}),
    ):
        assert await ask(f"{COMMAND}/{command}", **fields) == "not_shown"
    assert (await ask(f"{PLAN}/get"))["house"] is False

    assert await ask(f"{COMMAND}/show", on=True) == {"shown": True}
    assert async_panel_exists(hass, PANEL_URL_PATH)
    assert (await ask(f"{PLAN}/get"))["house"] is True
    assert (await ask(f"{COMMAND}/get"))["floors"] == []
    # Still on after a restart.
    store = HouseStore(hass)
    await store.async_load()
    assert store.shown

    assert await ask(f"{COMMAND}/show", on=False) == {"shown": False}
    assert not async_panel_exists(hass, PANEL_URL_PATH)
    assert await ask(f"{COMMAND}/get") == "not_shown"

    # Without a gateway there is no house.
    await ask(f"{COMMAND}/show", on=True)
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert not async_panel_exists(hass, PANEL_URL_PATH)


async def test_every_user_sees_the_house_but_no_address(
    hass: HomeAssistant,
    gateway: FakeGateway,
    floor: str,
    page: Any,  # noqa: F811
) -> None:
    user = await hass.auth.async_create_user("Wall", group_ids=["system-users"])
    gateway.requests.clear()
    async with page(user) as call:
        answer = (await call(type=f"{COMMAND}/get"))["result"]
        for command, fields in (
            ("show", {"on": False}),
            ("place", {"floor_id": floor, "places": {}}),
        ):
            refused = await call(type=f"{COMMAND}/{command}", **fields)
            assert refused["error"]["code"] == "unauthorized"
    key = _id(hass, DEVICE)
    assert answer["floors"][0]["places"] == {key: [0.2, 0.3]}
    assert key in answer["own"]
    assert answer["admin"] is False
    assert answer["waiting"] is False
    text = json.dumps(answer).upper()
    assert not any(one in text for one in (DEVICE, OTHER, EURID.upper()))
    # Looking asks the gateway for nothing.
    assert gateway.requests == []


async def test_automations_are_for_administrators_unless_shown_to_all(
    hass: HomeAssistant,
    floor: str,
    ask: Any,
    page: Any,  # noqa: F811
) -> None:
    """Home Assistant does not tell other users what an automation does either."""
    await condition.async_setup(hass)
    await trigger.async_setup(hass)
    hass.states.async_set("light.a", "off")
    action = {"action": "light.turn_on", "target": {"entity_id": "light.a"}}
    motion = {"trigger": "time", "at": "12:00:00"}
    yaml = [{"alias": "Noon", "triggers": [motion], "actions": [action]}]
    assert await async_setup_component(hass, "automation", {"automation": yaml})
    await hass.async_block_till_done()
    share = f"{COMMAND}/share_automations"

    async def shared_with(group: str) -> list[Any]:
        user = await hass.auth.async_create_user("Wall", group_ids=[group])
        async with page(user) as call:
            assert (await call(type=share, on=True))["error"]["code"] == "unauthorized"
            seen = (await call(type=f"{COMMAND}/get"))["result"]["automations"]
            answer = await call(type=f"{COMMAND}/automations")
        if not answer["success"]:
            return [seen, answer["error"]["code"]]
        return [seen, *(one["to"][0] for one in answer["result"]["automations"])]

    groups = ("system-users", "system-read-only")
    for group in groups:
        assert await shared_with(group) == [False, "not_shared"]
    assert (await ask(f"{COMMAND}/get"))["automations"] is True
    assert len((await ask(f"{COMMAND}/automations"))["automations"]) == 1

    assert (await ask(f"{PLAN}/get"))["house_automations"] is False
    assert await ask(share, on=True) == {"shared": True}
    assert (await ask(f"{PLAN}/get"))["house_automations"] is True
    for group in groups:
        assert await shared_with(group) == [True, ["light.a"]]
    # Still so after a restart, and what could not be saved is not shown.
    store = HouseStore(hass)
    await store.async_load()
    assert store.automations
    with patch.object(Store, "async_save", side_effect=OSError):
        assert await ask(share, on=False) == "save_failed"
    assert (await ask(f"{PLAN}/get"))["house_automations"] is True
    assert await ask(share, on=False) == {"shared": False}
    assert await shared_with("system-users") == [False, "not_shared"]


async def test_only_devices_of_others_get_a_place(
    hass: HomeAssistant, entry: Any, gateway: FakeGateway, floor: str, ask: Any
) -> None:
    lamp = _foreign(hass, entry)
    hass.states.async_set("light.alone", "on")
    before = await ask(f"{PLAN}/get")
    gateway.requests.clear()

    async def place(places: Any, on: str = floor) -> Any:
        return await ask(f"{COMMAND}/place", floor_id=on, places=places)

    assert await place({lamp: [0.5, 0.5], "light.alone": [0.1, 0.1]}) is None
    own = {_id(hass, DEVICE): [0.2, 0.3]}
    shown = (await ask(f"{COMMAND}/get"))["floors"][0]["places"]
    assert shown == {**own, lamp: [0.5, 0.5], "light.alone": [0.1, 0.1]}

    for places, code in (
        ({_id(hass, DEVICE): [0.9, 0.9]}, "not_found"),
        ({"0" * 32: [0.9, 0.9]}, "not_found"),
        ({"light.unknown": [0.9, 0.9]}, "not_found"),
        ({lamp: [2, 0]}, "bad_place"),
        ({"../x": [0, 0]}, "bad_place"),
        ([lamp], "bad_place"),
    ):
        assert await place(places) == code
    assert await place({lamp: [0, 0]}, "0" * 16) == "not_found"
    assert (await ask(f"{COMMAND}/get"))["floors"][0]["places"] == shown

    assert await place({"light.alone": None}) is None
    assert "light.alone" not in (await ask(f"{COMMAND}/get"))["floors"][0]["places"]
    # The floor plan and the gateway have seen nothing of all this.
    assert await ask(f"{PLAN}/get") == {**before, "house_others": True}
    assert gateway.requests == []


async def test_the_house_stays_without_the_gateway(
    hass: HomeAssistant, entry: Any, floor: str, ask: Any
) -> None:
    before = await ask(f"{COMMAND}/get")
    key = _id(hass, DEVICE)
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED
    after = await ask(f"{COMMAND}/get")
    assert after["waiting"] is True
    assert after["floors"] == before["floors"]
    assert after["symbols"][key] == before["symbols"][key] != "unknown"
    assert async_panel_exists(hass, PANEL_URL_PATH)


def _switch(hass: HomeAssistant, key: str) -> er.RegistryEntry:
    return next(
        one
        for one in er.async_entries_for_device(er.async_get(hass), key)
        if one.domain == "switch" and one.platform == DOMAIN
    )


def _helper(
    hass: HomeAssistant, switch: er.RegistryEntry, shown_as: str
) -> ConfigEntry[Any]:
    """Return the helper of Home Assistant that shows a switch as something else."""
    helper: ConfigEntry[Any] = ConfigEntry(
        data={},
        discovery_keys=MappingProxyType({}),
        domain="switch_as_x",
        minor_version=1,
        options={"entity_id": switch.id, "target_domain": shown_as},
        source="user",
        subentries_data=None,
        title=shown_as,
        unique_id=None,
        version=1,
    )
    hass.config_entries._entries[helper.entry_id] = helper
    return helper


async def test_the_page_hears_whether_a_device_answered(
    hass: HomeAssistant,
    entry: Any,
    gateway: FakeGateway,
    floor: str,
    page: Any,  # noqa: F811
) -> None:
    """Told by its entities, never by its address, and nothing is sent for it."""
    switch = _switch(hass, key := _id(hass, DEVICE))
    helper = _helper(hass, switch, "light")
    twin = er.async_get(hass).async_get_or_create(
        "light", "switch_as_x", "twin", config_entry=helper, device_id=key
    )
    want = sorted([switch.entity_id, twin.entity_id])
    target = {"entity_id": switch.entity_id}
    report = telegram(DEVICE, [{"key": "switch", "channel": 0, "value": "on"}])
    async with page() as call:
        assert (await call(type=f"{COMMAND}/answers"))["success"]
        before = len(gateway.requests)
        # What nobody asked for is no answer.
        await gateway.push(report)
        assert (await call(type="ping"))["type"] == "pong"
        assert len(gateway.requests) == before

        await hass.services.async_call("switch", "turn_on", target, blocking=True)
        await gateway.push(report)
        told = await call(type="ping")
        assert told["event"] == {"entities": want, "answered": True}
        assert DEVICE not in json.dumps(told)

    async with page() as call:
        await call(type=f"{COMMAND}/answers")
        await hass.services.async_call("switch", "turn_off", target, blocking=True)
        coordinator = entry.runtime_data.coordinator
        coordinator._feedback._clear_switch_estimate((DEVICE, 0), notify=True)
        told = await call(type="ping")
        assert told["event"] == {"entities": want, "answered": False}


async def test_an_answer_is_only_told_to_who_may_see_the_device(
    hass: HomeAssistant,
    gateway: FakeGateway,
    floor: str,
    ask: Any,
    page: Any,  # noqa: F811
) -> None:
    switch = _switch(hass, _id(hass, DEVICE))
    twin = _switch(hass, _id(hass, OTHER))
    user = await hass.auth.async_create_user("Guest", group_ids=["system-users"])
    policy = {"entities": {"entity_ids": {twin.entity_id: True}}}
    user.groups = [Group(name="Guests", policy=policy)]
    user.invalidate_cache()
    async with page(user) as call:
        assert (await call(type=f"{COMMAND}/answers"))["success"]
        for one, address in ((switch, DEVICE), (twin, OTHER)):
            target = {"entity_id": one.entity_id}
            await hass.services.async_call("switch", "turn_on", target, blocking=True)
            function = {"key": "switch", "channel": 0, "value": "on"}
            await gateway.push(telegram(address, [function]))
        told = await call(type="ping")
        assert told["event"]["entities"] == [twin.entity_id]
    assert await ask(f"{COMMAND}/show", on=False) == {"shown": False}
    assert await ask(f"{COMMAND}/answers") == "not_shown"


BLIND = "0581AB03"


async def test_a_guest_reads_only_the_heating_they_may_see(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
    page: Any,  # noqa: F811
) -> None:
    """A temperature on the plan is no way around the rules of Home Assistant."""
    gateway.devices = [
        device_object(
            address,
            "A5-20-06",
            friendly_id=name,
            states=[
                {"key": "temperature", "value": 21.5},
                {"key": "currentTemperature", "value": 21.5},
            ],
        )
        for address, name in ((DEVICE, "Kitchen"), (OTHER, "Bedroom"))
    ]
    await setup_bridge(hass, gateway)
    kitchen, bedroom = _id(hass, DEVICE), _id(hass, OTHER)
    registry = er.async_get(hass)
    allowed = {
        entity.entity_id: True
        for entity in er.async_entries_for_device(registry, kitchen)
        if entity.domain in ("climate", "sensor")
    }
    assert allowed
    user = await hass.auth.async_create_user("Guest", group_ids=["system-users"])
    async with page() as call:
        assert (await call(type=f"{COMMAND}/show", on=True))["success"]
        heating = (await call(type=f"{COMMAND}/get"))["result"]["heating"]
        assert set(heating) == {kitchen, bedroom}
    async with page(user) as call:
        assert (await call(type=f"{COMMAND}/get"))["result"]["heating"] == heating
    user.groups = [Group(name="Guests", policy={"entities": {"entity_ids": allowed}})]
    user.invalidate_cache()
    async with page(user) as call:
        answer = (await call(type=f"{COMMAND}/get"))["result"]
    assert answer["heating"] == {kitchen: heating[kitchen]}
    # Without an entity there is nothing that says who may read it.
    for entity in er.async_entries_for_device(registry, kitchen):
        registry.async_remove(entity.entity_id)
    async with page(user) as call:
        answer = (await call(type=f"{COMMAND}/get"))["result"]
    assert answer["heating"] == {}


@pytest.fixture
async def blind(hass: HomeAssistant, gateway: FakeGateway, admin: User) -> str:  # noqa: F811
    """Return a blind that is 80 % open and needs a minute, on the shown page."""
    gateway.devices = [
        device_object(
            BLIND,
            "D2-05-02",
            friendly_id="Blind",
            configuration={
                "parameters": [{"key": "verticalMovementTime", "value": 60}]
            },
            states=[{"key": "position", "value": 20.0}],
        )
    ]
    await setup_bridge(hass, gateway)
    await hass.data[DATA_HOUSE].async_show(True)
    return next(
        one.entity_id
        for one in er.async_get(hass).entities.values()
        if one.domain == "cover"
    )


async def test_a_blind_on_its_way_tells_its_goal_until_it_changes(
    hass: HomeAssistant,
    gateway: FakeGateway,
    blind: str,
    admin: User,  # noqa: F811
) -> None:
    """A new goal in the same direction changes no state in Home Assistant."""
    target = {"entity_id": blind}

    async def act(action: str, **data: Any) -> None:
        await hass.services.async_call("cover", action, target | data, blocking=True)

    told: list[dict[str, int]] = []
    connection = MagicMock(user=admin, subscriptions={})
    connection.send_message = lambda message: told.append(message["event"]["goals"])
    _goals(hass, connection, {"id": 1})
    assert told[-1] == {}
    await act("set_cover_position", position=39)
    assert hass.states.get(blind).state == "closing"
    assert told[-1] == {blind: 39}
    # Somebody else sends it on, for example at the wall: still closing.
    function = {"key": "position", "channel": 0, "value": "90"}
    await gateway.push(telegram(BLIND, [function], direction="to"))
    await hass.async_block_till_done()
    assert hass.states.get(blind).state == "closing"
    assert told[-1] == {blind: 10}
    await act("stop_cover")
    assert told[-1] == {}
    # All the way is what the direction says already.
    await act("set_cover_position", position=30)
    assert told[-1] == {blind: 30}
    await act("close_cover")
    assert hass.states.get(blind).state == "closing"
    assert told[-1] == {}


async def test_a_goal_is_only_told_to_who_may_see_the_blind(
    hass: HomeAssistant,
    blind: str,
    page: Any,  # noqa: F811
) -> None:
    user = await hass.auth.async_create_user("Guest", group_ids=["system-users"])
    user.groups = [Group(name="Guests", policy={"entities": {"entity_ids": {}}})]
    user.invalidate_cache()
    async with page(user) as call:
        data = {"entity_id": blind, "position": 39}
        await hass.services.async_call(
            "cover", "set_cover_position", data, blocking=True
        )
        assert (await call(type=f"{COMMAND}/goals"))["success"]
        assert (await call(type="ping"))["event"] == {"goals": {}}
    await hass.data[DATA_HOUSE].async_show(False)
    async with page() as call:
        assert (await call(type=f"{COMMAND}/goals"))["error"]["code"] == "not_shown"


def test_the_page_names_a_goal_only_while_the_blind_moves() -> None:
    script = """
const fill = (text, values) => text.replace("{percent}", values.percent);
const says = (states, goals) => (function (id) { BODY }).call({
  _statesOf: () => states, _goals: goals, _fill: fill,
  _say: { heads_for: "Moving to {percent} %" },
}, "a");
const at = (entity_id, state) => ({ entity_id, state });
const both = [at("cover.a", "closing"), at("cover.b", "closing")];
console.log(JSON.stringify([
  says([at("cover.a", "closing")], { "cover.a": 39 }),
  says([at("cover.a", "open")], { "cover.a": 39 }),
  says([at("cover.a", "closing")], {}),
  says(both, { "cover.a": 39 }),
  says(both, { "cover.a": 39, "cover.b": 39 }),
]));
""".replace("BODY", _method("_headsFor(id)"))
    if (node := shutil.which("node")) is None:
        pytest.skip("Node.js is not installed")
    told = subprocess.run([node, "-e", script], capture_output=True, check=True)  # noqa: S603
    want = "Moving to 39 %"
    assert json.loads(told.stdout) == [want, None, None, None, want]


def test_only_a_report_that_fits_counts_as_done() -> None:
    """What Home Assistant expects is no answer, and nothing is sent twice."""
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    check = script.split("    _check() {", 1)[1].split("\n    }\n", 1)[0]
    assert "if (answered && state && done(state)) this._tell(entity, true)" in check
    waiting = script.split("    _expect(id, entity", 1)[1].split("    _hush(id) {", 1)[
        0
    ]
    assert "callService" not in waiting
    assert "_act(" not in waiting


async def test_the_output_of_an_alarm_system_is_locked(
    hass: HomeAssistant, entry: Any, floor: str, ask: Any
) -> None:
    key = _id(hass, DEVICE)
    assert (await ask(f"{COMMAND}/get"))["locked"] == []
    answer = await ask(
        f"{PLAN}/set_alarm",
        entry_id=entry.entry_id,
        device_id=DEVICE,
        channel=0,
        on=True,
    )
    assert isinstance(answer, dict)
    entities = er.async_get(hass)
    switch = _switch(hass, key)
    # The same output, shown as a siren by the helper of Home Assistant.
    helper = _helper(hass, switch, "siren")
    twin = entities.async_get_or_create(
        "siren", "switch_as_x", "twin", config_entry=helper, device_id=key
    )
    want = sorted([switch.entity_id, twin.entity_id])
    answer = await ask(f"{COMMAND}/get")
    assert answer["locked"] == want
    assert answer["symbols"][key] == "siren"
    # Also while the gateway cannot be asked.
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert (await ask(f"{COMMAND}/get"))["locked"] == want


async def test_which_automation_switches_what(hass: HomeAssistant, admin: User) -> None:  # noqa: F811
    area = ar.async_get(hass).async_create("Living room")
    entities = er.async_get(hass)
    names = {}
    for domain, name in (("light", "room"), ("switch", "room")):
        one = entities.async_get_or_create(domain, "test", name)
        entities.async_update_entity(one.entity_id, area_id=area.id)
        names[domain] = one.entity_id
        hass.states.async_set(one.entity_id, "off")
    for name in ("binary_sensor.motion", "light.a", "light.b", "light.c", "cover.d"):
        hass.states.async_set(name, "off")
    hass.states.async_set("group.both", "off", {"entity_id": ["light.a", "light.b"]})

    def turn_on(**target: Any) -> dict[str, Any]:
        return {"action": "light.turn_on", "target": target}

    motion = {"trigger": "state", "entity_id": "binary_sensor.motion"}
    yaml = [
        {
            "id": "nested",
            "alias": "Nested",
            "triggers": [motion],
            "actions": [
                {
                    "choose": [
                        {
                            "conditions": [
                                {
                                    "condition": "state",
                                    "entity_id": "light.c",
                                    "state": "on",
                                }
                            ],
                            "sequence": [turn_on(entity_id="group.both")],
                        }
                    ],
                    "default": [
                        {
                            "action": "cover.open_cover",
                            "target": {"entity_id": "cover.d"},
                        }
                    ],
                }
            ],
        },
        {
            "alias": "Area",
            "triggers": [{"trigger": "time", "at": "12:00:00"}],
            "actions": [turn_on(area_id=area.id)],
        },
        {
            "alias": "Template",
            "variables": {"lamp": "light.a"},
            "triggers": [
                {
                    "trigger": "template",
                    "value_template": "{{ is_state('binary_sensor.motion', 'on') }}",
                }
            ],
            "actions": [
                turn_on(entity_id="{{ lamp }}"),
                turn_on(entity_id="{{ states.light | first }}"),
            ],
        },
    ]
    await condition.async_setup(hass)
    await trigger.async_setup(hass)
    assert await async_setup_component(hass, "automation", {"automation": yaml})
    await hass.async_block_till_done()
    found = {
        one["entity_id"].removeprefix("automation."): one
        for one in async_automations(hass, admin)
    }
    nested = found["nested"]
    assert nested["from"] == [["binary_sensor.motion"], []]
    # The condition only asks for light.c.
    assert nested["to"] == [["cover.d", "group.both", "light.a", "light.b"], []]
    assert (nested["partly"], nested["edit"]) == (False, "nested")
    assert found["area"]["to"][0] == [names["light"]]
    assert found["template"]["from"][0] == ["binary_sensor.motion"]
    assert found["template"]["to"][0] == ["light.a"]
    assert found["template"]["partly"] is True

    user = await hass.auth.async_create_user("Wall", group_ids=["system-users"])
    assert all(one["edit"] is None for one in async_automations(hass, user))


async def test_a_file_that_cannot_be_read_is_not_overwritten(
    hass: HomeAssistant,
) -> None:
    store = HouseStore(hass)
    with patch.object(Store, "async_load", side_effect=OSError):
        await store.async_load()
    with patch.object(Store, "async_save") as save:
        with pytest.raises(HouseError):
            await store.async_show(True)
    assert not store.shown
    save.assert_not_called()


async def test_only_what_is_valid_comes_from_the_file(hass: HomeAssistant) -> None:
    floor, key = "0" * 16, "a" * 32
    file: Store[Any] = Store(hass, STORE_VERSION, STORE_KEY)
    await file.async_save(
        {
            "shown": "yes",
            "automations": 1,
            "places": {
                floor: {key: [0.1, 0.2], "x": [0, 0], "light.a": [5, 5]},
                "no floor": {"light.b": [0, 0]},
            },
            "known": {key: {"symbol": "nonsense"}, "light.a": 5},
        }
    )
    store = HouseStore(hass)
    await store.async_load()
    assert store.shown is False
    assert store.automations is False
    assert store.places == {floor: {key: [0.1, 0.2]}}
    assert store.known == {}
    assert DATA_HOUSE not in hass.data


def test_the_page_only_uses_its_own_commands() -> None:
    """The rule of the page: look and switch, never set up anything of OPUS."""
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    assert set(re.findall(r"\$\{COMMAND\}/(\w+)", script)) <= {
        "get",
        "image",
        "automations",
        "answers",
        "goals",
        "place",
        "scenes",
    }
    assert f'"{DOMAIN}/house"' in script
    assert "innerHTML" not in script
    assert set(TITLES) == {"de", "en"}


def test_a_plan_cut_to_its_rooms_pushes_no_bar_below_the_dashboard() -> None:
    """Seen at a real house: the sheet lets its paper stick out, the frame scrolled."""
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    frame = re.search(r"^  \.frame \{([^}]*)\}", script, re.MULTILINE)
    assert frame is not None
    assert "overflow: clip" in frame.group(1)
    assert "overflow: auto" not in frame.group(1)


def test_every_kind_of_another_brand_has_a_symbol_and_a_name() -> None:
    """A kind without a name would stand as a blank line in the list to take over."""
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    icons = re.search(r"const MORE_ICONS = \{(.*?)\};", script, re.DOTALL)
    assert icons is not None
    kinds = set(re.findall(r"(\w+): \"mdi:", icons.group(1)))
    assert {
        "camera",
        "sprinkler",
        "charger",
        "heatpump",
        "solar",
        "ventilation",
        "daylight",
        "gas",
        "air",
        "weather",
    } <= kinds
    for language in ("en", "de"):
        block = script.split(f"\n  {language}: {{", 1)[1].split("\n  },", 1)[0]
        names = re.search(r"kinds: \{(.*?)\}", block, re.DOTALL)
        assert names is not None
        assert kinds <= set(re.findall(r"(\w+): \"", names.group(1))), language
    # Water is opened and closed, nothing else of a valve is touched.
    assert 'valve: ["open_valve", "close_valve"]' in script
    # The rain sensor of an irrigation is no water in the house.
    assert 'kind === "leak" && WATERING.test(about)' in script
    watering = re.search(r"const WATERING = /(.*?)/i;", script)
    assert watering is not None
    # A water detector in the garden house still warns.
    assert not re.search(watering.group(1), "Wassermelder Gartenhaus", re.IGNORECASE)
    assert re.search(watering.group(1), "Gardena Regensensor", re.IGNORECASE)


def test_a_gas_valve_cannot_be_opened_from_the_dashboard() -> None:
    """A valve of Home Assistant can also be the one for gas."""
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    assert 'attributes.device_class === "gas"' in script
    assert "if (valve && !isGas(valve))" in script
    listed = script.split("    _switchable(id) {", 1)[1].split("\n    }", 1)[0]
    assert "!isGas(state)" in listed


def test_a_valve_on_the_dashboard_is_read_out_as_a_valve() -> None:
    """The number on a radiator alone does not say what it counts."""
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    assert 'contains("valve") ? this._fill(this._texts.heat.valve' in script


def test_what_moves_on_the_dashboard_can_be_taken_off_again() -> None:
    """A tone that is not in the list would stay on the symbol for good."""
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    tones = re.search(r"this\._tones = \[(.*?)\];", script)
    assert tones is not None
    known = set(re.findall(r'"(\w+)"', tones.group(1)))
    for tone in ("slides", "back", "lifts", "daylight", "sunny", "blows", "waters"):
        assert tone in known, tone
        assert f".mark.{tone}" in script or f".{tone} .dot" in script, tone
    # With a thermometer in it a sensor stays a thermometer.
    assert 'measures("illuminance", "irradiance") && !measures("temperature"' in script


def test_a_door_is_never_opened_by_one_tap_or_with_a_code() -> None:
    """Unlocking and opening ask first, and a code is not handled here at all."""
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    assert 'lock: ["lock", "unlock", "open"]' in script
    assert 'this._guarded(state, "unlock"' in script
    assert 'this._guarded(state, "open"' in script
    assert '_act(state, "unlock")' not in script
    assert '_act(state, "open")' not in script
    coded = script.index("if (state.attributes.code_format) return")
    assert coded < script.index('this._guarded(state, "unlock"')
    assert "code:" not in script.split("async _act(")[1].split("_tapDevice(")[0]


def test_every_tone_of_a_lock_has_a_colour() -> None:
    """A jammed lock would otherwise look like a lamp that is on."""
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    assert 'plain(state, "on red")' in script
    assert '"red"' in re.search(r"this\._tones = \[(.*?)\];", script).group(1)
    assert ".mark.red .dot {" in script


def test_a_page_only_takes_up_what_it_left_itself() -> None:
    """The house dashboard shares the script of the floor plan."""
    script = plan_text()
    assert "if (shared.leftFor?.page === this.localName) {" in script
    assert "shared.leftFor = { page: this.localName, " in script


def test_gas_is_an_alarm_and_stale_air_is_not() -> None:
    """Only what endangers people wakes the dashboard; a stuffy room is a colour."""
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    assert 'gas: "gas", carbon_monoxide: "co"' in script
    # A detector for smoke and gas warns of both, and the list beside the plan names it.
    dangers = re.search(r"const DANGERS = (.*?);\n", script)
    assert dangers is not None
    for name in ("smoke", "heat", "carbon_monoxide", "gas"):
        assert f'"{name}"' in dangers.group(1), name
    assert "DANGERS.find(([, classes]) => classes.some(flag))" in script
    assert "live.filter(([, now]) => now?.alarm).map(" in script
    air = script.split('if (kind === "air") {')[1].split('if (kind === "weather")')[0]
    assert "alarm" not in air
    assert '"stale"' in re.search(r"this\._tones = \[(.*?)\];", script).group(1)


def test_a_name_alone_does_not_make_a_device_something_else() -> None:
    """A hot water tank is no battery and a window contact for airing no fan."""
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    storage = re.search(r"const STORAGE = /(.*?)/i;", script)
    assert storage is not None
    assert not re.search(storage.group(1), "Warmwasserspeicher", re.IGNORECASE)
    assert re.search(storage.group(1), "Batteriespeicher Keller", re.IGNORECASE)
    # Without a fan a ventilation system is only told after the detectors.
    assert script.index("if (kind && !(kind ===") < script.index(
        'if (VENTING.test(about) && (has("sensor")'
    )
    # A person in front of the door does not ring the bell.
    bell = script.split('if (kind === "doorbell")')[1].split("\n")[0]
    assert "occupancy" not in bell


def test_every_kind_belongs_to_a_group_that_can_be_hidden() -> None:
    """A kind without a group would hide among the wall switches."""
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    groups = script.split("const GROUPS = {")[1].split("\n};", 1)[0]
    grouped = re.findall(r'"([a-z]+)"', groups)
    assert len(grouped) == len(set(grouped))
    icons = re.search(r"const MORE_ICONS = \{(.*?)\};", script, re.DOTALL)
    assert icons is not None
    assert set(re.findall(r"(\w+): \"mdi:", icons.group(1))) <= set(grouped)
    names = set(re.findall(r"^  (\w+): \[", groups, re.MULTILINE))
    for block in re.findall(r"\n    groups: \{(.*?)\}", script):
        assert names == set(re.findall(r"(\w+): \"", block))
    # An alarm shows its device, whatever is hidden.
    assert ".mark.unseen:not(.alarm)" in script
    # The group says so too, and devices nobody can reach are not told as quiet.
    state = script.split("    _stateOf(group, live) {")[1].split("\n    }\n", 1)[0]
    assert "words.raised : live" in state
    assert state.index('"away"') < state.index("words.quiet")


def test_the_card_of_a_device_tells_only_about_that_device() -> None:
    """The findings of looking at the dashboard in a real house."""
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    # The chosen device has its name, also in a wall and as a detector.
    assert ".mark.quiet .tag { display: none; }" not in script
    assert ".mark.quiet:not([aria-pressed=true]) .tag { display: none; }" in script
    # What automations connect it with is there although its group is hidden.
    assert ":not(.partner)" in script
    # A refusal or a question stays with the device it belongs to.
    act = script.split("    async _act(")[1].split("\n    }\n", 1)[0]
    assert "this._refused = this._selected === chosen" in act
    row = script.split("// A tap goes there, also to another floor.")[1].split("\n")[1]
    assert "this._goTo(other)" in row
    go = script.split("    _goTo(id) {")[1].split("\n    }\n", 1)[0]
    assert "this._sure = null" in go
    assert "this._refused = false" in go
    # The output beside an alarm system is told by its name.
    assert "const several = states.length > 1 || siren;" in script
    # An appliance may tell its power in kilowatts.
    assert "power ? power.watts > 5" in script
    # An open window does not hide a door that is not locked.
    wing = script.split('if (group === "wing") {')[1].split("\n      }\n", 1)[0]
    assert "[words.some_open, on - loose], [words.unlocked, loose]" in wing


def test_a_lamp_that_is_on_is_yellow_and_a_socket_blue_whatever_the_led() -> None:
    """Red is left to alarms, so the colour of the LED is not taken over."""
    package = Path(PANEL_FILE).parents[2]
    plan = package / "floor_plan/frontend/opus-floor-plan-panel.js"
    devices = package / "system_check/frontend/opus-system-check-panel.js"
    for source in (*PAGE_FILES, plan, devices, Path(PANEL_FILE)):
        script = source.read_text(encoding="utf-8")
        assert "led_color" not in script
        assert ".on.red" not in script
    assert 'tone: lit ? "lit" : "on",' in plan_text()
    assert '|| lights.length ? "lit" : "on";' in devices.read_text(encoding="utf-8")


async def test_which_switch_controls_several_devices(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
    page: Any,  # noqa: F811
) -> None:
    """Links at the devices are told by their names here, never by an address."""

    def listens(*links: tuple[str, str]) -> dict[str, Any]:
        return {
            "inbound": [
                {
                    "deviceId": sender,
                    "eep": "F6-02-01",
                    "parameters": [{"key": "rocker", "value": rocker}],
                }
                for sender, rocker in links
            ],
            "outbound": [],
        }

    button, stranger = "FEF01001", "FEF0BEEF"
    gateway.devices = [
        device_object(button, "F6-02-01", friendly_id="Taster"),
        device_object(
            DEVICE,
            "D2-01-01",
            friendly_id="Dose",
            linkTables=listens((button, "A0AI"), (stranger, "B0BI"), (EURID, "A0AI")),
        ),
        device_object(
            OTHER,
            "D2-01-01",
            friendly_id="Licht",
            linkTables=listens((button, "B0BI"), (stranger, "B0BI")),
        ),
    ]
    await setup_bridge(hass, gateway)
    async with page() as call:
        await call(type=f"{COMMAND}/show", on=True)
        answer = (await call(type=f"{COMMAND}/get"))["result"]
    lamp, socket = _id(hass, OTHER), _id(hass, DEVICE)
    by_source = {link["from"]: link for link in answer["links"]}
    assert set(by_source) == {_id(hass, button), None}
    assert by_source[_id(hass, button)]["to"] == {socket: ["A"], lamp: ["B"]}
    assert by_source[None]["to"] == {socket: ["B"], lamp: ["B"]}
    assert by_source[None]["name"] is None
    # The random IDs of Home Assistant can hold any four characters.
    text = json.dumps(answer)
    for own in (lamp, socket, _id(hass, button)):
        text = text.replace(own, "")
    text = text.upper()
    assert not any(one in text for one in (button, stranger, "BEEF", EURID.upper()))


async def test_which_of_two_outputs_a_wall_switch_controls(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
    page: Any,  # noqa: F811
) -> None:
    """Each output is told as Home Assistant shows it, as a light or a switch."""
    links = [("FEF0BEE1", 1), ("FEF0BEE2", 1), ("FEF0BEE3", 0), ("FEF0BEE4", None)]
    gateway.devices = [
        device_object(
            OTHER,
            "D2-01-11",
            friendly_id="Licht",
            linkTables={
                "inbound": [
                    {
                        "deviceId": sender,
                        "eep": "F6-02-01",
                        "parameters": [{"key": "rocker", "value": "A0AI"}]
                        + (
                            []
                            if channel is None
                            else [{"key": "channel", "value": str(channel)}]
                        ),
                    }
                    for sender, channel in links
                ],
                "outbound": [],
            },
        ),
        device_object(DEVICE, "D2-01-01", friendly_id="Dose"),
    ]
    await setup_bridge(hass, gateway)
    key, entities = _id(hass, OTHER), er.async_get(hass)
    plain, shown = (
        next(
            entity
            for entity in er.async_entries_for_device(entities, key)
            if entity.domain == "switch"
            and entity.entity_category is None
            and entity.unique_id.endswith(f"{OTHER}_ch{channel}")
        )
        for channel in (0, 1)
    )
    helper = _helper(hass, shown, "light")
    twin = entities.async_get_or_create(
        "light", "switch_as_x", "twin", config_entry=helper, device_id=key
    )
    async with page() as call:
        await call(type=f"{COMMAND}/show", on=True)
        answer = (await call(type=f"{COMMAND}/get"))["result"]
    assert [link["outputs"] for link in answer["links"]] == [
        {key: [twin.entity_id]},
        {key: [twin.entity_id]},
        {key: [plain.entity_id]},
        {},
    ]


async def test_an_administrator_chooses_the_scenes_with_a_button(
    hass: HomeAssistant,
    ask: Any,
    floor: str,
    page: Any,  # noqa: F811
) -> None:
    """Up to six scenes or scripts; the page starts them, never this command."""
    assert (await ask(f"{COMMAND}/get"))["scenes"] == []
    hass.states.async_set("scene.good_night", "unknown")
    hass.states.async_set("script.all_off", "off")
    hass.states.async_set("light.lamp", "off")
    chosen = ["scene.good_night", "script.all_off"]
    assert await ask(f"{COMMAND}/scenes", scenes=chosen) == {"scenes": chosen}
    assert (await ask(f"{COMMAND}/get"))["scenes"] == chosen
    # Nothing but a scene or a script, each once, and only what exists.
    for wrong in (
        ["light.lamp"],
        ["scene.good_night", "scene.good_night"],
        "scene.good_night",
        [7],
        ["scene.Good Night"],
        [f"scene.s{number}" for number in range(7)],
    ):
        assert await ask(f"{COMMAND}/scenes", scenes=wrong) == "bad_scenes", wrong
    assert await ask(f"{COMMAND}/scenes", scenes=["scene.gone"]) == "not_found"
    assert hass.data[DATA_HOUSE].scenes == chosen
    # One that was deleted in Home Assistant has no button, and comes back with it.
    hass.states.async_remove("script.all_off")
    assert (await ask(f"{COMMAND}/get"))["scenes"] == ["scene.good_night"]
    assert hass.data[DATA_HOUSE].scenes == chosen
    # Every user sees the buttons, only an administrator chooses them.
    user = await hass.auth.async_create_user("Wall", group_ids=["system-users"])
    async with page(user) as call:
        answer = await call(type=f"{COMMAND}/get")
        assert answer["result"]["scenes"] == ["scene.good_night"]
        refused = await call(type=f"{COMMAND}/scenes", scenes=[])
        assert refused["error"]["code"] == "unauthorized"
    assert await ask(f"{COMMAND}/scenes", scenes=[]) == {"scenes": []}
    assert await ask(f"{COMMAND}/show", on=False) == {"shown": False}
    assert await ask(f"{COMMAND}/scenes", scenes=chosen) == "not_shown"


async def test_the_scenes_are_kept_and_a_broken_list_is_dropped(
    hass: HomeAssistant,
) -> None:
    """The file is written by this page alone, but it is read like any other."""
    store = HouseStore(hass)
    await store.async_set_scenes(["scene.good_night", "script.all_off"])
    again = HouseStore(hass)
    await again.async_load()
    assert again.scenes == ["scene.good_night", "script.all_off"]
    await Store(hass, STORE_VERSION, STORE_KEY).async_save(
        {"shown": True, "scenes": ["scene.good_night", "switch.siren"]}
    )
    broken = HouseStore(hass)
    await broken.async_load()
    assert broken.shown is True
    assert broken.scenes == []
    with patch.object(Store, "async_save", side_effect=OSError):
        with pytest.raises(HouseError):
            await store.async_set_scenes([])
    assert store.scenes == ["scene.good_night", "script.all_off"]


def test_only_lamps_are_switched_off_together() -> None:
    """A fridge on a socket must not go off with the lights."""
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    lit = script.split("    _lit(id) {", 1)[1].split("\n    }", 1)[0]
    assert 'this._groupOf(id) === "light"' in lit
    assert 'entity.startsWith("light.") && state === "on"' in lit
    # Through what can be switched here at all, so never what an alarm system hangs on.
    assert "this._switchable(id).filter(" in lit
    together = _method("async _lightsOff(ids, room = null)")
    assert together.count("callService(") == 1
    assert 'callService("light", "turn_off", {}, { entity_id: entities }' in together
    assert "ids.flatMap((id) => this._lit(id)" in together
    # The line of a group opens its list; what the plan shows is set on its own page.
    now = script.split("    _nowCard() {", 1)[1].split("\n    }\n", 1)[0]
    assert '"aria-expanded": String(open)' in now
    assert "_showGroups" not in now
    assert "words.fit," in now


def test_the_colour_of_a_group_follows_what_its_list_counts() -> None:
    """A coloured symbol with an empty list below it would contradict itself."""
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    now = script.split("    _nowCard() {", 1)[1].split("\n    }\n", 1)[0]
    assert "this._activeIn(group, members).length) main.classList.add(" in now
    # Red belongs to an alarm alone.
    assert "now?.alarm)) main.classList.add(" in now
    tones = script.split("  .is-light {", 1)[1].split("\n", 1)[0]
    assert "--bad" not in tones
    assert ".now .group.raised { --tone: var(--bad)" in script


def test_what_is_set_once_is_not_in_the_way_of_what_is_on() -> None:
    """Every user sets what the plan shows, only an administrator what all see."""
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    adapt = script.split("    _adaptCard() {", 1)[1].split("\n    }\n", 1)[0]
    assert "this._showGroups({ [group]: !this._isShown(group) })" in adapt
    for button in ("this._offer()", "this._choose()"):
        line = next(line for line in adapt.splitlines() if button in line)
        assert "this._admin && !this._full" in line


def test_the_window_of_home_assistant_never_opens_for_what_the_page_protects() -> None:
    """There a tap would unlock a door or switch a siren without a question."""
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    assert 'const NO_MORE = ["lock", "alarm_control_panel", "siren"];' in script
    allowed = script.split("    _mayShowMore(state) {", 1)[1].split("\n    }", 1)[0]
    assert "this._protected(state.entity_id)" in allowed
    assert "isGas(state)" in allowed
    assert "NO_MORE.includes(domain)" in allowed
    assert "GUARDED.includes(state.attributes.device_class)" in allowed
    button = script.split("    _moreButton(state) {", 1)[1].split("\n    }", 1)[0]
    assert button.lstrip().startswith("if (!this._mayShowMore(state)")
    main = script.split("    _mainState(id) {", 1)[1].split("\n    }", 1)[0]
    assert 'if (this._kind(id) === "siren") return null;' in main
    assert "&& this._mayShowMore(state))" in main
    # Only the button opens it. The night closes it: it would lie above the dark
    # screen, and an event without an entity does not close it (seen in 2026.12.4).
    assert script.count("this._showMore(") == 1
    assert "if (dark && this._night.hidden) this._closeMore();" in script
    assert 'querySelector("ha-more-info-dialog")?.closeDialog?.()' in script


def test_only_a_chosen_scene_is_started() -> None:
    """The page starts nothing a user could make up."""
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    assert 'const STARTED = ["scene", "script"];' in script
    run = script.split("    async _runScene(entity) {", 1)[1].split("\n    }", 1)[0]
    guard = "if (!this._scenes.includes(entity) || !STARTED.includes(domain)) return;"
    assert guard in run
    assert run.index(guard) < run.index("callService(")
    assert 'callService(domain, "turn_on", {}, { entity_id: entity }' in run
    # A scene takes its time by radio: a second tap sends nothing once more.
    assert run.index("if (this._running) return;") < run.index("callService(")
    assert run.count("this._running = null;") == 1
    # Besides the devices, the lights together and the scenes, nothing is called.
    assert script.count("callService(") == 3
    for language in ("en", "de"):
        block = script.split(f"\n  {language}: {{", 1)[1].split("\n  }},", 1)[0]
        for word in ("all_lights_off", "choose_scenes", "more_colour", "fit_shows"):
            assert f"{word}: " in block, (language, word)


def test_the_button_of_a_room_reaches_lamps_the_list_leaves_out() -> None:
    """With many lamps on, only the first are listed; none may stay on for that."""
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    members = script.split("    _members(group, live) {")[1].split("\n    }\n", 1)[0]
    assert "off(words.room_off, room" in members
    assert "this._lightsOff(lit, room)" in members


def test_a_second_tap_does_not_send_the_lights_off_again() -> None:
    """The gateway sends one command after the other, so the first takes a while."""
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    together = _method("async _lightsOff(ids, room = null)")
    guard = "if (!entities.length || this._bulkBusy) return;"
    assert together.index(guard) < together.index("callService(")
    # After an error as well: the buttons come back.
    assert together.index("} catch") < together.index("this._bulkBusy = false;")
    assert "disabled: this._bulkBusy" in script


def test_a_device_that_only_has_a_button_offers_no_window() -> None:
    """The window of a button presses it, and that can be the one of a gate."""
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    main = script.split("    _mainState(id) {", 1)[1].split("\n    }", 1)[0]
    order = re.search(r"const order = \[(.*?)\];", main)
    assert order is not None
    reporting = {"camera", "weather", "sensor", "binary_sensor", "event"}
    assert set(re.findall(r'"(\w+)"', order.group(1))) == reporting
    assert "rank(state) >= 0" in main


def test_a_device_home_assistant_does_not_know_yet_stops_nothing() -> None:
    """While Home Assistant starts, the key of a placed device can be missing."""
    source = Path(PANEL_FILE).read_text(encoding="utf-8")
    method = source.split("    _entitiesOf(key) {", 1)[1].split("\n    }\n", 1)[0]
    assert "key?.includes(" in method
    assert "key.includes(" not in method


def test_the_security_group_says_that_there_is_no_alarm() -> None:
    """A word like "quiet" left open what it is about."""
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    assert 'quiet: "no alarm"' in script
    assert 'quiet: "kein Alarm"' in script
    assert "ruhig" not in script


def test_a_disabled_device_does_not_look_switched_off() -> None:
    """It has a look of its own, cannot be switched and is counted by itself."""
    script = PANEL_FILE.read_text(encoding="utf-8")
    assert "if (this._isDisabled(id)) return this._disabledLive();" in script
    assert "members.filter(([, now]) => !now?.disabled)" in script
    assert "!siren && !now?.disabled && !this._switchable(id).length" in script
    assert "words.disabled, el(" in script
    assert 'disabled: "Deaktiviert"' in script


def test_an_open_room_can_be_seen_whole_or_swiped() -> None:
    """On a phone the right half of an open room was cut off and out of reach."""
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    assert ".frame.rolls { overflow: auto hidden; }" in script
    alone = script.split("    _alone(frame) {", 1)[1].split("\n    }", 1)[0]
    assert 'frame.classList.add("rolls")' in alone
    assert 'classList.toggle("elsewhere"' in alone
    # The name of the room stands above it and never covers the names of its devices.
    assert ".sheet.open .label { display: none; }" in script
    # Only the devices of the room itself may make it wider than the screen.
    spread = script.split("    _spread(floor, ", 1)[1].split("\n    }", 1)[0]
    assert "this._isHere(floor, id) && this._isSeen(id)" in spread


def test_the_way_back_leads_from_room_to_floor_to_house() -> None:
    """One step at a time, and the house only where there is more than one plan."""
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    crumb = script.split("    _crumb() {", 1)[1].split("\n    }\n", 1)[0]
    assert 'back("whole", floor.name, () => this._openRoom(null))' in crumb
    # The house is a tab beside the floors, so a floor needs no second way there.
    assert "_showHouse" not in crumb
    head = script.split("    _headParts(floors) {", 1)[1].split("\n    }\n", 1)[0]
    assert "this._hasHouse && this._button(" in head
    several = script.split("    get _hasHouse() {", 1)[1].split("\n    }", 1)[0]
    assert ".length > 1" in several
    # A device that is chosen from a list is shown on its floor, not in the house.
    assert script.count("this._house = false; this._open = this._sure = null;") == 1


@pytest.mark.parametrize(
    ("profile", "expected"),
    [
        ({"language": "de"}, ["18:03", "Di., 29. Dezember"]),
        ({"language": "de", "time_format": "24"}, ["18:03", "Di., 29. Dezember"]),
        ({"language": "en"}, ["6:03 PM", "Tue, December 29"]),
        ({"language": "en", "time_format": "24"}, ["18:03", "Tue, December 29"]),
        ({"language": "en-GB"}, ["18:03", "Tue 29 December"]),
        ({"language": "en", "date_format": "DMY"}, ["6:03 pm", "Tue 29 December"]),
        # The page speaks English then, the clock stays the usual one.
        ({"language": "fr"}, ["18:03", "Tue, December 29"]),
    ],
)
def test_time_and_date_follow_the_profile(
    profile: dict[str, str], expected: list[str]
) -> None:
    """German and English write a date differently, and so do two kinds of English."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("needs node")
    hass = {
        "locale": {**profile, "time_zone": "server"},
        "config": {"time_zone": "Europe/Berlin"},
    }
    script = f"""
        globalThis.HTMLElement = class {{}};
        globalThis.customElements = {{ get: () => true }};
        const page = await import({json.dumps(Path(PANEL_FILE).as_uri())});
        const at = new Date(Date.UTC(2026, 11, 29, 17, 3));
        console.log(JSON.stringify(page.clockTexts({json.dumps(hass)}, at)));
    """
    done = subprocess.run(  # noqa: S603
        [node, "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    # Some versions of node put a narrow space before PM.
    assert [text.replace("\u202f", " ") for text in json.loads(done.stdout)] == (
        expected
    )


def test_a_tap_in_the_whole_house_switches_nothing() -> None:
    """The symbols are too small there to hit the right one."""
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    house = script.split("    _houseDrawing() {", 1)[1].split("\n    }\n", 1)[0]
    tap = house.split('house.addEventListener("click"', 1)[1]
    assert "event.stopPropagation();" in tap
    # Before the devices get the tap.
    assert "}, true);" in tap
    assert "_tapDevice" not in house
    assert "node.tabIndex = -1;" in house


def _method(name: str) -> str:
    """Return the body of a method of the dashboard."""
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    return script.split(f"    {name} {{\n", 1)[1].split("\n    }\n", 1)[0]


def test_a_pull_never_moves_what_the_page_asks_about_first() -> None:
    """A garage door, a gate or a device with two outputs has no slider."""
    pullable = _method("_pullable(id)")
    assert "!GUARDED.includes(attributes.device_class)" in pullable
    assert "found.length === 1 ? found[0] : null" in pullable
    assert "if (this._offering || this._house) return null;" in pullable
    # A slip of the finger does not heat to the end of the range.
    assert "temperature + PULL_DEGREES" in pullable
    assert "temperature - PULL_DEGREES" in pullable
    assert 'domain === "climate" && state.state !== "off"' in pullable


def test_a_pull_sends_one_command_when_the_finger_lets_go() -> None:
    """The gateway sends one command after the other."""
    pull = _method("_startPull(mark, id, { pointerId, clientY })")
    assert "callService" not in pull
    assert "_act(" not in pull
    # A scroll that the browser took over, Escape and the old value send nothing.
    assert 'event.type === "pointerup" && now !== aim.value ? now : null' in pull
    end = _method("_endPull(value, pressed = false)")
    assert end.index("if (value === null") < end.index("this._act(state")
    # The click that follows must not press what lies under the slider.
    assert "this._swallow(pressed);" in end
    assert 'window.addEventListener("click", swallow, true)' in _method(
        "_swallow(pressed)"
    )


def test_impulses_are_only_for_fingers() -> None:
    """The frontend of Home Assistant hands the event on to its app."""
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    assert 'this._finger = event.pointerType === "touch";' in script
    buzz = _method("_buzz(kind)")
    assert "if (this._finger) window.dispatchEvent(" in buzz
    assert 'new CustomEvent("haptic", { detail: kind })' in buzz
    assert "navigator.vibrate" not in script
    act = _method("async _act(state, action, data = {}, chosen = this._selected)")
    assert act.index("!known ||") < act.index('this._buzz("light")')
    # An answer of the gateway does not prove that the device moved.
    assert '_buzz("success")' not in script


def test_a_pull_never_stays_without_a_finger() -> None:
    """A plan drawn anew loses the end of a touch; the next touch ends the pull."""
    pull = _method("_startPull(mark, id, { pointerId, clientY })")
    assert "this._pulling || !mark.isConnected ? null" in pull
    assert '[window, "pointerdown", other]' in pull
    # Escape and another touch send nothing, and the late release is no tap.
    assert pull.count("this._endPull(null, true)") == 2
    late = 'if (pressed) for (const type of ["pointerup", "pointercancel"])'
    assert late in _method("_swallow(pressed)")


def test_the_line_of_a_rocker_on_a_blind_says_so() -> None:
    """The rocker controls the lamp, not the blind it sits on."""
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    assert 'const ACTUATORS = ["cover", "light", "switch"];' in script
    tell = _method("_tellLines()")
    assert "ACTUATORS.includes(one.kind)" in tell
    assert "id === null) return;" in tell
    # It covers no device and no name.
    assert "if (!free) { node.remove(); continue; }" in tell
    for text in ('rocker_here: "Taster"', 'rocker_here: "Switch"'):
        assert text in script


def test_a_pull_is_not_taken_for_a_swipe() -> None:
    """Safari ignores a listener added while the finger is down, and would scroll."""
    mark = _method("_mark(sheet, id, at, glow, ratio)")
    still = 'for (const type of ["touchmove", "touchend"]) mark.addEventListener(type, '
    assert still in mark
    assert "{ passive: false });" in mark.split(still, 1)[1].split("\n", 1)[0]


def test_a_finger_feels_every_percent() -> None:
    """Lamps and blinds go by one percent, a heating by its own step."""
    pullable = _method("_pullable(id)")
    assert pullable.count("least: 0, most: 100, step: 1, show") == 2
    pull = _method("_startPull(mark, id, { pointerId, clientY })")
    assert "else this._notch();" in pull
    # A fast finger does not leave a queue of impulses behind.
    tick = _method("_notch()")
    assert tick.index("< TICK_MS) return;") < tick.index('this._buzz("selection")')


def test_a_heating_near_the_edge_goes_less_far_not_faster() -> None:
    """A few millimetres of a finger must not make six degrees."""
    pull = _method("_startPull(mark, id, { pointerId, clientY })")
    shorter = pull.split('if (aim.look === "heat") {')[1].split("\n      }\n")[0]
    assert "space - PULL_EDGE) / DEGREE / aim.step) * aim.step" in shorter
    assert "aim.most = Math.min(aim.most, " in shorter
    assert "aim.least = Math.max(aim.least, " in shorter
    # The slider is drawn, and nothing is offered, by what is left.
    assert pull.index(shorter) < pull.index("aim.most <= aim.least) return;")
    assert pull.index(shorter) < pull.index("const range = aim.most - aim.least;")


def test_no_field_of_the_page_hides_a_method_of_the_plan() -> None:
    """A field with the name of an inherited method breaks what calls the method."""
    house = Path(PANEL_FILE).read_text(encoding="utf-8")
    plan = plan_text()

    def methods(script: str) -> set[str]:
        found = r"^ {2,4}(?:static |async |get |set )*(_\w+)\([^\n]*\) \{"
        return set(re.findall(found, script, re.M))

    def fields(script: str) -> set[str]:
        return set(re.findall(r"this\.(_\w+) (?:=|\|\|=|\?\?=) ", script))

    assert "_told" in methods(plan)
    assert not (fields(house) | fields(plan)) & (methods(house) | methods(plan))


def test_the_check_never_takes_silence_for_shut() -> None:
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    unsure = script.split("    _isUnsure(id, now) {")[1].split("\n    }\n")[0]
    assert 'now.tone === "away" || now.disabled) return true' in unsure
    assert '"unknown", "unavailable"' in unsure
    card = script.split("    _checkCard() {")[1].split("\n    }\n")[0]
    # Without a connection nothing is judged, and lamps go off by a tap only.
    assert card.index("away ?") < card.index("words.check_good")
    assert card.count("_lightsOff(") == card.count("() => this._lightsOff(") == 1


def test_lamps_of_the_same_name_tell_their_room() -> None:
    script = """
const house = {
  names: { a: "Light", b: "Light", c: "Table", d: "Light" },
  areas: { a: "Kitchen", b: "Hall", c: "Hall" },
  _nameOf(id) { return this.names[id]; },
  _device(id) { return { area: this.areas[id] }; },
  _nameAmong(id, ids) { BODY },
};
const ids = ["a", "b", "c", "d"];
console.log(JSON.stringify([
  ...ids.map((id) => house._nameAmong(id, ids)),
  house._nameAmong("a", ["a", "c"]),
]));
""".replace("BODY", _method("_nameAmong(id, ids)"))
    if (node := shutil.which("node")) is None:
        pytest.skip("Node.js is not installed")
    told = subprocess.run([node, "-e", script], capture_output=True, check=True)  # noqa: S603
    want = ["Light · Kitchen", "Light · Hall", "Table", "Light", "Light"]
    assert json.loads(told.stdout) == want
    card = Path(PANEL_FILE).read_text(encoding="utf-8")
    assert "this._nameAmong(id, parts.lit));" in card.split("    _checkCard() {")[1]


def test_two_lamps_at_one_device_are_told_apart_in_the_list_of_events() -> None:
    """One of them went off while the other stayed on."""
    script = """
const HISTORY = "h", PAST_MS = 1, AGAIN_MS = 3600000, WINGS = [], HAZARDS = [];
const states = {
  "light.a": { entity_id: "light.a", attributes: { friendly_name: "Light Kitchen" } },
  "light.b": { entity_id: "light.b", attributes: { friendly_name: "Light Hall" } },
  "light.c": { entity_id: "light.c", attributes: { friendly_name: "Table" } },
};
const places = { two: ["light.a", "light.b"], one: ["light.c"] };
class Page { async _send() { return {
  "light.a": [{ s: "off", lu: 0 }, { s: "on", lu: 1000 }],
  "light.b": [{ s: "on", lu: 0 }, { s: "off", lu: 2000 }, { s: "on", lu: 2100 },
    { s: "off", lu: 2200 }],
  "light.c": [{ s: "off", lu: 0 }, { s: "on", lu: 3000 }],
}; } }
class House extends Page {
  _gateway = { floors: [{ places }] };
  _hass = { states };
  _say = { deeds: { on: "On", off: "Off" } };
  _groupOf() { return "light"; }
  _isDisabled() { return false; }
  _isHandle() { return false; }
  _statesOf(id) { return places[id].map((one) => states[one]); }
  _nameOf(id) { return { two: "Light", one: "Table" }[id]; }
  _device(id) { return { name: this._nameOf(id) }; }
  _deed(entity, state) { DEED }
  async _loadPast() { LOAD }
  _events() { EVENTS }
  _entityName(state, device) { ENTITY }
  _whoName({ id, part }) { WHO }
}
const house = new House();
house._loadPast().then(() => console.log(JSON.stringify(house._events().map(
  ({ who, deed, times }) => [who.map((one) => house._whoName(one)), deed, times]))));
"""
    for mark, name in (
        ("DEED", "_deed(entity, state)"),
        ("LOAD", "async _loadPast()"),
        ("EVENTS", "_events()"),
        ("ENTITY", "_entityName(state, device)"),
        ("WHO", "_whoName({ id, part })"),
    ):
        script = script.replace(f"{{ {mark} }}", f"{{ {_method(name)} }}")
    if (node := shutil.which("node")) is None:
        pytest.skip("Node.js is not installed")
    told = subprocess.run([node, "-e", script], capture_output=True, check=True)  # noqa: S603
    assert json.loads(told.stdout) == [
        [["Table"], "On", 1],
        [["Light · Hall"], "Off", 3],
        [["Light · Kitchen"], "On", 1],
    ]


def _run(script: str, **methods: str) -> Any:
    """Run methods of the dashboard in Node.js and return what they print."""
    for mark, name in methods.items():
        script = script.replace(f"{{ {mark} }}", f"{{ {_method(name)} }}")
    if (node := shutil.which("node")) is None:
        pytest.skip("Node.js is not installed")
    told = subprocess.run([node, "-e", script], capture_output=True, check=True)  # noqa: S603
    return json.loads(told.stdout)


def test_two_lamps_at_one_device_belong_to_their_own_rooms() -> None:
    """The button of a room must not switch off the lamp of the next one."""
    assert _run(
        """
const lamp = (name) => ({ entity_id: name, state: "on" });
const lamps = { two: [lamp("light.a"), lamp("light.b")], one: [lamp("light.c")] };
const sent = [];
const house = {
  _hass: {
    areas: { hall: { name: "Hall" } },
    entities: { "light.b": { area_id: "hall" } },
    async callService(domain, service, data, target) { sent.push(target.entity_id); },
  },
  _groupOf() { return "light"; },
  _device(id) { return { area: id === "two" ? "Kitchen" : "Hall" }; },
  _switchable(id) { return lamps[id]; },
  _refresh() {}, _buzz() {},
  _lit(id) { LIT },
  _roomOf(id, entity) { ROOM },
  _lampsOf(id) { LAMPS },
  async _lightsOff(ids, room = null) { OFF },
};
(async () => {
  for (const room of ["Kitchen", "Hall", null])
    await house._lightsOff(["two", "one"], room);
  const told = ["two", "one"].flatMap((id) => house._lampsOf(id));
  lamps.two[0].state = "off";
  const left = house._lampsOf("two");
  lamps.two[1].state = "off";
  console.log(JSON.stringify([sent, told, left, house._lampsOf("two")]));
})();
""",
        LIT="_lit(id)",
        ROOM="_roomOf(id, entity)",
        LAMPS="_lampsOf(id)",
        OFF="async _lightsOff(ids, room = null)",
    ) == [
        [["light.a"], ["light.b", "light.c"], ["light.a", "light.b", "light.c"]],
        [
            {"id": "two", "part": "light.a", "room": "Kitchen"},
            {"id": "two", "part": "light.b", "room": "Hall"},
            {"id": "one", "part": None, "room": "Hall"},
        ],
        # With one of the two on, it still says which.
        [{"id": "two", "part": "light.b", "room": "Hall"}],
        [{"id": "two", "part": None, "room": "Kitchen"}],
    ]


def test_the_button_on_the_card_of_a_room_leaves_the_next_room_alone() -> None:
    """Without a floor plan each room has a card with a button for its lamps."""
    told = _run(
        """
const GROUPS = { light: [] }, NAMED_WIDTH = 1;
const icon = () => ({ dataset: {} }), el = () => ({ dataset: {} });
const lamp = (name) => ({ entity_id: name, state: "on" });
const lamps = { two: [lamp("light.a"), lamp("light.b")], one: [lamp("light.c")],
  hall: [lamp("light.d")], both: [lamp("light.e"), lamp("light.f")] };
const rooms = { two: "Kitchen", one: "Kitchen", hall: "Hall", both: null };
const sent = [], buttons = [];
const house = {
  _say: { room_lights_off: "Off" }, _floor: { places: lamps }, _roomsOpen: new Map(),
  _content: { clientWidth: 1 },
  _hass: {
    areas: { hall: { name: "Hall" } },
    entities: { "light.b": { area_id: "hall" } },
    async callService(domain, service, data, target) { sent.push(target.entity_id); },
  },
  _hasLine() { return true; }, _groupOf() { return "light"; },
  _nameOf(id) { return id; },
  _device(id) { return { area: rooms[id] }; }, _switchable(id) { return lamps[id]; },
  _liveOf() { return { on: true }; }, _roomText() {}, _homeDevice() { return []; },
  _refresh() {}, _buzz() {},
  _button(style, sign, text, press) { buttons.push(press); return { dataset: {} }; },
  _lit(id) { LIT },
  _roomOf(id, entity) { ROOM },
  _lampsOf(id) { LAMPS },
  async _lightsOff(ids, room = null) { OFF },
  _roomCards() { CARDS },
};
house._roomCards();
(async () => {
  for (const press of buttons) await press();
  console.log(JSON.stringify(sent));
})();
""",
        LIT="_lit(id)",
        ROOM="_roomOf(id, entity)",
        LAMPS="_lampsOf(id)",
        OFF="async _lightsOff(ids, room = null)",
        CARDS="_roomCards()",
    )
    # The hall has one lamp on its card, which needs no button for all of them.
    assert told == [["light.c", "light.a"], ["light.e", "light.f"]]


def test_nameless_wall_switches_are_told_apart() -> None:
    """Two switches for one lamp and one for the other lamp of the same device."""
    told = _run(
        """
const ACTUATORS = [], KIND_ICONS = {};
const icon = () => null, firstOf = (names) => names.join(", ");
const el = (tag, about, ...parts) => (tag === "small" ? { small: parts[0] } : parts);
const state = (name) => ({ attributes: { friendly_name: name } });
const wall = (outputs, name = null) => ({
  from: null, name, kind: "button", to: { two: ["A"] }, outputs: { two: outputs },
});
const house = {
  _say: { rocker: "Rocker {names}", for_output: "for {names}", alone: "alone",
    radio_switch: "Wall switch", by_link: "Linked" },
  _gateway: { floors: [] },
  _hass: { states: {
    "light.a": state("Light Kitchen"), "light.b": state("Light Hall") } },
  _linked: [wall(["light.a"]), wall(["light.a"]), wall(["light.b"], "Door"), wall([])],
  _nameOf() { return "Light"; },
  _device() { return { name: "Light" }; },
  _fill(text, { names }) { return text.replace("{names}", names); },
  _entityName(state, device) { ENTITY },
  _linkCards(id) { CARDS },
};
const rows = house._linkCards("two")[1].slice(1);
console.log(JSON.stringify(rows.map(([, [name, { small }]]) => [name, small])));
""",
        ENTITY="_entityName(state, device)",
        CARDS="_linkCards(id)",
    )
    assert told == [
        ["Wall switch 1", "for Kitchen · Rocker A · alone"],
        ["Wall switch 2", "for Kitchen · Rocker A · alone"],
        ["Door", "for Hall · Rocker A · alone"],
        ["Wall switch 3", "Rocker A · alone"],
    ]


def test_the_page_finds_the_output_of_a_link() -> None:
    """Home Assistant writes its IDs in small letters, the plan in capitals."""
    told = _run(
        """
const STARTED = [];
const house = {
  _idOf(key) { ID },
  _adopt(answer) { ADOPT },
};
house._adopt({ admin: true, automations: false, own: [], locked: [], floors: [],
  symbols: {}, alarms: {}, heating: {}, links: [
    { from: "ab1", to: { cd2: ["A"] }, outputs: { cd2: ["light.a"] } },
    { from: null, to: { cd2: ["B"] } }] });
console.log(JSON.stringify(house._linked));
""",
        ID="_idOf(key)",
        ADOPT="_adopt(answer)",
    )
    assert told == [
        {"from": "AB1", "to": {"CD2": ["A"]}, "outputs": {"CD2": ["light.a"]}},
        {"from": None, "to": {"CD2": ["B"]}, "outputs": {}},
    ]


def test_what_happened_only_asks_the_history_of_home_assistant() -> None:
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    assert 'const HISTORY = "history/history_during_period";' in script
    assert script.count("type: HISTORY") == 1
    load = script.split("    async _loadPast() {")[1].split("\n    }\n")[0]
    assert "entity_ids: [...owner.keys()]" in load
    # Motion and cameras tell who is where, so they are left out.
    assert '["light", "cover", "wing", "safety"].includes(group)' in load
    assert "motion" not in load
    assert "camera" not in load


def test_a_handle_is_judged_by_its_position() -> None:
    """The window contacts of a handle are diagnostics, which the page leaves out."""
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    assert "if (entity.entity_category || entity.hidden) continue;" in script
    for name in ("_isUnsure(id, now)", "_deed(entity, state)", "async _loadPast()"):
        body = script.split(f"    {name} {{")[1].split("\n    }\n")[0]
        assert "this._isHandle(" in body
    handle = script.split("    _isHandle(entity) {")[1].split("\n    }\n")[0]
    assert 'translation_key === "handle_state"' in handle


def test_an_open_room_shows_only_what_belongs_to_it() -> None:
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    # The switch for the names counts in an open room as well.
    hidden = ".sheet.nameless .mark:not([aria-pressed=true]):not(.linked) .tag {"
    assert hidden in script
    # No line may end at a device that is hidden because another room is open.
    lines = script.split("    _drawLines() {")[1].split("\n    }\n")[0]
    assert "this._isSeen(id) && this._isHere(floor, id)" in lines
    # The plan has a class of this name for its devices.
    assert not re.search(r"[}\n] *\.name(?::[\w-]+)? ?[,{]", script)


def test_a_detector_without_an_alarm_still_tells_its_state() -> None:
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    card = script.split("    _controlCard(id) {")[1].split("\n    }\n")[0]
    assert 'now ? el("p", {}, now.text) : this._calmText(id)' in card
    calm = script.split("    _calmText(id) {")[1].split("\n    }\n")[0]
    assert "HAZARDS.includes(" in calm


def test_a_room_fills_itself_only_when_it_opens() -> None:
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    opening = script.split("    _openRoom(key) {")[1].split("\n    }\n")[0]
    assert "super._openRoom(key);" in opening
    assert opening.index("isCalm()") < opening.index(".animate(")


def test_what_is_quiet_has_no_colour_in_the_list_of_events() -> None:
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    card = script.split("    _pastCard() {")[1].split("\n    }\n")[0]
    assert "[off, closed, locked, calm].includes(deed)" in card
    assert 'deed === alarm ? "raised"' in card
    # The parts of the check and their names belong together, in both languages.
    parts = script.split("const PARTS = {")[1].split("\n};")[0]
    names = re.findall(r"check_parts: \{([^}]*)\}", script)
    assert len(names) == 2
    for one in names:
        assert re.findall(r"(\w+): \"", one) == re.findall(r"(\w+): \[", parts)


def test_the_list_of_events_stays_short() -> None:
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    events = script.split("    _events() {")[1].split("\n    }\n")[0]
    # Only lamps and blinds are folded. A door that was open is never left out.
    assert '["light", "cover"].includes(one.group)' in events
    card = script.split("    _pastCard() {")[1].split("\n    }\n")[0]
    assert "all.slice(0, FIRST_EVENTS)" in card
    assert '"aria-expanded"' in card
    look = script.split("    _look(what) {")[1].split("\n    }\n")[0]
    assert "this._older = false;" in look


def test_a_device_chosen_in_a_list_calls_from_the_plan() -> None:
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    go = script.split("    _goTo(id) {")[1].split("\n    }\n")[0]
    assert go.index('this._seek(id, this._looking === "search");') < go.index(
        "this._render();"
    )
    # It ends by itself, also when the page is left, and an alarm stays in sight.
    assert "}, felt ? FELT_MS : SOUGHT_MS)" in script
    leave = script.split("    disconnectedCallback() {")[1].split("\n    }\n")[0]
    assert "this._seek(null);" in leave
    assert ".seeking .mark:not(.sought):not(.alarm)" in script
    assert ":host([calm]) .sonar { display: none; }" in script


def test_a_finger_that_feels_for_a_device_sets_nothing() -> None:
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    feel = script.split("    _startFeel({ pointerId, clientX, clientY }) {")[1].split(
        "\n    }\n"
    )[0]
    assert "_act(" not in feel
    # The finger may start on a lamp that is dimmed by holding, and end on another.
    mark = script.split("    _mark(sheet, id, at, glow, ratio) {")[1].split(
        "\n    }\n"
    )[0]
    assert mark.index("if (this._sought) return;") < mark.index("this._startPull(")
    assert "this._swallow(pressed);" in feel
    # It ends with the page, and the plan under the finger stays until then.
    leave = script.split("    disconnectedCallback() {")[1].split("\n    }\n")[0]
    assert "this._feeling?.end();" in leave
    assert "if (this._pulling || this._feeling) return;" in script


def test_the_field_of_the_search_stays_while_somebody_types() -> None:
    """News from the devices would close the keyboard of a phone."""
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    refresh = script.split("    _refresh(now = false) {")[1].split("\n    }\n")[0]
    stays = refresh.index("typed.replaceChildren(...this._found());")
    # The card of a device above the search is drawn anew all the same.
    assert stays < refresh.index("card.before(...others);")
    assert stays < refresh.index("this._cardsNode.replaceChildren(")
    go = script.split("    _goTo(id) {")[1].split("\n    }\n")[0]
    assert go.index(".blur()") < go.index("this._render();")


async def test_a_file_with_plans_holds_what_belongs_to_the_devices_on_them(
    hass: HomeAssistant, entry: Any, ask: Any, floor: str
) -> None:
    """Seen in the browser: devices of other brands lost their places on the way."""
    target = {"entry_id": entry.entry_id}
    lamp = _foreign(hass, entry)
    hass.states.async_set("light.alone", "on")
    others = {lamp: [0.5, 0.6], "light.alone": [0.7, 0.8]}
    await ask(f"{COMMAND}/place", floor_id=floor, places=others)
    await ask(f"{PLAN}/set_alarm", device_id=DEVICE, channel=0, on=True, **target)
    # An alarm system on a device that is on no plan is in no file.
    await ask(f"{PLAN}/set_alarm", device_id=OTHER, channel=0, on=True, **target)
    # They are not part of OPUS, so they are only in the file on request.
    file = await ask(f"{PLAN}/export", **target)
    assert "others" not in file["floors"][0] and lamp not in str(file)
    target["others"] = True
    file = await ask(f"{PLAN}/export", **target)
    assert file["left_out"] == 0 and file["gone"] == file["gone_others"] == []
    (saved,) = file["floors"]
    assert saved["others"] == others
    del target["others"]
    everything = {**target, "others": True}
    assert saved["names"][lamp] == "lamp"
    assert saved["alarms"] == [f"{DEVICE}_0"]

    await ask(f"{PLAN}/remove_floor", floor_id=floor, **target)
    await ask(f"{PLAN}/set_alarm", device_id=DEVICE, channel=0, on=False, **target)
    back = await ask(f"{PLAN}/import_floor", floor=saved, replace=False, **target)
    assert back["gone"] == back["gone_others"] == [] and back["floor_id"] != floor
    assert (await ask(f"{PLAN}/export", **everything))["floors"] == [saved]
    assert entry.options["alarm_outputs"] == [f"{DEVICE}_0", f"{OTHER}_0"]

    # What came later stays, what is not known here gets no place.
    hass.states.async_set("light.later", "on")
    place = {"floor_id": back["floor_id"], "places": {"light.later": [0.1, 0.1]}}
    await ask(f"{COMMAND}/place", **place)
    odd = {
        **saved,
        "others": {**others, "light.gone": [0, 0], "x": [0, 0], _id(hass, DEVICE): 7},
        "alarms": [f"{DEVICE}_9", f"{OTHER}_0", "FFFFFF00_0", 7],
        "places": {**saved["places"], "FFFFFF00": [0, 0], "FFFFFF01": [0, 0]},
        "names": {**saved["names"], "light.gone": "Lava lamp", "FFFFFF00": " Old\n"},
    }
    again = await ask(f"{PLAN}/import_floor", floor=odd, replace=True, **target)
    # They are named, OPUS and other brands apart.
    assert again == {
        "floor_id": back["floor_id"],
        "gone": ["Old", "FFFFFF01"],
        "gone_others": ["Lava lamp", "x", _id(hass, DEVICE)],
        "others_stored": True,
    }
    (now,) = (await ask(f"{PLAN}/export", **everything))["floors"]
    assert now["others"] == {**others, "light.later": [0.1, 0.1]}
    assert now["alarms"] == [f"{DEVICE}_0"]
    # Older files know nothing of both.
    old = {key: now[key] for key in now if key not in ("others", "alarms", "names")}
    await ask(f"{PLAN}/import_floor", floor=old, replace=True, **target)
    assert (await ask(f"{PLAN}/export", **everything))["floors"] == [now]

    # The plan is there, even if the dashboard cannot be written.
    with patch.object(HouseStore, "async_place", side_effect=HouseError("too_many")):
        lost = await ask(f"{PLAN}/import_floor", floor=saved, replace=True, **target)
    assert (lost["gone_others"], lost["others_stored"]) == ([], False)
    # Without the dashboard its devices have nowhere to go.
    house = hass.data.pop(DATA_HOUSE)
    lost = await ask(f"{PLAN}/import_floor", floor=saved, replace=True, **target)
    assert (lost["gone_others"], lost["others_stored"]) == ([], False)
    assert "others" not in (await ask(f"{PLAN}/export", **everything))["floors"][0]
    hass.data[DATA_HOUSE] = house

    # Which outputs a device has is only known while the gateway runs.
    await hass.config_entries.async_unload(entry.entry_id)
    bare = {**saved, "places": {}}
    await ask(f"{PLAN}/import_floor", floor=bare, replace=True, **target)
    assert entry.options["alarm_outputs"] == [f"{DEVICE}_0", f"{OTHER}_0"]


async def test_devices_of_other_brands_turn_with_the_picture(
    hass: HomeAssistant, entry: Any, ask: Any, floor: str
) -> None:
    """The rooms turned, but the lamp of another brand stayed in the wrong one."""
    target = {"entry_id": entry.entry_id, "floor_id": floor, "image": None}
    lamp = _foreign(hass, entry)
    house = hass.data[DATA_HOUSE]
    # Nothing of another brand is there yet.
    assert (await ask(f"{PLAN}/set_image", turned=1, **target))["image"] is None
    assert house.places == {}
    await ask(f"{COMMAND}/place", floor_id=floor, places={lamp: [0.2, 0.3]})
    await ask(f"{PLAN}/set_image", turned=1, **target)
    assert house.places == {floor: {lamp: [0.7, 0.2]}}
    await ask(f"{PLAN}/set_image", turned=3, **target)
    assert house.places == {floor: {lamp: [0.2, 0.3]}}
    with patch.object(HouseStore, "_async_save", side_effect=HouseError("save_failed")):
        assert (await ask(f"{PLAN}/set_image", turned=1, **target))["image"] is None
    assert house.places == {floor: {lamp: [0.2, 0.3]}}
    hass.data.pop(DATA_HOUSE)
    assert (await ask(f"{PLAN}/set_image", turned=1, **target))["image"] is None


async def test_loading_plans_while_the_dashboard_is_changed_loses_nothing(
    hass: HomeAssistant,
    entry: Any,
    ask: Any,
    floor: str,
    page: Any,  # noqa: F811
) -> None:
    """Two administrators at once: one loads a file, the other moves a device."""
    target = {"entry_id": entry.entry_id}
    lamp = _foreign(hass, entry)
    for name in ("light.a", "light.b"):
        hass.states.async_set(name, "on")
    house = hass.data[DATA_HOUSE]
    saved = (await ask(f"{PLAN}/export", **target))["floors"][0]
    file = {**saved, "name": "Attic", "others": {lamp: [0.5, 0.6]}, "places": {}}
    first, second = asyncio.Event(), asyncio.Event()
    real = HouseStore._async_save

    async def slow(self: HouseStore) -> None:
        first.set()
        await second.wait()
        await real(self)

    async def move(call: Any, name: str) -> Any:
        place = {"floor_id": floor, "places": {name: [0.1, 0.1]}}
        return await call(type=f"{COMMAND}/place", **place)

    async with page() as other, page() as third:
        with patch.object(HouseStore, "_async_save", slow):
            holds = asyncio.create_task(move(other, "light.a"))
            await first.wait()
            # Asked before the plan of the file exists, done after it is there.
            loads = asyncio.create_task(
                ask(f"{PLAN}/import_floor", floor=file, replace=False, **target)
            )
            waits = asyncio.create_task(move(third, "light.b"))
            await asyncio.sleep(0.1)
            second.set()
            loaded = await loads
            assert (await holds)["success"] and (await waits)["success"]
    assert house.places == {
        floor: {"light.a": [0.1, 0.1], "light.b": [0.1, 0.1]},
        loaded["floor_id"]: {lamp: [0.5, 0.6]},
    }

    # A gateway that is switched off for a while, or a file that cannot be read.
    await hass.config_entries.async_set_disabled_by(
        entry.entry_id, ConfigEntryDisabler.USER
    )
    kept = {key: dict(devices) for key, devices in house.places.items()}
    await house.async_place(floor, {"light.a": [0.2, 0.2]})
    kept[floor]["light.a"] = [0.2, 0.2]
    assert house.places == kept
    with patch(
        "custom_components.opus_greennet.floor_plan.store.async_floors",
        side_effect=FloorPlanError("unreadable"),
    ):
        await house.async_place(floor, {"light.a": None})
    del kept[floor]["light.a"]
    assert house.places == kept


async def test_devices_that_are_gone_are_named_and_can_be_taken_off(
    hass: HomeAssistant, entry: Any, ask: Any, floor: str
) -> None:
    """On the plan and in a file: nothing disappears without being told."""
    hass.set_state(CoreState.running)
    target = {"entry_id": entry.entry_id}
    lamp = _foreign(hass, entry, "Reading lamp")
    hass.states.async_set("light.alone", "on", {"friendly_name": "Alone"})
    places = {lamp: [0.5, 0.6], "light.alone": [0.7, 0.8]}
    await ask(f"{COMMAND}/place", floor_id=floor, places=places)

    async def gone() -> Any:
        return (await ask(f"{PLAN}/get"))["gateways"][0]["gone"]

    assert await gone() == {"opus": {}, "others": {}}
    devices = entry.runtime_data.coordinator.devices
    (key,) = (key for key in devices if key.upper() == DEVICE)
    device = devices.pop(key)
    dr.async_get(hass).async_remove_device(lamp)
    hass.states.async_remove("light.alone")
    name = dr.async_get(hass).async_get(_id(hass, DEVICE))
    assert name is not None
    opus = {DEVICE: name.name}
    others = {lamp: "Reading lamp", "light.alone": "Alone"}
    assert await gone() == {"opus": opus, "others": others}

    # Not while Home Assistant starts, and not for one that is only disabled.
    hass.set_state(CoreState.starting)
    assert await gone() == {"opus": opus, "others": {}}
    hass.set_state(CoreState.running)
    disabled = er.async_get(hass).async_get_or_create(
        "light",
        "other",
        "alone",
        suggested_object_id="alone",
        disabled_by=er.RegistryEntryDisabler.USER,
    )
    assert await gone() == {"opus": opus, "others": {lamp: "Reading lamp"}}
    er.async_get(hass).async_remove(disabled.entity_id)

    # A file does not pass them on, but says so. The plan still has them.
    file = await ask(f"{PLAN}/export", others=True, **target)
    assert file["gone"] == [name.name]
    assert file["gone_others"] == ["Alone", "Reading lamp"]
    (saved,) = file["floors"]
    assert saved["places"] == saved["others"] == saved["names"] == {}
    assert await gone() == {"opus": opus, "others": others}

    # The same device again is where it was, and is not taken away any more.
    devices[key] = device
    everything = [DEVICE, *others, OTHER, "x"]
    hass.states.async_set("light.alone", "on")
    with patch.object(HouseStore, "_async_save", side_effect=HouseError("save_failed")):
        failed = await ask(f"{PLAN}/take_gone", devices=everything, **target)
    assert failed == "save_failed"
    assert await gone() == {"opus": {}, "others": {lamp: "Reading lamp"}}
    await ask(f"{PLAN}/take_gone", devices=everything, **target)
    assert await gone() == {"opus": {}, "others": {}}
    assert hass.data[DATA_HOUSE].places == {floor: {"light.alone": [0.7, 0.8]}}
    del devices[key]
    await ask(f"{PLAN}/take_gone", devices=[OTHER], **target)
    assert await gone() == {"opus": opus, "others": {}}
    await ask(f"{PLAN}/take_gone", devices=[DEVICE], **target)
    assert await gone() == {"opus": {}, "others": {}}

    # Without the gateway nobody knows what is gone, and without the dashboard
    # there are no other brands.
    house = hass.data.pop(DATA_HOUSE)
    assert await gone() == {"opus": {}, "others": {}}
    hass.data[DATA_HOUSE] = house
    await hass.config_entries.async_unload(entry.entry_id)
    hass.states.async_remove("light.alone")
    assert await gone() == {"opus": {}, "others": {}}


async def test_a_renamed_entity_keeps_its_place_and_its_button(
    hass: HomeAssistant, entry: Any, ask: Any, floor: str
) -> None:
    """Another entity ID in Home Assistant does not make a device a lost one."""
    hass.set_state(CoreState.running)
    registry = er.async_get(hass)
    for domain in ("light", "scene"):
        one = registry.async_get_or_create(
            domain, "other", "alone", suggested_object_id="alone"
        )
        hass.states.async_set(one.entity_id, "on", {"friendly_name": "Alone"})
    await ask(f"{COMMAND}/place", floor_id=floor, places={"light.alone": [0.7, 0.8]})
    await ask(f"{COMMAND}/scenes", scenes=["scene.alone"])
    house = hass.data[DATA_HOUSE]

    async def rename(old: str, new: str) -> None:
        registry.async_update_entity(old, new_entity_id=new)
        await hass.async_block_till_done()

    await rename("light.alone", "light.garden")
    await rename("scene.alone", "scene.evening")
    assert house.places == {floor: {"light.garden": [0.7, 0.8]}}
    assert house.names == {"light.garden": "Alone"}
    assert house.scenes == ["scene.evening"]
    again = HouseStore(hass)
    await again.async_load()
    assert (again.places, again.scenes) == (house.places, house.scenes)
    assert house.gone_of([floor]) == []

    # What is not on the page is not written, and a failed write changes nothing.
    with patch.object(
        HouseStore, "_async_save", side_effect=HouseError("save_failed")
    ) as save:
        registry.async_get_or_create("light", "other", "b", suggested_object_id="b")
        await rename("light.b", "light.c")
        save.assert_not_called()
        await rename("light.garden", "light.hall")
        save.assert_called_once()
    assert house.places == {floor: {"light.garden": [0.7, 0.8]}}


async def test_a_backup_holds_the_devices_of_other_brands_apart(
    hass: HomeAssistant,
    entry: Any,
    floor: str,
    admin: User,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """They have a part of their own, so the plans of OPUS know nothing of them."""
    house, client = hass.data[DATA_HOUSE], InternalClient(hass, admin)
    gateway = entry.entry_id
    lamp = _foreign(hass, entry)
    hass.states.async_set("light.later", "on")
    await house.async_place(floor, {lamp: [0.5, 0.6], "light.later": [0, 0]})
    assert lamp not in str(await client.floor_plans(gateway))
    brands = await client.other_brands(gateway)
    assert brands is not None and brands[lamp]["name"] == "lamp"
    assert brands[lamp]["at"] == [0.5, 0.6] and set(brands) == {lamp, "light.later"}
    keys = {lamp, "light.later", "light.gone", "x", _id(hass, DEVICE)}
    assert await client.known_others(keys) == {lamp, "light.later"}

    assert await client.others_elsewhere(gateway, keys) == set()
    # A gateway that was added later has no plans yet: all of them are elsewhere.
    assert await client.others_elsewhere("other", {lamp}) == {lamp}

    # Only the named ones move; None takes one away.
    second = await plan_store.async_save_floor(hass, gateway, None, "Second")
    there: Any = {**brands[lamp], "floor": "SECOND", "unit": "", "at": [0.1, 0.1]}
    assert await client.set_other_brands(gateway, {lamp: there})
    assert house.places == {second: {lamp: [0.1, 0.1]}, floor: {"light.later": [0, 0]}}
    assert await client.set_other_brands(gateway, {"light.later": None})
    assert house.places == {second: {lamp: [0.1, 0.1]}}
    # A plan that is missing is told, the others get their places all the same.
    nowhere: Any = {**there, "floor": "Nowhere"}
    changes = {"light.later": nowhere, lamp: brands[lamp]}
    assert not await client.set_other_brands(gateway, changes)
    assert house.places == {floor: {lamp: [0.5, 0.6]}}
    # One that is gone has no place that could come back.
    dr.async_get(hass).async_remove_device(lamp)
    assert await client.other_brands(gateway) == {}

    with patch.object(HouseStore, "_async_save", side_effect=HouseError("save_failed")):
        assert not await client.set_other_brands(gateway, {lamp: None})
    failing = patch(
        "custom_components.opus_greennet.config_backup.client.async_floors",
        side_effect=plan_store.FloorPlanError("unreadable"),
    )
    with failing:
        assert await client.other_brands(gateway) is None
        assert await client.others_elsewhere(gateway, keys) == set()
    # A dashboard that cannot be read, or is not there, is not taken for an empty one.
    monkeypatch.setattr(house, "_readable", False)
    assert await client.other_brands(gateway) is None
    monkeypatch.delitem(hass.data, DATA_HOUSE)
    assert await client.other_brands(gateway) is None
    assert await client.others_elsewhere(gateway, keys) == set()
    assert not await client.set_other_brands(gateway, {lamp: None})


async def test_a_file_is_one_moment_of_the_plans(
    hass: HomeAssistant,
    entry: Any,
    ask: Any,
    floor: str,
    page: Any,  # noqa: F811
) -> None:
    """A picture that is replaced while the file is made is not missing in it."""
    target = {"entry_id": entry.entry_id}
    image = {"data": base64.b64encode(b"\xff\xd8\xffone").decode()}
    image |= {"width": 400, "height": 300}
    await ask(f"{PLAN}/set_image", floor_id=floor, image=image, **target)
    reading, go_on = asyncio.Event(), asyncio.Event()
    real = plan_store.async_image

    async def slow(*args: Any) -> str | None:
        reading.set()
        await go_on.wait()
        return await real(*args)

    async with page() as other:
        with patch.object(plan_store, "async_image", slow):
            saving = asyncio.create_task(ask(f"{PLAN}/export", **target))
            await reading.wait()
            fields = {"type": f"{PLAN}/set_image", "floor_id": floor, "image": None}
            removing = asyncio.create_task(other(**fields, **target))
            added = {"type": f"{PLAN}/save_floor", "name": "New"}
            await asyncio.sleep(0.05)
            go_on.set()
            (saved,) = (await saving)["floors"]
            assert (await removing)["success"]
        assert (await other(**added, **target))["success"]
    assert saved["picture"] == image
    now = (await ask(f"{PLAN}/export", **target))["floors"]
    assert [one["picture"] for one in now] == [None, None]


async def test_what_an_automation_leaves_out_is_not_shown(
    hass: HomeAssistant,
    admin: User,  # noqa: F811
) -> None:
    """Steps that are switched off do nothing, nor does it reach what it excludes."""
    for name in ("binary_sensor.motion", "light.a", "light.b", "light.c"):
        hass.states.async_set(name, "off")
    trigger_of = {"trigger": "state", "entity_id": "binary_sensor.motion"}

    def turn_on(name: str, **fields: Any) -> dict[str, Any]:
        target = {"entity_id": name}
        return {"action": "light.turn_on", "target": target, **fields}

    yaml = {
        "id": "steps",
        "alias": "Steps",
        "triggers": [trigger_of],
        "actions": [
            turn_on("light.a"),
            turn_on("light.b", enabled=False),
            turn_on("light.c", enabled="{{ false }}"),
        ],
    }
    await condition.async_setup(hass)
    await trigger.async_setup(hass)
    assert await async_setup_component(hass, "automation", {"automation": [yaml]})
    await hass.async_block_till_done()
    (found,) = async_automations(hass, admin)
    # Whether a template is true is only known when it runs.
    assert found["to"] == [["light.a", "light.c"], []]
    assert found["partly"] is True


def test_the_page_opens_after_a_part_of_the_script_was_missing(tmp_path: Path) -> None:
    """The browser keeps a failed script, so another try needs another address."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("needs node")
    plan = tmp_path / "plan.mjs"
    plan.write_text(
        'if (!import.meta.url.includes("&try=")) throw new Error("a part is missing");',
        encoding="utf-8",
    )
    script = f"""
        globalThis.HTMLElement = class {{
          replaceChildren(view) {{ this.shown = view; }}
        }};
        const pages = {{ "opus-house-view": true }};
        globalThis.customElements = {{
          get: (name) => pages[name],
          define: (name, page) => {{ pages[name] = page; }},
        }};
        globalThis.document = {{ createElement: () => ({{}}) }};
        let waits = 0;
        const wait = globalThis.setTimeout;
        globalThis.setTimeout = (again) => (waits += 1) < 5 && wait(again, 0);
        await import({json.dumps(Path(PANEL_FILE).as_uri())});
        const page = new pages["opus-house-panel"]();
        page.panel = {{
          config: {{ plan_module: {json.dumps(plan.as_uri() + "?v=1")} }},
        }};
        await new Promise((done) => wait(done, 300));
        console.log(JSON.stringify([waits, Boolean(page.shown)]));
    """
    done = subprocess.run(  # noqa: S603
        [node, "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    assert json.loads(done.stdout) == [1, True]


def test_without_a_plan_the_rooms_are_a_list() -> None:
    """A phone cannot draw a plan, so the page must be of use without one."""
    adopt = _method("_adopt(answer)")
    assert "this._planless = !floors.length && answer.own.length > 0;" in adopt
    quick = _method("_quick(id)")
    # A garage door and a device with two outputs are only moved in their card,
    # which asks first. Nothing else is switched from the list.
    assert "if (states.length !== 1 || this._isDisabled(id)) return null;" in quick
    guard = quick.index("GUARDED.includes(state.attributes.device_class)) return null;")
    assert guard < quick.index('"open_cover"')
    assert '["light", "switch"].includes(domain)' in quick
    # Only an administrator can draw a plan, and only on a larger screen.
    note = _method("_drawNote()")
    assert 'if (!this._admin) return "";' in note
    assert "!this._small && this._anchor(EDITOR" in note


def test_the_large_display_belongs_to_one_screen() -> None:
    """A tablet on the wall is read from afar, the phone of the same user is not."""
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    assert 'this._big = stored(BIG_KEY) === "on";' in script
    assert 'keep(BIG_KEY, this._big ? "on" : "off")' in script
    # The plan itself is never zoomed: fingers on it are measured in its pixels.
    zoomed = next(line for line in script.splitlines() if "{ zoom: ${BIG}; }" in line)
    assert ".sheet" not in zoomed
    assert ".work" not in zoomed


def test_names_are_shown_from_a_tablet_on_unless_switched_off() -> None:
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    assert "{ on: true, off: false }[stored(NAMES_KEY)] ?? null" in script
    shown = "return this._tagged ?? this._content.clientWidth >= NAMED_WIDTH;"
    assert shown in _method("get _showsNames()")


def test_buttons_of_a_row_never_squeeze_the_name() -> None:
    """On a narrow phone with the large display they move below it."""
    script = Path(PANEL_FILE).read_text(encoding="utf-8")
    row = next(line for line in script.splitlines() if "  .homeline { " in line)
    assert "flex-wrap: wrap;" in row
    assert ".homeline .item { flex: 1 1 110px;" in row


def test_a_refused_switch_in_the_list_is_told_at_its_line() -> None:
    """Another device may be open, so the card of that one cannot tell it."""
    act = _method("async _act(state, action, data = {}, chosen = this._selected)")
    assert "if (this._planless && !this._refused) this._lineRefused = chosen;" in act
    line = _method("_homeDevice(id, now)")
    assert "const refused = this._lineRefused === id && !open;" in line
    assert 'refused ? { role: "alert" } : {}' in line


def test_a_device_without_a_line_opens_beside_the_list() -> None:
    """The search also finds wall switches, which are not on the list of the rooms."""
    assert "!(this._planless && this._hasLine(id))" in _method("_cards()")
    assert "if (!this._hasLine(id)) continue;" in _method("_roomCards()")
