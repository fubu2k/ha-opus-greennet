"""What the coordinator gives its parts, where no other test would notice."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from custom_components.opus_greennet.api import (
    PRIORITY_BACKGROUND,
    OpusAuthError,
    OpusConnectionError,
)
from custom_components.opus_greennet.const import DOMAIN
from custom_components.opus_greennet.coordinator import (
    SIGNAL_DEVICE_STATE_UPDATE,
    CoverRun,
    OpusGreenNetCoordinator,
)
from custom_components.opus_greennet.gateway import connection
from custom_components.opus_greennet.last_change import ChangeSource, ChangeTracker
from custom_components.opus_greennet.usage import UsageCounter
from tests.fake_gateway import EURID, FakeGateway, device_object, telegram
from tests.ha_helpers import setup_bridge, wait_until

DEVICE = "DEV1"
CONFIGURATION = f"/devices/{DEVICE}/configuration"
LINKS = f"/devices/{DEVICE}/linkTables"
STATE = f"/devices/{DEVICE}/state"


async def _coordinator(
    hass: HomeAssistant, gateway: FakeGateway, version: str = "2.1.002"
) -> OpusGreenNetCoordinator:
    gateway.system_info["version"] = version
    gateway.devices = [
        device_object(DEVICE, "D2-01-01", states=[{"key": "switch", "value": "off"}])
    ]
    entry = await setup_bridge(hass, gateway)
    return entry.runtime_data.coordinator


@pytest.mark.parametrize(
    ("version", "fields"),
    [
        ("OPUS-IQ-DOT v1.21.30", {"deviceId": DEVICE, "friendlyId": "Lamp"}),
        ("2.1.002", {"friendlyId": "Lamp"}),
    ],
)
async def test_the_settings_know_the_firmware(
    hass: HomeAssistant, gateway: FakeGateway, version: str, fields: dict[str, Any]
) -> None:
    coordinator = await _coordinator(hass, gateway, version)
    await coordinator.async_rename_gateway_device(DEVICE, "Lamp")
    assert gateway.requests_to("POST", f"/devices/{DEVICE}") == [{"device": fields}]


async def test_links_that_were_read_are_shown(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    coordinator = await _coordinator(hass, gateway)
    gateway.responses[LINKS] = {
        "header": {"httpStatus": 200},
        "linkTables": {"inbound": [{"deviceId": "WALL1"}]},
    }
    shown: list[object] = []
    unsubscribe = async_dispatcher_connect(
        hass, f"{SIGNAL_DEVICE_STATE_UPDATE}_{EURID}_{DEVICE}", shown.append
    )
    await coordinator.async_get_device_link_tables(DEVICE)
    await hass.async_block_till_done()
    unsubscribe()
    assert shown == [coordinator.devices[DEVICE]]


async def test_a_device_that_comes_back_can_be_read_again(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """The read of the removed device does not count for the new one."""
    coordinator = await _coordinator(hass, gateway)
    release = asyncio.Event()

    async def hold(method: str, path: str, body: Any) -> None:
        if (method, path) == ("GET", CONFIGURATION):
            await release.wait()

    gateway.on_request = hold
    first = asyncio.ensure_future(coordinator.async_reread_device_settings(DEVICE))
    await wait_until(lambda: len(gateway.requests_to("GET", CONFIGURATION)) == 1)
    device = coordinator.devices[DEVICE]
    coordinator.async_forget_device(DEVICE)
    coordinator.devices[DEVICE] = device

    second = asyncio.ensure_future(coordinator.async_reread_device_settings(DEVICE))
    await asyncio.sleep(0)
    release.set()
    await asyncio.gather(first, second, return_exceptions=True)
    assert len(gateway.requests_to("GET", CONFIGURATION)) == 2


async def test_a_new_stream_counts_as_a_gap(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """A report may have been missed: a run is not timed, no press remembered."""
    coordinator = await _coordinator(hass, gateway)
    run = CoverRun(0, 100, None, 0.0)
    coordinator._cover_runs._running[(DEVICE, 0)] = run
    with patch.object(ChangeTracker, "connected") as connected:
        await gateway.close_streams()
        await wait_until(lambda: coordinator.stream_connects == 2)
    assert run.queried
    assert coordinator.stream_limit_rejections == 0
    connected.assert_called_once()


async def test_an_own_status_query_makes_the_run_time_unusable(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """A moving motor may answer with its target long before it arrives."""
    coordinator = await _coordinator(hass, gateway)
    run = CoverRun(0, 100, None, 0.0)
    coordinator._cover_runs._running[(DEVICE, 0)] = run
    await coordinator.async_query_device_status(DEVICE)
    assert run.queried


async def test_a_report_in_a_device_document_is_counted(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """Such a report is no telegram, and it is no state out of a list either."""
    coordinator = await _coordinator(hass, gateway)
    states = [{"key": "switch", "value": "on"}]
    document = {
        "header": {"content": "device"},
        "device": device_object(DEVICE, "D2-01-01", states=states),
    }
    with patch.object(UsageCounter, "reported") as reported:
        await gateway.push(document)
        await wait_until(lambda: coordinator.devices[DEVICE].channels[0].is_on)
    counted = [call.kwargs for call in reported.call_args_list]
    assert {"telegram": False, "listed": False} in [
        {key: kwargs[key] for key in ("telegram", "listed")} for kwargs in counted
    ]


@pytest.mark.parametrize("option", ["background", "urgent"])
async def test_a_request_keeps_its_place_in_the_queue(
    hass: HomeAssistant, gateway: FakeGateway, option: str
) -> None:
    """Whoever sends functions of their own says how much the request may wait."""
    coordinator = await _coordinator(hass, gateway)
    query = [{"key": "query", "value": "status"}]
    with patch.object(coordinator._commands, "async_send_command") as send:
        await coordinator.async_send_command(DEVICE, query, **{option: True})
    expected = {"background": False, "urgent": False, "still_needed": None}
    send.assert_awaited_once_with(DEVICE, query, **expected | {option: True})


async def test_the_gateway_is_asked_again_and_again(
    hass: HomeAssistant, gateway: FakeGateway, monkeypatch: pytest.MonkeyPatch
) -> None:
    interval = timedelta(seconds=0.05)
    monkeypatch.setattr(connection, "GATEWAY_HEALTH_INTERVAL", interval)
    await _coordinator(hass, gateway)
    # The first one belongs to the setup.
    await wait_until(lambda: len(gateway.requests_to("GET", "/system/uptime")) > 2)


async def test_another_gateway_at_the_address_is_an_outage(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    coordinator = await _coordinator(hass, gateway)
    # As after a setup without an uptime endpoint.
    coordinator._connection._probe_system_info = True
    gateway.system_info["eurid"] = "AABB0022"
    await coordinator._connection._async_probe()
    await coordinator._connection._async_probe()
    assert not coordinator.available


async def test_the_gateway_is_not_named_when_its_products_cannot_be_read(
    hass: HomeAssistant, gateway: FakeGateway, caplog: pytest.LogCaptureFixture
) -> None:
    coordinator = await _coordinator(hass, gateway)
    caplog.set_level(logging.DEBUG, "custom_components.opus_greennet")
    caplog.clear()
    refused = OpusConnectionError(f"no route to {EURID}")
    with patch.object(coordinator.client, "async_get", side_effect=refused):
        assert not await coordinator._catalog.async_load_product_names()
    assert "product names" in caplog.text
    assert EURID not in caplog.text


async def test_a_device_that_is_back_did_nothing_before(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    coordinator = await _coordinator(hass, gateway)
    await coordinator.async_turn_on(DEVICE)
    states = [{"key": "switch", "value": "on"}]
    await gateway.push(telegram(DEVICE, states))
    await wait_until(lambda: bool(coordinator.last_changes.changes))
    assert (DEVICE, 0) in coordinator.last_changes.changes

    coordinator._inventory.mark_deleted({"deviceId": DEVICE})
    await coordinator._inventory.async_read()
    assert not coordinator.device_deleted_on_gateway(DEVICE)
    assert (DEVICE, 0) not in coordinator.last_changes.changes


async def test_a_device_is_not_deleted_while_its_settings_are_written(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    coordinator = await _coordinator(hass, gateway)
    path = f"/devices/{DEVICE}"
    async with coordinator.setting_lock(DEVICE):
        deleting = asyncio.ensure_future(
            coordinator.async_delete_gateway_device(DEVICE)
        )
        await asyncio.sleep(0.05)
        assert not gateway.requests_to("DELETE", path)
    await asyncio.gather(deleting, return_exceptions=True)
    assert len(gateway.requests_to("DELETE", path)) == 1


type Change = Callable[[HomeAssistant, OpusGreenNetCoordinator], Awaitable[object]]

CHANGES: dict[str, Change] = {
    "parameter": lambda _, c: c.async_set_device_parameter(
        DEVICE, "autoOffTimer", 5, step=1
    ),
    "times": lambda _, c: c.async_set_blind_times(DEVICE, {"autoOffTimer": 5}),
    "repeater": lambda _, c: c.async_set_device_option(
        DEVICE, "repeaterState", "level1"
    ),
    "delete": lambda _, c: c.async_delete_gateway_device(DEVICE),
    "action": lambda hass, _: hass.services.async_call(
        DOMAIN,
        "set_device_configuration",
        {
            "device_id": DEVICE,
            "configuration": {
                "configuration": {"parameters": [{"key": "autoOffTimer", "value": 5}]}
            },
        },
        blocking=True,
    ),
}


@pytest.mark.parametrize("change", CHANGES.values(), ids=CHANGES)
@pytest.mark.parametrize("removed", ["in Home Assistant", "on the gateway"])
async def test_a_change_is_not_made_to_a_device_added_again_while_it_waited(
    hass: HomeAssistant, gateway: FakeGateway, change: Change, removed: str
) -> None:
    coordinator = await _coordinator(hass, gateway)
    listed = device_object(
        DEVICE,
        "D2-01-01",
        configuration={"parameters": [{"key": "autoOffTimer", "value": 0}]},
    )
    coordinator.async_show_listed_device(listed)
    changing = {"PUT", "POST", "DELETE"}

    async with coordinator.setting_lock(DEVICE):
        waiting = asyncio.ensure_future(change(hass, coordinator))
        await asyncio.sleep(0.05)
        assert not waiting.done()
        if removed == "on the gateway":
            coordinator._inventory.mark_deleted({"deviceId": DEVICE})
        else:
            coordinator.async_forget_device(DEVICE)
        coordinator.async_show_listed_device(listed)
        assert coordinator.get_device(DEVICE) is not None

    with pytest.raises(HomeAssistantError) as raised:
        await waiting
    assert raised.value.translation_key == "request_cancelled"
    assert not [request for request in gateway.requests if request[0] in changing]


@pytest.mark.parametrize("change", CHANGES.values(), ids=CHANGES)
async def test_a_change_that_waited_is_made_to_the_same_device(
    hass: HomeAssistant, gateway: FakeGateway, change: Change
) -> None:
    coordinator = await _coordinator(hass, gateway)
    async with coordinator.setting_lock(DEVICE):
        waiting = asyncio.ensure_future(change(hass, coordinator))
        await asyncio.sleep(0.05)
    await asyncio.gather(waiting, return_exceptions=True)
    assert len([r for r in gateway.requests if r[0] in {"PUT", "DELETE"}]) == 1


async def test_a_device_the_stream_told_of_is_not_created(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    coordinator = await _coordinator(hass, gateway)
    # The answer to the check is older than what the stream told.
    gateway.devices = []
    assert not await coordinator.async_add_device("label", "Lamp", DEVICE)
    assert not gateway.requests_to("POST", "/devices")


async def test_a_login_refused_while_adding_is_asked_for_again(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    coordinator = await _coordinator(hass, gateway)
    refused = OpusAuthError("401")
    with (
        patch.object(coordinator.client, "async_get", side_effect=refused),
        pytest.raises(OpusAuthError),
    ):
        await coordinator.async_add_device("label", "Lamp", "FEFCA41C")
    await hass.async_block_till_done()
    flows = hass.config_entries.flow.async_progress()
    assert [flow["context"]["source"] for flow in flows] == ["reauth"]


async def test_a_check_after_a_command_waits_behind_everything_else(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    coordinator = await _coordinator(hass, gateway)
    answer = {"header": {"httpStatus": 200}}
    with patch.object(
        coordinator._radio, "async_request", return_value=answer
    ) as request:
        await coordinator._feedback._query_status(DEVICE, 0, lambda: True)
    assert request.call_args.kwargs["priority"] == PRIORITY_BACKGROUND


async def test_a_query_from_elsewhere_is_counted_for_the_usage(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    coordinator = await _coordinator(hass, gateway)
    query = [{"key": "query", "value": "status"}]
    with patch.object(coordinator.usage, "queried") as queried:
        await gateway.push(telegram(DEVICE, query, direction="to"))
        await wait_until(lambda: queried.called)
    queried.assert_called_once_with(DEVICE, 0)


async def test_the_echo_of_a_command_that_has_no_answer_yet_is_ours(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    coordinator = await _coordinator(hass, gateway)
    release = asyncio.Event()
    on = [{"key": "switch", "value": "on"}]

    async def hold(method: str, path: str, body: Any) -> None:
        if method == "PUT":
            await release.wait()

    gateway.on_request = hold
    with patch.object(
        ChangeTracker, "commanded", wraps=coordinator.last_changes.commanded
    ) as commanded:
        turning_on = asyncio.ensure_future(coordinator.async_turn_on(DEVICE))
        await wait_until(
            lambda: bool(gateway.requests_to("PUT", f"/devices/{DEVICE}/state"))
        )
        await gateway.push(telegram(DEVICE, on, direction="to"))
        await gateway.push(telegram("OTHER", on))
        await wait_until(lambda: "OTHER" in coordinator._inventory._unknown)
        release.set()
        await turning_on
    assert [call.args[2] for call in commanded.call_args_list] == [
        ChangeSource.HOME_ASSISTANT
    ]
