"""The link plan page: what it shows, to whom, and that it sends nothing."""

from __future__ import annotations

import json
import re
import socket
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path
from string import Formatter
from types import MappingProxyType
from typing import Any

import aiohttp
import pytest
from homeassistant.auth import auth_manager_from_config
from homeassistant.auth.models import User
from homeassistant.components.frontend import (
    async_panel_exists,
)
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigEntryDisabler,
    ConfigEntryState,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.setup import async_setup_component

from custom_components.opus_greennet import link_plan
from custom_components.opus_greennet.bridge_page import DATA_TABS, PANEL_URL_PATH
from custom_components.opus_greennet.const import CONF_EAG_ID, DOMAIN
from custom_components.opus_greennet.link_plan import (
    COMMAND,
    DATA_READY,
    PANEL_FILE,
    async_setup_link_plan,
)
from custom_components.opus_greennet.link_plan.plan import ROLES, async_build_plan
from tests.fake_gateway import EURID, FakeGateway, device_object
from tests.ha_helpers import setup_bridge, wait_until

SWITCH = "FE001001"
ACTUATOR = "019D5001"
TWO_CHANNELS = "019D5002"


def _entry(device_id: str, eep: str = "F6-02-01", **parameters: Any) -> dict[str, Any]:
    return {
        "deviceId": device_id,
        "eep": eep,
        "parameters": [{"key": k, "value": v} for k, v in parameters.items()],
    }


def _actuator(
    *inbound: dict[str, Any],
    outbound: tuple[dict[str, Any], ...] = (),
    device_id: str = ACTUATOR,
    eep: str = "D2-01-01",
    **tables: Any,
) -> dict[str, Any]:
    return device_object(
        device_id,
        eep,
        linkTables={
            "inbound": list(inbound),
            "outbound": [{"deviceId": EURID, "eep": eep}, *outbound],
            **tables,
        },
    )


async def _plan(
    hass: HomeAssistant, gateway: FakeGateway, *devices: dict[str, Any]
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """Set up a gateway with these devices and return nodes by key and links."""
    gateway.devices = list(devices)
    await setup_bridge(hass, gateway)
    (plan,) = async_build_plan(hass)
    assert plan["loaded"]
    assert plan["available"]
    return {device["key"]: device for device in plan["devices"]}, plan["links"]


# ── Links ────────────────────────────────────────────────────────────────────


async def test_rocker_channel_and_roles_are_read_from_the_link(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    devices, links = await _plan(
        hass,
        gateway,
        device_object(SWITCH, "F6-02-01", friendly_id="Switch hall"),
        _actuator(
            _entry(SWITCH, rocker="A0AI", channel=0, centralOff="true"),
            _entry(SWITCH, rocker="all", channel="1", centralOn="True"),
            _entry(SWITCH, rocker="new", channel="left", centralOn="false", mode="7"),
            _entry(SWITCH, unused="0"),
            device_id=TWO_CHANNELS,
            eep="D2-01-11",
        ),
    )
    assert devices[SWITCH]["name"] == "Switch hall"
    assert (devices[SWITCH]["kind"], devices[SWITCH]["actuator"]) == ("button", False)
    assert devices[TWO_CHANNELS]["channels"] == 2
    assert devices[TWO_CHANNELS]["actuator"]
    assert {(link["source"], link["target"]) for link in links} == {
        (SWITCH, TWO_CHANNELS)
    }
    assert {link["direction"] for link in links} == {"listens"}
    details = [
        (link["rocker"], link["channel"], link["roles"], link["other"])
        for link in links
    ]
    # Channels count from 1 like the entities; what has no name stays as it is.
    assert details == [
        ("A", 1, ["centralOff"], []),
        ("all", 2, ["centralOn"], []),
        ("new", "left", [], [["mode", "7"]]),
        (None, None, [], []),
    ]


async def test_the_gateway_itself_is_left_out(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """Its EURID is also its factory password and must not reach the page."""
    devices, links = await _plan(
        hass,
        gateway,
        _actuator(
            _entry(EURID.lower()),
            _entry("00000000"),
            outbound=({"deviceId": "ffffffff", "eep": "D2-01-01"},),
        ),
    )
    assert set(devices) == {ACTUATOR}
    assert links == []
    assert EURID not in json.dumps(async_build_plan(hass))


async def test_a_gateway_taken_over_as_a_device_is_not_shown(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    itself = _actuator(_entry("FE0099AA"), device_id=EURID)
    devices, links = await _plan(hass, gateway, _actuator(_entry(SWITCH)), itself)
    assert {device["id"] for device in devices.values()} == {ACTUATOR, "…1001"}
    assert len(links) == 1
    assert EURID not in json.dumps(async_build_plan(hass))


async def test_unknown_devices_stand_out(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """An unknown address may be a gateway's, so only its end is shown."""
    devices, links = await _plan(
        hass,
        gateway,
        _actuator(
            _entry("FE0099AA"),
            _entry("fe0099aa", rocker="B0BI"),
            _entry("05AABBCC", "A5-38-08"),
            _entry("05AABBDD", "D2-01-01"),
            _entry("0190BB01", "D5-00-01"),
            outbound=({"deviceId": "05AABBEE", "eep": "F6-02-01"},),
        ),
    )
    unknown = [d for key, d in devices.items() if key != ACTUATOR]
    assert [(d["id"], d["kind"], d["name"], d["state"]) for d in unknown] == [
        ("…99AA", "button", None, "unknown"),
        ("…BBCC", "sensor", None, "unknown"),
        ("…BBDD", "unknown", None, "unknown"),
        ("…BB01", "sensor", None, "unknown"),
        # Reports may go to a second gateway or a service tool.
        ("…BBEE", "unknown", None, "receiver"),
    ]
    assert len(links) == 6
    assert links[0]["source"] == links[1]["source"]
    text = json.dumps(async_build_plan(hass))
    for hidden in ("FE0099AA", "05AABBCC", "05AABBDD", "0190BB01", "05AABBEE"):
        assert hidden not in text.upper()


async def test_the_sender_addresses_of_a_gateway_are_no_devices(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """A gateway also sends with 128 addresses from its base ID on."""
    gateway.system_info = {"baseId": "FF9B0000"}
    devices, links = await _plan(
        hass, gateway, _actuator(_entry("FF9B0001"), _entry("ff9b007f"))
    )
    assert set(devices) == {ACTUATOR}
    assert links == []


async def test_an_address_of_a_gateway_or_radio_stick_is_no_lost_switch(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """Like in the system check; the base ID of this gateway is not known here."""
    devices, links = await _plan(
        hass, gateway, _actuator(_entry("FF9B0001", rocker="A0AI"))
    )
    (other,) = [device for key, device in devices.items() if key != ACTUATOR]
    assert (other["id"], other["kind"], other["state"]) == ("…0001", "unknown", "base")
    assert [link["direction"] for link in links] == ["listens"]


async def test_a_device_waiting_to_be_added_is_not_unknown(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    devices, links = await _plan(
        hass,
        gateway,
        _actuator(_entry(SWITCH)),
        device_object(SWITCH, "F6-02-01", friendly_id="New", operable=False),
    )
    (new,) = (d for key, d in devices.items() if key != ACTUATOR)
    assert (new["state"], new["name"], new["kind"]) == ("waiting", "New", "button")
    assert len(links) == 1


async def test_a_reported_link_is_listed_once(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """The table of the receiving device already lists it, with its details."""
    _, links = await _plan(
        hass,
        gateway,
        _actuator(
            outbound=(
                {"deviceId": TWO_CHANNELS, "eep": "D2-01-01"},
                {"deviceId": "019D5003", "eep": "D2-01-01"},
            )
        ),
        _actuator(_entry(ACTUATOR, "D2-01-01"), device_id=TWO_CHANNELS, eep="D2-01-11"),
        _actuator(device_id="019D5003"),
    )
    assert [(link["source"], link["target"], link["direction"]) for link in links] == [
        (ACTUATOR, TWO_CHANNELS, "listens"),
        (ACTUATOR, "019D5003", "reports"),
    ]


async def test_a_disabled_gateway_is_neither_shown_nor_unknown(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """Shared actuators still name it, and its address stays a secret."""
    other = ConfigEntry(
        version=1,
        minor_version=2,
        domain=DOMAIN,
        title="Other gateway",
        data={CONF_EAG_ID: "05AABBCC"},
        source="user",
        unique_id="05AABBCC",
        options={},
        discovery_keys=MappingProxyType({}),
        subentries_data=None,
        disabled_by=ConfigEntryDisabler.USER,
    )
    await hass.config_entries.async_add(other)
    devices, links = await _plan(
        hass,
        gateway,
        _actuator(outbound=({"deviceId": "05AABBCC", "eep": "D2-01-01"},)),
    )
    assert set(devices) == {ACTUATOR}
    assert links == []


# ── Devices ──────────────────────────────────────────────────────────────────


async def test_name_and_room_come_from_home_assistant(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    await _plan(hass, gateway, _actuator())
    registry = dr.async_get(hass)
    (entry,) = hass.config_entries.async_entries(DOMAIN)
    (device,) = (
        item
        for item in dr.async_entries_for_config_entry(registry, entry.entry_id)
        if (DOMAIN, f"{EURID}_{ACTUATOR}") in item.identifiers
    )
    area = ar.async_get(hass).async_create("Hall")
    registry.async_update_device(device.id, area_id=area.id, name_by_user="Lamp")
    ((node,),) = (plan["devices"] for plan in async_build_plan(hass))
    assert (node["name"], node["area"]) == ("Lamp", "Hall")


async def test_room_of_the_gateway_counts_until_there_is_an_area(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """The device list shows this room, so the plan must not say there is none."""
    devices, _ = await _plan(
        hass,
        gateway,
        {**_actuator(), "location": "Hall"},
        {**_actuator(device_id=TWO_CHANNELS), "location": ""},
    )
    assert devices[ACTUATOR]["area"] == "Hall"
    assert devices[TWO_CHANNELS]["area"] is None


async def test_the_name_for_no_room_is_no_group(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    devices, _ = await _plan(
        hass, gateway, {**_actuator(), "location": "Raum<unbenannt>"}
    )
    assert devices[ACTUATOR]["area"] is None


async def test_missing_tables_and_their_age_are_told_apart(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    devices, _ = await _plan(
        hass,
        gateway,
        _actuator(lastUpdateTime="2026-12-01T09:49:13.870+01:00"),
        _actuator(device_id=TWO_CHANNELS, lastUpdateTime="yesterday"),
        device_object("019D5003", "D2-05-02", linkTables={}),
        device_object("05110001", "D1-4B-04", linkTables={}),
        device_object("0181AA01", "A5-07-03", linkTables={}),
        device_object("0181AA02", "A5-04-01"),
    )
    assert {
        key: (d["kind"], d["actuator"], d["tables_known"], d["tables_read_at"])
        for key, d in devices.items()
    } == {
        ACTUATOR: ("switch", True, True, "2026-12-01T09:49:13.870000+01:00"),
        TWO_CHANNELS: ("switch", True, True, None),
        "019D5003": ("cover", True, False, None),
        "05110001": ("climate", True, False, None),
        "0181AA01": ("motion", False, False, None),
        "0181AA02": ("sensor", False, False, None),
    }
    # The gateway may keep no table for a heating zone; that is no problem.
    assert {key for key, d in devices.items() if d["tables_expected"]} == {
        ACTUATOR,
        TWO_CHANNELS,
        "019D5003",
    }


async def test_signal_strength_comes_with_its_rating_and_time(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """An actuator has to answer and is weak earlier than one that only sends."""
    heard = "2026-12-01T09:49:13.870+0100"
    devices, _ = await _plan(
        hass,
        gateway,
        *(
            device_object(f"0181AA{index:02}", "A5-04-01", dbm=dbm, lastSeen=heard)
            for index, dbm in enumerate((-74, -75, -85, -86, 0))
        ),
        device_object("0181AA05", "A5-04-01", dbm=-60, lastSeen="earlier"),
        device_object("0181AA06", "A5-04-01"),
        device_object("0181AA07", "D2-01-01", dbm=-81),
        device_object("0181AA08", "D2-05-02", dbm=-82),
        # It only receives, like a sensor it never answers the gateway.
        device_object("0181AA09", "A5-38-08", dbm=-83),
    )
    assert [(d["dbm"], d["signal"]) for d in devices.values()] == [
        (-74, "good"),
        (-75, "close"),
        (-85, "close"),
        (-86, "weak"),
        # Zero is no measurement.
        (None, None),
        (-60, "good"),
        (None, None),
        (-81, "close"),
        (-82, "weak"),
        (-83, "close"),
    ]
    assert devices["0181AA00"]["last_seen"] == "2026-12-01T09:49:13.870000+01:00"
    assert devices["0181AA05"]["last_seen"] is None
    (plan,) = async_build_plan(hass)
    assert plan["signal_limits"] == {"good": -75, "actuator": -82, "other": -85}


async def test_deleted_devices_are_marked(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """Deleted while running or since the last start, the name is still known."""
    await _plan(
        hass,
        gateway,
        device_object(SWITCH, "F6-02-01", friendly_id="Switch hall"),
        _actuator(_entry(SWITCH)),
    )
    (entry,) = hass.config_entries.async_entries(DOMAIN)
    coordinator = entry.runtime_data.coordinator
    coordinator._inventory.mark_deleted({"deviceId": SWITCH})
    (plan,) = async_build_plan(hass)
    assert {d["key"]: d["state"] for d in plan["devices"]} == {
        SWITCH: "deleted",
        ACTUATOR: "known",
    }

    gateway.devices = [_actuator(_entry(SWITCH))]
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    (plan,) = async_build_plan(hass)
    (gone,) = (d for d in plan["devices"] if d["key"] != ACTUATOR)
    assert (gone["name"], gone["id"], gone["state"]) == (
        "Switch hall",
        SWITCH,
        "deleted",
    )


async def test_a_gateway_that_is_not_loaded_or_not_reachable(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    await _plan(hass, gateway, _actuator(_entry(SWITCH)))
    (entry,) = hass.config_entries.async_entries(DOMAIN)
    entry.runtime_data.coordinator._connection._available = False
    (plan,) = async_build_plan(hass)
    assert (plan["loaded"], plan["available"], len(plan["links"])) == (True, False, 1)
    await hass.config_entries.async_unload(entry.entry_id)
    (plan,) = async_build_plan(hass)
    assert plan == {
        "entry_id": entry.entry_id,
        "title": entry.title,
        "loaded": False,
        "available": False,
        "signal_limits": {"good": -75, "actuator": -82, "other": -85},
        "devices": [],
        "links": [],
    }
    assert entry.data[CONF_EAG_ID] not in json.dumps(plan)


# ── Page and command ─────────────────────────────────────────────────────────


@pytest.fixture
async def admin(hass: HomeAssistant) -> User:
    """Start Home Assistant's web server and return an administrator."""
    hass.auth = await auth_manager_from_config(hass, [], [])
    with socket.create_server(("127.0.0.1", 0)) as free:
        port = free.getsockname()[1]
    assert await async_setup_component(
        hass, "http", {"http": {"server_host": "127.0.0.1", "server_port": port}}
    )
    assert await async_setup_component(hass, "websocket_api", {})
    # The backup tab works through the config component.
    assert await async_setup_component(hass, "config", {})
    hass.config.components.add("frontend")
    return await hass.auth.async_create_user("Admin", group_ids=["system-admin"])


@asynccontextmanager
async def _socket(
    hass: HomeAssistant, user: User
) -> AsyncIterator[aiohttp.ClientWebSocketResponse]:
    """Open a real connection as this user."""
    refresh = await hass.auth.async_create_refresh_token(
        user,
        client_id="http://localhost/",
        access_token_expiration=timedelta(minutes=5),
    )
    url = f"http://127.0.0.1:{hass.http.server_port}"
    async with (
        aiohttp.ClientSession() as session,
        session.ws_connect(f"{url}/api/websocket") as ws,
    ):
        await ws.receive_json()
        token = hass.auth.async_create_access_token(refresh)
        await ws.send_json({"type": "auth", "access_token": token})
        assert (await ws.receive_json())["type"] == "auth_ok"
        yield ws


async def _ask(hass: HomeAssistant, user: User) -> dict[str, Any]:
    """Send the command of the page as this user."""
    async with _socket(hass, user) as ws:
        await ws.send_json({"id": 1, "type": COMMAND})
        answer: dict[str, Any] = await ws.receive_json(timeout=10)
        return answer


async def test_no_page_without_the_frontend(hass: HomeAssistant) -> None:
    await async_setup_link_plan(hass)
    assert DATA_READY not in hass.data


async def test_only_administrators_see_the_plan_and_nothing_is_sent(
    hass: HomeAssistant, gateway: FakeGateway, admin: User
) -> None:
    gateway.devices = [_actuator(_entry(SWITCH))]
    await setup_bridge(hass, gateway)
    await hass.http.start()
    await wait_until(lambda: gateway.stream_count == 1)
    # The first user owns the instance and always counts as an administrator.
    user = await hass.auth.async_create_user("User", group_ids=["system-users"])
    gateway.requests.clear()

    answer = await _ask(hass, admin)
    assert answer["success"]
    (plan,) = answer["result"]["gateways"]
    assert len(plan["links"]) == 1

    refused = await _ask(hass, user)
    assert not refused["success"]
    assert refused["error"]["code"] == "unauthorized"
    # Neither the gateway nor any actuator noticed; only the regular health
    # check may run in the meantime.
    assert {path for _, path, _ in gateway.requests} <= {"/system/uptime"}


async def test_a_name_the_gateway_cut_off_does_not_block_the_plan(
    hass: HomeAssistant, gateway: FakeGateway, admin: User
) -> None:
    """Half an emoji cannot be sent to the browser."""
    gateway.devices = [{**_actuator(), "friendlyId": "Lampe \ud83d"}]
    await setup_bridge(hass, gateway)
    await hass.http.start()
    (plan,) = (await _ask(hass, admin))["result"]["gateways"]
    assert [device["name"] for device in plan["devices"]] == ["Lampe"]


async def test_a_second_setup_adds_nothing(
    hass: HomeAssistant, gateway: FakeGateway, admin: User
) -> None:
    await setup_bridge(hass, gateway)
    tabs = list(hass.data[DATA_TABS])
    await async_setup_link_plan(hass)
    assert hass.data[DATA_TABS] == tabs


async def test_a_broken_page_does_not_stop_the_gateways(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setattr(link_plan, "PANEL_FILE", tmp_path / "missing.js")
    entry = await setup_bridge(hass, gateway)
    assert entry.state is ConfigEntryState.LOADED
    assert "could not be set up" in caplog.text
    # The other tabs are there.
    assert [tab.path for tab in hass.data[DATA_TABS]] == [
        "start",
        "devices",
        "without-ha",
        "floor-plan",
        "backup",
        "blind-times",
        "support",
        "repeater-trial",
    ]
    assert async_panel_exists(hass, PANEL_URL_PATH)


# ── Texts ────────────────────────────────────────────────────────────────────


def _fields(text: str) -> set[str]:
    return {name for _, name, _, _ in Formatter().parse(text) if name}


def test_every_text_of_the_page_has_both_languages() -> None:
    page = PANEL_FILE.read_text(encoding="utf-8")
    start = page.index("const GERMAN = {")
    end = page.index("\n};\n", start)
    table: dict[str, str] = json.loads(
        page[start + len("const GERMAN = ") : end].rstrip(",") + "}"
    )
    code = page[:start] + page[end:]
    assert not re.search("[äöüßÄÖÜ„]", code)
    used = set(re.findall(r'\bt\("([^"]+)"', code))
    literals = set(re.findall(r'"([^"\n]*)"', code))
    assert used <= set(table) <= literals
    for english, german in table.items():
        assert _fields(english) == _fields(german), english


def test_the_page_names_every_role_and_never_builds_html() -> None:
    page = PANEL_FILE.read_text(encoding="utf-8")
    for role in ROLES:
        assert f"  {role}: " in page
    for unsafe in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write"):
        assert unsafe not in page


async def test_a_channel_that_is_no_number_ends_no_plan(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """The plans of all gateways and the house page are made in one go."""
    gateway.devices = [
        _actuator(
            _entry(SWITCH, channel="1" * 5000),
            _entry("FE001002", channel="12"),
            _entry("FE001003", channel="1234"),
        )
    ]
    await setup_bridge(hass, gateway)
    [plan] = async_build_plan(hass)
    assert [link["channel"] for link in plan["links"]] == ["1" * 200, 13, "1234"]


@pytest.mark.parametrize(
    ("read_at", "kept"),
    [
        ("9999-12-31T23:59:59+00:00", None),
        ("0001-01-01T00:00:00+01:00", None),
        ("2026-12-23T04:20:00+01:00", "2026-12-23T04:20:00+01:00"),
    ],
)
async def test_a_table_read_in_the_future_does_not_stay(
    hass: HomeAssistant, gateway: FakeGateway, read_at: str, kept: str | None
) -> None:
    """It would look newer than every table that follows."""
    gateway.devices = [_actuator(_entry(SWITCH), lastUpdateTime=read_at)]
    await setup_bridge(hass, gateway)
    [plan] = async_build_plan(hass)
    [actuator] = [each for each in plan["devices"] if each["id"] == ACTUATOR]
    assert actuator["tables_read_at"] == kept

    gateway.devices = [_actuator(lastUpdateTime="2026-12-24T04:20:00+01:00")]
    await gateway.push(gateway.devices_document())
    [plan] = async_build_plan(hass)
    assert plan["links"] == []
