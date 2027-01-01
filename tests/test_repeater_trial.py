"""Testing a repeater by switching it on and off, with a gateway over HTTP."""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest
from homeassistant.auth.models import User
from homeassistant.components import persistent_notification
from homeassistant.components.frontend import DATA_PANELS
from homeassistant.config_entries import SIGNAL_CONFIG_ENTRY_CHANGED, ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from homeassistant.util.file import WriteError

from custom_components.opus_greennet.bridge_page import PANEL_URL_PATH
from custom_components.opus_greennet.config_backup import DATA_MANAGER
from custom_components.opus_greennet.const import CONF_ALLOW_SETTING_WRITES, DOMAIN
from custom_components.opus_greennet.coordinator import CommandDelivery
from custom_components.opus_greennet.repeater_trial import (
    COMMAND,
    DATA_REPEATER_TRIAL,
    PANEL_FILE,
    async_repeater_trial,
    async_setup_repeater_trial,
)
from custom_components.opus_greennet.repeater_trial import (
    trial as trial_module,
)
from custom_components.opus_greennet.repeater_trial.evaluation import (
    Count,
    Verdict,
    evaluate,
    totals,
)
from custom_components.opus_greennet.repeater_trial.trial import (
    ISSUE_NOT_RESTORED,
    NOTIFICATION,
    PLANS,
    ROUND,
    RepeaterTrial,
    TrialError,
    day_times,
    part_times,
)
from custom_components.opus_greennet.system_check import RECEPTION_FILE
from tests.fake_gateway import EURID, FakeGateway, device_object, telegram
from tests.ha_helpers import setup_bridge, wait_until

# The fixtures of the page with a real WebSocket connection.
from tests.test_system_check import admin, page  # noqa: F401

REPEATER = "0581AA01"
WEAK = "0581AA02"
OTHER = "0581AA03"
BLIND = "0511A001"
MODE = f"/devices/{REPEATER}/repeaterState"
SWITCH = "D2-01-01"
START = datetime(2026, 12, 28, 9, 0, tzinfo=UTC)


# ── The evaluation ───────────────────────────────────────────────────────────


def _count(asked: int, direct: int, repeated: int = 0, dbm: int = -85) -> Count:
    return {"asked": asked, "direct": [dbm] * direct, "repeater": [-66] * repeated}


def _days(
    days: int, with_it: Callable[[int], Count], without: Callable[[int], Count]
) -> list[tuple[bool, dict[str, Count]]]:
    return [
        (on, {WEAK: (with_it if on else without)(day)})
        for day, on in enumerate(PLANS[days])
    ]


@pytest.mark.parametrize("days", [1, 8, 12])
@pytest.mark.parametrize(
    ("with_it", "without", "verdict"),
    [
        # Far more answers; the days differ a little by themselves.
        (_count(24, 3, 20), _count(24, 14), Verdict.HELPS),
        (_count(24, 14), _count(24, 23), Verdict.HURTS),
        # All answers arrive either way, but much stronger through the repeater.
        (_count(24, 2, 22), _count(24, 24), Verdict.HELPS),
        (_count(24, 24), _count(24, 24), Verdict.NO_DIFFERENCE),
        (_count(5, 5), _count(5, 5), Verdict.TOO_LITTLE),
    ],
)
def test_a_clear_result(
    days: int, with_it: Count, without: Count, verdict: Verdict
) -> None:
    counted = _days(days, lambda _: with_it, lambda _: without)
    assert evaluate(counted, [WEAK]) == (verdict, {WEAK: verdict})


def test_days_that_vary_by_themselves_are_not_clear() -> None:
    """One bad day without the repeater proves nothing."""
    days = _days(8, lambda _: _count(24, 23), lambda day: _count(24, 4 + day * 2))
    days[0][1][WEAK] = _count(24, 6)
    assert evaluate(days, [WEAK])[0] is Verdict.UNCLEAR


def test_better_for_one_and_worse_for_another() -> None:
    days: list[tuple[bool, dict[str, Count]]] = [
        (
            on,
            {
                WEAK: _count(24, 22 if on else 10),
                OTHER: _count(24, 10 if on else 22),
            },
        )
        for on in PLANS[12]
    ]
    verdict, each = evaluate(days, [WEAK, OTHER])
    assert verdict is Verdict.MIXED
    assert each == {WEAK: Verdict.HELPS, OTHER: Verdict.HURTS}


def test_a_device_without_data_keeps_the_result_open() -> None:
    days = _days(8, lambda _: _count(24, 24), lambda _: _count(24, 24))
    verdict, each = evaluate(days, [WEAK, OTHER])
    assert verdict is Verdict.UNCLEAR
    assert each == {WEAK: Verdict.NO_DIFFERENCE, OTHER: Verdict.TOO_LITTLE}


def test_totals() -> None:
    days = _days(8, lambda _: _count(10, 2, 6, -86), lambda _: _count(10, 5))
    assert totals(days, WEAK, True) == {
        "asked": 40,
        "answered": 32,
        "repeated": 24,
        "dbm": -71,
    }
    assert totals(days, OTHER, True) == {
        "asked": 0,
        "answered": 0,
        "repeated": 0,
        "dbm": None,
    }


def test_the_repeater_is_never_switched_while_the_gateway_is_busy() -> None:
    zone = dt_util.get_default_time_zone()
    normal = datetime(2026, 12, 28, 10, 30, tzinfo=zone)
    times = day_times(dt_util.as_utc(normal), 8)
    assert len(times) == 9
    assert {(t.hour, t.minute) for t in map(dt_util.as_local, times)} == {(10, 30)}
    early = datetime(2026, 12, 28, 4, 10, tzinfo=zone)
    assert [dt_util.as_local(t).hour for t in day_times(dt_util.as_utc(early), 8)] == [
        4,
        *[6] * 8,
    ]


# ── A trial ──────────────────────────────────────────────────────────────────


class Clock:
    """The time of the trial."""

    def __init__(self) -> None:
        self.time = START

    def forward(self, **step: float) -> None:
        self.time += timedelta(**step)


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    clock = Clock()
    monkeypatch.setattr(
        trial_module,
        "dt_util",
        SimpleNamespace(
            utcnow=lambda: clock.time,
            now=lambda: dt_util.as_local(clock.time),
            as_local=dt_util.as_local,
            as_utc=dt_util.as_utc,
        ),
    )
    monkeypatch.setattr(trial_module, "ANSWER_SECONDS", 0.1)
    monkeypatch.setattr(trial_module, "BUSY_HOURS", ())
    # The tests look at the clock themselves.
    monkeypatch.setattr(RepeaterTrial, "_tick_soon", lambda self: None)
    return clock


def _device(device_id: str, name: str, mode: str = "off", dbm: int = -60) -> Any:
    return device_object(
        device_id,
        SWITCH,
        friendly_id=name,
        repeaterState=mode,
        dbm=dbm,
        states=[{"key": "switch", "value": "off"}],
    )


@pytest.fixture
async def entry(hass: HomeAssistant, gateway: FakeGateway, clock: Clock) -> ConfigEntry:
    """Set up a gateway whose weak device is only heard with the repeater."""
    gateway.devices = [
        _device(REPEATER, "Flur"),
        _device(WEAK, "Hobbyraum", dbm=-88),
        _device(OTHER, "Bad", "level_1"),
        device_object(
            BLIND,
            "D2-05-02",
            friendly_id="Jalousie",
            repeaterState="off",
            states=[{"key": "position", "value": "0"}],
        ),
        # A gateway can list itself; its ID is a password.
        device_object(EURID, SWITCH, repeaterState="off"),
    ]

    async def answer(method: str, path: str, body: Any) -> None:
        if (
            method == "PUT"
            and path == f"/devices/{WEAK}/state"
            and gateway.devices[0]["repeaterState"] != "off"
        ):
            await gateway.push(_answer())

    gateway.on_request = answer
    return await setup_bridge(hass, gateway)


def _answer(status: str = "1") -> dict[str, Any]:
    return telegram(
        WEAK,
        [{"key": "switch", "value": "off"}],
        telegramInfo={"dbm": -66, "status": status},
    )


@pytest.fixture
def trial(hass: HomeAssistant, entry: ConfigEntry) -> RepeaterTrial:
    return async_repeater_trial(hass)


async def _start(trial: RepeaterTrial, entry: ConfigEntry, days: int = 8) -> Any:
    await trial.async_start(entry.entry_id, REPEATER, [WEAK], days)
    await trial.async_tick()
    return trial.trial


def _modes(gateway: FakeGateway) -> list[str]:
    return [body["repeaterState"] for body in gateway.requests_to("PUT", MODE)]


def _set_by_hand(gateway: FakeGateway, entry: ConfigEntry, index: int, to: str) -> None:
    """Switch a repeater outside the trial, and let the gateway list it."""
    listed = gateway.devices[index]
    listed["repeaterState"] = to
    device = entry.runtime_data.coordinator.get_device(listed["deviceId"])
    device.get_or_create_channel().repeater = to


async def test_who_can_be_chosen(trial: RepeaterTrial, entry: ConfigEntry) -> None:
    state = trial.async_state()
    [shown] = state["gateways"]
    assert state["trial"] is None
    assert shown["available"]
    assert shown["write_access"]
    # No blind may repeat, but one can be asked. The gateway itself is never shown.
    assert [(d["name"], d["mode"]) for d in shown["candidates"]] == [
        ("Bad", "level_1"),
        ("Flur", "off"),
        ("Hobbyraum", "off"),
    ]
    assert [d["name"] for d in shown["watchable"]] == [
        "Hobbyraum",
        "Bad",
        "Flur",
        "Jalousie",
    ]
    # Only one is weak.
    assert shown["proposed"] == [WEAK]
    assert EURID not in str(state)


async def test_a_whole_trial(
    hass: HomeAssistant,
    gateway: FakeGateway,
    clock: Clock,
    trial: RepeaterTrial,
    entry: ConfigEntry,
) -> None:
    await _start(trial, entry)
    assert _modes(gateway) == ["level_1"]
    state: Any = trial.async_state()["trial"]
    assert (state["day"], state["set"], state["verdict"]) == (0, True, None)
    # Nothing is asked twice within the hour.
    asked = len(gateway.requests_to("PUT", f"/devices/{WEAK}/state"))
    await trial.async_tick()
    assert len(gateway.requests_to("PUT", f"/devices/{WEAK}/state")) == asked

    while trial.active:
        clock.forward(hours=3)
        await trial.async_tick()
    # On, off, off, on, off, on, on, off, and it was off before.
    assert _modes(gateway) == ["level_1", "off", "level_1", "off", "level_1", "off"]
    state = trial.async_state()["trial"]
    assert state["outcome"] == "finished"
    assert state["verdict"] == "helps"
    [device] = state["devices"]
    assert device["on"]["answered"] == device["on"]["asked"] == 32
    assert device["on"]["repeated"] == 32
    assert device["off"] == {"asked": 32, "answered": 0, "repeated": 0, "dbm": None}
    assert NOTIFICATION in persistent_notification._async_get_or_create_notifications(
        hass
    )
    # No other device was written to.
    assert {path for method, path, _ in gateway.requests if method == "PUT"} == {
        MODE,
        f"/devices/{WEAK}/state",
    }

    await trial.async_choose(True)
    assert _modes(gateway)[-1] == "level_1"
    state = trial.async_state()["trial"]
    assert state["chosen"] == "level_1"
    await trial.async_dismiss()
    assert trial.async_state()["trial"] is None
    with pytest.raises(TrialError, match="not_now"):
        await trial.async_dismiss()
    with pytest.raises(TrialError, match="not_now"):
        await trial.async_choose(True)


def test_the_parts_of_a_day_leave_out_the_busy_hours() -> None:
    zone = dt_util.get_default_time_zone()
    start = datetime(2026, 12, 27, 10, 45, 13, tzinfo=zone)
    times = [dt_util.as_local(t) for t in part_times(dt_util.as_utc(start), 10)]
    assert len(times) == 11
    lengths = {
        (end - begin).total_seconds() / 60
        for begin, end in zip(times, times[1:], strict=False)
    }
    assert lengths == {110, 290}
    assert not {time.hour for time in times} & {3, 4, 5}
    assert (times[-1].day, times[-1].hour, times[-1].minute) == (28, 8, 5)


async def test_a_trial_of_one_day(
    gateway: FakeGateway,
    clock: Clock,
    trial: RepeaterTrial,
    entry: ConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger=trial_module.__name__)
    await _start(trial, entry, 1)
    ticks = 0
    while trial.active:
        clock.forward(minutes=10)
        await trial.async_tick()
        ticks += 1
    assert ticks == 110
    assert _modes(gateway) == ["level_1", "off"] * 4
    state: Any = trial.async_state()["trial"]
    assert (state["short"], state["outcome"]) == (True, "finished")
    assert (state["verdict"], state["restored"]) == ("helps", True)
    assert [part["asked"] for part in state["plan"]] == [11] * 10
    # The log tells how it was planned, where it is and how it ended.
    assert f"begins with {REPEATER}, short=True, plan=1001011010" in caplog.text
    assert "state=running part=3 of 10, set for 3" in caplog.text
    assert "over, restored=True verdict=helps" in caplog.text
    assert f"{WEAK} verdict=helps with=" in caplog.text


async def test_a_trial_saved_before_there_were_short_ones(
    gateway: FakeGateway, clock: Clock, trial: RepeaterTrial, entry: ConfigEntry
) -> None:
    await _start(trial, entry)
    assert trial.trial is not None
    del trial.trial["short"]
    clock.forward(minutes=10)
    await trial.async_tick()
    state: Any = trial.async_state()["trial"]
    assert not state["short"]
    assert state["plan"][0]["asked"] == 1


async def test_a_restart_goes_on(
    hass: HomeAssistant,
    gateway: FakeGateway,
    clock: Clock,
    trial: RepeaterTrial,
    entry: ConfigEntry,
) -> None:
    await _start(trial, entry)
    trial.async_stop()
    again = RepeaterTrial(hass)
    await again.async_load()
    assert again.trial == trial.trial
    clock.forward(days=1)
    await again.async_tick()
    assert _modes(gateway) == ["level_1", "off"]
    again.async_stop()


async def test_who_was_on_before_is_on_again(
    gateway: FakeGateway, clock: Clock, trial: RepeaterTrial, entry: ConfigEntry
) -> None:
    await trial.async_start(entry.entry_id, OTHER, [WEAK], 8)
    await trial.async_tick()
    clock.forward(days=1)
    await trial.async_tick()
    path = f"/devices/{OTHER}/repeaterState"
    # It is written even on the first day: the list may be older than the mode.
    assert [b["repeaterState"] for b in gateway.requests_to("PUT", path)] == [
        "level_1",
        "off",
    ]
    await trial.async_cancel()
    await trial.async_tick()
    assert gateway.devices[2]["repeaterState"] == "level_1"
    state: Any = trial.async_state()["trial"]
    assert (state["outcome"], state["verdict"]) == ("cancelled", "too_little")


async def test_a_full_disk_does_not_keep_the_repeater_switched(
    hass: HomeAssistant,
    gateway: FakeGateway,
    trial: RepeaterTrial,
    entry: ConfigEntry,
) -> None:
    """Setting it back is more important than the note about it."""
    await _start(trial, entry)
    await trial.async_tick()
    before = len(_modes(gateway))
    assert before
    await trial.async_cancel()
    full = WriteError("No space left on device")
    with patch.object(Store, "_async_write_data", side_effect=full):
        await trial.async_tick()
    assert _modes(gateway)[before:] == ["off"]
    assert not trial.active


async def test_cancelled_before_anything_was_written(
    hass: HomeAssistant,
    gateway: FakeGateway,
    trial: RepeaterTrial,
    entry: ConfigEntry,
) -> None:
    await trial.async_start(entry.entry_id, REPEATER, [WEAK], 8)
    await trial.async_cancel()
    with pytest.raises(TrialError, match="not_now"):
        await trial.async_cancel()
    await trial.async_tick()
    assert not trial.active
    assert _modes(gateway) == []
    # The user is on the page and needs no message.
    assert (
        NOTIFICATION
        not in persistent_notification._async_get_or_create_notifications(hass)
    )


async def test_what_cannot_be_started(
    hass: HomeAssistant,
    trial: RepeaterTrial,
    entry: ConfigEntry,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def refused(code: str, device: str, watched: list[str]) -> None:
        with pytest.raises(TrialError, match=code):
            await trial.async_start(entry.entry_id, device, watched, 8)
        assert trial.trial is None

    await refused("unavailable", BLIND, [WEAK])
    await refused("unavailable", "FFFFFFFF", [WEAK])
    await refused("unavailable", EURID, [WEAK])
    await refused("watched", REPEATER, [])
    await refused("watched", REPEATER, [REPEATER])
    await refused("watched", REPEATER, [WEAK, EURID])
    with pytest.raises(TrialError, match="unavailable"):
        await trial.async_start("unknown", REPEATER, [WEAK], 8)
    coordinator = entry.runtime_data.coordinator
    with monkeypatch.context() as patch:
        patch.setattr(type(coordinator), "available", False)
        await refused("unavailable", REPEATER, [WEAK])
    with monkeypatch.context() as patch:

        async def lost(self: Any, data: Any) -> None:
            """Fail like Home Assistant: with nothing but a line in the log."""

        patch.setattr(trial_module.Store, "async_save", lost)
        await refused("disk", REPEATER, [WEAK])
    hass.config_entries.async_update_entry(
        entry, options={CONF_ALLOW_SETTING_WRITES: False}
    )
    await hass.async_block_till_done()
    await refused("write_access", REPEATER, [WEAK])


async def test_choosing_needs_write_access_and_a_gateway(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
    trial: RepeaterTrial,
    entry: ConfigEntry,
) -> None:
    await _start(trial, entry)
    await trial.async_cancel()
    await trial.async_tick()
    written = len(_modes(gateway))
    hass.config_entries.async_update_entry(
        entry, options={CONF_ALLOW_SETTING_WRITES: False}
    )
    await hass.async_block_till_done()
    with pytest.raises(TrialError, match="write_access"):
        await trial.async_choose(True)
    assert len(_modes(gateway)) == written


async def test_a_watched_device_that_is_gone_is_left_out(
    gateway: FakeGateway, clock: Clock, trial: RepeaterTrial, entry: ConfigEntry
) -> None:
    await _start(trial, entry)
    entry.runtime_data.coordinator.devices.pop(WEAK)
    clock.forward(hours=1)
    await trial.async_tick()
    state: Any = trial.async_state()["trial"]
    assert state["devices"][0]["on"]["asked"] == 1


async def test_the_clock_looks_by_itself(
    hass: HomeAssistant,
    gateway: FakeGateway,
    trial: RepeaterTrial,
    entry: ConfigEntry,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(trial_module, "TICK", timedelta(milliseconds=20))
    await trial.async_start(entry.entry_id, REPEATER, [WEAK], 8)
    await wait_until(lambda: _modes(gateway) == ["level_1"])


async def test_only_one_at_a_time(trial: RepeaterTrial, entry: ConfigEntry) -> None:
    await _start(trial, entry)
    with pytest.raises(TrialError, match="busy"):
        await trial.async_start(entry.entry_id, OTHER, [WEAK], 8)
    for step in (trial.async_restore, trial.async_forget, trial.async_dismiss):
        with pytest.raises(TrialError, match="not_now"):
            await step()


async def test_a_change_that_is_not_confirmed_is_tried_again(
    gateway: FakeGateway, clock: Clock, trial: RepeaterTrial, entry: ConfigEntry
) -> None:
    gateway.status[f"PUT {MODE}"] = 500
    await _start(trial, entry)
    state: Any = trial.async_state()["trial"]
    assert (state["set"], state["problem"]) == (False, True)
    assert not gateway.requests_to("PUT", f"/devices/{WEAK}/state")
    gateway.status.clear()
    await trial.async_tick()
    state = trial.async_state()["trial"]
    assert (state["set"], state["problem"]) == (True, False)
    assert state["devices"][0]["on"]["asked"] == 1


async def test_the_repeater_is_set_back_sooner_or_later(
    hass: HomeAssistant,
    gateway: FakeGateway,
    trial: RepeaterTrial,
    entry: ConfigEntry,
) -> None:
    issues = ir.async_get(hass)
    await _start(trial, entry)
    gateway.status[f"PUT {MODE}"] = 500
    await trial.async_cancel()
    await trial.async_tick()
    state: Any = trial.async_state()["trial"]
    assert (state["state"], state["problem"]) == ("restoring", True)
    issue = issues.async_get_issue(DOMAIN, ISSUE_NOT_RESTORED)
    assert issue
    assert issue.translation_placeholders == {"name": "Flur", "mode": "off"}
    await trial.async_restore()
    gateway.status.clear()
    await trial.async_tick()
    assert not trial.active
    assert gateway.devices[0]["repeaterState"] == "off"
    assert not issues.async_get_issue(DOMAIN, ISSUE_NOT_RESTORED)


async def test_the_user_can_leave_it_as_it_is(
    gateway: FakeGateway, trial: RepeaterTrial, entry: ConfigEntry
) -> None:
    await _start(trial, entry)
    gateway.status[f"PUT {MODE}"] = 500
    await trial.async_cancel()
    await trial.async_tick()
    await trial.async_forget()
    assert not trial.active
    left: Any = trial.async_state()["trial"]
    assert not left["restored"]
    with pytest.raises(HomeAssistantError):
        await trial.async_choose(False)
    state: Any = trial.async_state()["trial"]
    assert state["chosen"] is None


async def test_somebody_changes_the_repeater(
    gateway: FakeGateway, trial: RepeaterTrial, entry: ConfigEntry
) -> None:
    await _start(trial, entry)
    _set_by_hand(gateway, entry, 0, "level_2")
    # The device cannot be asked: nothing is decided.
    gateway.status[f"GET {MODE}"] = 500
    await trial.async_tick()
    assert trial.active
    gateway.status.clear()
    await trial.async_tick()
    state: Any = trial.async_state()["trial"]
    assert (state["state"], state["outcome"]) == ("done", "changed")
    # What somebody else has set stays.
    assert _modes(gateway) == ["level_1"]


async def test_an_old_list_is_not_believed(
    trial: RepeaterTrial, entry: ConfigEntry
) -> None:
    await _start(trial, entry)
    device: Any = entry.runtime_data.coordinator.get_device(REPEATER)
    device.get_or_create_channel().repeater = "off"
    await trial.async_tick()
    assert trial.active


async def test_another_repeater_is_switched(
    gateway: FakeGateway, trial: RepeaterTrial, entry: ConfigEntry
) -> None:
    await _start(trial, entry)
    _set_by_hand(gateway, entry, 2, "off")
    await trial.async_tick()
    state: Any = trial.async_state()["trial"]
    assert (state["state"], state["outcome"]) == ("done", "others_changed")
    assert _modes(gateway) == ["level_1", "off"]


async def test_a_repeater_missing_for_a_while_is_still_set_back(
    hass: HomeAssistant,
    gateway: FakeGateway,
    trial: RepeaterTrial,
    entry: ConfigEntry,
) -> None:
    await _start(trial, entry)
    devices = entry.runtime_data.coordinator.devices
    device = devices.pop(REPEATER)
    await trial.async_tick()
    state: Any = trial.async_state()["trial"]
    assert (state["state"], state["missing"]) == ("running", True)
    await trial.async_cancel()
    await trial.async_tick()
    state = trial.async_state()["trial"]
    assert (state["state"], state["missing"]) == ("restoring", True)
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_NOT_RESTORED)
    devices[REPEATER] = device
    await trial.async_tick()
    state = trial.async_state()["trial"]
    assert (state["state"], state["restored"]) == ("done", True)
    assert _modes(gateway) == ["level_1", "off"]
    assert not ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_NOT_RESTORED)


@pytest.mark.parametrize(("mode", "restored"), [("level_2", False), ("off", True)])
async def test_a_change_the_list_does_not_show_is_noticed(
    gateway: FakeGateway,
    clock: Clock,
    trial: RepeaterTrial,
    entry: ConfigEntry,
    mode: str,
    restored: bool,
) -> None:
    """The coordinator keeps the confirmed mode against older lists for a day."""
    await _start(trial, entry)
    gateway.devices[0]["repeaterState"] = mode
    clock.forward(hours=1)
    # Not answering once is no change.
    gateway.status[f"GET {MODE}"] = 500
    await trial.async_tick()
    assert trial.active
    gateway.status.clear()
    clock.forward(hours=1)
    await trial.async_tick()
    state: Any = trial.async_state()["trial"]
    assert (state["outcome"], state["restored"]) == ("changed", restored)
    assert _modes(gateway) == ["level_1"]


async def test_cancelled_after_somebody_changed_the_repeater(
    gateway: FakeGateway, trial: RepeaterTrial, entry: ConfigEntry
) -> None:
    await _start(trial, entry)
    gateway.devices[0]["repeaterState"] = "level_2"
    await trial.async_cancel()
    await trial.async_tick()
    state: Any = trial.async_state()["trial"]
    assert (state["outcome"], state["restored"]) == ("changed", False)
    assert _modes(gateway) == ["level_1"]


async def test_another_repeater_known_only_later_is_watched_too(
    gateway: FakeGateway, trial: RepeaterTrial, entry: ConfigEntry
) -> None:
    other: Any = entry.runtime_data.coordinator.get_device(OTHER)
    other.get_or_create_channel().repeater = None
    await _start(trial, entry)
    _set_by_hand(gateway, entry, 2, "off")
    await trial.async_tick()
    assert trial.active
    _set_by_hand(gateway, entry, 2, "level_1")
    await trial.async_tick()
    state: Any = trial.async_state()["trial"]
    assert state["outcome"] == "others_changed"


async def test_a_plain_stream_leaves_out_answers(
    trial: RepeaterTrial, entry: ConfigEntry, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = entry.runtime_data.coordinator.client
    with monkeypatch.context() as patch:
        patch.setattr(client, "_stream_framing", "plain")
        with pytest.raises(TrialError, match="stream"):
            await _start(trial, entry)
    await trial.async_start(entry.entry_id, REPEATER, [WEAK], 8)
    monkeypatch.setattr(client, "_stream_framing", "plain")
    await trial.async_tick()
    state: Any = trial.async_state()["trial"]
    assert (state["set"], state["devices"][0]["on"]["asked"]) == (False, 0)
    assert state["waits"] == "stream"


async def test_a_plain_stream_does_not_keep_the_repeater_on(
    gateway: FakeGateway,
    clock: Clock,
    trial: RepeaterTrial,
    entry: ConfigEntry,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await _start(trial, entry)
    client = entry.runtime_data.coordinator.client
    monkeypatch.setattr(client, "_stream_framing", "plain")
    clock.forward(days=8)
    await trial.async_tick()
    state: Any = trial.async_state()["trial"]
    assert (state["state"], state["restored"]) == ("done", True)
    assert _modes(gateway) == ["level_1", "off"]


@pytest.mark.parametrize("mode", ["level_1", "level_2"])
async def test_the_mode_from_before_is_read_from_the_device(
    gateway: FakeGateway, trial: RepeaterTrial, entry: ConfigEntry, mode: str
) -> None:
    """The gateway's list still says off."""
    gateway.devices[0]["repeaterState"] = mode
    gateway.status[f"GET {MODE}"] = 500
    await _start(trial, entry)
    # Without knowing it nothing is written.
    assert _modes(gateway) == []
    gateway.status.clear()
    await trial.async_tick()
    state: Any = trial.async_state()["trial"]
    assert (state["original"], state["level"], state["set"]) == (mode, mode, True)
    await trial.async_cancel()
    await trial.async_tick()
    assert gateway.devices[0]["repeaterState"] == mode


async def test_cancelled_while_the_mode_is_read(
    gateway: FakeGateway, trial: RepeaterTrial, entry: ConfigEntry
) -> None:
    async def cancel(method: str, path: str, body: Any) -> None:
        if (method, path) == ("GET", MODE):
            await trial.async_cancel()

    gateway.on_request = cancel
    await _start(trial, entry)
    state: Any = trial.async_state()["trial"]
    assert (state["state"], state["restored"]) == ("done", True)
    assert _modes(gateway) == []


async def test_the_last_day_ends_while_the_mode_is_read(
    gateway: FakeGateway, clock: Clock, trial: RepeaterTrial, entry: ConfigEntry
) -> None:
    await _start(trial, entry)
    clock.forward(days=8, seconds=-5)

    async def slow(method: str, path: str, body: Any) -> None:
        if (method, path) == ("GET", MODE):
            clock.forward(seconds=10)

    gateway.on_request = slow
    await trial.async_tick()
    await trial.async_tick()
    state: Any = trial.async_state()["trial"]
    assert (state["state"], state["outcome"]) == ("done", "finished")
    assert gateway.devices[0]["repeaterState"] == "off"


async def test_a_mode_nobody_knows_is_not_overwritten(
    gateway: FakeGateway, trial: RepeaterTrial, entry: ConfigEntry
) -> None:
    gateway.devices[0]["repeaterState"] = "level_9"
    await _start(trial, entry)
    assert _modes(gateway) == []
    assert trial.active


async def test_missing_before_anything_was_written(
    hass: HomeAssistant, trial: RepeaterTrial, entry: ConfigEntry
) -> None:
    await trial.async_start(entry.entry_id, REPEATER, [WEAK], 8)
    entry.runtime_data.coordinator.devices.pop(REPEATER)
    await trial.async_cancel()
    await trial.async_tick()
    assert not trial.active
    assert not ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_NOT_RESTORED)


async def test_write_access_is_switched_off_meanwhile(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
    clock: Clock,
    trial: RepeaterTrial,
    entry: ConfigEntry,
) -> None:
    await _start(trial, entry)
    hass.config_entries.async_update_entry(
        entry, options={CONF_ALLOW_SETTING_WRITES: False}
    )
    await hass.async_block_till_done()
    clock.forward(days=1)
    await trial.async_tick()
    state: Any = trial.async_state()["trial"]
    assert (state["set"], state["problem"]) == (False, False)
    assert state["waits"] == "write_access"
    await trial.async_cancel()
    await trial.async_tick()
    assert trial.active
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_NOT_RESTORED)
    assert _modes(gateway) == ["level_1"]
    hass.config_entries.async_update_entry(
        entry, options={CONF_ALLOW_SETTING_WRITES: True}
    )
    await hass.async_block_till_done()
    await trial.async_tick()
    assert _modes(gateway) == ["level_1", "off"]
    assert not trial.active


async def test_a_choice_that_is_not_confirmed_leaves_the_mode_unknown(
    gateway: FakeGateway, trial: RepeaterTrial, entry: ConfigEntry
) -> None:
    await _start(trial, entry)
    await trial.async_cancel()
    await trial.async_tick()
    state: Any = trial.async_state()["trial"]
    assert state["restored"]
    gateway.status[f"GET {MODE}"] = 500
    with pytest.raises(HomeAssistantError):
        await trial.async_choose(True)
    state = trial.async_state()["trial"]
    assert (state["restored"], state["chosen"]) == (False, None)


async def test_nothing_happens_at_a_bad_time(
    hass: HomeAssistant,
    gateway: FakeGateway,
    trial: RepeaterTrial,
    entry: ConfigEntry,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger=trial_module.__name__)
    await trial.async_start(entry.entry_id, REPEATER, [WEAK], 8)
    with monkeypatch.context() as patch:
        patch.setattr(trial_module, "BUSY_HOURS", tuple(range(24)))
        await trial.async_tick()
        state: Any = trial.async_state()["trial"]
        assert state["waits"] == "later"
    assert "to use the radio: the gateway is busy at this hour" in caplog.text
    assert _modes(gateway) == []
    await hass.config_entries.async_unload(entry.entry_id)
    await trial.async_tick()
    state = trial.async_state()["trial"]
    assert state["waits"] == "later"
    assert _modes(gateway) == []
    assert trial.active


async def test_what_does_not_count(
    gateway: FakeGateway,
    trial: RepeaterTrial,
    entry: ConfigEntry,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A request that did not go out says nothing about the device."""
    coordinator = entry.runtime_data.coordinator
    assert await trial._async_ask(coordinator, WEAK) == []

    async def unknown_way(method: str, path: str, body: Any) -> None:
        await gateway.push(_answer("??"))

    gateway.on_request = unknown_way
    assert await trial._async_ask(coordinator, WEAK) is None

    async def no_strength(method: str, path: str, body: Any) -> None:
        await gateway.push(telegram(WEAK, [{"key": "switch", "value": "off"}]))

    gateway.on_request = no_strength
    assert await trial._async_ask(coordinator, WEAK) is None

    gateway.on_request = None
    gateway.status[f"/devices/{WEAK}/state"] = 400
    assert await trial._async_ask(coordinator, WEAK) is None

    async def not_sent(*_args: Any, **_kwargs: Any) -> CommandDelivery:
        return next(iter(set(CommandDelivery) - {CommandDelivery.SENT}))

    monkeypatch.setattr(coordinator, "async_query_device_status", not_sent)
    assert await trial._async_ask(coordinator, WEAK) is None

    async def too_long(*_args: Any, **_kwargs: Any) -> CommandDelivery:
        raise TimeoutError

    monkeypatch.setattr(coordinator, "async_query_device_status", too_long)
    assert await trial._async_ask(coordinator, WEAK) is None


async def test_a_removed_gateway(
    hass: HomeAssistant,
    trial: RepeaterTrial,
    entry: ConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    await _start(trial, entry)
    await trial.async_entry_removed("another")
    assert trial.active
    await hass.config_entries.async_remove(entry.entry_id)
    assert trial.trial is None
    assert "is not set back" in caplog.text


# ── The backup ───────────────────────────────────────────────────────────────


async def test_the_nightly_look_sees_the_mode_from_before(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
    trial: RepeaterTrial,
    entry: ConfigEntry,
) -> None:
    manager = hass.data[DATA_MANAGER]
    await _start(trial, entry)

    def backup() -> dict[str, Any]:
        found = {
            "devices": [
                {"deviceId": REPEATER, "repeaterState": "level_1"},
                {"deviceId": OTHER, "repeaterState": "level_1"},
            ]
        }
        manager._as_before_trial(entry.entry_id, found)
        return {d["deviceId"]: d["repeaterState"] for d in found["devices"]}

    assert backup() == {REPEATER: "off", OTHER: "level_1"}
    await trial.async_cancel()
    await trial.async_tick()
    assert backup() == {REPEATER: "level_1", OTHER: "level_1"}


# ── The page ─────────────────────────────────────────────────────────────────


async def test_the_page_starts_and_ends_a_trial(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
    page: Any,  # noqa: F811
    trial: RepeaterTrial,
    entry: ConfigEntry,
) -> None:
    async with page() as call:
        start = {
            "type": f"{COMMAND}/start",
            "entry_id": entry.entry_id,
            "device_id": REPEATER,
            "watched": [WEAK],
            "days": 8,
        }
        assert not (await call(**start | {"days": 3}))["success"]
        refused = await call(**start | {"device_id": BLIND})
        assert refused["error"]["code"] == "unavailable"
        assert (await call(**start))["success"]
        await trial.async_tick()
        for step, code in (
            ("restore", "not_now"),
            ("forget", "not_now"),
            ("dismiss", "not_now"),
            ("keep_on", "not_now"),
        ):
            answer = await call(type=f"{COMMAND}/step", step=step)
            assert answer["error"]["code"] == code
        assert (await call(type=f"{COMMAND}/step", step="cancel"))["success"]
        await trial.async_tick()
        gateway.status[f"PUT {MODE}"] = 500
        answer = await call(type=f"{COMMAND}/step", step="keep_on")
        assert answer["error"]["code"] == "not_switched"
        gateway.status.clear()
        assert (await call(type=f"{COMMAND}/step", step="keep_on"))["success"]
        assert gateway.devices[0]["repeaterState"] == "level_1"
        assert (await call(type=f"{COMMAND}/step", step="dismiss"))["success"]


async def test_the_page_follows_the_trial(
    hass: HomeAssistant,
    admin: User,  # noqa: F811
    page: Any,  # noqa: F811
    trial: RepeaterTrial,
    entry: ConfigEntry,
) -> None:
    async with page() as call:
        assert (await call(type=f"{COMMAND}/subscribe"))["success"]
        await wait_until(lambda: trial._listeners)
    await wait_until(lambda: not trial._listeners)
    user = await hass.auth.async_create_user("Guest", group_ids=["system-users"])
    async with page(user) as call:
        answer = await call(type=f"{COMMAND}/subscribe")
        assert answer["error"]["code"] == "unauthorized"


async def test_a_second_setup_adds_nothing(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
) -> None:
    await setup_bridge(hass, gateway)
    known = hass.data[DATA_REPEATER_TRIAL]
    await async_setup_repeater_trial(hass)
    assert hass.data[DATA_REPEATER_TRIAL] is known
    config: Any = hass.data[DATA_PANELS][PANEL_URL_PATH].config
    [tab] = [tab for tab in config["tabs"] if tab["path"] == "repeater-trial"]
    assert not tab["nav"]


def _keys(source: str, language: str) -> list[str]:
    start = source.index(f"\n  {language}: {{")
    table = source[start + 7 : source.index("\n  },\n", start)]
    return re.findall(r"(?:^ +|[{,] )(\w+): ?[\[{\"]", table, re.MULTILINE)


def test_the_page_has_every_text_in_both_languages() -> None:
    source = PANEL_FILE.read_text(encoding="utf-8")
    assert (english := _keys(source, "en")) == _keys(source, "de")
    texts = set(english)
    for verdict in Verdict:
        assert texts >= {verdict.value}
    for code in ("busy", "unavailable", "watched", "disk", "not_now", "not_switched"):
        assert code in texts
    for outcome in ("cancelled", "changed", "others_changed", "stream", "missing"):
        assert outcome in texts


@pytest.mark.parametrize("file", [PANEL_FILE, RECEPTION_FILE])
def test_the_page_never_writes_html(file: Path) -> None:
    source = file.read_text(encoding="utf-8")
    for forbidden in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write"):
        assert forbidden not in source


def test_the_page_is_left_by_the_arrow_in_its_header() -> None:
    script = PANEL_FILE.read_text(encoding="utf-8")
    assert "backButton(" in script
    assert 'name: "tabs"' not in script


def test_the_devices_are_asked_about_once_an_hour() -> None:
    assert timedelta(hours=1) == ROUND


async def test_a_user_who_is_no_administrator_any_more_does_not_follow_the_trial(
    hass: HomeAssistant,
    admin: User,  # noqa: F811
    page: Any,  # noqa: F811
    trial: RepeaterTrial,
    entry: ConfigEntry,
) -> None:
    former = await hass.auth.async_create_user("Former", group_ids=["system-admin"])
    async with page(former) as call:
        assert (await call(type=f"{COMMAND}/subscribe"))["success"]
        await wait_until(lambda: trial._listeners)
        await hass.auth.async_update_user(former, group_ids=["system-users"])
        async_dispatcher_send(hass, SIGNAL_CONFIG_ENTRY_CHANGED, None, entry)
        await wait_until(lambda: not trial._listeners, 1)
