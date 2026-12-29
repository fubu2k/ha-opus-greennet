"""Compare a project file of the ConfigTool with the gateway."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest
from homeassistant.core import HomeAssistant

from custom_components.opus_greennet.config_backup.api import (
    PREFIX,
    async_register_api,
)
from custom_components.opus_greennet.config_backup.manager import (
    BackupManager,
    JobError,
)
from custom_components.opus_greennet.config_backup.project_file import (
    FIELDS,
    REPEATER_FIELD,
    async_compare_project,
)
from custom_components.opus_greennet.config_backup.texts import set_language
from tests.fake_gateway import EURID, FakeGateway, device_object
from tests.ha_helpers import setup_bridge, wait_until

pytestmark = pytest.mark.usefixtures("german_backup_texts")

# Everything here is made up, also the devices.
SWITCH = "0511A001"
BLIND = "0511A002"
BUTTON = "00FEF001"
DETECTOR = "0511A004"
OTHER_GATEWAY = "0A0BC0DE"
MODIFIED = "2026-10-30T08:00:00.000Z"
BEFORE = "2026-09-01T04:08:00.000+0200"
AFTER = "2026-12-24T04:08:00.000+0100"

SCRIPT = (
    Path(__file__).resolve().parents[1] / "custom_components/opus_greennet"
    "/config_backup/frontend/opus-project-file.js"
).read_text(encoding="utf-8")


def _configuration(time: str, **values: tuple[Any, str | None]) -> dict[str, Any]:
    return {
        "parameters": [
            {"key": key, "value": value} | ({"unit": unit} if unit else {})
            for key, (value, unit) in values.items()
        ],
        "lastUpdateTime": time,
    }


def _link(device: str, eep: str, rocker: str | None = None) -> dict[str, Any]:
    link: dict[str, Any] = {"deviceId": device, "eep": eep}
    if rocker:
        link["parameters"] = [
            {"key": "rocker", "value": rocker},
            {"key": "centralOn", "value": "false"},
        ]
    return link


def _devices() -> list[dict[str, Any]]:
    """Return what the gateway has stored."""
    return [
        device_object(
            SWITCH,
            "D2-01-01",
            friendly_id="Lampe",
            location="Bad",
            repeaterState="off",
            configuration=_configuration(
                AFTER,
                operationMode=("toggle", None),
                timer=(300.0, "s"),
                switchOffWarningSignal=(0.5, "s"),
                routingTime=("off", None),
                ledColor=("green", None),
                functionRockerA=(0, None),
                functionRockerB=("channel1", None),
                functionExternalInput=("channel1", None),
            ),
            linkTables={
                "inbound": [_link(BUTTON, "F6-02-01", "B0BI")],
                "outbound": [
                    _link(EURID, "D2-01-01"),
                    _link(OTHER_GATEWAY, "D2-01-01"),
                ],
            },
        ),
        device_object(
            BLIND,
            "D2-05-02",
            friendly_id="Rollo",
            location="Bad",
            repeaterState="off",
            configuration=_configuration(
                AFTER,
                verticalMovementTime=(25.42, "s"),
                lastVerticalMovementTime=(30.0, "s"),
                rotationTime=(0, "s"),
                maxHoldingTime=(29, "s"),
            ),
            linkTables={"inbound": [], "outbound": [_link(EURID, "D2-05-02")]},
        ),
        device_object(BUTTON, "F6-02-01", friendly_id="Taster", location="Bad"),
        device_object(
            DETECTOR,
            "A5-07-03",
            friendly_id="Melder",
            location="Flur",
            configuration=_configuration(AFTER, aliveCycle=(1, "min")),
        ),
    ]


def _project() -> dict[str, Any]:
    """Return what the page takes out of a file that fits the gateway."""
    return {
        "version": "V01.00",
        "modified": MODIFIED,
        "gateways": [EURID[-4:], "C0DE"],
        "unassigned": [],
        "devices": [
            {
                "id": SWITCH,
                "name": "Lampe",
                "room": "Bad",
                "fields": {
                    "iBetriebsart": 0,
                    "iNachlaufZeit": 300,
                    "iAbschaltwarnungDauer": 500,
                    "iViNET": 0,
                    "iLedFarbe": 1,
                    "rockerB": 0,
                    "externalInput": 0,
                    "iRepeater": 0,
                },
                "inbound": [[BUTTON, 0xF60201, 1]],
                "outbound": [[EURID[-4:], 0xD20101, 0], ["C0DE", 0xD20101, 0]],
            },
            {
                "id": BLIND,
                "name": "Rollo",
                "room": "Bad",
                "fields": {
                    "iFahrzeit100Prozent_10ms": 2542,
                    "iRotationszeit100Prozent_10ms": 0,
                    "iMaximaleHaltezeit_s": 29,
                    "iRepeater": 0,
                },
                "inbound": [],
                "outbound": [[EURID[-4:], 0xD20502, 0]],
            },
            {"id": BUTTON, "name": "Taster", "room": "Bad", "fields": {}},
            {
                "id": DETECTOR,
                "name": "Melder",
                "room": "Flur",
                "fields": {"iPIR_AliveZyklus_s": 60, "iRepeater": 0},
            },
        ],
    }


type Compare = Callable[[dict[str, Any]], Any]


@pytest.fixture
async def compare(hass: HomeAssistant, gateway: FakeGateway) -> Compare:
    """Return the comparison with a gateway that is set up."""
    gateway.devices = _devices()
    entry = await setup_bridge(hass, gateway)
    manager = BackupManager(hass)
    set_language("en")

    async def run(project: dict[str, Any]) -> dict[str, Any]:
        return await async_compare_project(manager, entry.entry_id, project)

    return run


def _by_name(result: dict[str, Any], name: str) -> dict[str, Any]:
    (item,) = (item for item in result["items"] if item["name"] == name)
    return item


async def test_a_file_that_fits_shows_no_difference(
    compare: Compare, gateway: FakeGateway
) -> None:
    """One stored answer of the gateway is enough: no radio, nothing written."""
    before = len(gateway.request_queries)
    result = await compare(_project())
    assert result["items"] == result["unknown"] == result["warnings"] == []
    assert result["compared"] == 4
    assert result["modified"].startswith("2026-10-30 ")
    # A number instead of a word for rocker A, and nothing measured.
    assert result["notes"] == [
        "Settings that cannot be compared, at least for some devices: Rocker A function"
    ]
    asked = {tuple(request) for request in gateway.request_queries[before:]}
    assert {(method, path) for method, path, _ in asked} == {("GET", "/devices")}
    assert not any("refresh" in str(query) for _, _, query in asked)


async def test_each_kind_of_difference(compare: Compare) -> None:
    """Name, room, settings, repeater and links, with both values."""
    project = _project()
    switch = project["devices"][0]
    switch.update(name="Lampe alt", room="")
    switch["fields"].update(
        iNachlaufZeit=60, iLedFarbe=2, iViNET=300, iBetriebsart=3, iRepeater=1
    )
    switch["inbound"] = []
    switch["outbound"].append([BLIND, 0xF60301, 0])
    project["devices"][1]["fields"]["iFahrzeit100Prozent_10ms"] = 3300
    result = await compare(project)
    assert [item["name"] for item in result["items"]] == ["Lampe", "Rollo"]
    unknown_time = "The gateway does not say when it got this."
    changes = _by_name(result, "Lampe")["changes"]
    assert [c["name"] for c in changes if c["label"]] == ["Name", "Room"]
    keys = ("name", "file", "gateway", "reason")
    assert [tuple(c[k] for k in keys) for c in changes] == [
        ("Name", "Lampe alt", "Lampe", None),
        ("Room", None, "Bad", None),
        ("Operating mode", "Timer", "Toggle", None),
        ("Timer", "60.0 s", "300.0 s", None),
        ("LED colour", "Red", "Green", None),
        ("Routing", "0.3", "off", None),
        (
            "Button/sensor",
            None,
            f"Taster, {BUTTON} (F6-02-01, rocker B0BI, centralOn = false)",
            unknown_time,
        ),
        (
            "Receiver",
            f"Rollo, {BLIND} (F6-03-01, rocker A0AI)",
            None,
            unknown_time,
        ),
        ("Repeater", "level 1", "off", unknown_time),
    ]
    (change,) = _by_name(result, "Rollo")["changes"]
    assert (change["file"], change["gateway"]) == ("33.0 s", "25.42 s")


async def test_missing_devices_on_both_sides(compare: Compare) -> None:
    """The gateway itself is no device, even if a file lists it as one."""
    project = _project()
    del project["devices"][3]
    project["devices"] += [
        {"id": "0511A009", "name": "Neu", "room": "Küche", "fields": {}},
        {"id": "0511A00A", "name": " ", "room": "", "fields": {"iRepeater": 0}},
        {"id": EURID, "name": "Zentrale", "room": "", "fields": {}},
    ]
    result = await compare(project)
    assert [
        (i["name"], i["room"], i["where"], i["changes"]) for i in result["items"]
    ] == [
        ("0511A00A", None, "file", []),
        ("Melder", "Flur", "gateway", []),
        ("Neu", "Küche", "file", []),
    ]
    assert result["compared"] == 3
    assert EURID not in json.dumps(result)


async def test_an_older_value_of_the_gateway_is_pointed_out(
    compare: Compare, gateway: FakeGateway
) -> None:
    """What the gateway got before the date of the file can be outdated."""
    gateway.devices[1]["configuration"]["lastUpdateTime"] = BEFORE
    project = _project()
    project["devices"][1]["fields"]["iMaximaleHaltezeit_s"] = 36
    (change,) = _by_name(await compare(project), "Rollo")["changes"]
    assert change["name"] == "Maximum holding time"
    assert change["reason"].startswith("The gateway got this on 2026-09-0")


async def test_another_rocker_is_no_removed_link(compare: Compare) -> None:
    """The file has only a number for it, so it is shown as something to check."""
    project = _project()
    project["devices"][0]["inbound"] = [[BUTTON, 0xF60201, 0]]
    (change,) = _by_name(await compare(project), "Lampe")["changes"]
    assert change["name"] == "Rocker of Taster"
    assert (change["file"], change["gateway"]) == ("A0AI", "B0BI")
    assert "ConfigTool" in change["reason"]


async def test_a_button_linked_with_both_rockers(
    compare: Compare, gateway: FakeGateway
) -> None:
    """Equal links are paired first, whatever their order."""
    gateway.devices[0]["linkTables"]["inbound"] = [
        _link("00FEF0AA", "F6-02-01", "A0AI"),
        _link("00FEF0AA", "F6-02-01", "B0BI"),
    ]
    project = _project()
    rows = [["F0AA", 0xF60201, 1], ["F0AA", 0xF60201, 0]]
    project["devices"][0]["inbound"] = rows
    assert (await compare(project))["items"] == []
    # A number without a meaning says nothing about the rocker.
    rows[1][2] = 9
    assert (await compare(project))["items"] == []
    rows.reverse()
    rows[1][2] = 0
    assert (await compare(project))["items"] == []
    rows[0][2] = 3
    (change,) = _by_name(await compare(project), "Lampe")["changes"]
    assert change["name"] == "Rocker of a linked button"


async def test_unknown_addresses_are_cut_off(
    compare: Compare, gateway: FakeGateway
) -> None:
    """The ID of another gateway is its password."""
    project = _project()
    outbound = project["devices"][0]["outbound"]
    outbound[1] = ["77AA", 0xD20101, 0]
    result = await compare(project)
    changes = _by_name(result, "Lampe")["changes"]
    assert [(c["file"], c["gateway"]) for c in changes] == [
        ("unknown device (…77AA) (D2-01-01)", None),
        (None, "unknown device (…C0DE) (D2-01-01)"),
    ]
    assert OTHER_GATEWAY not in json.dumps(result)
    # The end of the ID of a device that only the gateway knows is enough.
    gateway.devices.append(device_object("0511B0B0", "D2-01-01", friendly_id="Extra"))
    outbound[1] = ["B0B0", 0xD20101, 0]
    changes = _by_name(await compare(project), "Lampe")["changes"]
    assert changes[0]["file"] == "Extra, 0511B0B0 (D2-01-01)"


async def test_units_and_unknown_numbers(
    compare: Compare, gateway: FakeGateway
) -> None:
    """Newer firmware uses other units; a code nobody has checked is not guessed."""
    gateway.devices[1]["configuration"] = _configuration(
        AFTER, routingTime=(30, "10ms"), ledColor=("all", None)
    )
    project = _project()
    fields = project["devices"][1]["fields"]
    fields.update(iViNET=300, iLedFarbe=3)
    fields["iRepeater"] = 7
    result = await compare(project)
    assert result["items"] == []
    assert "LED colour" in result["notes"][0]
    fields["iViNET"] = 0
    (change,) = _by_name(await compare(project), "Rollo")["changes"]
    assert (change["file"], change["gateway"]) == ("off", "30 10ms")
    parameters = gateway.devices[1]["configuration"]["parameters"]
    parameters[0]["value"] = 0
    assert (await compare(project))["items"] == []
    # A time in a unit nobody has seen yet is not taken for seconds.
    parameters[0].update(value=300, unit="ms")
    fields["iViNET"] = 300
    result = await compare(project)
    assert result["items"] == []
    assert "LED colour" in result["notes"][0]


async def test_what_the_gateway_has_not_stored(
    compare: Compare, gateway: FakeGateway
) -> None:
    """A gap is no difference, and what only the gateway holds is no gap."""
    del gateway.devices[1]["configuration"]
    del gateway.devices[1]["linkTables"]
    project = _project()
    del project["devices"][0]["inbound"]
    result = await compare(project)
    assert result["items"] == []
    assert [(i["name"], i["texts"]) for i in result["unknown"]] == [
        (
            "Rollo",
            [
                "settings: not stored on the gateway",
                "links to buttons and sensors: not stored on the gateway",
                "links to receivers: not stored on the gateway",
            ],
        )
    ]


async def test_notes_about_the_file(compare: Compare) -> None:
    """Another gateway, another format, planned and repeated devices."""
    project = _project()
    project.update(version="V02.00", gateways=[], unassigned=["Später", ""])
    project["devices"].append({**project["devices"][0], "name": "Doppelt"})
    result = await compare(project)
    assert result["items"] == []
    assert result["warnings"] == [
        (
            "This gateway is not in the project file. The file probably belongs to "
            "another gateway. Check that you chose the right file."
        ),
        (
            "The file comes from a ConfigTool version whose format this page does not "
            "know yet. The comparison may be incomplete."
        ),
    ]
    assert result["notes"][:2] == [
        "Planned in the file, but without a device ID and so not compared: ?, Später",
        "More than once in the file, only the first one was compared: Lampe",
    ]


async def test_endings_that_fit_more_than_one_device(
    compare: Compare, gateway: FakeGateway
) -> None:
    """A cut-off address is matched by profile and never guessed or completed."""
    tables = gateway.devices[0]["linkTables"]
    tables["inbound"] = [
        _link("00FEF0AA", "F6-02-01", "A0AI"),
        _link("01FEF0AA", "F6-02-01", "A0AI"),
    ]
    project = _project()
    switch = project["devices"][0]
    switch["inbound"] = [["F0AA", 0xF60201, 0]] * 2
    assert (await compare(project))["items"] == []
    # Not the device of the file with this ending: the page would send it in full.
    switch["outbound"].append(["A002", 0xD20101, 0])
    (change,) = _by_name(await compare(project), "Lampe")["changes"]
    assert change["file"] == "unknown device (…A002) (D2-01-01)"
    # Another gateway with the profile of a button is not shown in full either.
    del switch["outbound"][-1]
    switch["inbound"] = [["C0DE", 0xF60201, 1]]
    tables["inbound"] = [_link(OTHER_GATEWAY, "D2-01-01")]
    result = await compare(project)
    assert len(_by_name(result, "Lampe")["changes"]) == 2
    assert OTHER_GATEWAY not in json.dumps(result)


def _with(change: Callable[[dict[str, Any]], object]) -> dict[str, Any]:
    project = _project()
    change(project)
    return project


@pytest.mark.parametrize(
    "project",
    [
        None,
        [],
        _with(lambda p: p.update(devices=[])),
        _with(lambda p: p.update(devices=p["devices"] * 501)),
        _with(lambda p: p.update(modified="yesterday")),
        _with(lambda p: p.update(modified="2026-10-30T08:00:00")),
        _with(lambda p: p.update(modified="2026-13-30T08:00:00Z")),
        _with(lambda p: p.update(gateways=[EURID])),
        _with(lambda p: p.update(secret="SECRET")),
        _with(lambda p: p["devices"][0].update(name="x" * 201)),
        _with(lambda p: p["devices"][0].update(id="../x")),
        _with(lambda p: p["devices"][0].update(id=SWITCH + "\n")),
        _with(lambda p: p["devices"][0].update(strPSK="SECRET")),
        _with(lambda p: p["devices"][0]["fields"].update(u32SecurityCode=1)),
        _with(lambda p: p["devices"][0]["fields"].update(iNachlaufZeit=-1)),
        _with(lambda p: p["devices"][0]["fields"].update(iNachlaufZeit="1")),
        _with(lambda p: p["devices"][0].update(inbound=[[BUTTON, 1]])),
        _with(lambda p: p["devices"][0].update(inbound=[["", 1, 1]])),
        _with(lambda p: p["devices"][0].update(inbound=[[BUTTON, 1, 1]] * 257)),
    ],
)
async def test_anything_else_is_refused_without_repeating_it(
    compare: Compare, project: Any, caplog: pytest.LogCaptureFixture
) -> None:
    """The message and the log hold nothing of what was sent."""
    with pytest.raises(JobError) as error:
        await compare(project)
    assert str(error.value) == "The project file could not be read."
    assert "SECRET" not in caplog.text


async def test_the_gateway_has_to_be_there(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """A wrong entry, a gateway without an ID and one that does not answer."""
    entry = await setup_bridge(hass, gateway)
    manager = BackupManager(hass)
    set_language("en")
    with pytest.raises(JobError, match="not connected"):
        await async_compare_project(manager, "x", _project())
    gateway.status["/devices"] = 500
    with pytest.raises(JobError):
        await async_compare_project(manager, entry.entry_id, _project())
    del gateway.status["/devices"]
    gateway.responses["/devices"] = {"header": {"httpStatus": 200}, "devices": {}}
    with pytest.raises(JobError, match="no device list"):
        await async_compare_project(manager, entry.entry_id, _project())
    del gateway.responses["/devices"]
    hass.config_entries.async_update_entry(entry, data={**entry.data, "eag_id": ""})
    with pytest.raises(JobError, match="not connected"):
        await async_compare_project(manager, entry.entry_id, _project())


async def test_the_command_is_for_administrators(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """What was sent is checked by the handler, so no error quotes it."""
    gateway.devices = _devices()
    entry = await setup_bridge(hass, gateway)
    hass.http = MagicMock()
    async_register_api(hass, BackupManager(hass))
    handler, schema = hass.data["websocket_api"][f"{PREFIX}/project_compare"]
    message = {
        "id": 1,
        "type": f"{PREFIX}/project_compare",
        "entry_id": entry.entry_id,
        "project": deepcopy(_project()),
    }
    connection = MagicMock(user=SimpleNamespace(is_admin=True))
    handler(hass, connection, schema(message))
    await wait_until(lambda: connection.send_result.called)
    assert connection.send_result.call_args.args[1]["compared"] == 4
    handler(hass, connection, schema({**message, "project": {"key": "SECRET"}}))
    await wait_until(lambda: connection.send_error.called)
    connection.send_error.assert_called_with(
        1, "backup_error", "The project file could not be read."
    )
    connection.user.is_admin = False
    with pytest.raises(Exception, match="Unauthorized"):
        handler(hass, connection, schema(message))


def test_the_page_takes_only_what_is_compared() -> None:
    """Both sides name the same fields, and none of them holds a key."""
    listed = re.search(r"const FIELDS = \[(.*?)\];", SCRIPT, re.DOTALL)
    sent = re.search(r"const SENT = \{(.*?)\};", SCRIPT)
    assert listed
    assert sent
    names = re.findall(r'"(\w+)"', listed[1] + sent[1])
    assert sorted(names) == sorted((*FIELDS, REPEATER_FIELD))
    for secret in ("SecurityCode", "PSK", "NfcPin", "ProduktKey", "OutBroadcast"):
        assert secret not in SCRIPT
    for leak in ("console.", "localStorage", "sessionStorage", "fetch(", "innerHTML"):
        assert leak not in SCRIPT


@pytest.mark.parametrize("serial", ["0", "unknown", "SN-2026-0042"])
async def test_a_placeholder_as_serial_number_garbles_nothing(
    hass: HomeAssistant, gateway: FakeGateway, serial: str
) -> None:
    """Only what looks like a serial number is hidden in the answer."""
    gateway.devices = _devices()
    entry = await setup_bridge(hass, gateway)
    entry.runtime_data.coordinator.gateway_info["serialNumber"] = serial
    set_language("en")
    project = _project()
    project["devices"][0]["name"] = f"Lampe {serial}"
    result = await async_compare_project(BackupManager(hass), entry.entry_id, project)
    assert result["modified"].startswith("2026-10-30")
    assert set(result) == {
        "modified",
        "compared",
        "items",
        "unknown",
        "warnings",
        "notes",
    }
    (change,) = _by_name(result, "Lampe")["changes"]
    assert (serial in change["file"]) == (serial != "SN-2026-0042")
