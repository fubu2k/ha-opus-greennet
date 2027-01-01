"""Who switched an output last, worked out from the order of telegrams."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import restore_state

from custom_components.opus_greennet.const import DOMAIN
from custom_components.opus_greennet.last_change import (
    ChangeSource,
    ChangeTracker,
    LastChange,
    restored_change,
    same_targets,
    stored_change,
)
from tests.fake_gateway import EURID, FakeGateway, device_object, telegram
from tests.ha_helpers import (
    seed_restored_states,
    setup_bridge,
    wait_for_entity,
    wait_until,
)

NOW = datetime(2026, 12, 24, 12, tzinfo=UTC)
DEVICE = "0581AA01"
BUTTON = ChangeSource.DEVICE_BUTTON
HOME = ChangeSource.HOME_ASSISTANT
OTHER = ChangeSource.OTHER_CONTROLLER
WALL = ChangeSource.WIRELESS_OR_TIMER
UNKNOWN = ChangeSource.UNKNOWN


def _state(value: object, key: str = "switch", channel: int = 0) -> list[dict]:
    return [{"key": key, "value": value, "channel": str(channel)}]


class Actuator:
    """One actuator and a clock."""

    def __init__(self, listed: list[dict]) -> None:
        self.tracker = ChangeTracker()
        self.tracker.connected(0.0)
        self.tracker.listed(DEVICE, listed, 0.0, NOW)

    def report(self, now: float, functions: list[dict], **options: bool) -> None:
        self.tracker.reported(DEVICE, functions, now, NOW, **options)

    def press(self, now: float, action: str = "pressed") -> None:
        self.report(now, [{"key": "buttonA0", "value": action}])

    def command(self, now: float, functions: list[dict], source=HOME) -> None:
        self.tracker.commanded(DEVICE, functions, source, now)

    def source(self, channel: int = 0) -> ChangeSource | None:
        change = self.tracker.changes.get((DEVICE, channel))
        return None if change is None else change.source


@pytest.fixture
def lamp() -> Actuator:
    return Actuator(_state("off"))


@pytest.fixture
def blind() -> Actuator:
    return Actuator(_state(0, "position") + _state(0, "angle"))


@pytest.mark.parametrize(
    ("before", "source"),
    [
        (lambda lamp: lamp.press(999.8), BUTTON),
        (lambda lamp: lamp.command(999.8, _state("on")), HOME),
        (lambda lamp: lamp.command(999.8, _state("on"), OTHER), OTHER),
        (lambda lamp: None, WALL),
        (lambda lamp: lamp.tracker.queried(DEVICE, 0, 999.0), UNKNOWN),
        # Neither can be behind it any more.
        (lambda lamp: lamp.press(990.0, "released"), WALL),
        (lambda lamp: lamp.command(980.0, _state("on")), WALL),
        # The opposite was asked for.
        (lambda lamp: lamp.command(999.8, _state("off")), WALL),
        # The gateway refused it.
        (
            lambda lamp: (
                lamp.command(999.8, _state("on")),
                lamp.tracker.refused(DEVICE, _state("on"), 999.8),
            ),
            WALL,
        ),
        (lambda lamp: lamp.tracker.connected(995.0), UNKNOWN),
    ],
)
def test_a_switch(
    lamp: Actuator, before: Callable[[Actuator], object], source: ChangeSource
) -> None:
    before(lamp)
    lamp.report(1000.0, _state("on"))
    assert lamp.tracker.changes[DEVICE, 0] == LastChange(source, NOW)


def test_the_newest_cause_counts(lamp: Actuator) -> None:
    lamp.press(999.0)
    lamp.command(999.5, _state("on"))
    lamp.report(1000.0, _state("on"))
    assert lamp.source() is HOME


def test_the_same_state_again_is_no_change(lamp: Actuator) -> None:
    lamp.command(1000.0, _state("on"))
    lamp.report(1000.2, _state("on"))
    lamp.report(1001.0, _state("on"))
    assert lamp.source() is HOME
    # The command is answered, so it does not explain what follows.
    lamp.report(1002.0, _state("off"))
    assert lamp.source() is WALL


def test_a_first_report_is_no_change() -> None:
    lamp = Actuator([])
    lamp.report(1000.0, _state("on"))
    assert lamp.source() is None


def test_a_button_counts_only_for_the_output_it_switched() -> None:
    pair = Actuator(_state("off") + _state("off", channel=1))
    pair.press(1000.0)
    pair.report(1000.1, _state("off"))
    pair.report(1000.2, _state("on", channel=1))
    assert (pair.source(0), pair.source(1)) == (None, BUTTON)


def test_a_state_the_gateway_passed_on_names_no_wall_switch(lamp: Actuator) -> None:
    lamp.report(1000.0, _state("on"), telegram=False)
    assert lamp.source() is UNKNOWN


def test_a_dimmer_keeps_the_cause_while_it_dims() -> None:
    dimmer = Actuator(_state(0, "dimValue"))
    dimmer.command(1000.0, _state(80, "dimValue"))
    dimmer.report(1001.0, _state(40, "dimValue"))
    dimmer.report(1030.0, _state(80, "dimValue"))
    assert dimmer.source() is HOME
    # Held for longer than a short press.
    dimmer.press(1100.0)
    dimmer.report(1104.0, _state(30, "dimValue"))
    assert dimmer.source() is BUTTON


def test_a_dimmer_that_fades_slowly_keeps_the_cause() -> None:
    """It reports an invalid level until the fade is over."""
    dimmer = Actuator(_state(0, "dimValue") + _state("off"))
    dimmer.press(1000.0)
    dimmer.press(1000.2, "released")
    dimmer.report(1000.3, _state("invalid", "dimValue") + _state("on"))
    assert dimmer.source() is BUTTON
    dimmer.report(1012.0, _state(100, "dimValue") + _state("on"))
    assert dimmer.source() is BUTTON
    # The fade is over, and one that ends where it began leaves nothing behind.
    dimmer.report(1020.0, _state(0, "dimValue") + _state("off"))
    assert dimmer.source() is WALL
    dimmer.press(1100.0, "released")
    dimmer.report(1100.1, _state("invalid", "dimValue"))
    dimmer.report(1105.0, _state(0, "dimValue"))
    dimmer.report(1110.0, _state(50, "dimValue"))
    assert dimmer.source() is WALL


@pytest.mark.parametrize("value", ["unknown", None, "toggle"])
def test_what_is_no_state_changes_nothing(lamp: Actuator, value: object) -> None:
    """The next real state is then compared with the last real one."""
    lamp.command(1000.0, _state("on"))
    lamp.report(1000.1, _state("on"))
    lamp.tracker.listed(DEVICE, _state(value), 1050.0, NOW)
    lamp.report(1100.0, _state(value))
    lamp.report(1200.0, _state("on"))
    assert lamp.source() is HOME


def test_slats_that_turn_keep_the_cause(blind: Actuator) -> None:
    """The gateway passes on a device object while the blind still moves."""
    blind.command(1000.0, _state(100, "angle"))
    moving = _state("unknown", "position") + _state(100, "angle")
    blind.report(1000.5, moving, telegram=False)
    blind.tracker.listed(DEVICE, moving, 1000.6, NOW)
    assert blind.source() is None
    blind.report(1002.0, _state(0, "position") + _state(100, "angle"))
    assert blind.source() is HOME


def test_a_wall_switch_right_after_a_command_counts() -> None:
    dimmer = Actuator(_state(0, "dimValue"))
    dimmer.command(1000.0, _state(80, "dimValue"))
    dimmer.report(1001.0, _state(40, "dimValue"))
    dimmer.report(1002.0, _state(0, "dimValue"))
    assert dimmer.source() is WALL


def test_a_refused_command_leaves_the_one_before(lamp: Actuator) -> None:
    lamp.command(1000.0, _state("on"), OTHER)
    lamp.command(1000.5, _state("on"))
    lamp.tracker.refused(DEVICE, _state("on"), 1000.5)
    lamp.report(1001.0, _state("on"))
    assert lamp.source() is OTHER


@pytest.mark.parametrize(
    ("start", "source"),
    [
        (lambda blind: blind.press(1000.0), BUTTON),
        (lambda blind: blind.command(1000.0, _state(100, "position")), HOME),
        (lambda blind: None, WALL),
        (lambda blind: blind.tracker.queried(DEVICE, 0, 999.0), UNKNOWN),
    ],
)
def test_a_blind_keeps_the_cause_for_the_whole_run(
    blind: Actuator, start: Callable[[Actuator], object], source: ChangeSource
) -> None:
    start(blind)
    blind.report(1000.5, _state("unknown", "position"))
    # A status query on the way does not hide who started it.
    blind.tracker.queried(DEVICE, 0, 1031.0)
    blind.report(1031.5, _state("unknown", "position"))
    blind.report(1032.0, _state(100, "position"))
    blind.report(1034.0, _state(100, "angle"))
    assert blind.source() is source


def test_a_button_that_stops_a_blind_counts(blind: Actuator) -> None:
    blind.command(1000.0, _state(100, "position"))
    blind.report(1000.5, _state("unknown", "position"))
    blind.press(1010.0)
    blind.report(1010.5, _state(40, "position"))
    assert blind.source() is BUTTON
    # The press is used up.
    blind.report(1100.0, _state("unknown", "position"))
    blind.report(1130.0, _state(100, "position"))
    assert blind.source() is WALL


def test_a_blind_that_did_not_move_forgets_the_cause(blind: Actuator) -> None:
    blind.press(1000.0, "released")
    blind.report(1001.0, _state(0, "position"))
    assert blind.source() is None
    blind.report(1100.0, _state(50, "position"))
    assert blind.source() is WALL


def test_a_blind_that_ends_where_it_started_was_moved(blind: Actuator) -> None:
    """Seen at the gateway: four commands within five seconds, back to open."""
    for now, position in ((1000.0, 5), (1001.0, 27), (1003.4, 25), (1004.4, 0)):
        blind.command(now, _state(position, "position"), OTHER)
        blind.report(now + 0.4, _state("unknown", "position"))
    blind.report(1013.7, _state("unknown", "position"))
    assert blind.source() is None
    blind.report(1014.8, _state(0, "position"))
    assert blind.tracker.changes[DEVICE, 0] == LastChange(OTHER, NOW)

    # The end reported once more is no second change.
    later = NOW + timedelta(seconds=1)
    blind.tracker.reported(DEVICE, _state(0, "position"), 1015.8, later)
    assert blind.tracker.changes[DEVICE, 0].at == NOW


def test_a_run_that_was_never_finished_moves_nothing_later(blind: Actuator) -> None:
    blind.command(1000.0, _state(50, "position"))
    blind.report(1000.5, _state("unknown", "position"))
    blind.report(2000.0, _state(0, "position"))
    assert blind.source() is None


def test_a_run_from_before_the_connection_is_unknown(blind: Actuator) -> None:
    blind.tracker.connected(1000.0)
    blind.report(1030.0, _state(100, "position"))
    assert blind.source() is UNKNOWN


def test_a_change_during_an_interruption_is_unknown(lamp: Actuator) -> None:
    lamp.press(1000.0)
    lamp.report(1000.1, _state("on"))
    lamp.tracker.listed(DEVICE, _state("on"), 1100.0, NOW)
    assert lamp.source() is BUTTON
    lamp.tracker.listed(DEVICE, _state("off"), 1100.0, NOW)
    assert lamp.tracker.changes[DEVICE, 0] == LastChange(UNKNOWN, None)


@pytest.mark.parametrize(
    ("target", "listed", "found"),
    [
        ("on", 1050.0, LastChange(HOME, NOW - timedelta(seconds=30))),
        # It asked for something else, or it is too long ago.
        ("off", 1050.0, LastChange(UNKNOWN, None)),
        ("on", 1400.0, LastChange(UNKNOWN, None)),
    ],
)
def test_a_command_during_an_interruption(
    lamp: Actuator, target: str, listed: float, found: LastChange
) -> None:
    lamp.command(1020.0, _state(target))
    lamp.tracker.connected(listed)
    lamp.tracker.listed(DEVICE, _state("on"), listed, NOW)
    assert lamp.tracker.changes[DEVICE, 0] == found


def test_a_blind_started_during_an_interruption(blind: Actuator) -> None:
    blind.command(1000.0, _state(100, "position"))
    blind.tracker.connected(1020.0)
    blind.tracker.listed(DEVICE, _state("unknown", "position"), 1020.0, NOW)
    blind.report(1021.0, _state("unknown", "position"))
    blind.report(1035.0, _state(100, "position"))
    assert blind.source() is HOME


def test_a_blind_that_starts_again_at_once(blind: Actuator) -> None:
    blind.command(1000.0, _state(100, "position"))
    blind.report(1000.5, _state("unknown", "position"))
    blind.report(1030.0, _state(100, "position"))
    # An old state the gateway passes on is no new run.
    blind.report(1030.2, _state("unknown", "position"), telegram=False)
    blind.report(1030.4, _state(100, "position"))
    assert blind.source() is HOME
    blind.report(1032.0, _state("unknown", "position"))
    blind.report(1034.0, _state(80, "position"))
    assert blind.source() is WALL


def test_the_report_of_the_command_before_the_last(lamp: Actuator) -> None:
    lamp.command(1000.0, _state("on"), OTHER)
    lamp.command(1000.3, _state("off"))
    lamp.report(1000.4, _state("on"))
    assert lamp.source() is OTHER
    lamp.report(1000.6, _state("off"))
    assert lamp.source() is HOME


def test_what_follows_a_command_during_an_interruption() -> None:
    dimmer = Actuator(_state(0, "dimValue") + _state("off"))
    dimmer.command(1000.0, _state(80, "dimValue"))
    dimmer.tracker.connected(1020.0)
    dimmer.tracker.listed(DEVICE, _state(80, "dimValue") + _state("on"), 1020.0, NOW)
    assert dimmer.source() is HOME
    blind = Actuator(_state(0, "position") + _state(0, "angle"))
    blind.command(1000.0, _state(100, "position"))
    blind.tracker.connected(1040.0)
    blind.tracker.listed(
        DEVICE, _state(100, "position") + _state(100, "angle"), 1040.0, NOW
    )
    assert blind.source() is HOME


def test_a_late_start_report_keeps_the_command(blind: Actuator) -> None:
    blind.command(1000.0, _state(100, "position"))
    blind.report(1006.5, _state("unknown", "position"))
    blind.report(1030.0, _state(100, "position"))
    assert blind.source() is HOME


def test_a_lost_command_explains_no_later_run(blind: Actuator) -> None:
    blind.command(1000.0, _state(100, "position"))
    blind.report(1100.0, _state("unknown", "position"))
    blind.report(1130.0, _state(100, "position"))
    assert blind.source() is WALL


def test_a_command_the_output_did_not_follow_is_over(blind: Actuator) -> None:
    """The status query some seconds later finds it at rest."""
    blind.command(1000.0, _state(100, "position"))
    blind.report(1020.0, _state(0, "position"))
    blind.report(1100.0, _state(80, "position"))
    assert blind.source() is WALL


def test_the_command_before_the_last_is_over_with_it(blind: Actuator) -> None:
    blind.command(1000.0, _state(50, "position"))
    blind.report(1000.5, _state("unknown", "position"))
    blind.command(1005.0, _state(30, "position"), OTHER)
    blind.report(1005.5, _state("unknown", "position"))
    blind.report(1015.0, _state(29, "position"))
    assert blind.source() is OTHER
    blind.report(1060.0, _state(80, "position"))
    assert blind.source() is WALL


def test_a_telegram_after_the_state_that_was_passed_on(lamp: Actuator) -> None:
    lamp.report(1000.0, _state("on"), telegram=False)
    assert lamp.source() is UNKNOWN
    lamp.report(1000.1, _state("on"))
    assert lamp.source() is WALL
    # A later one tells nothing new.
    lamp.report(1100.0, _state("off"), telegram=False)
    lamp.report(1150.0, _state("off"))
    assert lamp.source() is UNKNOWN


def test_a_run_whose_reports_were_passed_on_first(blind: Actuator) -> None:
    blind.report(1000.0, _state("unknown", "position"), telegram=False)
    blind.report(1000.1, _state("unknown", "position"))
    blind.report(1030.0, _state(100, "position"), telegram=False)
    blind.report(1030.1, _state(100, "position"))
    assert blind.source() is WALL


def test_a_blind_whose_end_was_passed_on_first(blind: Actuator) -> None:
    blind.report(1030.0, _state(100, "position"), telegram=False)
    assert blind.source() is UNKNOWN
    blind.report(1030.1, _state(100, "position"))
    assert blind.source() is WALL


@pytest.mark.parametrize(("mode", "end"), [("firstDown", 100), ("firstUp", 0)])
def test_a_reference_run_back_to_an_end(mode: str, end: int) -> None:
    target = 100 - end
    blind = Actuator(_state(target, "position"))
    blind.command(
        1000.0,
        [*_state(target, "position"), {"key": "repositioning", "value": mode}],
    )
    blind.report(1000.5, _state("unknown", "position"))
    blind.report(1030.0, _state(end, "position"))
    blind.report(1030.5, _state("unknown", "position"))
    blind.report(1060.0, _state(target, "position"))
    assert blind.source() is HOME


def test_an_answered_query_hides_nothing(lamp: Actuator) -> None:
    lamp.tracker.queried(DEVICE, 0, 1000.0)
    lamp.report(1000.2, _state("off"))
    lamp.report(1003.0, _state("on"))
    assert lamp.source() is WALL


def test_letting_go_after_a_command_is_no_cause(lamp: Actuator) -> None:
    lamp.press(1000.0)
    lamp.report(1000.1, _state("on"))
    lamp.command(1000.5, _state("off"))
    lamp.press(1000.6, "released")
    lamp.report(1000.7, _state("off"))
    assert lamp.source() is HOME


def test_a_stop_and_malformed_functions_are_accepted(blind: Actuator) -> None:
    blind.command(1000.0, [{"key": "stop", "value": "true"}])
    blind.report(1000.5, [{"key": "position", "value": 40, "channel": "x"}])
    assert blind.source() is None
    blind.report(1000.6, _state(40, "position"))
    assert blind.source() is HOME


def test_a_deleted_device_is_forgotten(lamp: Actuator) -> None:
    lamp.command(1000.0, _state("on"))
    lamp.report(1000.1, _state("on"))
    lamp.tracker.forget(DEVICE)
    assert lamp.source() is None
    assert lamp.tracker.values((DEVICE, 0)) == {}


def test_letting_go_of_a_button_is_no_second_press(blind: Actuator) -> None:
    blind.command(1000.0, _state(100, "position"))
    blind.report(1000.5, _state("unknown", "position"))
    blind.press(1010.0)
    blind.report(1010.1, _state(40, "position"))
    blind.press(1010.3, "released")
    # Turning the slats belongs to it.
    blind.report(1012.0, _state(100, "angle"))
    assert blind.source() is BUTTON
    blind.report(1130.0, _state(100, "position"))
    assert blind.source() is WALL


@pytest.mark.parametrize(("key", "ended"), [("position", 49), ("dimValue", 49)])
def test_a_command_that_ended_close_to_its_target_is_over(key: str, ended: int) -> None:
    output = Actuator(_state(0, key))
    output.command(1000.0, _state(50, key))
    output.report(1010.0, _state(ended, key))
    assert output.source() is HOME
    output.report(1040.0, _state(80, key))
    assert output.source() is WALL


def test_a_command_that_ended_elsewhere_is_over(blind: Actuator) -> None:
    """For example because something blocked the blind."""
    blind.command(1000.0, _state(100, "position"))
    blind.report(1010.0, _state(30, "position"))
    blind.report(1012.0, _state(50, "angle"))
    assert blind.source() is HOME
    blind.report(1040.0, _state(80, "position"))
    assert blind.source() is WALL


def test_a_reference_run_keeps_the_cause() -> None:
    """The blind reports the end it drives to before it goes to the target."""
    blind = Actuator(_state(70, "position"))
    blind.command(1000.0, _state(50, "position"))
    blind.report(1000.5, _state("unknown", "position"))
    blind.report(1030.0, _state(0, "position"))
    blind.report(1030.5, _state("unknown", "position"))
    blind.report(1055.0, _state(50, "position"))
    assert blind.source() is HOME
    blind.report(1090.0, _state(80, "position"))
    assert blind.source() is WALL


def test_a_missing_position_is_no_movement(blind: Actuator) -> None:
    blind.command(1000.0, _state(100, "position"))
    blind.report(1020.0, _state(100, "position"))
    blind.report(1100.0, _state(None, "position"), telegram=False)
    blind.report(1101.0, _state(100, "position"))
    assert blind.source() is HOME


def test_a_dimmer_that_fades_out_keeps_the_cause() -> None:
    dimmer = Actuator(_state(80, "dimValue"))
    dimmer.command(1000.0, _state(0, "dimValue"))
    dimmer.report(1001.0, _state(40, "dimValue"))
    assert dimmer.source() is HOME
    # Almost there is not the end yet.
    dimmer.report(1002.0, _state(2, "dimValue"))
    dimmer.report(1002.5, _state(0, "dimValue"))
    assert dimmer.source() is HOME


def test_a_fade_from_before_the_connection_is_unknown() -> None:
    dimmer = Actuator(_state(0, "dimValue"))
    dimmer.tracker.connected(1000.0)
    dimmer.report(1018.0, _state(100, "dimValue"))
    assert dimmer.source() is UNKNOWN


def test_a_refused_command_brings_back_none_that_is_over() -> None:
    dimmer = Actuator(_state(0, "dimValue"))
    dimmer.command(1000.0, _state(80, "dimValue"), OTHER)
    dimmer.command(1000.5, _state(80, "dimValue"))
    dimmer.report(1000.8, _state(80, "dimValue"))
    dimmer.tracker.refused(DEVICE, _state(80, "dimValue"), 1000.5)
    dimmer.report(1030.0, _state(40, "dimValue"))
    assert dimmer.source() is WALL


def test_a_refused_command_leaves_a_newer_one(lamp: Actuator) -> None:
    lamp.command(1000.0, _state("off"))
    lamp.command(1000.5, _state("on"), OTHER)
    lamp.tracker.refused(DEVICE, _state("off"), 1000.0)
    lamp.report(1001.0, _state("on"))
    assert lamp.source() is OTHER


def test_a_query_counts_only_for_its_output() -> None:
    pair = Actuator(_state("off") + _state("off", channel=1))
    pair.tracker.queried(DEVICE, 0, 1000.0)
    pair.report(1002.0, _state("on", channel=1))
    assert pair.source(1) is WALL


@pytest.mark.parametrize(
    ("first", "second", "same"),
    [
        (_state("on"), _state("on"), True),
        (_state("on"), _state("off"), False),
        (_state("on"), _state("on", channel=1), False),
        # The gateway may write a level in another way or add the state.
        (_state("50", "dimValue"), _state(50, "dimValue") + _state("on"), True),
        (_state(50, "position"), _state(80, "position"), False),
        (_state(50, "position"), _state(50, "angle"), False),
        (_state(50, "position"), _state("true", "stop"), False),
        (_state("true", "stop"), _state("true", "stop"), True),
    ],
)
def test_same_targets(first: list[dict], second: list[dict], same: bool) -> None:
    assert same_targets(first, second) is same


def test_a_stored_change_can_be_read_back() -> None:
    change = LastChange(HOME, NOW)
    assert restored_change(stored_change(change, {"switch": "on"})) == (
        change,
        {"switch": "on"},
    )


@pytest.mark.parametrize(
    "data",
    [
        {},
        {"source": "me", "at": None, "values": {}},
        {"source": "home_assistant", "at": "soon", "values": {}},
        {"source": "home_assistant", "at": 5, "values": {}},
        {"source": "home_assistant", "at": None, "values": None},
    ],
)
def test_an_unusable_stored_change_is_ignored(data: dict) -> None:
    assert restored_change(data) is None


def test_what_happened_since_the_start_wins_over_the_stored(lamp: Actuator) -> None:
    lamp.report(1000.0, _state("on"))
    lamp.tracker.restore((DEVICE, 0), LastChange(HOME, NOW), {"switch": "off"})
    assert lamp.source() is WALL


async def test_sensor_follows_the_stream(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    gateway.devices = [device_object(DEVICE, "D2-01-01", states=_state("off"))]
    entry = await setup_bridge(hass, gateway)
    sensor = await wait_for_entity(hass, "sensor", f"{EURID}_{DEVICE}_last_changed_by")
    switch = await wait_for_entity(hass, "switch", f"{EURID}_{DEVICE}")
    assert hass.states.get(sensor).state == "unknown"

    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": switch}, blocking=True
    )
    await gateway.push(telegram(DEVICE, _state("on")))
    await wait_until(lambda: hass.states.get(sensor).state == "home_assistant")
    assert hass.states.get(sensor).attributes["changed_at"] is not None

    await gateway.push(telegram(DEVICE, _state("off"), direction="to"))
    await gateway.push(telegram(DEVICE, _state("off")))
    await wait_until(lambda: hass.states.get(sensor).state == "other_controller")

    # A status query of ours that is still waiting does not hide it.
    coordinator = entry.runtime_data.coordinator
    coordinator._sent_commands._echoes.clear()  # noqa: SLF001
    coordinator._sent_commands.request_started(DEVICE)  # noqa: SLF001
    await gateway.push(telegram(DEVICE, _state("on"), direction="to"))
    coordinator._sent_commands.request_ended(DEVICE)  # noqa: SLF001
    coordinator.last_changes.changes.clear()
    await gateway.push(telegram(DEVICE, _state("on")))
    await wait_until(lambda: hass.states.get(sensor).state == "other_controller")
    await gateway.push(telegram(DEVICE, _state("off")))
    await wait_until(lambda: hass.states.get(sensor).state != "other_controller")

    await gateway.push(telegram(DEVICE, [{"key": "buttonA0", "value": "pressed"}]))
    await gateway.push(telegram(DEVICE, _state("on")))
    await wait_until(lambda: hass.states.get(sensor).state == "device_button")


async def test_sensor_shows_a_run_that_ends_where_it_started(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    gateway.devices = [device_object(DEVICE, "D2-05-02", states=_state(0, "position"))]
    await setup_bridge(hass, gateway)
    sensor = await wait_for_entity(hass, "sensor", f"{EURID}_{DEVICE}_last_changed_by")
    await gateway.push(telegram(DEVICE, _state(5, "position"), direction="to"))
    await gateway.push(telegram(DEVICE, _state("unknown", "position")))
    await gateway.push(telegram(DEVICE, _state(0, "position"), direction="to"))
    await gateway.push(telegram(DEVICE, _state("unknown", "position")))
    await gateway.push(telegram(DEVICE, _state(0, "position")))
    await wait_until(lambda: hass.states.get(sensor).state == "other_controller")


@pytest.mark.parametrize(
    ("listed", "state"), [("on", "home_assistant"), ("off", "unknown")]
)
async def test_sensor_survives_a_restart(
    hass: HomeAssistant, gateway: FakeGateway, listed: str, state: str
) -> None:
    """Unless the output was switched while Home Assistant was not running."""
    sensor = (
        er.async_get(hass)
        .async_get_or_create("sensor", DOMAIN, f"{EURID}_{DEVICE}_last_changed_by")
        .entity_id
    )
    seed_restored_states(
        hass,
        {
            sensor: restore_state.StoredState(
                State(sensor, "home_assistant"),
                restore_state.RestoredExtraData(
                    stored_change(LastChange(HOME, NOW), {"switch": "on"})
                ),
                NOW,
            )
        },
    )
    gateway.devices = [device_object(DEVICE, "D2-01-01", states=_state(listed))]
    await setup_bridge(hass, gateway)
    await wait_until(lambda: hass.states.get(sensor) is not None)
    assert hass.states.get(sensor).state == state


async def test_a_command_in_the_queue_hides_no_other_controller(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """Only one that was sent can have an echo."""
    gateway.devices = [device_object(DEVICE, "D2-01-01", states=_state("off"))]
    entry = await setup_bridge(hass, gateway)
    sensor = await wait_for_entity(hass, "sensor", f"{EURID}_{DEVICE}_last_changed_by")
    switch = await wait_for_entity(hass, "switch", f"{EURID}_{DEVICE}")
    coordinator = entry.runtime_data.coordinator
    waiting = asyncio.Event()
    release = asyncio.Event()

    async def queued(*args: object, **options: object) -> None:
        waiting.set()
        await release.wait()
        raise HomeAssistantError("cancelled")

    with patch.object(coordinator._radio, "async_request", queued):
        command = hass.async_create_task(
            hass.services.async_call(
                "switch", "turn_on", {"entity_id": switch}, blocking=True
            )
        )
        await waiting.wait()
        await gateway.push(telegram(DEVICE, _state("on"), direction="to"))
        await gateway.push(telegram(DEVICE, _state("on")))
        await wait_until(lambda: hass.states.get(sensor).state == "other_controller")
        release.set()
        with pytest.raises(HomeAssistantError):
            await command


@pytest.mark.parametrize(
    ("sent", "state", "source"),
    [
        # The echo of the own command, and one that asks for something else.
        (_state("on"), "on", "home_assistant"),
        (_state("off"), "off", "other_controller"),
        ([{"key": "query", "value": "status"}], "off", "unknown"),
    ],
)
async def test_a_telegram_while_a_command_is_not_answered(
    hass: HomeAssistant,
    gateway: FakeGateway,
    sent: list[dict],
    state: str,
    source: str,
) -> None:
    gateway.devices = [device_object(DEVICE, "D2-01-01", states=_state("off"))]
    entry = await setup_bridge(hass, gateway)
    sensor = await wait_for_entity(hass, "sensor", f"{EURID}_{DEVICE}_last_changed_by")
    switch = await wait_for_entity(hass, "switch", f"{EURID}_{DEVICE}")
    coordinator = entry.runtime_data.coordinator
    gateway.delays[f"/devices/{DEVICE}/state"] = 1
    # The connection is new; only what follows counts here.
    coordinator.last_changes._connected_at = None  # noqa: SLF001
    command = hass.async_create_task(
        hass.services.async_call(
            "switch", "turn_on", {"entity_id": switch}, blocking=True
        )
    )
    await wait_until(lambda: DEVICE in coordinator._sent_commands._last)  # noqa: SLF001
    if state == "off":
        await gateway.push(telegram(DEVICE, _state("on")))
        await wait_until(lambda: hass.states.get(sensor).state == "home_assistant")
    await gateway.push(telegram(DEVICE, sent, direction="to"))
    await gateway.push(telegram(DEVICE, _state(state)))
    await wait_until(lambda: hass.states.get(sensor).state == source)
    await command


async def test_an_echo_after_the_answer_can_be_written_in_another_way(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    gateway.devices = [
        device_object(DEVICE, "D2-01-01", states=_state("off")),
    ]
    await setup_bridge(hass, gateway)
    sensor = await wait_for_entity(hass, "sensor", f"{EURID}_{DEVICE}_last_changed_by")
    switch = await wait_for_entity(hass, "switch", f"{EURID}_{DEVICE}")
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": switch}, blocking=True
    )
    echo = _state("on") + _state(100, "dimValue")
    await gateway.push(telegram(DEVICE, echo, direction="to"))
    await gateway.push(telegram(DEVICE, _state("on")))
    await wait_until(lambda: hass.states.get(sensor).state == "home_assistant")
