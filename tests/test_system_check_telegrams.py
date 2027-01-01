"""The radio log of one device on the system check page."""

from __future__ import annotations

import re
from typing import Any

import pytest
from homeassistant.core import HomeAssistant

from custom_components.opus_greennet.system_check import (
    COMMAND_TELEGRAMS,
    PANEL_FILE,
)
from custom_components.opus_greennet.system_check.telegrams import (
    MOST_ENTRIES,
    telegram_log,
)
from tests.fake_gateway import EURID, FakeGateway, device_object
from tests.ha_helpers import setup_bridge
from tests.test_system_check import admin, page  # noqa: F401

DEVICE = "0581AA01"
PATH = f"/devices/{DEVICE}/telegrams"


def _telegram(
    second: int,
    *functions: dict[str, Any],
    direction: str = "from",
    status: str = "0",
    dbm: int = -79,
    rorg: str = "D2",
) -> dict[str, Any]:
    return {
        "deviceId": DEVICE,
        "timestamp": f"2026-12-24T09:{second // 60:02}:{second % 60:02}.000+0100",
        "direction": direction,
        "functions": list(functions),
        "telegramInfo": {"rorg": rorg, "data": "00", "status": status, "dbm": dbm},
    }


def _document(*telegrams: object) -> dict[str, Any]:
    return {
        "header": {"httpStatus": 200, "timestamp": "2026-12-24T17:04:32.334+0100"},
        "telegrams": list(telegrams),
    }


SWITCH = {"key": "switch", "value": "on"}
LOCAL = {"key": "localControl", "value": "on"}
QUERY = {"key": "query", "value": "status"}


def test_newest_first_with_the_way_of_each() -> None:
    log = telegram_log(
        _document(
            _telegram(1, QUERY, direction="to", dbm=0),
            _telegram(2, LOCAL, SWITCH),
            _telegram(3, LOCAL, SWITCH, status="1", dbm=-65),
            _telegram(4, SWITCH, dbm=-70),
            _telegram(5, SWITCH, status="7", dbm=-71),
        )
    )
    assert log is not None
    assert log["since"] == "2026-12-24T09:00:01+01:00"
    assert log["read_at"] == "2026-12-24T17:04:32.334000+01:00"
    assert [
        (entry["at"][17:19], entry["sent"], entry["level"], entry["dbm"])
        for entry in log["telegrams"]
    ] == [
        ("05", False, None, -71),
        ("04", False, 0, -70),
        ("03", False, 1, -65),
        ("02", False, 0, -79),
        # A sent telegram has neither a way nor a strength.
        ("01", True, None, None),
    ]
    assert log["telegrams"][3]["functions"] == [
        {"key": "switch", "value": "on", "unit": "", "channel": None}
    ]
    assert log["ways"] == [
        {"level": 0, "count": 2, "median": -74, "weakest": -79},
        {"level": 1, "count": 1, "median": -65, "weakest": -65},
        {"level": None, "count": 1, "median": -71, "weakest": -71},
    ]


def test_contents() -> None:
    log = telegram_log(
        _document(
            _telegram(
                1,
                {"key": "channel", "value": "1"},
                {"key": "dimValue", "value": 40},
                {"key": "temperature", "value": 20.5, "unit": "°C", "channel": 0},
                {"key": "motionDetected", "value": True},
                {"key": "switch", "value": None},
                # It could be a code.
                {"key": "accessCode", "value": "1234"},
                {"value": "nameless"},
            ),
            _telegram(2, LOCAL),
        )
    )
    assert log is not None
    local, mixed = log["telegrams"]
    assert [item["key"] for item in local["functions"]] == ["localControl"]
    assert [
        (item["key"], item["value"], item["unit"], item["channel"])
        for item in mixed["functions"]
    ] == [
        ("dimValue", 40, "", 2),
        ("temperature", 20.5, "°C", 1),
        ("motionDetected", "true", "", 2),
        ("switch", None, "", 2),
        ("accessCode", None, "", 2),
    ]


def test_a_blind_command_keeps_its_drive_mode() -> None:
    log = telegram_log(
        _document(
            _telegram(
                1,
                {"key": "position", "value": 0, "unit": "%"},
                {"key": "repositioning", "value": "firstUp"},
                {"key": "lockingMode", "value": "noChange"},
                direction="to",
            )
        )
    )
    assert log is not None
    assert [
        (item["key"], item["value"]) for item in log["telegrams"][0]["functions"]
    ] == [("position", 0), ("repositioning", "firstUp"), ("lockingMode", "noChange")]


def test_the_end_of_a_remote_session_is_no_reception() -> None:
    log = telegram_log(_document(_telegram(1, rorg="C5", status="1", dbm=-71)))
    assert log is not None
    [entry] = log["telegrams"]
    assert entry["session"] in ("succeeded", "failed", "aborted")
    assert (entry["level"], entry["dbm"], log["ways"]) == (None, -71, [])


def test_only_the_newest_are_shown_but_all_count() -> None:
    log = telegram_log(_document(*(_telegram(n, SWITCH) for n in range(600))))
    assert log is not None
    assert (len(log["telegrams"]), log["total"]) == (MOST_ENTRIES, 600)
    assert log["ways"][0]["count"] == 600


@pytest.mark.parametrize("document", [{}, {"telegrams": None}, {"telegrams": {}}])
def test_an_answer_without_a_list(document: dict[str, Any]) -> None:
    assert telegram_log(document) is None


def test_malformed_telegrams_are_left_out() -> None:
    log = telegram_log(
        _document(
            "text",
            {**_telegram(1), "timestamp": "2026-12-24T09:00:00"},
            {**_telegram(1), "direction": "aside"},
            {"timestamp": "2026-12-24T09:00:00+01:00", "direction": "from"},
        )
    )
    assert log is not None
    [entry] = log["telegrams"]
    assert (entry["functions"], entry["dbm"]) == ([], None)


async def test_the_log_is_read_once_for_this_device_only(
    hass: HomeAssistant,
    gateway: FakeGateway,
    page: Any,  # noqa: F811
) -> None:
    gateway.devices = [device_object(DEVICE, "D2-01-01")]
    entry = await setup_bridge(hass, gateway)
    gateway.responses[PATH] = _document(_telegram(1, SWITCH))
    gateway.request_queries.clear()
    command = {"type": COMMAND_TELEGRAMS, "entry_id": entry.entry_id}
    async with page() as call:
        answer = await call(**command, device_id=DEVICE)
        assert answer["success"], answer
        assert answer["result"]["total"] == 1
        assert gateway.request_queries == [("GET", PATH, "")]

        for wrong in (
            {**command, "device_id": "../system/reboot"},
            {**command, "entry_id": "other", "device_id": DEVICE},
        ):
            answer = await call(**wrong)
            assert answer["error"]["code"] == "not_found"
        assert len(gateway.request_queries) == 1

        gateway.responses[PATH] = {"header": {"httpStatus": 200}}
        answer = await call(**command, device_id=DEVICE)
        assert answer["error"]["code"] == "unavailable"
        gateway.status[PATH] = 500
        answer = await call(**command, device_id=DEVICE)
        assert answer["error"]["code"] == "unavailable"
        assert EURID not in str(answer)


async def test_only_administrators_get_the_log(
    hass: HomeAssistant,
    gateway: FakeGateway,
    page: Any,  # noqa: F811
) -> None:
    gateway.devices = [device_object(DEVICE, "D2-01-01")]
    entry = await setup_bridge(hass, gateway)
    user = await hass.auth.async_create_user("Guest", group_ids=["system-users"])
    async with page(user) as call:
        answer = await call(
            type=COMMAND_TELEGRAMS, entry_id=entry.entry_id, device_id=DEVICE
        )
    assert answer["error"]["code"] == "unauthorized"


def test_both_languages_have_the_same_texts() -> None:
    source = PANEL_FILE.read_text(encoding="utf-8")
    logs = re.findall(
        r"^    log: \{\n(.*?)^    \},\n", source, re.MULTILINE | re.DOTALL
    )
    assert len(logs) == 2
    english, german = (
        re.findall(r'(?:^|[{,] ?)\s*("?[\w:]+"?): (?=["{])', log) for log in logs
    )
    assert english == german
