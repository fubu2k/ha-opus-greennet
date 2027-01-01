"""The reception of the last days: counting, keeping, rating and the page."""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util

from custom_components.opus_greennet import async_remove_config_entry_device
from custom_components.opus_greennet.const import DOMAIN
from custom_components.opus_greennet.enocean_device import EnOceanDevice
from custom_components.opus_greennet.reception_days import (
    KEPT_DAYS,
    Day,
    ReceptionDays,
    async_forget_saved,
    median,
    reception_store,
)
from custom_components.opus_greennet.system_check import (
    COMMAND_RECEPTION,
    PANEL_FILE,
    RECEPTION_FILE,
)
from custom_components.opus_greennet.system_check.reception import advise
from tests.fake_gateway import EURID, FakeGateway, device_object, telegram
from tests.ha_helpers import setup_bridge, wait_until

# The fixtures of the page with a real WebSocket connection.
from tests.test_system_check import admin, page  # noqa: F401

TODAY = date(2026, 12, 25)
DEVICE = "0581AA01"


def _info(dbm: int, status: str = "0") -> dict[str, Any]:
    return {"dbm": dbm, "status": status}


def _ago(days: int) -> date:
    return TODAY - timedelta(days=days)


@pytest.mark.parametrize(
    ("strengths", "expected"),
    [
        ({}, None),
        ({-80: 1}, -80),
        ({-80: 1, -70: 1}, -75),
        ({-90: 1, -80: 5, -60: 2}, -80),
        ({-90: 2, -60: 1, -50: 1}, -75),
    ],
)
def test_median(strengths: dict[int, int], expected: int | None) -> None:
    assert median(strengths) == expected


def test_ways_are_counted_apart() -> None:
    days = ReceptionDays()
    for info in (_info(-86), _info(-86, "30"), _info(-64, "1"), _info(-66, "2")):
        days.add(DEVICE, info, TODAY)
    # No strength, or a way the gateway does not tell.
    for useless in (_info(0), {"dbm": -70}, None, "x"):
        days.add(DEVICE, useless, TODAY)
    [readings] = days.of(DEVICE, TODAY).values()
    assert readings.direct == {-86: 2}
    assert readings.repeater == {-64: 1, -66: 1}


def test_only_the_last_days_are_of_interest_oldest_first() -> None:
    days = ReceptionDays()
    for ago in (0, KEPT_DAYS - 1, 3, KEPT_DAYS, -1):
        days.add(DEVICE, _info(-70), _ago(ago))
    assert list(days.of(DEVICE, TODAY)) == [_ago(KEPT_DAYS - 1), _ago(3), TODAY]
    assert days.of("0581AA02", TODAY) == {}


async def test_the_days_survive_a_restart(hass: HomeAssistant) -> None:
    store = reception_store(hass, "entry")
    days = ReceptionDays()
    await days.async_restore(store)
    days.add(DEVICE, _info(-86), TODAY)
    days.add(DEVICE, _info(-64, "1"), TODAY)
    await days.async_close(TODAY)
    assert await reception_store(hass, "entry").async_load() == {
        DEVICE: {"2026-12-25": {"direct": {"-86": 1}, "repeater": {"-64": 1}}}
    }

    again = ReceptionDays()
    await again.async_restore(reception_store(hass, "entry"))
    assert again.of(DEVICE, TODAY) == days.of(DEVICE, TODAY)
    again.forget(DEVICE, TODAY)
    again.forget(DEVICE, TODAY)
    await again.async_close(TODAY)
    assert await reception_store(hass, "entry").async_load() == {}


async def test_old_days_go_but_not_because_of_a_wrong_clock(
    hass: HomeAssistant,
) -> None:
    """One telegram with a date far off must not cost the last weeks."""
    days = ReceptionDays()
    await days.async_restore(reception_store(hass, "entry"))
    for ago in range(KEPT_DAYS + 5):
        days.add(DEVICE, _info(-70), _ago(ago))
    days.add("0581AA02", _info(-60), _ago(KEPT_DAYS + 5))
    saved = days._for_storage(TODAY)
    assert sorted(saved) == [DEVICE]
    assert len(saved[DEVICE]) == KEPT_DAYS

    shown = days.of(DEVICE, TODAY)
    for wrong in (date(2037, 1, 1), date(2037, 1, 2), date(1970, 1, 1)):
        days.add(DEVICE, _info(-70), wrong)
        days._for_storage(wrong)
    await days.async_close(TODAY)
    again = ReceptionDays()
    await again.async_restore(reception_store(hass, "entry"))
    # Each of them cost one day at most.
    assert len(again.of(DEVICE, TODAY)) >= len(shown) - 3
    assert len(again._days[DEVICE]) <= 2 * KEPT_DAYS


async def test_the_file_is_written_a_few_times_a_day(hass: HomeAssistant) -> None:
    """It holds all devices, so every time costs a lot on an SD card."""
    store = reception_store(hass, "entry")
    days = ReceptionDays()
    await days.async_restore(store)
    with patch.object(store, "async_delay_save") as save:
        days.add(DEVICE, _info(-86), TODAY)
        assert save.call_args.args[1] == 6 * 60 * 60
        # A deleted device is not left in the file for hours.
        days.forget(DEVICE, TODAY)
        assert save.call_args.args[1] == 60


async def test_steady_telegrams_do_not_put_the_save_off(hass: HomeAssistant) -> None:
    """The store starts its delay anew with every request to save."""
    store = reception_store(hass, "entry")
    days = ReceptionDays()
    await days.async_restore(store)
    with patch.object(store, "async_delay_save") as save:
        days.add(DEVICE, _info(-86), TODAY)
        days.add(DEVICE, _info(-86), TODAY)
        assert save.call_count == 1
        # Once written, the next telegram asks for the next save.
        assert save.call_args.args[0]() == {
            DEVICE: {"2026-12-25": {"direct": {"-86": 2}}}
        }
        days.add(DEVICE, _info(-86), TODAY)
        assert save.call_count == 2


async def test_a_file_that_cannot_be_read_is_not_overwritten(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    store = reception_store(hass, "entry")
    days = ReceptionDays()
    with (
        patch.object(store, "async_load", side_effect=NotImplementedError),
        patch.object(store, "async_save") as save,
    ):
        await days.async_restore(store)
        days.add(DEVICE, _info(-86), TODAY)
        await days.async_close(TODAY)
    assert not save.called
    assert "could not be read: NotImplementedError" in caplog.text
    # What arrives from now on is still counted.
    assert days.of(DEVICE, TODAY)


async def test_a_failed_save_does_not_stop_the_unload(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    store = reception_store(hass, "entry")
    days = ReceptionDays()
    await days.async_restore(store)
    with (
        patch.object(store, "async_delay_save"),
        patch.object(store, "async_save", AsyncMock(side_effect=OSError)),
    ):
        days.add(DEVICE, _info(-86), TODAY)
        await days.async_close(TODAY)
    assert "could not be saved: OSError" in caplog.text


async def test_a_file_that_cannot_be_read_does_not_stop_the_removal(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    with patch(
        "custom_components.opus_greennet.reception_days.Store.async_load",
        side_effect=NotImplementedError,
    ):
        await async_forget_saved(hass, "entry", DEVICE)
    assert "could not be deleted: NotImplementedError" in caplog.text


async def test_unusable_parts_of_the_file_are_left_out(hass: HomeAssistant) -> None:
    store = reception_store(hass, "entry")
    good = {"direct": {"-86": 2}}
    broken = {"direct": {"x": 1, "5": 1, "-80": 0, "-81": True, "-82": "3"}}
    saved: Any = {
        DEVICE: {
            "2026-12-25": good,
            "yesterday": good,
            "2026-12-24": broken,
            "2026-12-23": [],
        },
        "0581AA02": None,
    }
    with patch.object(store, "async_load", return_value=saved):
        days = ReceptionDays()
        await days.async_restore(store)
    [(day, readings)] = days.of(DEVICE, TODAY).items()
    assert (day, readings.direct) == (TODAY, {-86: 2})
    assert days.of("0581AA02", TODAY) == {}


# -- rating -------------------------------------------------------------------


def _days(*readings: tuple[int, list[int], list[int]]) -> dict[date, Day]:
    """Return days from (days ago, direct strengths, repeated strengths)."""
    days: dict[date, Day] = {}
    for ago, direct, repeated in readings:
        day = days[_ago(ago)] = Day()
        day.direct.update(direct)
        day.repeater.update(repeated)
    return days


def _every_day(direct: list[int], repeated: list[int]) -> list[Any]:
    return [(ago, direct, repeated) for ago in range(5)]


@pytest.mark.parametrize(
    ("readings", "code"),
    [
        (_every_day([-86, -84], []), "weak"),
        (_every_day([-60, -62], []), "good"),
        # A repeater passes the telegrams of a weak device on.
        (_every_day([-86, -84], [-64]), "repeater_helps"),
        (_every_day([], [-64]), "repeater_helps"),
        # The repeater itself is far from the gateway.
        (_every_day([-86, -84], [-88]), "repeater_weak"),
        (_every_day([], [-88]), "repeater_weak"),
        # Once is no proof, and one that is off by now helps nobody.
        ([*_every_day([-86, -84], [])[1:], (0, [-86], [-64])], "weak"),
        (
            [
                (0, [-86, -87], []),
                (1, [-86], []),
                (4, [-86], [-64]),
                (5, [-86], [-64]),
            ],
            "weak",
        ),
        # Good most of the time.
        ([(0, [-86], []), (1, [-86], []), (2, [-70] * 9, [])], "varies"),
        ([(0, [-86], []), (1, [-70] * 9, []), (2, [-70], [])], "good"),
        ([(0, [-86], [-64]), (1, [-86], [-64]), (2, [-70] * 9, [])], "repeater_helps"),
        # One direct telegram does not outweigh what a repeater brings.
        ([*_every_day([], [-64] * 9), (5, [-80], [])], "repeater_helps"),
        ([*_every_day([-60, -61], [-64])], "good"),
        ([*_every_day([-60, -61], [-90])], "good"),
        # Most of it depends on a repeater that arrives weakly itself.
        ([*_every_day([-60], [-90, -91, -90])], "repeater_weak"),
        # A repeater that is silent now, and hardly a direct telegram.
        ([(0, [-60], []), (4, [], [-64] * 9), (5, [], [-64] * 9)], "too_little"),
        (
            [(0, [-86] * 4, []), (1, [-86] * 4, []), (5, [], [-64]), (6, [], [-64])],
            "too_little",
        ),
        # Few days, few telegrams, or only old ones.
        ([(0, [-86] * 20, []), (1, [-86] * 20, [])], "too_little"),
        ([(0, [-86], []), (1, [-86], []), (2, [-86], [])], "too_little"),
        ([(ago, [-86] * 5, []) for ago in range(7, 12)], "too_little"),
        ([], "too_little"),
    ],
)
def test_advice(readings: list[Any], code: str) -> None:
    device = EnOceanDevice(DEVICE, "Lamp", [{"eep": "D2-01-01"}])
    advice = advise(device, _days(*readings), TODAY)
    assert advice.code == code
    assert advice.wants_repeater is (code in ("weak", "repeater_weak"))


def test_a_sensor_may_be_weaker_than_an_actuator() -> None:
    days = _days(*_every_day([-84], []))
    sensor = EnOceanDevice(DEVICE, "Window", [{"eep": "D5-00-01"}])
    actuator = EnOceanDevice(DEVICE, "Lamp", [{"eep": "D2-01-01"}])
    assert advise(sensor, days, TODAY).code == "good"
    assert advise(actuator, days, TODAY).code == "weak"


def test_values_for_the_page() -> None:
    device = EnOceanDevice(DEVICE, "Lamp", [{"eep": "D2-01-01"}])
    days = _days(*_every_day([-86, -84], [-64]), (20, [-50] * 9, []))
    assert advise(device, days, TODAY).values == {
        "days": 5,
        "telegrams": 15,
        "repeated": 5,
        "direct_dbm": -85,
        "repeater_dbm": -64,
        "weak_days": 5,
    }


# -- with a real Home Assistant core and a fake gateway -------------------------


async def test_the_page_gets_the_days_without_a_request(
    hass: HomeAssistant,
    gateway: FakeGateway,
    page: Any,  # noqa: F811
) -> None:
    switch = "D2-01-01"
    gateway.devices = [
        device_object(DEVICE, switch, friendly_id="Weak"),
        device_object("0581AA02", switch, friendly_id="Near", repeaterState="off"),
        device_object("0581AA03", switch, friendly_id="On", repeaterState="level_1"),
        device_object("0581AA04", switch, friendly_id="Else", repeaterState="off"),
        # The gateway lists itself; its ID is a password.
        device_object(EURID, switch, friendly_id="Gateway"),
        device_object("0581AA05", switch, friendly_id="Gone", repeaterState="level_1"),
    ]
    entry = await setup_bridge(hass, gateway)
    await gateway.wait_for_stream()
    room = ar.async_get(hass).async_create("Hobby room")
    registry = dr.async_get(hass)
    for number in (1, 2, 3):
        found = registry.async_get_device_by_identifier(
            (DOMAIN, f"{EURID}_0581AA0{number}"), entry.entry_id
        )
        registry.async_update_device(found.id, area_id=room.id)

    today = dt_util.now().date()
    days = entry.runtime_data.coordinator.reception_days
    for ago in range(1, 5):
        for device_id, dbm in ((DEVICE, -88), ("0581AA02", -60), ("0581AA04", -50)):
            days.add(device_id, _info(dbm), today - timedelta(days=ago))
            days.add(device_id, _info(dbm), today - timedelta(days=ago))
    # Today's telegram comes from the event stream.
    days.add("0581AA05", _info(-60), today)
    message = telegram(DEVICE, [{"key": "switch", "value": "on", "channel": "0"}])
    message["telegram"]["telegramInfo"] = {"rorg": "D2", "status": "1", "dbm": -65}
    await gateway.push(message)
    await wait_until(lambda: today in days.of(DEVICE, today))
    await gateway.push(
        {
            "header": {"content": "device"},
            "device": {"deviceId": "0581AA05", "deleted": True},
        }
    )
    coordinator = entry.runtime_data.coordinator
    await wait_until(lambda: "0581AA05" in coordinator.deleted_device_ids)
    # Taught in again it may hang elsewhere: nothing of before counts.
    assert days.of("0581AA05", today) == {}
    gateway.request_queries.clear()

    async with page() as call:
        answer = await call(type=COMMAND_RECEPTION)
    assert answer["success"], answer
    assert gateway.request_queries == []
    assert EURID not in str(answer)
    assert f"/{RECEPTION_FILE.name}?v=" in answer["result"]["module_url"]
    assert answer["result"]["missing"] == []
    [result] = answer["result"]["gateways"]
    assert (result["entry_id"], result["today"]) == (entry.entry_id, today.isoformat())
    assert result["repeaters"] == ["On"]
    devices = {device["name"]: device for device in result["devices"]}
    assert set(devices) == {"Weak", "Near", "On", "Else"}
    weak = devices["Weak"]
    assert (weak["advice"], weak["room"], weak["weak_dbm"]) == (
        "weak",
        "Hobby room",
        -82,
    )
    # Not the one in another room and not the one that already repeats.
    assert weak["candidates"] == ["Near"]
    assert weak["testable"]
    assert not devices["Near"]["testable"]
    assert len(weak["days"]) == 5
    assert weak["days"][-1] == {
        "date": today.isoformat(),
        "direct": None,
        "repeater": {"count": 1, "median": -65, "weakest": -65, "strongest": -65},
    }
    assert devices["Near"]["candidates"] == []
    assert devices["On"]["advice"] == "too_little"

    # A reload keeps them, a removed device loses them, a removed gateway all.
    assert await hass.config_entries.async_reload(entry.entry_id)
    coordinator = entry.runtime_data.coordinator
    assert len(coordinator.reception_days.of(DEVICE, today)) == 5
    coordinator.async_forget_device(DEVICE)
    assert coordinator.reception_days.of(DEVICE, today) == {}
    await hass.config_entries.async_unload(entry.entry_id)
    assert "0581AA02" in (await reception_store(hass, entry.entry_id).async_load())
    async with page() as call:
        answer = await call(type=COMMAND_RECEPTION)
    assert answer["result"]["gateways"] == []
    assert answer["result"]["missing"] == [entry.title]

    # A device can also be removed while the gateway is not loaded.
    found = registry.async_get_device_by_identifier(
        (DOMAIN, f"{EURID}_0581AA02"), entry.entry_id
    )
    assert await async_remove_config_entry_device(hass, entry, found)
    saved = await reception_store(hass, entry.entry_id).async_load()
    assert set(saved) == {"0581AA04"}
    await hass.config_entries.async_remove(entry.entry_id)
    assert await reception_store(hass, entry.entry_id).async_load() is None


def test_the_script_has_both_languages_and_writes_no_html() -> None:
    script = RECEPTION_FILE.read_text(encoding="utf-8")
    texts = script.split("export const TEXTS = {")[1].split("\n};\n")[0]
    english, german = texts.split("\n  de: {\n")

    def names(part: str) -> tuple[list[str], list[str]]:
        plain = re.sub(r'"[^"]*"', "", part)
        fields = re.findall(r"\{\w+\}", part)
        return re.findall(r"(\w+):", plain.split("en: {")[-1]), sorted(fields)

    assert names(english) == names(german)
    codes = {"weak", "repeater_weak", "varies", "repeater_helps", "good", "too_little"}
    assert codes <= set(names(english)[0])
    for unsafe in ("innerHTML", "outerHTML", "insertAdjacentHTML", "eval("):
        assert unsafe not in script
    assert 'createElement("opus-reception-days")' in PANEL_FILE.read_text("utf-8")
