"""Measuring the travel time of a blind, with a gateway served over HTTP."""

from __future__ import annotations

import asyncio
import re
import socket
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any
from unittest.mock import patch

import aiohttp
import pytest
from homeassistant.auth import auth_manager_from_config
from homeassistant.auth.models import User
from homeassistant.components.frontend import DATA_PANELS
from homeassistant.config_entries import (
    SIGNAL_CONFIG_ENTRY_CHANGED,
    ConfigEntry,
    ConfigEntryState,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.dispatcher import (
    async_dispatcher_connect,
    async_dispatcher_send,
)
from homeassistant.setup import async_setup_component

from custom_components.opus_greennet import blind_times, coordinator
from custom_components.opus_greennet.blind_times import (
    COMMAND,
    PANEL_FILE,
    async_blind_times,
    async_setup_blind_times,
    async_tab_wanted,
    measuring,
)
from custom_components.opus_greennet.blind_times.measuring import (
    BlindTimes,
    MeasuringError,
    Phase,
    Session,
    suggested_limit,
)
from custom_components.opus_greennet.bridge_page import (
    PANEL_URL_PATH,
    async_tabs_changed,
)
from custom_components.opus_greennet.config_backup import DATA_MANAGER
from custom_components.opus_greennet.config_backup.manager import (
    BackupManager,
    JobError,
)
from custom_components.opus_greennet.const import (
    CONF_ALLOW_SETTING_WRITES,
    DOMAIN,
)
from custom_components.opus_greennet.coordinator import SIGNAL_DEVICE_STATE_UPDATE
from tests.fake_gateway import EURID, FakeGateway, device_object, telegram
from tests.ha_helpers import setup_bridge, wait_until

BLIND = "0511A001"
MOTOR = "0511A002"
CONFIGURATION = f"/devices/{BLIND}/configuration"
STATE = f"/devices/{BLIND}/state"
OLD = {"verticalMovementTime": 25.42, "maxHoldingTime": 29}
RAISED = {"verticalMovementTime": 46, "maxHoldingTime": 49}


def _blind(device_id: str = BLIND, **times: float) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    if times:
        fields["configuration"] = {
            "parameters": [{"key": k, "value": v} for k, v in times.items()]
        }
    return device_object(
        device_id,
        "D2-05-02" if times else "D2-05-00",
        friendly_id="Küche" if times else "Becker",
        states=[{"key": "position", "value": "0"}],
        **fields,
    )


def _stored(gateway: FakeGateway) -> dict[str, float]:
    parameters = gateway.devices[0]["configuration"]["parameters"]
    return {item["key"]: item["value"] for item in parameters}


def _commands(gateway: FakeGateway, path: str = STATE) -> list[dict[str, str]]:
    return [
        {item["key"]: item["value"] for item in body["state"]["functions"]}
        for method, asked, body in gateway.requests
        if method == "PUT" and asked == path
    ]


@pytest.fixture(autouse=True)
def _quick(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(measuring, "MIN_RUN_SECONDS", 0.0)
    monkeypatch.setattr(measuring, "RESTORE_DELAYS", ())


@pytest.fixture
async def entry(hass: HomeAssistant, gateway: FakeGateway) -> ConfigEntry:
    """Set up a gateway with a blind and a motor that stores no travel time."""
    gateway.devices = [_blind(rotationTime=0, **OLD), _blind(MOTOR)]
    return await setup_bridge(hass, gateway)


@pytest.fixture
def times(hass: HomeAssistant, entry: ConfigEntry) -> BlindTimes:
    return async_blind_times(hass)


@pytest.fixture
async def session(times: BlindTimes, entry: ConfigEntry) -> Session:
    """Begin with the blind."""
    await times.async_start(entry.entry_id, BLIND, 0, 46)
    assert times.session is not None
    return times.session


def _end_settling(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(BlindTimes, "_settled_at", lambda *_: 0.0)


async def _measure(times: BlindTimes, session: Session, *directions: str) -> None:
    for direction in directions:
        await times.async_run(session.number, direction)
        times.async_arrived(session.number)
        await wait_until(lambda: session.phase is Phase.READY)


# -- the whole way -------------------------------------------------------------


async def test_a_blind_is_measured_and_the_new_time_saved(
    times: BlindTimes,
    session: Session,
    gateway: FakeGateway,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _end_settling(monkeypatch)
    assert _stored(gateway) == {**RAISED, "rotationTime": 0}
    assert session.phase is Phase.READY
    [pending] = times.pending.values()
    assert pending["original"] == OLD

    # Opening it fully first is no measuring: nobody knows where it started.
    await _measure(times, session, "up")
    assert (session.position, session.measured) == ("top", {})
    await _measure(times, session, "down", "up")
    assert set(session.measured) == {"up", "down"}
    assert _commands(gateway) == [
        {"position": "0"},
        {"position": "100"},
        {"position": "0"},
    ]

    session.measured = {"down": 21.03, "up": 23.18}
    assert session.new == {"verticalMovementTime": 23.7, "maxHoldingTime": 29}
    assert _stored(gateway)["verticalMovementTime"] == 46
    await times.async_save(session.number)
    assert (session.phase, session.outcome) == (Phase.DONE, "saved")
    assert _stored(gateway) == {
        "verticalMovementTime": 23.7,
        "maxHoldingTime": 29,
        "rotationTime": 0,
    }
    assert times.pending == {}
    await times.async_cancel(session.number)
    assert times.session is None


def test_the_new_holding_time_never_ends_a_run_early() -> None:
    session = Session(1, "e", "d", 0, "n", True, 80, dict(OLD))
    session.measured = {"down": 40.0, "up": 39.0}
    assert session.new == {"verticalMovementTime": 40.5, "maxHoldingTime": 44}
    session.old.pop("maxHoldingTime")
    assert session.new == {"verticalMovementTime": 40.5}


@pytest.mark.parametrize(
    ("travel", "limit"), [(None, 90), (10, 30), (25.42, 46), (60, 90), (280, 300)]
)
def test_the_suggested_limit(travel: float | None, limit: int) -> None:
    assert suggested_limit(travel) == limit


async def test_a_motor_without_a_travel_time_is_kept_in_home_assistant(
    times: BlindTimes, entry: ConfigEntry, gateway: FakeGateway
) -> None:
    gateway.requests.clear()
    await times.async_start(entry.entry_id, MOTOR, 0, 90)
    session = times.session
    assert session is not None
    times.async_at(session.number, "top")
    # Such a motor ends the run itself, so there is nothing to wait for.
    await times.async_run(session.number, "down")
    times.async_arrived(session.number)
    assert session.phase is Phase.READY
    await _measure(times, session, "up")
    session.measured = {"down": 20.0, "up": 22.0}
    await times.async_save(session.number)
    assert session.outcome == "saved"
    device = entry.runtime_data.coordinator.devices[MOTOR]
    assert device.travel_time() == 22.5
    assert entry.options["cover_travel_times"] == {MOTOR: {"0": 22.5}}
    assert not [r for r in gateway.requests if r[1].endswith("configuration")]


# -- cancelling and putting back -----------------------------------------------


async def test_cancelling_during_a_run_stops_and_puts_the_values_back(
    times: BlindTimes, session: Session, gateway: FakeGateway
) -> None:
    await times.async_run(session.number, "up")
    gateway.requests.clear()
    await times.async_cancel(session.number)
    assert [(m, p) for m, p, _ in gateway.requests] == [
        ("PUT", STATE),
        ("PUT", CONFIGURATION),
        ("GET", CONFIGURATION),
    ]
    assert _commands(gateway) == [{"stop": "true"}]
    assert _stored(gateway) == {**OLD, "rotationTime": 0}
    assert (session.outcome, times.pending) == ("cancelled", {})


@pytest.mark.parametrize("failing", ["PUT", "GET"])
async def test_a_failed_raise_puts_the_values_back(
    times: BlindTimes, entry: ConfigEntry, gateway: FakeGateway, failing: str
) -> None:
    count = 0

    async def fail(method: str, path: str, _body: Any) -> None:
        nonlocal count
        gateway.status.pop(CONFIGURATION, None)
        if path == CONFIGURATION and method == failing:
            count += 1
            # The first GET is the reading before anything is written.
            if count == (1 if failing == "PUT" else 2):
                gateway.status[CONFIGURATION] = 502

    gateway.on_request = fail
    await times.async_start(entry.entry_id, BLIND, 0, 46)
    session = times.session
    assert session is not None
    assert (session.phase, session.outcome) == (Phase.DONE, "extend_failed")
    assert session.detail
    assert _stored(gateway) == {**OLD, "rotationTime": 0}
    assert times.pending == {}


async def test_a_blind_that_stores_another_value_gets_its_own_back(
    times: BlindTimes, entry: ConfigEntry, gateway: FakeGateway
) -> None:
    async def round_up(method: str, path: str, _body: Any) -> None:
        stored = gateway.devices[0]["configuration"]["parameters"]
        for item in stored:
            if method == "GET" and path == CONFIGURATION and item["value"] == 46:
                item["value"] = 45

    gateway.on_request = round_up
    await times.async_start(entry.entry_id, BLIND, 0, 46)
    assert times.session is not None
    assert times.session.outcome == "extend_failed"
    assert _stored(gateway) == {**OLD, "rotationTime": 0}


async def test_values_that_cannot_be_put_back_stay_on_record(
    hass: HomeAssistant,
    times: BlindTimes,
    session: Session,
    entry: ConfigEntry,
    gateway: FakeGateway,
) -> None:
    gateway.status[CONFIGURATION] = 502
    await times.async_cancel(session.number)
    assert session.phase is Phase.DONE
    assert len(times.pending) == 1
    issue_id = f"blind_times_not_restored_{entry.entry_id}_{BLIND}"
    issue = ir.async_get(hass).async_get_issue(DOMAIN, issue_id)
    assert issue is not None
    assert issue.translation_placeholders == {
        "name": "Küche",
        "travel": "25.42",
        "holding": "29.0",
    }
    [blind] = [b for b in times.async_state()["blinds"] if b["device_id"] == BLIND]
    assert blind["problem"] == "not_restored"
    with pytest.raises(MeasuringError, match="restore_failed"):
        await times.async_restore(entry.entry_id, BLIND)

    gateway.status.clear()
    await times.async_restore(entry.entry_id, BLIND)
    assert _stored(gateway) == {**OLD, "rotationTime": 0}
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is None
    await times.async_restore(entry.entry_id, BLIND)


async def test_home_assistant_tries_again_by_itself(
    times: BlindTimes,
    session: Session,
    gateway: FakeGateway,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(measuring, "RESTORE_DELAYS", (0.0, 0.05, 0.0))
    gateway.status[CONFIGURATION] = 502
    await times.async_cancel(session.number)
    gateway.status.clear()
    await wait_until(lambda: not times.pending)
    assert _stored(gateway) == {**OLD, "rotationTime": 0}


async def test_a_value_somebody_else_set_stays(
    times: BlindTimes, session: Session, entry: ConfigEntry, gateway: FakeGateway
) -> None:
    await entry.runtime_data.coordinator.async_set_device_parameter(
        BLIND, "verticalMovementTime", 30, step=0.01
    )
    await times.async_cancel(session.number)
    assert _stored(gateway) == {
        "verticalMovementTime": 30,
        "maxHoldingTime": 29,
        "rotationTime": 0,
    }
    assert (session.outcome, session.notice) == ("cancelled", "changed")
    assert times.async_state()["session"]["changed"]


async def test_a_value_the_blind_stored_differently_is_not_taken_for_a_change(
    times: BlindTimes, session: Session, entry: ConfigEntry, gateway: FakeGateway
) -> None:
    """A failed restore must not make the next attempt drop the record."""

    async def differ(method: str, path: str, _body: Any) -> None:
        for item in gateway.devices[0]["configuration"]["parameters"]:
            if method == "GET" and path == CONFIGURATION and item["value"] == 25.42:
                item["value"] = 25.0

    gateway.on_request = differ
    await times.async_cancel(session.number)
    [pending] = times.pending.values()
    assert 25.0 in pending["written"]["verticalMovementTime"]
    gateway.on_request = None
    await times.async_restore(entry.entry_id, BLIND)
    assert _stored(gateway) == {**OLD, "rotationTime": 0}
    assert not session.changed


@pytest.mark.parametrize("step", ["start", "save"])
async def test_an_unexpected_error_does_not_block_the_page(
    times: BlindTimes,
    entry: ConfigEntry,
    gateway: FakeGateway,
    monkeypatch: pytest.MonkeyPatch,
    step: str,
) -> None:
    async def broken(*_: Any, **__: Any) -> None:
        raise RuntimeError("unexpected")

    if step == "start":
        monkeypatch.setattr(times, "_async_extend", broken)
        await times.async_start(entry.entry_id, BLIND, 0, 46)
        assert times.session is not None
        assert times.session.phase is Phase.DONE
        return
    await times.async_start(entry.entry_id, BLIND, 0, 46)
    session = times.session
    assert session is not None
    session.measured = {"up": 20.0, "down": 21.0}
    monkeypatch.setattr(times, "_async_write", broken)
    await times.async_save(session.number)
    assert (session.phase, session.notice) == (Phase.READY, "save_failed")
    await times.async_cancel(session.number)
    assert _stored(gateway) == {**OLD, "rotationTime": 0}


async def test_an_old_value_of_the_device_list_is_not_believed(
    times: BlindTimes, session: Session, entry: ConfigEntry, gateway: FakeGateway
) -> None:
    """Only the blind itself can say that somebody changed its time."""
    device = entry.runtime_data.coordinator.devices[BLIND]
    device.channels[0].vertical_movement_time = 20.0
    gateway.status[f"GET {CONFIGURATION}"] = 502
    await times.async_cancel(session.number)
    assert len(times.pending) == 1
    assert _stored(gateway)["verticalMovementTime"] == 46

    gateway.status.clear()
    await times.async_restore(entry.entry_id, BLIND)
    assert _stored(gateway) == {**OLD, "rotationTime": 0}
    assert times.pending == {}


async def test_a_dropped_reading_decides_nothing(
    times: BlindTimes, session: Session, entry: ConfigEntry, gateway: FakeGateway
) -> None:
    coordinator = entry.runtime_data.coordinator
    coordinator.devices[BLIND].channels[0].vertical_movement_time = 20.0
    coordinator._settings._reading.add(BLIND)
    await times.async_cancel(session.number)
    assert len(times.pending) == 1


async def test_a_rounded_value_is_recognised(
    times: BlindTimes, entry: ConfigEntry, gateway: FakeGateway
) -> None:
    async def round_down(method: str, path: str, _body: Any) -> None:
        for item in gateway.devices[0]["configuration"]["parameters"]:
            if method == "GET" and path == CONFIGURATION and item["value"] == 46.004:
                item["value"] = 46

    gateway.on_request = round_down
    await times.async_start(entry.entry_id, BLIND, 0, 46.004)
    assert times.session is not None
    await times.async_cancel(times.session.number)
    assert _stored(gateway) == {**OLD, "rotationTime": 0}


@pytest.mark.parametrize("step", ["start", "save"])
async def test_an_interrupted_write_is_not_sent_after_the_values_are_back(
    times: BlindTimes,
    entry: ConfigEntry,
    gateway: FakeGateway,
    monkeypatch: pytest.MonkeyPatch,
    step: str,
) -> None:
    async def begin() -> None:
        await times.async_start(entry.entry_id, BLIND, 0, 46)

    act = begin
    if step == "save":
        await begin()
        session = times.session
        assert session is not None
        session.measured = {"up": 20.0, "down": 21.0}

        async def save() -> None:
            await times.async_save(session.number)

        act = save
    real = times._store.async_save
    saving, go_on = asyncio.Event(), asyncio.Event()

    async def slow(data: Any) -> None:
        await real(data)
        if not saving.is_set():
            saving.set()
            await go_on.wait()

    monkeypatch.setattr(times._store, "async_save", slow)
    task = asyncio.ensure_future(act())
    await saving.wait()
    ending = asyncio.ensure_future(times.async_end_session(entry.entry_id))
    await asyncio.sleep(0)
    go_on.set()
    await asyncio.gather(task, ending)
    assert times.session is not None
    assert times.session.outcome == "interrupted"
    assert _stored(gateway) == {**OLD, "rotationTime": 0}
    assert times.pending == {}


async def test_unloading_while_the_new_value_is_written(
    hass: HomeAssistant,
    times: BlindTimes,
    session: Session,
    entry: ConfigEntry,
    gateway: FakeGateway,
) -> None:
    """The earlier values come back, and no notice stays without a record."""
    session.measured = {"up": 20.0, "down": 21.0}
    gateway.delays[CONFIGURATION] = 0.05
    gateway.requests.clear()
    save = asyncio.ensure_future(times.async_save(session.number))
    await wait_until(lambda: gateway.requests)
    ending = asyncio.ensure_future(times.async_end_session())
    await asyncio.sleep(0)
    # A second end waits for the first one instead of going on.
    await times.async_end_session()
    assert session.phase is Phase.DONE
    await asyncio.gather(save, ending)
    assert session.outcome == "interrupted"
    assert _stored(gateway) == {**OLD, "rotationTime": 0}
    assert times.pending == {}
    assert not [key for key in ir.async_get(hass).issues if "blind_times" in key[1]]


async def test_nothing_is_written_without_a_record_on_disk(
    times: BlindTimes,
    entry: ConfigEntry,
    gateway: FakeGateway,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Home Assistant only logs a failed save."""

    async def lost(_data: Any) -> None:
        pass

    monkeypatch.setattr(times._store, "async_save", lost)
    gateway.requests.clear()
    await times.async_start(entry.entry_id, BLIND, 0, 46)
    assert times.session is not None
    assert (times.session.outcome, times.pending) == ("disk", {})
    assert not [r for r in gateway.requests if r[0] == "PUT"]


async def test_the_user_can_keep_the_raised_values(
    times: BlindTimes, session: Session, entry: ConfigEntry, gateway: FakeGateway
) -> None:
    for act in (times.async_forget, times.async_restore):
        with pytest.raises(MeasuringError, match="busy"):
            await act(entry.entry_id, BLIND)
    gateway.status[CONFIGURATION] = 502
    await times.async_cancel(session.number)
    await times.async_forget(entry.entry_id, BLIND)
    await times.async_forget(entry.entry_id, BLIND)
    assert times.pending == {}
    assert _stored(gateway)["verticalMovementTime"] == 46


async def test_after_a_restart_the_values_are_put_back(
    hass: HomeAssistant,
    times: BlindTimes,
    session: Session,
    entry: ConfigEntry,
    gateway: FakeGateway,
) -> None:
    """The record is on disk before the first write; nothing else survives."""
    fresh = BlindTimes(hass)
    await fresh.async_load()
    assert fresh.pending == times.pending
    fresh.async_entry_loaded(entry)
    await wait_until(lambda: not fresh.pending)
    assert _stored(gateway) == {**OLD, "rotationTime": 0}
    again = BlindTimes(hass)
    await again.async_load()
    assert again.pending == {}


async def test_the_record_is_saved_before_the_blind_is_changed(
    hass: HomeAssistant, times: BlindTimes, entry: ConfigEntry, gateway: FakeGateway
) -> None:
    seen: list[Any] = []

    async def look(method: str, path: str, _body: Any) -> None:
        if method == "PUT" and path == CONFIGURATION:
            other = BlindTimes(hass)
            await other.async_load()
            seen.extend(other.pending.values())

    gateway.on_request = look
    await times.async_start(entry.entry_id, BLIND, 0, 46)
    assert [item["original"] for item in seen] == [OLD]


async def test_unloading_the_gateway_puts_the_values_back(
    hass: HomeAssistant,
    times: BlindTimes,
    session: Session,
    entry: ConfigEntry,
    gateway: FakeGateway,
) -> None:
    await times.async_run(session.number, "up")
    await times.async_end_session("another gateway")
    assert session.phase is Phase.RUNNING
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert session.outcome == "interrupted"
    assert {"stop": "true"} in _commands(gateway)
    assert _stored(gateway) == {**OLD, "rotationTime": 0}
    with pytest.raises(MeasuringError, match="unavailable"):
        await times.async_start(entry.entry_id, BLIND, 0, 46)


async def test_a_gateway_that_hangs_does_not_hold_up_the_unload(
    times: BlindTimes, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def hang(*_: Any) -> bool:
        raise TimeoutError

    monkeypatch.setattr(times, "_async_restore", hang)
    await times.async_end_session()
    assert (session.phase, session.outcome) == (Phase.DONE, "interrupted")
    assert session.ended.is_set()
    assert times.pending
    await times.async_end_session()


async def test_removing_the_gateway_forgets_the_record(
    hass: HomeAssistant,
    times: BlindTimes,
    session: Session,
    entry: ConfigEntry,
    gateway: FakeGateway,
) -> None:
    gateway.status[CONFIGURATION] = 502
    await times.async_cancel(session.number)
    other = {**next(iter(times.pending.values())), "entry_id": "other"}
    times.pending["other|x"] = other  # type: ignore[assignment]
    await hass.config_entries.async_remove(entry.entry_id)
    assert list(times.pending) == ["other|x"]
    # Its gateway is not there, so the values cannot be put back now.
    assert not await times._async_restore("other|x")
    times._restore_later("other")


async def test_nobody_presses_anything(
    times: BlindTimes,
    session: Session,
    gateway: FakeGateway,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(measuring, "IDLE_SECONDS", 0.02)
    times.async_at(session.number, "top")
    await wait_until(lambda: session.phase is Phase.DONE)
    assert session.outcome == "idle"
    assert _stored(gateway) == {**OLD, "rotationTime": 0}


# -- runs and stop -------------------------------------------------------------


async def test_a_run_nobody_ends_is_stopped(
    times: BlindTimes,
    session: Session,
    gateway: FakeGateway,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(measuring, "STOP_AFTER_SECONDS", -45.95)
    times.async_at(session.number, "top")
    await times.async_run(session.number, "down")
    await wait_until(lambda: session.phase is Phase.READY)
    assert (session.notice, session.position) == ("no_tap", None)
    assert session.measured == {}
    assert _commands(gateway)[-1] == {"stop": "true"}


async def test_after_the_tap_the_blind_ends_the_run_by_itself(
    times: BlindTimes, session: Session, gateway: FakeGateway
) -> None:
    times.async_at(session.number, "top")
    await times.async_run(session.number, "down")
    state = times.async_state()["session"]
    assert (state["run"]["sent"], state["remaining"]) == (True, None)
    times.async_arrived(session.number)
    assert session.phase is Phase.SETTLING
    remaining = times.async_state()["session"]["remaining"]
    assert 50 < remaining <= 53
    assert _commands(gateway) == [{"position": "100"}]
    with pytest.raises(MeasuringError, match="not_now"):
        await times.async_run(session.number, "up")
    # A stop meanwhile keeps the measured time, but not the position.
    await times.async_stop(session.number)
    assert (session.phase, session.position) == (Phase.READY, None)
    assert (session.notice, list(session.measured)) == ("stopped", ["down"])


async def test_stopping_before_the_command_is_acknowledged(
    times: BlindTimes, session: Session, gateway: FakeGateway
) -> None:
    gateway.delays[STATE] = 0.1
    run = asyncio.ensure_future(times.async_run(session.number, "up"))
    await wait_until(lambda: _commands(gateway))
    with pytest.raises(MeasuringError, match="not_now"):
        times.async_arrived(session.number)
    await times.async_stop(session.number)
    await run
    assert _commands(gateway) == [{"position": "0"}, {"stop": "true"}]
    assert (session.phase, session.notice) == (Phase.READY, "stopped")


async def test_an_unconfirmed_run_is_stopped(
    times: BlindTimes, session: Session, gateway: FakeGateway
) -> None:
    async def fail_moves(method: str, path: str, body: Any) -> None:
        gateway.status.pop(STATE, None)
        if path == STATE and "position" in str(body):
            gateway.status[STATE] = 504

    gateway.on_request = fail_moves
    await times.async_run(session.number, "up")
    assert (session.phase, session.notice) == (Phase.READY, "run_failed")
    assert session.detail
    assert _commands(gateway)[-1] == {"stop": "true"}


async def test_an_unconfirmed_stop_is_repeated_and_named(
    times: BlindTimes, session: Session, gateway: FakeGateway
) -> None:
    await times.async_run(session.number, "up")
    gateway.requests.clear()
    gateway.status[STATE] = 504
    await times.async_stop(session.number)
    assert _commands(gateway) == [{"stop": "true"}] * 3
    assert (session.notice, bool(session.detail)) == ("stop_failed", True)
    session.phase = Phase.RUNNING
    await times.async_cancel(session.number)
    assert (session.outcome, session.notice) == ("cancelled", "stop_failed")


async def test_ending_after_an_unconfirmed_stop_sends_another_one(
    times: BlindTimes, session: Session, gateway: FakeGateway
) -> None:
    gateway.status[STATE] = 504
    await times.async_stop(session.number)
    times.async_again(session.number)
    assert session.notice == "stop_failed"
    gateway.status.clear()
    gateway.requests.clear()
    await times.async_cancel(session.number)
    assert _commands(gateway) == [{"stop": "true"}]
    assert session.notice is None


async def test_a_stop_is_not_repeated_into_the_next_run(
    times: BlindTimes, session: Session, gateway: FakeGateway
) -> None:
    session.phase = Phase.STOPPING
    await times.async_stop(session.number)
    assert _commands(gateway) == []
    session.phase = Phase.READY
    await times.async_run(session.number, "up")
    gateway.requests.clear()
    assert await times._async_send_stop(session) is measuring.StopResult.FAILED
    assert _commands(gateway) == []


async def test_a_queued_stop_counts_as_not_confirmed(
    times: BlindTimes, session: Session, gateway: FakeGateway
) -> None:
    gateway.responses[STATE] = {"header": {"httpStatus": 201}}
    await times.async_stop(session.number)
    assert session.notice == "stop_failed"


async def test_the_stop_button_also_works_while_a_value_is_written(
    times: BlindTimes, session: Session, gateway: FakeGateway
) -> None:
    session.phase = Phase.SAVING
    await times.async_stop(session.number)
    assert session.phase is Phase.SAVING
    assert _commands(gateway) == [{"stop": "true"}]


async def test_a_stop_does_not_wait_for_slow_requests(
    times: BlindTimes, session: Session, entry: ConfigEntry, gateway: FakeGateway
) -> None:
    """Reading the settings of a device can take 45 seconds."""
    coordinator = entry.runtime_data.coordinator
    gateway.delays[STATE] = 0.05
    run = asyncio.ensure_future(times.async_run(session.number, "up"))
    # Queued while the command is on its way, and once it was sent.
    read = asyncio.ensure_future(coordinator.async_get_device_configuration(BLIND))
    await run
    late = asyncio.ensure_future(coordinator.async_get_device_configuration(BLIND))
    gateway.requests.clear()
    await asyncio.sleep(0.05)
    assert gateway.requests == []
    await times.async_stop(session.number)
    await asyncio.gather(read, late)
    assert [(m, p) for m, p, _ in gateway.requests] == [
        ("PUT", STATE),
        ("GET", CONFIGURATION),
        ("GET", CONFIGURATION),
    ]


async def test_a_command_that_was_sent_late_is_not_measured(
    times: BlindTimes, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _end_settling(monkeypatch)
    monkeypatch.setattr(measuring, "MAX_SEND_SECONDS", -1.0)
    times.async_at(session.number, "top")
    await _measure(times, session, "down")
    assert (session.measured, session.position) == ({}, "bottom")
    assert session.notice == "sent_late"


async def test_the_wait_counts_from_the_confirmed_command(
    times: BlindTimes, session: Session, gateway: FakeGateway
) -> None:
    gateway.delays[STATE] = 0.2
    await times.async_run(session.number, "up")
    run = session.run
    assert run is not None
    assert times._settled_at(session, run) >= run.started + 0.2 + 46 + 5


async def test_a_second_click_is_no_tap(
    times: BlindTimes, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(measuring, "MIN_RUN_SECONDS", 2.0)
    await times.async_run(session.number, "up")
    with pytest.raises(MeasuringError, match="too_early"):
        times.async_arrived(session.number)
    assert session.phase is Phase.RUNNING


async def test_a_tap_for_a_motor_whose_gateway_is_gone(
    hass: HomeAssistant, times: BlindTimes, entry: ConfigEntry
) -> None:
    await times.async_start(entry.entry_id, MOTOR, 0, 90)
    session = times.session
    assert session is not None
    await times.async_run(session.number, "up")
    session.entry_id = "gone"
    times.async_arrived(session.number)
    await times.async_stop(session.number)
    assert session.notice == "stop_failed"


async def test_measuring_again_starts_over(times: BlindTimes, session: Session) -> None:
    session.measured = {"up": 20.0, "down": 20.0}
    await times.async_again(session.number)
    assert session.measured == {}


# -- what is refused -----------------------------------------------------------


async def test_a_failed_save_can_be_repeated_or_cancelled(
    times: BlindTimes, session: Session, gateway: FakeGateway
) -> None:
    with pytest.raises(MeasuringError, match="not_now"):
        await times.async_save(session.number)
    session.measured = {"up": 20.0, "down": 21.0}
    gateway.status[f"GET {CONFIGURATION}"] = 502
    await times.async_save(session.number)
    assert (session.phase, session.notice) == (Phase.READY, "save_failed")
    assert _stored(gateway)["verticalMovementTime"] == 21.5
    gateway.status.clear()
    # The blind has the new value although nobody could read it back.
    await times.async_cancel(session.number)
    assert _stored(gateway) == {**OLD, "rotationTime": 0}


async def test_a_motor_that_is_gone_is_not_saved(
    times: BlindTimes, entry: ConfigEntry
) -> None:
    await times.async_start(entry.entry_id, MOTOR, 0, 90)
    session = times.session
    assert session is not None
    session.measured = {"up": 20.0, "down": 21.0}
    entry.runtime_data.coordinator.async_forget_device(MOTOR)
    await times.async_save(session.number)
    assert session.notice == "save_failed"


async def test_only_one_blind_at_a_time(
    times: BlindTimes, session: Session, entry: ConfigEntry
) -> None:
    with pytest.raises(MeasuringError, match="busy"):
        await times.async_start(entry.entry_id, MOTOR, 0, 90)
    for act in (times.async_run(99, "up"), times.async_stop(99), times.async_cancel(9)):
        with pytest.raises(MeasuringError, match="other_session"):
            await act
    session.phase = Phase.RESTORING
    with pytest.raises(MeasuringError, match="not_now"):
        await times.async_cancel(session.number)


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ("write_access", "write_access"),
        ("offline", "unavailable"),
        ("blocked", "blocked"),
        ("not_read", "not_read"),
        ("other_type", "not_writable"),
        ("limit", "limit_too_short"),
        ("gone", "unavailable"),
    ],
)
async def test_a_blind_that_cannot_be_measured(
    hass: HomeAssistant,
    times: BlindTimes,
    entry: ConfigEntry,
    gateway: FakeGateway,
    change: str,
    code: str,
) -> None:
    coordinator = entry.runtime_data.coordinator
    device = coordinator.devices[BLIND]
    channel = device.channels[0]
    limit = 46.0
    if change == "write_access":
        hass.config_entries.async_update_entry(
            entry, options={CONF_ALLOW_SETTING_WRITES: False}
        )
    elif change == "offline":
        coordinator._connection._set_available(False)
    elif change == "blocked":
        channel.locking_mode = "block"
    elif change == "not_read":
        channel.vertical_movement_time = None
    elif change == "other_type":
        device.eeps = [{"eep": "D2-05-00"}]
    elif change == "limit":
        limit = 30.0
    else:
        coordinator.async_forget_device(BLIND)
    gateway.requests.clear()
    with pytest.raises(MeasuringError, match=code):
        await times.async_start(entry.entry_id, BLIND, 0, limit)
    assert (times.session, gateway.requests) == (None, [])
    if change not in ("limit", "gone"):
        [blind] = [b for b in times.async_state()["blinds"] if b["device_id"] == BLIND]
        assert blind["problem"] == code


@pytest.mark.parametrize(
    ("value", "code"), [(60, "limit_too_short"), (0, "not_read"), (None, "not_read")]
)
async def test_what_the_blind_says_counts(
    times: BlindTimes,
    entry: ConfigEntry,
    gateway: FakeGateway,
    value: float | None,
    code: str,
) -> None:
    """The gateway's list can be a day old, so the blind is asked first."""
    parameters = gateway.devices[0]["configuration"]["parameters"]
    parameters[:] = (
        []
        if value is None
        else [{"key": "verticalMovementTime", "value": value}, *parameters[2:]]
    )
    await times.async_start(entry.entry_id, BLIND, 0, 46)
    assert times.session is not None
    assert times.session.outcome == code
    assert not [r for r in gateway.requests if r[:2] == ("PUT", CONFIGURATION)]


# -- the page ------------------------------------------------------------------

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
    hass.config.components.add("frontend")
    return await hass.auth.async_create_user("Admin", group_ids=["system-admin"])


@pytest.fixture
async def page(hass: HomeAssistant, admin: User) -> AsyncIterator[Any]:
    """Open the page's connection for a user; ``events`` are what it is sent."""
    await hass.http.start()

    @asynccontextmanager
    async def connect(user: User = admin) -> AsyncIterator[tuple[Call, list[Any]]]:
        refresh = await hass.auth.async_create_refresh_token(
            user, client_id="http://localhost/"
        )
        url = f"http://127.0.0.1:{hass.http.server_port}/api/websocket"
        async with aiohttp.ClientSession() as http, http.ws_connect(url) as ws:
            await ws.receive_json()
            token = hass.auth.async_create_access_token(refresh)
            await ws.send_json({"type": "auth", "access_token": token})
            assert (await ws.receive_json())["type"] == "auth_ok"
            number = 0
            events: list[Any] = []

            async def call(command: str, **fields: Any) -> dict[str, Any]:
                nonlocal number
                number += 1
                await ws.send_json(
                    {"id": number, "type": f"{COMMAND}/{command}", **fields}
                )
                while True:
                    answer = await ws.receive_json(timeout=10)
                    if answer["type"] == "result":
                        return answer
                    events.append(answer["event"])

            yield call, events

    yield connect
    await hass.http.stop()


async def test_the_page_measures_a_blind(
    hass: HomeAssistant, gateway: FakeGateway, page: Any, monkeypatch: Any
) -> None:
    _end_settling(monkeypatch)
    gateway.devices = [_blind(rotationTime=0, **OLD), _blind(MOTOR)]
    entry = await setup_bridge(hass, gateway)
    registry = dr.async_get(hass)
    device = registry.async_get_device_by_identifier(
        (DOMAIN, f"{EURID}_{BLIND}"), entry.entry_id
    )
    assert device is not None
    area = ar.async_get(hass).async_create("Küche EG")
    registry.async_update_device(device.id, area_id=area.id, name_by_user="Fenster")
    times = async_blind_times(hass)
    blind = {"entry_id": entry.entry_id, "device_id": BLIND}

    async with page() as (call, events):
        assert (await call("subscribe"))["success"]
        assert (await call("start", **blind, channel=0, limit=46))["success"]
        motor, window = events[0]["blinds"]
        assert (motor["name"], motor["kind"]) == ("Becker", "home_assistant")
        assert (window["name"], window["room"]) == ("Fenster", "Küche EG")
        assert (window["travel"], window["limit"]) == (25.42, 46)
        assert EURID not in str(events)
        session = {"session": events[-1]["session"]["number"]}

        assert (await call("at", **session, position="top"))["success"]
        for direction in ("down", "up"):
            assert (await call("run", **session, direction=direction))["success"]
            assert (await call("step", **session, step="arrived"))["success"]
            await wait_until(lambda: times.session.phase is Phase.READY)
        assert (await call("step", **session, step="stop"))["success"]
        assert set(events[-1]["session"]["measured"]) == {"down", "up"}
        assert (await call("step", **session, step="save"))["success"]
        assert events[-1]["session"]["outcome"] == "saved"
        assert (await call("step", **session, step="cancel"))["success"]
        assert (await call("pending", **blind, action="restore"))["success"]
        assert (await call("pending", **blind, action="forget"))["success"]

        gone = {"session": 99}
        for command, fields in (
            ("at", {**gone, "position": "top"}),
            ("run", {**gone, "direction": "up"}),
            ("step", {**gone, "step": "again"}),
        ):
            answer = await call(command, **fields)
            assert answer["error"]["code"] == "other_session"
        answer = await call("start", **blind, channel=0, limit=5)
        assert answer["error"]["code"] == "limit_too_short"
        await call("start", **blind, channel=0, limit=46)
        answer = await call("pending", **blind, action="forget")
        assert answer["error"]["code"] == "busy"
    # Only the listener that shows and hides the tab is left.
    await wait_until(lambda: len(times._listeners) == 1)


async def test_the_tab_is_only_there_with_a_blind(
    hass: HomeAssistant, gateway: FakeGateway, admin: User
) -> None:
    def tabs() -> list[str]:
        config = hass.data[DATA_PANELS][PANEL_URL_PATH].config or {}
        # They have an address, but no entry in the row of tabs: other tabs
        # lead to them.
        assert all(
            tab["nav"]
            is (
                tab["path"]
                not in {
                    "blind-times",
                    "floor-plan",
                    "repeater-trial",
                    "support",
                    "without-ha",
                }
            )
            for tab in config["tabs"]
        )
        return [tab["path"] for tab in config["tabs"]]

    entry = await setup_bridge(hass, gateway)
    assert "blind-times" not in tabs()
    assert not async_tab_wanted(hass)

    # A blind is paired: the tab comes without a restart.
    registry = er.async_get(hass)
    cover = registry.async_get_or_create("cover", DOMAIN, "blind", config_entry=entry)
    await hass.async_block_till_done()
    assert "blind-times" in tabs()
    # Asked of what Home Assistant has stored, so it stays without the gateway.
    entry.runtime_data.coordinator._connection._set_available(False)
    async_tabs_changed(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert "blind-times" in tabs()

    registry.async_remove(cover.entity_id)
    await hass.async_block_till_done()
    assert "blind-times" not in tabs()
    # Values that still have to go back keep the tab within reach.
    async_blind_times(hass).pending["x"] = {  # type: ignore[typeddict-item]
        "entry_id": "gone"
    }
    assert async_tab_wanted(hass)


async def test_the_list_follows_the_gateway(
    hass: HomeAssistant, page: Any, entry: ConfigEntry
) -> None:
    """A travel time and an outage show without loading the page again."""
    coordinator = entry.runtime_data.coordinator
    motor = coordinator.devices[MOTOR]
    # An answer comes after everything that was sent before it.
    nothing = {"session": 99, "step": "again"}
    async with page() as (call, events):
        assert (await call("subscribe"))["success"]
        await call("step", **nothing)
        events.clear()
        motor.local_travel_times = {0: 17.5}
        coordinator._dispatch_state(motor)
        # The same again is not worth a message.
        coordinator._dispatch_state(motor)
        await call("step", **nothing)
        (told,) = events
        assert {b["name"]: b["travel"] for b in told["blinds"]}["Becker"] == 17.5
        coordinator._connection._set_available(False)
        await call("step", **nothing)
        assert all(blind["problem"] for blind in events[-1]["blinds"])


async def test_only_administrators(
    hass: HomeAssistant, gateway: FakeGateway, page: Any
) -> None:
    entry = await setup_bridge(hass, gateway)
    user = await hass.auth.async_create_user("Kind", group_ids=["system-users"])
    blind = {"entry_id": entry.entry_id, "device_id": BLIND}
    async with page(user) as (call, _):
        for command, fields in (
            ("subscribe", {}),
            ("start", {**blind, "channel": 0, "limit": 46}),
            ("at", {"session": 1, "position": "top"}),
            ("run", {"session": 1, "direction": "up"}),
            ("step", {"session": 1, "step": "stop"}),
            ("pending", {**blind, "action": "restore"}),
        ):
            answer = await call(command, **fields)
            assert answer["error"]["code"] == "unauthorized", command


async def test_a_second_setup_changes_nothing(
    hass: HomeAssistant, times: BlindTimes, session: Session, gateway: FakeGateway
) -> None:
    await async_setup_blind_times(hass)
    assert async_blind_times(hass) is times
    # Home Assistant stops: the values are back before anybody hears of it, as
    # the integration then logs out of the gateway.
    seen: list[dict[str, float]] = []
    hass.bus.async_listen_once(
        "homeassistant_stop", callback(lambda _event: seen.append(_stored(gateway)))
    )
    gateway.delays[CONFIGURATION] = 0.05
    await hass.async_stop(force=True)
    assert seen == [{**OLD, "rotationTime": 0}]
    assert session.outcome == "interrupted"


async def test_a_device_is_not_deleted_while_a_blind_moves(
    hass: HomeAssistant, entry: ConfigEntry, gateway: FakeGateway
) -> None:
    """A stop would have to wait for it."""
    coordinator = entry.runtime_data.coordinator
    hass.config_entries.async_update_entry(
        entry, options={CONF_ALLOW_SETTING_WRITES: True}
    )
    path = f"/devices/{MOTOR}"
    coordinator.async_commands_only(True)
    task = hass.async_create_task(coordinator.async_delete_gateway_device(MOTOR))
    await asyncio.sleep(0.05)
    assert gateway.requests_to("DELETE", path) == []
    coordinator.async_commands_only(False)
    await task
    assert len(gateway.requests_to("DELETE", path)) == 1


async def test_giving_up_waits_for_an_attempt_that_is_running(
    hass: HomeAssistant,
    times: BlindTimes,
    session: Session,
    entry: ConfigEntry,
    gateway: FakeGateway,
) -> None:
    """Otherwise it says that the raised values stay, and they do not."""
    gateway.status[CONFIGURATION] = 502
    await times.async_cancel(session.number)
    gateway.status.clear()
    gateway.delays[CONFIGURATION] = 0.1
    restoring = hass.async_create_task(times.async_restore(entry.entry_id, BLIND))
    await wait_until(times._restoring.locked)
    await times.async_forget(entry.entry_id, BLIND)
    assert restoring.done()
    assert _stored(gateway) == {**OLD, "rotationTime": 0}
    assert times.pending == {}


async def test_nothing_is_put_back_before_the_gateway_is_loaded(
    hass: HomeAssistant,
    times: BlindTimes,
    session: Session,
    entry: ConfigEntry,
    gateway: FakeGateway,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The first attempt came too early and left a notice for a minute."""
    gateway.status[CONFIGURATION] = 502
    await times.async_cancel(session.number)
    gateway.status.clear()
    raised: list[Any] = []
    monkeypatch.setattr(times, "_raise_issue", raised.append)
    entry._async_set_state(hass, ConfigEntryState.SETUP_IN_PROGRESS, None)
    times.async_entry_loaded(entry)
    await asyncio.sleep(0.05)
    assert raised == [] and times.pending
    entry._async_set_state(hass, ConfigEntryState.LOADED, None)
    await wait_until(lambda: not times.pending)
    assert raised == []
    assert _stored(gateway) == {**OLD, "rotationTime": 0}


async def test_a_page_that_asks_first_does_not_stop_the_loading(
    hass: HomeAssistant,
) -> None:
    """What a restart left has to go back all the same."""
    times = async_blind_times(hass)
    with patch.object(times, "async_load") as load:
        await async_setup_blind_times(hass)
        await async_setup_blind_times(hass)
    load.assert_awaited_once()


async def test_a_time_kept_here_is_told_to_the_entities(
    hass: HomeAssistant, times: BlindTimes, entry: ConfigEntry
) -> None:
    """The number of the device showed the old one until the next telegram."""
    told: list[Any] = []
    signal = f"{SIGNAL_DEVICE_STATE_UPDATE}_{EURID}_{MOTOR}"
    async_dispatcher_connect(hass, signal, callback(lambda device: told.append(device)))
    await times.async_start(entry.entry_id, MOTOR, 0, 46)
    session = times.session
    assert session is not None
    session.phase = Phase.READY
    session.measured = {"down": 20.0, "up": 21.0}
    await times.async_save(session.number)
    assert session.outcome == "saved"
    assert [device.device_id for device in told] == [MOTOR]


async def test_a_file_that_cannot_be_looked_at_leaves_no_notice(
    hass: HomeAssistant,
    times: BlindTimes,
    session: Session,
    gateway: FakeGateway,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The blind has its values back all the same."""

    async def fail(self: Any) -> None:
        raise HomeAssistantError

    monkeypatch.setattr(measuring.Store, "async_load", fail)
    await times.async_cancel(session.number)
    assert _stored(gateway) == {**OLD, "rotationTime": 0}
    assert times.pending == {}
    assert not [key for key in ir.async_get(hass).issues if "blind_times" in key[1]]


def test_the_page_has_both_languages_for_every_code() -> None:
    """A code without a text would show nothing."""
    source = "".join(
        file.read_text(encoding="utf-8")
        for file in PANEL_FILE.parent.parent.glob("*.py")
    )
    codes = set(re.findall(r'MeasuringError\("(\w+)"\)', source))
    codes |= set(re.findall(r'return "(\w+)"$', source, re.MULTILINE))
    codes -= {"blind", "home_assistant"}
    notices = set(re.findall(r'_async_stop\(session, "(\w+)"\)', source))
    notices |= {"stop_failed", "moved", "sent_late", "save_failed", "changed"}
    outcomes = {"saved", "cancelled", "idle", "interrupted", "extend_failed"}
    outcomes |= {"not_read", "limit_too_short", "disk"}
    assert {"busy", "write_access"} <= codes
    english, german = PANEL_FILE.read_text(encoding="utf-8").split("\n  de: {\n")
    german = german.split("\n};\n")[0]
    keys = []
    for texts in (english, german):
        keys.append(re.findall(r"^\s+(\w+): ", texts, re.MULTILINE))
        assert codes | notices | outcomes <= set(keys[-1])
        for phase in ("extending", "saving", "restoring", "stopping", "settling"):
            assert re.search(rf"^      {phase}: \[", texts, re.MULTILINE)
    assert keys[0][keys[0].index("intro") :] == keys[1]


def test_the_page_never_writes_html() -> None:
    page = PANEL_FILE.read_text(encoding="utf-8")
    for unsafe in ("innerHTML", "outerHTML", "insertAdjacentHTML", "eval("):
        assert unsafe not in page


def test_module_exports() -> None:
    assert blind_times.PANEL_ELEMENT in PANEL_FILE.name


# -- together with the backup page ---------------------------------------------


async def test_no_backup_keeps_the_raised_times(
    hass: HomeAssistant, times: BlindTimes, entry: ConfigEntry, session: Session
) -> None:
    jobs = BackupManager(hass)
    with pytest.raises(JobError, match="being measured"):
        jobs.async_gateway_create(entry.entry_id, "correct horse", radio=False)
    assert jobs.job is None

    await times.async_cancel(session.number)
    jobs.async_gateway_create(entry.entry_id, "correct horse", radio=False)
    await wait_until(lambda: not jobs.running)
    assert jobs.job is not None
    assert jobs.job["state"] == "done"


async def test_no_measuring_while_a_job_runs(
    hass: HomeAssistant, times: BlindTimes, entry: ConfigEntry, gateway: FakeGateway
) -> None:
    jobs = hass.data[DATA_MANAGER] = BackupManager(hass)
    jobs.async_gateway_create(entry.entry_id, "correct horse", radio=False)
    with pytest.raises(MeasuringError, match="backup_running"):
        await times.async_start(entry.entry_id, BLIND, 0, 46)
    assert times.session is None
    await wait_until(lambda: not jobs.running)
    assert _stored(gateway) == {**OLD, "rotationTime": 0}
    await times.async_start(entry.entry_id, BLIND, 0, 46)
    assert times.measuring


async def test_a_backup_names_the_blinds_with_raised_times(
    hass: HomeAssistant,
    times: BlindTimes,
    entry: ConfigEntry,
    session: Session,
    gateway: FakeGateway,
) -> None:
    gateway.status[CONFIGURATION] = 502
    await times.async_cancel(session.number)
    gateway.status.clear()
    jobs = BackupManager(hass)

    async def log() -> str:
        jobs.async_gateway_create(entry.entry_id, "correct horse", radio=False)
        await wait_until(lambda: not jobs.running)
        assert jobs.job is not None
        assert jobs.job["state"] == "done"
        assert jobs.job["result"]["outcome"] != "successful"
        return str(jobs.job["lines"])

    # The measuring is over, so the page has to name the blind.
    assert not times.measuring
    assert (await jobs.async_info())["raised_times"] == ["Küche"]
    assert times.not_put_back("another entry") == {}
    text = await log()
    assert "may still be too long" in text
    assert "Küche" in text

    await times.async_restore(entry.entry_id, BLIND)
    jobs.async_gateway_create(entry.entry_id, "correct horse", radio=False)
    await wait_until(lambda: not jobs.running)
    assert jobs.job is not None
    assert "may still be too long" not in str(jobs.job["lines"])


# -- motors that report their arrival ------------------------------------------


def _becker(**fields: Any) -> dict[str, Any]:
    """Return a Becker motor as a tester's gateway lists it."""
    return device_object(
        MOTOR,
        ["D2-05-02", "D1-6C-00"],
        friendly_id="Becker",
        states=[{"key": "position", "value": "0"}],
        **fields,
    )


@pytest.fixture
async def becker(hass: HomeAssistant, gateway: FakeGateway) -> ConfigEntry:
    """Set up a gateway with one Becker motor that is fully open."""
    gateway.devices = [_becker(remanState="WrongSecureCode")]
    return await setup_bridge(hass, gateway)


async def _report(gateway: FakeGateway, position: str) -> None:
    await gateway.push(telegram(MOTOR, [{"key": "position", "value": position}]))


def _queries(gateway: FakeGateway) -> list[dict[str, str]]:
    path = f"/devices/{MOTOR}/state"
    return [command for command in _commands(gateway, path) if "query" in command]


async def _begin(hass: HomeAssistant, entry: ConfigEntry) -> tuple[BlindTimes, Session]:
    times = async_blind_times(hass)
    await times.async_start(entry.entry_id, MOTOR, 0, 90)
    assert times.session is not None
    times.async_at(times.session.number, "top")
    return times, times.session


@pytest.mark.parametrize(
    ("device", "problem"),
    [
        (_becker(), None),
        (_becker(configuration={"parameters": []}), None),
        # Has a time of its own and reports by it, even if nobody can read it.
        (
            device_object(MOTOR, "D2-05-02", remanState="WrongSecureCode"),
            "not_read",
        ),
        (device_object(MOTOR, "D2-05-02"), "not_read"),
        (
            _becker(configuration={"parameters": [{"key": "verticalMovementTime"}]}),
            "not_read",
        ),
    ],
)
async def test_a_motor_whose_settings_cannot_be_read_can_be_measured(
    hass: HomeAssistant,
    gateway: FakeGateway,
    device: dict[str, Any],
    problem: str | None,
) -> None:
    gateway.devices = [device]
    await setup_bridge(hass, gateway)
    (blind,) = async_blind_times(hass).async_state()["blinds"]
    assert blind["problem"] == problem
    assert (blind["kind"] == "home_assistant") is (problem is None)


async def test_a_motor_that_reports_its_arrival_needs_no_tap(
    hass: HomeAssistant,
    becker: ConfigEntry,
    gateway: FakeGateway,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The usual status checks would be answered with the target too early.
    monkeypatch.setattr(
        coordinator, "OUTBOUND_STATE_RECONCILIATION_DELAYS", (0.01, 0.03)
    )
    times, session = await _begin(hass, becker)
    for direction, target in (("down", "100"), ("up", "0")):
        await times.async_run(session.number, direction)
        await _report(gateway, "unknown")
        assert session.phase is Phase.RUNNING
        await asyncio.sleep(0.06)
        assert not _queries(gateway)
        await _report(gateway, target)
        assert session.phase is Phase.READY
        assert session.notice is None
    device = becker.runtime_data.coordinator.devices[MOTOR]
    run = becker.runtime_data.coordinator.last_cover_runs[MOTOR, 0]
    assert session.measured["up"] == run.seconds
    assert set(session.measured) == {"down", "up"}
    assert times._reports is None

    await times.async_save(session.number)
    assert session.outcome == "saved"
    assert device.travel_time() == session.new["verticalMovementTime"]
    assert not [r for r in gateway.requests if r[1].endswith("configuration")]


async def test_an_answer_to_a_query_is_no_arrival(
    hass: HomeAssistant, becker: ConfigEntry, gateway: FakeGateway
) -> None:
    times, session = await _begin(hass, becker)
    await times.async_run(session.number, "down")
    await gateway.push(
        telegram(MOTOR, [{"key": "query", "value": "status"}], direction="to")
    )
    await _report(gateway, "100")
    assert session.phase is Phase.RUNNING
    times.async_arrived(session.number)
    assert set(session.measured) == {"down"}


async def test_a_report_after_a_lost_stream_is_no_arrival(
    hass: HomeAssistant, becker: ConfigEntry, gateway: FakeGateway
) -> None:
    """A query may have been missed while no telegrams arrived."""
    times, session = await _begin(hass, becker)
    coord = becker.runtime_data.coordinator
    await times.async_run(session.number, "down")
    connects = coord.stream_connects
    await gateway.close_streams()
    await wait_until(lambda: coord.stream_connects > connects)
    await _report(gateway, "100")
    assert session.phase is Phase.RUNNING
    times.async_arrived(session.number)
    assert set(session.measured) == {"down"}


async def test_a_run_from_the_middle_is_not_counted(
    hass: HomeAssistant, becker: ConfigEntry, gateway: FakeGateway
) -> None:
    await _report(gateway, "40")
    times, session = await _begin(hass, becker)
    await times.async_run(session.number, "down")
    await _report(gateway, "100")
    assert (session.phase, session.notice) == (Phase.READY, "not_full")
    assert session.position == "bottom"
    assert session.measured == {}
    await times.async_run(session.number, "up")
    await _report(gateway, "0")
    assert set(session.measured) == {"up"}


async def test_the_run_of_another_controller_is_not_taken(
    hass: HomeAssistant, becker: ConfigEntry, gateway: FakeGateway
) -> None:
    times, session = await _begin(hass, becker)
    await times.async_run(session.number, "down")
    for position in ("50", "100"):
        await gateway.push(
            telegram(MOTOR, [{"key": "position", "value": position}], direction="to")
        )
    await _report(gateway, "100")
    assert session.phase is Phase.RUNNING
    assert session.measured == {}


async def test_a_report_after_a_stop_changes_nothing(
    hass: HomeAssistant, becker: ConfigEntry, gateway: FakeGateway
) -> None:
    times, session = await _begin(hass, becker)
    await times.async_run(session.number, "down")
    await times.async_stop(session.number)
    await _report(gateway, "100")
    assert (session.phase, session.notice) == (Phase.READY, "stopped")
    assert session.measured == {}


async def test_a_blind_with_a_stored_time_still_needs_the_tap(
    times: BlindTimes, session: Session, gateway: FakeGateway
) -> None:
    times.async_at(session.number, "top")
    await times.async_run(session.number, "down")
    await gateway.push(telegram(BLIND, [{"key": "position", "value": "100"}]))
    assert session.phase is Phase.RUNNING
    assert session.measured == {}


async def test_only_becker_motors_end_a_run_by_their_report(
    times: BlindTimes, entry: ConfigEntry, gateway: FakeGateway
) -> None:
    await times.async_start(entry.entry_id, MOTOR, 0, 90)
    session = times.session
    assert session is not None
    assert not session.reports_arrival
    times.async_at(session.number, "top")
    await times.async_run(session.number, "down")
    await _report(gateway, "100")
    assert session.phase is Phase.RUNNING


async def test_a_report_that_comes_too_early_is_no_arrival(
    hass: HomeAssistant,
    becker: ConfigEntry,
    gateway: FakeGateway,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(measuring, "MIN_RUN_SECONDS", 2.0)
    times, session = await _begin(hass, becker)
    await times.async_run(session.number, "down")
    await _report(gateway, "100")
    assert session.phase is Phase.RUNNING
    assert session.position is None
    assert session.measured == {}


async def test_a_query_while_the_command_waits_is_noticed(
    hass: HomeAssistant, becker: ConfigEntry, gateway: FakeGateway
) -> None:
    times, session = await _begin(hass, becker)
    path = f"/devices/{MOTOR}/state"
    gateway.delays[path] = 0.2
    run = hass.async_create_task(times.async_run(session.number, "down"))
    await wait_until(lambda: bool(_commands(gateway, path)))
    await gateway.push(
        telegram(MOTOR, [{"key": "query", "value": "status"}], direction="to")
    )
    await run
    await _report(gateway, "100")
    assert session.phase is Phase.RUNNING
    assert session.measured == {}


async def test_an_end_that_is_reported_a_little_off_counts(
    hass: HomeAssistant, becker: ConfigEntry, gateway: FakeGateway
) -> None:
    times, session = await _begin(hass, becker)
    for direction, position in (("down", "99"), ("up", "1"), ("down", "99")):
        await times.async_run(session.number, direction)
        await _report(gateway, position)
        assert (session.phase, session.notice) == (Phase.READY, None)
    assert set(session.measured) == {"down", "up"}


async def test_the_user_is_believed_when_the_position_is_unknown(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    gateway.devices = [_becker()]
    gateway.devices[0]["states"] = []
    entry = await setup_bridge(hass, gateway)
    times, session = await _begin(hass, entry)
    await times.async_run(session.number, "down")
    await _report(gateway, "100")
    assert (session.phase, session.notice) == (Phase.READY, None)
    assert set(session.measured) == {"down"}


async def test_unloading_during_a_run_ends_listening(
    hass: HomeAssistant, becker: ConfigEntry, gateway: FakeGateway
) -> None:
    times, session = await _begin(hass, becker)
    await times.async_run(session.number, "down")
    assert times._reports is not None
    await hass.config_entries.async_unload(becker.entry_id)
    assert session.outcome == "interrupted"
    assert times._reports is None


async def test_a_travel_time_set_by_somebody_else_stays(
    times: BlindTimes, session: Session, entry: ConfigEntry, gateway: FakeGateway
) -> None:
    """Only the time that the measurement itself has set is taken back."""
    await entry.runtime_data.coordinator.async_set_device_parameter(
        BLIND, "verticalMovementTime", 30, step=0.01
    )
    gateway.status[CONFIGURATION] = 502
    await times.async_cancel(session.number)
    gateway.status.clear()
    await times.async_restore(entry.entry_id, BLIND)
    assert _stored(gateway)["verticalMovementTime"] == 30


# -- something else moves the blind --------------------------------------------


@pytest.mark.parametrize("end", ["no tap", "cancelled", "reloaded"])
async def test_a_run_of_somebody_else_is_not_stopped(
    hass: HomeAssistant,
    entry: ConfigEntry,
    times: BlindTimes,
    session: Session,
    gateway: FakeGateway,
    monkeypatch: pytest.MonkeyPatch,
    end: str,
) -> None:
    """A blind that opens because of wind must not be stopped on its way."""
    if end == "no tap":
        monkeypatch.setattr(measuring, "STOP_AFTER_SECONDS", 0.2 - session.limit)
    await times.async_run(session.number, "down")
    await entry.runtime_data.coordinator.async_set_cover_position(BLIND, 0)

    if end == "no tap":
        await wait_until(lambda: session.phase is Phase.READY)
        assert session.notice == "moved"
        await times.async_cancel(session.number)
    elif end == "cancelled":
        await times.async_cancel(session.number)
    else:
        await hass.config_entries.async_reload(entry.entry_id)
    await wait_until(lambda: session.phase is Phase.DONE)

    assert _commands(gateway) == [{"position": "100"}, {"position": "0"}]
    assert session.notice is None
    assert _stored(gateway)["verticalMovementTime"] == OLD["verticalMovementTime"]


async def test_the_stop_button_stops_any_run(
    entry: ConfigEntry, times: BlindTimes, session: Session, gateway: FakeGateway
) -> None:
    await times.async_run(session.number, "down")
    await entry.runtime_data.coordinator.async_set_cover_position(BLIND, 0)
    await times.async_stop(session.number)
    assert session.notice == "stopped"
    assert _commands(gateway)[-1] == {"stop": "true"}


async def test_a_command_that_passes_a_waiting_stop_is_not_stopped(
    entry: ConfigEntry, times: BlindTimes, session: Session, gateway: FakeGateway
) -> None:
    """The stop of a cancelled measuring looks again when its turn comes."""
    await times.async_run(session.number, "down")
    gateway.delays[STATE] = 0.1
    opening = asyncio.ensure_future(
        entry.runtime_data.coordinator.async_set_cover_position(BLIND, 0)
    )
    await asyncio.sleep(0)
    await times.async_cancel(session.number)
    await opening
    assert _commands(gateway) == [{"position": "100"}, {"position": "0"}]


async def test_cancelling_a_run_on_its_way_to_the_gateway_still_stops_it(
    times: BlindTimes, session: Session, gateway: FakeGateway
) -> None:
    gateway.delays[STATE] = 0.1
    running = asyncio.ensure_future(times.async_run(session.number, "down"))
    await wait_until(lambda: len(_commands(gateway)) == 1)
    await times.async_cancel(session.number)
    await running
    assert _commands(gateway) == [{"position": "100"}, {"stop": "true"}]


async def test_a_user_who_is_no_administrator_any_more_does_not_follow_the_measuring(
    hass: HomeAssistant, gateway: FakeGateway, page: Any, admin: User
) -> None:
    gateway.devices = [_blind(**OLD)]
    entry = await setup_bridge(hass, gateway)
    times = async_blind_times(hass)
    former = await hass.auth.async_create_user("Former", group_ids=["system-admin"])
    async with page(former) as (call, _events):
        known = len(times._listeners)
        assert (await call("subscribe"))["success"]
        assert len(times._listeners) == known + 1
        # A changed entry is shown while the user is an administrator.
        async_dispatcher_send(hass, SIGNAL_CONFIG_ENTRY_CHANGED, None, entry)
        await hass.async_block_till_done()
        assert len(times._listeners) == known + 1
        await hass.auth.async_update_user(former, group_ids=["system-users"])
        async_dispatcher_send(hass, SIGNAL_CONFIG_ENTRY_CHANGED, None, entry)
        await wait_until(lambda: len(times._listeners) == known, 1)
