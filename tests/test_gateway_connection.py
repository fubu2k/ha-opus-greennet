"""The connection to one gateway on its own, without a coordinator."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from datetime import timedelta
from typing import Any
from unittest.mock import AsyncMock

import pytest
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.util import dt as dt_util

from custom_components.opus_greennet.api import (
    GENERATION_WEBUI_2026,
    OpusApiError,
    OpusAuthError,
    OpusConnectionError,
    OpusResponseError,
    OpusStreamLimitError,
    OpusTimeoutError,
)
from custom_components.opus_greennet.gateway import connection as module
from custom_components.opus_greennet.gateway.connection import (
    SIGNAL_AVAILABILITY_UPDATE,
    GatewayConnection,
    GatewayMismatchError,
)
from tests.ha_helpers import wait_until

EAG_ID = "AABB0011"
DEVICES = {"header": {"content": "devices"}, "devices": []}
TELEGRAM = {"header": {"content": "telegram"}, "telegram": {"deviceId": "DEV1"}}


class Gateway:
    """A client whose streams stay open until the test ends them."""

    stream_framing = "line"
    generation = "legacy"

    def __init__(self) -> None:
        self.uptime: object = 100
        self.answer: Exception | None = None
        self.refuse: Exception | None = None
        self.silent = False
        self.streams: list[asyncio.Queue[dict[str, Any] | Exception | None]] = []
        self.closed = 0
        self.paths: list[str] = []
        self.framing_resets = 0

    async def async_get(self, path: str) -> dict[str, Any]:
        self.paths.append(path)
        if self.answer is not None:
            raise self.answer
        if path == "/system/info":
            return {"systemInfo": {"eurid": EAG_ID}}
        return {"systemUptimeResponse": {"uptime": self.uptime}}

    async def async_stream(self) -> AsyncIterator[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any] | Exception | None] = asyncio.Queue()
        self.streams.append(queue)
        try:
            if self.refuse is not None:
                raise self.refuse
            if not self.silent:
                yield DEVICES
            while (item := await queue.get()) is not None:
                if isinstance(item, Exception):
                    raise item
                yield item
        finally:
            self.closed += 1

    def reset_stream_framing(self) -> None:
        self.framing_resets += 1


class Bench:
    """A connection, its gateway and everything it reported, in order."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.gateway = Gateway()
        self.heard: list[str] = []
        self.documents: list[dict[str, Any]] = []
        self.info: Callable[[dict[str, Any]], dict[str, Any]] = lambda document: (
            document["systemInfo"]
        )
        self.generation_check = AsyncMock(return_value=False)
        self.connection = GatewayConnection(
            hass,
            self.gateway,
            EAG_ID,
            on_document=self.documents.append,
            on_connected=lambda _at: self.heard.append("connected"),
            on_lost=lambda: self.heard.append("lost"),
            on_unavailable=lambda: self.heard.append("unavailable"),
            on_auth_failed=lambda: self.heard.append("login refused"),
            verified_info=lambda document: self.info(document),
            generation_check=self.generation_check,
        )

        @callback
        def told() -> None:
            self.heard.append(f"told {self.connection.available}")

        self.stop = async_dispatcher_connect(
            hass, f"{SIGNAL_AVAILABILITY_UPDATE}_{EAG_ID}", told
        )

    async def tick(self) -> None:
        """Let a minute pass: a health check, if one is still made."""
        self.connection._async_health_tick(dt_util.utcnow())
        if self.connection._probe_task is not None:
            await self.connection._probe_task

    async def check(self) -> None:
        """Run one health check to its end."""
        await self.connection._async_probe()


@pytest.fixture
async def bench(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[Bench]:
    monkeypatch.setattr(module, "STREAM_BACKOFF_INITIAL", 0.01)
    monkeypatch.setattr(module, "STREAM_BACKOFF_MAX", 0.01)
    bench = Bench(hass)
    yield bench
    await bench.connection.async_close()
    bench.stop()


async def test_a_new_stream_that_stays_silent_makes_the_devices_unavailable(
    bench: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The gateway still answers, but nothing tells what the devices do."""
    await bench.connection.async_open()
    monkeypatch.setattr(module, "FIRST_DEVICE_LIST_TIMEOUT", 0.05)
    bench.gateway.silent = True
    bench.gateway.streams[0].put_nowait(None)
    await wait_until(lambda: not bench.connection.available)
    assert not bench.connection.listening

    # Another attempt follows by itself and brings them back.
    bench.gateway.silent = False
    await wait_until(lambda: bench.connection.listening)
    assert bench.connection.available


async def test_a_quiet_stream_stays_open_after_its_first_document(
    bench: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(module, "FIRST_DEVICE_LIST_TIMEOUT", 0.05)
    await bench.connection.async_open()
    await asyncio.sleep(0.15)
    assert bench.connection.listening
    assert len(bench.gateway.streams) == 1


async def test_another_gateway_at_the_address_gets_no_stream(
    bench: Bench, caplog: pytest.LogCaptureFixture
) -> None:
    await bench.connection.async_open()
    accept = bench.info

    def refuse(_document: dict[str, Any]) -> dict[str, Any]:
        raise GatewayMismatchError("The gateway reports another EURID")

    bench.info = refuse
    bench.gateway.streams[0].put_nowait(None)
    await wait_until(lambda: bench.connection.stream_attempts > 3)

    assert len(bench.gateway.streams) == 1
    assert not bench.connection.available
    assert caplog.text.count("another EURID") == 1

    bench.info = accept
    await wait_until(lambda: bench.connection.listening)
    assert bench.connection.available


async def test_opening_waits_for_the_first_device_list(bench: Bench) -> None:
    await bench.connection.async_open()

    assert bench.gateway.paths == ["/system/uptime"]
    assert bench.documents == [DEVICES]
    assert bench.heard == ["connected", "told True"]
    assert bench.connection.available
    assert bench.connection.listening
    assert bench.connection.uptime == "100"
    assert bench.connection.first_device_list_seconds is not None


@pytest.mark.parametrize(
    "error", [OpusConnectionError("refused"), OpusAuthError("401")]
)
async def test_opening_reports_why_the_first_stream_failed(
    bench: Bench, error: OpusApiError
) -> None:
    bench.gateway.refuse = error

    with pytest.raises(type(error)):
        await bench.connection.async_open()

    # The setup answers a refused login, not the connection.
    assert "login refused" not in bench.heard


async def test_opening_gives_up_without_a_device_list(
    bench: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(module, "FIRST_DEVICE_LIST_TIMEOUT", 0.02)
    bench.gateway.silent = True

    with pytest.raises(OpusTimeoutError, match="no device list"):
        await bench.connection.async_open()


async def test_a_broken_stream_is_opened_again_without_an_outage(bench: Bench) -> None:
    await bench.connection.async_open()
    bench.heard.clear()

    bench.gateway.streams[0].put_nowait(OpusConnectionError("reset"))
    await wait_until(lambda: bench.connection.stream_connects == 2)

    assert bench.heard == ["lost", "connected"]
    assert bench.connection.available
    assert bench.connection.outages == 0
    assert bench.gateway.closed == 1


async def test_one_lost_answer_is_no_outage_but_two_in_a_row_are(bench: Bench) -> None:
    await bench.connection.async_open()
    bench.heard.clear()
    bench.gateway.silent = True
    lost = OpusTimeoutError("no answer")

    for answer in (lost, None, lost):
        bench.gateway.answer = answer
        await bench.check()
    assert bench.connection.available
    assert bench.heard == []

    await bench.check()

    assert not bench.connection.available
    assert bench.connection.outages == 1
    # Work that assumes a gateway is dropped before the entities are told.
    assert bench.heard[:3] == ["unavailable", "told False", "lost"]
    # The open stream may be half open: it is replaced, as soon as the gateway
    # tells who it is.
    bench.gateway.answer = None
    await wait_until(lambda: len(bench.gateway.streams) == 2)
    await wait_until(lambda: bench.gateway.closed == 1)


async def test_a_gateway_restart_replaces_the_half_open_stream(bench: Bench) -> None:
    await bench.connection.async_open()
    bench.gateway.uptime = 3

    await bench.check()
    await wait_until(lambda: bench.gateway.closed == 1)

    assert bench.gateway.framing_resets == 1
    assert bench.connection.stream_connects == 2
    # What the old stream still delivers counts for nothing.
    bench.documents.clear()
    bench.gateway.streams[0].put_nowait(TELEGRAM)
    bench.gateway.streams[1].put_nowait(TELEGRAM)
    await wait_until(lambda: bench.documents != [])
    await asyncio.sleep(0.02)
    assert bench.documents == [TELEGRAM]


async def test_a_refused_login_ends_the_stream_and_is_reported_once(
    bench: Bench,
) -> None:
    await bench.connection.async_open()
    bench.gateway.answer = OpusAuthError("401")
    await bench.check()
    await bench.check()
    bench.gateway.streams[0].put_nowait(OpusAuthError("401"))
    await asyncio.sleep(0.05)

    assert bench.heard.count("login refused") == 1
    assert not bench.connection.available
    assert len(bench.gateway.streams) == 1


async def test_the_system_information_stands_in_for_a_missing_uptime(
    bench: Bench,
) -> None:
    gateway = bench.gateway
    gateway.generation = GENERATION_WEBUI_2026
    gateway.answer = OpusResponseError("status 404", status=404)
    await bench.connection.async_open()
    gateway.answer = None
    gateway.paths.clear()

    await bench.check()
    assert gateway.paths == ["/system/info"]
    assert bench.connection.available

    # Another gateway at the address is an outage, not an answer.
    def other_gateway(_document: dict[str, Any]) -> dict[str, Any]:
        raise OpusResponseError("another gateway")

    bench.info = other_gateway
    gateway.silent = True
    await bench.check()
    await bench.check()
    assert not bench.connection.available


async def test_closing_leaves_nothing_running(bench: Bench) -> None:
    await bench.connection.async_open()
    bench.connection.start_health_checks()
    bench.heard.clear()

    await bench.connection.async_close()

    assert bench.heard == ["unavailable", "told False"]
    assert bench.gateway.closed == 1
    assert not bench.connection._tasks
    assert bench.connection._health_timer is None
    bench.connection._restart_stream()
    assert not bench.connection._tasks
    # A second time does nothing.
    bench.heard.clear()
    await bench.connection.async_close()
    assert bench.heard == []


async def test_closing_while_connecting(bench: Bench) -> None:
    bench.gateway.silent = True
    opening = asyncio.ensure_future(bench.connection.async_open())
    await wait_until(lambda: bench.gateway.streams != [])

    await bench.connection.async_close()
    opening.cancel()
    with pytest.raises(asyncio.CancelledError):
        await opening

    assert bench.gateway.closed == 1
    assert not bench.connection._tasks
    assert not bench.connection.available


async def test_closing_during_the_pause_before_the_next_stream(
    bench: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    await bench.connection.async_open()
    monkeypatch.setattr(module, "STREAM_BACKOFF_INITIAL", 30.0)
    monkeypatch.setattr(module, "STREAM_BACKOFF_MAX", 30.0)
    bench.gateway.streams[0].put_nowait(None)
    await wait_until(lambda: bench.gateway.closed == 1)

    async with asyncio.timeout(1):
        await bench.connection.async_close()

    assert len(bench.gateway.streams) == 1
    assert not bench.connection._tasks


async def test_closing_ends_the_health_checks(
    bench: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(module, "GATEWAY_HEALTH_INTERVAL", timedelta(seconds=0.01))
    await bench.connection.async_open()
    bench.connection.start_health_checks()
    await wait_until(lambda: len(bench.gateway.paths) > 2)

    await bench.connection.async_close()
    bench.gateway.paths.clear()
    await asyncio.sleep(0.05)

    assert bench.gateway.paths == []


async def test_a_refused_login_is_tried_once_more(
    bench: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The new login comes with a reload, which starts the checks again."""
    await bench.connection.async_open()
    bench.gateway.paths.clear()
    bench.gateway.answer = OpusAuthError("401")
    bench.connection.auth_refused()
    monkeypatch.setattr(module, "GATEWAY_HEALTH_INTERVAL", timedelta(seconds=0.01))
    bench.connection.start_health_checks()
    await wait_until(lambda: bool(bench.gateway.paths))
    await asyncio.sleep(0.05)

    assert len(bench.gateway.paths) == 1
    assert not bench.connection.available
    assert bench.heard.count("login refused") == 1


async def test_an_open_stream_does_not_make_up_for_a_refused_login(
    bench: Bench,
) -> None:
    await bench.connection.async_open()
    bench.gateway.paths.clear()
    bench.connection.auth_refused()
    bench.gateway.streams[0].put_nowait(TELEGRAM)
    await wait_until(lambda: TELEGRAM in bench.documents)
    assert not bench.connection.available

    # Nor is it opened again with the refused login.
    bench.gateway.streams[0].put_nowait(None)
    await asyncio.sleep(0.05)
    assert bench.gateway.closed == 1
    assert len(bench.gateway.streams) == 1


@pytest.mark.parametrize("stream_ends", [False, True])
async def test_a_single_refusal_passes_with_the_next_check(
    bench: Bench, stream_ends: bool
) -> None:
    await bench.connection.async_open()
    bench.gateway.paths.clear()
    # A later single refusal gets its own second try.
    for round_ in (1, 2):
        bench.connection.auth_refused()
        if stream_ends:
            bench.gateway.streams[-1].put_nowait(None)
            await asyncio.sleep(0.05)
        assert not bench.connection.available

        await bench.tick()
        await wait_until(lambda: bench.connection.available)
        assert bench.gateway.paths.count("/system/uptime") == round_
        assert len(bench.gateway.streams) == (1 + round_ if stream_ends else 1)
        assert bench.heard.count("login refused") == round_


async def test_no_answer_is_not_a_second_refusal(bench: Bench) -> None:
    await bench.connection.async_open()
    bench.gateway.paths.clear()
    bench.connection.auth_refused()
    bench.gateway.answer = OpusTimeoutError("no answer")
    for _ in range(3):
        await bench.tick()
        assert not bench.connection.available
    assert len(bench.gateway.paths) == 3
    assert len(bench.gateway.streams) == 1

    bench.gateway.answer = None
    await bench.tick()
    assert bench.connection.available


async def test_a_stream_refused_after_an_accepted_check_is_the_end(
    bench: Bench,
) -> None:
    """A gateway may answer the check without looking at the login."""
    await bench.connection.async_open()
    bench.gateway.paths.clear()
    bench.gateway.refuse = OpusAuthError("401")
    bench.gateway.streams[0].put_nowait(None)
    await wait_until(lambda: "login refused" in bench.heard)
    for _ in range(3):
        await bench.tick()
        await asyncio.sleep(0.02)

    assert bench.gateway.paths.count("/system/uptime") == 1
    assert len(bench.gateway.streams) == 3
    assert not bench.connection.available


async def test_a_stream_that_opened_again_proves_the_login(bench: Bench) -> None:
    await bench.connection.async_open()
    for _ in range(2):
        bench.gateway.refuse = OpusAuthError("401")
        bench.gateway.streams[-1].put_nowait(None)
        await wait_until(lambda: not bench.connection.available)
        await asyncio.sleep(0.02)
        bench.gateway.refuse = None
        await bench.tick()
        await wait_until(lambda: bench.connection.available)


async def test_too_many_streams_are_reported_again_after_a_connection(
    bench: Bench, caplog: pytest.LogCaptureFixture
) -> None:
    await bench.connection.async_open()
    warning = "too many streams are open"
    for count in (1, 2):
        connects = bench.connection.stream_connects
        bench.gateway.refuse = OpusStreamLimitError("8700")
        bench.gateway.streams[-1].put_nowait(None)
        refused = bench.connection.stream_limit_rejections
        await wait_until(
            lambda at=refused: bench.connection.stream_limit_rejections > at + 1
        )
        assert caplog.text.count(warning) == count
        bench.gateway.refuse = None
        await wait_until(lambda at=connects: bench.connection.stream_connects > at)
