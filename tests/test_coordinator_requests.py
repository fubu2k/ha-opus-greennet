"""Coordinator requests: queueing, acknowledgements and error mapping."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Coroutine
from unittest.mock import AsyncMock

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from custom_components.opus_greennet.api import OpusResponseError
from custom_components.opus_greennet.const import DOMAIN
from custom_components.opus_greennet.coordinator import (
    SUPERSEDED,
    CommandDelivery,
    OpusGreenNetCoordinator,
)
from tests.fake_gateway import FakeGateway, device_object, telegram
from tests.ha_helpers import setup_bridge, wait_until

SWITCH = "050BF714"
TWO_CHANNEL = "0507BF73"


@pytest.fixture
async def coordinator(
    hass: HomeAssistant, gateway: FakeGateway
) -> OpusGreenNetCoordinator:
    gateway.devices = [
        device_object(SWITCH, "D2-01-01", states=[{"key": "switch", "value": "off"}]),
        device_object(TWO_CHANNEL, "D2-01-11"),
    ]
    entry = await setup_bridge(hass, gateway)
    return entry.runtime_data.coordinator


def _puts(gateway: FakeGateway) -> list[tuple[str, list[dict]]]:
    return [
        (path, body["state"]["functions"])
        for method, path, body in gateway.requests
        if method == "PUT" and path.endswith("/state")
    ]


async def test_commands_overtake_queued_queries(
    gateway: FakeGateway, coordinator: OpusGreenNetCoordinator
) -> None:
    release = asyncio.Event()

    async def hold_first_put(method: str, path: str, body: object) -> None:
        if method == "PUT" and not release.is_set():
            await release.wait()

    gateway.on_request = hold_first_put
    first = asyncio.create_task(coordinator.async_turn_on(SWITCH))
    await wait_until(lambda: len(_puts(gateway)) == 1)
    background = asyncio.create_task(
        coordinator.async_query_device_status(SWITCH, background=True)
    )
    query = asyncio.create_task(coordinator.async_query_device_status(SWITCH))
    command = asyncio.create_task(coordinator.async_turn_off(SWITCH))
    await asyncio.sleep(0.05)
    release.set()
    await asyncio.gather(first, background, query, command)
    assert [functions for _, functions in _puts(gateway)] == [
        [{"key": "switch", "value": "on"}],
        [{"key": "switch", "value": "off"}],
        [{"key": "query", "value": "status"}],
        [{"key": "query", "value": "status"}],
    ]


async def test_multichannel_commands_name_their_channel(
    gateway: FakeGateway, coordinator: OpusGreenNetCoordinator
) -> None:
    await coordinator.async_turn_on(TWO_CHANNEL, 0)
    await coordinator.async_set_cover_position(SWITCH, 40)
    await coordinator.async_set_cover_tilt(SWITCH, 30, channel=1)
    await coordinator.async_set_climate_setpoint(SWITCH, 21.5)
    await coordinator.async_set_climate_mode(SWITCH, "off")
    assert _puts(gateway) == [
        (
            f"/devices/{TWO_CHANNEL}/state",
            [{"key": "channel", "value": "0"}, {"key": "switch", "value": "on"}],
        ),
        (f"/devices/{SWITCH}/state", [{"key": "position", "value": "40"}]),
        (
            f"/devices/{SWITCH}/state",
            [{"key": "channel", "value": "1"}, {"key": "angle", "value": "30"}],
        ),
        (f"/devices/{SWITCH}/state", [{"key": "temperatureSetpoint", "value": "21.5"}]),
        (f"/devices/{SWITCH}/state", [{"key": "heaterMode", "value": "off"}]),
    ]


async def test_rejected_command_is_reported_and_cleared_by_success(
    gateway: FakeGateway, coordinator: OpusGreenNetCoordinator
) -> None:
    gateway.status[f"/devices/{SWITCH}/state"] = 400
    with pytest.raises(HomeAssistantError) as err:
        await coordinator.async_turn_on(SWITCH)
    assert err.value.translation_key == "request_rejected"
    assert err.value.translation_placeholders["reason"] == "status 400: forced failure"
    assert coordinator.devices[SWITCH].last_command_error == (
        "status 400: forced failure"
    )

    del gateway.status[f"/devices/{SWITCH}/state"]
    await coordinator.async_turn_on(SWITCH)
    assert coordinator.devices[SWITCH].last_command_error is None


async def test_command_timeout_reports_unknown_outcome(
    gateway: FakeGateway,
    coordinator: OpusGreenNetCoordinator,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    gateway.delays[f"/devices/{SWITCH}/state"] = 1
    original = coordinator.client.async_put

    async def short_put(path, body, *, timeout=0.05):
        return await original(path, body, timeout=0.05)

    monkeypatch.setattr(coordinator.client, "async_put", short_put)
    with pytest.raises(HomeAssistantError) as err:
        await coordinator.async_query_device_status(SWITCH)
    assert err.value.translation_key == "request_timeout"
    assert "did not acknowledge a status query" in caplog.text


async def test_unreachable_gateway_fails_fast(
    gateway: FakeGateway, coordinator: OpusGreenNetCoordinator
) -> None:
    await gateway.stop()
    await wait_until(lambda: not coordinator.available)
    with pytest.raises(HomeAssistantError) as err:
        await coordinator.async_turn_on(SWITCH)
    assert err.value.translation_key == "gateway_unavailable"


async def test_connection_error_during_request(
    gateway: FakeGateway, coordinator: OpusGreenNetCoordinator
) -> None:
    async def drop(method: str, path: str, body: object) -> None:
        if method == "PUT":
            raise ConnectionResetError

    gateway.on_request = drop
    with pytest.raises(HomeAssistantError) as err:
        await coordinator.async_turn_on(SWITCH)
    assert err.value.translation_key in ("gateway_unavailable", "request_rejected")


async def test_rejected_credentials_start_reauth(
    hass: HomeAssistant, gateway: FakeGateway, coordinator: OpusGreenNetCoordinator
) -> None:
    gateway.accept_auth = False
    with pytest.raises(HomeAssistantError) as err:
        await coordinator.async_turn_on(SWITCH)
    assert err.value.translation_key == "request_rejected"
    assert not coordinator.available
    await hass.async_block_till_done()
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [flow["context"]["source"] for flow in flows] == ["reauth"]


async def test_superseded_background_check_is_not_sent(
    gateway: FakeGateway, coordinator: OpusGreenNetCoordinator
) -> None:
    with pytest.raises(HomeAssistantError) as err:
        await coordinator.async_query_device_status(
            SWITCH, background=True, still_needed=lambda: False
        )
    assert err.value.translation_placeholders["reason"] == SUPERSEDED
    assert _puts(gateway) == []


async def _queue_behind_a_command(
    gateway: FakeGateway, *requests: Coroutine[object, object, object]
) -> tuple[asyncio.Event, list[asyncio.Task[object]]]:
    """Start the first request, hold it at the gateway and queue the others."""
    release = asyncio.Event()

    async def hold(method: str, path: str, body: object) -> None:
        if method == "PUT" and not release.is_set():
            await release.wait()

    gateway.on_request = hold
    tasks = [asyncio.create_task(requests[0])]
    await wait_until(lambda: len(_puts(gateway)) == 1)
    tasks += [asyncio.create_task(request) for request in requests[1:]]
    await asyncio.sleep(0.05)
    return release, tasks


def _queries(gateway: FakeGateway) -> list[tuple[str, str]]:
    """Return device path and channel of every status query sent."""
    return [
        (path, functions[0]["value"] if len(functions) > 1 else "0")
        for path, functions in _puts(gateway)
        if functions[-1]["key"] == "query"
    ]


async def test_waiting_status_query_actions_are_sent_once_per_channel(
    hass: HomeAssistant, gateway: FakeGateway, coordinator: OpusGreenNetCoordinator
) -> None:
    def action(device_id: str, channel: int) -> Coroutine[object, object, object]:
        return hass.services.async_call(
            DOMAIN,
            "query_device_status",
            {"device_id": device_id, "channel": channel},
            blocking=True,
        )

    release, tasks = await _queue_behind_a_command(
        gateway,
        coordinator.async_turn_on(SWITCH),
        *(action(SWITCH, 0) for _ in range(5)),
        *(action(TWO_CHANNEL, channel) for channel in (0, 1, 0, 1)),
    )
    assert coordinator._radio_queue.queue_depth == 9
    release.set()
    await asyncio.gather(*tasks)
    assert _queries(gateway) == [
        (f"/devices/{SWITCH}/state", "0"),
        (f"/devices/{TWO_CHANNEL}/state", "0"),
        (f"/devices/{TWO_CHANNEL}/state", "1"),
    ]


async def test_status_query_requested_after_sending_is_sent_itself(
    gateway: FakeGateway, coordinator: OpusGreenNetCoordinator
) -> None:
    """The device may have changed since the query in flight was sent."""
    release, tasks = await _queue_behind_a_command(
        gateway, *(coordinator.async_query_device_status(SWITCH) for _ in range(4))
    )
    release.set()
    await asyncio.gather(*tasks)
    assert len(_queries(gateway)) == 2
    await coordinator.async_query_device_status(SWITCH)
    assert len(_queries(gateway)) == 3


@pytest.mark.parametrize("message", ["forced failure", SUPERSEDED])
async def test_waiting_status_queries_share_the_error(
    gateway: FakeGateway,
    coordinator: OpusGreenNetCoordinator,
    monkeypatch: pytest.MonkeyPatch,
    message: str,
) -> None:
    release, tasks = await _queue_behind_a_command(
        gateway,
        coordinator.async_turn_on(TWO_CHANNEL),
        *(coordinator.async_query_device_status(SWITCH) for _ in range(3)),
    )
    put = AsyncMock(side_effect=OpusResponseError(message, 400))
    monkeypatch.setattr(coordinator.client, "async_put", put)
    release.set()
    _, *errors = await asyncio.gather(*tasks, return_exceptions=True)
    assert [type(error) for error in errors] == [HomeAssistantError] * 3
    assert {error.translation_key for error in errors} == {"request_rejected"}
    assert [error.translation_placeholders for error in errors] == [
        {"device_id": SWITCH, "reason": message}
    ] * 3
    put.assert_awaited_once()

    # The error belongs to the queries that waited; the next one is sent.
    put.side_effect = None
    put.return_value = {"header": {"httpStatus": 200}}
    await coordinator.async_query_device_status(SWITCH)
    assert put.await_count == 2


@pytest.mark.parametrize("in_flight", [False, True])
async def test_cancelled_status_query_does_not_take_the_others_along(
    gateway: FakeGateway, coordinator: OpusGreenNetCoordinator, in_flight: bool
) -> None:
    first = [] if in_flight else [coordinator.async_turn_on(TWO_CHANNEL)]
    release, tasks = await _queue_behind_a_command(
        gateway,
        *first,
        *(coordinator.async_query_device_status(SWITCH) for _ in range(3)),
    )
    cancelled = tasks[len(first)]
    cancelled.cancel()
    await asyncio.sleep(0.01)
    release.set()
    results = await asyncio.wait_for(
        asyncio.gather(*tasks, return_exceptions=True), timeout=5
    )
    assert isinstance(results.pop(len(first)), asyncio.CancelledError)
    assert set(results) == {CommandDelivery.SENT}
    # In flight, the outcome of the cancelled query is unknown: one more.
    assert len(_queries(gateway)) == (2 if in_flight else 1)
    assert not coordinator._radio_queue.locked()


async def test_status_query_cancelled_while_sending_is_not_shared(
    gateway: FakeGateway, coordinator: OpusGreenNetCoordinator
) -> None:
    """Its outcome is unknown, so the next query that waited is sent."""
    release, tasks = await _queue_behind_a_command(
        gateway,
        coordinator.async_turn_on(TWO_CHANNEL),
        *(coordinator.async_query_device_status(SWITCH) for _ in range(3)),
    )
    answer = asyncio.Event()

    async def hold(method: str, path: str, body: object) -> None:
        if method == "PUT":
            await answer.wait()

    gateway.on_request = hold
    release.set()
    await wait_until(lambda: len(_queries(gateway)) == 1)
    tasks[1].cancel()
    await asyncio.sleep(0.01)
    answer.set()
    results = await asyncio.wait_for(
        asyncio.gather(*tasks, return_exceptions=True), timeout=5
    )
    assert isinstance(results[1], asyncio.CancelledError)
    assert results[2:] == [CommandDelivery.SENT] * 2
    assert len(_queries(gateway)) == 2


async def test_background_check_is_not_shared_with_requested_queries(
    gateway: FakeGateway, coordinator: OpusGreenNetCoordinator
) -> None:
    release, tasks = await _queue_behind_a_command(
        gateway,
        coordinator.async_turn_on(SWITCH),
        coordinator.async_query_device_status(
            SWITCH, background=True, still_needed=lambda: True
        ),
        coordinator.async_query_device_status(SWITCH),
        coordinator.async_query_device_status(SWITCH),
    )
    release.set()
    await asyncio.gather(*tasks)
    assert len(_queries(gateway)) == 2


async def test_forgotten_device_leaves_no_status_query_behind(
    gateway: FakeGateway, coordinator: OpusGreenNetCoordinator
) -> None:
    await coordinator.async_query_device_status(SWITCH)
    await coordinator.async_query_device_status(TWO_CHANNEL, 1)
    coordinator.async_forget_device(SWITCH)
    assert list(coordinator._status_queries) == [(TWO_CHANNEL, 1)]


async def test_forgotten_device_drops_queued_request(
    gateway: FakeGateway, coordinator: OpusGreenNetCoordinator
) -> None:
    release = asyncio.Event()

    async def hold(method: str, path: str, body: object) -> None:
        if method == "PUT" and not release.is_set():
            await release.wait()

    gateway.on_request = hold
    first = asyncio.create_task(coordinator.async_turn_on(TWO_CHANNEL, 1))
    await wait_until(lambda: len(_puts(gateway)) == 1)
    queued = asyncio.create_task(coordinator.async_turn_on(SWITCH))
    await asyncio.sleep(0.01)
    coordinator.async_forget_device(SWITCH)
    release.set()
    await first
    with pytest.raises(HomeAssistantError) as err:
        await queued
    assert err.value.translation_key == "request_cancelled"
    assert len(_puts(gateway)) == 1


async def test_device_forgotten_while_request_in_flight(
    gateway: FakeGateway, coordinator: OpusGreenNetCoordinator
) -> None:
    release = asyncio.Event()

    async def hold(method: str, path: str, body: object) -> None:
        if method == "PUT":
            await release.wait()

    gateway.on_request = hold
    task = asyncio.create_task(coordinator.async_turn_on(SWITCH))
    await wait_until(lambda: len(_puts(gateway)) == 1)
    coordinator.async_forget_device(SWITCH)
    release.set()
    with pytest.raises(HomeAssistantError) as err:
        await task
    assert err.value.translation_key == "request_cancelled"


async def test_queue_wait_is_logged(
    gateway: FakeGateway,
    coordinator: OpusGreenNetCoordinator,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    clock = iter([0.0, 5.0])
    monkeypatch.setattr(
        "custom_components.opus_greennet.coordinator.monotonic",
        lambda: next(clock, 10.0),
    )
    with caplog.at_level(logging.DEBUG):
        await coordinator.async_turn_on(SWITCH)
    assert "waited 5.00s in the queue" in caplog.text


async def test_own_outbound_echo_is_ignored_while_acknowledging(
    gateway: FakeGateway, coordinator: OpusGreenNetCoordinator
) -> None:
    async def echo(method: str, path: str, body: object) -> None:
        if method == "PUT":
            await gateway.push(
                telegram(SWITCH, [{"key": "switch", "value": "on"}], direction="to")
            )

    gateway.on_request = echo
    await coordinator.async_turn_on(SWITCH)
    # The entity applies its own estimate; the echo changed nothing.
    assert coordinator.devices[SWITCH].channels[0].is_on is False


async def test_own_echo_after_the_acknowledgement_is_ignored(
    gateway: FakeGateway,
    coordinator: OpusGreenNetCoordinator,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The gateway's echo can arrive after the PUT answer (seen on hardware)."""
    await coordinator.async_turn_on(SWITCH)
    await gateway.push(
        telegram(SWITCH, [{"key": "switch", "value": "on"}], direction="to")
    )
    assert coordinator.devices[SWITCH].channels[0].is_on is False

    # A different target, or the same one after the echo window, is a
    # foreign command again.
    await gateway.push(
        telegram(SWITCH, [{"key": "switch", "value": "off"}], direction="to")
    )
    assert coordinator.devices[SWITCH].channels[0].is_on is False
    monkeypatch.setattr(
        "custom_components.opus_greennet.coordinator.OWN_COMMAND_ECHO_SECONDS", 0
    )
    await coordinator.async_turn_off(SWITCH)
    await gateway.push(
        telegram(SWITCH, [{"key": "switch", "value": "on"}], direction="to")
    )
    assert coordinator.devices[SWITCH].channels[0].is_on is True


async def test_recom_services(
    gateway: FakeGateway, coordinator: OpusGreenNetCoordinator
) -> None:
    configuration = await coordinator.async_get_device_configuration(SWITCH)
    assert configuration["configuration"]["deviceId"] == SWITCH
    parameters = await coordinator.async_get_device_parameters(SWITCH)
    assert parameters["parameters"] == []
    await coordinator.async_set_device_configuration(
        SWITCH, {"configuration": {"parameters": [{"key": "timer", "value": 60}]}}
    )
    assert gateway.requests[-1] == (
        "PUT",
        f"/devices/{SWITCH}/configuration",
        {"configuration": {"parameters": [{"key": "timer", "value": 60}]}},
    )
    gateway.status[f"/devices/{SWITCH}/parameters"] = 500
    with pytest.raises(HomeAssistantError) as err:
        await coordinator.async_get_device_parameters(SWITCH)
    assert err.value.translation_key == "request_rejected"
