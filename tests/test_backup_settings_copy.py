"""Settings are copied from one actuator to others of the same type."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store

from custom_components.opus_greennet.blind_times import async_blind_times
from custom_components.opus_greennet.config_backup import manager as manager_module
from custom_components.opus_greennet.config_backup import settings_copy
from custom_components.opus_greennet.config_backup.manager import (
    BackupManager,
    JobError,
)
from custom_components.opus_greennet.config_backup.settings_copy import copyable
from custom_components.opus_greennet.config_backup.store import (
    SAFETY,
    BackupFileError,
)
from custom_components.opus_greennet.const import CONF_ALLOW_SETTING_WRITES
from tests.fake_gateway import EURID, FakeGateway, device_object
from tests.ha_helpers import setup_bridge
from tests.test_backup_api import Login, login, manager
from tests.test_config_backup import PASSWORD, _finish, _writes, admin

__all__ = ["admin", "login", "manager"]

FIXTURES = Path(__file__).parent / "fixtures"
SOURCE, FIRST, SECOND, OTHER = "0511B001", "0511B002", "0511B003", "0511B009"
BLIND, BLIND_2 = "0511C001", "0511C002"
SECRET = "DEADBEEF"

type Setup = tuple[BackupManager, ConfigEntry]


def _fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text())


def _actuator(
    device_id: str, eep: str, product: str, name: str, **values: Any
) -> dict[str, Any]:
    kind = eep.replace("-", "_").lower()
    parameters = _fixture(f"configuration_{kind}.json")["configuration"]["parameters"]
    for parameter in parameters:
        parameter["value"] = values.get(parameter["key"], parameter["value"])
    return device_object(
        device_id,
        eep,
        friendly_id=name,
        location="Flur",
        productId=product,
        remanCode=SECRET,
        configuration={"parameters": parameters},
        linkTables={
            "inbound": [{"deviceId": "FEF00001", "eep": "F6-02-01"}],
            "outbound": [],
        },
    )


@pytest.fixture
async def setup(hass: HomeAssistant, gateway: FakeGateway) -> Setup:
    """Three switches of one type, one of another product, and two blinds."""
    switch = ("D2-01-01", "004000000001")
    gateway.devices = [
        _actuator(
            SOURCE,
            *switch,
            "Vorlage",
            operationMode="timer",
            timer=600.0,
            timerLong=7200.0,
            functionRockerA="channel1",
        ),
        _actuator(FIRST, *switch, "Eins", functionRockerA="channel1"),
        _actuator(SECOND, *switch, "Zwei", functionRockerA="channel1"),
        _actuator(OTHER, "D2-01-01", "004000000099", "Fremd"),
        _actuator(BLIND, "D2-05-02", "004000000004", "Rollo Ost"),
        _actuator(
            BLIND_2,
            "D2-05-02",
            "004000000004",
            "Rollo West",
            verticalMovementTime=40.0,
            maxHoldingTime=45.0,
            functionRockerA="channel1",
        ),
        device_object("0511D001", "F6-02-01", friendly_id="Taster"),
    ]
    for device in gateway.devices:
        if eep := {"D2-01-01": "d2_01_01", "D2-05-02": "d2_05_02"}.get(
            device["eeps"][0]["eep"]
        ):
            path = f"/devices/{device['deviceId']}/parameters"
            gateway.responses[path] = _fixture(f"parameters_{eep}.json")
    entry = await setup_bridge(hass, gateway)
    jobs = BackupManager(hass)
    await jobs.async_key_set(PASSWORD)
    gateway.requests.clear()
    return jobs, entry


def _values(gateway: FakeGateway, device_id: str) -> dict[str, Any]:
    (device,) = [d for d in gateway.devices if d["deviceId"] == device_id]
    return {p["key"]: p["value"] for p in device["configuration"]["parameters"]}


def _configuration(device_id: str) -> str:
    return f"/devices/{device_id}/configuration"


async def _result(jobs: BackupManager) -> dict[str, Any]:
    job = await _finish(jobs)
    assert job["state"] == "done", job
    result = job["result"]
    assert isinstance(result, dict)
    return result


async def _error(jobs: BackupManager) -> str:
    job = await _finish(jobs)
    assert job["state"] == "failed", job
    return str(job["error"])


async def _check(
    setup: Setup,
    settings: list[str],
    targets: list[str],
    template: str = SOURCE,
) -> tuple[str, dict[str, Any]]:
    jobs, entry = setup
    read_id = jobs.async_copy_read(entry.entry_id, template)
    await _result(jobs)
    check_id = jobs.async_copy_check(read_id, settings, targets)
    return check_id, await _result(jobs)


async def _write(jobs: BackupManager, check_id: str) -> dict[str, Any]:
    jobs.async_gateway_restore(check_id)
    return await _result(jobs)


async def _waiting(jobs: BackupManager, entry: ConfigEntry) -> dict[str, Any]:
    """What is open, read by a manager that has just started."""
    fresh = settings_copy.OpenCopies(jobs.hass)
    opened = await fresh.async_get(entry.entry_id)
    assert opened == await jobs.open_copies.async_get(entry.entry_id)
    return {key: copy["parameters"] for key, copy in opened.items()}


async def test_actuators_are_listed_with_their_type(
    gateway: FakeGateway, setup: Setup
) -> None:
    """Another product or profile is another type; a button is no actuator."""
    jobs, entry = setup
    gateway.devices[2]["readOnly"] = True
    listed = {d["id"]: d for d in await jobs.async_copy_devices(entry.entry_id)}
    assert set(listed) == {SOURCE, FIRST, SECOND, OTHER, BLIND, BLIND_2}
    assert listed[SOURCE]["name"].startswith("Vorlage (Flur")
    assert listed[SOURCE]["type"] == listed[FIRST]["type"]
    assert len({d["type"] for d in listed.values()}) == 3
    assert [key for key, d in listed.items() if not d["writable"]] == [SECOND]
    assert SECRET not in json.dumps(listed)
    assert {path for _, path, _ in gateway.requests} == {"/devices"}


async def test_only_chosen_settings_are_written_and_can_be_undone(
    gateway: FakeGateway, setup: Setup
) -> None:
    """Every target: old and new value, saved before, written, read back."""
    jobs, entry = setup
    before = json.loads(json.dumps(gateway.devices))
    read_id = jobs.async_copy_read(entry.entry_id, SOURCE)
    read = await _result(jobs)
    timer = next(s for s in read["settings"] if s["key"] == "timer")
    assert timer["value"] == "600.0 s" and not timer["measured"]
    assert len(read["settings"]) == 11

    check_id = jobs.async_copy_check(
        read_id, ["timer", "timerLong", "ledColor"], [FIRST, SECOND, FIRST.lower()]
    )
    check = await _result(jobs)
    assert [d["id"] for d in check["devices"]] == [FIRST, SECOND]
    for device in check["devices"]:
        assert device["changes"] == [
            "Timer: 300.0 s → 600.0 s",
            "Timer after a long press: 3600.0 s → 7200.0 s",
        ]
        assert not device["manual"] and not device["errors"] and not device["open"]
    assert _writes(gateway) == [] and gateway.devices == before
    assert await _waiting(jobs, entry) == {}

    saved: list[list[str]] = []

    async def look(method: str, path: str, body: Any) -> None:
        if method == "PUT":
            saved.append(
                [b["id"] for b in jobs.store.describe_all() if SAFETY in b["id"]]
            )

    gateway.on_request = look
    result = await _write(jobs, check_id)
    assert jobs.job is not None and jobs.job["kind"] == "copy_restore"
    assert [d["changes"] for d in result["devices"]] == [
        d["changes"] for d in check["devices"]
    ]
    assert _writes(gateway) == [
        ("PUT", _configuration(FIRST)),
        ("PUT", _configuration(SECOND)),
    ]
    undo_id = result["undo_id"]
    assert saved == [[undo_id]] * 2
    for key in (FIRST, SECOND):
        values = _values(gateway, key)
        assert (values["timer"], values["timerLong"]) == (600.0, 7200.0)
        # Different on the template, but not chosen.
        assert values["operationMode"] == "toggle"
    for now, then in zip(gateway.devices, before, strict=True):
        assert {k: v for k, v in now.items() if k != "configuration"} == {
            k: v for k, v in then.items() if k != "configuration"
        }
    assert await _waiting(jobs, entry) == {}

    shown = await jobs.async_gateway_show(undo_id, PASSWORD)
    assert [d["id"] for d in shown["devices"]] == [FIRST, SECOND]
    check_id = jobs.async_gateway_check(
        entry.entry_id, undo_id, PASSWORD, [FIRST, SECOND]
    )
    await _result(jobs)
    await _write(jobs, check_id)
    assert gateway.devices == before


async def test_measured_values_are_marked_and_copied_only_on_purpose(
    gateway: FakeGateway, setup: Setup
) -> None:
    """The last travel time is a reading, not a setting."""
    jobs, entry = setup
    jobs.async_copy_read(entry.entry_id, BLIND_2)
    settings = (await _result(jobs))["settings"]
    assert {s["key"] for s in settings if s["measured"]} == {
        "verticalMovementTime",
        "rotationTime",
        "maxHoldingTime",
    }
    assert "lastVerticalMovementTime" not in {s["key"] for s in settings}

    check_id, check = await _check(setup, ["functionRockerA"], [BLIND], BLIND_2)
    assert len(check["devices"][0]["changes"]) == 1
    await _write(jobs, check_id)
    assert _values(gateway, BLIND)["verticalMovementTime"] == 25.51

    # A travel time above the holding time that stays is left to the user.
    _, check = await _check(setup, ["verticalMovementTime"], [BLIND], BLIND_2)
    (device,) = check["devices"]
    assert not device["changes"] and "does not go together" in device["manual"][0]
    both = ["verticalMovementTime", "maxHoldingTime"]
    check_id, check = await _check(setup, both, [BLIND], BLIND_2)
    assert len(check["devices"][0]["changes"]) == 2
    await _write(jobs, check_id)
    assert _values(gateway, BLIND)["maxHoldingTime"] == 45.0


def test_what_can_be_copied() -> None:
    """Unknown settings could be an ID or a key; channels cannot be written."""
    assert copyable(
        {
            "timer": 1,
            "rampingTimeRocker1": 2,
            "remanCode": SECRET,
            "friendlyId": "Name",
            "lastVerticalMovementTime": 3,
        }
    ) == {"timer": 1, "rampingTimeRocker1": 2}
    assert copyable({"timer": 1, "timer#1": 2}) == {}


async def test_a_silent_target_stays_open_and_is_written_later(
    gateway: FakeGateway, setup: Setup
) -> None:
    """The others are written; the values are kept, also after a restart."""
    jobs, entry = setup
    gateway.status[_configuration(FIRST)] = 504
    check_id, check = await _check(setup, ["timer"], [FIRST, SECOND])
    assert [len(d["open"]) for d in check["devices"]] == [1, 0]
    result = await _write(jobs, check_id)
    assert [len(d["changes"]) for d in result["devices"]] == [0, 1]
    assert await _waiting(jobs, entry) == {FIRST: {"timer": 600.0}}
    (shown,) = (await jobs.async_info())["copies"][entry.entry_id]
    assert shown["name"].startswith("Eins (") and shown["settings"] == [
        "Timer: 600.0 s"
    ]

    # The template may be changed by then: the chosen values count.
    del gateway.status[_configuration(FIRST)]
    gateway.devices[0]["configuration"]["parameters"][1]["value"] = 5.0
    jobs = BackupManager(jobs.hass)
    check_id = await jobs.async_copy_check_open(entry.entry_id, [FIRST, SECOND])
    check = await _result(jobs)
    assert check["devices"][0]["changes"] == ["Timer: 300.0 s → 600.0 s"]
    assert await _waiting(jobs, entry) == {FIRST: {"timer": 600.0}}
    await _write(jobs, check_id)
    assert _values(gateway, FIRST)["timer"] == 600.0
    assert await _waiting(jobs, entry) == {}
    assert (await jobs.async_info())["copies"] == {}


async def test_only_silent_targets_can_be_remembered(
    gateway: FakeGateway, setup: Setup
) -> None:
    """A check alone remembers nothing, and nothing is saved or written."""
    jobs, entry = setup
    gateway.status[_configuration(FIRST)] = 504
    check_id, _ = await _check(setup, ["timer"], [FIRST])
    assert await _waiting(jobs, entry) == {}
    result = await _write(jobs, check_id)
    assert result["undo_id"] is None and _writes(gateway) == []
    assert await _waiting(jobs, entry) == {FIRST: {"timer": 600.0}}

    # A second copy adds to the first, a newer value replaces the older one.
    gateway.devices[0]["configuration"]["parameters"][1]["value"] = 900.0
    check_id, _ = await _check(setup, ["timer", "ledColor"], [FIRST])
    await _write(jobs, check_id)
    assert await _waiting(jobs, entry) == {FIRST: {"timer": 900.0, "ledColor": "off"}}

    # Reached with one of them: only that one is done.
    del gateway.status[_configuration(FIRST)]
    await _check(setup, ["ledColor"], [FIRST])
    assert await _waiting(jobs, entry) == {FIRST: {"timer": 900.0}}
    await _check(setup, ["ledColor"], [FIRST, SECOND])
    assert await _waiting(jobs, entry) == {FIRST: {"timer": 900.0}}
    await jobs.async_copy_forget(entry.entry_id, [FIRST, SECOND])
    assert await _waiting(jobs, entry) == {}
    await jobs.async_copy_forget(entry.entry_id, [FIRST])
    with pytest.raises(JobError, match="at least one device"):
        await jobs.async_copy_check_open(entry.entry_id, [FIRST])


async def test_a_refused_target_stays_open_and_the_next_one_is_written(
    gateway: FakeGateway, setup: Setup
) -> None:
    """The first device takes the request but keeps its value."""
    jobs, entry = setup
    check_id, _ = await _check(setup, ["timer"], [FIRST, SECOND])

    async def refuse(method: str, path: str, body: Any) -> None:
        if method == "PUT" and path == _configuration(FIRST):
            body["configuration"]["parameters"].clear()

    gateway.on_request = refuse
    first, second = (await _write(jobs, check_id))["devices"]
    assert not first["changes"] and "Not accepted" in first["errors"][0]
    assert second["changes"] and not second["errors"]
    assert await _waiting(jobs, entry) == {FIRST: {"timer": 600.0}}


async def test_a_target_changed_after_the_check_is_left_alone(
    gateway: FakeGateway, setup: Setup
) -> None:
    """Its new value was not shown, so it is not overwritten, but stays open."""
    jobs, entry = setup
    check_id, _ = await _check(setup, ["timer"], [FIRST, SECOND])
    gateway.devices[1]["configuration"]["parameters"][1]["value"] = 42.0
    first, second = (await _write(jobs, check_id))["devices"]
    assert first["errors"] and not first["changes"] and second["changes"]
    assert _values(gateway, FIRST)["timer"] == 42.0
    assert await _waiting(jobs, entry) == {FIRST: {"timer": 600.0}}


async def test_what_a_restart_cuts_off_stays_open(
    gateway: FakeGateway, setup: Setup
) -> None:
    """Targets that were never reached are remembered as well."""
    jobs, entry = setup
    check_id, _ = await _check(setup, ["timer"], [FIRST, SECOND])
    reached = asyncio.Event()

    async def hang(method: str, path: str, body: Any) -> None:
        if method == "PUT":
            reached.set()
            await asyncio.sleep(0.2)

    gateway.on_request = hang
    jobs.async_gateway_restore(check_id)
    async with asyncio.timeout(5):
        await reached.wait()
    assert jobs._task is not None
    jobs._task.cancel()
    assert (await _finish(jobs))["state"] == "failed"
    assert await _waiting(jobs, entry) == {
        FIRST: {"timer": 600.0},
        SECOND: {"timer": 600.0},
    }


async def test_nothing_is_written_or_remembered_if_the_state_cannot_be_saved(
    gateway: FakeGateway, setup: Setup
) -> None:
    jobs, entry = setup
    check_id, _ = await _check(setup, ["timer"], [FIRST])
    with patch.object(jobs.store, "write", side_effect=BackupFileError("voll")):
        jobs.async_gateway_restore(check_id)
        assert "voll" in await _error(jobs)
    assert _writes(gateway) == [] and await _waiting(jobs, entry) == {}


async def test_writing_needs_write_access(
    hass: HomeAssistant, gateway: FakeGateway, setup: Setup
) -> None:
    jobs, entry = setup
    check_id, _ = await _check(setup, ["timer"], [FIRST])
    hass.config_entries.async_update_entry(
        entry, options={CONF_ALLOW_SETTING_WRITES: False}
    )
    await hass.async_block_till_done()
    with pytest.raises(JobError, match="Write access to devices is off"):
        jobs.async_gateway_restore(check_id)
    assert _writes(gateway) == []


async def test_a_device_that_is_gone_or_of_another_type_now(
    gateway: FakeGateway, setup: Setup
) -> None:
    """It can have been replaced since; its entry stays until it is given up."""
    jobs, entry = setup
    for key in (FIRST, SECOND):
        gateway.status[_configuration(key)] = 504
    check_id, _ = await _check(setup, ["timer"], [FIRST, SECOND])
    await _write(jobs, check_id)
    gateway.status.clear()
    del gateway.devices[1]
    gateway.devices[1]["productId"] = "004000000099"
    check_id = await jobs.async_copy_check_open(entry.entry_id, [FIRST, SECOND])
    check = await _result(jobs)
    assert check["missing"][0].startswith("Eins (")
    (device,) = check["devices"]
    assert "of the same type" in device["errors"][0] and not device["changes"]
    await _write(jobs, check_id)
    assert _writes(gateway) == []
    assert await _waiting(jobs, entry) == {
        FIRST: {"timer": 600.0},
        SECOND: {"timer": 600.0},
    }


async def test_a_target_of_another_type_is_never_written_or_remembered(
    gateway: FakeGateway, setup: Setup
) -> None:
    jobs, entry = setup
    gateway.devices[2]["readOnly"] = True
    targets = [OTHER, SECOND, "0511D001"]
    check_id, check = await _check(setup, ["timer"], targets)
    assert all(d["errors"] and not d["changes"] for d in check["devices"])
    assert len(check["devices"]) == 3
    await _write(jobs, check_id)
    assert _writes(gateway) == [] and await _waiting(jobs, entry) == {}


async def test_what_a_check_refuses(gateway: FakeGateway, setup: Setup) -> None:
    jobs, entry = setup
    read_id = jobs.async_copy_read(entry.entry_id, SOURCE)
    await _result(jobs)
    for settings, targets, text in (
        (["timer"], [], "at least one device"),
        ([], [FIRST], "at least one setting"),
        (["remanCode"], [FIRST], "does not exist any more"),
        (["timer"], [FIRST, SOURCE.lower()], "come from this device itself"),
    ):
        with pytest.raises(JobError, match=text):
            jobs.async_copy_check(read_id, settings, targets)
    with pytest.raises(JobError, match="read the settings again"):
        jobs.async_copy_check("other", ["timer"], [FIRST])
    with (
        patch.object(manager_module, "CHECK_SECONDS", -1),
        pytest.raises(JobError, match="read the settings again"),
    ):
        jobs.async_copy_check(read_id, ["timer"], [FIRST])


async def test_a_password_has_to_be_set_first(
    hass: HomeAssistant, gateway: FakeGateway, setup: Setup
) -> None:
    """Without it the state before could not be encrypted."""
    jobs, entry = setup
    read_id = jobs.async_copy_read(entry.entry_id, SOURCE)
    await _result(jobs)
    with patch.object(jobs.keys, "async_get", return_value=None):
        jobs.async_copy_check(read_id, ["timer"], [FIRST])
        assert "Set a password" in await _error(jobs)


async def test_a_template_that_cannot_be_read(
    gateway: FakeGateway, setup: Setup
) -> None:
    jobs, entry = setup
    gateway.status[_configuration(SOURCE)] = 504
    jobs.async_copy_read(entry.entry_id, SOURCE)
    assert "cannot be read" in await _error(jobs)
    jobs.async_copy_read(entry.entry_id, "0511FFFF")
    assert "did not return the requested" in await _error(jobs)
    gateway.devices[0]["configuration"]["parameters"] = [{"key": "x", "value": 1}]
    gateway.status.clear()
    jobs.async_copy_read(entry.entry_id, SOURCE)
    assert "no settings" in await _error(jobs)
    gateway.responses["/devices"] = {"devices": None}
    with pytest.raises(JobError):
        await jobs.async_copy_devices(entry.entry_id)


async def test_nothing_is_given_up_while_a_job_runs(setup: Setup) -> None:
    jobs, entry = setup
    jobs.async_copy_read(entry.entry_id, SOURCE)
    with pytest.raises(JobError):
        await jobs.async_copy_forget(entry.entry_id, [FIRST])
    await _result(jobs)


async def test_a_damaged_list_or_a_deleted_gateway(
    hass: HomeAssistant, setup: Setup
) -> None:
    """The page works without the reminders, and old ones are tidied up."""
    _, entry = setup
    copy: settings_copy.OpenCopy = {
        "label": "Eins",
        "type": "x",
        "eep": "D2-01-01",
        "parameters": {"timer": 1.0},
    }
    copies = settings_copy.OpenCopies(hass)
    await copies.async_add("gone", {})
    await copies.async_add("gone", {FIRST: copy})
    assert await copies.async_shown() == {}
    await copies.async_add(entry.entry_id, {FIRST: copy})
    # Another type under the same ID is another device.
    other: settings_copy.OpenCopy = {
        **copy,
        "type": "y",
        "parameters": {"timerLong": 2},
    }
    await copies.async_add(entry.entry_id, {FIRST: other})
    assert await copies.async_get("gone") == {}
    assert await copies.async_get(entry.entry_id) == {FIRST: {**other, "units": {}}}
    with patch.object(Store, "async_load", side_effect=HomeAssistantError("x")):
        assert await settings_copy.OpenCopies(hass).async_shown() == {}


async def test_two_callers_can_wait_for_the_list(
    hass: HomeAssistant, setup: Setup
) -> None:
    """The one that is served last must not replace what the first one holds."""
    _, entry = setup
    copy: settings_copy.OpenCopy = {
        "label": "Eins",
        "type": "x",
        "eep": "D2-01-01",
        "parameters": {"timer": 1.0},
    }
    copies = settings_copy.OpenCopies(hass)
    await asyncio.gather(
        copies.async_add(entry.entry_id, {FIRST: copy}),
        copies.async_add(entry.entry_id, {SECOND: copy}),
    )
    assert set(await copies.async_get(entry.entry_id)) == {FIRST, SECOND}


async def test_the_commands_of_the_page(
    hass: HomeAssistant,
    gateway: FakeGateway,
    # Home Assistant's own server has to be there before the client's connection.
    manager: BackupManager,  # noqa: F811
    login: Login,  # noqa: F811
    admin: Any,  # noqa: F811
    setup: Setup,
) -> None:
    """The whole way over a real connection, for administrators only."""
    _, entry = setup
    fields = {"entry_id": entry.entry_id}
    gateway.status[_configuration(FIRST)] = 504
    async with (await login(admin)).connect() as call:
        assert len((await call("copy_devices", **fields))["result"]) == 6
        read = await call("copy_read", **fields, source=SOURCE)
        await _result(manager)
        chosen = {"settings": ["timer"], "targets": [FIRST]}
        check = await call("copy_check", read_id=read["result"], **chosen)
        await _result(manager)
        await call("gateway_restore", check_id=check["result"])
        await _result(manager)
        chosen_open = {**fields, "devices": [FIRST]}
        assert (await call("copy_check_open", **chosen_open))["success"]
        await _result(manager)
        assert (await call("copy_forget", **chosen_open))["success"]
        assert (await call("info"))["result"]["copies"] == {}
    user = await hass.auth.async_create_user("Gast", group_ids=["system-users"])
    async with (await login(user)).connect() as call:
        for name, message in {
            "copy_devices": fields,
            "copy_read": {**fields, "source": SOURCE},
            "copy_check": {"read_id": "x", **chosen},
            "copy_check_open": chosen_open,
            "copy_forget": chosen_open,
        }.items():
            assert (await call(name, **message))["error"]["code"] == "unauthorized"


async def test_a_newer_copy_replaces_an_open_one(
    gateway: FakeGateway, setup: Setup
) -> None:
    """A device that has the newer value already is not asked for the older one."""
    jobs, entry = setup
    listed = {d["id"]: d for d in await jobs.async_copy_devices(entry.entry_id)}
    older: settings_copy.OpenCopy = {
        "label": "Eins",
        "type": listed[FIRST]["type"],
        "eep": "D2-01-01",
        "parameters": {"timer": 120.0, "timerLong": 1800.0},
    }
    await jobs.open_copies.async_add(entry.entry_id, {FIRST: older})
    for parameter in gateway.devices[1]["configuration"]["parameters"]:
        if parameter["key"] == "timer":
            parameter["value"] = 600.0
    read_id = jobs.async_copy_read(entry.entry_id, SOURCE)
    await _result(jobs)
    jobs.async_copy_check(read_id, ["timer"], [FIRST])
    check = await _result(jobs)
    assert not check["devices"][0]["changes"]
    assert await _waiting(jobs, entry) == {FIRST: {"timerLong": 1800.0}}


async def _open_one(
    gateway: FakeGateway, setup: Setup, settings: list[str], key: str
) -> None:
    """Leave these settings open for a device that answers again afterwards."""
    gateway.status[_configuration(key)] = 504
    check_id, _ = await _check(setup, settings, [key])
    await _write(setup[0], check_id)
    gateway.status.clear()


async def test_an_answer_without_settings_does_not_end_a_reminder(
    gateway: FakeGateway, setup: Setup
) -> None:
    """Only what the device is known to have is taken off the list."""
    jobs, entry = setup
    await _open_one(gateway, setup, ["timer"], FIRST)
    configuration = gateway.devices[1]["configuration"]
    gateway.devices[1]["configuration"] = {"parameters": []}
    await jobs.async_copy_check_open(entry.entry_id, [FIRST])
    check = await _result(jobs)
    assert check["devices"][0]["manual"] and not check["devices"][0]["changes"]
    assert await _waiting(jobs, entry) == {FIRST: {"timer": 600.0}}
    gateway.devices[1]["configuration"] = configuration
    check_id = await jobs.async_copy_check_open(entry.entry_id, [FIRST])
    await _result(jobs)
    await _write(jobs, check_id)
    assert await _waiting(jobs, entry) == {}


async def test_what_the_device_does_not_accept_stays_open(
    gateway: FakeGateway, setup: Setup
) -> None:
    """The other setting arrives and is off the list."""
    jobs, entry = setup
    older: settings_copy.OpenCopy = {
        "label": "Eins",
        "type": _type_of(await jobs.async_copy_devices(entry.entry_id), FIRST),
        "eep": "D2-01-01",
        "parameters": {"timer": 600.0, "timerLong": -5.0},
    }
    await jobs.open_copies.async_add(entry.entry_id, {FIRST: older})
    check_id = await jobs.async_copy_check_open(entry.entry_id, [FIRST])
    await _result(jobs)
    result = await _write(jobs, check_id)
    assert result["devices"][0]["changes"] == ["Timer: 300.0 s → 600.0 s"]
    assert await _waiting(jobs, entry) == {FIRST: {"timerLong": -5.0}}


def _type_of(listed: list[dict[str, Any]], key: str) -> str:
    """Return the type of a listed device."""
    return next(str(device["type"]) for device in listed if device["id"] == key)


async def test_half_an_emoji_in_a_name(gateway: FakeGateway, setup: Setup) -> None:
    """It can neither be sent to the page nor stored."""
    jobs, entry = setup
    gateway.devices[1]["friendlyId"] = "Eins \ud83d"
    listed = await jobs.async_copy_devices(entry.entry_id)
    json.dumps(listed, ensure_ascii=False).encode()
    await _open_one(gateway, setup, ["timer"], FIRST)
    json.dumps(await jobs.async_info(), ensure_ascii=False, default=str).encode()
    assert await _waiting(jobs, entry) == {FIRST: {"timer": 600.0}}


async def test_the_gateway_id_is_never_shown(
    gateway: FakeGateway, setup: Setup, caplog: pytest.LogCaptureFixture
) -> None:
    """It is the password of the gateway, and a name can hold it."""
    jobs, entry = setup
    for device in gateway.devices:
        device["friendlyId"] = f"{device['friendlyId']} {EURID}"
        device["productId"] = f"0040{EURID}"
    caplog.set_level("DEBUG", logger="custom_components.opus_greennet")
    caplog.clear()
    shown = [await jobs.async_copy_devices(entry.entry_id)]
    gateway.status[_configuration(FIRST)] = 504
    check_id, check = await _check(setup, ["timer"], [FIRST, SECOND])
    shown += [jobs.job, check, await _write(jobs, check_id), jobs.job]
    info = await jobs.async_info()
    assert info["copies"]
    shown += [info["copies"], caplog.text]
    assert EURID not in json.dumps(shown, default=str).upper()


async def test_a_stop_before_the_first_write_leaves_no_undo(
    gateway: FakeGateway, setup: Setup
) -> None:
    """There is nothing to undo then."""
    jobs, _ = setup
    check_id, _ = await _check(setup, ["timer"], [FIRST])
    with patch.object(jobs.open_copies, "async_add", side_effect=JobError("x")):
        jobs.async_gateway_restore(check_id)
        assert await _error(jobs) == "x"
    assert _writes(gateway) == []
    assert (await jobs.async_info())["backups"] == []


async def test_what_was_given_up_is_not_written(
    gateway: FakeGateway, setup: Setup
) -> None:
    """A check from before cannot be used any more."""
    jobs, entry = setup
    await _open_one(gateway, setup, ["timer"], FIRST)
    check_id = await jobs.async_copy_check_open(entry.entry_id, [FIRST])
    await _result(jobs)
    await jobs.async_copy_forget(entry.entry_id, [FIRST])
    with pytest.raises(JobError, match="check first"):
        jobs.async_gateway_restore(check_id)
    assert _writes(gateway) == []


async def test_nothing_starts_while_a_blind_is_measured(
    gateway: FakeGateway, setup: Setup
) -> None:
    """Its raised times must not get to other blinds or into a backup."""
    jobs, entry = setup
    before = _values(gateway, BLIND)
    times = async_blind_times(jobs.hass)
    await times.async_start(entry.entry_id, BLIND, 0, 200)
    assert _values(gateway, BLIND)["verticalMovementTime"] == 200
    with pytest.raises(JobError, match="being measured"):
        jobs.async_copy_read(entry.entry_id, BLIND)
    with pytest.raises(JobError, match="being measured"):
        await jobs.deviations.async_set(True)

    assert times.session is not None
    await times.async_cancel(times.session.number)
    assert _values(gateway, BLIND) == before
    jobs.async_copy_read(entry.entry_id, BLIND)
    await _result(jobs)


async def test_nothing_is_copied_from_a_blind_with_raised_times(
    gateway: FakeGateway, setup: Setup
) -> None:
    """Its earlier times could not be put back; other blinds are not affected."""
    jobs, entry = setup
    path = f"/devices/{BLIND}/configuration"
    times = async_blind_times(jobs.hass)
    await times.async_start(entry.entry_id, BLIND, 0, 200)
    assert times.session is not None
    gateway.status[path] = 502
    await times.async_cancel(times.session.number)
    gateway.status.clear()
    assert times.pending

    jobs.async_copy_read(entry.entry_id, BLIND.lower())
    assert "may still be too long" in await _error(jobs)
    jobs.async_copy_read(entry.entry_id, BLIND_2)
    await _result(jobs)

    await times.async_restore(entry.entry_id, BLIND)
    jobs.async_copy_read(entry.entry_id, BLIND)
    await _result(jobs)
