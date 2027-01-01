"""Findings of the system check a person called fine for them."""

from __future__ import annotations

from typing import Any

import pytest
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.storage import Store

from custom_components.opus_greennet import async_remove_config_entry_device
from custom_components.opus_greennet.const import DOMAIN
from custom_components.opus_greennet.system_check import accepted
from custom_components.opus_greennet.system_check.accepted import (
    COMMAND_ACCEPT,
    is_accepted,
    merged,
    valid_accepted,
)
from tests.fake_gateway import EURID, FakeGateway, device_object
from tests.ha_helpers import setup_bridge
from tests.test_system_check import admin, page  # noqa: F401

DEVICE = "0581AB01"
UNKNOWN = "FEF01234"
WEAK = ("reception_weak", {"dbm": -84, "typical": True})


def _device(*links: str, dbm: int = -60, **fields: Any) -> dict[str, Any]:
    return device_object(
        DEVICE,
        "D2-01-01",
        friendly_id="Dose",
        dbm=dbm,
        linkTables={
            "inbound": [{"deviceId": link} for link in links],
            "outbound": [{"deviceId": EURID}],
        },
        **fields,
    )


def _finding(code: str, **values: Any) -> dict[str, Any]:
    return {"code": code, "values": values}


@pytest.mark.parametrize(
    ("known", "now", "same"),
    [
        (WEAK, ("reception_weak", {"dbm": -88, "typical": True}), True),
        (WEAK, ("reception_weak", {"dbm": -82, "typical": True}), True),
        (WEAK, ("reception_weak", {"dbm": -89, "typical": True}), False),
        # A single telegram says less than a median.
        (WEAK, ("reception_weak", {"dbm": -94, "typical": False}), True),
        (WEAK, ("reception_weak", {"dbm": -95, "typical": False}), False),
        (("reception_weak", {}), ("reception_weak", {"dbm": -84}), False),
        (("reception_weak", {"dbm": -84}), ("reception_unusable", {"dbm": -96}), False),
        (
            ("silent", {"days": 8, "since": "2026-12-01T10:00:00+00:00"}),
            ("silent", {"days": 30, "since": "2026-12-01T10:00:01.5+00:00"}),
            True,
        ),
        (
            ("silent", {"days": 8, "since": "2026-12-01T10:00:00+00:00"}),
            ("silent", {"days": 8, "since": "2026-12-03T10:00:00+00:00"}),
            False,
        ),
        (("link_unknown", {"id_end": "1"}), ("link_unknown", {"id_end": "1"}), True),
        (("link_unknown", {"id_end": "1"}), ("link_unknown", {"id_end": "2"}), False),
        (("link_deleted", {"id_end": "1"}), ("link_unknown", {"id_end": "1"}), True),
        # Learned in and deleted since: nobody has seen that yet.
        (("link_unknown", {"id_end": "1"}), ("link_deleted", {"id_end": "1"}), False),
        (("max_travel", {"larger": 1}), ("max_travel", {"larger": 1}), True),
        (("max_travel", {"larger": 1}), ("max_travel", {"larger": 2}), False),
    ],
)
def test_a_finding_comes_back_when_it_says_something_else(
    known: Any, now: Any, same: bool
) -> None:
    (code, values), (new_code, new_values) = known, now
    stored = [_finding(code, **values)]
    assert is_accepted(_finding(new_code, **new_values), stored) is same


def test_a_file_can_hold_anything() -> None:
    good = [_finding("link_unknown", id_end="1234")]
    odd = {
        DEVICE.lower(): good,
        "a": "x",
        "b": [_finding("device_fault")],
        "c": [],
        7: good,
        "d": [{"code": "silent", "values": {"since": "x" * 65}}],
    }
    assert valid_accepted(odd) == {DEVICE: good}
    assert valid_accepted(None) == valid_accepted([good]) == {}


def test_what_does_not_show_now_stays_accepted() -> None:
    weak = _finding("reception_weak", dbm=-83)
    link = _finding("link_unknown", id_end="1234")
    assert merged([weak], [link]) == [weak, link]
    weaker = _finding("reception_weak", dbm=-95)
    assert merged([weak, link], [weaker]) == [link, weaker]


def test_ticking_off_again_does_not_move_the_line() -> None:
    """A device ticked off once more for something new keeps its old values."""
    weak = _finding("reception_weak", dbm=-84, typical=True)
    # Still within what one telegram can differ by, so it counts as ticked off.
    single = _finding("reception_weak", dbm=-90)
    silent = _finding("silent", days=8, since="2026-12-01T10:00:00+00:00")
    assert merged([weak], [single, silent]) == [weak, silent]


async def _shown(call: Any) -> dict[str, Any]:
    (device,) = (await call())["result"]["gateways"][0]["devices"]
    return dict(device)


async def test_what_is_ticked_off_stays_until_something_changes(
    hass: HomeAssistant,
    gateway: FakeGateway,
    page: Any,  # noqa: F811
) -> None:
    gateway.system_info = {"baseId": "FF9A0000"}
    gateway.devices = [_device(UNKNOWN, dbm=-84)]
    entry = await setup_bridge(hass, gateway)
    target = {
        "type": COMMAND_ACCEPT,
        "entry_id": entry.entry_id,
        "device_id": DEVICE,
    }
    async with page() as call:
        device = await _shown(call)
        assert device["status"] == "attention"
        assert {f["code"] for f in device["findings"]} == {
            "reception_weak",
            "link_unknown",
        }
        assert all(f["acceptable"] and not f["accepted"] for f in device["findings"])
        shown = [_finding(f["code"], **f["values"]) for f in device["findings"]]
        gateway.request_queries.clear()
        heard: list[bool] = []
        async_dispatcher_connect(
            hass,
            accepted.signal_accepted(entry.entry_id),
            callback(lambda: heard.append(True)),
        )
        assert (await call(**target, findings=shown))["success"]
        assert heard == [True]
        assert gateway.request_queries == []

        device = await _shown(call)
        assert device["status"] == "ok"
        assert all(f["accepted"] for f in device["findings"])

        await hass.config_entries.async_reload(entry.entry_id)
        assert (await _shown(call))["status"] == "ok"

        # Another unknown wall switch: only that one is new.
        gateway.devices = [_device(UNKNOWN, "FEF05678", dbm=-84)]
        device = await _shown(call)
        assert device["status"] == "attention"
        assert [
            f["values"]["id_end"] for f in device["findings"] if not f["accepted"]
        ] == ["5678"]

        # A fault always counts.
        gateway.devices = [_device(UNKNOWN, dbm=-97)]
        device = await _shown(call)
        assert device["status"] == "problem"
        assert {f["code"]: f["acceptable"] for f in device["findings"]} == {
            "reception_unusable": False,
            "link_unknown": True,
        }

        gateway.devices = [_device(UNKNOWN, dbm=-84)]
        assert (await call(**target, findings=[]))["success"]
        assert (await _shown(call))["status"] == "attention"


async def test_what_cannot_be_ticked_off(
    hass: HomeAssistant,
    gateway: FakeGateway,
    page: Any,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gateway.devices = [_device()]
    entry = await setup_bridge(hass, gateway)
    coordinator = entry.runtime_data.coordinator
    target = {"type": COMMAND_ACCEPT, "entry_id": entry.entry_id, "device_id": DEVICE}
    good = [_finding("link_unknown", id_end="1234")]
    async with page() as call:
        for findings in (
            [_finding("device_fault")],
            [_finding("battery_low")],
            [_finding("link_unknown", id_end="x" * 65)],
            good * 101,
        ):
            answer = await call(**target, findings=findings)
            assert answer["error"]["code"] == "invalid_format"
        for wrong, code in (
            ({"device_id": "0581ABFF"}, "not_found"),
            ({"entry_id": "gone"}, "not_loaded"),
        ):
            answer = await call(**(target | wrong), findings=good)
            assert answer["error"]["code"] == code

        async def no_write(*_: Any) -> None:
            raise OSError

        with monkeypatch.context() as patched:
            patched.setattr(Store, "async_save", no_write)
            answer = await call(**target, findings=good)
        assert answer["error"]["code"] == "save_failed"
        with monkeypatch.context() as patched:

            async def lost(*_: Any) -> None:
                """Home Assistant only logs a file it cannot write."""

            patched.setattr(Store, "async_save", lost)
            answer = await call(**target, findings=good)
        assert answer["error"]["code"] == "save_failed"
        assert coordinator.accepted_findings == {}


async def test_only_administrators_tick_off(
    hass: HomeAssistant,
    gateway: FakeGateway,
    page: Any,  # noqa: F811
) -> None:
    gateway.devices = [_device()]
    entry = await setup_bridge(hass, gateway)
    user = await hass.auth.async_create_user("User", group_ids=["system-users"])
    async with page(user) as call:
        answer = await call(
            type=COMMAND_ACCEPT,
            entry_id=entry.entry_id,
            device_id=DEVICE,
            findings=[],
        )
    assert answer["error"]["code"] == "unauthorized"


@pytest.mark.parametrize("loaded", [True, False])
async def test_deleting_the_device_or_the_gateway_deletes_it(
    hass: HomeAssistant, gateway: FakeGateway, loaded: bool
) -> None:
    gateway.devices = [_device()]
    entry = await setup_bridge(hass, gateway)
    kept = {
        DEVICE: [_finding("link_unknown", id_end="1234")],
        "0581AB02": [_finding("reception_weak", dbm=-84)],
    }
    await accepted.store(hass, entry.entry_id).async_save(kept)
    await hass.config_entries.async_reload(entry.entry_id)
    if not loaded:
        await hass.config_entries.async_unload(entry.entry_id)
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, f"{EURID}_{DEVICE}"), entry.entry_id
    )
    assert device is not None
    assert await async_remove_config_entry_device(hass, entry, device)
    disk = await accepted.store(hass, entry.entry_id).async_load()
    assert disk == {"0581AB02": kept["0581AB02"]}
    await hass.config_entries.async_remove(entry.entry_id)
    assert await accepted.store(hass, entry.entry_id).async_load() is None


@pytest.mark.parametrize("error", [OSError, NotImplementedError])
async def test_a_device_can_be_deleted_when_the_file_cannot_be_read(
    hass: HomeAssistant,
    gateway: FakeGateway,
    monkeypatch: pytest.MonkeyPatch,
    error: type[Exception],
) -> None:
    """A file of a newer version, as after a downgrade, must not be in the way."""
    gateway.devices = [_device()]
    load = Store.async_load

    async def broken(self: Store[Any]) -> Any:
        if self.key.startswith(accepted.STORE_KEY):
            raise error
        return await load(self)

    monkeypatch.setattr(Store, "async_load", broken)
    entry = await setup_bridge(hass, gateway)
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, f"{EURID}_{DEVICE}"), entry.entry_id
    )
    assert device is not None
    assert await async_remove_config_entry_device(hass, entry, device)


async def test_the_gateway_works_when_the_file_cannot_be_read(
    hass: HomeAssistant,
    gateway: FakeGateway,
    page: Any,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    gateway.devices = [_device(dbm=-84)]
    load = Store.async_load

    async def broken(self: Store[Any]) -> Any:
        if self.key.startswith(accepted.STORE_KEY):
            raise OSError
        return await load(self)

    monkeypatch.setattr(Store, "async_load", broken)
    entry = await setup_bridge(hass, gateway)
    assert "could not be loaded: OSError" in caplog.text
    async with page() as call:
        assert (await _shown(call))["status"] == "attention"
        answer = await call(
            type=COMMAND_ACCEPT, entry_id=entry.entry_id, device_id=DEVICE, findings=[]
        )
    assert answer["error"]["code"] == "not_loaded"
