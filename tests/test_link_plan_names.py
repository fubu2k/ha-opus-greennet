"""Names for wall switches the gateway does not know: kept here, sent nowhere."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest
from homeassistant.auth.models import User
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.util.file import WriteError

from custom_components.opus_greennet.const import DOMAIN
from custom_components.opus_greennet.enocean_device import EnOceanDevice
from custom_components.opus_greennet.link_plan import async_setup_link_plan, names
from custom_components.opus_greennet.link_plan.names import (
    COMMAND_NAME,
    MAX_NAME_LENGTH,
    store,
)
from custom_components.opus_greennet.link_plan.plan import (
    async_build_plan,
    async_describe_sender,
)
from custom_components.opus_greennet.system_check import _async_check_gateway
from custom_components.opus_greennet.system_check.checks import (
    check_device,
    gateway_addresses,
    gateway_facts,
)
from tests.fake_gateway import EURID, FakeGateway, device_object
from tests.ha_helpers import setup_bridge
from tests.test_link_plan import ACTUATOR, SWITCH, _actuator, _entry, _socket
from tests.test_link_plan import admin as admin
from tests.test_system_check import NOW

UNKNOWN = "FE0099AA"
RECEIVER = "FE0077BB"


@pytest.fixture
async def entry(hass: HomeAssistant, gateway: FakeGateway, admin: User) -> Any:
    """Set up an actuator with an unknown switch and an unknown receiver."""
    gateway.devices = [
        _actuator(
            _entry(UNKNOWN.lower(), rocker="B0BI"),
            _entry(SWITCH),
            outbound=({"deviceId": RECEIVER, "eep": "D2-01-01"},),
        ),
        device_object(SWITCH, "F6-02-01"),
    ]
    result = await setup_bridge(hass, gateway)
    await async_setup_link_plan(hass)
    await hass.http.start()
    return result


def _node(hass: HomeAssistant, end: str) -> dict[str, Any]:
    (plan,) = async_build_plan(hass)
    (node,) = (d for d in plan["devices"] if d["id"].upper().endswith(end))
    return node


async def _name(
    hass: HomeAssistant, user: User, entry_id: str, key: str, name: Any
) -> Any:
    async with _socket(hass, user) as ws:
        await ws.send_json(
            {
                "id": 1,
                "type": COMMAND_NAME,
                "entry_id": entry_id,
                "key": key,
                "name": name,
            }
        )
        return await ws.receive_json(timeout=10)


async def _link_findings(hass: HomeAssistant, entry: Any) -> int:
    result = await _async_check_gateway(hass, entry)
    return sum(
        finding["code"] == "link_unknown"
        for device in result["devices"]
        for finding in device["findings"]
    )


async def test_a_name_is_shown_kept_and_removed(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,
    entry: Any,
    caplog: pytest.LogCaptureFixture,
) -> None:
    before = _node(hass, "99AA")
    assert (before["state"], before["name"]) == ("unknown", None)
    assert await _link_findings(hass, entry) == 1
    gateway.requests.clear()

    answer = await _name(hass, admin, entry.entry_id, before["key"], "  Stairs\n top ")
    assert answer["success"]
    named = _node(hass, "99AA")
    assert named == {**before, "state": "named", "name": "Stairs top"}
    # The page still only gets the end of the address, and nothing was sent.
    assert named["id"] == "…99aa"
    assert UNKNOWN not in json.dumps(async_build_plan(hass)).upper()
    assert UNKNOWN not in caplog.text.upper()
    assert {path for _, path, _ in gateway.requests} <= {"/system/uptime"}
    # The search for a wall switch shows the name as well.
    heard = async_describe_sender(hass, entry, UNKNOWN, {})
    assert heard is not None
    assert (heard["name"], heard["id"]) == ("Stairs top", "…99aa")
    assert await _link_findings(hass, entry) == 0

    assert await hass.config_entries.async_reload(entry.entry_id)
    assert _node(hass, "99AA")["name"] == "Stairs top"

    assert (await _name(hass, admin, entry.entry_id, before["key"], " "))["success"]
    assert _node(hass, "99AA") == before
    assert await store(hass, entry.entry_id).async_load() == {}


async def test_a_device_the_gateway_knows_again_has_its_own_name(
    hass: HomeAssistant, admin: User, entry: Any
) -> None:
    key = _node(hass, "99AA")["key"]
    assert (await _name(hass, admin, entry.entry_id, key, "Mine"))["success"]
    dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, f"{EURID}_{UNKNOWN}")},
        name="Registered",
    )
    node = _node(hass, "99AA")
    assert (node["state"], node["name"]) == ("deleted", "Registered")
    assert (await _name(hass, admin, entry.entry_id, key, "Other"))["error"][
        "code"
    ] == "not_found"


async def test_the_names_go_with_the_gateway(
    hass: HomeAssistant, admin: User, entry: Any
) -> None:
    key = _node(hass, "99AA")["key"]
    assert (await _name(hass, admin, entry.entry_id, key, "Mine"))["success"]
    assert await store(hass, entry.entry_id).async_load()
    await hass.config_entries.async_remove(entry.entry_id)
    assert await store(hass, entry.entry_id).async_load() is None


async def test_what_is_refused(hass: HomeAssistant, admin: User, entry: Any) -> None:
    key = _node(hass, "99AA")["key"]

    async def code(user: User, entry_id: str, key: str, name: Any) -> str:
        answer = await _name(hass, user, entry_id, key, name)
        assert not answer["success"]
        return str(answer["error"]["code"])

    user = await hass.auth.async_create_user("User", group_ids=["system-users"])
    assert await code(user, entry.entry_id, key, "x") == "unauthorized"
    assert await code(admin, "nothing", key, "x") == "not_loaded"
    # Known devices, mere receivers and made-up keys cannot be named.
    for other in (ACTUATOR, SWITCH, _node(hass, "77BB")["key"], "unknown-1", UNKNOWN):
        assert await code(admin, entry.entry_id, other, "x") == "not_found"
    for name in ("x" * (MAX_NAME_LENGTH + 1), 5, None):
        assert await code(admin, entry.entry_id, key, name) == "invalid_format"
    assert entry.runtime_data.coordinator.switch_names == {}


async def test_names_that_cannot_be_read_are_not_overwritten(
    hass: HomeAssistant,
    admin: User,
    entry: Any,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    key = _node(hass, "99AA")["key"]
    assert (await _name(hass, admin, entry.entry_id, key, "Mine"))["success"]

    class Broken:
        async def async_load(self) -> None:
            raise PermissionError(f"/config/.storage/{EURID}")

    with monkeypatch.context() as patch:
        patch.setattr(names, "store", lambda *_args: Broken())
        assert await hass.config_entries.async_reload(entry.entry_id)
    assert entry.runtime_data.coordinator.available
    assert "could not be loaded: PermissionError" in caplog.text
    assert EURID not in caplog.text
    answer = await _name(hass, admin, entry.entry_id, key, "Other")
    assert answer["error"]["code"] == "not_loaded"
    assert await store(hass, entry.entry_id).async_load() == {UNKNOWN: "Mine"}


async def test_a_name_that_cannot_be_saved_is_not_shown(
    hass: HomeAssistant,
    admin: User,
    entry: Any,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    key = _node(hass, "99AA")["key"]
    assert (await _name(hass, admin, entry.entry_id, key, "First"))["success"]

    async def full(*_args: Any, **_kwargs: Any) -> None:
        raise WriteError("disk full")

    with monkeypatch.context() as patch:
        # Home Assistant only logs this and goes on.
        patch.setattr(names.Store, "_async_write_data", full)
        answer = await _name(hass, admin, entry.entry_id, key, "Second")
    assert answer["error"]["code"] == "save_failed"
    assert _node(hass, "99AA")["name"] == "First"
    assert "switch_names" in caplog.text
    assert EURID not in caplog.text


async def test_names_given_at_the_same_time_are_all_kept(
    hass: HomeAssistant, gateway: FakeGateway, admin: User, entry: Any
) -> None:
    gateway.devices = [_actuator(_entry(UNKNOWN), _entry("FE0088CC"))]
    assert await hass.config_entries.async_reload(entry.entry_id)
    first, second = _node(hass, "99AA")["key"], _node(hass, "88CC")["key"]
    answers = await asyncio.gather(
        _name(hass, admin, entry.entry_id, first, "One"),
        _name(hass, admin, entry.entry_id, second, "Two"),
    )
    assert all(answer["success"] for answer in answers)
    expected = {UNKNOWN: "One", "FE0088CC": "Two"}
    assert await store(hass, entry.entry_id).async_load() == expected
    assert entry.runtime_data.coordinator.switch_names == expected


async def test_only_wall_switches_have_a_name(
    hass: HomeAssistant, gateway: FakeGateway, admin: User, entry: Any
) -> None:
    gateway.devices = [_actuator(_entry(UNKNOWN, "A5-06-02"))]
    assert await hass.config_entries.async_reload(entry.entry_id)
    node = _node(hass, "99AA")
    assert node["kind"] == "sensor"
    answer = await _name(hass, admin, entry.entry_id, node["key"], "Mine")
    assert answer["error"]["code"] == "not_found"


def test_a_named_switch_that_was_deleted_is_still_reported() -> None:
    data = _actuator(_entry(UNKNOWN))
    device = EnOceanDevice(device_id=ACTUATOR, friendly_id="x")

    def codes(*deleted: str) -> list[str]:
        facts = gateway_facts(
            {ACTUATOR: data},
            now=NOW,
            own_ids=gateway_addresses(EURID, None),
            named_ids=[UNKNOWN],
            deleted_ids=deleted,
        )
        found = check_device(device, data, facts).findings
        return [item.code for item in found if item.code.startswith("link_")]

    assert codes() == []
    assert codes(UNKNOWN.lower()) == ["link_deleted"]


async def test_saved_data_of_another_shape_is_ignored(
    hass: HomeAssistant, entry: Any
) -> None:
    saved: Any = {UNKNOWN: "Mine", RECEIVER: 5, SWITCH: ""}
    await store(hass, entry.entry_id).async_save(saved)
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert entry.runtime_data.coordinator.switch_names == {UNKNOWN: "Mine"}
