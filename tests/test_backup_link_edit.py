"""Wall switches and sensors are linked directly to actuators on the page."""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from types import MappingProxyType
from typing import Any

import pytest
from homeassistant.auth.models import User
from homeassistant.config_entries import SOURCE_IGNORE, ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from custom_components.opus_greennet.config_backup import (
    PAGE_FILES,
    PANEL_FILE,
    gateway_restore,
)
from custom_components.opus_greennet.config_backup.link_edit import (
    ROLES,
    Output,
    async_choice,
    async_receivers,
    keeps_receivers,
    read_rules,
    rocker_settings,
)
from custom_components.opus_greennet.config_backup.manager import (
    BackupManager,
    JobError,
)
from custom_components.opus_greennet.const import CONF_FIND_EXCLUDED
from custom_components.opus_greennet.coordinator import OpusGreenNetCoordinator
from tests.fake_gateway import EURID, FakeGateway, device_object
from tests.ha_helpers import setup_bridge
from tests.test_backup_api import Login, login, manager
from tests.test_config_backup import PASSWORD, _finish, _writes, admin

__all__ = ["admin", "login", "manager"]

LAMP, SOCKET, DOUBLE, BLIND = "0511B001", "0511B002", "0511B003", "0511C001"
MOTION, KNOWN_BUTTON = "0511E001", "0511D001"
# In link tables only: the gateway does not know these two itself.
HALL, FOREIGN = "FEF00001", "FEF00002"
NEW = "FEF0ABCD"
SWITCHES = ["F6-02-01", "F6-03-01", "F6-05-02"]
CENTRAL = ["centralOn", "centralOff"]
SENSOR = ["illuminationThreshold", "smartMotionSensor"]

FRONTEND = (
    Path(__file__).parents[1] / "custom_components/opus_greennet/config_backup/frontend"
)

type Setup = tuple[BackupManager, ConfigEntry]


def test_page_has_what_linking_calls() -> None:
    """The view only calls methods of the page that exist."""
    view = (FRONTEND / "opus-link-edit.js").read_text(encoding="utf-8")
    page = "".join(
        file.read_text(encoding="utf-8") for file in (*PAGE_FILES, PANEL_FILE)
    )
    methods = set(re.findall(r"^  (?:async )?(_\w+)\(", page, re.MULTILINE))
    called = set(re.findall(r"\bpage\.(_\w+)\(", view))
    assert called
    assert called <= methods


def _link(
    sender: str, rocker: str = "A0AI", eep: str = "F6-02-01", **parameters: Any
) -> dict[str, Any]:
    rows = [{"key": key, "value": value} for key, value in parameters.items()]
    return {
        "deviceId": sender,
        "eep": eep,
        "parameters": [{"key": "rocker", "value": rocker}, *rows],
    }


def _rules(
    roles: list[str], eeps: list[str], *, channels: int = 1, size: int = 14
) -> dict[str, Any]:
    """Return what a device accepts, in the form firmware 1.21.30 answers."""
    keys: list[dict[str, Any]] = [
        {"key": role, "values": [{"value": "true"}, {"value": "false"}]}
        for role in roles
    ]
    rockers = [{"value": name} for name in ("A0AI", "B0BI", "C0CI", "D0DI", "all")]
    keys.append({"key": "rocker", "values": rockers})
    if channels > 1:
        keys.append(
            {
                "key": "channel",
                "values": [{"range": {"min": 0, "max": channels - 1, "step": 1}}],
            }
        )
    return {
        "header": {"httpStatus": 200, "content": "linkTablesMetadata"},
        "linkTablesMetadata": {
            "inbound": {
                "linkTableSupported": True,
                "maxSize": size,
                "supportedEeps": eeps,
                "parameters": keys,
            }
        },
    }


SETTINGS = {
    "illuminationThreshold": (80, "lx", 0, 1500),
    "timer": (300, "s", 60, 7200),
    "timerLong": (3600, "s", 60, 18000),
    "switchOffWarning": (30, "s", 0, 45),
}
CHANNELS = ["channel1", "channel2", "channelsAll", "inactive"]
CHOICES = {
    "operationMode": ("toggle", ["bottomOn", "timer", "toggle", "topOn"]),
    # As a single switch reports a rocker that is linked to no output.
    "functionRockerA": (0, CHANNELS),
    "functionRockerB": ("channel1", CHANNELS),
}


def _with_settings(gateway: FakeGateway, device_id: str) -> None:
    """Let an actuator have the settings a motion detector goes by."""
    _device(gateway, device_id)["configuration"] = {
        "parameters": [
            {"key": key, "value": value, "unit": unit}
            for key, (value, unit, _, _) in SETTINGS.items()
        ]
        + [{"key": key, "value": value} for key, (value, _) in CHOICES.items()]
    }
    gateway.responses[f"/devices/{device_id}/parameters"] = {
        "header": {"httpStatus": 200, "content": "parameters"},
        "parameters": [
            {"key": key, "values": [{"range": {"min": low, "max": high, "step": 1}}]}
            for key, (_, _, low, high) in SETTINGS.items()
        ]
        + [
            {"key": key, "values": [{"value": value} for value in values]}
            for key, (_, values) in CHOICES.items()
        ],
    }


def _stored(gateway: FakeGateway, device_id: str) -> dict[str, Any]:
    parameters = _device(gateway, device_id)["configuration"]["parameters"]
    return {parameter["key"]: parameter["value"] for parameter in parameters}


def _actuator(
    device_id: str, eep: str, name: str, *links: dict[str, Any], **fields: Any
) -> dict[str, Any]:
    return device_object(
        device_id,
        eep,
        friendly_id=name,
        location="Flur",
        remanCode="DEADBEEF",
        linkTables={"inbound": list(links), "outbound": [{"deviceId": EURID}]},
        **fields,
    )


@pytest.fixture
async def setup(
    hass: HomeAssistant, gateway: FakeGateway, german_backup_texts: None
) -> Setup:
    """Two switches, one with two channels, a blind and some senders."""
    gateway.devices = [
        _actuator(LAMP, "D2-01-01", "Lampe", _link(HALL, centralOn="false")),
        _actuator(SOCKET, "D2-01-01", "Steckdose"),
        _actuator(
            DOUBLE,
            "D2-01-11",
            "Doppelt",
            _link(HALL, channel=0),
            _link(FOREIGN, "B0BI"),
        ),
        _actuator(BLIND, "D2-05-02", "Rollo", _link(FOREIGN)),
        device_object(MOTION, "A5-07-01", friendly_id="Bewegung Flur"),
        device_object(KNOWN_BUTTON, "F6-02-01", friendly_id="Taster Bad"),
    ]
    motion = [*SWITCHES, "A5-07-01"]
    for key, rules in {
        LAMP: _rules([*CENTRAL, *SENSOR], motion),
        SOCKET: _rules([*CENTRAL, *SENSOR], motion),
        DOUBLE: _rules([*CENTRAL, *SENSOR], motion, channels=2),
        BLIND: _rules(["centralUp", "centralDown"], SWITCHES),
    }.items():
        gateway.responses[_rules_path(key)] = rules
    entry = await setup_bridge(hass, gateway)
    jobs = BackupManager(hass)
    await jobs.async_key_set(PASSWORD)
    gateway.requests.clear()
    return jobs, entry


def _rules_path(device_id: str) -> str:
    return f"/devices/{device_id}/linkTablesMetadata"


def _tables(device_id: str) -> str:
    return f"/devices/{device_id}/linkTables"


def _device(gateway: FakeGateway, device_id: str) -> dict[str, Any]:
    (device,) = [d for d in gateway.devices if d["deviceId"] == device_id]
    return device


def _inbound(gateway: FakeGateway, device_id: str) -> list[dict[str, Any]]:
    """Return the links as sender, profile and everything that is not off."""
    return [
        {
            "deviceId": link["deviceId"],
            "eep": link["eep"],
            **{
                p["key"]: p["value"]
                for p in link["parameters"]
                if p["value"] != "false"
            },
        }
        for link in _device(gateway, device_id)["linkTables"]["inbound"]
    ]


async def _result(jobs: BackupManager) -> dict[str, Any]:
    job = await _finish(jobs)
    assert job["state"] == "done", job
    result = job["result"]
    assert isinstance(result, dict)
    return result


async def _check(setup: Setup, sender: str | None = None, **fields: Any) -> Any:
    """Check a choice; the sender is given by its key on the page."""
    jobs, entry = setup
    chosen: dict[str, Any] = {
        "address": None if sender else NEW,
        "rocker": "A0AI",
        "roles": [],
        "add": [],
        "remove": [],
        **fields,
    }
    check_id = jobs.async_link_check(entry.entry_id, sender=sender, **chosen)
    return check_id, await _result(jobs)


async def _write(jobs: BackupManager, check_id: str) -> dict[str, Any]:
    jobs.async_gateway_restore(check_id)
    return await _result(jobs)


def _key(setup: Setup, ending: str) -> str:
    """Return the key the page has for a sender the gateway does not know."""
    jobs, entry = setup
    (found,) = [
        sender["key"]
        for sender in jobs.async_link_choice(entry.entry_id)["senders"]
        if sender["id"].endswith(ending[-4:])
    ]
    assert isinstance(found, str)
    return found


async def test_the_choice_names_senders_outputs_and_links(
    hass: HomeAssistant, gateway: FakeGateway, setup: Setup
) -> None:
    """It comes from what is known, without any request to the gateway."""
    jobs, entry = setup
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, CONF_FIND_EXCLUDED: [f"{DOUBLE}_1"]}
    )
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    (entity,) = [
        item
        for item in er.async_entries_for_config_entry(registry, entry.entry_id)
        if item.unique_id == f"{EURID}_{DOUBLE}_ch0"
    ]
    registry.async_update_entity(entity.entity_id, name="Terrasse")
    _device(gateway, SOCKET)["readOnly"] = True
    await entry.runtime_data.coordinator.async_read_device_list()
    gateway.requests.clear()
    choice = jobs.async_link_choice(entry.entry_id)
    assert gateway.requests == []
    # A sender the gateway does not know is only shown with the end of its address.
    assert HALL not in json.dumps(choice) and "DEADBEEF" not in json.dumps(choice)

    senders = {
        sender["name"] or sender["id"][-4:]: sender for sender in choice["senders"]
    }
    assert {"Bewegung Flur", "Taster Bad", HALL[-4:], FOREIGN[-4:]} <= set(senders)
    assert senders["Taster Bad"]["buttons"] and not senders["Bewegung Flur"]["buttons"]
    assert senders["Bewegung Flur"]["kind"] == "motion"

    outputs = {(o["key"], o["channel"]): o for o in choice["outputs"]}
    assert set(outputs) == {
        (LAMP, None),
        (SOCKET, None),
        (DOUBLE, 1),
        (DOUBLE, 2),
        (BLIND, None),
    }
    assert [key for key, o in outputs.items() if not o["writable"]] == [(SOCKET, None)]
    assert [key for key, o in outputs.items() if o["excluded"]] == [(DOUBLE, 2)]
    assert outputs[DOUBLE, 1]["output"] == "Terrasse"
    assert outputs[DOUBLE, 2]["output"] is None
    assert "A5-07-01" in outputs[LAMP, None]["eeps"]
    assert "A5-07-01" not in outputs[BLIND, None]["eeps"]

    hall = senders[HALL[-4:]]["key"]
    assert [link for link in choice["links"] if link["source"] == hall] == [
        {"source": hall, "target": LAMP, "rocker": "A", "channel": None, "roles": []},
        {"source": hall, "target": DOUBLE, "rocker": "A", "channel": 1, "roles": []},
    ]


async def test_a_new_link_is_checked_written_and_undone(
    gateway: FakeGateway, setup: Setup
) -> None:
    """What was there stays, and an undo takes only the new link away."""
    jobs, entry = setup
    before = json.loads(json.dumps(gateway.devices))
    check_id, check = await _check(setup, add=[Output(LAMP, None)])
    (device,) = check["devices"]
    assert device["changes"] and not device["manual"] and not device["errors"]
    assert _writes(gateway) == [] and gateway.devices == before

    result = await _write(jobs, check_id)
    assert jobs.job is not None and jobs.job["kind"] == "link_restore"
    assert _writes(gateway) == [("PUT", _tables(LAMP))]
    (sent,) = gateway.requests_to("PUT", _tables(LAMP))
    assert set(sent["linkTables"]) == {"inbound"}
    assert _inbound(gateway, LAMP) == [
        {"deviceId": HALL, "eep": "F6-02-01", "rocker": "A0AI"},
        {"deviceId": NEW, "eep": "F6-02-01", "rocker": "A0AI"},
    ]
    # Every function is named: the gateway sets to 0 what is left out.
    new = _device(gateway, LAMP)["linkTables"]["inbound"][1]
    assert {p["key"]: p["value"] for p in new["parameters"]} == {
        "rocker": "A0AI",
        **dict.fromkeys([*CENTRAL, *SENSOR], "false"),
    }
    choice = jobs.async_link_choice(entry.entry_id)
    assert len([k for k in choice["links"] if k["target"] == LAMP]) == 2

    undo_id = result["undo_id"]
    undo_check = jobs.async_gateway_check(entry.entry_id, undo_id, PASSWORD, [LAMP])
    await _result(jobs)
    await _write(jobs, undo_check)
    assert _inbound(gateway, LAMP) == [
        {"deviceId": HALL, "eep": "F6-02-01", "rocker": "A0AI"}
    ]


async def test_the_undo_of_another_function_leaves_nothing_open(
    gateway: FakeGateway, setup: Setup
) -> None:
    """The function from before is back, so there is nothing to do by hand."""
    jobs, entry = setup
    before = _inbound(gateway, LAMP)
    check_id, _ = await _check(
        setup, _key(setup, HALL), roles=["centralOff"], add=[Output(LAMP, None)]
    )
    undo_id = (await _write(jobs, check_id))["undo_id"]
    assert _inbound(gateway, LAMP) != before

    for changes in (2, 0):
        # The second time everything is as it was.
        undo_check = jobs.async_gateway_check(entry.entry_id, undo_id, PASSWORD, [LAMP])
        (device,) = (await _result(jobs))["devices"]
        assert len(device["changes"]) == changes
        assert not device["manual"] and not device["open"]
        if changes:
            (device,) = (await _write(jobs, undo_check))["devices"]
            assert not device["errors"] and not device["open"] and not device["manual"]
            assert _inbound(gateway, LAMP) == before


async def test_all_off_for_several_devices_at_once(
    gateway: FakeGateway, setup: Setup
) -> None:
    """One rocker, three outputs, two of them on the same device."""
    jobs, _ = setup
    outputs = [Output(LAMP, None), Output(DOUBLE, 0), Output(DOUBLE, 1)]
    check_id, check = await _check(
        setup, rocker="B0BI", roles=["centralOff"], add=outputs
    )
    assert [d["id"] for d in check["devices"]] == [LAMP, DOUBLE]
    await _write(jobs, check_id)
    wanted = {
        "deviceId": NEW,
        "eep": "F6-02-01",
        "rocker": "B0BI",
        "centralOff": "true",
    }
    assert _inbound(gateway, LAMP)[1:] == [wanted]
    assert _inbound(gateway, DOUBLE)[2:] == [
        {**wanted, "channel": 0},
        {**wanted, "channel": 1},
    ]
    # The same choice again changes nothing.
    _, check = await _check(setup, rocker="B0BI", roles=["centralOff"], add=outputs)
    assert not any(d["changes"] or d["errors"] for d in check["devices"])


async def test_another_function_replaces_the_link(
    gateway: FakeGateway, setup: Setup
) -> None:
    """The rocker does not end up with both functions."""
    jobs, _ = setup
    check_id, check = await _check(
        setup, _key(setup, HALL), roles=["centralOn"], add=[Output(LAMP, None)]
    )
    assert len(check["devices"][0]["changes"]) == 2
    await _write(jobs, check_id)
    assert _inbound(gateway, LAMP) == [
        {
            "deviceId": HALL,
            "eep": "F6-02-01",
            "rocker": "A0AI",
            "centralOn": "true",
        }
    ]


async def test_a_link_is_removed_but_never_the_last_one(
    gateway: FakeGateway, setup: Setup
) -> None:
    """The page writes no empty list and says so."""
    jobs, _ = setup
    hall = _key(setup, HALL)
    check_id, check = await _check(
        setup, hall, remove=[Output(LAMP, None), Output(DOUBLE, 0)]
    )
    last, double = check["devices"]
    assert not last["changes"] and last["manual"]
    assert len(double["changes"]) == 1 and not double["manual"]
    # Nothing has to be asked about what a device accepts.
    assert gateway.requests_to("GET", _rules_path(DOUBLE)) == []
    await _write(jobs, check_id)
    assert _writes(gateway) == [("PUT", _tables(DOUBLE))]
    assert [link["deviceId"] for link in _inbound(gateway, DOUBLE)] == [FOREIGN]
    assert len(_inbound(gateway, LAMP)) == 1


async def test_the_first_link_comes_with_a_warning(
    gateway: FakeGateway, setup: Setup
) -> None:
    """It cannot be taken back completely, so this is said before writing."""
    jobs, _ = setup
    check_id, check = await _check(setup, add=[Output(LAMP, None)])
    assert check["devices"][0]["first_link"] is False
    jobs.async_gateway_restore(check_id)
    assert any("rückgängig" in line for line in (await _finish(jobs))["lines"])
    check_id, check = await _check(setup, add=[Output(SOCKET, None)])
    (device,) = check["devices"]
    assert device["changes"] and not device["manual"]
    assert len(device["notes"]) == 1 and "erste Verknüpfung" in device["notes"][0]
    # The question before writing must not promise an undo then.
    assert device["first_link"] is True
    jobs.async_gateway_restore(check_id)
    log = (await _finish(jobs))["lines"]
    assert any("Stand ist gesichert." in line for line in log)
    assert not any("rückgängig" in line for line in log)
    assert len(_inbound(gateway, SOCKET)) == 1


async def test_a_motion_detector_has_no_rocker(
    gateway: FakeGateway, setup: Setup
) -> None:
    """Only one sensor of a device can decide on the brightness."""
    jobs, _ = setup
    check_id, _ = await _check(
        setup, MOTION, rocker=None, roles=SENSOR, add=[Output(LAMP, None)]
    )
    await _write(jobs, check_id)
    assert _inbound(gateway, LAMP)[1] == {
        "deviceId": MOTION,
        "eep": "A5-07-01",
        **dict.fromkeys(SENSOR, "true"),
    }
    _, check = await _check(setup, roles=[SENSOR[0]], add=[Output(LAMP, None)])
    (device,) = check["devices"]
    assert not device["changes"] and "dunkel genug" in device["manual"][0]
    # A blind has no use for a motion detector.
    _, check = await _check(setup, MOTION, rocker=None, add=[Output(BLIND, None)])
    assert check["devices"][0]["errors"]


async def test_a_motion_link_can_bring_its_brightness_and_time(
    gateway: FakeGateway, setup: Setup
) -> None:
    """Both are written with the link, only where wanted, and an undo sets them back."""
    jobs, entry = setup
    for device_id in (LAMP, SOCKET):
        _with_settings(gateway, device_id)
    await entry.runtime_data.coordinator.async_read_device_list()
    outputs = {o["key"]: o for o in jobs.async_link_choice(entry.entry_id)["outputs"]}
    assert outputs[LAMP]["settings"] == {
        "illuminationThreshold": 80,
        "timer": 300,
        "switchOffWarning": 30,
        "operationMode": "toggle",
    }
    assert (outputs[LAMP]["switch"], outputs[LAMP]["own_rocker"]) == (True, "on")
    assert outputs[BLIND]["settings"] == {} and outputs[BLIND]["own_rocker"] is None

    before = _stored(gateway, LAMP)
    wanted = {"illuminationThreshold": 40, "timer": 120}
    check_id, check = await _check(
        setup,
        MOTION,
        rocker=None,
        roles=SENSOR,
        add=[Output(LAMP, None), Output(SOCKET, None)],
        settings=wanted,
        tune=[LAMP],
    )
    lamp, socket = check["devices"]
    assert len(lamp["changes"]) == 3 and not lamp["manual"] and not lamp["errors"]
    assert len(socket["changes"]) == 1
    assert _stored(gateway, LAMP) == before
    result = await _write(jobs, check_id)
    assert not any(device["errors"] for device in result["devices"])
    assert _stored(gateway, LAMP) == {**before, **wanted}
    assert _stored(gateway, SOCKET) == before
    assert len(_inbound(gateway, LAMP)) == 2

    undo_check = jobs.async_gateway_check(
        entry.entry_id, result["undo_id"], PASSWORD, [LAMP]
    )
    await _result(jobs)
    await _write(jobs, undo_check)
    assert _stored(gateway, LAMP) == before
    assert len(_inbound(gateway, LAMP)) == 1


async def test_the_time_of_a_linked_device_can_be_changed_alone(
    gateway: FakeGateway, setup: Setup
) -> None:
    """The links stay untouched, and a time above the long one is left to the user."""
    jobs, _ = setup
    _with_settings(gateway, LAMP)
    chosen: dict[str, Any] = {"rocker": None, "roles": SENSOR, "tune": [LAMP]}
    check_id, check = await _check(setup, MOTION, settings={"timer": 600}, **chosen)
    (device,) = check["devices"]
    assert len(device["changes"]) == 1 and not device["manual"]
    await _write(jobs, check_id)
    assert _stored(gateway, LAMP)["timer"] == 600
    assert not gateway.requests_to("PUT", _tables(LAMP))

    _, check = await _check(setup, MOTION, settings={"timer": 7200}, **chosen)
    (device,) = check["devices"]
    assert not device["changes"] and device["manual"]


async def test_a_switch_can_go_off_by_itself_and_let_go_of_its_rocker(
    gateway: FakeGateway, setup: Setup
) -> None:
    """The mode, the warning and the own rocker come with a link and are undone."""
    jobs, entry = setup
    _with_settings(gateway, LAMP)
    before = _stored(gateway, LAMP)
    wanted = {"operationMode": "timer", "timer": 120, "switchOffWarning": 10}
    lamp = Output(LAMP, None)
    check_id, check = await _check(
        setup, add=[lamp], settings=wanted, tune=[LAMP], uncouple=[lamp]
    )
    (device,) = check["devices"]
    assert len(device["changes"]) == 5 and not device["manual"]
    result = await _write(jobs, check_id)
    after = {**before, **wanted, "functionRockerB": "inactive"}
    assert _stored(gateway, LAMP) == after

    # The rocker alone, there and back; doing it twice changes nothing.
    _, check = await _check(setup, uncouple=[lamp])
    assert not check["devices"][0]["changes"]
    check_id, _ = await _check(setup, couple=[lamp])
    await _write(jobs, check_id)
    assert _stored(gateway, LAMP) == {**after, "functionRockerB": "channel1"}

    undo_check = jobs.async_gateway_check(
        entry.entry_id, result["undo_id"], PASSWORD, [LAMP]
    )
    await _result(jobs)
    await _write(jobs, undo_check)
    assert _stored(gateway, LAMP) == before


@pytest.mark.parametrize("fails", ["write", "read"])
async def test_the_own_rocker_stays_until_the_link_is_there(
    gateway: FakeGateway, setup: Setup, monkeypatch: pytest.MonkeyPatch, fails: str
) -> None:
    """Otherwise the lamp could not be switched at the wall any more."""
    jobs, _ = setup
    _with_settings(gateway, LAMP)
    before = _stored(gateway, LAMP)
    lamp = Output(LAMP, None)
    check_id, check = await _check(setup, add=[lamp], uncouple=[lamp])
    assert len(check["devices"][0]["changes"]) == 2

    async def refused(*_: Any, **__: Any) -> None:
        raise HomeAssistantError("busy")

    if fails == "write":
        monkeypatch.setattr(
            OpusGreenNetCoordinator, "async_set_device_link_tables", refused
        )
    else:
        monkeypatch.setattr(gateway_restore, "_links_readable", _unreadable)
    (device,) = (await _write(jobs, check_id))["devices"]
    assert _stored(gateway, LAMP) == before
    assert any(
        "Einstellungen wurden nicht gesendet" in line for line in device["errors"]
    )
    assert not device["changes"]


async def _unreadable(*_: Any) -> bool:
    return False


@pytest.mark.parametrize("trouble", ["once", "status"])
async def test_a_shortened_list_is_not_written_back(
    gateway: FakeGateway, setup: Setup, trouble: str
) -> None:
    """The gateway replaces a list it gets, so what is left out would be lost."""
    before = copy.deepcopy(gateway.devices)
    path = f"GET {_tables(DOUBLE)}"
    tables = _device(gateway, DOUBLE)["linkTables"]
    gateway.responses[path] = {
        "header": {"httpStatus": 200, "content": "linkTables"},
        "linkTables": {**tables, "inbound": tables["inbound"][:1]},
    }

    async def on_request(method: str, target: str, body: Any) -> None:
        if target != f"/devices/{DOUBLE}":
            return
        if trouble == "once":
            gateway.responses.pop(path, None)
        elif trouble == "status":
            gateway.status[f"GET {target}"] = 502

    gateway.on_request = on_request
    jobs, _ = setup
    check_id, check = await _check(setup, add=[Output(DOUBLE, 0), Output(LAMP, None)])
    (device,) = [d for d in check["devices"] if d["id"] == DOUBLE]
    assert device["open"] and not device["changes"]
    await _write(jobs, check_id)
    assert _writes(gateway) == [("PUT", _tables(LAMP))]
    assert _device(gateway, DOUBLE) == before[2]

    # Later the whole list arrives.
    gateway.on_request = None
    gateway.responses.pop(path, None)
    gateway.status.clear()
    check_id, _ = await _check(setup, add=[Output(DOUBLE, 0)])
    await _write(jobs, check_id)
    assert len(_inbound(gateway, DOUBLE)) == 3


def _answers_inbound(
    gateway: FakeGateway, device_id: str, links: list[dict[str, Any]], **other: Any
) -> None:
    """Let the device itself answer something else than the gateway has stored."""
    gateway.responses[f"GET {_tables(device_id)}"] = {
        "header": {"httpStatus": 200, "content": "linkTables"},
        "linkTables": {"inbound": links, **other},
    }


async def test_links_only_the_gateway_lists_are_named_and_do_not_block(
    gateway: FakeGateway, setup: Setup
) -> None:
    """A device that was reset holds less than the gateway has stored."""
    jobs, _ = setup
    tables = _device(gateway, DOUBLE)["linkTables"]
    stays, gone = tables["inbound"]
    _answers_inbound(gateway, DOUBLE, [stays], outbound=tables["outbound"])
    check_id, check = await _check(setup, add=[Output(DOUBLE, 0)])
    (device,) = check["devices"]
    assert device["changes"] and not device["open"]
    (note,) = device["notes"]
    assert gone["deviceId"] in note and stays["deviceId"] not in note
    # One more request for it, not any number.
    reads = [p for m, p, _ in gateway.requests if (m, p) == ("GET", _tables(DOUBLE))]
    assert len(reads) == 2
    (device,) = (await _write(jobs, check_id))["devices"]
    (sent,) = [body for method, _, body in gateway.requests if method == "PUT"]
    senders = [link["deviceId"] for link in sent["linkTables"]["inbound"]]
    assert senders == [stays["deviceId"], NEW]


@pytest.mark.parametrize("late", [False, True])
async def test_a_link_listed_after_the_check_is_not_lost(
    gateway: FakeGateway, setup: Setup, late: bool
) -> None:
    """Nobody was told about it, so nothing is written."""
    jobs, _ = setup
    tables = copy.deepcopy(_device(gateway, DOUBLE)["linkTables"])
    _answers_inbound(gateway, DOUBLE, tables["inbound"], outbound=tables["outbound"])
    check_id, check = await _check(setup, add=[Output(DOUBLE, 0)])
    assert not check["devices"][0]["notes"]
    another = _link("FEF00009")
    reads = 0

    async def on_request(method: str, path: str, body: Any) -> None:
        nonlocal reads
        if (method, path) != ("GET", _tables(DOUBLE)):
            return
        reads += 1
        if reads == 1 + late:
            _device(gateway, DOUBLE)["linkTables"]["inbound"].append(another)

    gateway.on_request = on_request
    (device,) = (await _write(jobs, check_id))["devices"]
    assert device["errors"] and not device["changes"]
    assert _writes(gateway) == []
    assert another in _device(gateway, DOUBLE)["linkTables"]["inbound"]


async def test_a_list_that_is_not_sent_does_not_matter(
    gateway: FakeGateway, setup: Setup
) -> None:
    """The gateway keeps a list it does not get."""
    jobs, _ = setup
    before = copy.deepcopy(_device(gateway, DOUBLE)["linkTables"])
    _answers_inbound(gateway, DOUBLE, before["inbound"])
    check_id, check = await _check(setup, add=[Output(DOUBLE, 0)])
    (device,) = check["devices"]
    assert device["changes"] and not device["open"] and not device["notes"]
    gateway.responses.clear()
    _answers_inbound(gateway, DOUBLE, before["inbound"])
    await _write(jobs, check_id)
    after = _device(gateway, DOUBLE)["linkTables"]
    assert after["outbound"] == before["outbound"] and len(after["inbound"]) == 3


async def test_an_undo_removes_the_link_if_another_setting_is_refused(
    gateway: FakeGateway, setup: Setup
) -> None:
    """Only the own rocker has to be back before the link goes."""
    jobs, entry = setup
    _with_settings(gateway, LAMP)
    await entry.runtime_data.coordinator.async_read_device_list()
    check_id, check = await _check(
        setup,
        MOTION,
        rocker=None,
        add=[Output(LAMP, None)],
        settings={"timer": 600},
        tune=[LAMP],
    )
    assert len(check["devices"][0]["changes"]) == 2
    done = await _write(jobs, check_id)
    assert MOTION in str(_inbound(gateway, LAMP))
    gateway.status[f"PUT /devices/{LAMP}/configuration"] = 400
    undo = jobs.async_gateway_check(entry.entry_id, done["undo_id"], PASSWORD, [LAMP])
    await _result(jobs)
    (device,) = (await _write(jobs, undo))["devices"]
    assert device["errors"] and MOTION not in str(_inbound(gateway, LAMP))


async def test_what_the_gateway_lists_right_after_is_enough(
    gateway: FakeGateway, setup: Setup
) -> None:
    """A link removed elsewhere may be gone from its own list a moment later."""
    jobs, _ = setup
    tables = _device(gateway, DOUBLE)["linkTables"]
    removed = tables["inbound"].pop()
    fresh = copy.deepcopy(_device(gateway, DOUBLE))
    stale = copy.deepcopy(fresh)
    stale["linkTables"]["inbound"].append(removed)
    path = f"GET /devices/{DOUBLE}"
    seen = 0

    async def on_request(method: str, target: str, body: Any) -> None:
        nonlocal seen
        if f"{method} {target}" != path:
            return
        seen += 1
        gateway.responses.pop(path, None)
        if seen == 1:
            gateway.responses[path] = {
                "header": {"httpStatus": 200, "content": "device"},
                "device": stale,
            }

    gateway.on_request = on_request
    check_id, check = await _check(setup, add=[Output(DOUBLE, 0)])
    assert seen == 2 and check["devices"][0]["changes"]
    await _write(jobs, check_id)
    assert removed not in _inbound(gateway, DOUBLE)
    assert len(_inbound(gateway, DOUBLE)) == 2


async def test_an_undo_keeps_the_link_if_the_own_rocker_stays_off(
    hass: HomeAssistant, gateway: FakeGateway, setup: Setup
) -> None:
    """Without both, nothing at the wall would switch the lamp any more."""
    jobs, entry = setup
    _with_settings(gateway, LAMP)
    await entry.runtime_data.coordinator.async_read_device_list()
    lamp = Output(LAMP, None)
    check_id, _ = await _check(setup, add=[lamp], uncouple=[lamp])
    done = await _write(jobs, check_id)
    assert _stored(gateway, LAMP)["functionRockerB"] == "inactive"

    path = f"PUT /devices/{LAMP}/configuration"
    gateway.status[path] = 502
    for works in (False, True):
        undo = jobs.async_gateway_check(
            entry.entry_id, done["undo_id"], PASSWORD, [LAMP]
        )
        await _result(jobs)
        gateway.requests.clear()
        (device,) = (await _write(jobs, undo))["devices"] or [{"errors": []}]
        linked = NEW in str(_inbound(gateway, LAMP))
        rocker = _stored(gateway, LAMP)["functionRockerB"]
        if works:
            assert not linked and rocker != "inactive"
            assert not device["errors"]
        else:
            assert linked and rocker == "inactive"
            assert [
                path for path in _writes(gateway) if "linkTables" in str(path)
            ] == []
            assert any("Verknüpfungen wurden nicht" in e for e in device["errors"])
        gateway.status.pop(path, None)


async def test_a_blind_keeps_its_rocker(gateway: FakeGateway, setup: Setup) -> None:
    """These settings are for switches and sockets only."""
    blind = Output(BLIND, None)
    for fields in ({"uncouple": [blind]}, {"settings": {"timer": 60}, "tune": [BLIND]}):
        _, check = await _check(setup, **fields)
        assert "nur Schalter und Steckdosen" in str(check["devices"][0]["errors"])


@pytest.mark.parametrize(
    ("rockers", "several", "uncouple", "couple", "expected"),
    [
        ((0, "channel1"), False, [None], [], {"B": "inactive"}),
        ((0, "inactive"), False, [], [None], {"B": "channel1"}),
        ((0, 0), False, [None], [None], {}),
        (
            ("channel1", "channel2"),
            True,
            [0, 1],
            [],
            {"A": "inactive", "B": "inactive"},
        ),
        (("channel1", "channel2"), True, [1], [], {"B": "inactive"}),
        (("channelsAll", "inactive"), True, [0], [], {"A": "channel2"}),
        (("channelsAll", "inactive"), True, [0, 1], [], {"A": "inactive"}),
        (
            ("inactive", "inactive"),
            True,
            [],
            [0, 1],
            {"A": "channel1", "B": "channel2"},
        ),
        # The rocker of channel 1 switches channel 2: nothing is guessed.
        (("channel2", "inactive"), True, [], [0], {}),
    ],
)
def test_which_rocker_lets_go_of_a_channel(
    rockers: tuple[Any, Any],
    several: bool,
    uncouple: list[int | None],
    couple: list[int | None],
    expected: dict[str, str],
) -> None:
    """A rocker the switch reports as not assigned is never written."""
    values = dict(zip(("functionRockerA", "functionRockerB"), rockers, strict=True))
    changes = rocker_settings(values, uncouple, couple, several)
    assert changes == {f"functionRocker{key}": value for key, value in expected.items()}


@pytest.mark.parametrize(
    ("target", "role"), [(LAMP, "centralOff"), (BLIND, "centralUp")]
)
async def test_a_smoke_detector_has_a_function_but_no_rocker(
    gateway: FakeGateway, setup: Setup, target: str, role: str
) -> None:
    """The page offers it to switch, or to move blinds, at an alarm."""
    jobs, entry = setup
    entry.runtime_data.coordinator.devices[MOTION].eeps = [
        {"eep": "F6-05-02", "direction": "from"}
    ]
    check_id, _ = await _check(
        setup, MOTION, rocker=None, roles=[role], add=[Output(target, None)]
    )
    await _write(jobs, check_id)
    link = _inbound(gateway, target)[-1]
    assert (link["deviceId"], link["eep"], link[role]) == (MOTION, "F6-05-02", "true")
    assert "rocker" not in link


@pytest.mark.parametrize("eep", ["F6-10-00", "D5-00-01"])
async def test_an_open_window_keeps_a_blind_up(
    hass: HomeAssistant, gateway: FakeGateway, setup: Setup, eep: str
) -> None:
    """Contacts and window handles have neither a rocker nor a function."""
    jobs, entry = setup
    entry.runtime_data.coordinator.devices[MOTION].eeps = [
        {"eep": eep, "direction": "from"}
    ]
    choice = async_choice(hass, entry)
    fitting = {out["key"] for out in choice["outputs"] if eep in (out["eeps"] or ())}
    assert fitting == {BLIND}
    gateway.responses[_rules_path(BLIND)] = _rules(["centralUp", "centralDown"], [eep])
    check_id, check = await _check(
        setup, MOTION, rocker=None, add=[Output(BLIND, None)]
    )
    (device,) = check["devices"]
    assert "fährt per Wandschalter nicht runter, solange offen ist" in str(device)
    await _write(jobs, check_id)
    # The helper leaves out what is false: all up and all down stay off.
    assert _inbound(gateway, BLIND)[-1] == {"deviceId": MOTION, "eep": eep}


async def test_a_wall_switch_needs_a_rocker_and_a_channel_has_to_exist(
    gateway: FakeGateway, setup: Setup
) -> None:
    """What the page would never send is refused all the same."""
    _, check = await _check(setup, rocker=None, add=[Output(LAMP, None)])
    assert "Wippe" in check["devices"][0]["errors"][0]
    for output in (Output(DOUBLE, 2), Output(LAMP, 1)):
        _, check = await _check(setup, add=[output])
        assert "Kanäle" in check["devices"][0]["errors"][0]
    assert gateway.requests_to("PUT", _tables(LAMP)) == []
    assert gateway.requests_to("PUT", _tables(DOUBLE)) == []


async def test_one_output_is_channel_0_where_the_links_name_a_channel(
    gateway: FakeGateway, setup: Setup
) -> None:
    """Some devices with a single output list a channel for their links."""
    jobs, _ = setup
    gateway.responses[_rules_path(SOCKET)] = _rules(CENTRAL, SWITCHES, channels=1)
    gateway.responses[_rules_path(SOCKET)]["linkTablesMetadata"]["inbound"][
        "parameters"
    ].append({"key": "channel", "values": [{"range": {"min": 0, "max": 0}}]})
    check_id, _ = await _check(setup, add=[Output(SOCKET, None)])
    await _write(jobs, check_id)
    (link,) = _inbound(gateway, SOCKET)
    assert link["channel"] == 0


async def test_the_check_names_links_in_plain_words(
    gateway: FakeGateway, setup: Setup
) -> None:
    """Without profile, and with the address only if there is no name."""
    changes = []
    for sender, fields in (
        (KNOWN_BUTTON, {"add": [Output(SOCKET, None)]}),
        (KNOWN_BUTTON, {"add": [Output(BLIND, None)]}),
        (KNOWN_BUTTON, {"add": [Output(DOUBLE, 1)], "roles": ["centralOff"]}),
        (MOTION, {"add": [Output(LAMP, None)], "roles": SENSOR, "rocker": None}),
        (None, {"add": [Output(SOCKET, None)]}),
    ):
        _, check = await _check(setup, sender, **fields)
        changes += check["devices"][0]["changes"]
    assert changes == [
        "Neu: Taster Bad, Wippe A, ein und aus",
        "Neu: Taster Bad, Wippe A, hoch und runter",
        "Neu: Taster Bad, Wippe A, Alles ausschalten, Kanal 1",
        "Neu: Bewegung Flur, Nur wenn es dunkel ist, Bei Bewegung einschalten",
        f"Neu: Taster/Sensor {NEW}, Wippe A, ein und aus",
    ]


async def test_a_full_table_takes_nothing_more(
    gateway: FakeGateway, setup: Setup
) -> None:
    """Said by the check, not by a refusal of the gateway."""
    gateway.responses[_rules_path(LAMP)] = _rules(CENTRAL, SWITCHES, size=1)
    _, check = await _check(setup, add=[Output(LAMP, None)])
    (device,) = check["devices"]
    assert not device["changes"] and "Alle 1 Plätze" in device["manual"][0]


@pytest.mark.parametrize(
    ("fields", "rules", "message"),
    [
        ({"roles": ["centralUp"]}, None, "Funktion kennt das Gerät nicht"),
        ({"rocker": "C0CI"}, {"rocker": []}, "Diese Wippe kennt das Gerät nicht"),
        ({"rocker": "D0DI"}, "two", "kennt nur Wippe A und B"),
        ({"add": [Output(LAMP, 1)]}, None, "Kanäle dieses Geräts"),
        ({}, "eeps", "mit diesem Taster oder Sensor nicht verknüpfen"),
        ({}, "unsupported", "nicht mit einem Taster oder Sensor"),
        ({}, 504, "lässt sich nicht lesen"),
    ],
)
async def test_what_a_device_does_not_accept_is_refused(
    gateway: FakeGateway, setup: Setup, fields: Any, rules: Any, message: str
) -> None:
    """The others of the same choice are not affected."""
    document = gateway.responses[_rules_path(LAMP)]
    inbound = document["linkTablesMetadata"]["inbound"]
    if rules == 504:
        gateway.status[_rules_path(LAMP)] = 504
    elif rules == "two":
        inbound["supportedEeps"] = ["F6-02-01"]
    elif rules == "eeps":
        inbound["supportedEeps"] = ["A5-07-01"]
    elif rules == "unsupported":
        inbound["linkTableSupported"] = False
    elif rules:
        inbound["parameters"] = [
            entry for entry in inbound["parameters"] if entry["key"] != "rocker"
        ]
    _, check = await _check(setup, **{"add": [Output(LAMP, None)], **fields})
    (device,) = check["devices"]
    assert not device["changes"] and message in device["errors"][0]


async def test_a_device_that_cannot_be_written_or_is_gone(
    gateway: FakeGateway, setup: Setup
) -> None:
    """Both are said, and nothing is written."""
    _device(gateway, LAMP)["readOnly"] = True
    gateway.devices.remove(_device(gateway, SOCKET))
    _, check = await _check(setup, add=[Output(LAMP, None), Output(SOCKET, None)])
    (device,) = check["devices"]
    assert device["errors"] and len(check["missing"]) == 1


async def test_a_silent_device_does_not_stop_the_others(
    gateway: FakeGateway, setup: Setup
) -> None:
    """Its links could not be read, so they are not written."""
    jobs, _ = setup
    gateway.status[_tables(LAMP)] = 504
    check_id, check = await _check(setup, add=[Output(LAMP, None), Output(BLIND, None)])
    silent, blind = check["devices"]
    assert not silent["changes"] and silent["open"]
    assert blind["changes"]
    await _write(jobs, check_id)
    assert _writes(gateway) == [("PUT", _tables(BLIND))]


async def test_a_rocker_of_four_uses_the_matching_profile(
    gateway: FakeGateway, setup: Setup
) -> None:
    """C and D only exist with the profile for two double rockers."""
    jobs, _ = setup
    check_id, _ = await _check(setup, rocker="C0CI", add=[Output(LAMP, None)])
    await _write(jobs, check_id)
    assert _inbound(gateway, LAMP)[1]["eep"] == "F6-03-01"


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"add": []}, "mindestens ein Gerät"),
        ({"remove": [Output(LAMP, None)]}, "doppelt"),
        ({"address": LAMP}, "eigenen Tasten"),
        ({"address": "FEF0"}, "acht Zeichen"),
        ({"address": "00000000"}, "acht Zeichen"),
        ({"address": EURID}, "eines Gateways"),
        ({"address": "FF80 0001"}, "eines Gateways"),
        ({"address": None, "sender": "weg"}, "nicht mehr bekannt"),
        ({"address": None}, "nicht mehr bekannt"),
    ],
)
async def test_a_choice_that_makes_no_sense_is_refused(
    gateway: FakeGateway, setup: Setup, fields: dict[str, Any], message: str
) -> None:
    """No job starts."""
    jobs, entry = setup
    chosen = {
        "sender": None,
        "address": NEW,
        "rocker": "A0AI",
        "roles": [],
        "add": [Output(LAMP, None)],
        "remove": [],
        **fields,
    }
    with pytest.raises(JobError, match=message):
        jobs.async_link_check(entry.entry_id, **chosen)
    assert jobs.job is None and gateway.requests == []


async def test_an_address_may_be_typed_as_on_the_label(
    gateway: FakeGateway, setup: Setup
) -> None:
    """A sender that is linked already is recognised by its address."""
    _, check = await _check(setup, address="fe:f0:00:01", add=[Output(LAMP, None)])
    assert not check["devices"][0]["changes"]


async def test_an_ignored_gateway_does_not_stop_the_check(
    hass: HomeAssistant, gateway: FakeGateway, setup: Setup
) -> None:
    """Its entry has no data."""
    ignored = ConfigEntry(
        version=1,
        minor_version=1,
        domain="opus_greennet",
        title="Ignored",
        data={},
        source=SOURCE_IGNORE,
        unique_id="CCDD0022",
        options={},
        discovery_keys=MappingProxyType({}),
        subentries_data=None,
    )
    hass.config_entries._entries[ignored.entry_id] = ignored
    _, check = await _check(setup, address=NEW, add=[Output(LAMP, None)])
    assert check["devices"][0]["changes"]


async def test_no_gateway_id_reaches_the_page(
    gateway: FakeGateway, setup: Setup
) -> None:
    """It is the password of the gateway on many devices."""
    _device(gateway, LAMP)["linkTables"]["inbound"].append(_link(EURID))
    jobs, entry = setup
    await entry.runtime_data.coordinator.async_read_device_list()
    assert EURID not in json.dumps(jobs.async_link_choice(entry.entry_id))
    await _check(setup, add=[Output(LAMP, None)])
    assert EURID not in json.dumps(jobs.job)


def test_a_strange_answer_about_the_rules_accepts_nothing() -> None:
    """Nothing is guessed."""
    for document in (None, [], {}, {"linkTablesMetadata": {"inbound": []}}):
        assert read_rules(document) is None
    odd = {
        "linkTableSupported": True,
        "maxSize": True,
        "supportedEeps": [1, "f6-02-01"],
    }
    rules = read_rules({"linkTablesMetadata": {"inbound": odd}})
    assert rules is not None
    assert (rules.size, rules.eeps, dict(rules.keys)) == (None, {"F6-02-01"}, {})


async def test_the_commands_are_only_for_administrators(
    hass: HomeAssistant,
    setup: Setup,
    manager: BackupManager,  # noqa: F811
    login: Login,  # noqa: F811
    admin: User,  # noqa: F811
) -> None:
    """The page sends what was chosen, everyone else is refused."""
    _, entry = setup
    chosen = {
        "entry_id": entry.entry_id,
        "address": NEW,
        "rocker": "A0AI",
        "roles": [ROLES[1]],
        "add": [{"device": LAMP, "channel": None}],
        "remove": [],
    }
    unknown = {"entry_id": entry.entry_id, "receiver": "x", "devices": [LAMP]}
    browser = await login(admin)
    async with browser.connect() as call:
        assert (await call("link_choice", entry_id=entry.entry_id))["success"]
        assert not (await call("link_check", **chosen | {"rocker": "E"}))["success"]
        assert not (await call("link_check", **chosen, sender="x"))["success"]
        for settings in ({"timer": 1}, {"operationMode": "topOn"}, {"ledColor": "red"}):
            answer = await call("link_check", **chosen, settings=settings, tune=[LAMP])
            assert not answer["success"]
        assert (await call("link_check", **chosen))["success"]
        job = await _finish(manager)
        assert (job["kind"], job["state"]) == ("link_check", "done"), job["error"]
        # Known to the command, but this receiver does not exist.
        gone = await call("receiver_check", **unknown)
        assert gone["error"]["code"] not in ("unknown_command", "invalid_format")
    user = await hass.auth.async_create_user("Gast", group_ids=["system-users"])
    guest = await login(user)
    async with guest.connect() as call:
        for name, fields in (
            ("link_choice", {"entry_id": entry.entry_id}),
            ("link_check", chosen),
            ("receiver_check", unknown),
        ):
            answer = await call(name, **fields)
            assert answer["error"]["code"] == "unauthorized"


# A gateway that was replaced, and the base ID of the one in use.
FORMER, BASE = "0511F9A9", "FFAB1200"


def _reports(*receivers: str) -> list[dict[str, Any]]:
    return [{"deviceId": address, "eep": "D2-01-01"} for address in receivers]


def _outbound(gateway: FakeGateway, device_id: str) -> list[str]:
    links = _device(gateway, device_id)["linkTables"]["outbound"]
    return [link["deviceId"] for link in links]


async def _with_receivers(
    gateway: FakeGateway, setup: Setup, **outbound: list[dict[str, Any]]
) -> OpusGreenNetCoordinator:
    """Let actuators report to these receivers, at a gateway with a base ID."""
    _, entry = setup
    for device_id, links in outbound.items():
        _device(gateway, device_id.lstrip("_"))["linkTables"]["outbound"] = links
    coordinator: OpusGreenNetCoordinator = entry.runtime_data.coordinator
    coordinator.gateway_info["baseId"] = BASE
    await coordinator.async_read_device_list()
    gateway.requests.clear()
    return coordinator


async def _check_receiver(setup: Setup, *devices: str) -> tuple[str, dict[str, Any]]:
    jobs, entry = setup
    (receiver,) = jobs.async_link_choice(entry.entry_id)["receivers"]
    check_id = jobs.async_receiver_check(entry.entry_id, receiver["key"], devices)
    return check_id, await _result(jobs)


async def test_a_former_gateway_is_taken_out_and_put_back(
    gateway: FakeGateway, setup: Setup
) -> None:
    """Only the list of receivers is written, and the gateway in use stays in it."""
    jobs, entry = setup
    both = _reports(EURID, FORMER)
    await _with_receivers(gateway, setup, _0511B001=both, _0511B003=both)
    choice = jobs.async_link_choice(entry.entry_id)
    (receiver,) = choice["receivers"]
    assert receiver["id"] == f"…{FORMER[-4:]}"
    assert {device["key"] for device in receiver["devices"]} == {LAMP, DOUBLE}
    assert FORMER not in json.dumps(choice) and gateway.requests == []

    before = _inbound(gateway, LAMP)
    check_id, check = await _check_receiver(setup, LAMP)
    (device,) = check["devices"]
    assert len(device["changes"]) == 1 and not device["errors"], device
    assert FORMER not in json.dumps(jobs.job) and _writes(gateway) == []

    result = await _write(jobs, check_id)
    assert not result["devices"][0]["errors"], result
    assert _writes(gateway) == [("PUT", _tables(LAMP))]
    (sent,) = gateway.requests_to("PUT", _tables(LAMP))
    assert set(sent["linkTables"]) == {"outbound"}
    assert _outbound(gateway, LAMP) == [EURID]
    assert _outbound(gateway, DOUBLE) == [EURID, FORMER]
    assert _inbound(gateway, LAMP) == before

    undo_check = jobs.async_gateway_check(
        entry.entry_id, result["undo_id"], PASSWORD, [LAMP]
    )
    await _result(jobs)
    await _write(jobs, undo_check)
    assert _outbound(gateway, LAMP) == [EURID, FORMER]


@pytest.mark.parametrize(
    ("links", "message"),
    [
        (_reports(FORMER), "keine Verknüpfung zum benutzten Gateway"),
        (
            [*_reports(EURID), {"deviceId": FORMER, "eep": "D2-01-01", "odd": 1}],
            "unbekannte Angaben",
        ),
    ],
)
async def test_a_receiver_stays_if_removing_it_is_not_safe(
    gateway: FakeGateway, setup: Setup, links: list[dict[str, Any]], message: str
) -> None:
    """The device could be cut off, or an undo could not add the link again."""
    await _with_receivers(gateway, setup, _0511B001=links)
    _, check = await _check_receiver(setup, LAMP)
    (device,) = check["devices"]
    assert not device["changes"]
    assert message in json.dumps(device["manual"], ensure_ascii=False)


async def test_a_receiver_that_is_gone_by_now_changes_nothing(
    gateway: FakeGateway, setup: Setup
) -> None:
    await _with_receivers(gateway, setup, _0511B001=_reports(EURID, FORMER))
    _device(gateway, LAMP)["linkTables"]["outbound"].pop()
    _, check = await _check_receiver(setup, LAMP)
    (device,) = check["devices"]
    assert not device["changes"] and not device["manual"] and not device["errors"]


async def test_receivers_a_device_keeps_or_does_not_tell_about(
    gateway: FakeGateway, setup: Setup
) -> None:
    """What the device refuses is not tried, nor what cannot be read."""
    both = _reports(EURID, FORMER)
    await _with_receivers(
        gateway, setup, _0511B001=both, _0511B002=both, _0511B003=both
    )
    _device(gateway, SOCKET)["readOnly"] = True
    metadata = gateway.responses[_rules_path(LAMP)]["linkTablesMetadata"]
    metadata["outbound"] = {"linkTableSupported": False}
    del gateway.responses[_rules_path(DOUBLE)]
    _, check = await _check_receiver(setup, LAMP, SOCKET, DOUBLE)
    errors = [device["errors"][0] for device in check["devices"]]
    assert "nicht per Funk ändern" in errors[0]
    assert errors[1] == "Auf dieses Gerät lässt sich nicht schreiben."
    assert "lässt sich nicht lesen" in errors[2]
    assert _writes(gateway) == []


async def test_no_receiver_is_offered_without_the_base_id(
    hass: HomeAssistant, gateway: FakeGateway, setup: Setup
) -> None:
    """One of them could be the gateway in use, and one that is gone is refused."""
    jobs, entry = setup
    coordinator = await _with_receivers(
        gateway, setup, _0511B001=_reports(EURID, FORMER, BASE)
    )
    (receiver,) = async_receivers(hass, entry.entry_id)
    assert receiver["id"] == f"…{FORMER[-4:]}"
    with pytest.raises(JobError, match="Mindestens|Wähle|ein Gerät"):
        jobs.async_receiver_check(entry.entry_id, receiver["key"], [])
    del coordinator.gateway_info["baseId"]
    assert async_receivers(hass, entry.entry_id) == []
    assert async_receivers(hass, "unknown") == []
    with pytest.raises(JobError, match="kein Gerät mehr"):
        jobs.async_receiver_check(entry.entry_id, receiver["key"], [LAMP])
    assert jobs.job is None


def test_only_a_clear_no_keeps_the_receivers() -> None:
    """Firmware that says nothing about them is asked by the check itself."""
    assert not keeps_receivers({})
    assert keeps_receivers(
        {"linkTablesMetadata": {"outbound": {"linkTableSupported": False}}}
    )


async def test_a_link_that_does_not_fit_leaves_the_own_rocker_alone(
    gateway: FakeGateway, setup: Setup
) -> None:
    """Else the light would have no switch at all."""
    _with_settings(gateway, LAMP)
    gateway.responses[_rules_path(LAMP)] = _rules(CENTRAL, SWITCHES, size=1)
    lamp = Output(LAMP, None)
    _, check = await _check(setup, add=[lamp], uncouple=[lamp])
    assert not check["devices"][0]["changes"]


async def test_a_motion_sensor_that_minds_the_light_gets_both_channels(
    gateway: FakeGateway, setup: Setup
) -> None:
    both = [Output(DOUBLE, 0), Output(DOUBLE, 1)]
    _, check = await _check(setup, MOTION, rocker=None, roles=SENSOR, add=both)
    assert check["devices"][0]["changes"]


async def test_a_link_that_is_not_written_leaves_no_hint(
    gateway: FakeGateway, setup: Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The hint about the first link is only about one that is there."""
    jobs, _ = setup
    check_id, check = await _check(setup, add=[Output(SOCKET, None)])
    assert check["devices"][0]["notes"]

    async def refused(*_: Any, **__: Any) -> None:
        raise HomeAssistantError("busy")

    monkeypatch.setattr(
        OpusGreenNetCoordinator, "async_set_device_link_tables", refused
    )
    (device,) = (await _write(jobs, check_id))["devices"]
    assert device["errors"] and not device["changes"] and not device["notes"]


def test_the_hint_goes_with_the_links_it_is_about() -> None:
    plan = gateway_restore.DevicePlan(SOCKET, "Socket", {})
    plan.changes["add 1"], plan.notes = "a link", ["the first link"]
    gateway_restore._drop_links(plan)
    assert not plan.notes


def test_every_part_of_the_page_fetches_the_helpers_it_calls() -> None:
    """A helper named like something of the browser (closed, when) would fail unseen."""
    tools, _style, *parts = PAGE_FILES
    given = re.findall(r"^export \{\n(.*?)\n\};", tools.read_text("utf-8"), re.S | re.M)
    assert len(given) == 1
    for file in (*parts, PANEL_FILE):
        text = file.read_text("utf-8")
        lists = re.findall(r"^const \{\n(.*?)\n\} = await import", text, re.S | re.M)
        taken = set(re.findall(r"\w+", "".join(lists)))
        called = {
            name
            for name in re.findall(r"\w+", given[0])
            if re.search(rf"(?<![\w$.]){name}\(", text)
        }
        assert called <= taken, (file.name, called - taken)
