"""The radio on its own, without a coordinator, a gateway or devices."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from homeassistant.exceptions import HomeAssistantError

from custom_components.opus_greennet.api import (
    PRIORITY_BACKGROUND,
    PRIORITY_COMMAND,
    PRIORITY_QUERY,
    OpusConnectionError,
    RadioHold,
)
from custom_components.opus_greennet.gateway import radio as module
from custom_components.opus_greennet.gateway.errors import request_error
from custom_components.opus_greennet.gateway.radio import (
    RadioChannel,
    RequestValidity,
)
from custom_components.opus_greennet.gateway.radio_journal import RadioJournal

READ = "configuration_read"
WRITE = "configuration_write"


class Radio:
    """A channel, and requests that stay on their way until they are let go."""

    def __init__(self) -> None:
        self.valid = True
        self.sent: list[str] = []
        self.ends: dict[str, asyncio.Future[dict[str, Any]]] = {}
        self.journal = RadioJournal(lambda text: text.replace("SECRET", "**"))
        self.channel = RadioChannel(
            self.journal,
            validity=lambda device_id: RequestValidity(
                lambda: self._check(device_id), lambda: self._check(device_id)
            ),
            translate_error=lambda err, device_id: request_error(
                "gateway_unavailable", device_id, str(err)
            ),
        )

    def _check(self, device_id: str) -> None:
        if not self.valid:
            raise request_error("request_cancelled", device_id)

    async def _send(self, name: str) -> dict[str, Any]:
        self.sent.append(name)
        self.ends[name] = asyncio.get_running_loop().create_future()
        return await self.ends[name]

    async def ask(
        self, name: str, priority: int = PRIORITY_COMMAND, **options: Any
    ) -> asyncio.Task[Any]:
        """Queue a request and let everything run that can."""
        options.setdefault("kind", "command")
        task = asyncio.ensure_future(
            self.channel.async_request(
                name, lambda: self._send(name), priority=priority, **options
            )
        )
        await self.settle()
        return task

    async def answer(self, name: str, error: Exception | None = None) -> None:
        if error is None:
            self.ends[name].set_result({})
        else:
            self.ends[name].set_exception(error)
        await self.settle()

    @staticmethod
    async def settle() -> None:
        for _ in range(10):
            await asyncio.sleep(0)

    async def free(self) -> bool:
        """Return whether a new request goes out at once."""
        task = await self.ask("probe")
        if "probe" not in self.sent:
            task.cancel()
            return False
        await self.answer("probe")
        await task
        return self.channel.queue_depth == 0


@pytest.fixture
def radio() -> Radio:
    return Radio()


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    now = [100.0]
    monkeypatch.setattr(module, "monotonic", lambda: now[0])
    return now


def _key(raised: pytest.ExceptionInfo[HomeAssistantError]) -> str | None:
    return raised.value.translation_key


# ── order ──────────────────────────────────────────────────────────────────


async def test_one_at_a_time_and_commands_first(radio: Radio) -> None:
    tasks = [
        await radio.ask("first", PRIORITY_QUERY, kind=READ),
        await radio.ask("background", PRIORITY_BACKGROUND, kind="status_query"),
        await radio.ask("query", PRIORITY_QUERY, kind="status_query"),
        await radio.ask("command one"),
        await radio.ask("command two"),
    ]
    order = ["first", "command one", "command two", "query", "background"]
    for index, name in enumerate(order):
        assert radio.sent == order[: index + 1]
        assert radio.channel.queue_depth == len(order) - index - 1
        await radio.answer(name)
    await asyncio.gather(*tasks)


async def test_commands_only_lets_commands_pass_what_waits(radio: Radio) -> None:
    radio.channel.commands_only(True)
    read = await radio.ask("read", PRIORITY_QUERY, kind=READ)
    # Taking over a device has the priority of a command and still takes long.
    adopt = await radio.ask("adopt", kind="device_adoption")
    command = await radio.ask("command")
    assert radio.sent == ["command"]
    await radio.answer("command")
    await command
    assert radio.sent == ["command"]

    radio.channel.commands_only(False)
    await radio.settle()
    assert len(radio.sent) == 2
    await radio.answer(radio.sent[1])
    await radio.answer(radio.sent[2])
    await asyncio.gather(read, adopt)


async def test_what_was_queued_before_steps_back_for_commands(radio: Radio) -> None:
    running = await radio.ask("running")
    read = await radio.ask("read", PRIORITY_QUERY, kind=READ)
    radio.channel.commands_only(True)
    await radio.answer("running")
    await running
    # The read had its turn and gave the slot back.
    assert radio.sent == ["running"]
    assert await radio.free()

    radio.channel.commands_only(False)
    await radio.settle()
    await radio.answer("read")
    await read


async def test_a_hold_ends_with_what_waits_behind_it(radio: Radio) -> None:
    radio.channel.set_hold(RadioHold.ALL_BUT_COMMANDS)
    read = await radio.ask("read", PRIORITY_QUERY, kind=READ)
    assert radio.sent == []
    radio.channel.set_hold(RadioHold.NONE)
    await radio.settle()
    assert radio.sent == ["read"]
    await radio.answer("read")
    await read


# ── what is not sent ───────────────────────────────────────────────────────


async def test_a_command_expires_behind_something_else(
    radio: Radio, clock: list[float]
) -> None:
    read = await radio.ask("read", PRIORITY_QUERY, kind=READ)
    late = await radio.ask("late", expires=True)
    kept = await radio.ask("kept")
    clock[0] += module.COMMAND_MAX_QUEUE_SECONDS + 0.1
    await radio.answer("read")
    # First of all: one that was sent would wait here for its answer for good.
    assert radio.sent == ["read", "kept"]
    with pytest.raises(HomeAssistantError) as raised:
        await late
    assert _key(raised) == "command_expired"
    await radio.answer("kept")
    await asyncio.gather(read, kept)
    # What was waited for before does not count for the next one.
    again = await radio.ask("again", expires=True)
    await radio.answer("again")
    await again


async def test_a_command_does_not_expire_just_in_time_or_behind_commands(
    radio: Radio, clock: list[float]
) -> None:
    read = await radio.ask("read", PRIORITY_QUERY, kind=READ)
    first = await radio.ask("first", expires=True)
    second = await radio.ask("second", expires=True)
    clock[0] += module.COMMAND_MAX_QUEUE_SECONDS
    await radio.answer("read")
    clock[0] += 60
    await radio.answer("first")
    assert radio.sent == ["read", "first", "second"]
    await radio.answer("second")
    await asyncio.gather(read, first, second)


async def test_only_so_many_commands_wait(
    radio: Radio, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(module, "MAX_WAITING_COMMANDS", 1)
    first = await radio.ask("first", expires=True)
    second = await radio.ask("second", expires=True)
    with pytest.raises(HomeAssistantError) as raised:
        await (await radio.ask("third", expires=True))
    assert _key(raised) == "gateway_busy"
    # Those of automations are not counted.
    automation = await radio.ask("automation")
    for name in ("first", "second", "automation"):
        await radio.answer(name)
    await asyncio.gather(first, second, automation)
    # Nobody waits any more, so the place is free again.
    assert await radio.free()
    last = await radio.ask("last", expires=True)
    waiting = await radio.ask("waiting", expires=True)
    await radio.answer("last")
    await radio.answer("waiting")
    await asyncio.gather(last, waiting)


async def test_closing_sends_nothing_that_waits(radio: Radio) -> None:
    radio.channel.commands_only(True)
    held = await radio.ask("held", PRIORITY_QUERY, kind=READ)
    running = await radio.ask("running")
    queued = await radio.ask("queued")
    radio.valid = False
    radio.channel.close()
    # Too late: nothing may be held back any more.
    radio.channel.commands_only(True)
    await radio.answer("running")

    for task in (held, running, queued):
        with pytest.raises(HomeAssistantError) as raised:
            await asyncio.wait_for(task, 1)
        assert _key(raised) == "request_cancelled"
    assert radio.sent == ["running"]


# ── the slot is free afterwards ────────────────────────────────────────────


async def _invalid(radio: Radio) -> None:
    before = await radio.ask("before")
    task = await radio.ask("x")
    radio.valid = False
    await radio.answer("before")
    await asyncio.gather(before, task, return_exceptions=True)
    radio.valid = True


async def _refused_before_sending(radio: Radio) -> None:
    def refuse() -> None:
        raise HomeAssistantError("not allowed any more")

    with pytest.raises(HomeAssistantError, match="not allowed"):
        await (await radio.ask("x", before_send=refuse))


async def _failed(radio: Radio) -> None:
    task = await radio.ask("x", kind=WRITE)
    await radio.answer("x", OpusConnectionError("SECRET is gone"))
    with pytest.raises(HomeAssistantError) as raised:
        await task
    assert _key(raised) == "gateway_unavailable"
    assert radio.journal.entries()[-1]["message"] == "** is gone"


async def _unexpected(radio: Radio) -> None:
    task = await radio.ask("x", kind=WRITE)
    await radio.answer("x", RuntimeError("bug"))
    with pytest.raises(RuntimeError):
        await task


async def _cancelled_on_its_way(radio: Radio) -> None:
    task = await radio.ask("x", kind=WRITE)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert radio.journal.entries()[-1]["outcome"] == "cancelled"


async def _cancelled_while_queued(radio: Radio) -> None:
    before = await radio.ask("before")
    task = await radio.ask("x", expires=True)
    task.cancel()
    await radio.answer("before")
    await asyncio.gather(before, task, return_exceptions=True)
    assert "x" not in radio.sent


async def _cancelled_with_the_slot(radio: Radio) -> None:
    before = await radio.ask("before")
    task = await radio.ask("x")
    # The slot goes to the waiting request, which is cancelled before it runs.
    radio.ends["before"].set_result({})
    before.add_done_callback(lambda _: task.cancel())
    await asyncio.gather(before, task, return_exceptions=True)


async def _cancelled_while_held_back(radio: Radio) -> None:
    radio.channel.commands_only(True)
    task = await radio.ask("x", PRIORITY_QUERY, kind=READ)
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    radio.channel.commands_only(False)


@pytest.mark.parametrize(
    "end",
    [
        _invalid,
        _refused_before_sending,
        _failed,
        _unexpected,
        _cancelled_on_its_way,
        _cancelled_while_queued,
        _cancelled_with_the_slot,
        _cancelled_while_held_back,
    ],
)
async def test_the_slot_is_free_however_a_request_ends(
    radio: Radio, end: Callable[[Radio], Awaitable[None]]
) -> None:
    await end(radio)
    assert await radio.free()
    assert radio.channel.stored_changes % 2 == 0


async def test_a_change_of_stored_data_can_be_told_from_outside(radio: Radio) -> None:
    before = radio.channel.stored_changes
    command = await radio.ask("command")
    assert radio.channel.stored_changes == before
    await radio.answer("command")
    write = await radio.ask("write", PRIORITY_QUERY, kind=WRITE)
    assert radio.channel.stored_changes == before + 1
    await radio.answer("write")
    assert radio.channel.stored_changes == before + 2
    await asyncio.gather(command, write)
