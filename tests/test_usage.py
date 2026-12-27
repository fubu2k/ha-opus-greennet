"""Operating hours and switching: counting, keeping and the page."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from custom_components.opus_greennet import async_remove_config_entry_device
from custom_components.opus_greennet.alarm_outputs import async_store_alarms
from custom_components.opus_greennet.const import DOMAIN
from custom_components.opus_greennet.enocean_device import DeviceProfile
from custom_components.opus_greennet.system_check import COMMAND
from custom_components.opus_greennet.usage import (
    UsageCounter,
    async_forget_saved_usage,
    usage_store,
)
from tests.fake_gateway import EURID, FakeGateway, device_object, telegram
from tests.ha_helpers import setup_bridge, wait_until

# The fixtures of the page with a real WebSocket connection.
from tests.test_system_check import admin, page  # noqa: F401

DEVICE = "0581AA01"
AT = datetime(2026, 12, 26, 9, 0, tzinfo=UTC)


class Clock:
    """A clock the test moves."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def counter(clock: Clock) -> UsageCounter:
    return UsageCounter(clock)


def _functions(channel: int = 0, **values: Any) -> list[dict[str, Any]]:
    return [
        {"key": "channel", "value": str(channel)},
        *({"key": key, "value": value} for key, value in values.items()),
    ]


def _result(counter: UsageCounter, channel: int = 0) -> tuple[int, int]:
    usage = {item["channel"]: item for item in counter.as_list(DEVICE)}[channel]
    return usage["switched"], usage["seconds"]  # type: ignore[return-value]


# -- lights and switches --------------------------------------------------------


def test_a_switch_counts_time_and_cycles(counter: UsageCounter, clock: Clock) -> None:
    for state, after in (("off", 5), ("on", 60), ("on", 40), ("off", 500), ("on", 7)):
        counter.reported(DEVICE, _functions(switch=state), AT)
        clock.now += after
    # The time under way counts as well, and a repeated report is no cycle.
    assert _result(counter) == (2, 107)
    assert counter.as_list(DEVICE)[0]["since"] == AT.isoformat()


def test_already_on_at_the_start_is_no_cycle(
    counter: UsageCounter, clock: Clock
) -> None:
    counter.reported(DEVICE, _functions(switch="on"), AT, listed=True)
    clock.now += 30
    assert _result(counter) == (0, 30)


def test_a_dimmer_counts_brightness_changes_as_one(
    counter: UsageCounter, clock: Clock
) -> None:
    for level in ("0", "50", "invalid", "80"):
        counter.reported(DEVICE, _functions(dimValue=level), AT)
        clock.now += 10
    counter.reported(DEVICE, _functions(dimValue="0"), AT)
    clock.now += 10
    assert _result(counter) == (1, 30)


def test_outputs_are_counted_apart(counter: UsageCounter, clock: Clock) -> None:
    counter.reported(DEVICE, _functions(0, switch="off"), AT)
    counter.reported(DEVICE, _functions(1, switch="on"), AT)
    clock.now += 10
    assert _result(counter, 0) == (0, 0)
    assert _result(counter, 1) == (0, 10)


def test_time_without_a_connection_is_missing(
    counter: UsageCounter, clock: Clock
) -> None:
    counter.reported(DEVICE, _functions(switch="on"), AT)
    clock.now += 10
    counter.interrupted()
    clock.now += 1000
    counter.reported(DEVICE, _functions(switch="on"), AT, listed=True)
    clock.now += 5
    assert _result(counter) == (0, 15)
    counter.reported(DEVICE, _functions(switch="off"), AT)
    counter.interrupted()
    # Switched on meanwhile: that was at least one cycle.
    counter.reported(DEVICE, _functions(switch="on"), AT, listed=True)
    assert _result(counter) == (1, 15)


def test_only_the_device_that_is_gone_stops(
    counter: UsageCounter, clock: Clock
) -> None:
    counter.reported(DEVICE, _functions(switch="on"), AT)
    counter.reported("other", _functions(switch="on"), AT)
    counter.interrupted("other")
    clock.now += 10
    assert _result(counter) == (0, 10)
    assert counter.as_list("other")[0]["seconds"] == 0


# -- blinds ---------------------------------------------------------------------


def test_a_blind_counts_runs_and_motor_time(
    counter: UsageCounter, clock: Clock
) -> None:
    def report(after: float, **options: Any) -> None:
        values = {key: options.pop(key) for key in ("position", "angle")}
        clock.now += after
        counter.reported(DEVICE, _functions(**values), AT, **options)

    report(0, position="0", angle="0", listed=True, telegram=False)
    assert _result(counter) == (0, 0)
    report(100, position="unknown", angle="unknown")
    report(1, position="unknown", angle="unknown")
    # The gateway still passes on the old position.
    report(1, position="0", angle="0", telegram=False)
    report(28, position="100", angle="0")
    # The slats follow; that is the same run.
    report(2, position="100", angle="50")
    assert _result(counter) == (1, 30)
    # A run that ends where it began.
    report(100, position="unknown", angle="unknown")
    report(4, position="100", angle="50")
    assert _result(counter) == (2, 34)
    # A run whose start was missed.
    report(100, position="40", angle="50")
    assert _result(counter) == (3, 34)
    # A run whose end was missed.
    report(100, position="unknown", angle="unknown")
    report(5000, position="unknown", angle="unknown")
    report(10, position="0", angle="0")
    assert _result(counter) == (5, 44)


def test_the_reports_of_a_real_blind(counter: UsageCounter, clock: Clock) -> None:
    """Replay the reports of an actuator at firmware 1.21.30.

    It repeats "unknown" about a second before it reports the end, and never
    knows its angle.
    """
    start = clock.now
    for at, position in ((0, 85.0), (100.0, "unknown"), (126.8, "unknown"), (127.9, 0)):
        clock.now = start + at
        functions = [
            {"key": "position", "value": position},
            {"key": "angle", "value": "unknown"},
            {"key": "lockingMode", "value": "unblock"},
        ]
        counter.reported(DEVICE, functions, AT)
    assert _result(counter) == (1, 28)


def test_slats_alone_do_not_end_a_run(counter: UsageCounter, clock: Clock) -> None:
    counter.reported(DEVICE, _functions(position="0", angle="0"), AT)
    counter.reported(DEVICE, _functions(position="unknown"), AT)
    clock.now += 5
    counter.reported(DEVICE, _functions(angle="30"), AT)
    clock.now += 5
    counter.reported(DEVICE, _functions(position="70"), AT)
    assert _result(counter) == (1, 10)


def test_a_blind_that_moves_at_the_connection_counts_once(
    counter: UsageCounter, clock: Clock
) -> None:
    counter.reported(DEVICE, _functions(position="0"), AT)
    counter.interrupted()
    clock.now += 60
    counter.reported(DEVICE, _functions(position="unknown"), AT, listed=True)
    clock.now += 10
    counter.reported(DEVICE, _functions(position="80"), AT)
    assert _result(counter) == (1, 0)


def test_an_interrupted_run_counts_once(counter: UsageCounter, clock: Clock) -> None:
    counter.reported(DEVICE, _functions(position="0"), AT)
    counter.reported(DEVICE, _functions(position="unknown"), AT)
    clock.now += 5
    counter.interrupted()
    clock.now += 60
    counter.reported(DEVICE, _functions(position="100"), AT, listed=True)
    assert _result(counter) == (1, 5)
    clock.now += 60
    counter.reported(DEVICE, _functions(position="0"), AT)
    assert _result(counter) == (2, 5)


def test_slats_reported_during_a_run_are_no_later_run(
    counter: UsageCounter, clock: Clock
) -> None:
    counter.reported(DEVICE, _functions(position="0", angle="0"), AT)
    counter.reported(DEVICE, _functions(position="unknown"), AT)
    counter.reported(DEVICE, _functions(angle="30"), AT)
    counter.reported(DEVICE, _functions(position="70"), AT)
    clock.now += 60
    counter.reported(DEVICE, _functions(position="70", angle="30"), AT)
    assert _result(counter) == (1, 0)


def test_the_answer_to_a_query_does_not_end_a_run(
    counter: UsageCounter, clock: Clock
) -> None:
    counter.queried(DEVICE, 0)
    counter.reported(DEVICE, _functions(position="0"), AT)
    counter.reported(DEVICE, _functions(position="unknown"), AT)
    clock.now += 5
    counter.queried(DEVICE, 0)
    clock.now += 1
    counter.reported(DEVICE, _functions(position="100"), AT)
    counter.reported(DEVICE, _functions(position="100"), AT, telegram=False)
    clock.now += 34
    counter.reported(DEVICE, _functions(position="100"), AT)
    assert _result(counter) == (1, 40)
    # Without a report of its end the run lasted at least until the answer.
    clock.now += 60
    counter.reported(DEVICE, _functions(position="unknown"), AT)
    clock.now += 6
    counter.queried(DEVICE, 0)
    counter.reported(DEVICE, _functions(position="0"), AT)
    clock.now += 2000
    assert _result(counter) == (2, 46)
    counter.reported(DEVICE, _functions(position="unknown"), AT)
    assert _result(counter) == (3, 46)


def test_a_late_answer_adds_no_standstill(counter: UsageCounter, clock: Clock) -> None:
    counter.reported(DEVICE, _functions(position="0"), AT)
    counter.reported(DEVICE, _functions(position="unknown"), AT)
    clock.now += 40
    for _ in range(2):
        counter.queried(DEVICE, 0)
        counter.reported(DEVICE, _functions(position="100"), AT)
        # The page does not go on counting after the answer.
        assert _result(counter) == (1, 40)
        clock.now += 1000
    clock.now += 34000
    counter.queried(DEVICE, 0)
    counter.reported(DEVICE, _functions(position="100"), AT)
    assert _result(counter) == (1, 40)
    # The run is over, so a move without a connection is a new one.
    clock.now += 60
    counter.interrupted()
    counter.reported(DEVICE, _functions(position="0"), AT, listed=True)
    assert _result(counter) == (2, 40)


def test_a_run_that_was_answered_is_not_cut_off(
    counter: UsageCounter, clock: Clock
) -> None:
    counter.reported(DEVICE, _functions(position="0"), AT)
    counter.reported(DEVICE, _functions(position="unknown"), AT)
    clock.now += 40
    counter.queried(DEVICE, 0)
    counter.reported(DEVICE, _functions(position="100"), AT)
    clock.now += 300
    counter.interrupted()
    clock.now += 60
    counter.reported(DEVICE, _functions(position="0"), AT, listed=True)
    assert _result(counter) == (2, 40)


def test_a_run_cut_off_right_after_an_answer_counts_once(
    counter: UsageCounter, clock: Clock
) -> None:
    counter.reported(DEVICE, _functions(position="0"), AT)
    counter.reported(DEVICE, _functions(position="unknown"), AT)
    clock.now += 10
    counter.queried(DEVICE, 0)
    counter.reported(DEVICE, _functions(position="50"), AT)
    clock.now += 2
    counter.interrupted()
    clock.now += 30
    # Neither text nor the slats alone are the end of the run.
    counter.reported(DEVICE, _functions(position="noChange"), AT)
    counter.reported(DEVICE, _functions(angle="20"), AT)
    clock.now += 10
    counter.reported(DEVICE, _functions(position="100"), AT)
    assert _result(counter) == (1, 10)


def test_a_lost_end_and_a_restart_later_count_once(
    counter: UsageCounter, clock: Clock
) -> None:
    counter.reported(DEVICE, _functions(position="0"), AT)
    counter.reported(DEVICE, _functions(position="unknown"), AT)
    clock.now += 20000
    counter.interrupted()
    clock.now += 60
    counter.reported(DEVICE, _functions(position="100"), AT, listed=True)
    assert _result(counter) == (1, 0)


def test_a_later_answer_on_the_way_counts(counter: UsageCounter, clock: Clock) -> None:
    counter.reported(DEVICE, _functions(position="0"), AT)
    counter.reported(DEVICE, _functions(position="unknown"), AT)
    for position, after in (("20", 5), ("80", 15), ("80", 60)):
        clock.now += after
        counter.queried(DEVICE, 0)
        counter.reported(DEVICE, _functions(position=position), AT)
    assert _result(counter) == (1, 20)


def test_slats_after_a_late_end_are_no_new_run(
    counter: UsageCounter, clock: Clock
) -> None:
    counter.reported(DEVICE, _functions(position="0", angle="0"), AT)
    counter.reported(DEVICE, _functions(position="unknown"), AT)
    clock.now += 2000
    counter.reported(DEVICE, _functions(position="100", angle="0"), AT)
    clock.now += 2
    counter.reported(DEVICE, _functions(position="100", angle="50"), AT)
    assert _result(counter) == (1, 0)


def test_a_travel_time_that_is_too_short_loses_no_run(
    counter: UsageCounter, clock: Clock
) -> None:
    for position in ("0", "unknown", "100"):
        counter.reported(
            DEVICE, _functions(position=position), AT, travel_time=lambda _: 5.0
        )
        clock.now += 60
    assert _result(counter) == (1, 60)


def test_an_old_state_passed_on_is_no_new_run(
    counter: UsageCounter, clock: Clock
) -> None:
    counter.reported(DEVICE, _functions(position="0"), AT)
    counter.reported(DEVICE, _functions(position="unknown"), AT)
    clock.now += 30
    counter.reported(DEVICE, _functions(position="100"), AT)
    clock.now += 0.2
    counter.reported(DEVICE, _functions(position="unknown"), AT, telegram=False)
    clock.now += 100
    assert _result(counter) == (1, 30)
    # A telegram starts the next run at once.
    counter.reported(DEVICE, _functions(position="unknown"), AT)
    assert _result(counter) == (2, 30)


def test_a_run_goes_on_after_a_short_interruption(
    counter: UsageCounter, clock: Clock
) -> None:
    counter.reported(DEVICE, _functions(position="0"), AT)
    counter.reported(DEVICE, _functions(position="unknown"), AT)
    clock.now += 5
    counter.interrupted()
    clock.now += 5
    counter.reported(DEVICE, _functions(position="unknown"), AT, listed=True)
    counter.reported(DEVICE, _functions(position="unknown"), AT)
    clock.now += 20
    counter.reported(DEVICE, _functions(position="100"), AT)
    assert _result(counter) == (1, 25)


def test_the_travel_time_limits_a_run(counter: UsageCounter, clock: Clock) -> None:
    def report(position: str) -> None:
        counter.reported(
            DEVICE, _functions(position=position), AT, travel_time=lambda _: 40.0
        )

    report("0")
    report("unknown")
    clock.now += 600
    # The end of the first run was missed; this is another one.
    report("unknown")
    clock.now += 40
    report("0")
    assert _result(counter) == (2, 40)


@pytest.mark.parametrize("position", ["noChange", "invalid"])
def test_other_text_is_no_run(
    counter: UsageCounter, clock: Clock, position: str
) -> None:
    counter.reported(DEVICE, _functions(position="0"), AT)
    counter.reported(DEVICE, _functions(position=position), AT)
    clock.now += 60
    assert _result(counter) == (0, 0)


def test_a_long_run_counts_completely(counter: UsageCounter, clock: Clock) -> None:
    counter.reported(DEVICE, _functions(position="0"), AT)
    counter.reported(DEVICE, _functions(position="unknown"), AT)
    clock.now += 655
    counter.reported(DEVICE, _functions(position="100"), AT)
    assert _result(counter) == (1, 655)


# -- the file ---------------------------------------------------------------------


async def test_the_counts_go_on_after_a_restart(
    hass: HomeAssistant, counter: UsageCounter, clock: Clock
) -> None:
    await counter.async_restore(usage_store(hass, "entry"))
    counter.reported(DEVICE, _functions(switch="off"), AT)
    counter.reported(DEVICE, _functions(switch="on"), AT)
    counter.reported(DEVICE, _functions(1, position="40"), AT)
    clock.now += 12.5
    await counter.async_close()

    # The monotonic clock starts anew with the computer.
    again = UsageCounter(later := Clock())
    later.now = 3.0
    await again.async_restore(usage_store(hass, "entry"))
    assert _result(again) == (1, 12)
    assert again.as_list(DEVICE)[0]["since"] == AT.isoformat()
    again.reported(DEVICE, _functions(switch="on"), AT, listed=True)
    again.reported(DEVICE, _functions(1, position="0"), AT, listed=True)
    later.now += 10
    assert _result(again) == (1, 22)
    assert _result(again, 1) == (1, 0)


async def test_what_stays_on_is_saved_again(
    hass: HomeAssistant, counter: UsageCounter, clock: Clock
) -> None:
    store = usage_store(hass, "entry")
    await counter.async_restore(store)
    with patch.object(store, "async_delay_save") as save:
        counter.save_later()
        assert not save.called
        counter.reported(DEVICE, _functions(switch="on"), AT)
        counter.reported(DEVICE, _functions(switch="on"), AT)
        assert save.call_count == 1
        clock.now += 60
        assert save.call_args[0][0]()[DEVICE]["0"]["seconds"] == 60
        counter.save_later()
        assert save.call_count == 2
        clock.now += 60
        # Saving does not count anything twice.
        assert save.call_args[0][0]()[DEVICE]["0"]["seconds"] == 120


async def test_a_run_cut_off_by_a_restart_counts_once(
    hass: HomeAssistant, counter: UsageCounter, clock: Clock
) -> None:
    store = usage_store(hass, "entry")
    await counter.async_restore(store)
    counter.reported(DEVICE, _functions(position="0"), AT)
    counter.reported(DEVICE, _functions(position="unknown"), AT)
    clock.now += 7
    # Home Assistant stops without unloading.
    with patch.object(store, "async_delay_save") as save:
        counter.forget("nobody")
        assert not save.called
    await store.async_save(counter._for_storage())
    again = UsageCounter(clock)
    await again.async_restore(usage_store(hass, "entry"))
    again.reported(DEVICE, _functions(position="100"), AT, listed=True)
    assert _result(again) == (1, 7)


async def test_removing_the_last_device_is_saved(
    hass: HomeAssistant, counter: UsageCounter
) -> None:
    store = usage_store(hass, "entry")
    await store.async_save(
        {DEVICE: {"0": {"since": AT.isoformat(), "switched": 3, "seconds": 5}}}
    )
    await counter.async_restore(store)
    counter.forget(DEVICE)
    await counter.async_close()
    assert await usage_store(hass, "entry").async_load() == {}


async def test_unusable_parts_of_the_file_are_left_out(
    hass: HomeAssistant, counter: UsageCounter
) -> None:
    good = {"since": AT.isoformat(), "switched": 3, "seconds": 5}
    saved: Any = {
        DEVICE: {
            "0": good | {"on": "yes", "position": True},
            "x": good,
            "1": good | {"since": "yesterday"},
            "2": good | {"switched": -1},
            "3": good | {"switched": True},
            "4": good | {"seconds": float("nan")},
            "5": None,
        },
        "0581AA02": [],
    }
    store = usage_store(hass, "entry")
    with patch.object(store, "async_load", return_value=saved):
        await counter.async_restore(store)
    [(channel, usage)] = counter.of(DEVICE).items()
    assert (channel, usage.switched, usage.seconds) == (0, 3, 5.0)
    assert usage.on is None
    assert usage.position is None
    assert counter.as_list("0581AA02") == []


async def test_a_file_that_cannot_be_read_is_not_overwritten(
    hass: HomeAssistant, counter: UsageCounter, caplog: pytest.LogCaptureFixture
) -> None:
    store = usage_store(hass, "entry")
    with (
        patch.object(store, "async_load", side_effect=NotImplementedError),
        patch.object(store, "async_save") as save,
    ):
        await counter.async_restore(store)
        counter.reported(DEVICE, _functions(switch="on"), AT)
        await counter.async_close()
    assert not save.called
    assert "could not be read: NotImplementedError" in caplog.text


async def test_failures_do_not_stop_unload_and_removal(
    hass: HomeAssistant, counter: UsageCounter, caplog: pytest.LogCaptureFixture
) -> None:
    store = usage_store(hass, "entry")
    await counter.async_restore(store)
    with (
        patch.object(store, "async_delay_save"),
        patch.object(store, "async_save", AsyncMock(side_effect=OSError)),
    ):
        counter.reported(DEVICE, _functions(switch="on"), AT)
        await counter.async_close()
    assert "could not be saved: OSError" in caplog.text
    with patch(
        "custom_components.opus_greennet.usage.Store.async_load",
        side_effect=NotImplementedError,
    ):
        await async_forget_saved_usage(hass, "entry", DEVICE)
    assert "could not be deleted: NotImplementedError" in caplog.text


# -- with a real Home Assistant core and a fake gateway -------------------------


async def test_the_page_shows_the_usage(
    hass: HomeAssistant,
    gateway: FakeGateway,
    page: Any,  # noqa: F811
) -> None:
    def state(value: str) -> list[dict[str, Any]]:
        return [{"key": "switch", "value": value, "channel": "0"}]

    gateway.devices = [
        device_object(DEVICE, "D2-01-01", friendly_id="Lamp", states=state("off")),
        device_object("0581AA02", "D2-01-01", friendly_id="Other", states=state("off")),
        device_object("0581AA03", "D5-00-01", friendly_id="Window"),
    ]
    entry = await setup_bridge(hass, gateway)
    await gateway.wait_for_stream()
    usage = entry.runtime_data.coordinator.usage
    for value in ("on", "off", "on"):
        await gateway.push(telegram(DEVICE, state(value)))
    await wait_until(lambda: usage.of(DEVICE)[0].switched == 2)
    # A command alone proves nothing.
    await gateway.push(telegram("0581AA02", state("on"), direction="to"))
    await gateway.push(telegram("0581AA03", [{"key": "contact", "value": "open"}]))

    async with page() as call:
        answer = await call(type=COMMAND)
    [result] = answer["result"]["gateways"]
    shown = {device["name"]: device["usage"] for device in result["devices"]}
    assert [(o["channel"], o["switched"], o["cover"]) for o in shown["Lamp"]] == [
        (0, 2, False)
    ]
    assert [o["switched"] for o in shown["Other"]] == [0]
    assert shown["Window"] == []

    # A deletion at the gateway stops the clock and keeps the counts.
    await gateway.push(
        {
            "header": {"content": "device"},
            "device": {"deviceId": DEVICE, "deleted": True},
        }
    )
    await wait_until(lambda: usage.of(DEVICE)[0].running_since is None)
    assert usage.of(DEVICE)[0].switched == 2

    # Home Assistant does not unload entries when it stops.
    with patch.object(usage, "save_later") as save:
        hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
        await hass.async_block_till_done()
    assert save.called

    # A reload keeps them, a removed device loses them, a removed gateway all.
    assert await hass.config_entries.async_reload(entry.entry_id)
    usage = entry.runtime_data.coordinator.usage
    assert usage.of(DEVICE)[0].switched == 2
    entry.runtime_data.coordinator.async_forget_device(DEVICE)
    assert usage.of(DEVICE) == {}
    await hass.config_entries.async_unload(entry.entry_id)
    store = usage_store(hass, entry.entry_id)
    assert set(await store.async_load() or {}) == {"0581AA02"}
    found = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, f"{EURID}_0581AA02"), entry.entry_id
    )
    assert await async_remove_config_entry_device(hass, entry, found)
    assert await usage_store(hass, entry.entry_id).async_load() == {}
    await hass.config_entries.async_remove(entry.entry_id)
    assert await usage_store(hass, entry.entry_id).async_load() is None


async def test_a_lost_connection_stops_the_clock(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    states = [{"key": "switch", "value": "on", "channel": "0"}]
    gateway.devices = [device_object(DEVICE, "D2-01-01", states=states)]
    entry = await setup_bridge(hass, gateway)
    await gateway.wait_for_stream()
    coordinator = entry.runtime_data.coordinator
    assert coordinator.usage.of(DEVICE)[0].running_since is not None
    with patch.object(
        coordinator.usage, "interrupted", wraps=coordinator.usage.interrupted
    ) as interrupted:
        await gateway.close_streams()
        await wait_until(lambda: interrupted.called)
    # The device list of the next connection says that it is still on.
    await wait_until(
        lambda: coordinator.usage.of(DEVICE)[0].running_since is not None, timeout=20
    )


async def test_a_type_only_the_profile_tells_counts_from_the_start(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    states = [{"key": "switch", "value": "on", "channel": "0"}]
    gateway.devices = [device_object(DEVICE, "D2-01-14", states=states)]
    group = {"functions": [{"key": "switch", "values": [{"value": "on"}]}]}
    gateway.profiles[DEVICE] = {
        "functionGroups": [{"direction": way, **group} for way in ("to", "from")]
    }
    entry = await setup_bridge(hass, gateway)
    coordinator = entry.runtime_data.coordinator
    assert coordinator.devices[DEVICE].entity_type == "switch"
    assert coordinator.usage.of(DEVICE)[0].running_since is not None


async def test_what_waits_for_the_profiles(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    def switch(value: str) -> dict[str, Any]:
        functions = [{"key": "switch", "value": value, "channel": "0"}]
        return telegram(DEVICE, functions)

    gateway.devices = [device_object(DEVICE, "D2-01-14")]
    entry = await setup_bridge(hass, gateway)
    coordinator = entry.runtime_data.coordinator
    coordinator._uncounted = []
    # Without a profile nobody knows its type.
    await gateway.push(switch("on"))
    await wait_until(lambda: len(coordinator._uncounted) == 1)
    assert coordinator.usage.of(DEVICE) == {}
    # What follows waits as well, so an old state never comes last.
    device = coordinator.devices[DEVICE]
    device.profile = DeviceProfile(to_keys=frozenset({"switch"}))
    await gateway.push(switch("off"))
    await wait_until(lambda: len(coordinator._uncounted) == 2)
    # A lost connection and a deletion drop it.
    waiting = list(coordinator._uncounted)
    coordinator._stream_lost()
    assert coordinator._uncounted == []
    coordinator._uncounted = [*waiting, ("other", [], True, False)]
    coordinator._mark_device_deleted({"deviceId": DEVICE})
    assert [item[0] for item in coordinator._uncounted] == ["other"]


async def test_the_page_learns_a_red_or_green_led(
    hass: HomeAssistant,
    gateway: FakeGateway,
    page: Any,  # noqa: F811
) -> None:
    def setting(color: str) -> dict[str, Any]:
        return {"parameters": [{"key": "ledColor", "value": color}]}

    gateway.devices = [
        device_object(
            "0581AA01", "D2-01-01", friendly_id="Red", configuration=setting("red")
        ),
        device_object(
            "0581AA02", "D2-01-01", friendly_id="Green", configuration=setting("green")
        ),
        # Both colours, none, or no setting at all: the device keeps the usual look.
        device_object(
            "0581AA03", "D2-01-01", friendly_id="Both", configuration=setting("all")
        ),
        device_object(
            "0581AA04", "D2-01-01", friendly_id="Off", configuration=setting("off")
        ),
        device_object("0581AA05", "D2-01-01", friendly_id="Silent"),
        device_object("0581AA06", "F6-02-01", friendly_id="Button"),
    ]
    await setup_bridge(hass, gateway)

    async with page() as call:
        answer = await call(type=COMMAND)
    [result] = answer["result"]["gateways"]
    assert {device["name"]: device["led_color"] for device in result["devices"]} == {
        "Red": "red",
        "Green": "green",
        "Both": None,
        "Off": None,
        "Silent": None,
        "Button": None,
    }


async def test_the_page_learns_what_a_device_is_and_whether_it_heats(
    hass: HomeAssistant,
    gateway: FakeGateway,
    page: Any,  # noqa: F811
) -> None:
    gateway.devices = [
        device_object("0581AA01", "F6-05-02", friendly_id="Smoke"),
        device_object("0581AA02", "D2-01-01", friendly_id="Switch"),
        device_object(
            "0581AA03",
            "A5-20-06",
            friendly_id="Radiator",
            states=[{"key": "valve", "value": "40"}],
        ),
    ]
    await setup_bridge(hass, gateway)

    async with page() as call:
        answer = await call(type=COMMAND)
    [result] = answer["result"]["gateways"]
    shown = {device["name"]: device for device in result["devices"]}
    assert {name: device["symbol"] for name, device in shown.items()} == {
        "Smoke": "smoke",
        "Switch": "switch",
        "Radiator": "valve",
    }
    assert shown["Smoke"]["heating"] is shown["Switch"]["heating"] is None
    assert shown["Radiator"]["heating"]["warm"] is True


async def test_the_page_learns_which_switch_is_an_alarm_system(
    hass: HomeAssistant,
    gateway: FakeGateway,
    page: Any,  # noqa: F811
) -> None:
    gateway.devices = [
        device_object("0581AA01", "D2-01-01", friendly_id="Siren"),
        device_object("0581AA02", "D2-01-01", friendly_id="Switch"),
    ]
    entry = await setup_bridge(hass, gateway)
    async_store_alarms(hass, entry, ["0581AA01_0"])

    async with page() as call:
        answer = await call(type=COMMAND)
    [result] = answer["result"]["gateways"]
    shown = {device["name"]: device for device in result["devices"]}
    assert shown["Siren"]["symbol"] == "siren"
    [entity] = shown["Siren"]["alarm_entities"]
    assert hass.states.get(entity) is not None
    assert entity.startswith("switch.")
    assert shown["Switch"]["symbol"] == "switch"
    assert shown["Switch"]["alarm_entities"] == []
