"""Every command, as the simulated gateway receives it.

The expected requests were recorded before the commands moved out of the
coordinator. A command that arrives with other content, in another order or
more than once changed on the way.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any
from unittest.mock import MagicMock, patch

import aiohttp
import pytest
from homeassistant.exceptions import HomeAssistantError

from custom_components.opus_greennet.api import OpusGatewayClient
from custom_components.opus_greennet.coordinator import (
    CommandDelivery,
    OpusGreenNetCoordinator,
)
from custom_components.opus_greennet.enocean_device import EnOceanDevice
from custom_components.opus_greennet.gateway.commands import command_replaces
from custom_components.opus_greennet.last_change import ChangeSource, ChangeTracker
from tests.fake_gateway import FakeGateway, device_object

type Call = Callable[[OpusGreenNetCoordinator], Awaitable[Any]]

SWITCH, TWIN, DIMMER, BLIND, HANDLE, HEATING = (
    "SWITCH",
    "TWIN",
    "DIMMER",
    "BLIND",
    "HANDLE",
    "HEATING",
)
EEPS = {
    SWITCH: "D2-01-01",
    TWIN: "D2-01-12",
    DIMMER: "D2-01-03",
    BLIND: "D2-05-00",
    HANDLE: "D2-06-40",
    HEATING: "D2-35-00",
}


def _put(device_id: str, *functions: tuple[str, str]) -> tuple[str, str, Any]:
    """Return the one request a command is allowed to cause."""
    return (
        "PUT",
        f"/devices/{device_id}/state",
        {"state": {"functions": [{"key": k, "value": v} for k, v in functions]}},
    )


COMMANDS: dict[str, tuple[Call, tuple[str, str, Any]]] = {
    "switch on": (
        lambda c: c.async_turn_on(SWITCH),
        _put(SWITCH, ("switch", "on")),
    ),
    "switch off": (
        lambda c: c.async_turn_off(SWITCH),
        _put(SWITCH, ("switch", "off")),
    ),
    "first output of two on": (
        lambda c: c.async_turn_on(TWIN),
        _put(TWIN, ("channel", "0"), ("switch", "on")),
    ),
    "second output of two on": (
        lambda c: c.async_turn_on(TWIN, 1),
        _put(TWIN, ("channel", "1"), ("switch", "on")),
    ),
    "second output of two off": (
        lambda c: c.async_turn_off(TWIN, 1),
        _put(TWIN, ("channel", "1"), ("switch", "off")),
    ),
    "dimmer on": (
        lambda c: c.async_turn_on(DIMMER, is_dimmable=True),
        _put(DIMMER, ("dimValue", "100"), ("rampingMode", "switch")),
    ),
    "dimmer to a brightness": (
        lambda c: c.async_turn_on(DIMMER, brightness=40, is_dimmable=True),
        _put(DIMMER, ("dimValue", "40"), ("rampingMode", "switch")),
    ),
    "dimmer to zero brightness": (
        lambda c: c.async_turn_on(DIMMER, brightness=0, is_dimmable=True),
        _put(DIMMER, ("dimValue", "0"), ("rampingMode", "switch")),
    ),
    "dimmer fading": (
        lambda c: c.async_turn_on(
            DIMMER, brightness=40, is_dimmable=True, transition=True
        ),
        _put(DIMMER, ("dimValue", "40"), ("rampingMode", "rampingTime1")),
    ),
    "dimmer off": (
        lambda c: c.async_turn_off(DIMMER, is_dimmable=True),
        _put(DIMMER, ("dimValue", "0"), ("rampingMode", "switch")),
    ),
    "one output by level": (
        lambda c: c.async_send_command(TWIN, c.output_command(TWIN, 1, True)),
        _put(TWIN, ("channel", "1"), ("switch", "on")),
    ),
    "dimmer output by level": (
        lambda c: c.async_send_command(DIMMER, c.output_command(DIMMER, 0, 30)),
        _put(DIMMER, ("dimValue", "30"), ("rampingMode", "switch")),
    ),
    "blind to a position": (
        lambda c: c.async_set_cover_position(BLIND, 60),
        _put(BLIND, ("position", "60")),
    ),
    "blind to position and angle by way of the top": (
        lambda c: c.async_set_cover_position(
            BLIND, 60, repositioning="firstUp", angle=20
        ),
        _put(BLIND, ("position", "60"), ("angle", "20"), ("repositioning", "firstUp")),
    ),
    "second blind of an actuator": (
        lambda c: c.async_set_cover_position(BLIND, 0, 1),
        _put(BLIND, ("channel", "1"), ("position", "0")),
    ),
    "blind slats": (
        lambda c: c.async_set_cover_tilt(BLIND, 35),
        _put(BLIND, ("angle", "35")),
    ),
    "blind stop": (
        lambda c: c.async_stop_cover(BLIND),
        _put(BLIND, ("stop", "true")),
    ),
    "blind blocked": (
        lambda c: c.async_set_cover_locking_mode(BLIND, "block"),
        _put(BLIND, ("lockingMode", "block")),
    ),
    "blind released": (
        lambda c: c.async_set_cover_locking_mode(BLIND, "unblock", 1),
        _put(BLIND, ("channel", "1"), ("lockingMode", "unblock")),
    ),
    "handle may unlock": (
        lambda c: c.async_set_handle_unlock(HANDLE, allowed=True),
        _put(HANDLE, ("unlock", "allowed")),
    ),
    "handle stays locked": (
        lambda c: c.async_set_handle_unlock(HANDLE, allowed=False),
        _put(HANDLE, ("unlock", "notAllowed")),
    ),
    "heating setpoint": (
        lambda c: c.async_set_climate_setpoint(HEATING, 21.5),
        _put(HEATING, ("temperatureSetpoint", "21.5")),
    ),
    "heating mode": (
        lambda c: c.async_set_climate_mode(HEATING, "auto"),
        _put(HEATING, ("heaterMode", "auto")),
    ),
    "status asked": (
        lambda c: c.async_query_device_status(SWITCH),
        _put(SWITCH, ("query", "status")),
    ),
    "status of the second output asked in the background": (
        lambda c: c.async_query_device_status(TWIN, 1, background=True),
        _put(TWIN, ("channel", "1"), ("query", "status")),
    ),
    "status asked ahead of the others": (
        lambda c: c.async_query_device_status(BLIND, urgent=True),
        _put(BLIND, ("query", "status")),
    ),
}


@pytest.fixture
async def coordinator(
    gateway: FakeGateway, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[OpusGreenNetCoordinator]:
    """Return a coordinator that reaches the simulated gateway and never waits."""
    monkeypatch.setattr(
        "custom_components.opus_greennet.gateway.feedback.async_call_later", MagicMock()
    )
    monkeypatch.setattr(
        "custom_components.opus_greennet.coordinator.async_dispatcher_send", MagicMock()
    )
    gateway.devices = [device_object(device_id, eep) for device_id, eep in EEPS.items()]
    gateway.devices.append(device_object("NOBODY", "D2-01-01"))
    async with aiohttp.ClientSession() as session:
        client = OpusGatewayClient(
            session, gateway.host, gateway.port, gateway.username, gateway.password
        )
        coordinator = OpusGreenNetCoordinator(MagicMock(), client, gateway.eurid)
        coordinator._connection._available = True  # noqa: SLF001
        for device_id, eep in EEPS.items():
            coordinator.devices[device_id] = EnOceanDevice(
                device_id, device_id.title(), [{"eep": eep}]
            )
        yield coordinator


@pytest.mark.parametrize("name", COMMANDS)
async def test_the_gateway_receives_the_command_as_before(
    coordinator: OpusGreenNetCoordinator, gateway: FakeGateway, name: str
) -> None:
    call, expected = COMMANDS[name]
    assert await call(coordinator) is CommandDelivery.SENT
    assert gateway.requests == [expected]


async def test_commands_arrive_in_the_order_given(
    coordinator: OpusGreenNetCoordinator, gateway: FakeGateway
) -> None:
    """One after the other, each once, nothing between them."""
    for call, _expected in COMMANDS.values():
        await call(coordinator)
    assert gateway.requests == [expected for _call, expected in COMMANDS.values()]


async def test_a_refused_command_is_sent_once_and_not_again(
    coordinator: OpusGreenNetCoordinator, gateway: FakeGateway
) -> None:
    gateway.status[f"/devices/{BLIND}/state"] = 500
    with pytest.raises(HomeAssistantError):
        await coordinator.async_set_cover_position(BLIND, 60)
    assert gateway.requests == [_put(BLIND, ("position", "60"))]


async def test_a_command_to_an_unknown_device_leaves_as_given(
    coordinator: OpusGreenNetCoordinator, gateway: FakeGateway
) -> None:
    """Without a device nothing is known: no channel count, no fading."""
    await coordinator.async_turn_on("NOBODY")
    await coordinator.async_turn_off("NOBODY", 2)
    await coordinator.async_turn_on("NOBODY", brightness=40, transition=True)
    assert gateway.requests == [
        _put("NOBODY", ("switch", "on")),
        _put("NOBODY", ("channel", "2"), ("switch", "off")),
        _put("NOBODY", ("dimValue", "40")),
    ]


async def test_a_failed_move_takes_the_checks_of_the_move_before_with_it(
    coordinator: OpusGreenNetCoordinator, gateway: FakeGateway
) -> None:
    """Its start ended the move before, so those checks would ask for nothing."""
    coordinator.devices[BLIND].local_travel_times = {0: 20.0}
    pending = coordinator._feedback._pending_reconciliation_queries  # noqa: SLF001
    await coordinator.async_set_cover_position(BLIND, 50)
    assert (BLIND, 0) in pending
    assert coordinator.cover_goals == {(BLIND, 0): 50}
    gateway.status[f"/devices/{BLIND}/state"] = 500
    with pytest.raises(HomeAssistantError):
        await coordinator.async_set_cover_position(BLIND, 80)
    assert (BLIND, 0) not in pending
    assert coordinator.cover_goals == {}


async def test_own_requests_are_counted_and_remembered(
    coordinator: OpusGreenNetCoordinator, gateway: FakeGateway
) -> None:
    """The commands write into the books the coordinator shows, not into own ones."""
    book, on = coordinator.last_changes, [{"key": "switch", "value": "on"}]
    with (
        patch.object(coordinator.usage, "queried") as counted,
        patch.object(ChangeTracker, "queried", autospec=True) as asked,
        patch.object(ChangeTracker, "commanded", autospec=True) as commanded,
        patch.object(ChangeTracker, "refused", autospec=True) as refused,
    ):
        await coordinator.async_query_device_status(TWIN, 1)
        counted.assert_called_once_with(TWIN, 1)
        assert asked.call_args.args[:3] == (book, TWIN, 1)
        commanded.assert_not_called()
        await coordinator.async_turn_on(SWITCH)
        assert commanded.call_args.args[:4] == (
            book,
            SWITCH,
            on,
            ChangeSource.HOME_ASSISTANT,
        )
        refused.assert_not_called()
        gateway.status[f"/devices/{SWITCH}/state"] = 400
        with pytest.raises(HomeAssistantError):
            await coordinator.async_turn_on(SWITCH)
        assert refused.call_args.args[:3] == (book, SWITCH, on)
        assert refused.call_args.args[3] == commanded.call_args.args[4]
    counted.assert_called_once()
    asked.assert_called_once()


async def test_the_journal_tells_queries_from_commands(
    coordinator: OpusGreenNetCoordinator,
) -> None:
    await coordinator.async_turn_on(SWITCH)
    await coordinator.async_query_device_status(SWITCH)
    kinds = [
        (entry["request"], entry.get("values")) for entry in coordinator.radio_journal()
    ]
    assert kinds == [
        ("command", {"switch": "on"}),
        ("status_query", {"query": "status"}),
    ]


@pytest.mark.parametrize(("status", "timed"), [(200, True), (201, False)])
async def test_a_run_is_only_timed_once_the_command_went_out(
    coordinator: OpusGreenNetCoordinator, gateway: FakeGateway, status: int, timed: bool
) -> None:
    """A command the gateway keeps for later has not started the motor."""
    blind = coordinator.devices[BLIND]
    blind.update_from_telegram({"functions": [{"key": "position", "value": "0"}]})
    gateway.responses[f"/devices/{BLIND}/state"] = {"header": {"httpStatus": status}}
    await coordinator.async_set_cover_position(BLIND, 80)
    assert bool(coordinator._cover_runs._running) is timed  # noqa: SLF001


def _functions(**values: str) -> list[dict[str, str]]:
    return [{"key": key, "value": value} for key, value in values.items()]


@pytest.mark.parametrize(
    ("newer", "older", "replaces"),
    [
        ({"switch": "off"}, {"switch": "on"}, True),
        ({"switch": "on"}, {"switch": "off"}, True),
        ({"switch": "on"}, {"dimValue": "40"}, False),
        ({"switch": "off"}, {"dimValue": "40", "rampingMode": "1"}, True),
        ({"dimValue": "40"}, {"switch": "on"}, True),
        # Only by one that sets the same; the slats would stay as they are.
        ({"position": "0"}, {"position": "100", "angle": "50"}, False),
        ({"position": "0"}, {"position": "100"}, True),
        ({"position": "30", "angle": "0"}, {"position": "100", "angle": "50"}, True),
        # Opening a blind is never dropped.
        ({"position": "100"}, {"position": "0"}, False),
        ({"position": "0"}, {"angle": "50"}, False),
        ({"angle": "0"}, {"angle": "50"}, True),
        ({"angle": "0"}, {"position": "50"}, False),
        ({"stop": "true"}, {"position": "50", "angle": "0"}, True),
        ({"stop": "true"}, {"lockingMode": "block"}, False),
        ({"position": "0"}, {"stop": "true"}, False),
        ({"position": "0"}, {"lockingMode": "unblock"}, False),
        ({"lockingMode": "block"}, {"lockingMode": "unblock"}, False),
        ({"unlock": "allowed"}, {"unlock": "notAllowed"}, False),
        ({"temperatureSetpoint": "21"}, {"temperatureSetpoint": "17"}, True),
        ({"temperatureSetpoint": "21"}, {"heaterMode": "off"}, False),
        ({"heaterMode": "off"}, {"heaterMode": "heating"}, True),
    ],
)
def test_what_a_newer_command_replaces(
    newer: dict[str, str], older: dict[str, str], replaces: bool
) -> None:
    channel = {"channel": "1"}
    assert (
        command_replaces(_functions(**channel, **newer), _functions(**channel, **older))
        is replaces
    )
