"""Find an actuator: switch it over briefly and restore its previous state.

The actuators are simulated behind the real HTTP interface of the fake gateway:
each one holds its physical output, which is what the tests compare at the end.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import re
from collections.abc import AsyncIterator, Callable, Iterator
from pathlib import Path
from types import MappingProxyType
from typing import Any
from unittest.mock import patch

import pytest
from homeassistant.auth.models import User
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigEntryDisabler,
    ConfigEntryState,
)
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir

from custom_components.opus_greennet import find_actuator
from custom_components.opus_greennet.alarm_outputs import (
    CONF_ALARM_OUTPUTS,
    async_store_alarms,
)
from custom_components.opus_greennet.api import OpusConnectionError
from custom_components.opus_greennet.const import (
    CONF_ALLOW_SETTING_WRITES,
    CONF_FIND_EXCLUDED,
    DOMAIN,
)
from custom_components.opus_greennet.find_actuator import (
    ActuatorFinder,
    FindResult,
    Output,
    name_placeholders,
    supports_finding,
)
from custom_components.opus_greennet.repairs import async_create_fix_flow
from custom_components.opus_greennet.system_check import COMMAND as CHECK
from custom_components.opus_greennet.system_check import PANEL_FILE as CHECK_FILE
from custom_components.opus_greennet.system_check.finding import COMMAND_FIND
from tests.fake_gateway import EURID, FakeGateway, device_object, telegram
from tests.ha_helpers import setup_bridge, wait_until
from tests.test_system_check import admin, page  # noqa: F401

SWITCH = "019D0001"
DIMMER = "019D0002"
DOUBLE = "019D0003"
PILOT = "019D0004"
BLIND = "019D0005"
LIGHT_GW = "019D0006"


class Actuators:
    """The physical outputs behind the fake gateway."""

    def __init__(self, gateway: FakeGateway) -> None:
        self.gateway = gateway
        self.level: dict[tuple[str, int], bool | int] = {
            (SWITCH, 0): True,
            (DIMMER, 0): 37,
            (DOUBLE, 0): True,
            (DOUBLE, 1): False,
        }
        self.sent: list[tuple[str, int, str]] = []
        self.extra: list[dict[str, Any]] = []
        self.answers_queries = True
        self.reports_commands = True
        # Commands (counted from 0) the radio loses before the actuator.
        self.lost: set[int] = set()
        self.on_command: Callable[[int], Any] | None = None
        # Brightness a fading dimmer has at each of the next queries.
        self.fading: list[int] = []
        self._commands = 0
        gateway.on_request = self._on_request

    async def _report(self, device_id: str, channel: int) -> None:
        level = self.level[device_id, channel]
        function = (
            {"key": "switch", "value": "on" if level else "off"}
            if isinstance(level, bool)
            else {"key": "dimValue", "value": level}
        )
        functions = [{"key": "channel", "value": str(channel)}, function, *self.extra]
        await self.gateway.push(telegram(device_id, functions))

    async def _on_request(self, method: str, path: str, body: Any) -> None:
        if method != "PUT" or not path.endswith("/state"):
            return
        device_id = path.split("/")[2]
        values = {f["key"]: f["value"] for f in body["state"]["functions"]}
        channel = int(values.get("channel", 0))
        if "query" in values:
            self.sent.append((device_id, channel, "query"))
            if self.fading:
                self.level[device_id, channel] = self.fading.pop(0)
            if self.answers_queries:
                await self._report(device_id, channel)
            return
        value = values.get("switch", values.get("dimValue"))
        self.sent.append((device_id, channel, value))
        number, self._commands = self._commands, self._commands + 1
        if self.on_command is not None:
            await self.on_command(number)
        if number in self.lost:
            return
        self.level[device_id, channel] = (
            value == "on" if "switch" in values else int(value)
        )
        if self.reports_commands:
            await self._report(device_id, channel)

    @property
    def commands(self) -> list[str]:
        return [value for _, _, value in self.sent if value != "query"]


@pytest.fixture(autouse=True)
def fast() -> Iterator[None]:
    """Shorten every wait of a run."""
    with patch.multiple(
        find_actuator,
        BLINK_SECONDS=0.05,
        FADE_SECONDS=0.0,
        OUTAGE_SECONDS=0.0,
        OUTAGE_RETRY_SECONDS=0.02,
        PAUSE_SECONDS=0.0,
        REPORT_SECONDS=0.15,
        RESTORE_DELAYS=(0.0, 0.02, 0.02),
    ):
        yield


@pytest.fixture
def actuators(gateway: FakeGateway) -> Actuators:
    gateway.devices = [
        device_object(
            SWITCH,
            "D2-01-01",
            friendly_id="Socket",
            states=[
                {"key": "switch", "value": "on"},
                {"key": "localControl", "value": "on"},
            ],
        ),
        device_object(
            DIMMER,
            "D2-01-03",
            friendly_id="Dimmer",
            states=[{"key": "dimValue", "value": 37}],
        ),
        device_object(
            DOUBLE,
            "D2-01-11",
            friendly_id="Double",
            states=[
                {"key": "switch", "channel": 0, "value": "on"},
                {"key": "switch", "channel": 1, "value": "off"},
            ],
        ),
        device_object(PILOT, "D2-01-0C"),
        device_object(BLIND, "D2-05-02"),
        device_object(LIGHT_GW, "A5-38-08"),
    ]
    return Actuators(gateway)


@pytest.fixture
async def entry(
    hass: HomeAssistant, gateway: FakeGateway, actuators: Actuators
) -> AsyncIterator[ConfigEntry]:
    entry = await setup_bridge(hass, gateway)
    actuators.sent.clear()
    yield entry


def _finder(entry: ConfigEntry) -> ActuatorFinder:
    return entry.runtime_data.finder


def _issues(hass: HomeAssistant) -> dict[str, ir.IssueEntry]:
    return {
        issue_id: issue
        for (domain, issue_id), issue in ir.async_get(hass).issues.items()
        if domain == DOMAIN and issue_id.startswith("actuator_not_restored")
    }


# ── a complete run ─────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("device_id", "channel", "before", "commands"),
    [
        (SWITCH, 0, True, ["off", "on"]),
        (SWITCH, 0, False, ["on", "off"]),
        (DIMMER, 0, 37, ["0", "37"]),
        (DIMMER, 0, 0, ["100", "0"]),
        (DOUBLE, 1, False, ["on", "off"]),
    ],
)
async def test_the_output_is_switched_over_and_restored(
    entry: ConfigEntry,
    actuators: Actuators,
    device_id: str,
    channel: int,
    before: bool | int,
    commands: list[str],
) -> None:
    """The state asked for first is restored, even if the known one was stale."""
    actuators.level[device_id, channel] = before
    others = dict(actuators.level)

    result = await _finder(entry).async_find(Output(device_id, channel))

    assert result is FindResult.FOUND
    # A dimmer is asked twice, whether it is fading.
    queries = ["query"] * (2 if device_id == DIMMER else 1)
    assert [value for *_, value in actuators.sent] == [*queries, *commands]
    assert {sent[:2] for sent in actuators.sent} == {(device_id, channel)}
    assert actuators.level == others


async def test_a_fading_dimmer_is_left_alone(
    entry: ConfigEntry, actuators: Actuators
) -> None:
    """Its brightness on the way is not the one to go back to."""
    actuators.fading = [60, 45]
    result = await _finder(entry).async_find(Output(DIMMER, 0))
    assert result is FindResult.STATE_CHANGED
    assert actuators.commands == []


async def test_the_entity_shows_the_restored_state(
    hass: HomeAssistant, entry: ConfigEntry, actuators: Actuators
) -> None:
    entity_id = er.async_get(hass).async_get_entity_id(
        "switch", DOMAIN, f"{EURID}_{SWITCH}"
    )
    seen: list[str] = []
    hass.bus.async_listen(
        "state_changed",
        lambda event: (
            seen.append(event.data["new_state"].state)
            if event.data["entity_id"] == entity_id
            else None
        ),
    )
    await _finder(entry).async_find(Output(SWITCH, 0))
    await hass.async_block_till_done()
    assert seen == ["off", "on"]


async def test_a_dimmer_that_stops_at_its_upper_limit_counts_as_switched(
    entry: ConfigEntry, gateway: FakeGateway, actuators: Actuators
) -> None:
    actuators.level[DIMMER, 0] = 0
    real = actuators._report

    async def limited(device_id: str, channel: int) -> None:
        if actuators.level[device_id, channel] == 100:
            actuators.level[device_id, channel] = 80
        await real(device_id, channel)

    actuators._report = limited
    assert await _finder(entry).async_find(Output(DIMMER, 0)) is FindResult.FOUND
    assert actuators.level[DIMMER, 0] == 0


# ── nothing is switched ────────────────────────────────────────────────────


async def test_an_unknown_state_prevents_switching(
    entry: ConfigEntry, actuators: Actuators
) -> None:
    """The state from the device list is not enough without a fresh report."""
    actuators.answers_queries = False
    result = await _finder(entry).async_find(Output(SWITCH, 0))
    assert result is FindResult.STATE_UNKNOWN
    assert actuators.commands == []


async def test_a_rejected_query_prevents_switching(
    entry: ConfigEntry, gateway: FakeGateway, actuators: Actuators
) -> None:
    path = f"/devices/{SWITCH}/state"
    gateway.status[path] = 500
    assert await _finder(entry).async_find(Output(SWITCH, 0)) is (
        FindResult.STATE_UNKNOWN
    )
    gateway.status[path] = 400
    gateway.error_codes[path] = 3804
    assert await _finder(entry).async_find(Output(SWITCH, 0)) is FindResult.LOCKED
    assert actuators.commands == []


async def test_a_busy_radio_prevents_switching(
    entry: ConfigEntry, actuators: Actuators
) -> None:
    queue = entry.runtime_data.coordinator._radio._queue
    await queue.acquire()
    try:
        with patch.object(find_actuator, "REQUEST_SECONDS", 0.05):
            result = await _finder(entry).async_find(Output(SWITCH, 0))
    finally:
        queue.release()
    assert result is FindResult.NOT_SENT
    assert actuators.sent == []


def _before_switching(entry: ConfigEntry, action: Callable[[], Any]) -> Any:
    """Run an action after the query and before the command is sent."""
    coordinator = entry.runtime_data.coordinator
    send = coordinator._commands.async_send_command

    async def hooked(device_id: str, functions: Any, **kwargs: Any) -> Any:
        if functions[-1]["key"] != "query":
            await action()
        return await send(device_id, functions, **kwargs)

    return patch.object(coordinator._commands, "async_send_command", hooked)


async def test_a_state_changed_meanwhile_prevents_switching(
    entry: ConfigEntry, gateway: FakeGateway, actuators: Actuators
) -> None:
    """Somebody presses the button while the command waits for the radio."""

    async def pressed() -> None:
        actuators.level[SWITCH, 0] = False
        await actuators._report(SWITCH, 0)

    with _before_switching(entry, pressed):
        result = await _finder(entry).async_find(Output(SWITCH, 0))
    assert result is FindResult.STATE_CHANGED
    assert actuators.commands == []
    assert actuators.level[SWITCH, 0] is False


async def test_an_exclusion_made_meanwhile_prevents_switching(
    hass: HomeAssistant, entry: ConfigEntry, actuators: Actuators
) -> None:
    async def exclude() -> None:
        hass.config_entries.async_update_entry(
            entry, options={CONF_FIND_EXCLUDED: [f"{SWITCH}_0"]}
        )

    with _before_switching(entry, exclude):
        result = await _finder(entry).async_find(Output(SWITCH, 0))
    assert result is FindResult.EXCLUDED
    assert actuators.commands == []


async def test_a_radio_that_gets_busy_after_the_query_prevents_switching(
    entry: ConfigEntry, actuators: Actuators
) -> None:
    queue = entry.runtime_data.coordinator._radio._queue
    with (
        _before_switching(entry, queue.acquire),
        patch.object(find_actuator, "REQUEST_SECONDS", 0.1),
    ):
        result = await _finder(entry).async_find(Output(SWITCH, 0))
    queue.release()
    assert result is FindResult.NOT_SENT
    assert actuators.commands == []


async def test_a_gateway_lost_after_the_query_prevents_switching(
    entry: ConfigEntry, actuators: Actuators
) -> None:
    coordinator = entry.runtime_data.coordinator

    async def outage() -> None:
        coordinator._connection._set_available(False)

    with _before_switching(entry, outage):
        result = await _finder(entry).async_find(Output(SWITCH, 0))
    assert result is FindResult.UNAVAILABLE
    assert await _finder(entry).async_find(Output(SWITCH, 0)) is (
        FindResult.UNAVAILABLE
    )
    assert actuators.commands == []


async def test_a_gateway_lost_during_the_query_prevents_switching(
    entry: ConfigEntry, gateway: FakeGateway, actuators: Actuators
) -> None:
    coordinator = entry.runtime_data.coordinator
    gateway.status[f"/devices/{SWITCH}/state"] = 500

    async def outage(*_: Any) -> None:
        coordinator._connection._set_available(False)

    gateway.on_request = outage
    assert await _finder(entry).async_find(Output(SWITCH, 0)) is (
        FindResult.UNAVAILABLE
    )


async def test_a_refused_command_needs_no_restoring(
    entry: ConfigEntry, gateway: FakeGateway, actuators: Actuators, hass: HomeAssistant
) -> None:
    async def refuse(_number: int) -> None:
        gateway.status[f"/devices/{SWITCH}/state"] = 400

    actuators.on_command = refuse
    actuators.lost = {0}
    result = await _finder(entry).async_find(Output(SWITCH, 0))
    assert result is FindResult.REFUSED
    assert actuators.commands == ["off"]
    assert not _issues(hass)


async def test_rejected_credentials_need_no_restoring(
    entry: ConfigEntry, gateway: FakeGateway, actuators: Actuators, hass: HomeAssistant
) -> None:
    async def refuse(_number: int) -> None:
        gateway.accept_auth = False

    actuators.on_command = refuse
    actuators.lost = {0}
    result = await _finder(entry).async_find(Output(SWITCH, 0))
    gateway.accept_auth = True
    assert result is FindResult.REFUSED
    assert not _issues(hass)


async def test_a_locked_actuator_is_not_switched(
    entry: ConfigEntry, actuators: Actuators
) -> None:
    """The lock may be known already or come with the answer to the query."""
    finder = _finder(entry)
    actuators.extra = [{"key": "localControl", "value": "off"}]
    assert await finder.async_find(Output(SWITCH, 0)) is FindResult.LOCKED
    assert [value for *_, value in actuators.sent] == ["query"]
    assert await finder.async_find(Output(SWITCH, 0)) is FindResult.LOCKED
    assert len(actuators.sent) == 1
    assert f"{SWITCH}_0" not in finder.available_outputs()


async def test_a_lock_reported_on_the_other_channel_counts(
    entry: ConfigEntry, gateway: FakeGateway, actuators: Actuators
) -> None:
    await gateway.push(
        telegram(
            DOUBLE,
            [
                {"key": "channel", "value": "1"},
                {"key": "localControl", "value": "off"},
            ],
        )
    )
    for channel in (0, 1):
        result = await _finder(entry).async_find(Output(DOUBLE, channel))
        assert result is FindResult.LOCKED
    assert actuators.sent == []


async def test_a_read_only_device_is_locked(
    hass: HomeAssistant, gateway: FakeGateway, actuators: Actuators
) -> None:
    gateway.devices[0]["readOnly"] = True
    entry = await setup_bridge(hass, gateway)
    assert await _finder(entry).async_find(Output(SWITCH, 0)) is FindResult.LOCKED
    assert actuators.commands == []


async def test_only_switches_sockets_and_dimmers_are_offered(
    entry: ConfigEntry, actuators: Actuators
) -> None:
    finder = _finder(entry)
    assert set(finder.available_outputs()) == {
        f"{SWITCH}_0",
        f"{DIMMER}_0",
        f"{DOUBLE}_0",
        f"{DOUBLE}_1",
    }
    for output in (
        Output(PILOT, 0),
        Output(BLIND, 0),
        Output(LIGHT_GW, 0),
        Output(SWITCH, 1),
        Output("019DFFFF", 0),
    ):
        assert await finder.async_find(output) is FindResult.UNSUPPORTED
    assert actuators.sent == []


@pytest.mark.parametrize("eep", ["D1-4B-05", "F6-02-01", "D2-06-40"])
def test_other_devices_are_not_supported(make_device, eep: str) -> None:
    assert supports_finding(make_device(eep)) is False


async def test_a_device_deleted_on_the_gateway_is_not_offered(
    entry: ConfigEntry, gateway: FakeGateway
) -> None:
    await gateway.push(
        {
            "header": {"content": "device"},
            "device": {"deviceId": SWITCH, "deleted": True},
        }
    )
    await wait_until(lambda: f"{SWITCH}_0" not in _finder(entry).outputs())
    assert await _finder(entry).async_find(Output(SWITCH, 0)) is (
        FindResult.UNSUPPORTED
    )


async def test_a_device_removed_during_the_query(
    entry: ConfigEntry, actuators: Actuators
) -> None:
    finder = _finder(entry)
    entry.runtime_data.coordinator.devices.pop(SWITCH)
    assert await finder._async_read(Output(SWITCH, 0)) is FindResult.UNSUPPORTED
    assert finder._level(Output(SWITCH, 0)) is None


async def test_a_second_search_has_to_wait(
    entry: ConfigEntry, actuators: Actuators
) -> None:
    """One at a time, and a pause afterwards, also for another actuator."""
    finder = _finder(entry)
    with patch.object(find_actuator, "PAUSE_SECONDS", 0.2):
        first = asyncio.create_task(finder.async_find(Output(SWITCH, 0)))
        await asyncio.sleep(0)
        assert await finder.async_find(Output(DIMMER, 0)) is FindResult.BUSY
        assert await first is FindResult.FOUND
        assert await finder.async_find(Output(DIMMER, 0)) is FindResult.BUSY
    await asyncio.sleep(0.25)
    assert await finder.async_find(Output(DIMMER, 0)) is FindResult.FOUND


# ── restoring ──────────────────────────────────────────────────────────────


@pytest.mark.parametrize("status", [500, 502, 504])
async def test_an_unanswered_command_is_followed_by_restoring(
    entry: ConfigEntry, gateway: FakeGateway, actuators: Actuators, status: int
) -> None:
    """The actuator may have switched although the gateway reports an error."""
    path = f"/devices/{SWITCH}/state"

    async def fail_first(number: int) -> None:
        if number == 0:
            gateway.status[path] = status
        else:
            gateway.status.pop(path, None)

    actuators.on_command = fail_first
    actuators.reports_commands = False
    result = await _finder(entry).async_find(Output(SWITCH, 0))
    assert result is FindResult.UNCONFIRMED
    assert actuators.commands == ["off", "on"]
    assert actuators.level[SWITCH, 0] is True


async def test_a_command_cut_off_by_the_time_limit_is_followed_by_restoring(
    entry: ConfigEntry, gateway: FakeGateway, actuators: Actuators
) -> None:
    async def slow_first(number: int) -> None:
        if number == 0:
            actuators.level[SWITCH, 0] = False
            await asyncio.sleep(0.4)

    actuators.on_command = slow_first
    actuators.lost = {0}
    with patch.object(find_actuator, "REQUEST_SECONDS", 0.2):
        result = await _finder(entry).async_find(Output(SWITCH, 0))
    assert result is FindResult.UNCONFIRMED
    assert actuators.level[SWITCH, 0] is True


async def test_a_lost_restoring_command_is_repeated(
    entry: ConfigEntry, actuators: Actuators, hass: HomeAssistant
) -> None:
    actuators.lost = {1}
    assert await _finder(entry).async_find(Output(SWITCH, 0)) is FindResult.FOUND
    assert actuators.commands == ["off", "on", "on"]
    assert actuators.level[SWITCH, 0] is True
    assert not _issues(hass)


@pytest.mark.parametrize(
    ("device_id", "before", "key", "level"),
    [
        (SWITCH, True, "on", "1"),
        (SWITCH, False, "off", "0"),
        (DIMMER, 37, "dimmed", "37"),
        (DIMMER, 0, "off", "0"),
    ],
)
async def test_a_failed_restoring_is_reported_under_repairs(
    hass: HomeAssistant,
    entry: ConfigEntry,
    actuators: Actuators,
    device_id: str,
    before: bool | int,
    key: str,
    level: str,
) -> None:
    actuators.level[device_id, 0] = before
    actuators.lost = {1, 2, 3}

    result = await _finder(entry).async_find(Output(device_id, 0))

    assert result is FindResult.NOT_RESTORED
    assert len(actuators.commands) == 4
    ((issue_id, issue),) = _issues(hass).items()
    assert issue.translation_key == f"actuator_not_restored_{key}"
    assert issue.is_persistent
    assert issue.translation_placeholders is not None
    assert issue.translation_placeholders["level"] == level
    # Dismissing it is a plain confirmation that sends nothing.
    flow = await async_create_fix_flow(hass, issue_id, issue.data)
    assert type(flow).__name__ == "ConfirmRepairFlow"


async def test_no_new_search_while_the_notice_is_open(
    hass: HomeAssistant, entry: ConfigEntry, actuators: Actuators
) -> None:
    """The next search would take the switched state for the previous one."""
    finder = _finder(entry)
    actuators.lost = {1, 2, 3}
    assert await finder.async_find(Output(SWITCH, 0)) is FindResult.NOT_RESTORED
    sent = len(actuators.sent)
    assert await finder.async_find(Output(SWITCH, 0)) is FindResult.NOTICE_OPEN
    assert len(actuators.sent) == sent
    assert await finder.async_find(Output(DIMMER, 0)) is FindResult.FOUND

    (issue_id,) = _issues(hass)
    ir.async_delete_issue(hass, DOMAIN, issue_id)
    assert await finder.async_find(Output(SWITCH, 0)) is FindResult.FOUND


async def test_a_late_confirmation_ends_the_restoring(
    entry: ConfigEntry, gateway: FakeGateway, actuators: Actuators
) -> None:
    """A report between two attempts counts; nothing is sent again."""
    real = actuators._report

    async def late(number: int) -> None:
        if number == 1:
            actuators.level[SWITCH, 0] = True
            actuators.answers_queries = actuators.reports_commands = False
            asyncio.get_running_loop().call_later(
                0.5, lambda: asyncio.ensure_future(real(SWITCH, 0))
            )

    actuators.on_command = late
    with patch.object(find_actuator, "RESTORE_DELAYS", (0.0, 5.0)):
        result = await _finder(entry).async_find(Output(SWITCH, 0))
    assert result is FindResult.FOUND
    assert actuators.commands == ["off", "on"]


async def test_a_settings_read_does_not_delay_the_way_back(
    entry: ConfigEntry, gateway: FakeGateway, actuators: Actuators
) -> None:
    """A read waiting for the radio lets the restoring command pass."""
    coordinator = entry.runtime_data.coordinator
    order: list[str] = []
    reads: list[asyncio.Task[Any]] = []
    simulate = gateway.on_request

    async def record(method: str, path: str, body: Any) -> None:
        if path.endswith("/configuration"):
            order.append("read")
        elif method == "PUT" and body["state"]["functions"][-1]["key"] != "query":
            order.append(body["state"]["functions"][-1]["value"])
        await simulate(method, path, body)

    async def read(number: int) -> None:
        if number == 0:
            reads.append(
                asyncio.create_task(coordinator.async_get_device_configuration(DIMMER))
            )

    gateway.on_request = record
    actuators.on_command = read
    assert await _finder(entry).async_find(Output(SWITCH, 0)) is FindResult.FOUND
    await asyncio.wait_for(reads[0], 5)
    assert order == ["off", "on", "read"]


async def test_a_gateway_lost_while_switched_over_is_retried(
    hass: HomeAssistant, entry: ConfigEntry, actuators: Actuators
) -> None:
    coordinator = entry.runtime_data.coordinator

    async def outage(number: int) -> None:
        if number == 0:
            hass.loop.call_later(0.02, coordinator._connection._set_available, False)
            hass.loop.call_later(0.09, coordinator._connection._set_available, True)

    actuators.on_command = outage
    with patch.object(find_actuator, "RESTORE_DELAYS", (0.0, 0.1)):
        result = await _finder(entry).async_find(Output(SWITCH, 0))
    assert result is FindResult.FOUND
    assert actuators.level[SWITCH, 0] is True


async def test_the_way_back_follows_as_soon_as_the_gateway_returns(
    hass: HomeAssistant, entry: ConfigEntry, actuators: Actuators
) -> None:
    """The pause between two attempts ends with the outage."""
    coordinator = entry.runtime_data.coordinator

    async def outage(number: int) -> None:
        if number == 0:
            hass.loop.call_later(0.02, coordinator._connection._set_available, False)
            hass.loop.call_later(0.2, coordinator._connection._set_available, True)

    actuators.on_command = outage
    with patch.object(find_actuator, "RESTORE_DELAYS", (0.0, 60.0)):
        result = await asyncio.wait_for(
            _finder(entry).async_find(Output(SWITCH, 0)), 10
        )
    assert result is FindResult.FOUND
    assert actuators.level[SWITCH, 0] is True


async def test_a_settings_read_waits_until_the_state_is_confirmed(
    entry: ConfigEntry, gateway: FakeGateway, actuators: Actuators
) -> None:
    """A lost restoring command must not let a read of 45 seconds in."""
    coordinator = entry.runtime_data.coordinator
    order: list[str] = []
    reads: list[asyncio.Task[Any]] = []
    simulate = gateway.on_request

    async def record(method: str, path: str, body: Any) -> None:
        if path.endswith("/configuration"):
            order.append("read")
        elif method == "PUT":
            order.append(body["state"]["functions"][-1]["value"])
        await simulate(method, path, body)

    async def read(number: int) -> None:
        if number == 0:
            reads.append(
                asyncio.create_task(coordinator.async_get_device_configuration(DIMMER))
            )

    gateway.on_request = record
    actuators.on_command = read
    actuators.lost = {1}
    assert await _finder(entry).async_find(Output(SWITCH, 0)) is FindResult.FOUND
    await asyncio.wait_for(reads[0], 5)
    assert order == ["status", "off", "on", "status", "on", "read"]


@pytest.mark.parametrize("delays", [(0.0, 0.3, 0.3), (0.0,)])
async def test_a_later_command_from_home_assistant_ends_the_restoring(
    hass: HomeAssistant,
    entry: ConfigEntry,
    actuators: Actuators,
    delays: tuple[float, ...],
) -> None:
    """Nobody wants a machine to start again after switching it off."""
    coordinator = entry.runtime_data.coordinator
    actuators.lost = {1}
    users: list[asyncio.Task[Any]] = []

    async def user(number: int) -> None:
        if number == 1:
            users.append(asyncio.create_task(coordinator.async_turn_off(SWITCH)))

    actuators.on_command = user
    with patch.object(find_actuator, "RESTORE_DELAYS", delays):
        result = await _finder(entry).async_find(Output(SWITCH, 0))
    await users[0]
    assert result is FindResult.SUPERSEDED
    assert actuators.commands == ["off", "on", "off"]
    assert not _issues(hass)


async def test_a_command_after_a_failed_first_attempt_ends_the_restoring(
    entry: ConfigEntry, gateway: FakeGateway, actuators: Actuators
) -> None:
    """The first restoring command was refused, then the user switches off."""
    coordinator = entry.runtime_data.coordinator
    users: list[asyncio.Task[Any]] = []

    async def switch_off_later() -> None:
        await asyncio.sleep(0.02)
        gateway.status[f"/devices/{SWITCH}/state"] = 502
        await asyncio.sleep(0.3)
        del gateway.status[f"/devices/{SWITCH}/state"]
        await coordinator.async_turn_off(SWITCH)

    async def fail(number: int) -> None:
        if number == 0:
            users.append(asyncio.create_task(switch_off_later()))

    actuators.on_command = fail
    actuators.lost = {1}
    with patch.object(find_actuator, "RESTORE_DELAYS", (0.0, 1.0)):
        result = await _finder(entry).async_find(Output(SWITCH, 0))
    await users[0]
    assert result is FindResult.SUPERSEDED
    assert actuators.commands == ["off", "on", "off"]


async def test_a_command_for_the_previous_state_does_not_end_the_restoring(
    hass: HomeAssistant, entry: ConfigEntry, actuators: Actuators
) -> None:
    """Somebody helps with 'on', but the radio loses that command as well."""
    coordinator = entry.runtime_data.coordinator
    actuators.lost = {1, 2}
    users: list[asyncio.Task[Any]] = []

    async def user(number: int) -> None:
        if number == 1:
            users.append(asyncio.create_task(coordinator.async_turn_on(SWITCH)))

    actuators.on_command = user
    assert await _finder(entry).async_find(Output(SWITCH, 0)) is FindResult.FOUND
    await users[0]
    assert actuators.commands == ["off", "on", "on", "on"]
    assert actuators.level[SWITCH, 0] is True


async def test_an_unanswered_later_command_ends_the_restoring(
    entry: ConfigEntry, gateway: FakeGateway, actuators: Actuators
) -> None:
    """It may have reached the actuator although the gateway did not answer."""
    coordinator = entry.runtime_data.coordinator
    actuators.lost = {1}
    users: list[asyncio.Task[Any]] = []

    async def switch_off() -> None:
        with contextlib.suppress(HomeAssistantError):
            await coordinator.async_turn_off(SWITCH)

    async def user(number: int) -> None:
        if number == 1:
            users.append(asyncio.create_task(switch_off()))
        elif number == 2:
            gateway.status[f"/devices/{SWITCH}/state"] = 504

    actuators.on_command = user
    result = await _finder(entry).async_find(Output(SWITCH, 0))
    await users[0]
    assert result is FindResult.SUPERSEDED
    assert actuators.commands == ["off", "on", "off"]


async def test_a_long_outage_uses_up_no_attempts(
    hass: HomeAssistant, entry: ConfigEntry, actuators: Actuators
) -> None:
    """The gateway restarts: all pauses pass, then it is back."""
    coordinator = entry.runtime_data.coordinator

    async def outage(number: int) -> None:
        if number == 0:
            hass.loop.call_later(0.02, coordinator._connection._set_available, False)
            hass.loop.call_later(0.5, coordinator._connection._set_available, True)

    actuators.on_command = outage
    with patch.object(find_actuator, "OUTAGE_SECONDS", 5.0):
        result = await _finder(entry).async_find(Output(SWITCH, 0))
    assert result is not FindResult.NOT_RESTORED
    assert actuators.level[SWITCH, 0] is True
    assert actuators.commands == ["off", "on"]
    assert not _issues(hass)


async def test_an_outage_nobody_noticed_uses_up_no_attempts(
    entry: ConfigEntry, actuators: Actuators
) -> None:
    """The gateway lost power: connections fail, the stream is still silent."""
    coordinator = entry.runtime_data.coordinator
    put = coordinator.client.async_put
    failures = 0

    async def broken(path: str, body: Any, **kwargs: Any) -> Any:
        nonlocal failures
        if actuators.commands and failures < 6:
            failures += 1
            error = OpusConnectionError("no route")
            error.not_sent = True
            raise error
        return await put(path, body, **kwargs)

    with (
        patch.object(coordinator.client, "async_put", broken),
        patch.object(find_actuator, "OUTAGE_SECONDS", 5.0),
    ):
        result = await _finder(entry).async_find(Output(SWITCH, 0))
    assert failures == 6
    assert result is not FindResult.NOT_RESTORED
    assert actuators.level[SWITCH, 0] is True


async def test_an_outage_holds_up_no_other_request(
    hass: HomeAssistant, entry: ConfigEntry, actuators: Actuators
) -> None:
    """A settings read that waits for the radio fails when the gateway is lost."""
    coordinator = entry.runtime_data.coordinator
    loop = hass.loop
    ended: list[float] = []

    async def read() -> None:
        with pytest.raises(HomeAssistantError):
            await coordinator.async_get_device_configuration(DIMMER)
        ended.append(loop.time())

    tasks: list[asyncio.Task[None]] = []
    back_at = 0.0

    async def outage(number: int) -> None:
        nonlocal back_at
        if number == 0:
            tasks.append(asyncio.create_task(read()))
            back_at = loop.time() + 0.6
            loop.call_later(0.02, coordinator._connection._set_available, False)
            loop.call_at(back_at, coordinator._connection._set_available, True)

    actuators.on_command = outage
    with patch.object(find_actuator, "OUTAGE_SECONDS", 5.0):
        result = await _finder(entry).async_find(Output(SWITCH, 0))
    await tasks[0]
    assert ended[0] < back_at - 0.2
    assert result is not FindResult.NOT_RESTORED
    assert actuators.level[SWITCH, 0] is True


async def test_a_dimmer_set_by_hand_during_an_outage_is_left_alone(
    hass: HomeAssistant, entry: ConfigEntry, actuators: Actuators
) -> None:
    coordinator = entry.runtime_data.coordinator

    def by_hand() -> None:
        actuators.level[DIMMER, 0] = 80

    async def outage(number: int) -> None:
        if number == 0:
            hass.loop.call_later(0.02, coordinator._connection._set_available, False)
            hass.loop.call_later(0.2, by_hand)
            hass.loop.call_later(0.4, coordinator._connection._set_available, True)

    actuators.on_command = outage
    # The answer to the question after the outage decides: it gets enough time.
    with patch.multiple(find_actuator, OUTAGE_SECONDS=5.0, REPORT_SECONDS=1.0):
        result = await _finder(entry).async_find(Output(DIMMER, 0))
    assert result is FindResult.CHANGED
    assert actuators.commands == ["0"]
    assert actuators.level[DIMMER, 0] == 80
    assert not _issues(hass)


async def test_a_dimmer_set_by_hand_in_a_short_outage_is_left_alone(
    hass: HomeAssistant, entry: ConfigEntry, actuators: Actuators
) -> None:
    """The outage begins and ends within the pause before the next attempt."""
    coordinator = entry.runtime_data.coordinator
    actuators.lost = {1}

    def by_hand() -> None:
        actuators.level[DIMMER, 0] = 80

    async def outage(number: int) -> None:
        if number == 1:
            hass.loop.call_later(1.5, coordinator._connection._set_available, False)
            hass.loop.call_later(1.55, by_hand)
            hass.loop.call_later(1.6, coordinator._connection._set_available, True)

    actuators.on_command = outage
    with patch.multiple(find_actuator, RESTORE_DELAYS=(0.0, 5.0), REPORT_SECONDS=0.7):
        result = await _finder(entry).async_find(Output(DIMMER, 0))
    assert result is FindResult.CHANGED
    assert actuators.commands == ["0", "37"]
    assert actuators.level[DIMMER, 0] == 80


async def test_a_dimmer_that_still_fades_is_not_taken_for_a_change(
    hass: HomeAssistant, entry: ConfigEntry, actuators: Actuators
) -> None:
    """After an outage it reports a brightness on its way: ask once more."""
    coordinator = entry.runtime_data.coordinator
    actuators.reports_commands = False
    actuators.lost = {1}

    def fade() -> None:
        actuators.fading = [20, 30]

    async def outage(number: int) -> None:
        if number == 1:
            hass.loop.call_later(0.3, coordinator._connection._set_available, False)
            hass.loop.call_later(0.35, fade)
            hass.loop.call_later(0.4, coordinator._connection._set_available, True)

    actuators.on_command = outage
    with patch.object(find_actuator, "RESTORE_DELAYS", (0.0, 5.0)):
        result = await _finder(entry).async_find(Output(DIMMER, 0))
    assert result is not FindResult.CHANGED
    assert actuators.level[DIMMER, 0] == 37
    assert not _issues(hass)


async def test_a_command_that_never_got_the_radio_is_no_attempt(
    entry: ConfigEntry, actuators: Actuators
) -> None:
    """Another device's request hangs in the radio slot for a while."""
    coordinator = entry.runtime_data.coordinator
    queue = coordinator._radio._queue
    tasks: list[asyncio.Task[None]] = []

    async def occupy() -> None:
        await queue.acquire()
        await asyncio.sleep(2)
        queue.release()

    async def busy(number: int) -> None:
        if number == 0:
            tasks.append(asyncio.create_task(occupy()))

    actuators.on_command = busy
    with (
        # Long enough for the first command on a busy computer.
        patch.object(find_actuator, "REQUEST_SECONDS", 0.5),
        patch.object(find_actuator, "RESTORE_DELAYS", (0.0,)),
        patch.object(find_actuator, "OUTAGE_SECONDS", 5.0),
    ):
        result = await _finder(entry).async_find(Output(SWITCH, 0))
    await tasks[0]
    assert result is not FindResult.NOT_RESTORED
    assert actuators.level[SWITCH, 0] is True


async def test_a_retry_pause_lets_no_settings_read_start(
    entry: ConfigEntry, gateway: FakeGateway, actuators: Actuators
) -> None:
    """One connection failed, the gateway is there: the read keeps waiting."""
    coordinator = entry.runtime_data.coordinator
    put = coordinator.client.async_put
    order: list[str] = []
    tasks: list[asyncio.Task[Any]] = []
    failed = False

    async def flaky(path: str, body: Any, **kwargs: Any) -> Any:
        nonlocal failed
        if actuators.commands and not failed:
            failed = True
            tasks.append(
                asyncio.create_task(coordinator.async_get_device_configuration(DIMMER))
            )
            await asyncio.sleep(0)
            error = OpusConnectionError("reset")
            error.not_sent = True
            raise error
        return await put(path, body, **kwargs)

    simulate = gateway.on_request

    async def record(method: str, path: str, body: Any) -> None:
        if path.endswith("/configuration"):
            order.append("read")
        elif method == "PUT" and "query" not in str(body):
            order.append(body["state"]["functions"][-1]["value"])
        await simulate(method, path, body)

    gateway.on_request = record
    with (
        patch.object(coordinator.client, "async_put", flaky),
        patch.object(find_actuator, "OUTAGE_SECONDS", 5.0),
        patch.object(find_actuator, "OUTAGE_RETRY_SECONDS", 0.2),
    ):
        await _finder(entry).async_find(Output(SWITCH, 0))
    await asyncio.wait_for(asyncio.gather(*tasks), 5)
    assert order == ["off", "on", "read"]


async def test_a_dimmer_still_off_after_an_outage_is_restored(
    hass: HomeAssistant, entry: ConfigEntry, actuators: Actuators
) -> None:
    coordinator = entry.runtime_data.coordinator

    async def outage(number: int) -> None:
        if number == 0:
            hass.loop.call_later(0.02, coordinator._connection._set_available, False)
            hass.loop.call_later(0.4, coordinator._connection._set_available, True)

    actuators.on_command = outage
    with patch.object(find_actuator, "OUTAGE_SECONDS", 5.0):
        await _finder(entry).async_find(Output(DIMMER, 0))
    assert actuators.commands == ["0", "37"]
    assert actuators.level[DIMMER, 0] == 37


async def test_an_outage_without_end_is_reported(
    hass: HomeAssistant, entry: ConfigEntry, actuators: Actuators
) -> None:
    coordinator = entry.runtime_data.coordinator

    async def outage(number: int) -> None:
        if number == 0:
            hass.loop.call_later(0.02, coordinator._connection._set_available, False)

    actuators.on_command = outage
    with patch.object(find_actuator, "OUTAGE_SECONDS", 0.2):
        result = await _finder(entry).async_find(Output(SWITCH, 0))
    assert result is FindResult.NOT_RESTORED
    assert actuators.commands == ["off"]
    assert len(_issues(hass)) == 1


async def test_a_radio_failure_is_no_refusal(
    entry: ConfigEntry, gateway: FakeGateway, actuators: Actuators
) -> None:
    """The gateway sent the telegram and missed the answer: restore anyway."""
    path = f"/devices/{SWITCH}/state"

    async def answer_lost(number: int) -> None:
        if number == 0:
            gateway.status[path] = 400
            gateway.error_codes[path] = 4001
        else:
            gateway.status.pop(path, None)

    actuators.on_command = answer_lost
    result = await _finder(entry).async_find(Output(SWITCH, 0))
    assert result is not FindResult.REFUSED
    assert actuators.commands == ["off", "on"]
    assert actuators.level[SWITCH, 0] is True


async def test_an_outage_noticed_late_still_shortens_the_pause(
    hass: HomeAssistant, entry: ConfigEntry, actuators: Actuators
) -> None:
    """The connection counts as lost only after the command was lost."""
    coordinator = entry.runtime_data.coordinator
    actuators.lost = {1}

    async def outage(number: int) -> None:
        if number == 1:
            hass.loop.call_later(0.05, coordinator._connection._set_available, False)
            hass.loop.call_later(0.6, coordinator._connection._set_available, True)

    actuators.on_command = outage
    with patch.object(find_actuator, "RESTORE_DELAYS", (0.0, 60.0)):
        result = await asyncio.wait_for(
            _finder(entry).async_find(Output(SWITCH, 0)), 10
        )
    assert result is FindResult.FOUND
    assert actuators.commands == ["off", "on", "on"]


async def test_no_read_gets_the_radio_while_closing(
    entry: ConfigEntry, gateway: FakeGateway, actuators: Actuators
) -> None:
    coordinator = entry.runtime_data.coordinator
    finder = _finder(entry)
    order: list[str] = []
    tasks: list[asyncio.Task[Any]] = []
    simulate = gateway.on_request

    async def record(method: str, path: str, body: Any) -> None:
        if path.endswith("/configuration"):
            order.append("read")
        elif method == "PUT" and body["state"]["functions"][-1]["key"] != "query":
            order.append(body["state"]["functions"][-1]["value"])
        await simulate(method, path, body)

    async def close(number: int) -> None:
        if number == 0:
            tasks.append(
                asyncio.create_task(coordinator.async_get_device_configuration(DIMMER))
            )
        elif number == 2:
            tasks.append(asyncio.create_task(finder.async_shutdown()))

    gateway.on_request = record
    actuators.on_command = close
    actuators.lost = {1, 2}
    with (
        patch.object(find_actuator, "RESTORE_DELAYS", (0.0, 0.02, 60.0)),
        patch.object(find_actuator, "LONG_PAUSE_SECONDS", 60.0),
    ):
        result = await asyncio.wait_for(finder.async_find(Output(SWITCH, 0)), 10)
    await asyncio.gather(*tasks)
    assert result is FindResult.FOUND
    assert order == ["off", "on", "on", "on", "read"]


async def test_the_pauses_stay_after_a_short_outage(
    hass: HomeAssistant, entry: ConfigEntry, actuators: Actuators
) -> None:
    """Only the pause during the outage is cut short, not the later ones."""
    coordinator = entry.runtime_data.coordinator
    actuators.lost = {1}
    times: list[float] = []

    async def outage(number: int) -> None:
        times.append(hass.loop.time())
        if number == 0:
            hass.loop.call_later(0.02, coordinator._connection._set_available, False)
            hass.loop.call_later(0.2, coordinator._connection._set_available, True)

    actuators.on_command = outage
    with patch.object(find_actuator, "RESTORE_DELAYS", (0.0, 60.0, 1.0)):
        result = await asyncio.wait_for(
            _finder(entry).async_find(Output(SWITCH, 0)), 10
        )
    assert result is FindResult.FOUND
    assert actuators.commands == ["off", "on", "on"]
    assert times[2] - times[1] >= 1.0


async def test_closing_during_a_short_outage_waits_for_the_gateway(
    hass: HomeAssistant, entry: ConfigEntry, actuators: Actuators
) -> None:
    coordinator = entry.runtime_data.coordinator
    finder = _finder(entry)
    closing: list[asyncio.Task[None]] = []

    async def outage(number: int) -> None:
        if number == 0:
            hass.loop.call_later(0.02, coordinator._connection._set_available, False)
            hass.loop.call_later(
                0.03,
                lambda: closing.append(asyncio.create_task(finder.async_shutdown())),
            )
            hass.loop.call_later(0.3, coordinator._connection._set_available, True)

    actuators.on_command = outage
    with patch.object(find_actuator, "RESTORE_DELAYS", (0.0, 3.0, 3.0)):
        result = await asyncio.wait_for(finder.async_find(Output(SWITCH, 0)), 10)
    await closing[0]
    assert result is FindResult.FOUND
    assert actuators.level[SWITCH, 0] is True
    assert not _issues(hass)


async def test_queries_but_no_reads_pass_during_a_long_pause(
    entry: ConfigEntry, gateway: FakeGateway, actuators: Actuators
) -> None:
    """A silent actuator holds up no status queries; a read would delay it."""
    coordinator = entry.runtime_data.coordinator
    order: list[str] = []
    tasks: list[asyncio.Task[Any]] = []
    simulate = gateway.on_request

    async def record(method: str, path: str, body: Any) -> None:
        if path.endswith("/configuration"):
            order.append("read")
        elif method == "PUT":
            value = body["state"]["functions"][-1]["value"]
            order.append(value if SWITCH in path else f"dimmer {value}")
        await simulate(method, path, body)

    async def others(number: int) -> None:
        if number == 0:
            tasks.extend(
                asyncio.create_task(request)
                for request in (
                    coordinator.async_get_device_configuration(DIMMER),
                    coordinator.async_query_device_status(DIMMER),
                )
            )

    gateway.on_request = record
    actuators.on_command = others
    actuators.lost = {1, 2}
    with (
        patch.object(find_actuator, "RESTORE_DELAYS", (0.0, 0.02, 0.5)),
        patch.object(find_actuator, "LONG_PAUSE_SECONDS", 0.5),
    ):
        result = await _finder(entry).async_find(Output(SWITCH, 0))
    await asyncio.wait_for(asyncio.gather(*tasks), 5)
    assert result is FindResult.FOUND
    assert order == [
        "status",
        "off",
        "on",
        "status",
        "on",
        "status",
        "dimmer status",
        "on",
        "read",
    ]


async def test_a_confirmation_while_waiting_for_the_radio_ends_the_restoring(
    entry: ConfigEntry, actuators: Actuators
) -> None:
    """Then somebody uses the wall button: that must not be undone."""
    coordinator = entry.runtime_data.coordinator
    actuators.reports_commands = False

    async def first(number: int) -> None:
        if number == 1:
            actuators.answers_queries = False

    actuators.on_command = first
    queue = coordinator._radio._queue
    with patch.object(find_actuator, "RESTORE_DELAYS", (0.0, 0.3)):
        caller = asyncio.create_task(_finder(entry).async_find(Output(SWITCH, 0)))
        await wait_until(lambda: len(actuators.sent) == 4)
        await queue.acquire()
        await wait_until(lambda: queue.queue_depth > 0)
        await actuators._report(SWITCH, 0)
        await wait_until(lambda: coordinator.devices[SWITCH].channels[0].is_on is True)
        actuators.level[SWITCH, 0] = False
        await actuators._report(SWITCH, 0)
        await wait_until(lambda: coordinator.devices[SWITCH].channels[0].is_on is False)
        queue.release()
        await caller
    assert actuators.commands == ["off", "on"]


async def test_a_refused_later_command_does_not_end_the_restoring(
    entry: ConfigEntry, gateway: FakeGateway, actuators: Actuators
) -> None:
    coordinator = entry.runtime_data.coordinator
    path = f"/devices/{DIMMER}/state"
    actuators.lost = {1, 2}
    users: list[asyncio.Task[Any]] = []

    async def refused() -> None:
        with pytest.raises(HomeAssistantError):
            await coordinator.async_turn_on(DIMMER, brightness=80)
        gateway.status.pop(path)

    async def user(number: int) -> None:
        if number == 1:
            users.append(asyncio.create_task(refused()))
        elif number == 2:
            gateway.status[path] = 400

    actuators.on_command = user
    result = await _finder(entry).async_find(Output(DIMMER, 0))
    await users[0]
    assert result is FindResult.FOUND
    assert actuators.commands == ["0", "37", "80", "37"]


async def test_an_older_command_that_was_sent_late_is_overwritten(
    entry: ConfigEntry, actuators: Actuators
) -> None:
    """The first attempt never got the radio, an automation's command did."""
    coordinator = entry.runtime_data.coordinator
    actuators.level[DIMMER, 0] = 0
    tasks: list[asyncio.Task[Any]] = []

    async def react(number: int) -> None:
        if number == 0:
            tasks.extend(
                asyncio.create_task(request)
                for request in (
                    coordinator.async_turn_off(SWITCH),
                    coordinator.async_turn_on(DIMMER, brightness=30),
                )
            )
        elif number == 1:
            # The other actuator occupies the radio longer than an attempt waits.
            await asyncio.sleep(0.4)

    actuators.on_command = react
    with patch.object(find_actuator, "REQUEST_SECONDS", 0.2):
        result = await _finder(entry).async_find(Output(DIMMER, 0))
    await asyncio.gather(*tasks)
    assert result is FindResult.FOUND
    assert actuators.level[DIMMER, 0] == 0
    assert actuators.commands[1:] == ["off", "30", "0"]


async def test_a_command_after_a_refused_attempt_counts(
    entry: ConfigEntry, gateway: FakeGateway, actuators: Actuators
) -> None:
    """The refused restoring command must not hide the user's later one."""
    coordinator = entry.runtime_data.coordinator
    path = f"/devices/{DIMMER}/state"
    loop = asyncio.get_running_loop()
    users: list[asyncio.Task[Any]] = []

    def user() -> None:
        gateway.status.pop(path)
        users.append(loop.create_task(coordinator.async_turn_on(DIMMER, brightness=80)))

    async def refuse(number: int) -> None:
        if number == 0:
            queue = coordinator._radio._queue
            release = queue.release
            releases = 0

            def after_the_attempt() -> None:
                # First the switching over ends, then the refused attempt.
                nonlocal releases
                releases += queue.locked()
                if releases == 1:
                    gateway.status[path] = 400
                else:
                    queue.release = release  # type: ignore[method-assign]
                    loop.call_soon(user)
                release()

            queue.release = after_the_attempt  # type: ignore[method-assign]

    actuators.lost = {1}
    actuators.on_command = refuse
    result = await _finder(entry).async_find(Output(DIMMER, 0))
    await asyncio.gather(*users)
    assert result is FindResult.SUPERSEDED
    assert actuators.level[DIMMER, 0] == 80


async def test_a_command_while_switched_over_is_overwritten(
    entry: ConfigEntry, actuators: Actuators
) -> None:
    """It may come from an automation that reacted to the switching."""
    coordinator = entry.runtime_data.coordinator
    actuators.level[DIMMER, 0] = 0
    reactions: list[asyncio.Task[Any]] = []

    async def react(number: int) -> None:
        if number == 0:
            reactions.append(
                asyncio.create_task(coordinator.async_turn_on(DIMMER, brightness=30))
            )

    actuators.on_command = react
    result = await _finder(entry).async_find(Output(DIMMER, 0))
    await reactions[0]
    assert result is FindResult.FOUND
    assert actuators.commands == ["100", "30", "0"]
    assert actuators.level[DIMMER, 0] == 0


async def test_an_ignored_notice_does_not_hide_the_next_one(
    hass: HomeAssistant, entry: ConfigEntry, actuators: Actuators
) -> None:
    finder = _finder(entry)
    actuators.lost = {1, 2, 3}
    assert await finder.async_find(Output(SWITCH, 0)) is FindResult.NOT_RESTORED
    (issue_id,) = _issues(hass)
    ir.async_ignore_issue(hass, DOMAIN, issue_id, True)
    actuators.lost = {5, 6, 7}
    assert await finder.async_find(Output(SWITCH, 0)) is FindResult.NOT_RESTORED
    assert _issues(hass)[issue_id].dismissed_version is None
    assert await finder.async_find(Output(SWITCH, 0)) is FindResult.NOTICE_OPEN


async def test_closing_the_dialog_does_not_stop_the_restoring(
    entry: ConfigEntry, actuators: Actuators
) -> None:
    caller = asyncio.create_task(_finder(entry).async_find(Output(SWITCH, 0)))
    await wait_until(lambda: actuators.level[SWITCH, 0] is False)
    caller.cancel()
    with pytest.raises(asyncio.CancelledError):
        await caller
    await wait_until(lambda: actuators.level[SWITCH, 0] is True)


async def test_a_long_run_answers_the_dialog_and_goes_on(
    entry: ConfigEntry, actuators: Actuators
) -> None:
    with patch.object(find_actuator, "ANSWER_SECONDS", 0.03):
        result = await _finder(entry).async_find(Output(SWITCH, 0))
    assert result is FindResult.RUNNING
    await wait_until(lambda: actuators.commands == ["off", "on"])
    await wait_until(lambda: actuators.level[SWITCH, 0] is True)


@pytest.mark.parametrize("way", ["unload", "reload", "stop"])
async def test_unloading_or_stopping_switches_back_at_once(
    hass: HomeAssistant, entry: ConfigEntry, actuators: Actuators, way: str
) -> None:
    finder = _finder(entry)
    with patch.object(find_actuator, "BLINK_SECONDS", 30):
        caller = asyncio.create_task(finder.async_find(Output(SWITCH, 0)))
        await wait_until(lambda: actuators.level[SWITCH, 0] is False)
        async with asyncio.timeout(5):
            if way == "unload":
                assert await hass.config_entries.async_unload(entry.entry_id)
            elif way == "reload":
                assert await hass.config_entries.async_reload(entry.entry_id)
            else:
                await hass.async_stop(force=True)
            await caller
    assert actuators.level[SWITCH, 0] is True
    assert not _issues(hass)
    assert await finder.async_find(Output(SWITCH, 0)) is FindResult.UNAVAILABLE


async def test_unloading_before_the_command_switches_nothing(
    entry: ConfigEntry, actuators: Actuators
) -> None:
    finder = _finder(entry)

    async def close() -> None:
        finder._closing.set()

    with _before_switching(entry, close):
        result = await finder.async_find(Output(SWITCH, 0))
    assert result is FindResult.UNAVAILABLE
    assert actuators.commands == []


async def test_an_unload_does_not_wait_forever(
    hass: HomeAssistant, entry: ConfigEntry, actuators: Actuators
) -> None:
    """The previous state is then named under Repairs."""

    async def hang(number: int) -> None:
        if number == 1:
            await asyncio.sleep(1)

    actuators.on_command = hang
    actuators.lost = {1}
    finder = _finder(entry)
    caller = asyncio.create_task(finder.async_find(Output(SWITCH, 0)))
    await wait_until(lambda: len(actuators.commands) == 2)
    with patch.object(find_actuator, "SHUTDOWN_SECONDS", 0.05):
        assert await hass.config_entries.async_unload(entry.entry_id)
    assert await caller is FindResult.NOT_RESTORED
    assert len(_issues(hass)) == 1


async def test_a_command_that_was_never_sent_does_not_end_the_restoring(
    entry: ConfigEntry, actuators: Actuators
) -> None:
    """A lost connection stops an automation's command, not the way back."""
    coordinator = entry.runtime_data.coordinator
    actuators.lost = {1}
    put = coordinator.client.async_put
    users: list[asyncio.Task[Any]] = []

    async def refused() -> None:
        with pytest.raises(HomeAssistantError):
            await coordinator.async_turn_on(DIMMER, brightness=80)

    async def broken(path: str, body: Any, **kwargs: Any) -> Any:
        if body["state"]["functions"][0]["value"] == "80":
            error = OpusConnectionError("refused")
            error.not_sent = True
            raise error
        return await put(path, body, **kwargs)

    async def user(number: int) -> None:
        if number == 1:
            users.append(asyncio.create_task(refused()))

    actuators.on_command = user
    with patch.object(coordinator.client, "async_put", broken):
        result = await _finder(entry).async_find(Output(DIMMER, 0))
    await users[0]
    assert result is FindResult.FOUND
    assert actuators.level[DIMMER, 0] == 37


async def test_a_switching_over_that_was_never_sent_is_not_restored(
    entry: ConfigEntry, actuators: Actuators
) -> None:
    coordinator = entry.runtime_data.coordinator
    put = coordinator.client.async_put

    async def broken(path: str, body: Any, **kwargs: Any) -> Any:
        if body["state"]["functions"][0]["key"] == "switch":
            error = OpusConnectionError("refused")
            error.not_sent = True
            raise error
        return await put(path, body, **kwargs)

    with patch.object(coordinator.client, "async_put", broken):
        result = await _finder(entry).async_find(Output(SWITCH, 0))
    assert result is FindResult.UNAVAILABLE
    assert actuators.commands == []


def test_only_a_report_counts_as_the_reported_level() -> None:
    revision, held = 3, True
    reports = find_actuator._Reported(lambda: revision, lambda: held)
    assert reports.update() is None
    # A report of the other state, then the estimate after a command.
    revision, held = 4, False
    assert reports.update() is False
    held = True
    assert reports.update() is False
    # The device was deleted: its counter ends, the held level stays.
    revision = 0
    assert reports.update() is False
    revision = 1
    assert reports.update() is True


async def test_an_estimate_does_not_confirm_the_previous_state(
    entry: ConfigEntry, actuators: Actuators
) -> None:
    """The late report says "off", the entity then shows an assumed "on"."""
    coordinator = entry.runtime_data.coordinator
    actuators.reports_commands = False
    actuators.lost = {1, 2, 3}

    async def late(number: int) -> None:
        if number == 1:
            await actuators._report(SWITCH, 0)
            await wait_until(
                lambda: coordinator.devices[SWITCH].channels[0].is_on is False
            )
            device = coordinator.devices[SWITCH]
            device.channels[0].is_on = True
            coordinator._dispatch_state(device)

    actuators.on_command = late
    result = await _finder(entry).async_find(Output(SWITCH, 0))
    assert result is FindResult.NOT_RESTORED
    assert actuators.level[SWITCH, 0] is False


# ── names ──────────────────────────────────────────────────────────────────


async def test_names_show_room_and_channel(
    hass: HomeAssistant, entry: ConfigEntry
) -> None:
    finder = _finder(entry)
    registry = dr.async_get(hass)
    area = ar.async_get(hass).async_create("Kitchen")
    device = registry.async_get_device_by_identifier(
        (DOMAIN, f"{EURID}_{DOUBLE}"), entry.entry_id
    )
    assert device is not None
    registry.async_update_device(device.id, area_id=area.id, name_by_user="Worktop")
    entities = er.async_get(hass)
    entity_id = entities.async_get_entity_id("switch", DOMAIN, f"{EURID}_{DOUBLE}_ch1")
    assert entity_id is not None
    entities.async_update_entity(entity_id, name="Left")

    assert finder.name(Output(DOUBLE, 1)) == "Worktop, Left (Kitchen)"
    assert finder.name(Output(SWITCH, 0)) == "Socket"
    # The other output of the device can be somewhere else.
    cellar = ar.async_get(hass).async_create("Cellar")
    entities.async_update_entity(entity_id, area_id=cellar.id)
    assert finder.name(Output(DOUBLE, 1)) == "Worktop, Left (Cellar)"
    assert finder.name(Output(DOUBLE, 0)).endswith("(Kitchen)")
    entities.async_remove(entity_id)
    assert finder.name(Output(DOUBLE, 1)) == "Worktop, 1 (Kitchen)"
    # A name and an area the user gave the entity of a single output count.
    entity_id = entities.async_get_entity_id("switch", DOMAIN, f"{EURID}_{SWITCH}")
    assert entity_id is not None
    entities.async_update_entity(entity_id, name="Freezer", area_id=cellar.id)
    assert finder.name(Output(SWITCH, 0)) == "Socket, Freezer (Cellar)"
    assert finder.name(Output("019DFFFF", 0)) == "019DFFFF"


# ── dialog ─────────────────────────────────────────────────────────────────


async def _open(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    return await hass.config_entries.subentries.async_init(
        (entry.entry_id, "find_actuator"), context={"source": "user"}
    )


async def _next(
    hass: HomeAssistant, flow: dict[str, Any], data: dict[str, Any]
) -> dict[str, Any]:
    return await hass.config_entries.subentries.async_configure(flow["flow_id"], data)


async def _confirm_form(
    hass: HomeAssistant, entry: ConfigEntry, key: str = f"{SWITCH}_0"
) -> dict[str, Any]:
    flow = await _open(hass, entry)
    flow = await _next(hass, flow, {"next_step_id": "select"})
    return await _next(hass, flow, {"actuator": key})


async def test_the_dialog_names_the_actuator_before_switching(
    hass: HomeAssistant, entry: ConfigEntry, actuators: Actuators
) -> None:
    flow = await _open(hass, entry)
    assert flow["type"] is FlowResultType.MENU
    assert flow["menu_options"] == ["select", "exclude"]

    flow = await _confirm_form(hass, entry)
    assert (flow["type"], flow["step_id"]) == (FlowResultType.FORM, "confirm")
    assert flow["description_placeholders"] == name_placeholders("Socket")
    assert actuators.sent == []

    flow = await _next(hass, flow, {})
    assert (flow["type"], flow["step_id"]) == (FlowResultType.MENU, "done")
    assert flow["description_placeholders"] == name_placeholders("Socket")
    assert actuators.commands == ["off", "on"]

    # Switching again asks again.
    flow = await _next(hass, flow, {"next_step_id": "confirm"})
    assert flow["type"] is FlowResultType.FORM
    assert actuators.commands == ["off", "on"]
    flow = await _next(hass, flow, {})
    flow = await _next(hass, flow, {"next_step_id": "finish"})
    assert (flow["type"], flow["reason"]) == (FlowResultType.ABORT, "finished")
    assert not entry.subentries


async def test_the_dialog_shows_why_nothing_was_switched(
    hass: HomeAssistant, entry: ConfigEntry, actuators: Actuators
) -> None:
    actuators.answers_queries = False
    flow = await _next(hass, await _confirm_form(hass, entry), {})
    assert flow["step_id"] == "confirm"
    assert flow["errors"] == {"base": "find_state_unknown"}


async def test_the_dialog_ends_when_restoring_failed(
    hass: HomeAssistant, entry: ConfigEntry, actuators: Actuators
) -> None:
    actuators.lost = {1, 2, 3}
    flow = await _next(hass, await _confirm_form(hass, entry), {})
    assert flow["type"] is FlowResultType.ABORT
    assert flow["reason"] == "find_not_restored"
    assert flow["description_placeholders"] == name_placeholders("Socket")


async def test_a_name_cannot_add_a_link_to_a_dialog(
    hass: HomeAssistant, entry: ConfigEntry, actuators: Actuators
) -> None:
    """Names come from the gateway, and descriptions are Markdown."""
    name = "Lamp [x](http://y)\n![z](//y)"
    shown = r"Lamp \[x\]\(http\:\/\/y\) \!\[z\]\(\/\/y\)"
    registry = dr.async_get(hass)
    device = registry.async_get_device_by_identifier(
        (DOMAIN, f"{EURID}_{SWITCH}"), entry.entry_id
    )
    assert device is not None
    registry.async_update_device(device.id, name_by_user=name)
    actuators.lost = {1, 2, 3}

    flow = await _confirm_form(hass, entry)
    assert flow["description_placeholders"] == {"name": name, "name_markdown": shown}
    flow = await _next(hass, flow, {})
    assert flow["reason"] == "find_not_restored"
    assert flow["description_placeholders"]["name_markdown"] == shown
    ((_, issue),) = _issues(hass).items()
    assert issue.translation_placeholders is not None
    assert issue.translation_placeholders["name_markdown"] == shown


def test_descriptions_only_use_the_escaped_name() -> None:
    folder = Path(find_actuator.__file__).parent
    for file in ("strings.json", "translations/en.json", "translations/de.json"):
        texts = json.loads((folder / file).read_text(encoding="utf-8"))
        search = texts["config_subentries"]["find_actuator"]
        descriptions = [
            *(step.get("description", "") for step in search["step"].values()),
            *search["abort"].values(),
            *(
                step["description"]
                for key, issue in texts["issues"].items()
                if key.startswith("actuator_not_restored")
                for step in issue["fix_flow"]["step"].values()
            ),
        ]
        assert sum("{name_markdown}" in text for text in descriptions) == 7
        assert not any("{name}" in text for text in descriptions)


async def test_excluded_actuators_are_saved_and_not_offered(
    hass: HomeAssistant, entry: ConfigEntry, actuators: Actuators
) -> None:
    gone = "019DEEEE_0"
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, CONF_FIND_EXCLUDED: [gone, 5]}
    )
    flow = await _next(hass, await _open(hass, entry), {"next_step_id": "exclude"})
    assert flow["data_schema"]({}) == {"excluded": []}
    flow = await _next(hass, flow, {"excluded": [f"{SWITCH}_0"]})

    assert flow["reason"] == "exclusions_saved"
    assert entry.options == {
        CONF_ALLOW_SETTING_WRITES: True,
        CONF_FIND_EXCLUDED: [f"{SWITCH}_0", gone],
    }
    assert f"{SWITCH}_0" not in _finder(entry).available_outputs()
    assert await _finder(entry).async_find(Output(SWITCH, 0)) is FindResult.EXCLUDED
    # The list can be changed again, and the write access dialog keeps it.
    flow = await _next(hass, await _open(hass, entry), {"next_step_id": "exclude"})
    assert flow["data_schema"]({}) == {"excluded": [f"{SWITCH}_0"]}
    options = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        options["flow_id"], {"next_step_id": "write_access"}
    )
    await hass.config_entries.options.async_configure(
        options["flow_id"], {CONF_ALLOW_SETTING_WRITES: False}
    )
    assert entry.options[CONF_FIND_EXCLUDED] == [f"{SWITCH}_0", gone]


async def test_an_excluded_actuator_listed_again_meanwhile_stays_excluded(
    hass: HomeAssistant, entry: ConfigEntry
) -> None:
    """The form did not show it, so leaving it out is no decision."""
    hass.config_entries.async_update_entry(
        entry, options={CONF_FIND_EXCLUDED: [f"{SWITCH}_0", f"{DIMMER}_0"]}
    )
    devices = entry.runtime_data.coordinator.devices
    device = devices.pop(SWITCH)
    flow = await _next(hass, await _open(hass, entry), {"next_step_id": "exclude"})
    assert flow["data_schema"]({}) == {"excluded": [f"{DIMMER}_0"]}
    devices[SWITCH] = device
    await _next(hass, flow, {"excluded": []})
    assert entry.options == {CONF_FIND_EXCLUDED: [f"{SWITCH}_0"]}


async def test_an_alarm_output_is_left_out_only_while_it_is_marked(
    hass: HomeAssistant, entry: ConfigEntry
) -> None:
    """Saving the list must not exclude it for good."""
    async_store_alarms(hass, entry, [f"{SWITCH}_0"])
    assert f"{SWITCH}_0" in _finder(entry).excluded
    flow = await _next(hass, await _open(hass, entry), {"next_step_id": "exclude"})
    shown = flow["data_schema"]({})["excluded"]
    await _next(hass, flow, {"excluded": [*shown, f"{DIMMER}_0"]})
    assert entry.options[CONF_FIND_EXCLUDED] == [f"{DIMMER}_0"]
    async_store_alarms(hass, entry, [])
    assert f"{SWITCH}_0" not in _finder(entry).excluded


async def test_an_alarm_output_marked_at_another_gateway_is_not_switched(
    hass: HomeAssistant, entry: ConfigEntry, gateway: FakeGateway
) -> None:
    """Two gateways can know the same actuator; the user marks it once."""
    other = ConfigEntry(
        version=1,
        minor_version=1,
        domain=DOMAIN,
        title="Another gateway",
        data={},
        source="user",
        options={CONF_ALARM_OUTPUTS: [f"{SWITCH}_0"]},
        unique_id="CC00CC00",
        discovery_keys=MappingProxyType({}),
        subentries_data=None,
        disabled_by=ConfigEntryDisabler.USER,
    )
    await hass.config_entries.async_add(other)
    finder = _finder(entry)
    gateway.requests.clear()

    assert f"{SWITCH}_0" in finder.excluded
    assert await finder.async_find(Output(SWITCH, 0)) is FindResult.EXCLUDED
    assert not [request for request in gateway.requests if request[0] == "PUT"]


async def test_an_actuator_excluded_while_choosing(
    hass: HomeAssistant, entry: ConfigEntry, actuators: Actuators
) -> None:
    flow = await _next(hass, await _open(hass, entry), {"next_step_id": "select"})
    hass.config_entries.async_update_entry(
        entry, options={CONF_FIND_EXCLUDED: [f"{SWITCH}_0"]}
    )
    flow = await _next(hass, flow, {"actuator": f"{SWITCH}_0"})
    assert flow["step_id"] == "select"
    assert flow["errors"] == {"actuator": "find_unsupported"}

    everything = [f"{DIMMER}_0", f"{SWITCH}_0", f"{DOUBLE}_0", f"{DOUBLE}_1"]
    hass.config_entries.async_update_entry(
        entry, options={CONF_FIND_EXCLUDED: everything}
    )
    flow = await _next(hass, await _open(hass, entry), {"next_step_id": "select"})
    assert flow["reason"] == "no_actuators"


async def test_equal_names_are_told_apart(
    hass: HomeAssistant, entry: ConfigEntry
) -> None:
    registry = dr.async_get(hass)
    for device_id in (SWITCH, DIMMER):
        device = registry.async_get_device_by_identifier(
            (DOMAIN, f"{EURID}_{device_id}"), entry.entry_id
        )
        assert device is not None
        registry.async_update_device(device.id, name_by_user="Lamp")
    flow = await _next(hass, await _open(hass, entry), {"next_step_id": "select"})
    (selector,) = flow["data_schema"].schema.values()
    labels = [option["label"] for option in selector.config["options"]]
    assert f"Lamp [{SWITCH}, 0]" in labels
    assert f"Lamp [{DIMMER}, 0]" in labels
    # The confirmation tells them apart as well.
    flow = await _next(hass, flow, {"actuator": f"{SWITCH}_0"})
    assert flow["description_placeholders"]["name"] == f"Lamp [{SWITCH}, 0]"


@pytest.mark.parametrize("step", ["user", "select", "exclude", "confirm", "done"])
async def test_every_step_needs_a_loaded_entry(
    hass: HomeAssistant, entry: ConfigEntry, step: str
) -> None:
    flow: dict[str, Any] = {}
    if step == "confirm":
        flow = await _confirm_form(hass, entry)
    elif step not in ("user", "done"):
        flow = await _next(hass, await _open(hass, entry), {"next_step_id": step})
    if step == "done":
        # The entry is unloaded while the search runs.
        flow = await _confirm_form(hass, entry)
        real = ActuatorFinder.async_find

        async def unloaded(finder: ActuatorFinder, output: Output) -> FindResult:
            result = await real(finder, output)
            entry._async_set_state(hass, ConfigEntryState.SETUP_RETRY, None)
            return result

        with patch.object(ActuatorFinder, "async_find", unloaded):
            flow = await _next(hass, flow, {})
        entry._async_set_state(hass, ConfigEntryState.LOADED, None)
        assert flow["reason"] == "entry_not_loaded"
        return
    # Unloading ends the open dialogs, so only the state is changed here.
    entry._async_set_state(hass, ConfigEntryState.SETUP_RETRY, None)
    try:
        if step == "user":
            flow = await _open(hass, entry)
        else:
            data = {
                "select": {"actuator": f"{SWITCH}_0"},
                "exclude": {"excluded": []},
                "confirm": {},
            }[step]
            flow = await _next(hass, flow, data)
    finally:
        entry._async_set_state(hass, ConfigEntryState.LOADED, None)
    assert flow["reason"] == "entry_not_loaded"


async def test_a_dimmer_keeps_the_brightness_it_had_before_the_search(
    entry: ConfigEntry, actuators: Actuators
) -> None:
    """The next time it is switched on, the search must not be what counts."""
    dimmer = entry.runtime_data.coordinator.get_device(DIMMER)
    assert dimmer is not None
    actuators.level[DIMMER, 0] = 0
    await actuators._report(DIMMER, 0)
    await wait_until(lambda: dimmer.channels[0].brightness == 0)
    before = dimmer.turn_on_brightness(0)
    assert before == 37
    await _finder(entry).async_find(Output(DIMMER, 0))
    assert dimmer.turn_on_brightness(0) == before


# ── from the card of a device ──────────────────────────────────────────────


async def test_the_page_finds_an_actuator(
    page: Any,  # noqa: F811
    entry: ConfigEntry,
    actuators: Actuators,
) -> None:
    """Exactly the output that was asked for is switched, and restored."""
    others = dict(actuators.level)
    async with page() as call:
        answer = await call(
            type=COMMAND_FIND, entry_id=entry.entry_id, device_id=DOUBLE, channel=1
        )
    assert answer["result"] == {"result": "found"}
    assert actuators.commands == ["on", "off"]
    assert {sent[:2] for sent in actuators.sent} == {(DOUBLE, 1)}
    assert actuators.level == others


async def test_the_page_never_switches_what_must_not_be_searched(
    hass: HomeAssistant,
    page: Any,  # noqa: F811
    entry: ConfigEntry,
    actuators: Actuators,
) -> None:
    """Alarms, excluded and unsuitable devices are refused, whatever is sent."""
    async_store_alarms(hass, entry, {Output(DOUBLE, 1).key})
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, CONF_FIND_EXCLUDED: [Output(SWITCH, 0).key]}
    )
    await hass.async_block_till_done()
    actuators.sent.clear()
    async with page() as call:
        listed = await call(type=CHECK)
        devices = {
            device["device_id"]: device["find_outputs"]
            for device in listed["result"]["gateways"][0]["devices"]
        }
        assert devices[SWITCH] == devices[BLIND] == []
        assert [output["channel"] for output in devices[DOUBLE]] == [0]
        assert devices[DOUBLE][0]["name"]
        assert devices[DIMMER] == [{"channel": 0, "name": ""}]

        results = []
        for device_id, channel in ((SWITCH, 0), (DOUBLE, 1), (BLIND, 0), (DIMMER, 7)):
            answer = await call(
                type=COMMAND_FIND,
                entry_id=entry.entry_id,
                device_id=device_id,
                channel=channel,
            )
            results.append(answer["result"]["result"])
        for wrong in (
            {"entry_id": "other", "device_id": DIMMER, "channel": 0},
            {"entry_id": entry.entry_id, "device_id": "0BADBAD0", "channel": 0},
        ):
            answer = await call(type=COMMAND_FIND, **wrong)
            assert answer["error"]["code"] == "not_found"
        answer = await call(
            type=COMMAND_FIND, entry_id=entry.entry_id, device_id=DIMMER, channel=-1
        )
        assert answer["error"]["code"] == "invalid_format"
    assert results == [
        "find_excluded",
        "find_excluded",
        "find_unsupported",
        "find_unsupported",
    ]
    assert actuators.sent == []


async def test_only_administrators_find_from_the_page(
    hass: HomeAssistant,
    page: Any,  # noqa: F811
    entry: ConfigEntry,
    actuators: Actuators,
) -> None:
    await hass.auth.async_create_user("Owner", group_ids=["system-admin"])
    user: User = await hass.auth.async_create_user("User", group_ids=["system-users"])
    async with page(user) as call:
        answer = await call(
            type=COMMAND_FIND, entry_id=entry.entry_id, device_id=SWITCH, channel=0
        )
    assert answer["error"]["code"] == "unauthorized"
    assert actuators.sent == []


def test_an_unknown_device_has_no_outputs_to_find(entry: ConfigEntry) -> None:
    assert _finder(entry).available_channels("0BADBAD0") == []


def test_the_page_has_a_text_for_every_result() -> None:
    script = CHECK_FILE.read_text(encoding="utf-8")
    for result in FindResult:
        assert len(re.findall(rf"\b{result.value}: [\"`{{(]", script)) >= 2, result


def test_the_question_waits_for_the_open_card() -> None:
    """While the card is closed nothing in it takes the focus or comes into sight."""
    script = CHECK_FILE.read_text(encoding="utf-8")
    opened = script.split('card.addEventListener("toggle"', 1)[1].split("});", 1)[0]
    assert "if (card.open && asks) this._askToFind(key);" in opened
    assert "asks = this._filter === FIND && !card.open" in script
    assert script.count("this._askToFind(key)") == 3
