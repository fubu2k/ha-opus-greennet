"""A setup that fails late leaves nothing behind that stops the next one."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant

import custom_components.opus_greennet as integration
from custom_components.opus_greennet.blind_times.measuring import STORE_KEY, BlindTimes
from custom_components.opus_greennet.const import DOMAIN, log_eurid
from tests.fake_gateway import FakeGateway, device_object, telegram
from tests.ha_helpers import setup_bridge, wait_for_entity, wait_until

GOOD = {
    "entry_id": "entry",
    "device_id": "DEV1",
    "name": "Blind",
    "original": {"verticalMovementTime": 25},
    "written": {"verticalMovementTime": [60.0]},
}


def _background_work(gateway: FakeGateway) -> list[str]:
    """Return the tasks of this gateway that still run."""
    name = f"{DOMAIN} {log_eurid(gateway.eurid)}"
    return [
        task.get_name()
        for task in asyncio.all_tasks()
        if task.get_name().startswith(name)
    ]


@pytest.mark.parametrize(
    "step",
    [
        "async_blind_times",
        "async_load_names",
        "async_watch_presses",
        "async_update_long_entity_ids_issue",
    ],
)
async def test_the_next_setup_works_after_a_late_failure(
    hass: HomeAssistant, gateway: FakeGateway, step: str
) -> None:
    gateway.devices = [
        device_object("DEV1", "D2-01-01", states=[{"key": "switch", "value": "off"}])
    ]
    entry = await setup_bridge(hass, gateway)
    entity = await wait_for_entity(hass, "switch", f"{gateway.eurid}_DEV1")
    assert _background_work(gateway)
    assert await hass.config_entries.async_unload(entry.entry_id)

    with patch.object(integration, step, side_effect=TypeError("odd file")):
        await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert hass.states.get(entity).state == "unavailable"
    assert not _background_work(gateway)

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    await gateway.wait_for_stream()
    await gateway.push(telegram("DEV1", [{"key": "switch", "value": "on"}]))
    await wait_until(lambda: hass.states.get(entity).state == "on")


async def test_a_failure_before_the_entities_is_cleaned_up_too(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    entry = await setup_bridge(hass, gateway)
    assert await hass.config_entries.async_unload(entry.entry_id)
    with patch.object(integration, "ActuatorFinder", side_effect=TypeError):
        await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert not _background_work(gateway)


async def test_a_platform_that_was_not_set_up_does_not_stop_the_cleaning(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    entry = await setup_bridge(hass, gateway)
    assert await hass.config_entries.async_unload(entry.entry_id)
    with patch.object(
        hass.config_entries, "async_forward_entry_setups", side_effect=TypeError
    ):
        await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert not _background_work(gateway)
    assert await hass.config_entries.async_reload(entry.entry_id)


def _write(hass: HomeAssistant, data: Any) -> Path:
    path = Path(hass.config.path(".storage", STORE_KEY))
    path.parent.mkdir(exist_ok=True)
    document = {"version": 1, "minor_version": 1, "key": STORE_KEY, "data": data}
    path.write_text(json.dumps(document))
    return path


@pytest.mark.parametrize(
    "bad",
    [
        5,
        {},
        {**GOOD, "entry_id": None},
        {**GOOD, "original": []},
        {**GOOD, "original": {"verticalMovementTime": "25"}},
        {**GOOD, "written": {"verticalMovementTime": 60}},
        {**GOOD, "written": {"verticalMovementTime": [True]}},
    ],
)
async def test_a_damaged_item_is_set_aside_and_the_others_stay(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture, bad: object
) -> None:
    path = _write(hass, {"good": GOOD, "bad": bad})
    times = BlindTimes(hass)

    await times.async_load()

    assert times.pending == {"good": GOOD}
    assert json.loads(path.read_text())["data"] == {"good": GOOD}
    (aside,) = path.parent.glob(f"{STORE_KEY}.corrupt.*")
    assert json.loads(aside.read_text())["data"]["bad"] == bad
    assert "is damaged and was saved as" in caplog.text


@pytest.mark.parametrize("data", [[1], "x", 0])
async def test_a_file_of_another_form_is_set_aside(
    hass: HomeAssistant, data: object
) -> None:
    path = _write(hass, data)
    times = BlindTimes(hass)
    await times.async_load()
    assert times.pending == {}
    assert not path.exists()
    assert len(list(path.parent.glob(f"{STORE_KEY}.corrupt.*"))) == 1


async def test_a_good_file_stays_as_it_is(hass: HomeAssistant) -> None:
    path = _write(hass, {"good": GOOD})
    times = BlindTimes(hass)
    await times.async_load()
    assert times.pending == {"good": GOOD}
    assert [file.name for file in path.parent.iterdir()] == [STORE_KEY]


async def test_a_file_that_cannot_be_renamed_stops_nothing(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    path = _write(hass, [1])
    times = BlindTimes(hass)
    with patch.object(Path, "replace", side_effect=OSError("full")):
        await times.async_load()
    assert times.pending == {} and path.exists()
    assert "could not be renamed: full" in caplog.text
