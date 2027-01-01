"""The learn mode on its own, without a coordinator or a gateway."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from custom_components.opus_greennet.api import OpusAuthError
from custom_components.opus_greennet.gateway import learn_mode as module
from custom_components.opus_greennet.gateway.learn_mode import LearnMode

START = {"receiveMode": "learnMode"}
STOP = {"receiveMode": "normalMode"}


class Client:
    """Take the requests and answer them once ``free`` is set."""

    def __init__(self) -> None:
        self.sent: list[dict[str, str]] = []
        self.free = asyncio.Event()
        self.free.set()
        self.error: Exception | None = None

    async def async_post(self, path: str, body: dict[str, str]) -> dict[str, Any]:
        assert path == module.RECEIVE_MODE_PATH
        self.sent.append(body)
        await self.free.wait()
        if self.error is not None:
            raise self.error
        return dict(body)


class Part:
    """A learn mode with what the coordinator would give it."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.client = Client()
        self.firmware: object = "1.21.30"
        self.refused = 0
        self.allowed = True
        self.learn = LearnMode(
            hass,
            self.client,  # type: ignore[arg-type]
            "AABBCCDD",
            firmware=lambda: self.firmware,
            write_access_allowed=lambda: self.allowed,
            on_auth_refused=self._count,
            mask=lambda text: text.replace("AABBCCDD", "**"),
        )

    def _count(self) -> None:
        self.refused += 1


@pytest.fixture
def part(hass: HomeAssistant) -> Part:
    return Part(hass)


@pytest.fixture
def running(monkeypatch: pytest.MonkeyPatch) -> list[Callable[..., None]]:
    """Return the ends of learn mode that are still scheduled."""
    timers: list[Callable[..., None]] = []

    def later(_hass: object, _delay: float, action: Callable[..., None]) -> Any:
        timers.append(action)
        return lambda: timers.remove(action)

    monkeypatch.setattr(module, "async_call_later", later)
    return timers


async def test_a_stop_waits_for_the_start_before_it(part: Part, running: list) -> None:
    part.client.free.clear()
    start = asyncio.ensure_future(part.learn.async_set(True))
    stop = asyncio.ensure_future(part.learn.async_set(False))
    await asyncio.sleep(0.01)
    assert part.client.sent == [START]

    part.client.free.set()
    await asyncio.gather(start, stop)
    assert part.client.sent == [START, STOP]
    assert part.learn.ends_at is None
    assert running == []


async def test_closing_drops_a_waiting_start_but_not_a_stop(
    part: Part, running: list
) -> None:
    part.client.free.clear()
    waiting = [
        asyncio.ensure_future(part.learn.async_set(active))
        for active in (True, True, False)
    ]
    await asyncio.sleep(0.01)
    part.learn.close()
    part.client.free.set()
    await asyncio.gather(*waiting)

    assert part.client.sent == [START, STOP]
    assert part.learn.ends_at is None
    assert running == []


async def test_write_access_turned_off_while_waiting_stops_all_but_cleaning_up(
    part: Part, running: list
) -> None:
    part.client.free.clear()
    waiting = [
        asyncio.ensure_future(part.learn.async_set(True)),
        asyncio.ensure_future(part.learn.async_set(True)),
        asyncio.ensure_future(part.learn.async_set(False)),
        asyncio.ensure_future(part.learn.async_set(False, clean_up=True)),
    ]
    await asyncio.sleep(0.01)
    part.allowed = False
    part.client.free.set()
    first, start, stop, clean_up = await asyncio.gather(
        *waiting, return_exceptions=True
    )

    assert first is None
    for refused in (start, stop):
        assert isinstance(refused, ServiceValidationError)
        assert refused.translation_key == "learn_mode_write_access_disabled"
    assert clean_up is None
    assert part.client.sent == [START, STOP]
    assert running == []


async def test_closing_leaves_no_timer(part: Part, running: list) -> None:
    await part.learn.async_set(True)
    assert len(running) == 1
    part.learn.close()
    assert running == []


async def test_a_second_start_replaces_the_timer(part: Part, running: list) -> None:
    await part.learn.async_set(True)
    await part.learn.async_set(True)
    assert len(running) == 1


async def test_a_refused_login_is_reported_without_the_gateway_id(
    part: Part, running: list
) -> None:
    part.client.error = OpusAuthError("Login refused by AABBCCDD")
    with pytest.raises(HomeAssistantError) as raised:
        await part.learn.async_set(True)

    assert part.refused == 1
    assert raised.value.translation_key == "learn_mode_rejected"
    assert "AABBCCDD" not in str(raised.value.translation_placeholders)
    # The next one is sent: nothing stays locked after an error.
    part.client.error = None
    await part.learn.async_set(True)
    assert part.learn.ends_at is not None
    part.learn.close()
