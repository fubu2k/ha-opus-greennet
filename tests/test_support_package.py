"""Support package: what is in it, and above all what is not."""

from __future__ import annotations

import json
import re
from datetime import timedelta
from typing import Any

import pytest
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.opus_greennet.api import OpusResponseError, OpusTimeoutError
from custom_components.opus_greennet.const import REMAN_STATES
from custom_components.opus_greennet.coordinator import JOURNAL_TEXT_LENGTH
from custom_components.opus_greennet.link_plan.plan import ROLES
from custom_components.opus_greennet.support_package import (
    COMMAND,
    DATA_SETUP,
    PANEL_FILE,
    async_setup_support_package,
    collect,
    layout,
)
from custom_components.opus_greennet.support_package.report import (
    BY_HAND,
    LONGEST_CONTACT,
    LONGEST_PROBLEM,
    MOST_AFFECTED,
)
from custom_components.opus_greennet.support_package.texts import ENGLISH, GERMAN
from custom_components.opus_greennet.system_check import PANEL_FILE as CHECK_FILE
from custom_components.opus_greennet.system_check import checks
from tests.fake_gateway import EURID, FakeGateway, device_object
from tests.ha_helpers import setup_bridge
from tests.test_system_check import admin, page  # noqa: F401

SWITCH = "0511A001"
BLIND = "0511A002"
OLD_GATEWAY = "05FFEE77"
SERIAL = "28112025B00000001"
SECRETS = (
    EURID,
    SERIAL,
    OLD_GATEWAY,
    "111-22-333",
    "X-HM://",
    "wlan-passwort",
    "db-passwort",
    "A1B2C3D4E5F6",
    "87654321",
    "door-4711",
    "FF9A0000",
)


def _hours_ago(hours: float) -> str:
    return (dt_util.utcnow() - timedelta(hours=hours)).isoformat()


@pytest.fixture
def installation(gateway: FakeGateway) -> FakeGateway:
    """A gateway with two actuators, and secrets wherever it could put them."""
    gateway.system_info = {
        "version": "OPUS-IQ-DOT v1.21.30_2025-07-31T10:52:05Z",
        "appVersion": "2.15.1.0",
        "apiVersion": "2.6.12.0",
        "serialNumber": SERIAL,
        "baseId": "FF9A0000",
        "averageDbm": -65,
        "receiveCounter": 18234,
        "wifiPassword": "wlan-passwort",
        "processes": [
            {
                "featureId": "dcgwCore",
                "version": "2.1",
                "state": "running",
                "isActivated": True,
                "dbPassword": "db-passwort",
            },
            {"featureId": "dcgwMqtt", "state": "notRunning", "isActivated": False},
        ],
        "supportedHardware": [
            {"hardwareId": "WiFi", "status": "active", "psk": "wlan-passwort"}
        ],
    }
    gateway.devices = [
        device_object(
            SWITCH,
            "D2-01-01",
            friendly_id="Licht Küche",
            location="Küche",
            productId="004000000000",
            softwareRevision="1.2.3",
            securityCode="A1B2C3D4E5F6",
            dbm=-84,
            lastSeen=_hours_ago(1),
            configuration={
                "lastUpdateTime": _hours_ago(6),
                "parameters": [
                    {"key": "ledColor", "value": "red"},
                    {"key": "remanCode", "value": "87654321"},
                ],
            },
            linkTables={
                "inbound": [
                    {
                        "deviceId": OLD_GATEWAY,
                        "eep": "F6-02-01",
                        "channel": 0,
                        "parameters": [
                            {"key": "rocker", "value": "A"},
                            {"key": "code", "value": "87654321"},
                        ],
                    },
                    {"deviceId": BLIND, "eep": "D2-05-02"},
                ],
                "outbound": [{"deviceId": EURID, "eep": "D2-01-01"}],
            },
        ),
        device_object(
            BLIND,
            "D2-05-02",
            friendly_id="Jalousie",
            dbm=-60,
            lastSeen=_hours_ago(1),
            linkTables={
                "inbound": [],
                "outbound": [{"deviceId": EURID, "eep": "D2-05-02"}],
            },
        ),
    ]
    gateway.responses[f"/devices/{SWITCH}/telegrams"] = {
        "header": {"httpStatus": 200, "timestamp": _hours_ago(0)},
        "telegrams": [
            {
                "timestamp": _hours_ago(3),
                "direction": "from",
                "functions": [{"key": "accessCode", "value": "door-4711"}],
                "telegramInfo": {"status": "0", "dbm": -84, "data": "87654321"},
            },
            {
                "timestamp": _hours_ago(2),
                "direction": "to",
                "functions": [{"key": "query", "value": "status"}],
                "telegramInfo": {"status": "0", "dbm": 0},
            },
            {
                "timestamp": _hours_ago(1),
                "direction": "from",
                "functions": [
                    {"key": "switch", "value": "on"},
                    {"key": "channel", "value": "0"},
                ],
                "telegramInfo": {"status": "1", "dbm": -66},
            },
        ],
    }
    return gateway


async def _report(page: Any, entry_id: str, **fields: Any) -> dict[str, Any]:  # noqa: F811
    async with page() as command:
        answer = await command(type=COMMAND, entry_id=entry_id, **fields)
    assert answer["success"], answer
    return answer["result"]


def _texts(part: dict[str, Any]) -> str:
    return json.dumps(part, ensure_ascii=False)


def _section(report: dict[str, Any], title: str) -> list[dict[str, Any]]:
    return next(
        section["blocks"]
        for part in report["parts"]
        for section in part["sections"]
        if section["title"] == title
    )


async def test_the_report_in_german(
    hass: HomeAssistant,
    installation: FakeGateway,
    page: Any,  # noqa: F811
) -> None:
    entry = await setup_bridge(hass, installation)
    coordinator = entry.runtime_data.coordinator
    coordinator.reception_days.add(
        SWITCH, {"dbm": -84, "status": "0"}, dt_util.now().date()
    )
    coordinator.reception_days.add(
        SWITCH, {"dbm": -66, "status": "1"}, dt_util.now().date()
    )
    coordinator._radio_journal.note(
        SWITCH,
        "command",
        outcome="rejected",
        http_status=502,
        gateway_status=502,
        gateway_code=4000,
        message=f"no answer from {installation.host} ({EURID})",
        duration_ms=812.0,
        values={"code": "87654321"},
    )
    coordinator._radio_journal.note(SWITCH, "command", outcome="timeout", message=None)
    # What devices report on their own is no request, however it ends.
    coordinator._radio_journal.note(BLIND, "feedback", outcome="confirmed")
    coordinator._radio_journal.note(BLIND, "reman_session", outcome="aborted")
    requests = len(installation.requests)

    report = await _report(
        page,
        entry.entry_id,
        language="de",
        device_ids=[SWITCH, SWITCH, "nobody"],
        problem=f"Licht reagiert nicht.\nGateway {EURID.lower()}",
        contact="Marc\nTel. 0123",
    )

    assert report["language"] == "de"
    assert report["title"] == "Supportpaket OPUS GreenNet"
    assert re.fullmatch(
        r"\d{4}-\d\d-\d\d_Opus-GreenNet-0011_Supportpaket", report["name"]
    )
    overview, technical = report["parts"]
    assert _section(report, "Worum es geht") == [
        {"type": "text", "text": "Licht reagiert nicht.\nGateway <gateway-id>"},
        {"type": "facts", "rows": [["Kontakt", "Marc Tel. 0123"]]},
    ]
    assert ["Gateway-ID", "…0011"] in _section(report, "Gateway")[0]["rows"]
    stands_out = _section(report, "Was auffällt")[0]["rows"]
    assert stands_out == [
        [
            "Licht Küche",
            "Küche",
            stands_out[0][2],
            "Schwacher Empfang (-84 dBm); Mit einem Gerät verknüpft, das das Gateway "
            "nicht kennt (ID endet auf EE77)",
        ]
    ]
    assert stands_out[0][2].startswith("563.030 (")
    affected = _section(report, "Betroffene Geräte")[0]["rows"]
    assert affected[0][:1] + affected[0][2:4] == [
        "Licht Küche",
        "1.2.3",
        "direkt -84 dBm, über Repeater -66 dBm (über Repeater gut)",
    ]

    failures = _section(report, "Fehlgeschlagene Funk-Vorgänge")
    assert failures[0]["text"].startswith("2 der letzten 2 ")
    assert [row[3] for row in failures[1]["rows"]] == [
        "timeout",
        "rejected, HTTP 502, Status 502, Code 4000, "
        "no answer from <host> (<gateway-id>)",
    ]
    settings = _section(report, "Licht Küche: Daten")
    assert ["LED-Farbe", "Rot"] in settings[0]["rows"]
    assert settings[1]["text"].endswith("remanCode")
    assert settings[2]["rows"] == [
        ["unbekanntes Gerät · …EE77 · F6-02-01 · Kanal 0 · rocker = A · code"],
        [f"Jalousie · {BLIND} · D2-05-02"],
    ]
    log = _section(report, "Licht Küche: Funkverlauf")[1]["rows"]
    assert [row[1:] for row in log] == [
        ["empfangen", "1 Repeater, -66 dBm", "switch = on (Ausgang 1)"],
        ["gesendet", "", "query = status"],
        ["empfangen", "direkt, -84 dBm", "accessCode"],
    ]
    days = _section(report, "Licht Küche: Empfang je Tag")[0]["rows"]
    assert days[0][1] == "-84 dBm (-84 bis -84, 1 Telegramme)"
    assert "dcgwCore" in _texts(technical)
    assert "dcgwCore" not in _texts(overview)

    # Neither for a person nor in the file for developers.
    text = json.dumps(report).casefold()
    for secret in SECRETS:
        assert secret.casefold() not in text, secret
    # Everything came from the memory of the gateway; nothing was written.
    asked = installation.requests[requests:]
    assert {method for method, _, _ in asked} == {"GET"}
    assert sorted(path for _, path, _ in asked) == [
        "/devices",
        f"/devices/{SWITCH}",
        f"/devices/{SWITCH}/telegrams",
    ]


async def test_a_short_report_in_english(
    hass: HomeAssistant,
    installation: FakeGateway,
    page: Any,  # noqa: F811
) -> None:
    """Without any details, and with everything all right."""
    installation.devices = installation.devices[1:]
    entry = await setup_bridge(hass, installation)
    report = await _report(page, entry.entry_id)
    assert report["title"] == "Support package OPUS GreenNet"
    assert _section(report, "What it is about") == [
        {"type": "text", "text": "No description was given."}
    ]
    assert _section(report, "What stands out")[0]["text"].startswith("Nothing")
    failures = _section(report, "Failed radio operations")
    assert failures[0]["text"] == "Home Assistant has sent nothing by radio yet."
    assert report["data"]["affected"] == []

    coordinator = entry.runtime_data.coordinator
    coordinator._radio_journal.note(SWITCH, "command", outcome="ok")
    report = await _report(page, entry.entry_id)
    failures = _section(report, "Failed radio operations")
    assert failures[0]["text"] == "None of the last 1 radio operations failed."


async def test_what_the_owner_called_fine_is_named_apart(
    hass: HomeAssistant,
    installation: FakeGateway,
    page: Any,  # noqa: F811
) -> None:
    entry = await setup_bridge(hass, installation)
    entry.runtime_data.coordinator.accepted_findings = {
        SWITCH: [
            {"code": "link_unknown", "values": {"id_end": "EE77"}},
            {"code": "reception_weak", "values": {"dbm": -84, "typical": False}},
        ]
    }
    report = await _report(page, entry.entry_id)
    blocks = _section(report, "What stands out")
    assert blocks[0]["text"].startswith("Nothing")
    assert blocks[1]["text"].startswith("The owner called 2 ")
    row = _section(report, "All devices")[1]["rows"][0]
    assert row[7].count("(ticked off by the owner)") == 2


async def test_a_gateway_that_does_not_answer_still_gets_a_report(
    hass: HomeAssistant,
    installation: FakeGateway,
    page: Any,  # noqa: F811
) -> None:
    """That is when it is needed most. Nothing is asked in vain."""
    entry = await setup_bridge(hass, installation)
    entry.runtime_data.coordinator._connection._available = False
    requests = len(installation.requests)
    report = await _report(page, entry.entry_id, device_ids=[SWITCH])
    assert ["Connection", "The gateway does not answer"] in _section(report, "Gateway")[
        0
    ]["rows"]
    assert _section(report, "What stands out") == [
        {"type": "text", "text": ENGLISH["not_checked"]}
    ]
    assert [row[7] for row in _section(report, "All devices")[1]["rows"]] == [
        "Not checked",
        "Not checked",
    ]
    # What was heard before is still known.
    for row in report["data"]["devices"]:
        assert dt_util.parse_datetime(row["last_contact"]) is not None
        assert row["dbm"] in (-84, -60)
    assert _section(report, "Licht Küche: data")[0]["text"] == ENGLISH["details_failed"]
    assert _section(report, "Licht Küche: Radio log")[0]["text"] == ENGLISH["log_none"]
    assert len(installation.requests) == requests


async def test_a_gateway_that_is_not_set_up_still_gets_a_report(
    hass: HomeAssistant,
    installation: FakeGateway,
    page: Any,  # noqa: F811
) -> None:
    entry = await setup_bridge(hass, installation)
    await hass.config_entries.async_unload(entry.entry_id)
    report = await _report(page, entry.entry_id, device_ids=[SWITCH])
    assert _section(report, "Devices") == [
        {"type": "text", "text": ENGLISH["no_connection"]}
    ]
    assert len(report["parts"][1]["sections"]) == 1
    assert EURID not in json.dumps(report)


async def test_what_is_at_the_other_end_of_a_link(
    hass: HomeAssistant,
    installation: FakeGateway,
    page: Any,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Only the ID of a device is given in full, never that of a gateway."""
    installation.devices[0]["linkTables"]["inbound"] = [
        {"deviceId": linked, "eep": "F6-02-01"}
        for linked in ("FF9A0001", "05CCDD88", OLD_GATEWAY, "FFFFFFFF", "0511BEEF")
    ]
    entry = await setup_bridge(hass, installation)
    monkeypatch.setattr(collect, "gateway_ids", lambda _: {EURID, "05CCDD88"})
    entry.runtime_data.coordinator.switch_names = {OLD_GATEWAY: "Alte Zentrale"}
    report = await _report(page, entry.entry_id, device_ids=[SWITCH])
    table, reports = _section(report, "Licht Küche: data")[-2:]
    # Whether the actuator reports to this gateway at all is what support asks.
    assert reports == {
        "type": "table",
        "columns": ["Reports to"],
        "rows": [[f"this gateway · …{EURID[-4:]} · D2-01-01"]],
    }
    assert table["rows"] == [
        ["this gateway · …0001 · F6-02-01"],
        ["another gateway · …DD88 · F6-02-01"],
        ["Alte Zentrale · …EE77 · F6-02-01"],
        ["FFFFFFFF · F6-02-01"],
        ["unknown device · …BEEF · F6-02-01"],
    ]
    assert not re.search("FF9A0001|05CCDD88|05FFEE77|0511BEEF", json.dumps(report))


async def test_what_support_asks_first(
    hass: HomeAssistant,
    installation: FakeGateway,
    page: Any,  # noqa: F811
) -> None:
    """Firmware, reception, links, failures and travel times are in front."""
    light, blind = installation.devices
    light["remanState"] = "WrongSecureCode"
    blind["remanState"] = "NotSeen"
    light["linkTables"]["inbound"].append(
        {
            "deviceId": "FF000001",
            "eep": "F6-02-01",
            "parameters": [{"key": "centralOn", "value": "true"}],
        }
    )
    blind["configuration"] = {
        "parameters": [
            {"key": "verticalMovementTime", "value": 42, "unit": "s"},
            {"key": "rotationTime", "value": 1.5, "unit": "s"},
        ]
    }
    installation.devices.append(
        device_object(
            "0511A003",
            "D2-01-01",
            friendly_id="Licht Flur",
            productId=light["productId"],
            softwareRevision="1.10.0",
        )
    )
    installation.devices.append(
        # A wall switch only sends: it has no remote management.
        device_object(
            "0511A004",
            "F6-02-01",
            friendly_id="Taster",
            dbm=-70,
            remanState="UnsupportedEEP",
        )
    )
    entry = await setup_bridge(hass, installation)
    coordinator = entry.runtime_data.coordinator
    coordinator._radio_journal.note(SWITCH, "command", outcome="ok")
    for code in (4001, 4001):
        coordinator._radio_journal.note(
            SWITCH, "command", outcome="rejected", gateway_status=504, gateway_code=code
        )
    coordinator._radio_journal.note(SWITCH, "command", outcome="timeout")
    coordinator._radio_journal.note("0511A0FF", "command", outcome="timeout")
    report = await _report(
        page,
        entry.entry_id,
        device_ids=[SWITCH],
        since="Monday",
        by_hand="sometimes",
        tried="Restarted",
    )
    assert _section(report, "What it is about")[1]["rows"] == [
        ["Since when", "Monday"],
        ["Works with the wall switch or directly at the device", "sometimes"],
        ["Already tried", "Restarted"],
    ]
    glance = dict(_section(report, "At a glance")[0]["rows"])
    assert glance["Devices"] == "4"
    assert glance["Actuators among them"] == "3"
    assert glance["Actuators with weak reception"] == "1"
    assert glance["Failed radio operations of Home Assistant"] == "4 of 5"

    trouble = _section(report, "Failed radio operations by device")[0]["rows"]
    assert trouble == [
        [
            "Licht Küche",
            "3 of 4",
            "2 x 4001 (no answer from the device), "
            "1 x timeout (the gateway did not answer in time)",
            "last value -84 dBm (weak)",
        ],
        ["0511A0FF", "1 of 1", "1 x timeout (the gateway did not answer in time)", ""],
    ]
    locked = _section(report, "Devices that cannot be read or set by radio")
    assert [row[2] for row in locked[1]["rows"]] == ["wrong security code"]
    products = _section(report, "Installed products and firmware")
    assert products[1]["text"].endswith(": 1.2.3, 1.10.0")
    signal = _section(report, "Signal strength and firmware of the actuators")
    assert [row[0] for row in signal[1]["rows"]] == [
        "Licht Küche",
        "Jalousie",
        "Licht Flur",
    ]
    assert signal[1]["rows"][1][3] == "last value -60 dBm (good)"
    assert _section(report, "Travel times of the blinds")[1]["rows"] == [
        ["Jalousie", "42 s", "unknown", "1.5 s"]
    ]
    links = _section(report, "Linked devices")
    assert links[0]["rows"] == [
        [
            "Licht Küche",
            "unknown device · …EE77 (rocker A, output 1, code); Jalousie; "
            "unknown device · …0001 (all on [centralOn])",
        ]
    ]
    assert "Licht Flur" in links[1]["text"]
    table = _section(report, "All links")[0]["rows"]
    assert table[1] == [
        f"Jalousie · {BLIND}",
        f"Licht Küche · {SWITCH}",
        "D2-05-02",
        "",
        "receiver",
    ]
    text = json.dumps(report)
    assert OLD_GATEWAY not in text
    assert "87654321" not in text


async def test_no_address_in_the_name_of_the_file(
    hass: HomeAssistant,
    installation: FakeGateway,
    page: Any,  # noqa: F811
) -> None:
    entry = await setup_bridge(hass, installation)
    hass.config_entries.async_update_entry(
        entry,
        title="Gateway 192.0.2.17",
        data={**entry.data, CONF_HOST: "192.0.2.17"},
    )
    report = await _report(page, entry.entry_id)
    assert not re.search(r"192\D0\D2\D17", json.dumps(report))


async def test_odd_answers_of_the_gateway(
    hass: HomeAssistant,
    installation: FakeGateway,
    page: Any,  # noqa: F811
) -> None:
    """One device is new, one has an empty log, one answers without itself."""
    entry = await setup_bridge(hass, installation)
    new = "0511A003"
    installation.devices.append(device_object(new, "D2-01-01", friendly_id="Neu"))
    # Not asked for by the event stream of this test, so it is not added yet.
    installation.responses[f"/devices/{BLIND}"] = {"header": {"httpStatus": 200}}
    installation.responses[f"/devices/{BLIND}/telegrams"] = {
        "header": {"httpStatus": 200},
        "telegrams": [],
    }
    installation.responses[f"/devices/{SWITCH}/telegrams"]["telegrams"] = [
        {
            "timestamp": _hours_ago(1),
            "direction": "from",
            "functions": [{"key": "temperature", "value": 20.5, "unit": "°C"}],
            "telegramInfo": {"status": "7", "dbm": -70},
        },
        {
            "timestamp": _hours_ago(2),
            "direction": "from",
            "telegramInfo": {"rorg": "C5", "status": "1", "dbm": -70, "data": "1"},
        },
    ]
    report = await _report(page, entry.entry_id, device_ids=[SWITCH, BLIND, new])
    assert _section(report, "Jalousie: Radio log")[0]["text"] == ENGLISH["log_empty"]
    assert _section(report, "Jalousie: data")[0]["text"] == ENGLISH["details_failed"]
    assert (
        _section(report, "Licht Küche: Radio log")[1]["rows"][0][3]
        == "temperature = 20.5 °C"
    )
    assert _section(report, "Licht Küche: Radio log")[1]["rows"][0][2] == (
        "unknown, -70 dBm"
    )
    assert "has not added this device" in _texts(report["parts"][1])


async def test_limits(
    hass: HomeAssistant,
    installation: FakeGateway,
    page: Any,  # noqa: F811
) -> None:
    installation.devices = [
        device_object(f"0511B00{number}", "D2-01-01") for number in range(8)
    ]
    entry = await setup_bridge(hass, installation)
    report = await _report(
        page,
        entry.entry_id,
        device_ids=[device["deviceId"] for device in installation.devices],
        problem="x" * 9000,
    )
    assert len(report["data"]["affected"]) == MOST_AFFECTED
    assert len(report["data"]["problem"]) == LONGEST_PROBLEM


async def test_only_for_gateways_of_this_integration(
    hass: HomeAssistant,
    installation: FakeGateway,
    page: Any,  # noqa: F811
) -> None:
    await setup_bridge(hass, installation)
    async with page() as command:
        answer = await command(type=COMMAND, entry_id="unknown")
    assert answer["error"]["code"] == "not_found"


async def test_only_for_administrators(
    hass: HomeAssistant,
    installation: FakeGateway,
    page: Any,  # noqa: F811
) -> None:
    entry = await setup_bridge(hass, installation)
    user = await hass.auth.async_create_user("Guest", group_ids=["system-users"])
    async with page(user) as command:
        answer = await command(type=COMMAND, entry_id=entry.entry_id)
    assert answer["error"]["code"] == "unauthorized"


async def test_no_tab_without_the_frontend(hass: HomeAssistant) -> None:
    await async_setup_support_package(hass)
    assert DATA_SETUP not in hass.data


def test_every_text_has_both_languages() -> None:
    assert ENGLISH.keys() == GERMAN.keys()
    for key, english in ENGLISH.items():
        assert sorted(re.findall(r"\{\w+\}", english)) == sorted(
            re.findall(r"\{\w+\}", GERMAN[key])
        ), key
        assert not re.search("[äöüßÄÖÜ„]", english)


@pytest.mark.parametrize(
    ("name", "room", "text"),
    [
        ("Light", "", "Light"),
        ("Light bath", "Bath", "Light bath"),
        ("Badminton lamp", "Bad", "Badminton lamp · Bad"),
    ],
)
def test_the_room_is_named_once(name: str, room: str, text: str) -> None:
    assert layout._place({"name": name, "room": room}) == text


@pytest.mark.parametrize(
    ("direct", "repeater", "last", "rating"),
    [
        (-70, None, -90, "good"),
        (-78, None, None, "close"),
        (-84, -66, -84, "relayed"),
        (-84, -83, -60, "weak"),
        # What is printed counts: here the value through the repeater.
        (None, -60, -88, "good"),
        (None, None, -88, "weak"),
        (None, None, None, None),
    ],
)
def test_the_rating_fits_the_printed_value(
    direct: int | None, repeater: int | None, last: int | None, rating: str | None
) -> None:
    row = {"direct_dbm": direct, "repeater_dbm": repeater, "dbm": last}
    assert layout._rating(row) == rating


def test_every_finding_has_a_text() -> None:
    """Those the page of the system check can show are the ones there are."""
    script = CHECK_FILE.read_text(encoding="utf-8")
    start = script.index("    findings: {")
    block = script[start : script.index("\n    },", start)]
    codes = set(re.findall(r"^      (\w+): \[", block, re.MULTILINE))
    assert {f"find_{code}" for code in codes} == {
        key for key in ENGLISH if key.startswith("find_")
    }
    assert all(f"find_{name}" in ENGLISH for name, _, _ in checks.SETTING_CONSTRAINTS)


def test_the_page() -> None:
    """Texts in both languages, never HTML, and the same limits as the report."""
    script = PANEL_FILE.read_text(encoding="utf-8")
    for unsafe in ("innerHTML", "outerHTML", "insertAdjacentHTML", "eval("):
        assert unsafe not in script
    assert f"MOST_AFFECTED = {MOST_AFFECTED};" in script
    assert f"LONGEST_PROBLEM = {LONGEST_PROBLEM};" in script
    assert "backButton(" in script
    assert 'name: "tabs"' not in script
    english, german = (
        re.findall(
            r"^    (\w+): ",
            script[script.index(f"\n  {name}: {{") :].split("\n  },", 1)[0],
            re.MULTILINE,
        )
        for name in ("en", "de")
    )
    assert english == german
    # Each question has a hint; both are looked up by the name of the field.
    fields = re.findall(r'write\("(\w+)"', script)
    asked = {key for name in fields for key in (name, f"{name}_hint")}
    assert set(re.findall(r"texts\.(\w+)", script)) | asked == set(english)
    for answer in BY_HAND:
        assert script.count(f" {answer}: ") == 2


def test_it_is_reached_from_the_start_page() -> None:
    folder = PANEL_FILE.parents[2] / "start_page" / "frontend"
    script = (folder / "opus-start-panel.js").read_text(encoding="utf-8")
    assert 'this._url("support")' in script


async def test_a_status_report_is_not_listed_as_control(
    hass: HomeAssistant,
    installation: FakeGateway,
    page: Any,  # noqa: F811
) -> None:
    """Whom an actuator reports to does not switch that actuator."""
    installation.devices[1]["linkTables"]["outbound"].append(
        {"deviceId": "0599AA11", "eep": "D2-05-02"}
    )
    entry = await setup_bridge(hass, installation)
    links = _section(await _report(page, entry.entry_id), "Linked devices")
    assert [block["columns"] for block in links] == [
        ["Device", "Switched by"],
        ["Device", "Reports to"],
    ]
    assert "AA11" not in json.dumps(links[0])
    assert links[1]["rows"] == [["Jalousie", "unknown receiver · …AA11"]]


@pytest.mark.parametrize(
    ("error", "asked"),
    [
        # It does not answer: the second device would only take as long again.
        (OpusTimeoutError("no answer"), 1),
        # It answers, only not about this device: the others are still asked.
        (OpusResponseError("not found", status=404), 2),
    ],
)
async def test_a_gateway_that_stops_answering_is_not_asked_on(
    hass: HomeAssistant,
    installation: FakeGateway,
    page: Any,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
    asked: int,
) -> None:
    """Else making the package takes a timeout for each request and device."""
    entry = await setup_bridge(hass, installation)
    client = entry.runtime_data.coordinator.client
    read = client.async_get
    paths: list[str] = []

    async def get(path: str, *args: Any, **kwargs: Any) -> Any:
        if re.fullmatch(r"/devices/\w+", path):
            paths.append(path)
            raise error
        return await read(path, *args, **kwargs)

    monkeypatch.setattr(client, "async_get", get)
    report = await _report(page, entry.entry_id, device_ids=[SWITCH, BLIND])
    assert len(paths) == asked
    # Both are in the report, with what is known without asking.
    assert _section(report, "Licht Küche: data")
    assert _section(report, "Jalousie: data")


async def test_no_part_of_an_address_is_left_in_a_message(
    hass: HomeAssistant,
    installation: FakeGateway,
    page: Any,  # noqa: F811
) -> None:
    """A text that was cut can end in the middle of an address."""
    entry = await setup_bridge(hass, installation)
    coordinator = entry.runtime_data.coordinator
    message = (
        "PUT /devices/0511A001/state failed: Cannot connect to host "
        "192.168.178.45:8080 ssl:default [Connect call failed "
        "('192.168.178.45', 8080)] " + "x" * 80
    )
    coordinator._radio_journal.note(
        SWITCH, "command", outcome="failed", message=message
    )
    coordinator._radio_journal.note(
        SWITCH,
        "command",
        outcome="failed",
        message="y" * (JOURNAL_TEXT_LENGTH - 6) + "192.16",
    )
    text = json.dumps(await _report(page, entry.entry_id))
    assert "Cannot connect to host <host>:8080" in text
    assert "192." not in text


def test_every_key_that_is_put_together_has_a_text() -> None:
    """One that is missing would keep the whole package from being made."""
    keys = {
        *(f"role_{role}" for role in ROLES),
        *(f"reman_{state}" for state in REMAN_STATES.values()),
        *(f"status_{status}" for status in checks.Status),
    }
    assert keys <= ENGLISH.keys()
    assert keys <= GERMAN.keys()


async def test_a_switch_for_all_blinds(
    hass: HomeAssistant,
    installation: FakeGateway,
    page: Any,  # noqa: F811
) -> None:
    """Every role a link can have is named, in both languages."""
    installation.devices[1]["linkTables"]["inbound"] = [
        {
            "deviceId": OLD_GATEWAY,
            "eep": "F6-02-01",
            "parameters": [{"key": role, "value": "true"} for role in ROLES],
        }
    ]
    entry = await setup_bridge(hass, installation)
    report = await _report(page, entry.entry_id, language="de", device_ids=[BLIND])
    text = json.dumps(_section(report, "Verknüpfte Geräte"), ensure_ascii=False)
    assert "Alle Jalousien hoch [centralUp]" in text
    assert "Alle Jalousien runter [centralDown]" in text


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("failed ('2003:e5:1234:5600::17', 8080)", "failed ('<host>', 8080)"),
        ("host fe80::1 at 10.1.2.3:8080", "host <host> at <host>:8080"),
        # Cut by the journal, in the middle of an address.
        ("x" * 193 + " 2003:e", "x" * 193 + " <host>"),
        ("x" * 190 + " 2003:e5:1", "x" * 190 + " <host>"),
        ("PUT /devices/0511A001/state failed: 502", None),
    ],
)
def test_no_address_in_a_message(message: str, expected: str | None) -> None:
    assert collect._without_host(message, "") == (expected or message)


async def test_no_part_of_an_id_is_left_where_a_text_is_cut(
    hass: HomeAssistant,
    installation: FakeGateway,
    page: Any,  # noqa: F811
) -> None:
    """Neither here nor in what the page cut when it was pasted."""
    entry = await setup_bridge(hass, installation)
    report = await _report(
        page,
        entry.entry_id,
        problem="-" * (LONGEST_PROBLEM - 7) + EURID,
        tried="-" * (LONGEST_PROBLEM - 7) + EURID[:7],
        contact="-" * (LONGEST_CONTACT - 5) + EURID[:5].lower(),
    )
    text = json.dumps(report).casefold()
    assert EURID[:5].casefold() not in text
    # The page cut it, but it counts some characters twice and spaces are dropped.
    for start in ("\n", "\U0001f600"):
        report = await _report(
            page,
            entry.entry_id,
            problem=start + "-" * (LONGEST_PROBLEM - 9) + EURID[:7],
        )
        assert EURID[:5].casefold() not in json.dumps(report).casefold()
    # Most of an ID is never left at the end, however short the text.
    report = await _report(page, entry.entry_id, tried=f"ID {EURID[:6]}")
    assert report["data"]["tried"] == "ID"
    # A short text stays as it is.
    report = await _report(page, entry.entry_id, contact=f"Tel. {EURID[:4]}")
    assert report["data"]["contact"] == f"Tel. {EURID[:4]}"
