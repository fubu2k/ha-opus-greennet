"""System check: what is rated how, and that a check only reads the device list."""

from __future__ import annotations

import json
import re
import socket
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from time import monotonic
from typing import Any

import aiohttp
import pytest
from homeassistant.auth import auth_manager_from_config
from homeassistant.auth.models import User
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.setup import async_setup_component

from custom_components.opus_greennet import system_check
from custom_components.opus_greennet.const import (
    DOMAIN,
    SETTING_CONSTRAINTS,
)
from custom_components.opus_greennet.enocean_device import EnOceanDevice
from custom_components.opus_greennet.protocol import (
    configuration_functions,
    configuration_keys,
    configuration_read_time,
)
from custom_components.opus_greennet.system_check import (
    COMMAND,
    DATA_SETUP,
    PANEL_FILE,
    async_setup_system_check,
)
from custom_components.opus_greennet.system_check.checks import (
    DeviceCheck,
    Finding,
    Status,
    check_device,
    gateway_addresses,
    gateway_facts,
    gateway_time,
    listed_devices,
)
from tests.fake_gateway import EURID, FakeGateway, device_object
from tests.ha_helpers import setup_bridge

NOW = datetime(2026, 12, 24, 10, tzinfo=UTC)
SWITCH = "D2-01-01"
BLIND = "D2-05-02"
SENSOR = "A5-04-01"
ROCKER = "F6-02-01"
FAULT = ["device_fault"]
NOTICE = ["device_notice"]
GATEWAY_ENTRY = {"deviceId": EURID, "eep": SWITCH}


def _time(**ago: float) -> str:
    return (NOW - timedelta(**ago)).isoformat()


def _raw(eep: str = SWITCH, device_id: str = "0511A001", **fields: Any) -> dict:
    """Return a healthy actuator as the gateway lists it."""
    settings = fields.pop("settings", {"operationMode": "toggle"})
    data = {
        "dbm": -60,
        "lastSeen": _time(hours=1),
        "configuration": {
            "lastUpdateTime": _time(hours=6),
            "parameters": [{"key": k, "value": v} for k, v in settings.items()],
        },
        "linkTables": {"outbound": [GATEWAY_ENTRY]},
        **fields,
    }
    return device_object(
        device_id, eep, **{key: value for key, value in data.items() if value != ...}
    )


def _check(data: dict, *others: dict, **facts: Any) -> DeviceCheck:
    device = EnOceanDevice.from_device_object(data)
    device.settings_read_at = configuration_read_time(data)
    device.reported_settings = configuration_keys(data)
    device.update_from_telegram(
        {"functions": [*configuration_functions(data), *data["states"]]}
    )
    listed = listed_devices({"devices": [data, *others]})
    return check_device(
        device,
        data,
        gateway_facts(
            listed, now=NOW, own_ids=gateway_addresses(EURID, "FF9A0000"), **facts
        ),
    )


def _codes(check: DeviceCheck) -> list[str]:
    return [finding.code for finding in check.findings]


def test_a_healthy_actuator_is_all_right() -> None:
    check = _check(_raw())
    assert (check.status, check.findings, check.unknown) == (Status.OK, (), ())


def test_settings_the_gateway_has_not_read_yet_are_unknown() -> None:
    check = _check(_raw(settings={}, dbm=..., lastSeen=..., linkTables=...))
    assert check.unknown == ("reception", "gateway_link", "links", "times")
    assert not check.findings


@pytest.mark.parametrize(
    ("eep", "dbm", "codes", "status"),
    [
        (SWITCH, -81, [], Status.OK),
        (SWITCH, -82, ["reception_weak"], Status.ATTENTION),
        (SWITCH, -95, ["reception_weak"], Status.ATTENTION),
        (SWITCH, -96, ["reception_unusable"], Status.PROBLEM),
        (SENSOR, -85, [], Status.OK),
        (SENSOR, -86, ["reception_weak"], Status.ATTENTION),
    ],
)
def test_reception(eep: str, dbm: int, codes: list[str], status: Status) -> None:
    check = _check(_raw(eep, dbm=dbm))
    assert (_codes(check), check.status) == (codes, status)


@pytest.mark.parametrize("dbm", [..., 0, "loud"])
def test_reception_the_gateway_does_not_know_is_no_fault(dbm: object) -> None:
    check = _check(_raw(dbm=dbm))
    assert (_codes(check), check.unknown) == ([], ("reception",))


@pytest.mark.parametrize(
    ("seen", "read", "codes"),
    [
        (_time(days=7), _time(days=30), []),
        # The nightly read counts as contact too.
        (_time(days=30), _time(hours=6), []),
        (_time(days=9, hours=1), _time(days=30), ["silent"]),
        (_time(days=9, hours=1), ..., ["silent"]),
        # A gateway clock behind the report.
        (_time(days=-1), ..., []),
    ],
)
def test_silence_of_an_actuator(seen: str, read: object, codes: list[str]) -> None:
    data = _raw(lastSeen=seen, configuration={"lastUpdateTime": read})
    check = _check(data)
    assert _codes(check) == codes
    if codes:
        assert check.findings[0].values == {"days": 9, "since": seen}


@pytest.mark.parametrize("seen", [..., "", "yesterday", "2026-12-01T10:00:00", 5])
def test_an_unknown_last_report_is_no_fault(seen: object) -> None:
    check = _check(_raw(lastSeen=seen, configuration=...))
    assert _codes(check) == []
    assert "contact" in check.unknown


@pytest.mark.parametrize("eep", [SENSOR, ROCKER, "F6-05-02", "A5-20-06", "D5-00-01"])
def test_silence_of_other_devices_is_normal(eep: str) -> None:
    check = _check(
        _raw(eep, lastSeen=_time(days=400), configuration=..., linkTables={})
    )
    assert (check.status, check.findings, check.unknown) == (Status.OK, (), ())


def test_a_device_without_any_data_is_not_called_all_right() -> None:
    check = _check(_raw(ROCKER, dbm=..., linkTables=...))
    assert (check.status, check.findings) == (Status.UNKNOWN, ())


# -- links ---------------------------------------------------------------------


@pytest.mark.parametrize("address", [EURID, EURID.lower(), "FF9A0000", "FF9A007F"])
def test_the_gateway_is_found_under_each_of_its_addresses(address: str) -> None:
    data = _raw(linkTables={"outbound": [{"deviceId": address}]})
    assert _codes(_check(data)) == []


def test_missing_link_to_the_gateway() -> None:
    other = _raw(device_id="0511A002")
    for outbound in ([{"deviceId": "FF9A0080"}], [{"deviceId": other["deviceId"]}]):
        check = _check(_raw(linkTables={"outbound": outbound}), other)
        assert _codes(check) == ["gateway_link_missing"]
        assert check.status is Status.PROBLEM


def test_receivers_that_can_be_the_gateway_are_no_fault() -> None:
    check = _check(_raw(linkTables={"outbound": [{"deviceId": "FFFFFFFF"}]}))
    assert (_codes(check), check.unknown) == ([], ("gateway_link",))
    data = _raw(linkTables={"outbound": [{"deviceId": "FF9A0000"}]})
    facts = gateway_facts(
        listed_devices({"devices": [data]}),
        now=NOW,
        own_ids=gateway_addresses(EURID, None),
    )
    check = check_device(EnOceanDevice.from_device_object(data), data, facts)
    assert "gateway_link" in check.unknown
    assert _codes(check) == []


def test_an_empty_table_counts_only_if_the_same_type_names_the_gateway() -> None:
    data = _raw(linkTables={"inbound": [], "outbound": []}, productId="1")
    for sibling in (
        _raw(device_id="0511A002", productId="2"),
        _raw(BLIND, "0511A002", productId="1"),
    ):
        check = _check(data, sibling)
        assert _codes(check) == []
        assert "gateway_link" in check.unknown
    check = _check(data, _raw(device_id="0511A002", productId="1"))
    assert _codes(check) == ["gateway_link_missing"]


@pytest.mark.parametrize("tables", [..., {}, None, {"outbound": None}, []])
def test_tables_the_gateway_has_not_read_are_no_fault(tables: object) -> None:
    check = _check(_raw(linkTables=tables))
    assert _codes(check) == []
    assert {"gateway_link", "links"} <= set(check.unknown)


def test_linked_devices() -> None:
    inbound = [
        {"deviceId": "0029a7f1"},  # listed, in other letters
        {"deviceId": "FFFFFFFF"},
        {"deviceId": "CCDD0022"},  # another gateway of this Home Assistant
        {"deviceId": EURID},
        {"deviceId": "DEAD0001"},
        {"deviceId": "DEAD0001"},
        {"deviceId": "12345678"},
        {"friendlyId": "without an address"},
    ]
    outbound = [GATEWAY_ENTRY, {"deviceId": "DEAD0002"}, {"deviceId": "87654321"}]
    check = _check(
        _raw(linkTables={"inbound": inbound, "outbound": outbound}),
        device_object("0029A7F1", ROCKER),
        other_gateways=["CCDD0022"],
        deleted_ids=["DEAD0001", "dead0002"],
    )
    assert [(f.code, f.values["id_end"]) for f in check.findings] == [
        ("link_deleted", "0001"),
        ("link_unknown", "5678"),
        ("link_deleted", "0002"),
    ]
    assert check.status is Status.ATTENTION


def test_a_free_place_in_a_link_table_is_no_device() -> None:
    free = {"deviceId": "00000000"}
    check = _check(
        _raw(linkTables={"inbound": [free], "outbound": [GATEWAY_ENTRY, free]})
    )
    assert _codes(check) == []


def test_links_of_a_heating_zone_are_checked_too() -> None:
    check = _check(_raw("D1-4B-04", linkTables={"inbound": [{"deviceId": "12345678"}]}))
    assert _codes(check) == ["link_unknown"]


@pytest.mark.parametrize("base_id", [None, 5, "", "unknown"])
def test_an_unusable_base_id_leaves_the_eurid(base_id: object) -> None:
    assert gateway_addresses(EURID, base_id) == {EURID}


# -- settings ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("eep", "settings", "codes"),
    [
        (
            BLIND,
            {"verticalMovementTime": 60, "maxHoldingTime": 30, "rotationTime": 0},
            ["holding_time_shorter_than_travel_time"],
        ),
        (
            BLIND,
            {"verticalMovementTime": 1, "maxHoldingTime": 30, "rotationTime": 2},
            ["travel_time_shorter_than_rotation_time"],
        ),
        (BLIND, {"verticalMovementTime": 60, "maxHoldingTime": 0}, []),
        (BLIND, {"verticalMovementTime": 60, "maxHoldingTime": 60}, []),
        (
            SWITCH,
            {"operationMode": "timer", "timer": 300, "timerLong": 60},
            ["cleaning_time_shorter_than_run_on_time"],
        ),
        (SWITCH, {"operationMode": "toggle", "timer": 300, "timerLong": 60}, []),
        (SWITCH, {"timer": 300, "timerLong": 60}, []),
        (
            "D2-01-03",
            {"lowerLimit": 80, "upperLimit": 20},
            ["upper_limit_below_lower_limit"],
        ),
    ],
)
def test_contradictory_settings(
    eep: str, settings: dict[str, object], codes: list[str]
) -> None:
    check = _check(_raw(eep, settings=settings))
    assert _codes(check) == codes
    if codes:
        values = check.findings[0].values
        assert values["larger"] < values["smaller"]


@pytest.mark.parametrize("settings", [{}, {"verticalMovementTime": 0}])
def test_a_blind_without_a_travel_time_is_not_rated(settings: dict) -> None:
    check = _check(_raw(BLIND, settings={**settings, "rotationTime": 2}))
    assert (_codes(check), check.unknown) == ([], ("times",))


# -- what a device reports -----------------------------------------------------


@pytest.mark.parametrize(
    ("eep", "state", "codes"),
    [
        ("F6-05-02", {"key": "batteryLow", "value": "low"}, ["battery_low"]),
        ("F6-10-00", {"key": "batteryLevel", "value": "3%"}, ["battery_low"]),
        ("F6-10-00", {"key": "batteryLevel", "value": "11%"}, []),
        ("F6-05-02", {"key": "batteryLow", "value": "ok"}, []),
        # A wind detector: one of its readings.
        ("F6-05-00", {"key": "energyStorage", "value": "low"}, ["battery_low"]),
        # Sent by units without a battery as well.
        ("D1-4B-05", {"key": "actuatorLowBattery", "value": "warning"}, []),
        ("D1-4B-05", {"key": "actuatorDeactivated", "value": "info"}, NOTICE),
        ("D1-4B-05", {"key": "missingTemperature", "value": "error"}, NOTICE),
        ("D1-4B-05", {"key": "actuatorNotResponding", "value": "error"}, FAULT),
        ("D1-4B-06", {"key": "circuitInUse", "value": "error"}, FAULT),
        ("A5-20-06", {"key": "actuatorObstructed", "value": "true"}, FAULT),
        ("A5-20-06", {"key": "radioSignalStrength", "value": "true"}, []),
        ("D2-06-40", {"key": "mechanics", "value": "error"}, FAULT),
        ("D1-4B-05", {"key": "actuatorNotResponding", "value": "reset"}, []),
        ("D1-4B-03", {"key": "communicationError", "value": "error"}, FAULT),
    ],
)
def test_reported_faults(eep: str, state: dict, codes: list[str]) -> None:
    check = _check(_raw(eep, states=[state], linkTables={}))
    assert _codes(check) == codes


def test_the_worst_finding_decides_and_comes_first() -> None:
    check = _check(_raw(dbm=-90, linkTables={"outbound": [{"deviceId": "12345678"}]}))
    assert _codes(check) == ["gateway_link_missing", "reception_weak"]
    assert check.status is Status.PROBLEM


def test_gateway_clock() -> None:
    stamp = "2026-12-24T11:00:00.000+0100"
    assert gateway_time({"header": {"timestamp": stamp}}) == NOW
    assert gateway_time({"header": {}}) is None
    assert gateway_time({}) is None


# -- texts ---------------------------------------------------------------------


def test_the_page_has_both_languages_for_every_code() -> None:
    """A code without a text would break the page."""
    source = (PANEL_FILE.parent.parent / "checks.py").read_text(encoding="utf-8")
    codes = set(re.findall(r'Finding\(\s*"(\w+)"', source))
    assert {"silent", "link_unknown", "not_listed"} <= codes
    codes |= {name for name, _, _ in SETTING_CONSTRAINTS}
    page = PANEL_FILE.read_text(encoding="utf-8")
    english, german = page.split("\n  de: {\n")
    german = german.split("\n};\n")[0]
    for texts in (english, german):
        assert set(re.findall(r"^      (\w+): \[", texts, re.MULTILINE)) == codes
        for name in ("reception", "contact", "gateway_link", "links", "times"):
            assert re.search(rf"\b{name}: \"", texts)
        for status in Status:
            assert re.search(rf"\b{status}: \"", texts)


def test_a_gateway_or_radio_stick_is_no_unknown_wall_switch() -> None:
    """Their addresses are known without knowing a single base ID."""
    links = {"inbound": [{"deviceId": "FF9B0001"}, {"deviceId": "00295678"}]}
    check = _check(_raw(linkTables={**links, "outbound": [GATEWAY_ENTRY]}))
    assert [f.values["id_end"] for f in check.findings] == ["5678"]


@pytest.mark.parametrize("entry", [{"friendlyId": "x"}, {"deviceId": ""}])
def test_receivers_without_an_address_are_not_rated(entry: dict) -> None:
    check = _check(_raw(linkTables={"outbound": [entry]}))
    assert (_codes(check), check.unknown) == ([], ("gateway_link",))


def test_times_are_not_compared_across_clocks_that_disagree() -> None:
    data = _raw(lastSeen=_time(days=30), configuration=...)
    device = EnOceanDevice.from_device_object(data)
    listed = listed_devices({"devices": [data]})
    own = gateway_addresses(EURID, "FF9A0000")
    for trusted, codes in ((True, ["silent"]), (False, [])):
        facts = gateway_facts(listed, now=NOW, own_ids=own, clock_trusted=trusted)
        check = check_device(device, data, facts)
        assert _codes(check) == codes
        assert ("contact" in check.unknown) is not trusted


def test_a_number_too_large_for_the_page_is_left_out() -> None:
    check = _check(_raw(dbm=-(10**30)))
    assert "reception" in check.unknown
    finding = Finding("silent", Status.ATTENTION, {"days": 10**30, "id_end": "12"})
    assert finding.as_dict()["values"] == {"days": None, "id_end": "12"}


def test_without_a_product_id_devices_are_not_of_the_same_type() -> None:
    data = _raw(linkTables={"inbound": [], "outbound": []})
    check = _check(data, _raw(device_id="0511A002"))
    assert (_codes(check), check.unknown) == ([], ("gateway_link",))


def test_a_presence_detector_without_data_is_unknown() -> None:
    raw = device_object("0580A1C2", "A5-07-03")
    assert _check(raw).status is Status.UNKNOWN


@pytest.mark.parametrize(
    ("eep", "state"),
    [
        ("D1-4B-05", {"key": "actuatorNotResponding", "value": "reset"}),
        ("F6-05-02", {"key": "batteryLow", "value": "ok"}),
        ("F6-10-00", {"key": "batteryLevel", "value": "80%"}),
    ],
)
def test_a_report_without_a_fault_is_data(eep: str, state: dict) -> None:
    raw = device_object("0580A1C2", eep, states=[state])
    assert _check(raw).status is Status.OK
    assert _check({**raw, "states": []}).status is Status.UNKNOWN


def test_the_page_has_a_text_for_every_reason() -> None:
    page = PANEL_FILE.read_text(encoding="utf-8")
    for reason in (
        "starting",
        "login",
        "setup_failed",
        "unavailable",
        "empty",
        "failed",
    ):
        assert len(re.findall(rf"^      {reason}: \"", page, re.MULTILINE)) == 2


def test_the_page_never_writes_html() -> None:
    page = PANEL_FILE.read_text(encoding="utf-8")
    for unsafe in ("innerHTML", "outerHTML", "insertAdjacentHTML", "eval("):
        assert unsafe not in page


# -- with a real Home Assistant core and a fake gateway ------------------------

type Call = Callable[..., Awaitable[dict[str, Any]]]


@pytest.fixture
async def admin(hass: HomeAssistant) -> User:
    """Set up the WebSocket API with a frontend and return an administrator."""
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


@pytest.fixture
async def page(hass: HomeAssistant, admin: User) -> AsyncIterator[Any]:
    """Open the page's connection for a user."""
    await hass.http.start()

    @asynccontextmanager
    async def connect(user: User = admin) -> AsyncIterator[Call]:
        refresh = await hass.auth.async_create_refresh_token(
            user, client_id="http://localhost/"
        )
        url = f"http://127.0.0.1:{hass.http.server_port}/api/websocket"
        async with aiohttp.ClientSession() as session, session.ws_connect(url) as ws:
            await ws.receive_json()
            token = hass.auth.async_create_access_token(refresh)
            await ws.send_json({"type": "auth", "access_token": token})
            assert (await ws.receive_json())["type"] == "auth_ok"
            number = 0

            async def call(**fields: Any) -> dict[str, Any]:
                nonlocal number
                number += 1
                await ws.send_json({"id": number, "type": COMMAND, **fields})
                return await ws.receive_json(timeout=10)

            yield call

    yield connect
    await hass.http.stop()


async def test_no_page_without_the_frontend(hass: HomeAssistant) -> None:
    await async_setup_system_check(hass)
    assert DATA_SETUP not in hass.data


async def test_a_check_reads_the_device_list_once_and_nothing_else(
    hass: HomeAssistant, gateway: FakeGateway, page: Any
) -> None:
    now = datetime.now(UTC)
    gateway.system_info = {"baseId": "FF9A0000"}
    healthy = {
        "dbm": -60,
        "lastSeen": now.isoformat(),
        "linkTables": {"inbound": [], "outbound": [GATEWAY_ENTRY]},
    }
    gateway.devices = [
        device_object("0511A001", SWITCH, friendly_id="Lampe", **healthy),
        device_object(
            "0511A002", SWITCH, friendly_id="Dose", location="Bad", **healthy
        ),
        device_object("0511A003", SWITCH, friendly_id="Alt", **healthy),
        # Found by the gateway, not taken over yet.
        device_object("0511A004", SWITCH, operable=False),
    ]
    entry = await setup_bridge(hass, gateway)
    registry = dr.async_get(hass)
    lamp = registry.async_get_device_by_identifier(
        (DOMAIN, f"{EURID}_0511A001"), entry.entry_id
    )
    assert lamp is not None
    area = ar.async_get(hass).async_create("Küche")
    registry.async_update_device(lamp.id, area_id=area.id, name_by_user="Deckenlampe")
    gateway.devices[1] = {
        **gateway.devices[1],
        "dbm": -88,
        "linkTables": {
            "inbound": [{"deviceId": "0511A003"}],
            "outbound": [GATEWAY_ENTRY],
        },
    }
    del gateway.devices[2]
    gateway.request_queries.clear()

    async with page() as call:
        answer = await call()

    assert gateway.request_queries == [("GET", "/devices", "")]
    assert answer["success"], answer
    [result] = answer["result"]["gateways"]
    assert (result["entry_id"], result["title"]) == (entry.entry_id, entry.title)
    assert result["checked_at"]
    found = {device["device_id"]: device for device in result["devices"]}
    assert list(found) == ["0511A003", "0511A002", "0511A001"]
    assert EURID not in str(result)

    gone, socket_, lamp_ = found.values()
    assert (gone["status"], gone["name"]) == ("problem", "Alt")
    assert gone["findings"] == [
        {
            "code": "not_listed",
            "status": "problem",
            "values": {},
            "acceptable": False,
            "accepted": False,
        }
    ]
    assert (socket_["status"], socket_["room"]) == ("attention", "Bad")
    assert [finding["code"] for finding in socket_["findings"]] == [
        "reception_weak",
        "link_deleted",
    ]
    assert lamp_["status"] == "ok"
    assert lamp_["kind"] in {"light", "switch"}
    assert lamp_["name"] == "Deckenlampe"
    assert lamp_["gateway_name"] == "Lampe"
    assert lamp_["room"] == "Küche"
    # A room of the gateway is no area yet; the first steps count on that.
    assert (socket_["has_area"], lamp_["has_area"]) == (False, True)
    assert lamp_["registry_id"] == lamp.id
    assert lamp_["last_contact"] == now.isoformat()
    assert lamp_["unknown"] == ["times"]


@pytest.mark.parametrize("how", ["empty", "error", "offline", "not_loaded"])
async def test_a_gateway_that_cannot_be_asked_rates_no_device(
    hass: HomeAssistant, gateway: FakeGateway, page: Any, how: str
) -> None:
    gateway.devices = [device_object("0511A001", SWITCH)]
    entry = await setup_bridge(hass, gateway)
    if how == "empty":
        gateway.devices = []
    elif how == "error":
        gateway.status["/devices"] = 500
    elif how == "offline":
        entry.runtime_data.coordinator._connection._set_available(False)
    else:
        await hass.config_entries.async_unload(entry.entry_id)
    async with page() as call:
        [result] = (await call())["result"]["gateways"]
    assert result["devices"] is None
    reasons = {"empty": "empty", "not_loaded": "starting"}
    assert result["reason"] == reasons.get(how, "unavailable")


async def test_a_device_deleted_during_the_check_is_not_rated_as_fine(
    hass: HomeAssistant, gateway: FakeGateway, page: Any
) -> None:
    """The answer was asked for before the deletion and still lists the device."""
    gateway.devices = [device_object("0511A001", SWITCH, dbm=-60)]
    coordinator = (await setup_bridge(hass, gateway)).runtime_data.coordinator

    async def delete(method: str, path: str, body: Any) -> None:
        if path == "/devices":
            coordinator._inventory._deleted["0511A001"] = monotonic()

    gateway.on_request = delete
    async with page() as call:
        [result] = (await call())["result"]["gateways"]
    [device] = result["devices"]
    assert [finding["code"] for finding in device["findings"]] == ["not_listed"]


async def test_only_the_gateways_asked_for_are_checked(
    hass: HomeAssistant, gateway: FakeGateway, page: Any
) -> None:
    """The page asks again for a gateway that was still starting, not for all."""
    entry = await setup_bridge(hass, gateway)
    gateway.request_queries.clear()
    async with page() as call:
        answers = [
            (await call(entry_ids=ids))["result"]["gateways"]
            for ids in (["other"], [entry.entry_id])
        ]
    assert [len(answer) for answer in answers] == [0, 1]
    assert gateway.request_queries == [("GET", "/devices", "")]


async def test_an_error_at_one_gateway_is_named(
    hass: HomeAssistant,
    gateway: FakeGateway,
    page: Any,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    await setup_bridge(hass, gateway)

    def fail(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("broken")

    monkeypatch.setattr(f"{system_check.__name__}.listed_devices", fail)
    async with page() as call:
        [result] = (await call())["result"]["gateways"]
    assert (result["devices"], result["reason"]) == (None, "failed")
    assert "System check failed" in caplog.text


async def test_a_device_of_the_gateway_itself_is_checked(
    hass: HomeAssistant, gateway: FakeGateway, page: Any
) -> None:
    """Only the ID of the gateway is left out, not the addresses of its base ID."""
    gateway.system_info = {"baseId": "FF9A0000"}
    gateway.devices = [device_object("FF9A0005", "D1-4B-04", dbm=-60)]
    await setup_bridge(hass, gateway)
    async with page() as call:
        [result] = (await call())["result"]["gateways"]
    assert [device["device_id"] for device in result["devices"]] == ["FF9A0005"]


async def test_a_reload_during_the_check(
    hass: HomeAssistant, gateway: FakeGateway, page: Any
) -> None:
    gateway.devices = [device_object("0511A001", SWITCH)]
    entry = await setup_bridge(hass, gateway)

    async def unload(method: str, path: str, body: Any) -> None:
        if path == "/devices":
            await hass.config_entries.async_unload(entry.entry_id)

    gateway.on_request = unload
    async with page() as call:
        [result] = (await call())["result"]["gateways"]
    assert result["devices"] is None


@pytest.mark.parametrize("listed", [True, False])
async def test_a_device_deleted_in_home_assistant_stays_away(
    hass: HomeAssistant, gateway: FakeGateway, page: Any, listed: bool
) -> None:
    """Neither a check after the deletion nor one during it brings it back."""
    gateway.devices = [
        device_object("0511A001", SWITCH),
        device_object("0511A002", SWITCH),
    ]
    entry = await setup_bridge(hass, gateway)
    coordinator = entry.runtime_data.coordinator
    if not listed:
        gateway.devices.pop()

    async def forget(method: str, path: str, body: Any) -> None:
        if path == "/devices":
            coordinator.async_forget_device("0511A002")

    gateway.on_request = forget
    async with page() as call:
        [result] = (await call())["result"]["gateways"]
        assert [d["device_id"] for d in result["devices"]] == ["0511A001"]
        [result] = (await call())["result"]["gateways"]
        others = [d for d in result["devices"] if d["device_id"] != "0511A001"]
        # Until the next refresh adds it again it is only named.
        assert [(d["name"], d["status"], d["findings"][0]["code"]) for d in others] == (
            [("Device 0511A002", "unknown", "not_added")] if listed else []
        )
    assert list(coordinator.devices) == ["0511A001"]


async def test_a_missing_device_comes_back_with_the_check(
    hass: HomeAssistant, gateway: FakeGateway, page: Any
) -> None:
    """It was not listed when Home Assistant started and was learned in again."""
    gateway.devices = [device_object("0511A001", SWITCH, dbm=-60)]
    coordinator = (await setup_bridge(hass, gateway)).runtime_data.coordinator
    coordinator.async_forget_device("0511A001")
    coordinator.async_flag_missing_device("0511A001", "Lampe")
    listed = gateway.devices
    async with page() as call:
        gateway.devices = [device_object("0511A002", SWITCH, operable=False)]
        [result] = (await call())["result"]["gateways"]
        [device] = result["devices"]
        assert device["findings"][0]["code"] == "not_listed"
        gateway.devices = listed
        [result] = (await call())["result"]["gateways"]
    [device] = result["devices"]
    assert device["status"] == "ok"
    assert not coordinator.deleted_device_ids


async def test_the_reason_a_gateway_gives_no_result(
    hass: HomeAssistant, gateway: FakeGateway, page: Any
) -> None:
    entry = await setup_bridge(hass, gateway)
    async with page() as call:
        entry._async_set_state(hass, ConfigEntryState.SETUP_ERROR, "broken")
        [result] = (await call())["result"]["gateways"]
        assert result["reason"] == "setup_failed"
        entry._async_set_state(hass, ConfigEntryState.LOADED, None)
        entry.runtime_data.coordinator._connection._set_available(False)
        entry.async_start_reauth(hass)
        await hass.async_block_till_done()
        [result] = (await call())["result"]["gateways"]
        assert result["reason"] == "login"


async def test_the_only_device_was_deleted_at_the_gateway(
    hass: HomeAssistant, gateway: FakeGateway, page: Any
) -> None:
    gateway.devices = [device_object("0511A001", SWITCH)]
    coordinator = (await setup_bridge(hass, gateway)).runtime_data.coordinator
    coordinator._inventory._deleted["0511A001"] = monotonic()
    gateway.devices = []
    async with page() as call:
        [result] = (await call())["result"]["gateways"]
    assert result["reason"] is None
    assert result["devices"][0]["findings"][0]["code"] == "not_listed"


async def test_a_name_that_was_cut_off_does_not_stop_the_check(
    hass: HomeAssistant, gateway: FakeGateway, page: Any
) -> None:
    gateway.devices = [device_object("0511A001", SWITCH, friendly_id="Lampe \ud83d")]
    await setup_bridge(hass, gateway)
    async with page() as call:
        [result] = (await call())["result"]["gateways"]
    assert result["devices"][0]["gateway_name"] == "Lampe"


@pytest.mark.parametrize("listed", [True, False])
async def test_a_gateway_taken_over_as_a_device_is_not_shown(
    hass: HomeAssistant, gateway: FakeGateway, page: Any, listed: bool
) -> None:
    gateway.devices = [
        device_object("0511A001", SWITCH, dbm=-60),
        device_object(EURID, SWITCH),
    ]
    await setup_bridge(hass, gateway)
    if not listed:
        gateway.devices.pop()
    async with page() as call:
        [result] = (await call())["result"]["gateways"]
    assert [device["device_id"] for device in result["devices"]] == ["0511A001"]
    assert EURID not in str(result)


async def test_a_gateway_in_the_list_is_not_shown(
    hass: HomeAssistant, gateway: FakeGateway, page: Any
) -> None:
    """Its ID is its first password. An entry with a broken ID does no harm."""
    gateway.devices = [device_object("0511A001", SWITCH, dbm=-60)]
    await setup_bridge(hass, gateway)
    broken = {**device_object("", SWITCH), "deviceId": ["0511A002"]}
    gateway.devices += [device_object(EURID, SWITCH), broken]
    async with page() as call:
        [result] = (await call())["result"]["gateways"]
    assert [device["device_id"] for device in result["devices"]] == ["0511A001"]
    assert EURID not in str(result)


async def test_a_gateway_without_devices(
    hass: HomeAssistant, gateway: FakeGateway, page: Any
) -> None:
    await setup_bridge(hass, gateway)
    async with page() as call:
        [result] = (await call())["result"]["gateways"]
    assert result["devices"] == []


async def test_only_administrators_may_check(
    hass: HomeAssistant, gateway: FakeGateway, page: Any
) -> None:
    await setup_bridge(hass, gateway)
    user = await hass.auth.async_create_user("Guest", group_ids=["system-users"])
    gateway.request_queries.clear()
    async with page(user) as call:
        answer = await call()
    assert answer["error"]["code"] == "unauthorized"
    assert gateway.request_queries == []


def test_the_page_reads_the_heating_circuits_by_their_real_names() -> None:
    page = PANEL_FILE.read_text(encoding="utf-8")
    strings = json.loads(
        (PANEL_FILE.parents[2] / "strings.json").read_text(encoding="utf-8")
    )
    sensors = strings["entity"]["sensor"]
    assert set(sensors["channel_circuit_state"]["state"]) == {"off", "on"}
    assert "cooling" in sensors["heater_mode"]["state"]
    for name in ("channel_circuit_state", "heater_mode", "valve_position"):
        assert name in sensors
        assert f'"{name}"' in page


def test_a_disabled_device_is_struck_through_in_the_list() -> None:
    """A disabled actuator does not look like one that is switched off."""
    script = PANEL_FILE.read_text(encoding="utf-8")
    assert 'return ["disabled", 1, null, texts.disabled, false];' in script
    assert ".tile.disabled::after {" in script
    assert 'tile.classList.remove("lit", "on", "off", "disabled",' in script


async def test_the_name_for_no_room_is_not_shown(
    hass: HomeAssistant, gateway: FakeGateway, page: Any
) -> None:
    gateway.devices = [
        device_object("0511A001", "D2-01-01", location="Raum<unbenannt>")
    ]
    await setup_bridge(hass, gateway)
    async with page() as call:
        answer = await call()
    [result] = answer["result"]["gateways"]
    assert [device["room"] for device in result["devices"]] == [""]
