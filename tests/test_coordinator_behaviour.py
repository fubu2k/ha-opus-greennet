"""What the coordinator does, seen from outside.

Every test sets the integration up through the real config flow against the
in-process ``FakeGateway`` and looks only at what leaves and what shows: the
requests the gateway receives, the states in Home Assistant and the public
methods of the coordinator. No test reads or replaces a name of the
coordinator that starts with an underscore, so these tests stay as they are
when the inside of the coordinator is rearranged.

The tests shorten the waiting times and set the clock ahead; the rules stay the
same. ``USED_IN`` tells in which module each of these names is used. Whoever
moves one moves it there too: replaced in the old module it would have no
effect, and a test that waits for nothing to happen would not notice.
"""

from __future__ import annotations

import ast
import asyncio
from collections.abc import Callable, Iterator
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from homeassistant.auth import auth_manager_from_config
from homeassistant.auth.const import GROUP_ID_ADMIN
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from custom_components.opus_greennet.api import RadioHold
from custom_components.opus_greennet.const import DOMAIN
from custom_components.opus_greennet.coordinator import (
    COMMANDED_BY_HAND,
    OpusGreenNetCoordinator,
)
from custom_components.opus_greennet.gateway import connection as connection_module
from custom_components.opus_greennet.gateway import feedback as feedback_module
from custom_components.opus_greennet.gateway import radio as radio_module
from tests.fake_gateway import FakeGateway, device_object, telegram
from tests.ha_helpers import setup_bridge, wait_for_entity, wait_until

USED_IN: dict[str, ModuleType] = {
    "COMMAND_MAX_QUEUE_SECONDS": radio_module,
    "COVER_END_STOP_GRACE_SECONDS": feedback_module,
    "COVER_ESTIMATE_TIMEOUT": feedback_module,
    "COVER_RECONCILIATION_DELAYS": feedback_module,
    "DIM_ESTIMATE_TIMEOUT": feedback_module,
    "OUTBOUND_STATE_RECONCILIATION_DELAYS": feedback_module,
    "STREAM_BACKOFF_INITIAL": connection_module,
    "STREAM_BACKOFF_MAX": connection_module,
    "SWITCH_ESTIMATE_TIMEOUT": feedback_module,
    # The clock of the travel estimates.
    "monotonic": feedback_module,
}

SWITCH = "DEV1"
OTHER = "DEV2"
DIMMER = "DIM1"
COVER = "COV1"
TRAVEL_SECONDS = 20

ON = [{"key": "switch", "value": "on"}]
OFF = [{"key": "switch", "value": "off"}]
QUERY = [{"key": "query", "value": "status"}]
STOP = [{"key": "stop", "value": "true"}]


def _replace(monkeypatch: pytest.MonkeyPatch, name: str, value: object) -> None:
    """Replace one name in the module that uses it."""
    monkeypatch.setattr(USED_IN[name], name, value)


@pytest.mark.parametrize("name", USED_IN)
def test_a_replaced_name_is_used_where_it_is_replaced(name: str) -> None:
    """Passing a name on is not using it."""
    source = Path(str(USED_IN[name].__file__)).read_text(encoding="utf-8")
    assert any(
        isinstance(node, ast.Name)
        and node.id == name
        and isinstance(node.ctx, ast.Load)
        for node in ast.walk(ast.parse(source))
    )


def _state(device_id: str) -> str:
    return f"/devices/{device_id}/state"


def _configuration(device_id: str) -> str:
    return f"/devices/{device_id}/configuration"


def _devices(*, switch: str = "off", dim: int = 0, position: int = 100) -> list[dict]:
    """Return the house of these tests: two switches, a dimmer and a blind."""
    return [
        device_object(SWITCH, "D2-01-01", states=[{"key": "switch", "value": switch}]),
        device_object(OTHER, "D2-01-01", states=[{"key": "switch", "value": "off"}]),
        device_object(DIMMER, "D2-01-03", states=[{"key": "dimValue", "value": dim}]),
        device_object(
            COVER,
            "D2-05-00",
            states=[{"key": "position", "value": position}],
            configuration={
                "parameters": [{"key": "verticalMovementTime", "value": TRAVEL_SECONDS}]
            },
        ),
    ]


class House:
    """The loaded entry with its gateway, entities and the requests it got."""

    def __init__(
        self, hass: HomeAssistant, gateway: FakeGateway, entry: ConfigEntry
    ) -> None:
        self.hass = hass
        self.gateway = gateway
        self.entry = entry
        self.entities: dict[str, str] = {}

    @property
    def coordinator(self) -> OpusGreenNetCoordinator:
        """Return the coordinator of the entry as it is loaded now."""
        return self.entry.runtime_data.coordinator

    def state(self, device_id: str) -> str:
        """Return what Home Assistant shows for the entity of a device."""
        state = self.hass.states.get(self.entities[device_id])
        assert state is not None
        return state.state

    def attribute(self, device_id: str, name: str) -> Any:
        """Return one attribute of the entity of a device."""
        state = self.hass.states.get(self.entities[device_id])
        assert state is not None
        return state.attributes.get(name)

    async def call(
        self,
        domain: str,
        service: str,
        device_id: str,
        *,
        context: Context | None = None,
        **data: Any,
    ) -> None:
        """Call a service of Home Assistant for the entity of a device."""
        await self.hass.services.async_call(
            domain,
            service,
            {"entity_id": self.entities[device_id], **data},
            blocking=True,
            context=context,
        )

    def sent(self, device_id: str | None = None) -> list[list[dict[str, Any]]]:
        """Return the state functions of every command the gateway got, in order."""
        return [
            body["state"]["functions"]
            for method, path, body in self.gateway.requests
            if method == "PUT"
            and path.endswith("/state")
            and (device_id is None or path == _state(device_id))
        ]

    def radio(self) -> list[tuple[str, str]]:
        """Return method and path of every request that needs the radio."""
        return [
            (method, path)
            for method, path, _ in self.gateway.requests
            if path.startswith("/devices/")
            and path.count("/") == 3
            and not path.endswith("/profile")
        ]

    async def report(self, device_id: str, functions: list[dict[str, Any]]) -> None:
        """Let a device report its state over the event stream."""
        await self.gateway.push(telegram(device_id, functions))
        await self.hass.async_block_till_done()


@pytest.fixture(autouse=True)
def fast_reconnect(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the pause before a new event stream short."""
    _replace(monkeypatch, "STREAM_BACKOFF_MAX", 0.02)


@pytest.fixture
async def house(hass: HomeAssistant, gateway: FakeGateway) -> House:
    gateway.devices = _devices()
    entry = await setup_bridge(hass, gateway)
    house = House(hass, gateway, entry)
    for domain, device_id in (
        ("switch", SWITCH),
        ("switch", OTHER),
        ("light", DIMMER),
        ("cover", COVER),
    ):
        house.entities[device_id] = await wait_for_entity(
            hass, domain, f"AABB0011_{device_id}"
        )
    return house


@pytest.fixture
async def by_hand(hass: HomeAssistant) -> Context:
    """Return the context of a service call by somebody at Home Assistant."""
    hass.auth = await auth_manager_from_config(hass, [], [])
    owner = await hass.auth.async_create_user("Anna", group_ids=[GROUP_ID_ADMIN])
    return Context(user_id=owner.id)


@pytest.fixture
def quick_checks(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ask a device after 0.1 and 0.2 s and withdraw an estimate after 0.5 s."""
    _replace(monkeypatch, "OUTBOUND_STATE_RECONCILIATION_DELAYS", (0.1, 0.2))
    _replace(monkeypatch, "SWITCH_ESTIMATE_TIMEOUT", 0.5)
    _replace(monkeypatch, "DIM_ESTIMATE_TIMEOUT", 0.5)


class Hold:
    """Keep chosen requests waiting inside the gateway until they are let go.

    The gateway has recorded such a request, but not answered it: to the
    integration it is on its way.
    """

    def __init__(self, gateway: FakeGateway, held: Callable[[str, str], bool]) -> None:
        self._release = asyncio.Event()
        self._held = held
        self.active = 0
        self.most = 0
        gateway.on_request = self._on_request

    async def _on_request(self, method: str, path: str, _body: object) -> None:
        if not path.startswith("/devices/") or path.count("/") != 3:
            return
        self.active += 1
        self.most = max(self.most, self.active)
        try:
            if self._held(method, path):
                await self._release.wait()
            else:
                # Long enough for a second request to show up beside it.
                await asyncio.sleep(0.02)
        finally:
            self.active -= 1

    def release(self) -> None:
        """Answer everything that waits, and whatever comes later."""
        self._release.set()


@pytest.fixture
def hold(gateway: FakeGateway) -> Iterator[Callable[..., Hold]]:
    holds: list[Hold] = []

    def _hold(held: Callable[[str, str], bool] = lambda method, path: True) -> Hold:
        holds.append(Hold(gateway, held))
        return holds[-1]

    yield _hold
    for made in holds:
        made.release()


async def _finish(*tasks: asyncio.Future[Any]) -> list[Any]:
    return await asyncio.wait_for(asyncio.gather(*tasks, return_exceptions=True), 5)


def _key(result: object) -> str | None:
    assert isinstance(result, HomeAssistantError), result
    return result.translation_key


# ── One radio request at a time, commands before queries before checks ──────


async def test_never_two_radio_requests_at_once(
    house: House, hold: Callable[..., Hold]
) -> None:
    """Commands, queries and long reads of several devices go out one by one."""
    seen = hold(lambda method, path: False)
    coordinator = house.coordinator
    results = await _finish(
        *(
            asyncio.ensure_future(request)
            for request in (
                coordinator.async_turn_on(SWITCH),
                coordinator.async_get_device_configuration(COVER),
                coordinator.async_query_device_status(OTHER),
                coordinator.async_set_cover_position(COVER, 0),
                coordinator.async_get_device_parameters(DIMMER),
                coordinator.async_turn_on(DIMMER, brightness=40, is_dimmable=True),
                coordinator.async_query_device_status(SWITCH, background=True),
                coordinator.async_turn_off(OTHER),
            )
        )
    )
    assert [r for r in results if isinstance(r, BaseException)] == []
    assert len(house.radio()) == 8
    assert seen.most == 1


async def test_waiting_requests_go_by_kind_then_by_age(
    house: House, hold: Callable[..., Hold]
) -> None:
    """Behind a request on its way: commands, then queries and reads, then checks."""
    coordinator = house.coordinator
    first = hold(lambda method, path: path == _state(SWITCH))
    running = asyncio.ensure_future(coordinator.async_turn_on(SWITCH))
    await wait_until(lambda: len(house.radio()) == 1)
    waiting = []
    for request in (
        coordinator.async_query_device_status(OTHER, background=True),
        coordinator.async_get_device_configuration(COVER),
        coordinator.async_query_device_status(OTHER),
        coordinator.async_turn_on(DIMMER, brightness=40, is_dimmable=True),
        coordinator.async_query_device_status(DIMMER, urgent=True),
        coordinator.async_set_cover_position(COVER, 50),
    ):
        waiting.append(asyncio.ensure_future(request))
        # Each one is in the queue before the next one asks.
        await asyncio.sleep(0.01)
    assert len(house.radio()) == 1
    first.release()
    results = await _finish(running, *waiting)
    assert [r for r in results if isinstance(r, BaseException)] == []
    assert house.radio() == [
        ("PUT", _state(SWITCH)),
        # Commands, and the query that was called urgent, as they came.
        ("PUT", _state(DIMMER)),
        ("PUT", _state(DIMMER)),
        ("PUT", _state(COVER)),
        # Reads and queries as they came.
        ("GET", _configuration(COVER)),
        ("PUT", _state(OTHER)),
        # What nobody waits for comes last, although it asked first.
        ("PUT", _state(OTHER)),
    ]
    assert house.sent(OTHER) == [QUERY, QUERY]
    assert house.sent(DIMMER)[1] == QUERY


async def test_commands_only_holds_back_everything_else(
    house: House, hold: Callable[..., Hold]
) -> None:
    """While only commands may go, a read waits and a command does not."""
    coordinator = house.coordinator
    coordinator.async_commands_only(True)
    read = asyncio.ensure_future(coordinator.async_get_device_configuration(COVER))
    query = asyncio.ensure_future(coordinator.async_query_device_status(OTHER))
    await asyncio.sleep(0.05)
    await coordinator.async_turn_on(SWITCH)
    await coordinator.async_stop_cover(COVER)
    assert house.radio() == [("PUT", _state(SWITCH)), ("PUT", _state(COVER))]
    assert not read.done()
    assert not query.done()
    coordinator.async_commands_only(False)
    assert [r for r in await _finish(read, query) if isinstance(r, BaseException)] == []
    assert house.radio()[2:] == [
        ("GET", _configuration(COVER)),
        ("PUT", _state(OTHER)),
    ]


async def test_commands_only_does_not_interrupt_what_is_on_its_way(
    house: House, hold: Callable[..., Hold]
) -> None:
    """A read that already left is finished; the next one waits."""
    coordinator = house.coordinator
    reading = hold(lambda method, path: path == _configuration(COVER))
    read = asyncio.ensure_future(coordinator.async_get_device_configuration(COVER))
    await wait_until(lambda: len(house.radio()) == 1)
    # This one is already in the queue when the others are held back.
    query = asyncio.ensure_future(coordinator.async_query_device_status(OTHER))
    await asyncio.sleep(0.01)
    coordinator.async_commands_only(True)
    second = asyncio.ensure_future(coordinator.async_get_device_configuration(DIMMER))
    reading.release()
    assert "configuration" in await asyncio.wait_for(read, 5)
    await asyncio.sleep(0.05)
    assert not second.done()
    assert not query.done()
    assert house.radio() == [("GET", _configuration(COVER))]
    coordinator.async_commands_only(False)
    results = await _finish(query, second)
    assert [r for r in results if isinstance(r, BaseException)] == []
    assert sorted(house.radio()[1:]) == [
        ("GET", _configuration(DIMMER)),
        ("PUT", _state(OTHER)),
    ]


@pytest.mark.parametrize(
    ("radio_hold", "query_waits"),
    [(RadioHold.LONG_REQUESTS, False), (RadioHold.ALL_BUT_COMMANDS, True)],
)
async def test_radio_hold_keeps_the_radio_free_for_a_command(
    house: House, radio_hold: RadioHold, query_waits: bool
) -> None:
    """A hold stops long requests, the stricter one everything but commands."""
    coordinator = house.coordinator
    coordinator.set_radio_hold(radio_hold)
    read = asyncio.ensure_future(coordinator.async_get_device_configuration(COVER))
    query = asyncio.ensure_future(coordinator.async_query_device_status(OTHER))
    if not query_waits:
        await wait_until(query.done)
    await asyncio.sleep(0.05)
    await coordinator.async_turn_on(SWITCH)
    assert not read.done()
    assert query.done() is not query_waits
    assert ("GET", _configuration(COVER)) not in house.radio()
    coordinator.set_radio_hold(RadioHold.NONE)
    assert [r for r in await _finish(read, query) if isinstance(r, BaseException)] == []
    assert sorted(house.radio()) == sorted(
        [
            ("PUT", _state(SWITCH)),
            ("PUT", _state(OTHER)),
            ("GET", _configuration(COVER)),
        ]
    )


async def test_a_caller_that_gives_up_leaves_the_radio_free(
    house: House, hold: Callable[..., Hold]
) -> None:
    """A stopped script, during its request or while it waits for its turn."""
    coordinator = house.coordinator
    held = hold(lambda method, path: path == _state(SWITCH))
    running = asyncio.ensure_future(coordinator.async_turn_on(SWITCH))
    await wait_until(lambda: len(house.radio()) == 1)
    waiting = asyncio.ensure_future(
        coordinator.async_turn_on(DIMMER, brightness=40, is_dimmable=True)
    )
    await asyncio.sleep(0.05)
    for request in (waiting, running):
        request.cancel()
    results = await _finish(waiting, running)
    assert [type(result) for result in results] == [asyncio.CancelledError] * 2
    await asyncio.wait_for(coordinator.async_turn_on(OTHER), 5)
    held.release()
    assert house.radio() == [("PUT", _state(SWITCH)), ("PUT", _state(OTHER))]


# ── A command given by hand expires behind something else ───────────────────


def test_a_command_by_hand_waits_eight_seconds_at_most() -> None:
    assert USED_IN["COMMAND_MAX_QUEUE_SECONDS"].COMMAND_MAX_QUEUE_SECONDS == 8.0


async def _behind_a_read(
    house: House, monkeypatch: pytest.MonkeyPatch, seconds: float = 0.4
) -> asyncio.Future[Any]:
    """Let a read of another device hold the radio for some time."""
    _replace(monkeypatch, "COMMAND_MAX_QUEUE_SECONDS", 0.1)
    house.gateway.delays[_configuration(OTHER)] = seconds
    read = asyncio.ensure_future(
        house.coordinator.async_get_device_configuration(OTHER)
    )
    await wait_until(
        lambda: bool(house.gateway.requests_to("GET", _configuration(OTHER)))
    )
    return read


COMMANDS = pytest.mark.parametrize(
    ("domain", "service", "device_id", "data", "before", "after"),
    [
        ("switch", "turn_on", SWITCH, {}, "off", "on"),
        ("light", "turn_on", DIMMER, {"brightness_pct": 60}, "off", "on"),
        ("cover", "open_cover", COVER, {}, "closed", "opening"),
        ("cover", "set_cover_position", COVER, {"position": 30}, "closed", "opening"),
    ],
)


@COMMANDS
async def test_an_expired_command_leaves_no_trace(
    house: House,
    monkeypatch: pytest.MonkeyPatch,
    by_hand: Context,
    domain: str,
    service: str,
    device_id: str,
    data: dict[str, Any],
    before: str,
    after: str,
) -> None:
    """It is not sent, nothing is estimated, and no check follows."""
    _replace(monkeypatch, "OUTBOUND_STATE_RECONCILIATION_DELAYS", (0.05, 0.1))
    read = await _behind_a_read(house, monkeypatch)
    number = house.coordinator.last_command(device_id, 0)
    with pytest.raises(HomeAssistantError) as raised:
        await house.call(domain, service, device_id, context=by_hand, **data)
    assert raised.value.translation_key == "command_expired"
    # Only when its turn comes it is known how long the command has waited.
    assert read.done()
    await asyncio.sleep(0.3)
    assert house.sent() == []
    assert house.state(device_id) == before
    assert house.coordinator.last_command(device_id, 0) == number
    assert house.coordinator.devices[device_id].last_command_error is None


@COMMANDS
async def test_a_command_of_an_automation_never_expires(
    house: House,
    monkeypatch: pytest.MonkeyPatch,
    domain: str,
    service: str,
    device_id: str,
    data: dict[str, Any],
    before: str,
    after: str,
) -> None:
    """What protects the house comes late rather than never."""
    read = await _behind_a_read(house, monkeypatch)
    assert house.state(device_id) == before
    await house.call(domain, service, device_id, context=Context(), **data)
    assert read.done()
    assert len(house.sent(device_id)) == 1
    assert house.state(device_id) == after


@pytest.mark.parametrize("person", [True, False])
async def test_the_action_for_a_blind_expires_only_for_a_person(
    house: House, monkeypatch: pytest.MonkeyPatch, by_hand: Context, person: bool
) -> None:
    """The action of the integration does not go through an entity."""
    await _behind_a_read(house, monkeypatch)
    call = asyncio.ensure_future(
        house.hass.services.async_call(
            DOMAIN,
            "set_cover_position",
            {"device_id": COVER, "position": 30},
            blocking=True,
            context=by_hand if person else Context(),
        )
    )
    (result,) = await _finish(call)
    if person:
        assert _key(result) == "command_expired"
        assert house.sent() == []
    else:
        assert result is None
        assert len(house.sent(COVER)) == 1


async def test_a_status_query_by_hand_does_not_expire(
    house: House, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Asking late does no harm."""
    read = await _behind_a_read(house, monkeypatch)
    COMMANDED_BY_HAND.set(True)
    await house.coordinator.async_query_device_status(SWITCH)
    assert read.done()
    assert house.sent() == [QUERY]


async def test_commands_by_hand_wait_for_each_other(
    house: House, monkeypatch: pytest.MonkeyPatch, by_hand: Context
) -> None:
    """Only what is no command counts, however long the commands take."""
    _replace(monkeypatch, "COMMAND_MAX_QUEUE_SECONDS", 0.05)
    house.gateway.delays[_state(SWITCH)] = 0.2
    first = asyncio.ensure_future(
        house.call("switch", "turn_on", SWITCH, context=by_hand)
    )
    await wait_until(lambda: len(house.radio()) == 1)
    await house.call("switch", "turn_on", OTHER, context=by_hand)
    assert await _finish(first) == [None]
    assert house.sent(OTHER) == [ON]


async def test_a_stop_by_hand_goes_out_through_the_entity(
    house: House, monkeypatch: pytest.MonkeyPatch, by_hand: Context
) -> None:
    """The stop of a blind is sent however long it had to wait."""
    read = await _behind_a_read(house, monkeypatch)
    await house.call("cover", "stop_cover", COVER, context=by_hand)
    assert read.done()
    assert house.sent() == [STOP]


async def test_a_short_wait_behind_a_read_is_no_reason_to_drop(
    house: House, by_hand: Context
) -> None:
    """With the real limit a read of a third of a second changes nothing."""
    house.gateway.delays[_configuration(OTHER)] = 0.3
    read = asyncio.ensure_future(
        house.coordinator.async_get_device_configuration(OTHER)
    )
    await wait_until(lambda: len(house.radio()) == 1)
    await house.call("switch", "turn_on", SWITCH, context=by_hand)
    assert read.done()
    assert house.sent() == [ON]
    assert house.state(SWITCH) == "on"


async def test_only_the_time_of_others_counts(
    house: House, monkeypatch: pytest.MonkeyPatch, by_hand: Context
) -> None:
    """A read that ended before the command was given does not count against it."""
    read = await _behind_a_read(house, monkeypatch, seconds=0.3)
    await _finish(read)
    await house.call("switch", "turn_on", SWITCH, context=by_hand)
    assert house.sent() == [ON]


# ── Never a second attempt after an unclear outcome ─────────────────────────


def _short_timeout(house: House, monkeypatch: pytest.MonkeyPatch) -> None:
    """Let the client give up after 0.1 s, however long the caller allows."""
    client = house.coordinator.client
    put, get = client.async_put, client.async_get

    async def short_put(path: str, body: Any, *, timeout: float = 0.1) -> Any:
        return await put(path, body, timeout=0.1)

    async def short_get(path: str, *, timeout: float = 0.1) -> Any:
        return await get(path, timeout=0.1)

    monkeypatch.setattr(client, "async_put", short_put)
    monkeypatch.setattr(client, "async_get", short_get)


@pytest.mark.parametrize(
    ("domain", "service", "device_id", "data", "before"),
    [
        ("switch", "turn_on", SWITCH, {}, "off"),
        ("light", "turn_on", DIMMER, {"brightness_pct": 60}, "off"),
        ("cover", "open_cover", COVER, {}, "closed"),
        ("cover", "stop_cover", COVER, {}, "closed"),
    ],
)
async def test_a_command_without_an_answer_is_sent_once(
    house: House,
    monkeypatch: pytest.MonkeyPatch,
    quick_checks: None,
    domain: str,
    service: str,
    device_id: str,
    data: dict[str, Any],
    before: str,
) -> None:
    """It may have reached the device: no second one, no estimate, no check."""
    _short_timeout(house, monkeypatch)
    house.gateway.delays[_state(device_id)] = 0.3
    with pytest.raises(HomeAssistantError) as raised:
        await house.call(domain, service, device_id, **data)
    assert raised.value.translation_key == "request_timeout"
    assert house.coordinator.available
    await asyncio.sleep(0.6)
    assert len(house.sent()) == 1
    assert house.state(device_id) == before
    # The radio is free again for the next device.
    del house.gateway.delays[_state(device_id)]
    await house.coordinator.async_turn_on(OTHER)
    assert house.sent(OTHER) == [ON]


async def test_a_command_whose_connection_broke_is_sent_once(
    house: House, quick_checks: None
) -> None:
    """The gateway took the command and then closed the connection."""
    house.gateway.drop_connection.add(_state(SWITCH))
    with pytest.raises(HomeAssistantError) as raised:
        await house.call("switch", "turn_on", SWITCH)
    # No answer came, so the outcome is as unknown as after a timeout.
    assert raised.value.translation_key == "request_timeout"
    await asyncio.sleep(0.4)
    assert house.sent() == [ON]
    assert house.state(SWITCH) == "off"


async def test_a_read_without_an_answer_is_sent_once(
    house: House, monkeypatch: pytest.MonkeyPatch
) -> None:
    _short_timeout(house, monkeypatch)
    house.gateway.delays[_configuration(COVER)] = 0.3
    with pytest.raises(HomeAssistantError) as raised:
        await house.coordinator.async_get_device_configuration(COVER)
    assert raised.value.translation_key == "request_timeout"
    await asyncio.sleep(0.4)
    assert house.radio() == [("GET", _configuration(COVER))]
    await house.coordinator.async_turn_on(SWITCH)
    assert house.sent() == [ON]


async def test_a_settings_write_without_an_answer_is_sent_once(
    house: House, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The device may have stored it: writing twice is not the same as once."""
    _short_timeout(house, monkeypatch)
    house.gateway.delays[_configuration(COVER)] = 0.3
    body = {
        "configuration": {"parameters": [{"key": "verticalMovementTime", "value": 21}]}
    }
    with pytest.raises(HomeAssistantError) as raised:
        await house.coordinator.async_set_device_configuration(COVER, body)
    assert raised.value.translation_key == "request_timeout"
    await asyncio.sleep(0.4)
    assert house.gateway.requests_to("PUT", _configuration(COVER)) == [body]
    assert house.radio() == [("PUT", _configuration(COVER))]


# ── An estimate holds until the device reports, and not for ever ────────────


async def test_a_report_confirms_the_estimate_and_saves_the_checks(
    house: House, quick_checks: None
) -> None:
    await house.call("switch", "turn_on", SWITCH)
    assert house.state(SWITCH) == "on"
    await house.report(SWITCH, ON)
    await asyncio.sleep(0.7)
    assert house.state(SWITCH) == "on"
    assert house.sent() == [ON]


async def test_without_a_report_the_device_is_asked_twice_and_the_estimate_goes(
    house: House, quick_checks: None
) -> None:
    await house.call("switch", "turn_on", SWITCH)
    assert house.state(SWITCH) == "on"
    await wait_until(lambda: len(house.sent()) == 3)
    assert house.sent(SWITCH) == [ON, QUERY, QUERY]
    # Still the estimate: the second check may be answered yet.
    assert house.state(SWITCH) == "on"
    await wait_until(lambda: house.state(SWITCH) == "off")
    await asyncio.sleep(0.3)
    assert house.sent() == [ON, QUERY, QUERY]
    assert house.coordinator.available


async def test_a_report_that_says_otherwise_wins_over_the_estimate(
    house: House, quick_checks: None
) -> None:
    await house.call("switch", "turn_on", SWITCH)
    await house.report(SWITCH, OFF)
    assert house.state(SWITCH) == "off"
    await asyncio.sleep(0.7)
    assert house.state(SWITCH) == "off"
    assert house.sent() == [ON]


@pytest.mark.parametrize(("reported", "shown"), [(ON, "on"), (OFF, "off")])
async def test_a_report_before_the_answer_counts(
    house: House,
    hold: Callable[..., Hold],
    quick_checks: None,
    reported: list[dict[str, Any]],
    shown: str,
) -> None:
    """The device can be faster than the acknowledgement of the gateway."""
    held = hold(lambda method, path: path == _state(SWITCH))
    command = asyncio.ensure_future(house.call("switch", "turn_on", SWITCH))
    await wait_until(lambda: len(house.sent()) == 1)
    await house.gateway.push(telegram(SWITCH, reported))
    held.release()
    assert await _finish(command) == [None]
    assert house.state(SWITCH) == shown
    await asyncio.sleep(0.7)
    assert house.state(SWITCH) == shown
    assert house.sent() == [ON]


async def test_a_report_of_another_device_confirms_nothing(
    house: House, quick_checks: None
) -> None:
    await house.call("switch", "turn_on", SWITCH)
    await house.report(OTHER, ON)
    assert house.state(OTHER) == "on"
    await wait_until(lambda: house.state(SWITCH) == "off")
    assert house.sent(SWITCH) == [ON, QUERY, QUERY]
    assert house.sent(OTHER) == []
    assert house.state(OTHER) == "on"


async def test_a_dimmer_goes_back_to_what_it_reported(
    house: House, quick_checks: None
) -> None:
    await house.report(DIMMER, [{"key": "dimValue", "value": 30}])
    assert house.attribute(DIMMER, "brightness") == round(30 * 255 / 100)
    await house.call("light", "turn_on", DIMMER, brightness_pct=80)
    assert house.attribute(DIMMER, "brightness") == round(80 * 255 / 100)
    sent = house.sent(DIMMER)[0]
    assert {"key": "dimValue", "value": "80"} in sent
    await wait_until(
        lambda: house.attribute(DIMMER, "brightness") == round(30 * 255 / 100)
    )
    assert house.sent(DIMMER) == [sent, QUERY, QUERY]


async def test_a_dimmer_report_confirms_the_estimate(
    house: House, quick_checks: None
) -> None:
    await house.call("light", "turn_on", DIMMER, brightness_pct=80)
    await house.report(DIMMER, [{"key": "dimValue", "value": 80}])
    await asyncio.sleep(0.7)
    assert house.state(DIMMER) == "on"
    assert house.attribute(DIMMER, "brightness") == round(80 * 255 / 100)
    assert len(house.sent()) == 1


async def test_a_rejected_command_estimates_nothing(
    house: House, quick_checks: None
) -> None:
    before = house.coordinator.last_command(SWITCH, 0)
    house.gateway.status[_state(SWITCH)] = 400
    with pytest.raises(HomeAssistantError) as raised:
        await house.call("switch", "turn_on", SWITCH)
    assert raised.value.translation_key == "request_rejected"
    await asyncio.sleep(0.4)
    assert house.state(SWITCH) == "off"
    assert house.sent() == [ON]
    # The device never got it, so it is not the last command either.
    assert house.coordinator.last_command(SWITCH, 0) == before


# ── A blind on its way: stop and the other direction ────────────────────────


class Clock:
    """The clock of the estimates: it stands still until a test sets it ahead."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self._now = USED_IN["monotonic"].monotonic()
        self.ahead = 0.0
        _replace(monkeypatch, "monotonic", self)

    def __call__(self) -> float:
        return self._now + self.ahead


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    return Clock(monkeypatch)


async def test_a_blind_shows_its_run_and_keeps_the_reported_position(
    house: House, clock: Clock
) -> None:
    assert house.state(COVER) == "closed"
    await house.call("cover", "open_cover", COVER)
    assert house.state(COVER) == "opening"
    assert house.coordinator.cover_goals == {(COVER, 0): 100}
    # Home Assistant counts the other way round: 0 is closed.
    assert house.attribute(COVER, "current_position") == 0
    assert house.sent() == [[{"key": "position", "value": "0"}]]


async def test_stop_on_the_way_shows_where_the_blind_should_be(
    house: House, clock: Clock
) -> None:
    await house.call("cover", "open_cover", COVER)
    clock.ahead += TRAVEL_SECONDS / 4
    await house.call("cover", "stop_cover", COVER)
    assert house.sent() == [[{"key": "position", "value": "0"}], STOP]
    assert house.coordinator.cover_goals == {}
    assert house.state(COVER) == "open"
    assert house.attribute(COVER, "current_position") == 25
    # The report of the blind is what counts in the end.
    await house.report(COVER, [{"key": "position", "value": 70}])
    assert house.attribute(COVER, "current_position") == 30
    assert house.state(COVER) == "open"


async def test_the_other_direction_on_the_way_starts_from_the_estimate(
    house: House, clock: Clock
) -> None:
    await house.call("cover", "open_cover", COVER)
    clock.ahead += TRAVEL_SECONDS / 2
    await house.call("cover", "close_cover", COVER)
    assert house.state(COVER) == "closing"
    assert house.coordinator.cover_goals == {(COVER, 0): 0}
    assert house.sent() == [
        [{"key": "position", "value": "0"}],
        [{"key": "position", "value": "100"}],
    ]
    # Half the way back is a quarter of the height above the bottom.
    clock.ahead += TRAVEL_SECONDS / 4
    await house.call("cover", "stop_cover", COVER)
    assert house.attribute(COVER, "current_position") == 25
    assert house.sent()[2] == STOP


async def test_a_report_at_the_target_ends_the_run(house: House, clock: Clock) -> None:
    await house.call("cover", "open_cover", COVER)
    await house.report(COVER, [{"key": "position", "value": 0}])
    assert house.state(COVER) == "open"
    assert house.coordinator.cover_goals == {}
    assert house.attribute(COVER, "current_position") == 100


async def test_a_run_ends_by_itself_at_the_target_when_no_report_comes(
    hass: HomeAssistant, gateway: FakeGateway, monkeypatch: pytest.MonkeyPatch
) -> None:
    """After the travel time and a little more the target is assumed."""
    _replace(monkeypatch, "COVER_END_STOP_GRACE_SECONDS", 0.1)
    _replace(monkeypatch, "COVER_RECONCILIATION_DELAYS", (0.1, 0.2))
    _replace(monkeypatch, "COVER_ESTIMATE_TIMEOUT", 0.5)
    gateway.devices = [
        device_object(
            COVER,
            "D2-05-00",
            states=[{"key": "position", "value": 100}],
            configuration={
                "parameters": [{"key": "verticalMovementTime", "value": 0.2}]
            },
        )
    ]
    await setup_bridge(hass, gateway)
    entity_id = await wait_for_entity(hass, "cover", f"AABB0011_{COVER}")
    await hass.services.async_call(
        "cover", "open_cover", {"entity_id": entity_id}, blocking=True
    )
    assert hass.states.get(entity_id).state == "opening"
    await wait_until(lambda: hass.states.get(entity_id).state == "open")
    assert hass.states.get(entity_id).attributes["current_position"] == 100
    # No report came: the blind is asked twice, then the report of before shows.
    await wait_until(lambda: hass.states.get(entity_id).state == "closed")
    assert [
        body["state"]["functions"] for body in gateway.requests_to("PUT", _state(COVER))
    ] == [[{"key": "position", "value": "0"}], QUERY, QUERY]


async def test_a_stop_of_a_blind_that_stands_changes_nothing_shown(
    house: House,
) -> None:
    await house.call("cover", "stop_cover", COVER)
    assert house.sent() == [STOP]
    assert house.state(COVER) == "closed"
    assert house.attribute(COVER, "current_position") == 0


# ── The event stream breaks and comes back ──────────────────────────────────


async def test_a_stream_that_ends_keeps_the_devices_usable(
    house: House, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The gateway still answers: nothing goes unavailable, commands go out."""
    _replace(monkeypatch, "STREAM_BACKOFF_INITIAL", 0.3)
    _replace(monkeypatch, "STREAM_BACKOFF_MAX", 0.3)
    opened = len(house.gateway.requests_to("GET", "/devices/stream"))
    await house.gateway.close_streams()
    assert house.gateway.stream_count == 0
    assert house.coordinator.available
    assert not house.coordinator.listening
    await house.call("switch", "turn_on", SWITCH)
    assert house.state(SWITCH) == "on"
    assert house.sent() == [ON]
    # What happened meanwhile comes with the list of the new stream.
    house.gateway.devices = _devices(switch="on", dim=55)
    await house.gateway.wait_for_stream()
    await wait_until(lambda: house.state(DIMMER) == "on")
    assert house.coordinator.listening
    assert len(house.gateway.requests_to("GET", "/devices/stream")) == opened + 1
    assert house.gateway.stream_count == 1


async def test_an_outage_drops_estimates_and_their_checks(
    house: House, quick_checks: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """After the gateway is back, the list tells the state; nobody asks late."""
    _replace(monkeypatch, "OUTBOUND_STATE_RECONCILIATION_DELAYS", (0.3, 0.4))
    await house.call("switch", "turn_on", SWITCH)
    assert house.state(SWITCH) == "on"
    await house.gateway.stop()
    await wait_until(lambda: house.state(SWITCH) == "unavailable")
    assert not house.coordinator.available
    assert house.coordinator.outages == 1
    await house.gateway.start()
    await wait_until(lambda: house.state(SWITCH) == "off")
    await asyncio.sleep(0.6)
    assert house.sent() == [ON]
    assert house.state(SWITCH) == "off"


async def test_an_outage_ends_the_run_of_a_blind(house: House) -> None:
    await house.call("cover", "open_cover", COVER)
    assert house.state(COVER) == "opening"
    await house.gateway.stop()
    await wait_until(lambda: house.state(COVER) == "unavailable")
    assert house.coordinator.cover_goals == {}
    house.gateway.devices = _devices(position=40)
    await house.gateway.start()
    await wait_until(lambda: house.state(COVER) == "open")
    assert house.attribute(COVER, "current_position") == 60


async def test_requests_waiting_at_an_outage_are_never_sent(
    house: House, hold: Callable[..., Hold]
) -> None:
    """Not even when the gateway is back before they would have had their turn."""
    coordinator = house.coordinator
    held = hold(lambda method, path: path == _state(SWITCH))
    running = asyncio.ensure_future(coordinator.async_turn_on(SWITCH))
    await wait_until(lambda: len(house.radio()) == 1)
    waiting = [
        asyncio.ensure_future(request)
        for request in (
            coordinator.async_turn_on(OTHER),
            coordinator.async_get_device_configuration(COVER),
            coordinator.async_query_device_status(DIMMER, background=True),
        )
    ]
    await asyncio.sleep(0.05)
    house.gateway.status["/devices/stream"] = 500
    await house.gateway.close_streams()
    await wait_until(lambda: not coordinator.available)
    del house.gateway.status["/devices/stream"]
    await wait_until(lambda: coordinator.available)
    # The radio was busy all the time, so nobody has had their turn yet.
    assert not any(request.done() for request in waiting)
    held.release()
    # What the gateway took and answered counts, the outage does not undo it.
    assert [r for r in await _finish(running) if isinstance(r, BaseException)] == []
    results = await _finish(*waiting)
    assert [_key(result) for result in results] == ["gateway_unavailable"] * 3
    await asyncio.sleep(0.1)
    assert house.radio() == [("PUT", _state(SWITCH))]
    # The radio is free for what is asked now.
    await coordinator.async_turn_on(OTHER)
    assert house.sent(OTHER) == [ON]


# ── Unloading in the middle of a request ────────────────────────────────────


def _requests(coordinator: OpusGreenNetCoordinator) -> dict[str, Callable[[], Any]]:
    return {
        "command": lambda: coordinator.async_turn_on(SWITCH),
        "query": lambda: coordinator.async_query_device_status(SWITCH),
        "read": lambda: coordinator.async_get_device_configuration(SWITCH),
        "write": lambda: coordinator.async_set_device_configuration(
            SWITCH, {"configuration": {"parameters": []}}
        ),
    }


@pytest.mark.parametrize("kind", ["command", "query", "read", "write"])
async def test_unloading_during_a_request_cancels_it_and_what_waits(
    house: House, hold: Callable[..., Hold], quick_checks: None, kind: str
) -> None:
    """The answer that comes late is thrown away, and nothing follows it."""
    coordinator = house.coordinator
    held = hold()
    running = asyncio.ensure_future(_requests(coordinator)[kind]())
    await wait_until(lambda: len(house.radio()) == 1)
    waiting = [
        asyncio.ensure_future(coordinator.async_turn_on(OTHER)),
        asyncio.ensure_future(coordinator.async_get_device_configuration(COVER)),
    ]
    await asyncio.sleep(0.05)
    assert await house.hass.config_entries.async_unload(house.entry.entry_id)
    assert house.entry.state is ConfigEntryState.NOT_LOADED
    assert coordinator.unloaded
    assert not coordinator.available
    held.release()
    results = await _finish(running, *waiting)
    assert [_key(result) for result in results] == ["request_cancelled"] * 3
    await asyncio.sleep(0.4)
    assert len(house.radio()) == 1
    # The gateway notices a stream nobody reads any more at its next write.
    await house.gateway.push({"header": {"content": "keepalive"}})
    await wait_until(lambda: house.gateway.stream_count == 0)


async def test_unloading_ends_what_waits_behind_commands_only(house: House) -> None:
    """Nobody is left to let the others go again."""
    coordinator = house.coordinator
    coordinator.async_commands_only(True)
    read = asyncio.ensure_future(coordinator.async_get_device_configuration(COVER))
    await asyncio.sleep(0.05)
    assert await house.hass.config_entries.async_unload(house.entry.entry_id)
    assert [_key(result) for result in await _finish(read)] == ["request_cancelled"]
    assert house.radio() == []


async def test_after_unloading_nothing_is_asked_or_withdrawn_any_more(
    house: House, quick_checks: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Checks and expiries that were planned do not fire."""
    _replace(monkeypatch, "OUTBOUND_STATE_RECONCILIATION_DELAYS", (0.4, 0.5))
    coordinator = house.coordinator
    await house.call("switch", "turn_on", SWITCH)
    await house.call("cover", "open_cover", COVER)
    assert await house.hass.config_entries.async_unload(house.entry.entry_id)
    await house.gateway.push({"header": {"content": "keepalive"}})
    await wait_until(lambda: house.gateway.stream_count == 0)
    count = len(house.gateway.requests)
    await asyncio.sleep(0.9)
    assert len(house.gateway.requests) == count
    assert house.gateway.stream_count == 0
    assert house.sent() == [ON, [{"key": "position", "value": "0"}]]
    assert coordinator.devices[COVER].channels[0].movement is None
    assert coordinator.cover_goals == {}


async def test_an_unloaded_coordinator_sends_nothing(house: House) -> None:
    coordinator = house.coordinator
    assert await house.hass.config_entries.async_unload(house.entry.entry_id)
    count = len(house.gateway.requests)
    results = await _finish(
        *(
            asyncio.ensure_future(request())
            for request in _requests(coordinator).values()
        )
    )
    assert [_key(result) for result in results] == ["request_cancelled"] * 4
    assert len(house.gateway.requests) == count


async def test_reloading_during_a_request_starts_clean(
    house: House, hold: Callable[..., Hold], quick_checks: None
) -> None:
    """The new coordinator has its own radio and one event stream."""
    old = house.coordinator
    held = hold(lambda method, path: path == _state(SWITCH))
    running = asyncio.ensure_future(old.async_turn_on(SWITCH))
    await wait_until(lambda: len(house.radio()) == 1)
    assert await house.hass.config_entries.async_reload(house.entry.entry_id)
    await house.gateway.wait_for_stream()
    new = house.coordinator
    assert new is not old
    assert new.available
    # The old request still waits at the gateway; the new radio is free.
    await new.async_turn_on(OTHER)
    assert house.sent(OTHER) == [ON]
    held.release()
    assert [_key(result) for result in await _finish(running)] == ["request_cancelled"]
    await asyncio.sleep(0.4)
    assert house.sent(SWITCH) == [ON]
    await house.gateway.push({"header": {"content": "keepalive"}})
    await wait_until(lambda: house.gateway.stream_count == 1)
    assert house.state(SWITCH) == "off"


async def _both(
    house: House,
    monkeypatch: pytest.MonkeyPatch,
    older: tuple[str, str, str, dict[str, Any]],
    newer: tuple[str, str, str, dict[str, Any]],
    by_hand: Context,
) -> list[object]:
    """Let an automation and then somebody command an output behind a read."""
    read = await _behind_a_read(house, monkeypatch)
    calls = [
        asyncio.ensure_future(house.call(*call[:3], context=context, **call[3]))
        for call, context in ((older, Context()), (newer, by_hand))
    ]
    results = await _finish(*calls)
    assert read.done()
    return results


@pytest.mark.parametrize(
    ("older", "newer", "sent"),
    [
        (("switch", "turn_on", SWITCH, {}), ("switch", "turn_off", SWITCH, {}), OFF),
        (
            ("cover", "close_cover", COVER, {}),
            ("cover", "open_cover", COVER, {}),
            [{"key": "position", "value": "0"}],
        ),
        (("cover", "close_cover", COVER, {}), ("cover", "stop_cover", COVER, {}), STOP),
    ],
)
async def test_the_newest_command_has_the_last_word(
    house: House,
    monkeypatch: pytest.MonkeyPatch,
    by_hand: Context,
    older: tuple[str, str, str, dict[str, Any]],
    newer: tuple[str, str, str, dict[str, Any]],
    sent: list[dict[str, str]],
) -> None:
    """A late automation must not undo what somebody asked for after it."""
    before = house.state(older[2])
    assert await _both(house, monkeypatch, older, newer, by_hand) == [None, None]
    assert house.sent() == [sent]
    assert house.coordinator._commands.diagnostics()["pending_commands"] == 0
    if newer[1] == "stop_cover":
        # Nothing is shown of a command that was not sent.
        assert house.state(older[2]) == before


@pytest.mark.parametrize("refused", [False, True])
@pytest.mark.parametrize(
    ("newer", "last"),
    [
        (
            ("cover", "set_cover_position", COVER, {"position": 50}),
            [{"key": "position", "value": "50"}],
        ),
        (("cover", "stop_cover", COVER, {}), STOP),
    ],
)
async def test_opening_a_blind_is_never_left_out(
    house: House,
    monkeypatch: pytest.MonkeyPatch,
    by_hand: Context,
    newer: tuple[str, str, str, dict[str, Any]],
    last: list[dict[str, str]],
    refused: bool,
) -> None:
    """It can be for the wind or a door, and the newer command can fail."""
    answer = house.gateway.status
    if refused:
        answer[_state(COVER)] = 500
    results = await _both(
        house, monkeypatch, ("cover", "open_cover", COVER, {}), newer, by_hand
    )
    if refused:
        assert [_key(result) for result in results] == ["request_rejected"] * 2
    else:
        assert results == [None, None]
    assert house.sent(COVER) == [[{"key": "position", "value": "0"}], last]


@pytest.mark.parametrize(
    ("older", "newer", "replaced"),
    [
        ({"angle": 30}, {}, False),
        ({"angle": 30}, {"angle": 40}, True),
        ({}, {"angle": 40}, True),
        ({"repositioning": "firstUp"}, {}, False),
    ],
)
async def test_a_late_position_goes_only_if_the_newer_one_says_as_much(
    house: House,
    monkeypatch: pytest.MonkeyPatch,
    older: dict[str, Any],
    newer: dict[str, Any],
    replaced: bool,
) -> None:
    await _behind_a_read(house, monkeypatch)
    send = house.coordinator.async_set_cover_position
    await _finish(
        asyncio.ensure_future(send(COVER, 50, **older)),
        asyncio.ensure_future(send(COVER, 60, **newer)),
    )
    sent = house.sent(COVER)
    assert sent[-1][0] == {"key": "position", "value": "60"}
    assert len(sent) == (1 if replaced else 2)


async def test_a_dimmer_switched_off_last_stays_off(
    house: House, monkeypatch: pytest.MonkeyPatch, by_hand: Context
) -> None:
    older = ("light", "turn_on", DIMMER, {"brightness_pct": 40})
    newer = ("light", "turn_off", DIMMER, {})
    assert await _both(house, monkeypatch, older, newer, by_hand) == [None, None]
    (command,) = house.sent(DIMMER)
    assert {"key": "dimValue", "value": "0"} in command


async def test_commands_for_other_outputs_are_all_sent(
    house: House, monkeypatch: pytest.MonkeyPatch, by_hand: Context
) -> None:
    older = ("switch", "turn_on", SWITCH, {})
    newer = ("cover", "stop_cover", COVER, {})
    assert await _both(house, monkeypatch, older, newer, by_hand) == [None, None]
    assert sorted(map(str, house.sent())) == sorted(map(str, [ON, STOP]))


async def test_quick_commands_for_one_output_are_all_sent(house: House) -> None:
    """Only a late command is replaced: on and off can be a pulse."""
    house.gateway.delays[_state(OTHER)] = 0.1
    await _finish(
        *(
            asyncio.ensure_future(house.call("switch", service, device))
            for service, device in (
                ("turn_on", OTHER),
                ("turn_on", SWITCH),
                ("turn_off", SWITCH),
            )
        )
    )
    assert house.sent(SWITCH) == [ON, OFF]
