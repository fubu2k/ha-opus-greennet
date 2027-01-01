"""Sensors that tell whether the installation and its backups are all right."""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import restore_state
from homeassistant.helpers.restore_state import RestoredExtraData, StoredState
from homeassistant.util import dt as dt_util

from custom_components.opus_greennet import health_sensors
from custom_components.opus_greennet.config_backup import DATA_MANAGER, copies
from custom_components.opus_greennet.config_backup.health import BackupState
from custom_components.opus_greennet.config_backup.manager import BackupManager
from custom_components.opus_greennet.const import DOMAIN
from custom_components.opus_greennet.health_sensors import (
    OpusGreenNetBackupStateSensor,
    OpusGreenNetSystemStateSensor,
)
from custom_components.opus_greennet.start_page import PANEL_FILE
from custom_components.opus_greennet.system_check import standing
from custom_components.opus_greennet.system_check.accepted import async_set_accepted
from custom_components.opus_greennet.system_check.checks import Status
from custom_components.opus_greennet.system_check.standing import (
    CHECK_EVERY,
    SAME_WITHIN,
    SETTLE,
    Standing,
    findings,
)
from tests.fake_gateway import EURID, FakeGateway, device_object
from tests.ha_helpers import seed_restored_states, setup_bridge, wait_until
from tests.test_backup_api import manager
from tests.test_backup_automatic import (
    KEEP,
    PASSWORD,
    _english,
    _night,
    _quick_scrypt,
    ready,
)
from tests.test_config_backup import admin

__all__ = ["_english", "_quick_scrypt", "admin", "manager", "ready"]

START = datetime(2026, 12, 25, 10, tzinfo=UTC)
WEAK = {"a/reception_weak": ("Dose", Status.ATTENTION)}
FAULT = {"b/device_fault": ("Lampe", Status.PROBLEM)}
DEVICE = "0581AB01"


def _state(hass: HomeAssistant, key: str) -> State:
    entity_id = er.async_get(hass).async_get_entity_id(
        "sensor", DOMAIN, f"{EURID}_{key}"
    )
    assert entity_id is not None
    state = hass.states.get(entity_id)
    assert state is not None
    return state


def _sensor(hass: HomeAssistant, key: str) -> Any:
    return hass.data["entity_components"]["sensor"].get_entity(
        _state(hass, key).entity_id
    )


async def _look(hass: HomeAssistant, key: str = "system_state") -> State:
    sensor = _sensor(hass, key)
    await sensor._async_safely(sensor._async_look)
    return _state(hass, key)


def _device(*links: str, dbm: int = -60) -> dict[str, Any]:
    return device_object(
        DEVICE,
        "D2-01-01",
        friendly_id="Dose",
        dbm=dbm,
        linkTables={
            "inbound": [{"deviceId": link} for link in links],
            "outbound": [{"deviceId": EURID}],
        },
    )


# -- what stands out, and since when ---------------------------------------------


def test_only_what_two_checks_in_a_row_find_is_reported() -> None:
    checked = Standing()
    checked.update(WEAK, START)
    assert checked.names() == [] and checked.status is Status.OK
    checked.update({}, START + CHECK_EVERY)
    checked.update(WEAK, START + 2 * CHECK_EVERY)
    assert checked.names() == []
    # A check in between, by a tick on the page, does not count as the next one.
    checked.update(WEAK, START + 2 * CHECK_EVERY + timedelta(minutes=1))
    assert checked.names() == []
    checked.update(WEAK, START + 3 * CHECK_EVERY)
    assert checked.names() == ["Dose"] and checked.status is Status.ATTENTION
    assert checked.since() == START + 3 * CHECK_EVERY


def test_what_comes_back_within_a_day_is_not_new() -> None:
    checked = Standing()
    checked.update(WEAK, START)
    checked.update(WEAK, START + SETTLE)
    checked.update({}, START + CHECK_EVERY * 2)
    assert checked.status is Status.OK and checked.since() is None
    checked.update(WEAK, START + timedelta(hours=20))
    assert checked.names() == ["Dose"] and checked.since() == START + SETTLE
    later = START + timedelta(hours=20) + SAME_WITHIN
    checked.update({}, later)
    assert checked.items == {}


def test_what_comes_back_after_a_day_without_a_check_is_new() -> None:
    checked = Standing()
    checked.update(FAULT, START)
    checked.update(FAULT, START + SETTLE)
    checked.update({}, START + CHECK_EVERY * 2)
    # The gateway was off meanwhile, so nothing was tidied up.
    later = START + timedelta(days=3)
    checked.update(FAULT, later)
    assert checked.status is Status.OK
    checked.update(FAULT, later + CHECK_EVERY)
    assert checked.since() == later + CHECK_EVERY


def test_a_problem_comes_first_and_has_a_time_of_its_own() -> None:
    checked = Standing()
    checked.update(FAULT, START)
    checked.update(FAULT, START + SETTLE)
    checked.update(FAULT | WEAK, START + SETTLE * 2)
    checked.update(FAULT | WEAK, START + SETTLE * 3)
    assert checked.names() == ["Lampe", "Dose"]
    assert checked.names(Status.PROBLEM) == ["Lampe"]
    assert checked.status is Status.PROBLEM
    assert checked.since() == START + SETTLE * 3
    assert checked.since(Status.PROBLEM) == START + SETTLE
    first = {"name": "Lampe", "since": (START + SETTLE).isoformat()}
    second = {"name": "Dose", "since": (START + SETTLE * 3).isoformat()}
    assert checked.each() == [first, second]
    assert checked.each(Status.PROBLEM) == [first]


def test_it_is_the_same_after_a_restart() -> None:
    checked = Standing()
    checked.update(FAULT, START)
    checked.update(FAULT | WEAK, START + SETTLE)
    again = Standing()
    again.restore(checked.as_dict())
    assert again.items == checked.items


def test_a_file_can_hold_anything() -> None:
    good = {"name": "a", "status": "problem", "first": START.isoformat()}
    checked = Standing()
    checked.restore("x")
    checked.restore(
        {
            "a": 1,
            "b": good,
            "c": {**good, "last": START.isoformat(), "status": "ok"},
            "d": {**good, "last": START.isoformat(), "name": None},
            "e": {**good, "last": "2999-01-01T00:00:00+00:00"},
        }
    )
    assert list(checked.items) == ["e"]
    assert checked.items["e"].last <= dt_util.utcnow()


def test_a_problem_that_gets_worse_never_looks_fine() -> None:
    def device(code: str, status: str) -> dict[str, Any]:
        finding = {"code": code, "status": status, "accepted": False, "values": {}}
        return {"device_id": "a", "name": "Dose", "findings": [finding]}

    weak = findings([device("reception_weak", "attention")])
    worse = findings([device("reception_unusable", "problem")])
    checked = Standing()
    checked.update(weak, START)
    checked.update(weak, START + CHECK_EVERY)
    checked.update(worse, START + CHECK_EVERY * 2)
    assert checked.status is Status.ATTENTION and checked.names() == ["Dose"]
    checked.update(worse, START + CHECK_EVERY * 3)
    assert checked.status is Status.PROBLEM and checked.names() == ["Dose"]
    assert checked.since() == START + CHECK_EVERY * 3


def test_findings_that_count() -> None:
    def finding(code: str, status: str, accepted: bool = False, **values: Any) -> dict:
        return {"code": code, "status": status, "accepted": accepted, "values": values}

    device = {
        "device_id": "a",
        "name": "Dose",
        "findings": [
            finding("reception_weak", "attention", accepted=True),
            finding("reception_by_repeater", "ok"),
            finding("not_added", "unknown"),
            finding("link_unknown", "attention", id_end="1234"),
            finding("link_deleted", "attention", id_end="5678"),
        ],
    }
    assert findings([device]) == {
        "a/link_1234": ("Dose", Status.ATTENTION),
        "a/link_5678": ("Dose", Status.ATTENTION),
    }


# -- the state of the installation -------------------------------------------------


async def test_the_system_state_follows_check_ticks_and_outages(
    hass: HomeAssistant, gateway: FakeGateway, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(standing, "SETTLE", timedelta(0))
    gateway.system_info = {"baseId": "FF9A0000"}
    gateway.devices = [_device()]
    entry = await setup_bridge(hass, gateway)
    # Nothing is claimed before the first check.
    assert _state(hass, "system_state").state == "unknown"
    gateway.request_queries.clear()
    gateway.requests.clear()
    assert (await _look(hass)).state == "ok"
    # From the memory of the gateway: no refresh, nothing by radio.
    assert [path for _, path, _ in gateway.requests] == ["/devices"]
    assert not any(query for _, _, query in gateway.request_queries)

    gateway.devices = [_device("FEF01234", dbm=-84)]
    assert (await _look(hass)).state == "ok"
    state = await _look(hass)
    assert state.state == "attention"
    assert state.attributes["devices"] == ["Dose"]
    assert state.attributes["problems"] == []
    assert state.attributes["problem_since"] is None
    since = state.attributes["since"]
    assert dt_util.parse_datetime(since) is not None

    coordinator = entry.runtime_data.coordinator
    result = [
        {"code": "reception_weak", "values": {"dbm": -84, "typical": False}},
        {"code": "link_unknown", "values": {"id_end": "1234"}},
    ]
    # Ticked off on the page: at once, and without asking the gateway.
    gateway.requests.clear()
    assert await async_set_accepted(hass, entry.entry_id, DEVICE, result, coordinator)
    await wait_until(lambda: _state(hass, "system_state").state == "ok")
    assert _state(hass, "system_state").attributes["since"] is None
    assert gateway.requests == []

    coordinator._connection._set_available(False)
    await hass.async_block_till_done()
    assert _state(hass, "system_state").state == "offline"
    assert (await _look(hass)).state == "offline"
    coordinator._connection._set_available(True)
    await hass.async_block_till_done()
    assert _state(hass, "system_state").state == "ok"


async def test_no_answer_and_unread_ticks_change_nothing(
    hass: HomeAssistant, gateway: FakeGateway, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger=health_sensors.__name__)
    gateway.devices = [_device()]
    entry = await setup_bridge(hass, gateway)
    coordinator = entry.runtime_data.coordinator
    accepted, coordinator.accepted_findings = coordinator.accepted_findings, None
    entry._async_set_state(hass, ConfigEntryState.SETUP_IN_PROGRESS, None)
    assert (await _look(hass)).state == "unknown"
    entry._async_set_state(hass, ConfigEntryState.LOADED, None)
    coordinator.accepted_findings = accepted
    # A gateway that is just starting lists nothing.
    gateway.devices = []
    assert (await _look(hass)).state == "unknown"
    with patch(
        "custom_components.opus_greennet.health_sensors.async_check_gateway",
        AsyncMock(side_effect=ValueError),
    ):
        assert (await _look(hass)).state == "unknown"
    assert "The state of the installation is not known" in caplog.text
    assert "system_state: waits for the end of the setup" in caplog.text
    assert "system_state: nothing found out reason=" in caplog.text
    gateway.devices = [_device()]
    await _look(hass)
    assert "system_state: looked state=ok since=None devices=1" in caplog.text


class _Clock:
    """Moves the time that the sensors see."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.now = dt_util.utcnow()
        monkeypatch.setattr(health_sensors.dt_util, "utcnow", lambda: self.now)

    def next_check(self) -> None:
        self.now += CHECK_EVERY


@pytest.mark.parametrize("trouble", ["empty", "refused", "error"])
async def test_the_system_state_is_unknown_after_three_failed_checks(
    hass: HomeAssistant,
    gateway: FakeGateway,
    monkeypatch: pytest.MonkeyPatch,
    trouble: str,
) -> None:
    """The gateway is connected but tells nothing about its devices."""
    clock = _Clock(monkeypatch)
    gateway.devices = [_device()]
    entry = await setup_bridge(hass, gateway)
    coordinator = entry.runtime_data.coordinator
    sensor = _sensor(hass, "system_state")
    assert (await _look(hass)).state == "ok"

    async def fail() -> str:
        clock.next_check()
        if trouble == "error":
            check = AsyncMock(side_effect=ValueError)
            with patch.object(health_sensors, "async_check_gateway", check):
                return (await _look(hass)).state
        return (await _look(hass)).state

    if trouble == "empty":
        gateway.devices = []
    elif trouble == "refused":
        gateway.status["/devices"] = 500
    assert [await fail() for _ in range(2)] == ["ok", "ok"]
    # A lost connection is shown as such, and its time does not count.
    coordinator._connection._set_available(False)
    clock.next_check()
    assert (await _look(hass)).state == "offline"
    coordinator._connection._set_available(True)
    assert [await fail() for _ in range(4)] == ["ok", "ok", "unknown", "unknown"]
    assert sensor.extra_restore_state_data.as_dict()["known"] is False
    # What the page tells in between is no check.
    await sensor._async_safely(sensor._async_changes)
    assert _state(hass, "system_state").state == "unknown"

    gateway.devices = [_device()]
    gateway.status.clear()
    clock.next_check()
    assert (await _look(hass)).state == "ok"
    assert sensor.extra_restore_state_data.as_dict()["known"] is True


async def test_without_the_ticks_only_faults_count(
    hass: HomeAssistant, gateway: FakeGateway, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(standing, "SETTLE", timedelta(0))
    gateway.devices = [_device("FEF01234")]
    entry = await setup_bridge(hass, gateway)
    # The file could not be read.
    entry.runtime_data.coordinator.accepted_findings = None
    await _look(hass)
    assert (await _look(hass)).state == "ok"
    gateway.devices = [_device("FEF01234", dbm=-97)]
    await _look(hass)
    assert (await _look(hass)).state == "problem"


async def test_a_tick_is_no_second_check(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    gateway.devices = [_device("FEF01234")]
    await setup_bridge(hass, gateway)
    await _look(hass)
    sensor = _sensor(hass, "system_state")
    sensor._checked_at -= CHECK_EVERY
    for item in sensor._devices.items.values():
        item.first = item.last = sensor._checked_at
    assert sensor._devices.items
    await sensor._async_safely(sensor._async_ticks)
    assert _state(hass, "system_state").state == "ok"


def _saved(entity_id: str, state: str, extra: Any, **attributes: Any) -> StoredState:
    return StoredState(
        State(entity_id, state, attributes), RestoredExtraData(extra), dt_util.utcnow()
    )


async def test_a_restart_reports_nothing_twice(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    gateway.devices = [_device()]
    entry = await setup_bridge(hass, gateway)
    entity_id = _state(hass, "system_state").entity_id
    sensor: OpusGreenNetSystemStateSensor = _sensor(hass, "system_state")
    sensor._known = True
    sensor._devices.update(FAULT, START)
    sensor._devices.update(FAULT, START + SETTLE)
    sensor._changes = {"mark": ("Dose", START)}
    extra = sensor.extra_restore_state_data.as_dict()
    seed_restored_states(hass, {entity_id: _saved(entity_id, "problem", extra)})
    with patch.object(
        restore_state.RestoreStateData, "async_restore_entity_removed", lambda *_: None
    ):
        await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    state = _state(hass, "system_state")
    assert state.state == "problem"
    assert state.attributes["devices"] == ["Lampe"]
    assert state.attributes["unexpected_changes"] == ["Dose"]
    assert state.attributes["since"] == (START + SETTLE).isoformat()


# -- the backups -------------------------------------------------------------------


@pytest.fixture
async def backups(
    hass: HomeAssistant,
    ready: BackupManager,  # noqa: F811
) -> BackupManager:
    """Load the gateway again, now with the page for the backups."""
    hass.data[DATA_MANAGER] = ready
    (entry,) = hass.config_entries.async_entries(DOMAIN)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    return ready


async def _shows(hass: HomeAssistant, key: str, value: str) -> State:
    """Wait for the sensor: the signal has to bring it here on its own."""
    await wait_until(lambda: _state(hass, key).state == value)
    return _state(hass, key)


async def test_without_the_page_there_is_only_the_system_state(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    await setup_bridge(hass, gateway)
    registry = er.async_get(hass)
    assert registry.async_get_entity_id("sensor", DOMAIN, f"{EURID}_system_state")
    for key in ("backup_state", "last_backup"):
        assert not registry.async_get_entity_id("sensor", DOMAIN, f"{EURID}_{key}")


async def test_the_backup_sensors_follow_the_backups(
    hass: HomeAssistant, backups: BackupManager
) -> None:
    state = await _shows(hass, "backup_state", "missing")
    assert list(state.attributes["problems"]) == ["missing"]
    assert _state(hass, "last_backup").state == "unknown"

    await backups.automatic.async_set(True, **KEEP)
    state = await _shows(hass, "backup_state", "ok")
    assert state.attributes["problems"] == {}
    await wait_until(lambda: _state(hass, "last_backup").state != "unknown")
    state = _state(hass, "last_backup")
    made = dt_util.parse_datetime(state.state)
    assert made and abs(dt_util.now() - made) < timedelta(minutes=1)
    assert state.attributes["home_assistant"] is None

    (backup,) = (await backups.async_info())["backups"]
    path = backups.store.path(backup["id"])
    whole = path.read_bytes()
    path.write_bytes(whole[:-1] + bytes([whole[-1] ^ 1]))
    assert (await _look(hass, "backup_state")).state == "damaged"
    assert (await _look(hass, "last_backup")).state == "unknown"
    path.write_bytes(whole)
    assert (await _look(hass, "backup_state")).state == "ok"

    await backups.async_delete(backup["id"])
    await _shows(hass, "backup_state", "missing")


async def test_backups_that_cannot_be_read_are_unknown_after_a_while(
    hass: HomeAssistant, backups: BackupManager, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Many looks right after each other count as one."""
    keys = ("backup_state", "last_backup")
    await backups.automatic.async_set(True, **KEEP)
    await _shows(hass, "backup_state", "ok")
    good = [(await _look(hass, key)).state for key in keys]
    clock = _Clock(monkeypatch)
    with patch.object(backups.store, "describe_all", side_effect=OSError("disk")):
        for _ in range(3):
            assert [(await _look(hass, key)).state for key in keys] == good
        clock.next_check()
        assert [(await _look(hass, key)).state for key in keys] == good
        clock.next_check()
        assert [(await _look(hass, key)).state for key in keys] == ["unknown"] * 2
        assert _state(hass, "last_backup").attributes["home_assistant"] is None
    assert [(await _look(hass, key)).state for key in keys] == good


async def test_a_problem_is_not_new_after_a_restart_with_an_unknown_state(
    hass: HomeAssistant, backups: BackupManager
) -> None:
    entity_id = _state(hass, "backup_state").entity_id
    (entry,) = hass.config_entries.async_entries(DOMAIN)
    since = START.isoformat()
    seed_restored_states(
        hass,
        {entity_id: _saved(entity_id, "unknown", {}, problems={"missing": since})},
    )
    with patch.object(
        restore_state.RestoreStateData, "async_restore_entity_removed", lambda *_: None
    ):
        await hass.config_entries.async_reload(entry.entry_id)
    state = await _shows(hass, "backup_state", "missing")
    assert state.attributes["problems"] == {"missing": since}


async def test_a_failed_night_counts_after_the_last_attempt(
    hass: HomeAssistant,
    gateway: FakeGateway,
    backups: BackupManager,
) -> None:
    await backups.automatic.async_set(True, **KEEP)
    await _shows(hass, "backup_state", "ok")
    entry_id = backups.gateways()[0]["entry_id"]
    with patch.object(
        backups, "async_read_stored", AsyncMock(side_effect=OSError("no"))
    ):
        await _night(backups)
        assert await backups.automatic.async_outcome(entry_id) is None
        assert (await _look(hass, "backup_state")).state == "ok"
        await _night(backups, attempt=4)
        state = await _shows(hass, "backup_state", "failed")
        # The next night: it is not solved before an attempt works.
        await _night(backups)
        await hass.async_block_till_done()
        assert (await _look(hass, "backup_state")) == state
    await _night(backups)
    await _shows(hass, "backup_state", "ok")


async def test_an_incomplete_backup_counts_until_there_is_a_complete_one(
    hass: HomeAssistant, backups: BackupManager
) -> None:
    # Also one made by hand while the automatic backup is off.
    made = (
        "custom_components.opus_greennet.config_backup"
        ".manager_parts.common.lacks_common_parts"
    )
    (gateway,) = backups.gateways()
    with patch(made, return_value=True):
        backups.async_gateway_create(gateway["entry_id"], PASSWORD, radio=False)
        await _shows(hass, "backup_state", "incomplete")
    assert (await _look(hass, "last_backup")).state == "unknown"
    # From an earlier day: the names tell only the second.
    (backup,) = (await backups.async_info())["backups"]
    old = backup["id"].replace(backup["id"][8:23], "20260101-000000")
    backups.store.path(backup["id"]).rename(backups.store.path(old))
    data = await backups.automatic._async_load()
    data["lacking"] = [old]
    assert (await _look(hass, "backup_state")).state == "incomplete"
    backups.async_gateway_create(gateway["entry_id"], PASSWORD, radio=False)
    await _shows(hass, "backup_state", "ok")
    assert (await _look(hass, "last_backup")).state != "unknown"


async def test_the_page_names_what_the_phone_is_told(
    hass: HomeAssistant, backups: BackupManager
) -> None:
    # The message opens the start page. It says itself that there is no backup.
    assert (await backups.async_info())["troubles"] == []
    await backups.automatic.async_set(True, **KEEP)
    await _shows(hass, "backup_state", "ok")
    assert (await backups.async_info())["troubles"] == []
    (backup,) = (await backups.async_info())["backups"]
    await backups.automatic.async_note("lacking", backup["id"])
    with patch.object(
        backups.automatic, "async_outcome", AsyncMock(return_value="failed")
    ):
        state = await _look(hass, "backup_state")
        troubles = (await backups.async_info())["troubles"]
    assert troubles == ["failed", "incomplete"] == list(state.attributes["problems"])
    script = PANEL_FILE.read_text(encoding="utf-8")
    for trouble in set(BackupState) - {"ok", "missing"}:
        key = "backup_failed" if trouble == "failed" else trouble
        assert script.count(f"      {key}: [") == 2, "a text in both languages"


async def test_notes_about_backups_can_hold_anything(ready: BackupManager) -> None:  # noqa: F811
    data = {**await ready.automatic._async_load(), "lacking": 1, "uploads": [1, "../x"]}
    ready.automatic._repair(data)
    assert data["lacking"] == data["uploads"] == []


async def test_a_backup_from_a_file_does_not_count(
    hass: HomeAssistant, backups: BackupManager
) -> None:
    await backups.automatic.async_set(True, **KEEP)
    await _shows(hass, "backup_state", "ok")
    (backup,) = (await backups.async_info())["backups"]
    path = backups.store.path(backup["id"])
    data, name = path.read_bytes(), path.name
    await backups.async_delete(backup["id"])
    await _shows(hass, "backup_state", "missing")
    # It can be from another gateway.
    backup_id = await backups.async_import(data, name)
    assert not backup_id.endswith("-upload")
    assert (await _look(hass, "backup_state")).state == "missing"
    assert (await _look(hass, "last_backup")).state == "unknown"


async def test_uploads_at_the_same_time_are_all_noted(
    hass: HomeAssistant, backups: BackupManager
) -> None:
    """Else one of them counts as made here."""
    await backups.automatic.async_set(True, **KEEP)
    (backup,) = (await backups.async_info())["backups"]
    data = backups.store.read(backup["id"])
    exists = backups.store.exists

    def slow(backup_id: str) -> bool:
        time.sleep(0.05)
        return exists(backup_id)

    first = await backups.async_import(data)
    with patch.object(backups.store, "exists", slow):
        others = await asyncio.gather(*(backups.async_import(data) for _ in range(3)))
    assert await backups.automatic.async_uploads() == {first, *others}
    # One that is gone is dropped with the next one.
    backups.store.delete(first)
    last = await backups.async_import(data)
    assert await backups.automatic.async_uploads() == {*others, last}


async def test_a_problem_keeps_its_time_while_another_one_comes_and_goes(
    hass: HomeAssistant, backups: BackupManager, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _shows(hass, "backup_state", "missing")
    before = _state(hass, "backup_state").attributes["problems"]
    monkeypatch.setattr(backups.automatic, "_unreadable", True)
    state = await _look(hass, "backup_state")
    assert state.state == "failed"
    assert state.attributes["problems"].items() > before.items()
    monkeypatch.setattr(backups.automatic, "_unreadable", False)
    assert (await _look(hass, "backup_state")).attributes["problems"] == before


async def test_backups_of_another_gateway_do_not_count(
    hass: HomeAssistant, backups: BackupManager
) -> None:
    await backups.automatic.async_set(True, **KEEP)
    await _shows(hass, "backup_state", "ok")
    data = await backups.automatic._async_load()
    data["gateways"] = {"other": next(iter(data["gateways"].values()))}
    assert (await _look(hass, "backup_state")).state == "missing"


async def test_settings_that_cannot_be_read_are_no_good_state(
    hass: HomeAssistant, backups: BackupManager
) -> None:
    await backups.automatic.async_set(True, **KEEP)
    await _shows(hass, "backup_state", "ok")
    unreadable = AsyncMock(side_effect=HomeAssistantError("disk"))
    backups.automatic._data = None
    with patch.object(backups.automatic._store, "async_load", unreadable):
        assert (await _look(hass, "backup_state")).state == "failed"
    backups.copies._loaded = False
    with patch.object(backups.copies._store, "async_load", unreadable):
        await backups.copies._async_load()
    assert backups.copies.failing is True
    # Setting it again makes it good.
    await backups.automatic.async_set(True, **KEEP)
    await backups.copies.async_set(None)
    await _shows(hass, "backup_state", "ok")


async def test_a_network_storage_that_is_only_off_for_a_moment(
    hass: HomeAssistant, backups: BackupManager, monkeypatch: pytest.MonkeyPatch
) -> None:
    await backups.automatic.async_set(True, **KEEP)
    await _shows(hass, "backup_state", "ok")
    backups.copies._data["storage"] = "nas"
    # Without a Supervisor nothing is copied any more.
    assert backups.copies.failing is True
    monkeypatch.setattr(copies.storage, "supported", lambda _: True)
    assert backups.copies.failing is None
    # Several attempts in a row, one for each new backup, are still a moment.
    for _ in range(4):
        backups.copies._async_failed("off")
        assert (await _look(hass, "backup_state")).state == "ok"
    assert backups.copies._failed_since is not None
    backups.copies._failed_since -= copies.LASTING
    backups.copies._async_failed("off")
    backups.copies._starting = False
    state = await _shows(hass, "backup_state", "not_copied")

    # After a restart it is not known at first: still the same, not a new one.
    backups.copies._failures = 0
    backups.copies._lasting = False
    backups.copies._starting = True
    assert (await _look(hass, "backup_state")) == state
    backups.copies._starting = False
    backups.copies._async_settled()
    await _shows(hass, "backup_state", "ok")


async def test_the_backup_state_is_known_again_after_a_restart(
    hass: HomeAssistant, backups: BackupManager
) -> None:
    (entry,) = hass.config_entries.async_entries(DOMAIN)
    sensor = OpusGreenNetBackupStateSensor(entry, backups)
    sensor.hass = hass
    with (
        patch.object(
            sensor,
            "async_get_last_state",
            AsyncMock(
                return_value=State(
                    "a.b", "missing", {"problems": {"missing": START.isoformat()}}
                )
            ),
        ),
        patch.object(sensor, "_follow"),
        patch.object(sensor, "_look"),
    ):
        await sensor.async_added_to_hass()
    await sensor._async_look()
    assert sensor.native_value == "missing"
    assert sensor.extra_state_attributes == {"problems": {"missing": START.isoformat()}}


async def test_unexpected_changes_until_they_are_confirmed(
    hass: HomeAssistant, gateway: FakeGateway, backups: BackupManager
) -> None:
    await backups.automatic.async_set(True, **KEEP)
    await backups.deviations.async_set(True)
    sensor = _sensor(hass, "system_state")
    sensor._known = True
    gateway.devices[0]["location"] = "Bath"
    gateway.requests.clear()
    await _night(backups)
    state = await _shows(hass, "system_state", "attention")
    assert state.attributes["unexpected_changes"] == ["Light 1"]
    since = state.attributes["since"]
    await sensor._async_changes()
    assert sensor.extra_state_attributes["since"] == since

    (found,) = (await backups.deviations.async_info())["found"]
    await backups.deviations.async_confirm(found["entry_id"], [found["mark"]])
    await _shows(hass, "system_state", "ok")
