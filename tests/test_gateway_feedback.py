"""Estimates, checks and telegrams on their own, without a coordinator."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest
from homeassistant.core import HomeAssistant

from custom_components.opus_greennet.enocean_device import EnOceanDevice
from custom_components.opus_greennet.gateway import cover_runs, feedback, telegrams
from custom_components.opus_greennet.gateway.cover_runs import CoverRunTimer
from custom_components.opus_greennet.gateway.errors import SUPERSEDED, request_error
from custom_components.opus_greennet.gateway.feedback import CommandFeedback
from custom_components.opus_greennet.gateway.radio_journal import RadioJournal
from custom_components.opus_greennet.gateway.sent_commands import (
    OWN_COMMAND_ECHO_SECONDS,
    SentCommands,
)
from custom_components.opus_greennet.gateway.telegrams import TelegramReader
from custom_components.opus_greennet.gateway.usage_feed import UsageFeed
from custom_components.opus_greennet.last_change import ChangeTracker
from custom_components.opus_greennet.reception_days import ReceptionDays
from tests.fake_gateway import telegram

SWITCH, DIMMER, BLIND = "SWITCH", "DIMMER", "BLIND"
TRAVEL = 20.0
# When a channel is asked after a command, and when its estimate ends.
CHECKS = [5.0, 20.0]
EXPIRY = 30.0


class Clock:
    """Time that only moves in a test, with the timers that wait for it."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.timers: list[tuple[float, Callable[[Any], None]]] = []

    def __call__(self) -> float:
        return self.now

    def call_later(
        self, _hass: HomeAssistant, delay: float, action: Callable[[Any], None]
    ) -> Callable[[], None]:
        timer = (self.now + delay, action)
        self.timers.append(timer)
        return lambda: self.timers.remove(timer) if timer in self.timers else None

    async def advance(self, seconds: float) -> None:
        end = self.now + seconds
        while due := sorted(
            (timer for timer in self.timers if timer[0] <= end), key=lambda t: t[0]
        ):
            self.timers.remove(due[0])
            self.now = due[0][0]
            due[0][1](None)
            await asyncio.sleep(0)
        self.now = end


class Bench:
    """The parts, two channels of each kind of device, and what they told."""

    def __init__(self, hass: HomeAssistant, clock: Clock) -> None:
        self.clock = clock
        self.devices = {
            SWITCH: EnOceanDevice(SWITCH, SWITCH, [{"eep": "D2-01-12"}]),
            DIMMER: EnOceanDevice(DIMMER, DIMMER, [{"eep": "D2-01-03"}]),
            BLIND: EnOceanDevice(BLIND, BLIND, [{"eep": "D2-05-00"}]),
        }
        for number in (0, 1):
            channel = self.devices[BLIND].get_or_create_channel(number)
            channel.position = 100
            channel.vertical_movement_time = TRAVEL
            self.devices[SWITCH].get_or_create_channel(number).is_on = False
            self.devices[DIMMER].get_or_create_channel(number).brightness = 0
        self.available = True
        self.asked: list[tuple[str, int]] = []
        self.hold: asyncio.Event | None = None
        self.answers: list[tuple[str, int, bool]] = []
        self.goals_changed = 0
        self.shown: list[str] = []
        self.looked_up: list[str] = []
        self.runs = CoverRunTimer()
        self.sent = SentCommands()
        self.changes = ChangeTracker()
        self.usage = MagicMock()
        journal = RadioJournal(str)

        def show(device: EnOceanDevice) -> None:
            self.shown.append(device.device_id)

        self.feedback = CommandFeedback(
            hass,
            "AABB0011",
            journal,
            self.runs,
            get_device=self.devices.get,
            is_available=lambda: self.available,
            show=show,
            query_status=self._query,
            on_goals_changed=self._goals_changed,
            on_command_answer=lambda *answer: self.answers.append(answer),
        )
        inventory: Any = SimpleNamespace(
            devices=self.devices,
            lookup_unknown=self.looked_up.append,
            heard=lambda *_: None,
        )
        self.reader = TelegramReader(
            inventory,
            self.feedback,
            self.runs,
            self.sent,
            journal,
            changes=self.changes,
            usage=self.usage,
            usage_feed=UsageFeed(self.usage, self.devices.get),
            reception_days=ReceptionDays(),
            show=show,
        )

    async def _query(
        self, device_id: str, channel: int, still_needed: Callable[[], bool]
    ) -> None:
        if self.hold is not None:
            await self.hold.wait()
        if not still_needed():
            raise request_error("request_cancelled", device_id, SUPERSEDED)
        self.asked.append((device_id, channel))

    def _goals_changed(self) -> None:
        self.goals_changed += 1

    def tell(self, device_id: str, key: str, value: Any, channel: int = 0) -> None:
        """Let a device report."""
        self._telegram(device_id, key, value, channel, "from")

    def command(self, device_id: str, key: str, value: Any, channel: int = 0) -> None:
        """Let another controller send a command."""
        self._telegram(device_id, key, value, channel, "to")

    def _telegram(
        self, device_id: str, key: str, value: Any, channel: int, direction: str
    ) -> None:
        functions = [
            {"key": "channel", "value": str(channel)},
            {"key": key, "value": value},
        ]
        document = telegram(device_id, functions, direction=direction)
        self.reader.handle(document["telegram"])

    def value(self, device_id: str, channel: int = 0) -> Any:
        """Return what is shown for a channel."""
        shown = self.devices[device_id].channels[channel]
        if device_id == SWITCH:
            return shown.is_on
        return shown.position if device_id == BLIND else shown.brightness


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    clock = Clock()
    for module in (cover_runs, feedback, telegrams):
        monkeypatch.setattr(module, "monotonic", clock)
    monkeypatch.setattr(feedback, "async_call_later", clock.call_later)
    return clock


@pytest.fixture
def bench(hass: HomeAssistant, clock: Clock) -> Bench:
    return Bench(hass, clock)


# Device, function, commanded value, what is shown for it, another value.
OUTPUTS = [
    pytest.param(SWITCH, "switch", "on", True, "off", False, id="switch"),
    pytest.param(DIMMER, "dimValue", "60", 60, "20", 20, id="dimmer"),
]


# ── switch and dimmer: when a report comes, if it comes ────────────────────


@pytest.mark.parametrize("channel", [0, 1])
@pytest.mark.parametrize(
    ("device", "key", "value", "shown", "other", "other_shown"), OUTPUTS
)
async def test_a_report_in_time_ends_the_wait(
    bench: Bench, device, key, value, shown, other, other_shown, channel
) -> None:
    bench.command(device, key, value, channel)
    assert bench.value(device, channel) == shown
    bench.tell(device, key, value, channel)
    await bench.clock.advance(100)
    assert bench.asked == []
    assert bench.answers == [(device, channel, True)]
    assert bench.value(device, channel) == shown
    assert bench.clock.timers == []


@pytest.mark.parametrize("channel", [0, 1])
@pytest.mark.parametrize(
    ("device", "key", "value", "shown", "other", "other_shown"), OUTPUTS
)
async def test_without_a_report_the_estimate_is_withdrawn(
    bench: Bench, device, key, value, shown, other, other_shown, channel
) -> None:
    before = bench.value(device, channel)
    bench.command(device, key, value, channel)
    await bench.clock.advance(EXPIRY - 1)
    assert bench.asked == [(device, channel)] * len(CHECKS)
    assert bench.value(device, channel) == shown
    await bench.clock.advance(2)
    assert bench.value(device, channel) == before
    assert bench.answers == [(device, channel, False)]
    assert bench.clock.timers == []

    # The late report still counts, but it answers nothing any more.
    bench.tell(device, key, value, channel)
    assert bench.value(device, channel) == shown
    assert bench.answers == [(device, channel, False)]


@pytest.mark.parametrize(
    ("device", "key", "value", "shown", "other", "other_shown"), OUTPUTS
)
async def test_the_report_of_one_channel_says_nothing_about_the_other(
    bench: Bench, device, key, value, shown, other, other_shown
) -> None:
    for channel in (0, 1):
        bench.command(device, key, value, channel)
    bench.tell(device, key, value, 1)
    assert bench.answers == [(device, 1, True)]
    await bench.clock.advance(EXPIRY + 1)
    assert bench.asked == [(device, 0)] * len(CHECKS)
    assert bench.answers == [(device, 1, True), (device, 0, False)]
    assert bench.value(device, 1) == shown
    assert bench.value(device, 0) != shown


@pytest.mark.parametrize(
    ("device", "key", "value", "shown", "other", "other_shown"), OUTPUTS
)
async def test_the_same_report_twice_answers_once(
    bench: Bench, device, key, value, shown, other, other_shown
) -> None:
    bench.command(device, key, value)
    bench.tell(device, key, value)
    bench.tell(device, key, value)
    assert bench.answers == [(device, 0, True)]
    assert bench.feedback.revision(device, 0, key) == 2
    assert bench.value(device) == shown


@pytest.mark.parametrize(
    ("device", "key", "value", "shown", "other", "other_shown"), OUTPUTS
)
async def test_reports_in_the_wrong_order_show_the_last_one(
    bench: Bench, device, key, value, shown, other, other_shown
) -> None:
    """What a device reports always wins over what was asked of it."""
    bench.command(device, key, other)
    bench.command(device, key, value)
    bench.tell(device, key, value)
    bench.tell(device, key, other)
    assert bench.value(device) == other_shown
    await bench.clock.advance(100)
    assert bench.value(device) == other_shown
    assert bench.asked == []


# ── a blind ────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("channel", [0, 1])
async def test_a_blind_that_never_reports_shows_its_last_position(
    bench: Bench, channel: int
) -> None:
    bench.command(BLIND, "position", 0, channel)
    assert bench.feedback.goals == {(BLIND, channel): 100}
    assert bench.devices[BLIND].channels[channel].movement == "opening"
    assert bench.value(BLIND, channel) == 100
    await bench.clock.advance(TRAVEL + 8)
    assert bench.feedback.goals == {}
    assert bench.value(BLIND, channel) == 0
    assert bench.feedback.position_origin(BLIND, channel) == "assumed"
    await bench.clock.advance(60)
    assert bench.asked == [(BLIND, channel)] * 2
    assert bench.value(BLIND, channel) == 100
    assert bench.feedback.position_origin(BLIND, channel) == "restored"
    assert bench.answers == [(BLIND, channel, False)]
    assert bench.goals_changed == 2


async def test_a_late_report_of_a_blind_replaces_the_estimate(bench: Bench) -> None:
    bench.command(BLIND, "position", 0)
    await bench.clock.advance(TRAVEL + 9)
    bench.tell(BLIND, "position", 3)
    await bench.clock.advance(100)
    assert bench.value(BLIND) == 3
    assert bench.feedback.position_origin(BLIND, 0) == "reported"
    assert bench.asked == []
    assert bench.clock.timers == []


async def test_a_blind_reports_twice_and_late(bench: Bench) -> None:
    bench.command(BLIND, "position", 0)
    await bench.clock.advance(TRAVEL)
    bench.tell(BLIND, "position", 0)
    bench.tell(BLIND, "position", 0)
    assert bench.runs.last[BLIND, 0].seconds == TRAVEL
    assert bench.answers == [(BLIND, 0, True)]
    assert bench.feedback.goals == {}
    # A report from the way that arrives after the one from the end.
    bench.tell(BLIND, "position", 40)
    assert bench.value(BLIND) == 40
    assert bench.runs.last[BLIND, 0].seconds == TRAVEL


async def test_the_other_channel_of_a_blind_goes_on(bench: Bench) -> None:
    bench.command(BLIND, "position", 0, 0)
    bench.command(BLIND, "position", 0, 1)
    await bench.clock.advance(TRAVEL)
    bench.tell(BLIND, "position", 0, 1)
    assert bench.feedback.goals == {(BLIND, 0): 100}
    assert list(bench.runs.last) == [(BLIND, 1)]
    assert bench.value(BLIND, 0) == 100


@pytest.mark.parametrize("channel", [0, 1])
async def test_another_controller_turns_a_running_blind(
    bench: Bench, channel: int
) -> None:
    bench.command(BLIND, "position", 0, channel)
    await bench.clock.advance(TRAVEL / 2)
    bench.command(BLIND, "position", 100, channel)
    shown = bench.devices[BLIND].channels[channel]
    assert bench.feedback.goals == {(BLIND, channel): 0}
    assert shown.movement == "closing"
    # Half way back, and nothing of the first run is left.
    await bench.clock.advance(TRAVEL / 2 + 8)
    assert bench.feedback.goals == {}
    assert bench.value(BLIND, channel) == 100
    assert bench.asked == []
    await bench.clock.advance(100)
    assert bench.asked == [(BLIND, channel)] * 2
    # Where it turned is not known, so this is no measured run.
    assert bench.runs.last == {}


async def test_a_stop_from_elsewhere_ends_a_run_on_the_way(bench: Bench) -> None:
    bench.command(BLIND, "position", 0)
    await bench.clock.advance(TRAVEL / 4)
    bench.command(BLIND, "stop", "true")
    assert bench.feedback.goals == {}
    assert bench.value(BLIND) == 75
    bench.command(BLIND, "position", 0)
    await bench.clock.advance(TRAVEL)
    bench.tell(BLIND, "position", 0)
    # It started from a place that nobody reported.
    assert bench.runs.last == {}


async def test_the_answer_to_a_query_is_no_arrival(bench: Bench) -> None:
    bench.command(BLIND, "position", 0)
    bench.command(BLIND, "query", "status")
    await bench.clock.advance(TRAVEL + 3)
    bench.tell(BLIND, "position", 0)
    assert bench.runs.last == {}
    bench.usage.queried.assert_called_once_with(BLIND, 0)


# ── checks ─────────────────────────────────────────────────────────────────


async def test_nothing_is_asked_while_the_gateway_is_away(bench: Bench) -> None:
    bench.command(SWITCH, "switch", "on")
    bench.available = False
    await bench.clock.advance(EXPIRY - 1)
    assert bench.asked == []


async def test_one_check_waits_per_channel(bench: Bench) -> None:
    bench.command(SWITCH, "switch", "on")
    bench.hold = asyncio.Event()
    await bench.clock.advance(CHECKS[-1] + 1)
    assert len(bench.feedback._tasks) == 1
    bench.hold.set()
    await asyncio.gather(*bench.feedback._tasks)
    assert bench.asked == [(SWITCH, 0)]


async def test_a_report_drops_the_check_that_waits(bench: Bench) -> None:
    bench.command(SWITCH, "switch", "on")
    bench.hold = asyncio.Event()
    await bench.clock.advance(CHECKS[0])
    bench.tell(SWITCH, "switch", "on")
    bench.hold.set()
    await asyncio.gather(*bench.feedback._tasks)
    assert bench.asked == []


@pytest.mark.parametrize("end", ["outage", "forget", "close"])
async def test_nothing_is_left_behind(bench: Bench, end: str) -> None:
    for device, key, value in [
        (SWITCH, "switch", "on"),
        (DIMMER, "dimValue", "60"),
        (BLIND, "position", 0),
    ]:
        bench.command(device, key, value)
    bench.hold = asyncio.Event()
    await bench.clock.advance(CHECKS[0])
    if end == "outage":
        bench.feedback.drop_estimates()
    elif end == "forget":
        for device in bench.devices:
            bench.feedback.forget(device)
            bench.runs.forget(device)
    else:
        await bench.feedback.async_close()
        assert bench.feedback._tasks == set()
    bench.hold.set()
    await asyncio.gather(*bench.feedback._tasks)
    assert bench.clock.timers == []
    assert bench.feedback.goals == {}
    assert bench.asked == []
    assert bench.answers == []


# ── whose command it was ───────────────────────────────────────────────────

ON = [{"key": "switch", "value": "on"}]
OFF = [{"key": "switch", "value": "off"}]


def test_one_echo_per_command_and_only_for_a_short_time() -> None:
    sent = SentCommands()
    sent.was_sent(SWITCH, ON, 10.0, is_query=False)
    assert not sent.is_echo(SWITCH, OFF, 10.5)
    assert not sent.is_echo(DIMMER, ON, 10.5)
    assert sent.is_echo(SWITCH, ON, 10.5)
    assert not sent.is_echo(SWITCH, ON, 10.5)

    sent.was_sent(SWITCH, ON, 20.0, is_query=False)
    assert not sent.is_echo(SWITCH, ON, 20.0 + OWN_COMMAND_ECHO_SECONDS)


def test_a_command_on_its_way_is_ours_however_long_it_takes() -> None:
    sent = SentCommands()
    sent.sending(SWITCH, ON)
    assert not sent.is_from_elsewhere(SWITCH, ON, 500.0)
    assert sent.is_from_elsewhere(SWITCH, OFF, 500.0)
    sent.was_sent(SWITCH, ON, 500.0, is_query=False)
    assert not sent.is_from_elsewhere(SWITCH, ON, 501.0)
    assert sent.is_from_elsewhere(SWITCH, ON, 503.0)


async def test_our_own_echo_changes_nothing(bench: Bench) -> None:
    functions = [{"key": "channel", "value": "0"}, *ON]
    bench.sent.was_sent(SWITCH, functions, bench.clock.now, is_query=False)
    bench.command(SWITCH, "switch", "on")
    assert bench.value(SWITCH) is False
    assert bench.clock.timers == []
    assert bench.shown == []


async def test_a_foreign_command_while_ours_waits_is_only_noted(bench: Bench) -> None:
    bench.sent.request_started(SWITCH)
    bench.command(SWITCH, "switch", "on")
    assert bench.value(SWITCH) is False
    assert bench.clock.timers == []
    bench.sent.request_ended(SWITCH)
    bench.tell(SWITCH, "switch", "on")
    assert bench.value(SWITCH) is True
    assert SWITCH in bench.shown


async def test_an_unknown_sender_is_looked_up_and_heard_by_listeners(
    bench: Bench,
) -> None:
    heard: list[Any] = []
    stop = bench.reader.listen(heard.append)
    bench.tell("NOBODY", "switch", "on")
    assert bench.looked_up == ["NOBODY"]
    assert [item["deviceId"] for item in heard] == ["NOBODY"]
    stop()
    stop()
    bench.tell("NOBODY", "switch", "on")
    assert len(heard) == 1


# ── usage ──────────────────────────────────────────────────────────────────


def test_reports_wait_until_the_type_is_known(bench: Bench) -> None:
    usage = MagicMock()
    unknown = EnOceanDevice("NEW", "New", [{"eep": "FF-FF-FF"}])
    devices = {"NEW": unknown, SWITCH: bench.devices[SWITCH]}
    feed = UsageFeed(usage, devices.get)
    feed.count("NEW", ON)
    feed.count(SWITCH, ON)
    assert [call.args[0] for call in usage.reported.call_args_list] == [SWITCH]

    unknown.eeps = [{"eep": "D2-01-01"}]
    feed.count("NEW", OFF)
    assert usage.reported.call_count == 1
    feed.count_waiting()
    waited = [call.args[:2] for call in usage.reported.call_args_list[1:]]
    assert waited == [("NEW", ON), ("NEW", OFF)]


@pytest.mark.parametrize(("device", "left"), [(None, []), ("NEW", ["ALSO"])])
def test_what_waits_is_dropped_with_the_reports(
    device: str | None, left: list[str]
) -> None:
    usage = MagicMock()
    unknown = {name: EnOceanDevice(name, name, []) for name in ("NEW", "ALSO")}
    feed = UsageFeed(usage, unknown.get)
    for name in unknown:
        feed.count(name, ON)
        assert usage.reported.call_count == 0
    feed.interrupted(device)
    usage.interrupted.assert_called_once_with(device)
    for item in unknown.values():
        item.eeps = [{"eep": "D2-01-01"}]
    feed.count_waiting()
    assert [call.args[0] for call in usage.reported.call_args_list] == left


def test_reports_that_wait_are_limited_and_found_at_once(bench: Bench) -> None:
    """Every further report once looked at all those before it."""
    usage = MagicMock()
    unknown = {name: EnOceanDevice(name, name, []) for name in ("NEW", "ALSO")}
    compared = 0

    class Name(str):
        __slots__ = ()
        __hash__ = str.__hash__

        def __eq__(self, other: object) -> bool:
            nonlocal compared
            compared += 1
            return str.__eq__(self, other)

    feed = UsageFeed(usage, {**unknown, SWITCH: bench.devices[SWITCH]}.get)
    for number in range(300):
        feed.count(Name("NEW"), [{"key": "switch", "value": str(number)}])
        feed.count(Name(SWITCH), ON)
    feed.count(Name("ALSO"), ON)
    assert compared < 3000
    assert sum(map(len, (feed._waiting or {}).values())) == 201
    assert usage.reported.call_count == 300

    usage.reset_mock()
    unknown["NEW"].eeps = [{"eep": "D2-01-01"}]
    feed.count_waiting()
    values = [call.args[1][0]["value"] for call in usage.reported.call_args_list]
    assert values == [str(number) for number in range(100, 300)]


def test_a_query_does_not_make_the_command_before_it_foreign() -> None:
    sent = SentCommands()
    sent.was_sent(SWITCH, ON, 10.0, is_query=False)
    query = [{"key": "query", "value": "status"}]
    sent.was_sent(SWITCH, query, 10.5, is_query=True)
    assert not sent.is_from_elsewhere(SWITCH, ON, 11.0)
