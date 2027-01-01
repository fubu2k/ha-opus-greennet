"""What keeps people and blinds safe does not wait behind other commands."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from homeassistant.core import HomeAssistant

from custom_components.opus_greennet.gateway.commands import command_urgency
from tests.fake_gateway import EURID, FakeGateway, device_object
from tests.ha_helpers import setup_bridge, wait_for_entity, wait_until

BLINDS = [f"0511B0{number:02X}" for number in range(12)]


def _sent(gateway: FakeGateway) -> list[tuple[str, dict[str, str]]]:
    """Return the commands in the order the gateway got them."""
    return [
        (
            path.split("/")[2],
            {item["key"]: item["value"] for item in body["state"]["functions"]},
        )
        for method, path, body in gateway.requests
        if method == "PUT"
    ]


@pytest.fixture
async def blinds(hass: HomeAssistant, gateway: FakeGateway) -> list[str]:
    """Return the blinds of a gateway that takes its time for every command."""
    gateway.devices = [
        device_object(
            blind,
            "D2-05-00",
            states=[
                {"key": "position", "value": "0"},
                {"key": "lockingMode", "value": "unblock"},
            ],
        )
        for blind in BLINDS
    ]
    for blind in BLINDS:
        gateway.delays[f"/devices/{blind}/state"] = 0.03
    await setup_bridge(hass, gateway)
    return [await wait_for_entity(hass, "cover", f"{EURID}_{one}") for one in BLINDS]


def _call(hass: HomeAssistant, service: str, target: Any) -> asyncio.Task[Any]:
    return asyncio.ensure_future(
        hass.services.async_call("cover", service, {"entity_id": target}, blocking=True)
    )


async def test_a_stop_goes_before_commands_for_other_blinds(
    hass: HomeAssistant, gateway: FakeGateway, blinds: list[str]
) -> None:
    gateway.requests.clear()
    everything = _call(hass, "close_cover", blinds)
    await wait_until(lambda: len(_sent(gateway)) >= 2)
    sent = len(_sent(gateway))
    await _call(hass, "stop_cover", blinds[0])
    await everything

    commands = _sent(gateway)
    # At most the one in flight and the next one went first.
    assert commands.index((BLINDS[0], {"stop": "true"})) <= sent + 1
    assert len(commands) == len(BLINDS) + 1


async def test_opening_goes_before_closing_others_but_after_a_stop(
    hass: HomeAssistant, gateway: FakeGateway, blinds: list[str]
) -> None:
    gateway.requests.clear()
    closing = _call(hass, "close_cover", blinds[:8])
    await wait_until(lambda: len(_sent(gateway)) >= 1)
    opening = _call(hass, "open_cover", blinds[8:])
    await asyncio.sleep(0)
    stop = _call(hass, "stop_cover", blinds[0])
    await asyncio.gather(closing, opening, stop)

    commands = _sent(gateway)
    opened = [commands.index((blind, {"position": "0"})) for blind in BLINDS[8:]]
    assert commands.index((BLINDS[0], {"stop": "true"})) < min(opened)
    # Nothing was left to open when the other blinds closed.
    assert max(opened) < len(commands) - 1
    assert max(opened) - min(opened) == len(opened) - 1


@pytest.mark.parametrize(
    ("functions", "urgency"),
    [
        ([{"key": "stop", "value": "true"}], 2),
        ([{"key": "channel", "value": "1"}, {"key": "stop", "value": "true"}], 2),
        ([{"key": "position", "value": "0"}], 1),
        ([{"key": "lockingMode", "value": "block"}], 1),
        ([{"key": "lockingMode", "value": "unblock"}], 0),
        ([{"key": "position", "value": "100"}], 0),
        ([{"key": "channel", "value": "0"}, {"key": "switch", "value": "on"}], 0),
    ],
)
def test_what_is_urgent(functions: list[dict[str, str]], urgency: int) -> None:
    assert command_urgency(functions) == urgency
