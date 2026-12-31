"""Signal strength of direct telegrams and of those a repeater passed on."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from custom_components.opus_greennet.enocean_device import EnOceanDevice
from custom_components.opus_greennet.link_plan.plan import async_build_plan
from custom_components.opus_greennet.radio_path import Reception, repeater_level
from custom_components.opus_greennet.system_check.checks import (
    Status,
    check_device,
    gateway_facts,
    helped_by_repeater,
)
from tests.fake_gateway import FakeGateway, device_object, telegram
from tests.ha_helpers import setup_bridge, wait_for_entity, wait_until

NOW = datetime(2026, 12, 24, 12, tzinfo=UTC)
DEVICE = "0581AA01"


@pytest.mark.parametrize(
    ("status", "level"),
    [
        ("0", 0),
        ("1", 1),
        ("2", 2),
        ("30", 0),
        ("31", 1),
        ("a2", 2),
        ("3", None),
        ("F", None),
        ("", None),
        ("300", None),
        ("xy", None),
        (1, None),
        (None, None),
    ],
)
def test_repeater_level(status: object, level: int | None) -> None:
    assert repeater_level({"status": status}) == level


def test_missing_status_is_unknown() -> None:
    reception = Reception()
    reception.add({"dbm": -60, "status": "0"}, NOW)
    reception.add({"dbm": -70}, NOW)
    assert reception.last_path is None
    assert reception.direct.median == -60


@pytest.mark.parametrize("dbm", [0, 5, -151, True, "-60", None])
def test_no_signal_strength_counts_for_no_path(dbm: object) -> None:
    reception = Reception()
    reception.add({"dbm": dbm, "status": "0"}, NOW)
    reception.add(None, NOW)
    assert reception == Reception()


def test_the_way_of_the_last_telegram_is_not_kept() -> None:
    """A later one without a signal strength came some other way, or not."""
    reception = Reception()
    reception.add({"dbm": -60, "status": "0"}, NOW)
    assert reception.last_path is not None
    reception.add({}, NOW)
    assert reception.last_path is None
    assert reception.direct.readings


def test_only_recent_telegrams_count() -> None:
    reception = Reception()
    reception.add({"dbm": -50, "status": "1"}, NOW - timedelta(days=8))
    for index in range(25):
        reception.add({"dbm": -60 - index, "status": "0"}, NOW)
    assert reception.repeated.last is None
    assert len(reception.direct.readings) == 20
    assert reception.direct.median == -74


def _device(
    direct: int | None, repeated: int | None, dbm: int | None = -64
) -> EnOceanDevice:
    device = EnOceanDevice(DEVICE, "Lamp", [{"eep": "D2-01-01"}], dbm=dbm)
    for value, status in ((direct, "0"), (repeated, "1")):
        if value is not None:
            device.reception.add({"dbm": value, "status": status}, NOW)
    return device


@pytest.mark.parametrize(
    ("direct", "repeated", "codes", "status"),
    [
        (-86, -64, ["reception_by_repeater"], Status.OK),
        (-97, -64, ["reception_by_repeater"], Status.OK),
        (-86, -90, ["reception_weak"], Status.ATTENTION),
        (-97, None, ["reception_unusable"], Status.PROBLEM),
        (-70, -90, [], Status.OK),
        # Only heard through a repeater: the last value is all there is.
        (None, -64, [], Status.OK),
    ],
)
def test_the_direct_reception_is_rated(
    direct: int | None, repeated: int | None, codes: list[str], status: Status
) -> None:
    facts = gateway_facts({}, now=NOW, own_ids=frozenset({"FF000001"}))
    check = check_device(_device(direct, repeated), {}, facts)
    assert [finding.code for finding in check.findings] == codes
    assert check.status is status


def test_a_silent_repeater_helps_nobody() -> None:
    """Old repeated telegrams must not hide a weak device."""
    device = _device(-86, -64)
    assert helped_by_repeater(device)
    device.reception.add({"dbm": -86, "status": "0"}, NOW + timedelta(hours=25))
    assert not helped_by_repeater(device)
    device.reception.add({"dbm": -64, "status": "1"}, NOW + timedelta(hours=26))
    assert helped_by_repeater(device)


async def test_sensors_keep_both_ways_apart(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """A repeater close to the gateway does not make a weak device look good."""
    gateway.devices = [device_object(DEVICE, "D2-01-01", dbm=-64)]
    entry = await setup_bridge(hass, gateway)
    prefix = f"{gateway.eurid}_{DEVICE}"
    strength = await wait_for_entity(hass, "sensor", f"{prefix}_signal_strength")
    quality = await wait_for_entity(hass, "sensor", f"{prefix}_signal_quality")
    er.async_get(hass).async_update_entity(strength, disabled_by=None)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await wait_until(lambda: hass.states.get(strength) is not None)
    await gateway.wait_for_stream()
    # The list does not tell the path; its value still gives a first rating.
    assert hass.states.get(quality).state == "good"
    assert hass.states.get(strength).attributes["path"] is None

    for dbm, status in ((-86, "0"), (-64, "1")):
        message = telegram(DEVICE, [{"key": "switch", "value": "on", "channel": "0"}])
        message["telegram"]["telegramInfo"] = {
            "rorg": "D2",
            "status": status,
            "dbm": dbm,
        }
        await gateway.push(message)
    await wait_until(lambda: hass.states.get(strength).attributes["path"] == "repeater")
    state = hass.states.get(strength)
    assert state.state == "-64"
    assert state.attributes["direct_last"] == -86
    assert state.attributes["repeater_median"] == -64
    assert state.attributes["direct_received"] is not None
    assert hass.states.get(quality).state == "poor"

    (plan,) = async_build_plan(hass)
    (node,) = plan["devices"]
    assert node["signal"] == "relayed"
    assert (node["dbm"], node["repeater_dbm"]) == (-86, -64)


def test_the_former_place_of_a_gateway_no_longer_counts() -> None:
    """After it was moved, the reception of the last days would hide the new one."""
    reception = Reception()
    for _ in range(12):
        reception.add({"dbm": -85, "status": "0"}, NOW)
    for _ in range(4):
        reception.add({"dbm": -60, "status": "0"}, NOW)
    assert len(reception.direct.readings) == 16
    reception.add({"dbm": -61, "status": "0"}, NOW)
    assert [r.dbm for r in reception.direct.readings] == [-60] * 4 + [-61]


def test_single_strong_telegrams_change_nothing() -> None:
    reception = Reception()
    for dbm in [-85] * 8 + [-60, -85] * 5:
        reception.add({"dbm": dbm, "status": "0"}, NOW)
    assert len(reception.direct.readings) == 18
