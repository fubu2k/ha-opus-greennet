"""What the coordinator gives its parts, where no other test would notice."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from custom_components.opus_greennet.coordinator import (
    SIGNAL_DEVICE_STATE_UPDATE,
    OpusGreenNetCoordinator,
)
from tests.fake_gateway import EURID, FakeGateway, device_object
from tests.ha_helpers import setup_bridge, wait_until

DEVICE = "DEV1"
CONFIGURATION = f"/devices/{DEVICE}/configuration"
LINKS = f"/devices/{DEVICE}/linkTables"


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
