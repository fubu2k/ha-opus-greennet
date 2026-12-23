"""What the backup page does when Home Assistant, a file or the gateway fails."""

from __future__ import annotations

import asyncio
import json
import os
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest
from aiohttp import web
from homeassistant.auth.models import User
from homeassistant.components import websocket_api
from homeassistant.components.frontend import async_panel_exists
from homeassistant.components.http import HomeAssistantView
from homeassistant.config_entries import SIGNAL_CONFIG_ENTRY_CHANGED, ConfigEntryChange
from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.util.yaml import dump

from custom_components.opus_greennet.api import OpusConnectionError
from custom_components.opus_greennet.config_backup import (
    PANEL_URL_PATH,
    client,
    gateway_engine,
    gateway_restore,
    manager,
    store,
)
from custom_components.opus_greennet.config_backup.client import InternalClient
from custom_components.opus_greennet.config_backup.gateway_restore import DevicePlan
from custom_components.opus_greennet.config_backup.ha_engine import HAError
from custom_components.opus_greennet.config_backup.manager import (
    BackupManager,
    JobError,
)
from custom_components.opus_greennet.config_backup.saved_device import (
    SavedDevice,
    saved_devices,
)
from custom_components.opus_greennet.config_backup.store import (
    BackupFileError,
    BackupStore,
)
from tests.fake_gateway import FakeGateway, device_object
from tests.ha_helpers import setup_bridge
from tests.test_config_backup import (
    DEVICE,
    LINK,
    MINIMAL,
    PASSWORD,
    _finish,
    _gateway_backup,
    _learned_again,
    _writes,
    admin,
)

__all__ = ["admin"]

type Say = Callable[[str], None]


# -- Home Assistant ----------------------------------------------------------------


async def test_the_page_ignores_other_integrations(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Changes to entries of other integrations do not touch the sidebar."""
    hass.config.components.add("frontend")
    await setup_bridge(hass, gateway)
    assert async_panel_exists(hass, PANEL_URL_PATH)
    wanted = "custom_components.opus_greennet.config_backup._async_page_wanted"
    monkeypatch.setattr(wanted, lambda _: False)
    change = ConfigEntryChange.UPDATED
    for domain, shown in (("hue", True), ("opus_greennet", False)):
        entry = SimpleNamespace(domain=domain)
        async_dispatcher_send(hass, SIGNAL_CONFIG_ENTRY_CHANGED, change, entry)
        assert async_panel_exists(hass, PANEL_URL_PATH) is shown


async def test_internal_client_waits_for_the_result(
    hass: HomeAssistant,
    admin: User,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An event before the result is skipped; no answer at all is an error."""

    @websocket_api.websocket_command({"type": "test/event_first"})
    def event_first(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
        connection.send_event(msg["id"], {"result": "event"})
        connection.send_result(msg["id"], "result")

    @websocket_api.websocket_command({"type": "test/silent"})
    def silent(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
        """Never answer."""

    websocket_api.async_register_command(hass, event_first)
    websocket_api.async_register_command(hass, silent)
    internal = InternalClient(hass, admin)
    assert await internal.ws("test/event_first") == "result"
    monkeypatch.setattr(client, "COMMAND_TIMEOUT", 0.05)
    with pytest.raises(HAError, match="test/silent: no answer"):
        await internal.ws("test/silent")


async def test_internal_client_returns_plain_text(
    hass: HomeAssistant,
    admin: User,  # noqa: F811
) -> None:
    """An answer that is not JSON arrives as text, with its status."""

    class _TextView(HomeAssistantView):
        url = "/api/test_text"
        name = "api:test_text"

        async def get(self, request: web.Request) -> web.Response:
            return web.Response(status=500, text="broken")

    hass.http.register_view(_TextView())
    answer = await InternalClient(hass, admin).rest("GET", "/api/test_text")
    assert answer == (500, "broken")


# -- jobs --------------------------------------------------------------------------


async def test_a_crashed_job_names_no_details(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    """The page points to the log; the exception itself is only there."""
    jobs = BackupManager(hass)

    async def work(say: Say) -> dict[str, Any]:
        raise RuntimeError("internal detail")

    jobs._start("create", work)
    job = await _finish(jobs)
    assert job["state"] == "failed"
    assert job["error"] == "Unexpected error, see the Home Assistant log for details."
    assert "internal detail" in caplog.text


async def test_a_cancelled_job_does_not_stay_running(hass: HomeAssistant) -> None:
    """When Home Assistant stops, the job ends as failed."""
    jobs = BackupManager(hass)

    async def work(say: Say) -> dict[str, Any]:
        await asyncio.Event().wait()
        return {}

    jobs._start("create", work)
    await asyncio.sleep(0)
    with pytest.raises(JobError, match="Nothing can be deleted"):
        await jobs.async_delete("ha-20260101-000000-abcd")
    assert jobs._task is not None
    jobs._task.cancel()
    job = await _finish(jobs)
    assert (job["state"], job["error"]) == ("failed", "The job was cancelled.")


async def test_the_output_of_a_job_is_limited(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Endless output does not fill the memory."""
    monkeypatch.setattr(manager, "MAX_LINES", 2)
    jobs = BackupManager(hass)

    async def work(say: Say) -> dict[str, Any]:
        for number in range(5):
            say(str(number))
        return {}

    jobs._start("create", work)
    assert (await _finish(jobs))["lines"] == ["0", "1"]


async def test_nothing_is_saved_without_a_gateway(
    hass: HomeAssistant,
    admin: User,  # noqa: F811
) -> None:
    """A backup without any gateway would be of no use."""
    jobs = BackupManager(hass)
    jobs.async_create(admin, everything=False)
    job = await _finish(jobs)
    assert job["error"] == "No OPUS gateway is set up, there is nothing to back up."
    assert not jobs.store.folder.exists()


def test_a_blueprint_is_the_same_with_its_defaults_written_out() -> None:
    """Home Assistant before 2026.12 adds them when it saves a blueprint."""
    head = "blueprint:\n  name: A\n  domain: script\n"
    short = head + "  input:\n    x:\n      selector:\n        entity:\n"
    long = head + (
        "  input:\n    x:\n      selector:\n"
        "        entity:\n          multiple: false\n          reorder: false\n"
    )
    loaded = manager._load_blueprint(short)
    assert loaded == manager._load_blueprint(dump(loaded))
    assert loaded == manager._load_blueprint(long)
    assert manager._load_blueprint(head)["blueprint"]["input"] == {}
    # Not a blueprint, or one that Home Assistant would refuse: as it is.
    assert manager._load_blueprint("- a") == ["a"]
    assert manager._load_blueprint("a: 1") == {"a": 1}


def test_a_crafted_blueprint_does_not_stall_the_comparison() -> None:
    """Nested aliases would make the defaults an endless task."""
    lines = ["blueprint:", "  name: A", "  x0: &a0 {k: 1}"]
    lines += [f"  x{n}: &a{n} [*a{n - 1}, *a{n - 1}]" for n in range(1, 60)]
    assert manager._load_blueprint("\n".join(lines))["blueprint"]["name"] == "A"


# -- files -------------------------------------------------------------------------


def test_a_failed_write_leaves_nothing_behind(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A full disk does not leave half a backup in the list."""

    def full(_: int) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(os, "fsync", full)
    files = BackupStore(tmp_path / "backups")
    with pytest.raises(OSError, match="No space left"):
        files.write("ha", b"{}")
    assert list(files.folder.iterdir()) == []


def test_a_file_with_the_wrong_ending_is_not_listed(tmp_path: Path) -> None:
    """Only files that can also be opened again are offered."""
    files = BackupStore(tmp_path)
    (tmp_path / "ha-20260101-000000-abcd.txt").write_text(json.dumps(MINIMAL))
    assert files.describe_all() == []


def test_damaged_backups_are_refused(tmp_path: Path) -> None:
    """An unknown kind of configuration and a broken device list."""
    config = {"kind": "shell", "key": "1", "entity_id": "shell.x", "config": {}}
    with pytest.raises(BackupFileError, match=r"damaged \(configs\)"):
        store.parse_ha_backup(json.dumps({**MINIMAL, "configs": [config]}).encode())
    content = {
        "format": gateway_engine.FORMAT_NAME,
        "version": gateway_engine.FORMAT_VERSION,
        "devices": ["x"],
    }
    data = store.encrypt(json.dumps(content).encode(), PASSWORD)
    with pytest.raises(BackupFileError, match="gateway backup is damaged"):
        store.parse_gateway_backup(data, PASSWORD)


# -- the gateway through the manager -------------------------------------------------


async def test_without_the_device_list_there_is_no_backup(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """The job fails with the reason and leaves no file."""
    entry = await setup_bridge(hass, gateway)
    jobs = BackupManager(hass)
    gateway.drop_connection.add("/devices")
    jobs.async_gateway_create(entry.entry_id, PASSWORD, radio=False)
    job = await _finish(jobs)
    assert job["state"] == "failed" and job["error"].startswith("/devices: ")
    assert not jobs.store.folder.exists()


async def test_an_unexpected_read_error_is_logged_and_reported(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The backup carries on with other documents, whatever went wrong."""
    coordinator: Any = SimpleNamespace(client=SimpleNamespace())
    coordinator.client.async_get = AsyncMock(side_effect=ValueError("odd"))
    reader = manager._GatewayReader(coordinator)
    caplog.set_level("DEBUG")
    with pytest.raises(gateway_engine.GatewayError, match="/devices: odd"):
        await reader.get("/devices")
    assert "Gateway backup read failed" in caplog.text


async def test_a_gateway_check_stops_on_a_wrong_choice_or_a_dead_gateway(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """Neither leaves a check behind that could be written back."""
    jobs, entry_id, backup_id = await _gateway_backup(hass, gateway)
    check_id = jobs.async_gateway_check(entry_id, backup_id, PASSWORD, ["0511FFFF"])
    job = await _finish(jobs)
    assert job["error"] == "A selected device is not in the backup."
    gateway.drop_connection.add("/devices")
    second = jobs.async_gateway_check(entry_id, backup_id, PASSWORD, [DEVICE])
    job = await _finish(jobs)
    assert job["error"].startswith("The gateway does not answer: ")
    for failed in (check_id, second):
        with pytest.raises(JobError, match="Please check first"):
            jobs.async_gateway_restore(failed)


async def test_a_device_that_vanished_after_the_check_is_not_written(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """An answer without the device counts as not reachable."""
    jobs, entry_id, backup_id = await _gateway_backup(hass, gateway)
    gateway.devices.append(_learned_again(gateway.eurid))
    check_id = jobs.async_gateway_check(entry_id, backup_id, PASSWORD, [DEVICE])
    assert (await _finish(jobs))["result"]["devices"][0]["changes"]
    gateway.responses[f"/devices/{DEVICE}"] = {"header": {"httpStatus": 200}}
    jobs.async_gateway_restore(check_id)
    (result,) = (await _finish(jobs))["result"]["devices"]
    assert result["changes"] == []
    assert result["errors"] == [
        "Not reachable. Nothing was written, please check again."
    ]
    assert _writes(gateway) == []


async def test_an_unchanged_device_is_not_mentioned_after_a_restore(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """Without differences there is nothing to write and nothing to show."""
    gateway.devices = [device_object(DEVICE, "D2-01-0E", friendly_id="Lamp")]
    entry = await setup_bridge(hass, gateway)
    jobs = BackupManager(hass)
    jobs.async_gateway_create(entry.entry_id, PASSWORD, radio=False)
    backup_id = (await _finish(jobs))["result"]["backup_id"]
    check_id = jobs.async_gateway_check(entry.entry_id, backup_id, PASSWORD, [DEVICE])
    await _finish(jobs)
    jobs.async_gateway_restore(check_id)
    assert (await _finish(jobs))["result"] == {"devices": [], "missing": []}
    assert _writes(gateway) == []


async def test_a_gateway_backup_opens_while_the_entry_is_not_loaded(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """A gateway that is not loaded is not asked."""
    jobs, entry_id, backup_id = await _gateway_backup(hass, gateway)
    await hass.config_entries.async_unload(entry_id)
    gateway.requests.clear()
    shown = await jobs.async_gateway_show(backup_id, PASSWORD)
    assert [d["present_on"] for d in shown["devices"]] == [[]]
    assert shown["unreachable"] == [] and gateway.requests == []


# -- reading the gateway -------------------------------------------------------------


class _Gateway:
    """Answers with the given documents; anything else fails."""

    def __init__(self, documents: dict[str, Any]) -> None:
        self.documents = documents
        self.asked: list[str] = []

    async def get(self, path: str, *, timeout: float = 15.0, query: str = "") -> Any:
        key = path + (f"?{query}" if query else "")
        self.asked.append(key)
        if key not in self.documents:
            raise gateway_engine.GatewayError(f"{key}: down")
        return self.documents[key]


async def _read(documents: dict[str, Any]) -> tuple[dict[str, Any], _Gateway]:
    gateway = _Gateway({"/system/info": {}, **documents})
    backup = await gateway_engine.read_gateway(
        gateway, radio=True, progress=lambda _: None, pause=AsyncMock()
    )
    return backup, gateway


async def test_an_odd_device_list_is_an_error_not_an_empty_gateway() -> None:
    """An empty backup would look like a gateway without devices."""
    with pytest.raises(gateway_engine.GatewayError, match="no device list"):
        await _read({"/devices": {"devices": {}}})


async def test_optional_documents_may_fail() -> None:
    """States, heating zones and calendars are noted and the rest is saved."""
    actuator = {"deviceId": "0000AA01", "linkTables": {"inbound": []}}
    documents: dict[str, Any] = {
        "/devices": {"devices": [actuator]},
        "/devices/0000AA01/configuration": "odd",
        "/devices/0000AA01/linkTables": {"linkTables": {}},
    }
    backup, gateway = await _read(documents)
    # The device has no repeater, so it is not asked for one.
    assert not any("repeaterState" in path for path in gateway.asked)
    assert backup["radio_reads"]["0000AA01"]["configuration"] == "odd"
    assert backup["states"] is None and backup["calendars"] == {}
    failed = [error["path"] for error in backup["errors"]]
    assert failed == ["/devices/states", "/devices?category=Heating"]

    documents["/devices?category=Heating"] = {"devices": []}
    backup, _ = await _read(documents)
    assert [error["path"] for error in backup["errors"]] == ["/devices/states"]

    documents["/devices?category=Heating"] = {"devices": [{"deviceId": "0000CC03"}]}
    backup, _ = await _read(documents)
    assert backup["errors"][-1]["path"] == "/devices/0000CC03/calendar"
    assert backup["calendars"] == {}


def test_the_summary_tells_a_plain_backup_from_a_full_one() -> None:
    """Errors are listed, and a backup without radio reads says so."""
    errors = [{"path": "/devices/states", "error": "down"}]
    lines = gateway_engine.summary({"devices": [], "radio": False, "errors": errors})
    assert "Radio readout: not done (gateway cache only)" in lines
    assert "States: no" in lines
    assert lines[-2:] == ["Errors: 1", "  /devices/states: down"]


# -- comparing and writing one device ------------------------------------------------


def _saved(**changes: Any) -> SavedDevice:
    fields: dict[str, Any] = {
        "device_id": DEVICE,
        "name": "Lamp",
        "location": "Bath",
        "eep": "D2-01-0E",
        "actuator": True,
        "parameters": {},
        "links": {"inbound": [], "outbound": []},
        **changes,
    }
    return SavedDevice(**fields)


PRESENT = {
    "deviceId": DEVICE,
    "friendlyId": "Lamp",
    "location": "Bath",
    "eeps": [{"eep": "D2-01-0E"}],
}


def _settings(**values: Any) -> dict[str, Any]:
    rows = [{"key": key, "value": value} for key, value in values.items()]
    return {"configuration": {"parameters": rows}}


def _coordinator(**answers: Any) -> Any:
    """Return a coordinator that answers with the given documents or errors."""
    names = (
        "async_get_device_configuration",
        "async_get_device_parameters",
        "async_get_device_link_tables",
        "async_rename_gateway_device",
        "async_set_device_configuration",
        "async_set_device_link_tables",
    )
    mocks = {}
    for name in names:
        answer = answers.get(name.removeprefix("async_"))
        failed = isinstance(answer, Exception)
        mocks[name] = (
            AsyncMock(side_effect=answer) if failed else AsyncMock(return_value=answer)
        )
    return SimpleNamespace(**mocks)


def test_a_device_without_a_valid_id_is_left_out_of_the_list() -> None:
    """Its ID would end up in a path of the gateway."""
    devices = [{"deviceId": "../x"}, PRESENT]
    assert list(saved_devices({"devices": devices})) == [DEVICE]


def test_a_link_without_parameters_is_written_without_them() -> None:
    """Nothing is added that the backup does not hold."""
    link = {"deviceId": "FEF00001", "eep": "D2-01-0E"}
    merged, _, manual = gateway_restore.merge_links([], [link])
    assert merged == [link] and manual == []


async def test_a_sensor_is_left_to_the_user() -> None:
    """It sleeps, so its settings are not read over the radio."""
    coordinator = _coordinator()
    saved = _saved(actuator=False, parameters={"interval": 5})
    plan = await gateway_restore.async_plan(coordinator, saved, PRESENT)
    assert plan.changes == [] and "sensor" in plan.manual[0]
    plan = await gateway_restore.async_plan(
        coordinator, _saved(actuator=False), PRESENT
    )
    assert plan.changes == plan.manual == plan.errors == []
    coordinator.async_get_device_configuration.assert_not_called()


async def test_a_device_that_is_not_ready_yet_is_left_alone() -> None:
    """The gateway lists it already, but answers 404 when asked for it."""
    coordinator = _coordinator()
    now = {**PRESENT, "operable": False, "friendlyId": "Other"}
    plan = await gateway_restore.async_plan(coordinator, _saved(name="Saved"), now)
    assert plan.changes == [] and plan.name is None
    assert "still reading in" in plan.errors[0]
    coordinator.async_get_device_configuration.assert_not_called()


async def test_a_device_without_saved_settings_is_not_asked_for_them() -> None:
    """Nothing to compare means no radio traffic."""
    coordinator = _coordinator()
    plan = await gateway_restore.async_plan(coordinator, _saved(), PRESENT)
    assert plan.changes == plan.manual == plan.errors == []
    coordinator.async_get_device_configuration.assert_not_called()
    coordinator.async_get_device_link_tables.assert_not_called()


async def test_equal_settings_need_no_list_of_allowed_values() -> None:
    """The second radio read is saved when nothing differs."""
    coordinator = _coordinator(get_device_configuration=_settings(timer=5))
    saved = _saved(parameters={"timer": 5, "lastVerticalMovementTime": 9})
    plan = await gateway_restore.async_plan(coordinator, saved, PRESENT)
    assert plan.changes == plan.manual == plan.errors == []
    coordinator.async_get_device_parameters.assert_not_called()


async def test_only_allowed_and_really_different_values_are_written() -> None:
    """Rounding by the device is no difference, an unknown value no write."""
    coordinator = _coordinator(
        get_device_configuration=_settings(
            ledColor="red", timer=5.0, rampingTime=1.0, dimmerMode="a"
        ),
        get_device_parameters={
            "parameters": [
                {"key": "ledColor", "values": [{"value": "red"}, {"value": "green"}]},
                {
                    "key": "timer",
                    "values": [{"range": {"min": 0, "max": 9, "step": 0.5}}],
                },
                {"key": "rampingTime", "values": [{"range": {"min": 0, "max": 9}}]},
                {"key": "dimmerMode", "values": [{"value": "a"}]},
            ]
        },
    )
    parameters = {
        "ledColor": "green",
        "timer": 5.1,
        "rampingTime": 2.0,
        "dimmerMode": "b",
        "gone": 1,
    }
    plan = await gateway_restore.async_plan(
        coordinator, _saved(parameters=parameters), PRESENT
    )
    assert plan.parameters == {"ledColor": "green", "rampingTime": 2.0}
    assert plan.changes == ["LED colour: red → green", "Dimming ramp: 1.0 → 2.0"]
    assert [line.split(":")[0] for line in plan.manual] == [
        "Dimming mode = b",
        "gone = 1",
    ]


async def test_a_device_that_does_not_answer_is_an_error() -> None:
    """Settings and links are reported on their own, nothing is planned."""
    down = OpusConnectionError("down")
    coordinator = _coordinator(
        get_device_configuration=down, get_device_link_tables=down
    )
    saved = _saved(parameters={"timer": 5}, links={"inbound": [LINK], "outbound": []})
    plan = await gateway_restore.async_plan(coordinator, saved, PRESENT)
    assert plan.writes == (None, {}, None)
    assert plan.errors == [
        "Settings cannot be read: down",
        "Links cannot be read: down",
    ]


async def test_only_what_was_planned_is_sent() -> None:
    """Each part of a plan is written on its own."""
    calls = {
        "name": "async_rename_gateway_device",
        "parameters": "async_set_device_configuration",
        "tables": "async_set_device_link_tables",
    }
    values: dict[str, Any] = {
        "name": "Lamp",
        "parameters": {"timer": 5},
        "tables": {"inbound": [LINK], "outbound": []},
    }
    for part, wanted in calls.items():
        coordinator = _coordinator()
        plan = DevicePlan(DEVICE, "Lamp", **{part: values[part]})
        assert await gateway_restore.async_apply(coordinator, plan, print) == []
        sent = {name for name in calls.values() if getattr(coordinator, name).called}
        assert sent == {wanted}
