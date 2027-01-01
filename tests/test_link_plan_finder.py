"""Finding a wall switch by pressing it: what is reported, to whom, for how long."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Any

import aiohttp
import pytest
from homeassistant.auth.models import User
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant

from custom_components.opus_greennet.const import DOMAIN
from custom_components.opus_greennet.link_plan import finder
from custom_components.opus_greennet.link_plan.finder import (
    COMMAND_FIND,
    async_find_button,
    button_action,
)
from custom_components.opus_greennet.link_plan.plan import DATA_KEYS, async_build_plan
from tests.fake_gateway import EURID, FakeGateway, device_object, telegram
from tests.ha_helpers import setup_bridge, wait_until
from tests.test_link_plan import ACTUATOR, SWITCH, _actuator, _entry, admin

__all__ = ["admin"]

UNKNOWN = "FE0099AA"


def _press(device_id: str, button: str = "buttonA0", value: str = "pressed") -> Any:
    return telegram(device_id, [{"key": button, "value": value}])


def _raw(device_id: str, data: str = "50", rorg: str = "F6") -> dict[str, Any]:
    """A telegram the gateway has no profile for."""
    document = telegram(device_id, [], telegramInfo={"rorg": rorg, "data": data})
    del document["telegram"]["functions"]
    return document


class Search:
    """A running search and what it reported."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry[Any]) -> None:
        self.events: list[dict[str, Any]] = []
        self.stop: Callable[[], None] = async_find_button(
            hass, entry, self.events.append
        )

    @property
    def presses(self) -> list[tuple[str, str | None, str | None]]:
        return [
            (event["device"]["id"], event["rocker"], event["button"])
            for event in self.events
            if event["event"] == "press"
        ]


@asynccontextmanager
async def _search(
    hass: HomeAssistant, gateway: FakeGateway, *devices: dict[str, Any]
) -> AsyncIterator[Search]:
    gateway.devices = list(devices)
    entry = await setup_bridge(hass, gateway)
    await gateway.wait_for_stream()
    search = Search(hass, entry)
    try:
        yield search
    finally:
        search.stop()


async def test_a_press_names_the_switch_and_its_rocker(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    async with _search(
        hass,
        gateway,
        device_object(SWITCH, "F6-02-01", friendly_id="Switch hall"),
        _actuator(_entry(SWITCH, rocker="A0AI")),
    ) as search:
        assert search.events == [{"event": "start", "seconds": 60}]
        gateway.requests.clear()
        await gateway.push(_press(SWITCH))
        await gateway.push(_press(SWITCH, value="released"))
        await gateway.push(_press(SWITCH, "buttonBI"))
        await gateway.push(_press(SWITCH, "multipleButtons"))
        await wait_until(lambda: len(search.presses) == 3)
        assert search.presses == [
            (SWITCH, "A", "A0"),
            (SWITCH, "B", "BI"),
            (SWITCH, "several", None),
        ]
        assert search.events[1]["device"]["name"] == "Switch hall"
        (plan,) = async_build_plan(hass)
        (listed,) = (d for d in plan["devices"] if d["key"] == SWITCH)
        described = search.events[1]["device"]
        for field in ("key", "id", "name", "area", "kind", "state"):
            assert described[field] == listed[field]
        # Listening is all it does; only the regular health check may run.
        assert {path for _, path, _ in gateway.requests} <= {"/system/uptime"}


async def test_a_release_alone_still_shows_the_switch(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """The gateway may not have received the press."""
    async with _search(hass, gateway, device_object(SWITCH, "F6-02-01")) as search:
        await gateway.push(_press(SWITCH, value="released"))
        await gateway.push(_press(SWITCH, value="released"))
        await gateway.push(_press(SWITCH, "buttonBI", "released"))
        await gateway.push(_press(SWITCH, "buttonBI"))
        await wait_until(lambda: len(search.presses) == 2)
        # The radio telegram of a release names no button.
        assert search.presses == [(SWITCH, None, None), (SWITCH, "B", "BI")]


async def test_overlapping_buttons_are_no_new_presses(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    async with _search(hass, gateway, device_object(SWITCH, "F6-02-01")) as search:
        for button, value in (
            ("buttonA0", "pressed"),
            ("multipleButtons", "pressed"),
            ("multipleButtons", "released"),
            ("buttonA0", "released"),
            ("buttonA0", "released"),
            ("buttonBI", "pressed"),
        ):
            await gateway.push(_press(SWITCH, button, value))
        await wait_until(lambda: len(search.presses) == 3)
        assert search.presses == [
            (SWITCH, "A", "A0"),
            (SWITCH, "several", None),
            (SWITCH, "B", "BI"),
        ]


async def test_what_is_no_button_is_left_out(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    detector = device_object("0181AA01", ["A5-04-01", "F6-02-01"])
    async with _search(
        hass, gateway, detector, _actuator(), device_object(SWITCH, "F6-02-01")
    ) as search:
        coordinator = next(
            iter(hass.config_entries.async_entries(DOMAIN))
        ).runtime_data.coordinator
        # A motion detector sends its motion as a button.
        if not coordinator.devices["0181AA01"].is_opus_motion_detector:
            pytest.fail("the test device is no motion detector")
        await gateway.push(_press("0181AA01", "buttonAI"))
        await gateway.push(telegram(ACTUATOR, [{"key": "switch", "value": "on"}]))
        # A command, not a press.
        await gateway.push(
            telegram(SWITCH, [{"key": "buttonA0", "value": "pressed"}], direction="to")
        )
        # The gateway itself, whose address is its password.
        await gateway.push(_press(EURID))
        await gateway.push(_press(SWITCH, "buttonBI"))
        await wait_until(lambda: bool(search.presses))
        assert search.presses == [(SWITCH, "B", "BI")]


async def test_a_button_of_an_actuator_is_reported(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    async with _search(hass, gateway, _actuator()) as search:
        await gateway.push(_press(ACTUATOR))
        await wait_until(lambda: bool(search.presses))
        assert search.events[1]["device"]["kind"] == "switch"


async def test_an_unknown_switch_shows_only_the_end_of_its_address(
    hass: HomeAssistant, gateway: FakeGateway, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger="custom_components.opus_greennet")
    async with _search(
        hass, gateway, _actuator(_entry(UNKNOWN, rocker="B0BI"))
    ) as search:
        await gateway.push(_press(UNKNOWN.lower(), "buttonB0"))
        await gateway.push(_raw("FE0077CC"))
        await gateway.push(_raw("FE0077CC", "00"))
        await gateway.push(_raw("FE0077DD"))
        await wait_until(lambda: len(search.presses) == 3)
        assert search.presses == [
            ("…99AA", "B", "B0"),
            ("…77CC", None, None),
            ("…77DD", None, None),
        ]
        linked, first, second = (event["device"] for event in search.events[1:])
        assert {linked["kind"], first["kind"], second["kind"]} == {"button"}
        assert {linked["state"], first["state"], second["state"]} == {"unknown"}
        keys = [linked["key"], first["key"], second["key"]]
        assert len(set(keys)) == 3
        # Random, so a key never names another device after a restart.
        assert all(re.fullmatch("unknown-[0-9a-f]{16}", key) for key in keys)
        # Only a sender that is in a link table is remembered after the search.
        assert list(hass.data[DATA_KEYS]) == [UNKNOWN.casefold()]
        assert [d["key"] for d in async_build_plan(hass)[0]["devices"]][1:] == [
            linked["key"]
        ]
        # The page finds the links of the unknown switch by this key.
        (plan,) = async_build_plan(hass)
        assert [link["source"] for link in plan["links"]] == [linked["key"]]
        text = json.dumps(search.events).upper()
        for hidden in (UNKNOWN, "FE0077CC", "FE0077DD", EURID):
            assert hidden not in text
        await wait_until(lambda: "is not known to the gateway" in caplog.text)
        assert UNKNOWN not in caplog.text.upper()


@pytest.mark.parametrize(
    ("document", "known", "expected"),
    [
        (_raw(SWITCH), False, (None, "pressed")),
        (_raw(SWITCH, "0"), False, (None, "released")),
        (_raw(SWITCH, rorg="A5"), False, None),
        # A known device has a profile, so this is something else.
        (_raw(SWITCH), True, None),
        (telegram(SWITCH, [{"key": "handle", "value": "open"}]), False, None),
        (_press(SWITCH, value="held"), True, None),
    ],
)
def test_button_action(
    document: dict[str, Any], known: bool, expected: tuple[str | None, str] | None
) -> None:
    assert button_action(document["telegram"], known=known) == expected


def test_one_function_without_a_list() -> None:
    data = {"functions": {"key": "buttonC0", "value": "pressed"}}
    assert button_action(data, known=True) == ("buttonC0", "pressed")


async def test_the_search_ends_by_itself(
    hass: HomeAssistant, gateway: FakeGateway, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(finder, "SEARCH_SECONDS", 0.05)
    async with _search(hass, gateway, device_object(SWITCH, "F6-02-01")) as search:
        await wait_until(lambda: len(search.events) == 2)
        assert search.events[1] == {"event": "end", "interrupted": False}
        await gateway.push(_press(SWITCH))
        assert search.presses == []


@pytest.mark.parametrize("unload", [False, True])
async def test_the_end_says_that_the_connection_was_lost(
    hass: HomeAssistant,
    gateway: FakeGateway,
    monkeypatch: pytest.MonkeyPatch,
    unload: bool,
) -> None:
    """The search ends right away instead of waiting for a press in vain."""
    monkeypatch.setattr(finder, "CHECK_INTERVAL", timedelta(seconds=0.05))
    async with _search(hass, gateway, device_object(SWITCH, "F6-02-01")) as search:
        if unload:
            (entry,) = hass.config_entries.async_entries(DOMAIN)
            await hass.config_entries.async_unload(entry.entry_id)
        else:
            await gateway.close_streams()
        await wait_until(lambda: len(search.events) == 2)
        assert search.events[1] == {"event": "end", "interrupted": True}


async def test_a_telegram_while_the_entry_is_not_loaded_is_left_out(
    hass: HomeAssistant, gateway: FakeGateway, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with _search(hass, gateway, device_object(SWITCH, "F6-02-01")) as search:
        (entry,) = hass.config_entries.async_entries(DOMAIN)
        coordinator = entry.runtime_data.coordinator
        with monkeypatch.context() as patch:
            patch.setitem(entry.__dict__, "state", ConfigEntryState.SETUP_IN_PROGRESS)
            coordinator._telegrams.handle(_press(SWITCH)["telegram"])
        assert search.presses == []


async def test_a_failing_listener_does_not_stop_the_devices(
    hass: HomeAssistant, gateway: FakeGateway, caplog: pytest.LogCaptureFixture
) -> None:
    async with _search(hass, gateway, _actuator()):
        (entry,) = hass.config_entries.async_entries(DOMAIN)
        coordinator = entry.runtime_data.coordinator

        def broken(_telegram: Any) -> None:
            raise ValueError("broken")

        stop = coordinator.async_listen_to_telegrams(broken)
        await gateway.push(telegram(ACTUATOR, [{"key": "switch", "value": "on"}]))
        await wait_until(lambda: "A listener to OPUS telegrams failed" in caplog.text)
        assert coordinator.devices[ACTUATOR].channels[0].is_on
        assert gateway.stream_count == 1
        stop()
        stop()


# ── Command ──────────────────────────────────────────────────────────────────


@asynccontextmanager
async def _socket(
    hass: HomeAssistant, user: User
) -> AsyncIterator[aiohttp.ClientWebSocketResponse]:
    refresh = await hass.auth.async_create_refresh_token(
        user,
        client_id="http://localhost/",
        access_token_expiration=timedelta(minutes=5),
    )
    url = f"http://127.0.0.1:{hass.http.server_port}"
    async with (
        aiohttp.ClientSession() as session,
        session.ws_connect(f"{url}/api/websocket") as ws,
    ):
        await ws.receive_json()
        token = hass.auth.async_create_access_token(refresh)
        await ws.send_json({"type": "auth", "access_token": token})
        assert (await ws.receive_json())["type"] == "auth_ok"
        yield ws


def _listeners(entry: ConfigEntry[Any]) -> int:
    """Return how many searches listen to telegrams."""
    # One more remembers the last press of each button all the time.
    return len(entry.runtime_data.coordinator._telegrams._listeners) - 1


async def test_the_command_reports_until_it_is_stopped_or_the_page_is_closed(
    hass: HomeAssistant, gateway: FakeGateway, admin: User
) -> None:
    # Half an emoji cannot be sent to the browser.
    gateway.devices = [device_object(SWITCH, "F6-02-01", friendly_id="Hall \ud83d")]
    entry = await setup_bridge(hass, gateway)
    await gateway.wait_for_stream()
    await hass.http.start()
    message = {"type": COMMAND_FIND, "entry_id": entry.entry_id}
    async with _socket(hass, admin) as ws:
        await ws.send_json({"id": 1, **message})
        assert (await ws.receive_json())["success"]
        assert (await ws.receive_json())["event"] == {"event": "start", "seconds": 60}
        await gateway.push(_press(SWITCH))
        event = (await ws.receive_json(timeout=10))["event"]
        assert (event["device"]["name"], event["button"]) == ("Hall", "A0")
        await ws.send_json({"id": 2, "type": "unsubscribe_events", "subscription": 1})
        assert (await ws.receive_json())["success"]
        assert _listeners(entry) == 0

        await ws.send_json({"id": 3, **message})
        assert (await ws.receive_json())["success"]
        assert _listeners(entry) == 1
    await wait_until(lambda: _listeners(entry) == 0)


async def test_who_and_what_is_refused(
    hass: HomeAssistant, gateway: FakeGateway, admin: User
) -> None:
    entry = await setup_bridge(hass, gateway)
    await gateway.wait_for_stream()
    await hass.http.start()
    user = await hass.auth.async_create_user("User", group_ids=["system-users"])

    async def code(who: User, entry_id: str) -> str:
        async with _socket(hass, who) as ws:
            await ws.send_json({"id": 1, "type": COMMAND_FIND, "entry_id": entry_id})
            return str((await ws.receive_json())["error"]["code"])

    assert await code(user, entry.entry_id) == "unauthorized"
    assert await code(admin, "missing") == "not_connected"
    entry.runtime_data.coordinator._connection._stream_connected = False
    assert await code(admin, entry.entry_id) == "not_connected"
    assert _listeners(entry) == 0
    await hass.config_entries.async_unload(entry.entry_id)
    assert await code(admin, entry.entry_id) == "not_connected"


async def test_a_user_who_is_no_administrator_any_more_sees_no_presses(
    hass: HomeAssistant, gateway: FakeGateway, admin: User
) -> None:
    gateway.devices = [device_object(SWITCH, "F6-02-01")]
    entry = await setup_bridge(hass, gateway)
    await gateway.wait_for_stream()
    await hass.http.start()
    former = await hass.auth.async_create_user("Former", group_ids=["system-admin"])
    async with _socket(hass, former) as ws:
        await ws.send_json({"id": 1, "type": COMMAND_FIND, "entry_id": entry.entry_id})
        assert (await ws.receive_json())["success"]
        assert _listeners(entry) == 1
        await hass.auth.async_update_user(former, group_ids=["system-users"])
        await gateway.push(_press(SWITCH))
        await wait_until(lambda: _listeners(entry) == 0, 1)
