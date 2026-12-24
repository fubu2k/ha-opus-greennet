"""Names for wall switches the gateway does not know: kept here, sent nowhere."""

from __future__ import annotations

import json
from typing import Any

import pytest
from homeassistant.auth.models import User
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from custom_components.opus_greennet.const import DOMAIN
from custom_components.opus_greennet.link_plan import async_setup_link_plan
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
from tests.fake_gateway import EURID, FakeGateway, device_object
from tests.ha_helpers import setup_bridge
from tests.test_link_plan import ACTUATOR, SWITCH, _actuator, _entry, _socket
from tests.test_link_plan import admin as admin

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
    assert await store(hass, EURID).async_load() == {}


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
    assert await store(hass, EURID).async_load()
    await hass.config_entries.async_remove(entry.entry_id)
    assert await store(hass, EURID).async_load() is None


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
    gateway: FakeGateway,
    admin: User,
    entry: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def broken(*_args: Any) -> None:
        raise OSError("disk")

    monkeypatch.setattr("custom_components.opus_greennet.async_load_names", broken)
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert entry.runtime_data.coordinator.available
    answer = await _name(
        hass, admin, entry.entry_id, _node(hass, "99AA")["key"], "Mine"
    )
    assert answer["error"]["code"] == "not_loaded"


async def test_saved_data_of_another_shape_is_ignored(
    hass: HomeAssistant, entry: Any
) -> None:
    await store(hass, EURID).async_save({UNKNOWN: "Mine", RECEIVER: 5, SWITCH: ""})  # type: ignore[dict-item]
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert entry.runtime_data.coordinator.switch_names == {UNKNOWN: "Mine"}
