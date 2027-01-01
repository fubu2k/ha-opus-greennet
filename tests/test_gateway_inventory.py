"""The devices of one gateway on their own, without a coordinator."""

from __future__ import annotations

import asyncio
from typing import Any
from unittest.mock import MagicMock

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import issue_registry as ir

from custom_components.opus_greennet.api import (
    OpusAuthError,
    OpusConnectionError,
    OpusTimeoutError,
)
from custom_components.opus_greennet.const import DOMAIN
from custom_components.opus_greennet.gateway.device_notices import DeviceNotices
from custom_components.opus_greennet.gateway.inventory import (
    UNKNOWN_DEVICE_LOOKUPS,
    UNKNOWN_DEVICE_LOOKUPS_WAITING,
    DeviceInventory,
)
from custom_components.opus_greennet.gateway.pairing import (
    DeviceInventoryError,
    DevicePairing,
)
from tests.fake_gateway import device_object

EAG_ID = "AABB0011"
LAMP = "DEV1"
OTHER = "DEV2"
ON = [{"key": "switch", "value": "on"}]
OFF = [{"key": "switch", "value": "off"}]


class Client:
    """Answers from a dictionary; ``hold`` keeps every answer back."""

    def __init__(self) -> None:
        self.answers: dict[str, Any] = {}
        self.sent: list[tuple[str, str]] = []
        self.hold: asyncio.Event | None = None

    async def _answer(self, method: str, path: str) -> dict[str, Any]:
        self.sent.append((method, path))
        if self.hold is not None:
            await self.hold.wait()
        answer = self.answers.get(path, {})
        if isinstance(answer, Exception):
            raise answer
        return dict(answer)

    async def async_get(self, path: str) -> dict[str, Any]:
        return await self._answer("GET", path)

    async def async_post(self, path: str, _body: object) -> dict[str, Any]:
        return await self._answer("POST", path)


class Bench:
    """An inventory and everything it told, in order."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.client = Client()
        self.told: list[str] = []
        self.available = True

        def tell(what: str) -> Any:
            return lambda *args: self.told.append(
                f"{what} {getattr(args[0], 'device_id', args[0])}" if args else what
            )

        client: Any = self.client
        self.inventory = DeviceInventory(
            hass,
            client,
            EAG_ID,
            DeviceNotices(hass, EAG_ID, "entry"),
            config_entry_id="entry",
            get_profile=lambda _: None,
            local_travel_times=None,
            without_stale=lambda _, functions: functions,
            is_available=lambda: self.available,
            show=tell("show"),
            on_discovered=tell("discovered"),
            on_listed=tell("listed"),
            on_new_start=tell("new start"),
            on_deleted=tell("deleted"),
            on_availability_changed=tell("availability"),
            on_auth_refused=tell("login refused"),
        )

    def list(self, *devices: dict[str, Any], **options: Any) -> None:
        document = {"devices": [*devices]}
        self.inventory.apply_list(document, **{"authoritative": True, **options})

    def notices(self) -> list[str]:
        issues = ir.async_get(self.hass).issues
        return [key for domain, key in issues if domain == DOMAIN]


@pytest.fixture
def bench(hass: HomeAssistant) -> Bench:
    return Bench(hass)


def _lamp(device_id: str = LAMP, states: Any = ON) -> dict[str, Any]:
    return device_object(device_id, "D2-01-01", states=states)


# ── lists ──────────────────────────────────────────────────────────────────


async def test_a_device_missing_from_a_list_stays(bench: Bench) -> None:
    bench.list(_lamp(), _lamp(OTHER))
    lamp = bench.inventory.devices[LAMP]
    bench.list(_lamp(OTHER))

    assert bench.inventory.devices[LAMP] is lamp
    assert bench.inventory.generation(LAMP) == 0
    assert not bench.inventory.is_deleted(LAMP)
    assert bench.notices() == []
    assert not any(line.startswith("deleted") for line in bench.told)


async def test_a_device_is_known_before_anybody_is_told(bench: Bench) -> None:
    bench.list(_lamp())
    assert bench.told == [f"listed {LAMP}", f"discovered {LAMP}"]
    bench.told.clear()
    # Only the start of a stream tells the state, a refresh does not.
    bench.list(_lamp(states=OFF), authoritative=False)
    assert bench.told == [f"show {LAMP}"]
    assert bench.inventory.devices[LAMP].channels[0].is_on is True


async def test_nothing_new_is_added_without_discovery(bench: Bench) -> None:
    bench.client.answers["/devices"] = {"devices": [_lamp()]}
    await bench.inventory.async_read(discover=False)
    assert bench.inventory.devices == {}
    await bench.inventory.async_read()
    assert list(bench.inventory.devices) == [LAMP]


async def test_a_refresh_needs_the_gateway_and_survives_an_error(bench: Bench) -> None:
    bench.available = False
    await bench.inventory.async_refresh()
    assert await bench.inventory.async_refresh_rooms() is None
    assert bench.client.sent == []

    bench.available = True
    bench.client.answers["/devices"] = OpusConnectionError("refused")
    await bench.inventory.async_refresh()
    assert bench.client.sent == [("GET", "/devices")]


# ── deleted devices ────────────────────────────────────────────────────────


async def test_a_deleted_device_comes_back_with_nothing_of_before(bench: Bench) -> None:
    bench.list(_lamp())
    lamp = bench.inventory.devices[LAMP]
    before = asyncio.get_running_loop().time()
    bench.told.clear()

    bench.inventory.mark_deleted({"deviceId": LAMP})
    assert bench.inventory.deleted_ids == {LAMP}
    assert bench.inventory.devices[LAMP] is lamp
    assert bench.inventory.generation(LAMP) == 1
    assert len(bench.notices()) == 1
    assert bench.told == [f"deleted {LAMP}", "availability"]

    # A list asked for earlier is older than the deletion.
    bench.list(_lamp(), requested_at=before - 1)
    assert bench.inventory.is_deleted(LAMP)

    bench.told.clear()
    bench.list(_lamp(states=[]))
    assert not bench.inventory.is_deleted(LAMP)
    assert bench.notices() == []
    assert lamp.channels == {} or lamp.channels[0].is_on is None
    assert bench.told[0] == f"new start {LAMP}"
    # The new state is in place before the device is available again.
    assert bench.told[-2:] == ["availability", f"show {LAMP}"]


async def test_forgetting_tells_nobody_and_drops_what_waits(bench: Bench) -> None:
    bench.list(_lamp(), _lamp(OTHER))
    bench.inventory.heard(LAMP, 5.0)
    bench.inventory.mark_deleted({"deviceId": LAMP})
    bench.told.clear()

    bench.inventory.forget(LAMP)

    assert list(bench.inventory.devices) == [OTHER]
    assert bench.inventory.heard_at(LAMP) is None
    assert not bench.inventory.is_deleted(LAMP)
    assert bench.inventory.generation(LAMP) == 2
    assert bench.inventory.generation(OTHER) == 0
    assert bench.notices() == []
    assert bench.told == []


async def test_closing_removes_the_notices(bench: Bench) -> None:
    bench.list(_lamp())
    bench.inventory.mark_deleted({"deviceId": LAMP})
    bench.inventory.flag_missing("GONE", "Old lamp")
    assert len(bench.notices()) == 2
    await bench.inventory.async_close()
    assert bench.notices() == []


# ── a sender nobody knows ──────────────────────────────────────────────────


async def _start_lookup(bench: Bench) -> asyncio.Event:
    bench.client.answers[f"/devices/{LAMP}"] = {"device": _lamp()}
    bench.client.hold = asyncio.Event()
    bench.inventory.lookup_unknown(LAMP)
    bench.inventory.lookup_unknown(LAMP)
    await asyncio.sleep(0)
    assert bench.client.sent == [("GET", f"/devices/{LAMP}")]
    return bench.client.hold


async def test_an_unknown_sender_is_looked_up_once(bench: Bench) -> None:
    release = await _start_lookup(bench)
    release.set()
    await asyncio.gather(*bench.inventory._tasks)
    assert list(bench.inventory.devices) == [LAMP]


async def test_few_unknown_senders_are_looked_up_at_once(bench: Bench) -> None:
    """Many strangers on the radio must not keep the gateway busy."""
    bench.client.hold = asyncio.Event()
    senders = [f"AA{number:06X}" for number in range(100)]
    for sender in senders:
        bench.inventory.lookup_unknown(sender)
    await asyncio.sleep(0)

    assert len(bench.client.sent) == UNKNOWN_DEVICE_LOOKUPS
    accepted = UNKNOWN_DEVICE_LOOKUPS + UNKNOWN_DEVICE_LOOKUPS_WAITING
    assert len(bench.inventory._tasks) == accepted

    bench.client.hold.set()
    await asyncio.gather(*bench.inventory._tasks, return_exceptions=True)
    assert len(bench.client.sent) == accepted

    # One that found no room is asked about when it is heard again.
    bench.inventory.lookup_unknown(senders[-1])
    await asyncio.gather(*bench.inventory._tasks, return_exceptions=True)
    assert bench.client.sent[-1] == ("GET", f"/devices/{senders[-1]}")


async def test_a_listed_device_needs_no_lookup_any_more(bench: Bench) -> None:
    bench.client.hold = asyncio.Event()
    for sender in ("AA000001", "AA000002", LAMP):
        bench.inventory.lookup_unknown(sender)
    await asyncio.sleep(0)
    bench.list(_lamp())
    bench.client.hold.set()
    await asyncio.gather(*bench.inventory._tasks, return_exceptions=True)
    assert ("GET", f"/devices/{LAMP}") not in bench.client.sent


async def test_a_device_removed_during_its_lookup_stays_away(bench: Bench) -> None:
    release = await _start_lookup(bench)
    bench.inventory.forget(LAMP)
    release.set()
    await asyncio.gather(*bench.inventory._tasks)
    assert bench.inventory.devices == {}


async def test_closing_ends_a_lookup(bench: Bench) -> None:
    release = await _start_lookup(bench)
    await bench.inventory.async_close()
    release.set()
    await asyncio.sleep(0.01)
    assert bench.inventory._tasks == set()
    assert bench.inventory.devices == {}


async def test_a_list_that_arrives_after_closing_changes_nothing(bench: Bench) -> None:
    bench.client.answers["/devices"] = {"devices": [_lamp()]}
    bench.client.hold = asyncio.Event()
    reads = [
        asyncio.ensure_future(bench.inventory.async_read()),
        asyncio.ensure_future(bench.inventory.async_refresh_rooms()),
    ]
    await asyncio.sleep(0)
    await bench.inventory.async_close()
    bench.client.hold.set()
    _, rooms = await asyncio.gather(*reads)
    assert rooms is None
    assert bench.inventory.devices == {}
    assert bench.told == []


# ── adding a device ────────────────────────────────────────────────────────


class Pairing:
    """Adding devices with what the coordinator would give it."""

    def __init__(self) -> None:
        self.client = Client()
        self.client.answers["/devices"] = {"devices": []}
        self.allowed = True
        self.refused = 0
        self.known: list[str] = []
        client: Any = self.client
        self.part = DevicePairing(
            client,
            MagicMock(),
            firmware=lambda: "2.1.002",
            require_write_access=self._require,
            setting_turn=lambda _: asyncio.Lock(),
            get_known_ids=lambda: self.known,
            show_listed=MagicMock(),
            on_auth_refused=self._refuse,
        )

    def _require(self, _device_id: str) -> None:
        if not self.allowed:
            raise ServiceValidationError("off")

    def _refuse(self) -> None:
        self.refused += 1

    async def add(self) -> bool:
        return await self.part.async_add("label", "Lamp", LAMP)

    @property
    def posts(self) -> int:
        return self.client.sent.count(("POST", "/devices"))


async def test_a_known_device_is_not_created_again() -> None:
    pairing = Pairing()
    assert await pairing.add()
    assert pairing.posts == 1

    pairing.known = [LAMP.lower()]
    assert not await pairing.add()
    assert pairing.posts == 1


@pytest.mark.parametrize("change", ["closed", "write access", "known"])
async def test_what_changed_during_the_check_counts(change: str) -> None:
    pairing = Pairing()
    pairing.client.hold = asyncio.Event()
    adding = asyncio.ensure_future(pairing.add())
    await asyncio.sleep(0)
    if change == "closed":
        pairing.part.close()
    elif change == "write access":
        pairing.allowed = False
    else:
        pairing.known.append(LAMP)
    pairing.client.hold.set()
    if change == "known":
        assert await adding is False
    else:
        with pytest.raises(HomeAssistantError):
            await adding
    assert pairing.posts == 0


@pytest.mark.parametrize(
    ("error", "raised", "refused"),
    [
        (OpusAuthError("401"), OpusAuthError, 1),
        (OpusTimeoutError("late"), DeviceInventoryError, 0),
    ],
)
async def test_nothing_is_created_when_the_list_cannot_be_read(
    error: Exception, raised: type[Exception], refused: int
) -> None:
    pairing = Pairing()
    pairing.client.answers["/devices"] = error
    with pytest.raises(raised):
        await pairing.add()
    assert pairing.posts == 0
    assert pairing.refused == refused
