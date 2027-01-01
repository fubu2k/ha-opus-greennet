"""Settings and links on their own, without a coordinator or a gateway."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from custom_components.opus_greennet.api import (
    PRIORITY_COMMAND,
    OpusConnectionError,
    OpusTimeoutError,
)
from custom_components.opus_greennet.const import SETTING_CACHE_GUARD_SECONDS
from custom_components.opus_greennet.enocean_device import EnOceanDevice
from custom_components.opus_greennet.gateway import setting_guards
from custom_components.opus_greennet.gateway.errors import request_error
from custom_components.opus_greennet.gateway.links import DeviceLinks
from custom_components.opus_greennet.gateway.radio import RadioChannel, RequestValidity
from custom_components.opus_greennet.gateway.radio_journal import RadioJournal
from custom_components.opus_greennet.gateway.setting_guards import SettingGuards
from custom_components.opus_greennet.gateway.settings import DeviceSettings

DEVICE = "DEV1"
HOLDING = "maxHoldingTime"
TRAVEL = "verticalMovementTime"
LINK = {"deviceId": "FFFFFF01", "channel": 0}


class Actuator:
    """A client that stores what is written and gives it back when asked."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, str, object]] = []
        self.settings: dict[str, object] = {}
        self.other: dict[str, object] = {}
        self.write_error: Exception | None = None
        self.read_error: Exception | None = None
        self.on_read: Callable[[], None] = lambda: None

    @property
    def writes(self) -> list[tuple[str, str, object]]:
        return [request for request in self.sent if request[0] != "GET"]

    async def async_get(self, path: str, **_: object) -> dict[str, Any]:
        self.sent.append(("GET", path, None))
        self.on_read()
        if self.read_error is not None:
            raise self.read_error
        if path.endswith("/configuration"):
            parameters = [{"key": k, "value": v} for k, v in self.settings.items()]
            return {"configuration": {"parameters": parameters}}
        return dict(self.other)

    async def async_put(self, path: str, body: Any, **_: object) -> dict[str, Any]:
        self.sent.append(("PUT", path, body))
        await asyncio.sleep(0)
        if self.write_error is not None:
            raise self.write_error
        if "configuration" in body:
            for item in body["configuration"]["parameters"]:
                self.settings[item["key"]] = item["value"]
        else:
            self.other.update(body)
        return {}

    async def async_post(self, path: str, body: Any, **_: object) -> dict[str, Any]:
        self.sent.append(("POST", path, body))
        return {}


class Parts:
    """Settings and links with what the coordinator would give them."""

    def __init__(self) -> None:
        self.allowed = True
        self.firmware: object = "1.21.30"
        self.shown: list[str] = []
        self.device = EnOceanDevice(DEVICE, "Blind", [{"eep": "D2-05-02"}])
        self.device.update_reported_settings({HOLDING, TRAVEL, "routingTime"})
        self.devices = {DEVICE: self.device}
        self.client = Actuator()
        self.radio = RadioChannel(
            RadioJournal(str),
            validity=lambda _: RequestValidity(lambda: None, lambda: None),
            translate_error=lambda err, device_id: request_error(
                "request_timeout"
                if isinstance(err, OpusTimeoutError)
                else "gateway_unavailable",
                device_id,
            ),
        )
        self.guards = SettingGuards()
        common: dict[str, Any] = {
            "get_device": self.devices.get,
            "firmware": lambda: self.firmware,
            "require_write_access": self._require,
            "show": lambda device: self.shown.append(device.device_id),
        }
        client: Any = self.client
        self.settings = DeviceSettings(client, self.radio, self.guards, **common)
        self.links = DeviceLinks(client, self.radio, "AABBCCDD", **common)

    def _require(self, _device_id: str) -> None:
        if not self.allowed:
            raise ServiceValidationError("off")


@pytest.fixture
def parts() -> Parts:
    return Parts()


type Write = Callable[[Parts], Awaitable[object]]

WRITES: dict[str, Write] = {
    "configuration": lambda p: p.settings.async_set_device_configuration(
        DEVICE, {"configuration": {"parameters": [{"key": HOLDING, "value": 5}]}}
    ),
    "parameter": lambda p: p.settings.async_set_device_parameter(
        DEVICE, HOLDING, 5, step=1
    ),
    "option": lambda p: p.settings.async_set_device_option(DEVICE, HOLDING, "x"),
    "routing": lambda p: p.settings.async_set_device_option(
        DEVICE, "routingTime", "on"
    ),
    "repeater": lambda p: p.settings.async_set_device_option(
        DEVICE, "repeaterState", "level1"
    ),
    "blind times": lambda p: p.settings.async_set_blind_times(
        DEVICE, {TRAVEL: 20.0, HOLDING: 25.0}
    ),
    "name": lambda p: p.settings.async_rename_gateway_device(DEVICE, "Blind"),
    "links": lambda p: p.links.async_set_device_link_tables(
        DEVICE, {"inbound": [LINK]}
    ),
}


# ── write access ───────────────────────────────────────────────────────────


@pytest.mark.parametrize("write", WRITES.values(), ids=WRITES)
async def test_nothing_is_written_without_write_access(
    parts: Parts, write: Write
) -> None:
    parts.allowed = False
    with pytest.raises(ServiceValidationError):
        await write(parts)
    assert parts.client.sent == []


@pytest.mark.parametrize("write", WRITES.values(), ids=WRITES)
async def test_write_access_withdrawn_while_waiting_stops_the_write(
    parts: Parts, write: Write
) -> None:
    """The access counts at the moment of sending, not when somebody asked."""
    release = asyncio.Event()

    async def busy() -> dict[str, Any]:
        await release.wait()
        return {}

    command = asyncio.ensure_future(
        parts.radio.async_request(
            "OTHER", busy, priority=PRIORITY_COMMAND, kind="command"
        )
    )
    await asyncio.sleep(0)
    waiting = asyncio.ensure_future(write(parts))
    for _ in range(5):
        await asyncio.sleep(0)
    assert parts.radio.queue_depth == 1

    parts.allowed = False
    release.set()
    await command
    with pytest.raises(ServiceValidationError):
        await waiting
    assert parts.client.sent == []
    # Another write can follow.
    parts.allowed = True
    await parts.settings.async_set_device_parameter(DEVICE, HOLDING, 7, step=1)
    assert parts.client.settings == {HOLDING: 7}


# ── one write, one read ────────────────────────────────────────────────────


async def test_a_setting_is_shown_once_the_device_confirms_it(parts: Parts) -> None:
    await parts.settings.async_set_device_parameter(DEVICE, HOLDING, 4.9, step=1)
    assert [method for method, _, _ in parts.client.sent] == ["PUT", "GET"]
    assert parts.device.setting_reading(HOLDING) == 5
    assert parts.shown == [DEVICE]


async def test_a_read_started_during_the_read_back_is_dropped(parts: Parts) -> None:
    """The button was pressed after the write, but before its outcome was known."""
    pressed: list[asyncio.Task[None]] = []

    def press_once() -> None:
        if pressed:
            # What the later read finds must not replace the confirmed value.
            parts.client.settings[HOLDING] = 9
            return
        pressed.append(
            asyncio.Task(
                parts.settings.async_reread_device_settings(DEVICE),
                loop=asyncio.get_running_loop(),
                eager_start=True,
            )
        )

    parts.client.on_read = press_once
    await parts.settings.async_set_device_parameter(DEVICE, HOLDING, 5, step=1)
    await pressed[0]

    # The read was made, but what it found counts for nothing.
    assert len([sent for sent in parts.client.sent if sent[0] == "GET"]) > 1
    assert parts.device.setting_reading(HOLDING) == 5
    assert parts.device.settings_read_at is None


@pytest.mark.parametrize("name", ["parameter", "repeater", "blind times", "links"])
async def test_a_write_without_an_answer_is_not_repeated(
    parts: Parts, name: str
) -> None:
    parts.client.write_error = OpusTimeoutError("no answer")
    with pytest.raises(HomeAssistantError) as raised:
        await WRITES[name](parts)
    assert raised.value.translation_key == "request_timeout"
    assert len(parts.client.sent) == 1
    assert parts.shown == []


async def test_a_lost_read_back_leaves_the_setting_unconfirmed(parts: Parts) -> None:
    parts.client.read_error = OpusConnectionError("gone")
    with pytest.raises(HomeAssistantError) as raised:
        await WRITES["parameter"](parts)
    assert raised.value.translation_key == "parameter_not_confirmed"
    assert len(parts.client.writes) == 1
    assert parts.device.setting_reading(HOLDING) is None


async def test_two_writes_to_a_device_do_not_mix(parts: Parts) -> None:
    await asyncio.gather(WRITES["parameter"](parts), WRITES["blind times"](parts))
    assert [method for method, _, _ in parts.client.sent] == ["PUT", "GET"] * 2


@pytest.mark.parametrize("name", ["configuration", "parameter", "repeater"])
@pytest.mark.parametrize("error", [None, OpusTimeoutError("no answer")])
async def test_only_writes_that_are_going_on_are_counted(
    parts: Parts, name: str, error: Exception | None
) -> None:
    def on_their_way() -> object:
        return parts.settings.diagnostics()["writes_on_their_way"]

    parts.client.write_error = error
    write = asyncio.ensure_future(WRITES[name](parts))
    while not parts.client.writes:
        assert not write.done()
        await asyncio.sleep(0)
    assert on_their_way() == 1

    # Forgetting the device does not end the request.
    parts.settings.forget(DEVICE)
    assert on_their_way() == 1

    await asyncio.gather(write, return_exceptions=True)
    assert on_their_way() == 0


async def test_a_read_that_overlaps_a_write_changes_nothing(parts: Parts) -> None:
    parts.client.settings = {HOLDING: 3}
    parts.client.on_read = lambda: parts.settings._note_write(DEVICE)
    await parts.settings.async_reread_device_settings(DEVICE)
    document = await parts.settings.async_read_and_show_settings(DEVICE)
    assert document["configuration"]
    assert parts.shown == []
    assert parts.device.setting_reading(HOLDING) is None


# ── links ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "tables", [{"inbound": []}, {"inbound": [LINK], "outbound": []}]
)
async def test_an_empty_link_list_is_never_written(
    parts: Parts, tables: dict[str, Any]
) -> None:
    with pytest.raises(ServiceValidationError) as raised:
        await parts.links.async_set_device_link_tables(DEVICE, tables)
    assert raised.value.translation_key == "empty_link_table"
    assert parts.client.sent == []


async def test_links_show_the_gateway_only_where_it_is_asked_for(parts: Parts) -> None:
    parts.client.other = {"linkTables": {"inbound": [{"deviceId": "AABBCCDD"}]}}
    masked = await parts.links.async_get_device_link_tables(DEVICE)
    assert "AABBCCDD" not in str(masked)
    plain = await parts.links.async_get_device_link_tables(DEVICE, mask=False)
    assert "AABBCCDD" in str(plain)
    assert parts.shown == [DEVICE] * 2


async def test_older_firmware_is_not_asked_for_what_it_does_not_know(
    parts: Parts,
) -> None:
    parts.firmware = "1.20.0"
    with pytest.raises(ServiceValidationError):
        await parts.links.async_get_device_link_table_capacity(DEVICE)
    with pytest.raises(ServiceValidationError):
        await parts.settings.async_get_device_key_overrides(DEVICE)
    assert parts.client.sent == []


# ── protection of confirmed settings ───────────────────────────────────────


def _listed(value: object) -> list[dict[str, object]]:
    return [{"key": HOLDING, "value": value}]


async def test_the_value_before_a_write_does_not_come_back(
    parts: Parts, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = [100.0]
    monkeypatch.setattr(setting_guards, "monotonic", lambda: now[0])
    for value in (3, 5):
        await parts.settings.async_set_device_parameter(DEVICE, HOLDING, value, step=1)
    assert parts.guards.without_stale(DEVICE, _listed(3)) == []
    now[0] += SETTING_CACHE_GUARD_SECONDS + 1
    assert parts.guards.without_stale(DEVICE, _listed(3)) == _listed(3)


async def test_a_new_value_or_a_read_ends_the_protection(parts: Parts) -> None:
    parts.guards.protect(DEVICE, HOLDING, 3, 5)
    assert parts.guards.without_stale(DEVICE, _listed(9)) == _listed(9)
    assert parts.guards.without_stale(DEVICE, _listed(3)) == _listed(3)

    parts.guards.protect(DEVICE, HOLDING, 3, 5)
    parts.client.settings = {HOLDING: 5}
    await parts.settings.async_reread_device_settings(DEVICE)
    assert parts.guards.without_stale(DEVICE, _listed(3)) == _listed(3)


async def test_a_removed_device_leaves_nothing_behind(parts: Parts) -> None:
    await WRITES["parameter"](parts)
    parts.guards.protect(DEVICE, HOLDING, 3, 5)
    parts.guards.forget(DEVICE)
    parts.settings.forget(DEVICE)
    assert parts.guards.without_stale(DEVICE, _listed(3)) == _listed(3)
    assert DEVICE not in parts.settings._writes
