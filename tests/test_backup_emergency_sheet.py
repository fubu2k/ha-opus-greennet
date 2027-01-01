"""The printable emergency sheet of a gateway backup."""

from __future__ import annotations

import json
import math
import re
from itertools import combinations
from typing import Any

import aiohttp
import pytest
from homeassistant.auth.models import User
from homeassistant.core import HomeAssistant

from custom_components.opus_greennet.config_backup import (
    SHEET_FILE,
    SHEET_URL,
    STATIC_URL,
    gateway_engine,
)
from custom_components.opus_greennet.config_backup.device_csv import device_csv
from custom_components.opus_greennet.config_backup.emergency_sheet import (
    emergency_sheet,
    file_name,
    gateway_secrets,
)
from custom_components.opus_greennet.config_backup.manager import BackupManager
from custom_components.opus_greennet.config_backup.store import (
    BackupFileError,
    encrypt,
)
from custom_components.opus_greennet.config_backup.texts import set_language
from custom_components.opus_greennet.const import (
    ARTICLE_NUMBERS,
    DISCONTINUED_PRODUCT_IDS,
    DOMAIN,
    SUCCESSOR_PRODUCT_IDS,
)
from custom_components.opus_greennet.floor_plan.store import (
    async_place,
    async_save_floor,
)
from tests.fake_gateway import FakeGateway, device_object
from tests.ha_helpers import setup_bridge
from tests.test_backup_api import Login, login, manager
from tests.test_config_backup import (
    DEVICE,
    DEVICE_KEY,
    PASSWORD,
    _finish,
    _gateway_backup,
    admin,
)

__all__ = ["admin", "login", "manager"]

OWN = "A1B2C3D4"
OTHER = "0A0B0C0D"
SERIAL = "SN-4711-0815"


def _backup(*devices: dict[str, Any], **values: Any) -> dict[str, Any]:
    return {
        "format": gateway_engine.FORMAT_NAME,
        "version": gateway_engine.FORMAT_VERSION,
        "created": "2026-12-24T05:30:00+00:00",
        "eurid": OWN,
        "radio": True,
        "system_info": {
            "systemInfo": {"version": "OPUS v1.21.30_2025", "serialNumber": SERIAL}
        },
        "devices": list(devices),
        **values,
    }


def _switch(device_id: str, name: str | None, room: str | None, **more: Any) -> Any:
    tables = more.pop("tables", {"inbound": [], "outbound": []})
    device = device_object(
        device_id,
        more.pop("eep", "D2-01-01"),
        location=room,
        linkTables=tables,
        **more,
    )
    return {**device, "friendlyId": name}


def _link(device_id: str, eep: str | None = "F6-02-01", **parameters: Any) -> Any:
    link: dict[str, Any] = {
        "deviceId": device_id,
        "parameters": [{"key": k, "value": v} for k, v in parameters.items()],
    }
    return link if eep is None else {**link, "eep": eep}


def _lines(sheet: dict[str, Any]) -> dict[str, str]:
    """Return the lines of the only actuator."""
    ((entry,),) = [room["devices"] for room in sheet["rooms"]]
    return dict(entry["lines"])


def test_actuators_are_listed_by_room_in_a_natural_order() -> None:
    """Rooms and names sort like people count; those without a room come last."""
    sheet = emergency_sheet(
        _backup(
            _switch("05000001", "Rollo 10", "Küche"),
            _switch("05000002", "Rollo 2", "Küche"),
            _switch("05000003", "Lampe", None),
            _switch("05000004", None, None),
            _switch("05000005", "Licht", "Bad", eep="D2-01-11"),
            device_object("FEF00001", "F6-02-01", friendly_id="Taster"),
            device_object("05000009", "D5-00-01", friendly_id="Fenster"),
        ),
        {"05000004": ("Dose", "Bad"), "05000005": ("Deckenlicht", "Bad")},
        [],
    )
    rooms = {
        room["name"]: [d["name"] for d in room["devices"]] for room in sheet["rooms"]
    }
    assert rooms == {
        "Bad": ["Dose", "Licht"],
        "Küche": ["Rollo 2", "Rollo 10"],
        "Without room": ["Lampe"],
    }
    assert list(rooms) == ["Bad", "Küche", "Without room"]
    light = sheet["rooms"][0]["devices"][1]
    assert light["type"] == "Switch, 2 channels (D2-01-11)"
    assert light["lines"] == [["In Home Assistant", "Deckenlicht"]]
    assert [(o["name"], o["type"]) for o in sheet["others"]] == [
        ("Fenster", "Sensor (D5-00-01)"),
        ("Taster", "Wireless button (F6-02-01)"),
    ]
    assert dict(sheet["facts"]) == {
        "Backup of": sheet["facts"][0][1],
        "Gateway firmware": "1.21.30",
        "Gateway ID": "…C3D4",
        "Devices that switch": "5",
    }
    assert sheet["warnings"] == []


@pytest.mark.parametrize(
    ("eep", "expected"),
    [
        ("D2-01-01", "Switch (D2-01-01)"),
        ("D2-01-03", "Light or dimmer (D2-01-03)"),
        ("D2-05-02", "Blind or shutter (D2-05-02)"),
        ("D1-4B-06", "Heating (D1-4B-06)"),
        ("D1-4B-15", "Sensor (D1-4B-15)"),
        ("D9-99-99", "D9-99-99"),
        ("", "unknown"),
    ],
)
def test_the_kind_of_a_device_is_named(eep: str, expected: str) -> None:
    """An unknown profile stands for itself."""
    sheet = emergency_sheet(_backup(_switch("05000001", "X", "Y", eep=eep)), {}, [])
    assert sheet["rooms"][0]["devices"][0]["type"] == expected


@pytest.mark.parametrize(
    ("product", "expected"),
    [
        ("004000000005", "563.010"),
        # The gateway may write it in small letters.
        ("00400000001e", "563.076"),
        (
            "004000000001",
            "563.010 (older version, the newer one has the same number and is set up "
            "by hand)",
        ),
        ("004000000000", "563.030 (discontinued)"),
        ("004000000003", "563.035 (discontinued, successor 563.076)"),
        # Not known, so not guessed.
        ("004000002001", None),
        ("", None),
        (None, None),
        (4000000005, None),
    ],
)
def test_the_article_number_is_printed(product: Any, expected: str | None) -> None:
    """It tells what to reorder, and whether that is still made."""
    switch = _switch("05000001", "Licht", "Bad", productId=product)
    lines = _lines(emergency_sheet(_backup(switch), {}, []))
    assert lines.get("Article number") == expected


def test_a_valve_drive_among_the_others_has_its_article_number() -> None:
    """A device without a link table stands in the last table of the sheet."""
    valve = device_object("0510E001", "A5-20-06", productId="00401000003F")
    (entry,) = emergency_sheet(_backup(valve), {}, [])["others"]
    assert entry["settings"].startswith("Article number: 563.060")


def test_every_product_on_the_lists_has_an_article_number() -> None:
    """A successor or a discontinued product without one would be a gap."""
    successors = {key for keys in SUCCESSOR_PRODUCT_IDS.values() for key in keys}
    known = ARTICLE_NUMBERS.keys()
    assert known >= DISCONTINUED_PRODUCT_IDS | successors | set(SUCCESSOR_PRODUCT_IDS)
    assert not successors <= DISCONTINUED_PRODUCT_IDS
    assert all(key == key.upper() for key in known)


def test_only_known_settings_are_printed() -> None:
    """Anything else could be a secret of a later firmware: it is only counted."""
    configuration = {
        "parameters": [
            {"key": "timer", "value": 300.0, "unit": "s"},
            {"key": "rampingTimeRocker1", "value": 4.0, "unit": "s"},
            {"key": "lastVerticalMovementTime", "value": 19.1},
            {"key": "remanCode", "value": DEVICE_KEY},
        ]
    }
    device = _switch(
        "05000001",
        "Licht",
        "Bad",
        configuration=configuration,
        remanCode=DEVICE_KEY,
        repeaterState="off",
    )
    sheet = emergency_sheet(_backup(device), {}, [])
    ((entry,),) = [room["devices"] for room in sheet["rooms"]]
    assert entry["values"] == [
        ["Timer", "300 s"],
        ["rampingTimeRocker1", "4 s"],
        ["Repeater", "Off"],
    ]
    assert entry["more"] == "1 more only in the backup"
    assert DEVICE_KEY not in json.dumps(sheet)


def test_links_name_what_is_known_and_never_a_whole_gateway_id() -> None:
    """A gateway that is not set up here cannot be told apart, so it is cut."""
    tables = {
        "inbound": [
            _link("FEF00001", rocker="A0AI", centralOn="true", centralOff="false"),
            _link("FEF00002", secret=DEVICE_KEY, smartMotionSensor=True),
            {**_link("FEF00003"), "channel": 2},
            _link("0BADCAFE", "D2-01-01"),
            _link("0BADBEEF", None),
            _link("0BADD00D", "d2-01-01"),
            _link("0BADC0DE", ""),
        ],
        "outbound": [_link(OTHER, None), _link("0BADF00D"), _link(OWN)],
    }
    device = _switch("05000001", "Licht", "Bad", tables=tables)
    button = device_object("FEF00001", "F6-02-01", friendly_id="Taster", location="Bad")
    sheet = emergency_sheet(_backup(device, button), {}, [OWN, OTHER])
    lines = _lines(sheet)
    assert lines["Switched by"].split("; ") == [
        "Taster (Bad), FEF00001 (rocker A, all on)",
        "FEF00002 (on at motion, 1 more only in the backup)",
        "FEF00003 (channel 2)",
        "unknown device (…CAFE)",
        "unknown device (…BEEF)",
        "unknown device (…D00D)",
        "unknown device (…C0DE)",
    ]
    assert lines["Reports to"].split("; ") == [
        "another gateway (…0C0D)",
        "unknown device (…F00D)",
    ]
    text = json.dumps(sheet)
    for secret in (OWN, OTHER, SERIAL, DEVICE_KEY, "0BADCAFE", "0BADBEEF", "0BADF00D"):
        assert secret not in text


def test_a_known_device_without_a_name_is_no_unknown_one() -> None:
    """It is in the backup, so it is no gateway: its ID is printed."""
    tables = {"outbound": [_link("05000002", "D2-01-01")]}
    device = _switch("05000001", "Licht", "Bad", tables=tables)
    nameless = device_object("05000002", "D2-01-01", friendly_id="")
    sheet = emergency_sheet(_backup(device, nameless), {}, [])
    assert "05000002" in json.dumps(sheet["rooms"])
    assert "unknown device" not in json.dumps(sheet)


def test_an_old_gateway_learned_in_like_a_button_is_cut_too() -> None:
    """Actuators report to it and nobody knows it: it may be a gateway."""
    old_gateway = "0BADCAFE"
    lamp = _switch(
        "05000001",
        "Licht",
        "Bad",
        tables={"inbound": [_link(old_gateway)], "outbound": []},
    )
    plug = _switch(
        "05000002",
        "Dose",
        "Bad",
        tables={"inbound": [_link("FEF00009")], "outbound": [_link(old_gateway)]},
    )
    backup = _backup(lamp, plug)
    sheet = json.dumps(emergency_sheet(backup, {}, []), ensure_ascii=False)
    assert old_gateway not in sheet
    assert "unknown device (…CAFE)" in sheet
    # A button nothing reports to is still printed, it has to be learned in again.
    assert "FEF00009" in sheet
    table = device_csv(backup, {}, [], mask=str)["content"]
    assert old_gateway not in table and "FEF00009" in table


def test_a_setting_is_printed_in_the_words_of_the_page() -> None:
    """A colour reads like on the page, not like the gateway stores it."""
    configuration = {"parameters": [{"key": "ledColor", "value": "green"}]}
    device = _switch("05000001", "Licht", "Bad", configuration=configuration)
    sheet = emergency_sheet(_backup(device), {}, [])
    ((entry,),) = [room["devices"] for room in sheet["rooms"]]
    assert ["Green"] == [value for _, value in entry["values"]]


def test_no_raw_value_of_the_gateway_is_printed(german_backup_texts: None) -> None:
    """Only a number that nobody can read keeps its number."""
    parameters = [
        {"key": "functionRockerA", "value": 0},
        {"key": "functionRockerB", "value": 7},
        {"key": "functionExternalInput", "value": "channel1"},
        {"key": "ledChannel", "value": 0},
        {"key": "routingTime", "value": "off"},
        {"key": "timer", "value": 0, "unit": "s"},
    ]

    def values(mode: str) -> list[str]:
        device = _switch(
            "05000001",
            "Licht",
            "Bad",
            configuration={"parameters": parameters},
            repeaterState=mode,
        )
        ((entry,),) = [
            room["devices"]
            for room in emergency_sheet(_backup(device), {}, [])["rooms"]
        ]
        return [value for _, value in entry["values"]]

    assert values("off") == [
        "vermutlich inaktiv (0)",
        "unbekannt (7)",
        "Kanal 1",
        "unbekannt (0)",
        "Aus",
        "0 s",
        "Aus",
    ]
    assert values("level_1")[-1] == "Stufe 1"
    assert values("odd")[-1] == "odd"


def test_the_sheet_says_what_was_not_read() -> None:
    """Stored values and a backup that ended early are named as such."""
    device = _switch("05000001", "Licht", "Bad")
    plain = emergency_sheet(_backup(device, radio=False), {}, [])
    assert len(plain["warnings"]) == 1 and "by radio" in plain["warnings"][0]
    ended = emergency_sheet(
        _backup(device, interrupted="gone", radio_reads={"05000001": {}}), {}, []
    )
    assert "incomplete" in ended["warnings"][0]
    assert "Not read by radio" in _lines(ended)["Note"]


def test_the_note_of_today_is_printed_on_one_line() -> None:
    """It comes from Home Assistant, not from the backup."""
    backup = _backup(_switch("05000001", "Dose", None))
    sheet = emergency_sheet(backup, {}, [], {"05000001": "hinter\ndem Schrank"})
    assert _lines(sheet)["Your note"] == "hinter dem Schrank"
    assert "Your note" not in _lines(emergency_sheet(backup, {}, []))


def test_the_settings_of_a_sensor_are_printed() -> None:
    """The page does not write them back, so they are set by hand."""
    sensor = device_object(
        "05000009",
        "D5-00-01",
        linkTables={},
        configuration={"parameters": [{"key": "timer", "value": 5, "unit": "s"}]},
    )
    assert emergency_sheet(_backup(sensor), {}, [])["others"][0]["settings"] == (
        "Timer: 5 s"
    )


@pytest.mark.parametrize(
    ("serial", "found"),
    [
        ("unknown", []),
        (47110815, ["47110815"]),
        ("4711", []),
        ("4" * 65, []),
        (None, []),
        ("SN 4711-22", ["SN 4711-22"]),
        ("12.34.5678", ["12.34.5678"]),
        ("AA:BB:CC:00:11:22", ["AA:BB:CC:00:11:22"]),
        ("not known yet", []),
        ("4711 " * 20, []),
        ("lock.unlock (4711)", []),
    ],
)
def test_only_a_serial_number_is_hidden(serial: Any, found: list[str]) -> None:
    """Hiding a common word would garble the sheet."""
    backup = _backup(system_info={"systemInfo": {"serialNumber": serial}})
    assert gateway_secrets(backup) == [OWN, *found]


def test_a_short_gateway_id_is_not_printed() -> None:
    """Four characters of a short one would be most of it."""
    sheet = emergency_sheet(_backup(eurid="ABCDE"), {}, [])
    assert dict(sheet["facts"])["Gateway ID"] == "unknown"
    assert sheet["rooms"] == [] and sheet["others"] == []


def test_the_table_for_the_family_says_where_to_press(
    german_backup_texts: None,
) -> None:
    def way(kind: str, **details: Any) -> dict[str, Any]:
        return {
            "kind": kind,
            "sure": True,
            "proof": True,
            "rocker": None,
            "effects": ["full"],
            **details,
        }

    def output(name: str, status: str, *ways: Any, **details: Any) -> dict[str, Any]:
        base = {"name": name, "channel": None, "area": "Bad", "status": status}
        return {**base, "blocked": False, "ways": list(ways), **details}

    hall = {"name": "Flur", "id": "FE001001"}
    outputs = [
        output("Licht 10", "none", way("input", sure=False)),
        output(
            "Licht 2",
            "works",
            way("own", rocker="B", proof=False),
            way("switch", rocker="A", source=hall),
            way("device", rocker="all", source={"name": None, "id": "…1588"}),
            way("sensor", source=hall),
        ),
        output(
            "Tor",
            "partly",
            way("switch", source=hall, effects=["off"]),
            area=None,
            channel=2,
        ),
        output("Rollo", "unsure", way("own", rocker="B"), blocked=True),
        output("Markise", "partly", way("sensor", source=hall, effects=["automatic"])),
    ]
    table = emergency_sheet(_backup(), {}, [], outputs=outputs)["by_hand"]
    assert table["columns"] == ["Raum", "Name", "Hier schalten"]
    assert table["rows"] == [
        [
            "Bad",
            "Licht 2",
            "Wandtaster „Flur“ (Wippe A); Taste an „…1588“; "
            "Taste am Gerät (Wippe B, noch kein Druck gesehen)",
        ],
        ["Bad", "Licht 10", "Nicht sicher oder gar nicht"],
        ["Bad", "Markise", "Nicht sicher oder gar nicht"],
        ["Bad", "Rollo", "Taste am Gerät (Wippe B); war am Tag des Drucks blockiert"],
        ["Ohne Raum", "Tor, Kanal 1", "Wandtaster „Flur“ (Alles ausschalten)"],
    ]
    assert emergency_sheet(_backup(), {}, [])["by_hand"]["rows"] == []


def test_floor_plans_are_drawn_with_numbered_devices(
    german_backup_texts: None,
) -> None:
    """Only the drawing: rooms, numbers from top to bottom and their list."""
    floor = {
        "name": "Dach",
        "unit": "Einlieger",
        "ratio": 2.0,
        "rooms": [{"name": "Bad", "box": [0.1, 0.2, 0.5, 0.8]}],
        "places": {
            "05000002": [0.4, 0.6],
            "05000001": [0.0, 0.4],
            "gateway": [0.3, 0.3],
            "0500FFFF": [0.9, 0.9],
        },
    }
    empty = {"name": "Leer", "unit": "", "ratio": 1.0, "rooms": [], "places": {}}
    sheet = emergency_sheet(
        _backup(
            _switch("05000001", "Rollo", "Bad"),
            _switch("05000002", "Licht", "Bad"),
        ),
        {},
        [],
        floors=[floor, empty],
    )
    assert sheet["plans_title"] == "Wo die Geräte sind"
    (plan,) = sheet["plans"]
    assert plan["title"] == "Einlieger · Dach"
    assert plan["rooms"] == [
        {
            "name": "Bad",
            "label": [110.0, 128.0],
            "box": [100.0, 100.0, 500.0, 400.0],
            "path": None,
        }
    ]
    assert plan["marks"] == [
        {"number": "1", "at": [300.0, 150.0]},
        {"number": "2", "at": [0.0, 200.0]},
        {"number": "3", "at": [400.0, 300.0]},
    ]
    assert [row[:2] for row in plan["legend"]] == [
        ["1", "Gateway"],
        ["2", "Rollo"],
        ["3", "Licht"],
    ]
    # A device on the edge is not cut off.
    assert plan["view"] == [-30.0, 70.0, 560.0, 360.0]
    assert emergency_sheet(_backup(), {}, [])["plans"] == []


def test_numbers_on_a_plan_do_not_cover_each_other() -> None:
    """Devices in one place are told apart, the others stay where they are."""
    keys = [f"0500000{number}" for number in range(1, 7)]
    places = [[0.5, 0.5]] * 3 + [[0.5, 0.51], [0.51, 0.5], [0.1, 0.1]]
    floor = {
        "name": "A",
        "ratio": 1.0,
        "rooms": [{"name": "Bad", "box": [0.0, 0.0, 1.0, 1.0]}],
        "places": dict(zip(keys, places, strict=True)),
    }
    backup = _backup(*(_switch(key, key, "Bad") for key in keys))
    (plan,) = emergency_sheet(backup, {}, [], floors=[floor])["plans"]
    at = [mark["at"] for mark in plan["marks"]]
    assert at[0] == [100.0, 100.0]
    assert all(math.dist(one, other) > 34 for one, other in combinations(at, 2))
    # They stay close to their place.
    assert all(math.dist(one, [500.0, 500.0]) < 80 for one in at[1:])


def test_rooms_of_any_shape_are_drawn_on_the_sheet() -> None:
    """The outline is that of the page, with round corners."""

    def drawn(*corners: list[float]) -> dict[str, Any]:
        room = {"name": "Bad", "box": [0.1, 0.1, 0.5, 0.5], "corners": list(corners)}
        floor = {"name": "A", "ratio": 1.0, "rooms": [room], "places": {}}
        return emergency_sheet(_backup(), {}, [], floors=[floor])["plans"][0]["rooms"][
            0
        ]

    slanted = drawn([0.1, 0.3], [0.5, 0.1], [0.5, 0.5])
    assert slanted["path"] == "M100.0 300.0L500.0 100.0L500.0 500.0Z"
    # The name begins at the topmost corner.
    assert slanted["label"] == [510.0, 128.0]
    square = [[0.1, 0.1], [0.5, 0.1, 0.1], [0.5, 0.5], [0.1, 0.5]]
    assert drawn(*square)["path"] == (
        "M100.0 100.0L400.0 100.0A100.0 100.0 0 0 1 500.0 200.0"
        "L500.0 500.0L100.0 500.0Z"
    )
    # Two curves share a wall, however round they are meant to be.
    square[2] = [0.5, 0.5, 1]
    square[1] = [0.5, 0.1, 1]
    assert "L300.0 100.0A200.0 200.0 0 0 1 500.0 300.0" in drawn(*square)["path"]
    # A corner on a straight wall, or in the same place as another, stays as it is.
    flat = drawn([0.1, 0.1], [0.3, 0.1, 0.1], [0.5, 0.1], [0.5, 0.1, 0.1], [0.5, 0.5])
    assert "A" not in flat["path"]


async def test_the_sheet_comes_out_of_a_backup_and_leaves_nothing_behind(
    hass: HomeAssistant, gateway: FakeGateway, german_backup_texts: None
) -> None:
    """It is built for the answer: no file, no request to the gateway."""
    manager, _, backup_id = await _gateway_backup(hass, gateway)
    before = {p.name: p.read_bytes() for p in manager.store.folder.iterdir()}
    sheet = await manager.async_gateway_sheet(backup_id, PASSWORD)
    assert sheet["language"] == "de"
    assert sheet["title"] == "Notfallblatt für OPUS-Geräte"
    ((room, (device,)),) = [(r["name"], r["devices"]) for r in sheet["rooms"]]
    assert (room, device["name"], device["id"]) == ("Bad", "Rollo Süd", DEVICE)
    lines = dict(device["lines"])
    values = dict(device["values"])
    assert values["Laufzeit"].startswith("25.5")
    assert re.fullmatch(r"\d{4}-\d\d-\d\d_[\w-]+_Notfallblatt", sheet["name"])
    assert lines["Geschaltet von"] == "FEF00001 (Wippe A)"
    assert [row[1] for row in sheet["by_hand"]["rows"]]
    text = json.dumps(sheet)
    assert gateway.eurid.casefold() not in text.casefold()
    assert DEVICE_KEY not in text and PASSWORD not in text
    assert {p.name: p.read_bytes() for p in manager.store.folder.iterdir()} == before
    assert sheet["plans"] == []
    # The plans are those of today, not of the backup.
    (entry,) = hass.config_entries.async_entries(DOMAIN)
    floor_id = await async_save_floor(hass, entry.entry_id, None, "Erdgeschoss")
    await async_place(hass, entry.entry_id, floor_id, DEVICE.upper(), [0.5, 0.5])
    (plan,) = (await manager.async_gateway_sheet(backup_id, PASSWORD))["plans"]
    assert plan["legend"][0][:2] == ["1", "Rollo Süd"]
    assert gateway.requests == []
    with pytest.raises(BackupFileError, match="Falsches Passwort"):
        await manager.async_gateway_sheet(backup_id, "falsch-falsch-falsch")


async def test_ids_inside_names_are_hidden(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """A device can be named after the gateway or its serial number."""
    await setup_bridge(hass, gateway)
    manager = BackupManager(hass)
    set_language("en")
    name = f"{OWN.lower()} {gateway.eurid} {SERIAL}"
    data = json.dumps(_backup(_switch("05000001", name, "Bad"))).encode()
    backup_id = await manager.async_import(encrypt(data, PASSWORD))
    sheet = await manager.async_gateway_sheet(backup_id, PASSWORD)
    device = sheet["rooms"][0]["devices"][0]
    assert device["name"] == "<gateway-id> <gateway-id> <gateway-id>"


async def test_a_damaged_backup_is_refused(hass: HomeAssistant) -> None:
    """Encrypted properly, but not written by this page."""
    manager = BackupManager(hass)
    broken = _backup(_switch("05000001", "X", "Y"), radio_reads={"05000001": []})
    broken["devices"][0]["linkTables"]["inbound"] = [{"deviceId": "FEF00001"}]
    broken["devices"][0]["configuration"] = {
        "channel": [],
        "parameters": [{"key": "timer", "value": 1}],
    }
    broken["created"] = {"no": "date"}
    data = encrypt(json.dumps(broken).encode(), PASSWORD)
    backup_id = await manager.async_import(data)
    # Odd values do no harm.
    sheet = await manager.async_gateway_sheet(backup_id, PASSWORD)
    assert sheet["facts"][0][1] == "unknown"
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(
            "custom_components.opus_greennet.config_backup.manager_parts.common.emergency_sheet",
            lambda *_: {}["devices"],
        )
        with pytest.raises(BackupFileError, match="damaged"):
            await manager.async_gateway_sheet(backup_id, PASSWORD)


async def test_only_administrators_get_the_sheet(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
    manager: BackupManager,  # noqa: F811
    login: Login,  # noqa: F811
) -> None:
    """The command works over the connection, in the language of the request."""
    entry = await setup_bridge(hass, gateway)
    manager.async_gateway_create(entry.entry_id, PASSWORD, radio=False)
    backup_id = (await _finish(manager))["result"]["backup_id"]
    fields = {"backup_id": backup_id, "password": PASSWORD}
    async with (await login(admin)).connect() as call:
        answer = await call("gateway_sheet", **fields, language="de-DE")
        assert answer["result"]["title"] == "Notfallblatt für OPUS-Geräte"
        answer = await call("gateway_sheet", backup_id=backup_id, password="x" * 12)
        assert answer["error"]["message"].startswith("Wrong password")
    user = await hass.auth.async_create_user("User", group_ids=["system-users"])
    async with (await login(user)).connect() as call:
        answer = await call("gateway_sheet", **fields)
        assert answer["error"]["code"] == "unauthorized"


async def test_the_layout_is_served_next_to_the_page(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
) -> None:
    """The page loads it from its own folder."""
    hass.config.components.add("frontend")
    await setup_bridge(hass, gateway)
    assert STATIC_URL.rpartition("/")[0] == SHEET_URL.rpartition("/")[0]
    await hass.http.start()
    try:
        async with (
            aiohttp.ClientSession() as session,
            session.get(
                f"http://127.0.0.1:{hass.http.server_port}{SHEET_URL}"
            ) as answer,
        ):
            assert answer.status == 200
            assert await answer.read() == SHEET_FILE.read_bytes()
    finally:
        await hass.http.stop()


@pytest.mark.parametrize(
    ("created", "gateway", "name"),
    [
        ("2026-12-24T07:12:07+00:00", "Haus Süd", "2026-12-24_Haus-Süd_List"),
        (None, 'A/B\\C:"*?<>|\n. ', "A-B-C_List"),
        ("gestern", "../..", "Gateway_List"),
        (None, "Opus GreenNet (a1b2c3d4)", "Opus-GreenNet-c3d4_List"),
        (None, "x" * 200, f"{'x' * 60}_List"),
    ],
)
def test_file_names_fit_every_system(
    created: str | None, gateway: str, name: str
) -> None:
    """The day of the backup comes first; the ID of the gateway is cut."""
    assert file_name(created, gateway, "List", ["", "A1B2C3D4"]) == name


@pytest.mark.parametrize(
    ("language", "created", "shown"),
    [
        ("de", "2026-12-24T05:30:00+00:00", "24.12.2026, "),
        ("en", "2026-12-24T05:30:00+00:00", "2026-12-24 "),
        ("de", None, "unbekannt"),
    ],
)
def test_the_date_is_written_as_usual(
    language: str, created: str | None, shown: str
) -> None:
    set_language(language)
    try:
        sheet = emergency_sheet(_backup(created=created), {}, [])
    finally:
        set_language("en")
    assert sheet["facts"][0][1].startswith(shown)
    assert sheet["facts"][0][1] in sheet["page_line"]
