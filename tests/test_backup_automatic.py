"""The backup at night: only after a change, without a password, and tidied up."""

from __future__ import annotations

import asyncio
import copy
import hashlib
import json
from collections.abc import Callable, Iterator
from datetime import datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.auth.models import User
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util

from custom_components.opus_greennet.config_backup import (
    automatic,
    gateway_engine,
    keys,
    store,
)
from custom_components.opus_greennet.config_backup.automatic import (
    AutomaticBackup,
    expendable,
)
from custom_components.opus_greennet.config_backup.errors import JobError
from custom_components.opus_greennet.config_backup.fingerprint import (
    fingerprint,
    merge,
)
from custom_components.opus_greennet.config_backup.health import async_backup_health
from custom_components.opus_greennet.config_backup.manager import BackupManager
from custom_components.opus_greennet.config_backup.texts import set_language
from custom_components.opus_greennet.const import DOMAIN
from tests.fake_gateway import FakeGateway, device_object
from tests.ha_helpers import setup_bridge
from tests.test_backup_api import Login, login, manager
from tests.test_config_backup import _finish, admin

__all__ = ["admin", "login", "manager"]

PASSWORD = "korrekt-pferd-batterie"
FIRST, SECOND, SENSOR = "0511A001", "0511A002", "0511B001"
STATE_FILE = ".storage/opus_greennet.automatic_backup"
KEEP = {"at": "05:30", "keep_last": 10, "keep_months": 6}
NIGHT, NEXT_NIGHT, LAST_NIGHT = (
    f"2026-12-{day}T04:10:00.000+0100" for day in (24, 25, 23)
)


@pytest.fixture(autouse=True)
def _english() -> None:
    set_language("en")


@pytest.fixture(autouse=True)
def _quick_scrypt(monkeypatch: pytest.MonkeyPatch) -> None:
    def quick(password: str, salt: bytes) -> bytes:
        return hashlib.scrypt(password.encode(), salt=salt, n=2**4, r=8, p=1, dklen=32)

    monkeypatch.setattr(keys, "password_key", quick)
    monkeypatch.setattr(store, "password_key", quick)


# -- what counts as a change ---------------------------------------------------


def _actuator(device_id: str = FIRST, time: str = NIGHT, **fields: Any) -> dict:
    return device_object(
        device_id,
        "D2-01-01",
        friendly_id=f"Light {device_id[-1]}",
        dbm=-60,
        lastSeen=time,
        configuration={
            "lastUpdateTime": time,
            "parameters": [
                {"key": "timer", "value": 5},
                {"key": "ledColor", "value": "green"},
                {"key": "lastVerticalMovementTime", "value": 11},
            ],
        },
        linkTables={
            "inbound": [
                {"deviceId": "FEF00001", "eep": "F6-02-01", "channel": 0},
                {"deviceId": "FEF00002", "eep": "F6-02-01", "channel": 0},
            ],
            "outbound": [],
        },
        repeaterState="off",
        **fields,
    )


def _backup(*devices: dict[str, Any], **fields: Any) -> dict[str, Any]:
    return {
        "created": "2026-12-24T04:30:00+00:00",
        "system_info": {"systemInfo": {"version": "v1.21.30"}},
        "devices": list(devices),
        "errors": [],
        **fields,
    }


def _found(before: dict[str, Any], now: dict[str, Any]) -> dict[str, list[str]]:
    changes = merge(fingerprint(before, {}), fingerprint(now, {}))
    return {key: value for key, value in changes.as_dict().items() if value}


def _set(device: dict[str, Any], key: str, value: Any, *, read: bool = True) -> None:
    """Change a setting; with ``read`` the gateway notes when it learned of it."""
    settings = device["configuration"]
    if read and (time := settings.get("lastUpdateTime")):
        later = datetime.fromisoformat(time) + timedelta(minutes=1)
        settings["lastUpdateTime"] = later.isoformat()
    for entry in device["configuration"]["parameters"]:
        if entry["key"] == key:
            entry["value"] = value


def _links(device: dict[str, Any], links: list[Any]) -> None:
    device["linkTables"]["inbound"] = links


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d.update(friendlyId="Lamp"),
        lambda d: d.update(location="Kitchen"),
        lambda d: d.update(eeps=[{"eep": "D2-01-02"}]),
        lambda d: _set(d, "timer", 6),
        lambda d: _set(d, "ledColor", "red"),
        lambda d: d["configuration"]["parameters"].append({"key": "new", "value": 1}),
        lambda d: _links(d, d["linkTables"]["inbound"][:1]),
        lambda d: d["linkTables"].update(outbound=[{"deviceId": SECOND}]),
        lambda d: d.update(repeaterState="level_1"),
    ],
)
def test_what_the_user_can_set_is_a_change(
    change: Callable[[dict[str, Any]], None],
) -> None:
    """Name, room, profile, settings, links and repeater, each on its own."""
    now = _actuator(time=NEXT_NIGHT)
    change(now)
    assert _found(_backup(_actuator()), _backup(now))["changed"]


@pytest.mark.parametrize(
    "change",
    [
        lambda d: None,
        lambda d: d.update(dbm=-91, lastSeen=NEXT_NIGHT),
        lambda d: d.update(states=[{"key": "switch", "value": "on"}]),
        lambda d: _set(d, "lastVerticalMovementTime", 12),
        lambda d: _set(d, "timer", 5.0),
        # Listed, but without a value at the moment.
        lambda d: _set(d, "timer", None),
        lambda d: _links(d, d["linkTables"]["inbound"][::-1]),
        # The gateway does not list these at the moment.
        lambda d: d.pop("repeaterState"),
        lambda d: d.pop("configuration"),
    ],
)
def test_what_changes_by_itself_is_none(
    change: Callable[[dict[str, Any]], None],
) -> None:
    """States, reception, measured values, order and gaps cause no backup."""
    now = _actuator(time=NEXT_NIGHT)
    change(now)
    before = fingerprint(_backup(_actuator()), {})
    first = fingerprint(_backup(now), {})
    assert not merge(before, first)
    # A gap is no change either once it is filled again.
    again = merge(first, fingerprint(_backup(_actuator(time=NEXT_NIGHT)), {}))
    assert not any(again.as_dict().values())


def test_new_and_removed_devices_and_another_firmware() -> None:
    """Each is named; the firmware only counts if both are known."""
    one, two = _actuator(), _actuator(SECOND)
    assert _found(_backup(one), _backup(one, two)) == {"new": ["Light 2"]}
    assert _found(_backup(one, two), _backup(one)) == {"removed": ["Light 2"]}
    newer = {"systemInfo": {"version": "v2.1.2"}}
    assert _found(_backup(one), _backup(one, system_info=newer)) == {
        "firmware": ["1.21.30", "2.1.2"]
    }
    assert _found(_backup(one), _backup(one, system_info=None)) == {}
    # It is remembered over a night without an answer.
    before, silent = (
        fingerprint(_backup(one, system_info=info), {})
        for info in ({"systemInfo": {"version": "v1.21.30"}}, None)
    )
    merge(before, silent)
    assert merge(silent, fingerprint(_backup(one, system_info=newer), {})).firmware
    assert not merge(None, before)


def test_an_entry_without_a_valid_id_can_be_the_missing_device() -> None:
    """Then nothing is reported as removed, and it is not new afterwards."""
    one, two = _actuator(), _actuator(SECOND)
    before = fingerprint(_backup(one, two), {})
    odd = fingerprint(
        _backup(one, errors=[{"path": "/devices", "error": "1 entry"}]), {}
    )
    assert not merge(before, odd)
    # But a backup made meanwhile lacks it.
    again = merge(odd, fingerprint(_backup(one, two), {}))
    assert again.filled and not again.new
    assert merge(odd, fingerprint(_backup(one), {})).removed == ["Light 2"]


def test_a_silent_device_with_older_values_is_no_change() -> None:
    """A thorough backup read it; what the gateway stored before is older."""
    old = _actuator(time=LAST_NIGHT)
    _set(old, "timer", 1)
    _links(old, [])
    read = _actuator(time="2026-12-23T18:00:00.000+0100")
    thorough = _backup(
        copy.deepcopy(old),
        created="2026-12-23T17:05:00+00:00",
        radio_reads={
            FIRST: {
                "configuration": {"configuration": read["configuration"]},
                "linkTables": {"linkTables": read["linkTables"]},
                "repeaterState": {"repeaterState": "off"},
            }
        },
    )
    before = fingerprint(thorough, {})
    silent = fingerprint(_backup(old), {})
    assert not merge(before, silent)
    # Read again the night after: the same as in the backup, so still nothing.
    assert not merge(before, fingerprint(_backup(_actuator(time=NEXT_NIGHT)), {}))
    # But what was changed since then counts, also links, which have no time.
    changed = _actuator(time=NEXT_NIGHT)
    _links(changed, [])
    assert merge(silent, fingerprint(_backup(changed), {})).changed == ["Light 1"]


def test_a_setting_that_changes_without_a_new_reading_is_no_change() -> None:
    """Seen with firmware 1.21.30: 1 s instead of 0.5 s for a silent actuator."""
    before = fingerprint(_backup(_actuator()), {})
    odd = _actuator()
    _set(odd, "timer", 1, read=False)
    silent = fingerprint(_backup(odd), {})
    assert not merge(before, silent)
    # The backup of that night holds the odd value, so the older one stays important.
    assert silent["devices"][FIRST]["carried"] == ["settings"]
    # The next reading shows whether it was changed.
    assert merge(silent, fingerprint(_backup(_actuator(time=NEXT_NIGHT)), {})).filled
    changed = _actuator(time=NEXT_NIGHT)
    _set(changed, "timer", 1)
    assert merge(before, fingerprint(_backup(changed), {})).changed == ["Light 1"]
    # Links have no time of their own.
    linked = _actuator()
    _links(linked, [])
    assert merge(before, fingerprint(_backup(linked), {})).changed == ["Light 1"]


def test_links_after_a_thorough_backup_are_compared_by_the_same_clock() -> None:
    """They come with a time by radio, but without one from the gateway."""
    device = _actuator(time=LAST_NIGHT)
    link_time = {"lastUpdateTime": "2026-12-23T04:20:00.000+0100"}
    thorough = _backup(
        device,
        created="2026-12-23T03:30:00+00:00",
        radio_reads={
            FIRST: {
                "configuration": {"configuration": device["configuration"]},
                "linkTables": {"linkTables": device["linkTables"] | link_time},
                "repeaterState": {"repeaterState": "off"},
            }
        },
    )
    before = fingerprint(thorough, {})
    assert not merge(before, fingerprint(_backup(device), {}))
    for change in ({"linkTables": {"inbound": []}}, {"repeaterState": "level_1"}):
        now = fingerprint(_backup(device | change), {})
        assert merge(before, now).changed == ["Light 1"], change


def test_links_read_without_the_settings_keep_their_own_time() -> None:
    """The settings are old then, but the links are not."""
    stored = _actuator(time=LAST_NIGHT)
    links = {"inbound": [], "outbound": []}
    before = fingerprint(
        _backup(stored, radio_reads={FIRST: {"linkTables": {"linkTables": links}}}), {}
    )
    assert not merge(before, fingerprint(_backup(stored), {}))
    now = _actuator(time="2026-12-25T04:10:00.000+0100") | {"repeaterState": "off"}
    later_on = fingerprint(_backup(now, created="2026-12-25T04:30:00+00:00"), {})
    assert merge(before, later_on).changed == ["Light 1"]


def test_the_same_values_with_an_older_time_are_no_gap() -> None:
    """A backup made now holds everything."""
    before = fingerprint(_backup(_actuator()), {})
    now = fingerprint(_backup(_actuator(time=LAST_NIGHT)), {})
    assert not merge(before, now)
    assert now["devices"][FIRST]["carried"] == []
    different = _actuator(time=LAST_NIGHT)
    _set(different, "timer", 1)
    now = fingerprint(_backup(different), {})
    assert not merge(before, now)
    assert now["devices"][FIRST]["carried"] == ["settings"]


def test_what_an_earlier_version_saved_can_be_compared() -> None:
    """Without the notes on what was carried over and what was only found."""
    one, two = _actuator(), _actuator(SECOND)
    before = fingerprint(_backup(one, two), {})
    for device in before["devices"].values():
        del device["carried"], device["found"]
    now = fingerprint(
        _backup(one, errors=[{"path": "/devices", "error": "1 entry"}]), {}
    )
    for _ in range(2):
        assert not merge(before, now)


def test_a_gateway_clock_that_is_behind_hides_no_change() -> None:
    """Its times say nothing then, so the values are compared."""
    before = fingerprint(_backup(_actuator()), {})
    changed = _actuator(time="2025-07-31T00:05:00.000+0100")
    _set(changed, "timer", 9)
    assert not merge(before, fingerprint(_backup(changed), {}))
    for gateway_time in ("2025-07-31T00:10:00+01:00", "2026-12-24T07:00:00+00:00"):
        now = fingerprint(_backup(changed), {}, gateway_time)
        assert merge(before, now).changed == ["Light 1"], gateway_time
    for gateway_time in ("2026-12-24T05:00:00+00:00", "soon", "2026-12-24T05:00:00"):
        now = fingerprint(_backup(changed), {}, gateway_time)
        assert not merge(before, now), gateway_time


def test_a_device_that_was_only_found_does_not_count() -> None:
    """Not when it comes, not when it goes, but once it is taken over."""
    one, found = _actuator(), _actuator(SECOND, operable=False)
    assert _found(_backup(one), _backup(one, found)) == {}
    first = fingerprint(_backup(one, found), {})
    merge(None, first)
    assert not merge(first, fingerprint(_backup(one), {}))
    taken = fingerprint(_backup(one, _actuator(SECOND)), {})
    assert merge(first, taken).new == ["Light 2"]
    # One that is in use does not leave because of this mark.
    assert not merge(taken, fingerprint(_backup(one, found), {}))


def test_a_gateway_clock_that_was_wrong_once() -> None:
    """A time in the future does not hide what is changed later."""
    before = fingerprint(_backup(_actuator(time="2030-01-01T04:10:00.000+0100")), {})
    now = _actuator(time=NEXT_NIGHT)
    _set(now, "timer", 9)
    later_on = _backup(now, created="2026-12-25T04:30:00+00:00")
    assert merge(before, fingerprint(later_on, {})).changed == ["Light 1"]


def test_the_fingerprint_holds_no_key_and_no_gateway_id() -> None:
    """It is stored without encryption."""
    device = _actuator(security={"key": "DEADBEEF"})
    _links(device, [{"deviceId": "AABB0011"}])
    text = json.dumps(
        fingerprint(
            _backup(device, eurid="AABB0011"), {FIRST: ("Lamp in Home Assistant", None)}
        )
    )
    for secret in ("DEADBEEF", "AABB0011", "aabb0011", "FEF0"):
        assert secret not in text


# -- tidying up ----------------------------------------------------------------


def _days(*days: int, now: datetime) -> dict[str, datetime]:
    return {str(day): now - timedelta(days=day) for day in days}


def test_the_last_ones_and_one_per_month_stay() -> None:
    """The latest of each month counts, and what is too old goes."""
    now = datetime(2026, 12, 24, 5, 30)
    backups = _days(*range(300), now=now)
    gone = expendable(backups, now, 10, 6)
    kept = [backups[key].date().isoformat() for key in backups if key not in gone]
    assert kept[:10] == [f"2026-12-{day}" for day in range(24, 14, -1)]
    assert kept[10:] == [
        "2026-11-30",
        "2026-10-31",
        "2026-09-30",
        "2026-08-31",
        "2026-07-31",
        "2026-06-30",
    ]
    assert len(expendable(backups, now, 1, 0)) == 299
    assert expendable(_days(0, 400, 800, now=now), now, 10, 6) == []


def test_month_limits_over_the_turn_of_the_year() -> None:
    """January is one month after December."""
    now = datetime(2027, 1, 1, 5, 30)
    backups = _days(0, 1, 2, 32, 62, now=now)
    assert expendable(backups, now, 1, 1) == ["2", "32", "62"]
    assert expendable(backups, now, 1, 2) == ["2", "62"]


def test_backups_from_a_wrong_clock_take_no_place_of_others() -> None:
    """They come last, however late their date is."""
    now = datetime(2027, 1, 8, 5, 30)
    backups = _days(0, 1, 2, -3000, -3001, now=now)
    # Three of them, and one of each month, as with any other date.
    assert expendable(backups, now, 3, 0) == ["-3000"]
    assert expendable(backups, now, 2, 0) == ["2", "-3000"]
    only = _days(-3000, -3001, now=now)
    assert expendable(only, now, 2, 0) == []


# -- the whole way -------------------------------------------------------------


@pytest.fixture
async def ready(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
) -> BackupManager:
    """Set up a gateway with two devices and a password."""
    gateway.devices = [_actuator(), _actuator(SECOND)]
    gateway.system_info = {"version": "OPUS v1.21.30_2025-07-31"}
    gateway.responses["/devices/states"] = {"header": {"httpStatus": 200}, "states": []}
    await setup_bridge(hass, gateway)
    manager = BackupManager(hass)  # noqa: F811
    await manager.async_key_set(PASSWORD)
    return manager


async def _night(manager: BackupManager, attempt: int = 1) -> dict[str, Any]:  # noqa: F811
    if manager.job is not None and manager.job["state"] != "running":
        manager.job = None  # Else the last job of the user stays in view.
    await manager.automatic._async_night(None, attempt)
    info = await manager.automatic.async_info()
    result: dict[str, Any] = info["last"]["results"][0]
    return result


async def test_a_backup_only_after_a_change(
    hass: HomeAssistant, gateway: FakeGateway, ready: BackupManager
) -> None:
    """The first one at once, then only when something is different."""
    assert (await ready.automatic.async_info())["enabled"] is False
    assert (await ready.automatic.async_info())["next"] is None
    gateway.requests.clear()
    await ready.automatic.async_set(True, **KEEP)
    info = await ready.async_info()
    assert info["automatic"]["last"]["results"][0]["outcome"] == "saved"
    (first,) = info["backups"]
    assert first["automatic"] is True
    assert first["id"].endswith("-v1.21.30-auto")
    assert "there is none yet" in ready.job["lines"][0]
    # Nothing was asked by radio.
    paths = {path for method, path, _ in gateway.requests if method == "GET"}
    assert paths <= {"/system/info", "/devices", "/devices/states", "/devices/stream"}
    opened = await ready.async_gateway_show(first["id"], PASSWORD)
    assert [device["id"] for device in opened["devices"]] == [FIRST, SECOND]

    # Switched and received differently.
    gateway.devices[0] |= {"dbm": -90, "states": [{"key": "switch", "value": "on"}]}
    assert await _night(ready) | {"entry_id": 0, "title": 0} == {
        "entry_id": 0,
        "title": 0,
        "outcome": "unchanged",
    }
    assert len(await hass.async_add_executor_job(ready.store.describe_all)) == 1

    _set(gateway.devices[0], "timer", 9)
    gateway.devices[1:] = [device_object(SENSOR, "D5-00-01", friendly_id="Door")]
    gateway.system_info = {"version": "OPUS v2.1.2"}
    result = await _night(ready)
    assert result["outcome"] == "saved"
    assert result["changed"] == ["Light 1"]
    assert result["new"] == ["Door"]
    assert result["removed"] == ["Light 2"]
    assert result["firmware"] == ["1.21.30", "2.1.2"]
    assert "  Removed: Light 2" in ready.job["lines"]
    assert (await _night(ready))["outcome"] == "unchanged"


async def test_a_backup_by_hand_covers_the_change(
    hass: HomeAssistant, gateway: FakeGateway, ready: BackupManager
) -> None:
    """There is no second one the night after, unless it was deleted."""
    await ready.automatic.async_set(True, **KEEP)
    entry_id = ready.gateways()[0]["entry_id"]
    gateway.devices[0]["location"] = "Kitchen"
    ready.async_gateway_create(entry_id, await ready.async_backup_key(), radio=False)
    job = await _finish(ready)
    by_hand = job["result"]["backup_id"]
    assert not by_hand.endswith("-auto")
    assert (await _night(ready))["outcome"] == "unchanged"
    with patch.object(automatic, "fingerprint", side_effect=TypeError):
        ready.async_gateway_create(
            entry_id, await ready.async_backup_key(), radio=False
        )
        assert (await _finish(ready))["state"] == "done"
    await ready.async_delete(by_hand)
    assert (await _night(ready))["outcome"] == "saved"
    assert "there is none yet" in ready.job["lines"][0]


async def test_a_forgotten_password_makes_a_new_backup(
    ready: BackupManager,
) -> None:
    """What was made before cannot be opened any more; a changed one is fine."""
    await ready.automatic.async_set(True, **KEEP)
    await ready.async_key_change(PASSWORD, "ein-neues-kennwort")
    assert (await _night(ready))["outcome"] == "unchanged"
    await ready.async_key_set("noch-ein-kennwort", replace=True)
    result = await _night(ready)
    assert result["outcome"] == "saved"
    assert await ready.async_gateway_show(result["backup_id"], "noch-ein-kennwort")


async def test_switching_on_needs_a_password_and_a_free_hour(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
) -> None:
    """Between 4 and 5 the gateway is busy with itself."""
    manager = BackupManager(hass)  # noqa: F811
    with pytest.raises(JobError, match="Set a password"):
        await manager.automatic.async_set(True, **KEEP)
    with pytest.raises(JobError, match="Between 4 and 5"):
        await manager.automatic.async_set(True, **{**KEEP, "at": "04:59"})
    assert (await manager.automatic.async_info())["enabled"] is False


async def test_the_setting_survives_a_restart(
    hass: HomeAssistant, ready: BackupManager
) -> None:
    """The time is waited for again, and what is known is kept."""
    await ready.automatic.async_set(True, **{**KEEP, "at": "06:15"})
    ready.automatic.async_stop()
    again = BackupManager(hass)
    with patch.object(automatic, "async_track_time_change") as track:
        await again.automatic.async_start()
    assert track.call_args.kwargs == {"hour": 6, "minute": 15, "second": 0}
    info = await again.automatic.async_info()
    assert info["next"][11:16] == "06:15"
    now = automatic.dt_util.now()
    assert now < datetime.fromisoformat(info["next"]) <= now + timedelta(days=1)
    assert (await _night(again))["outcome"] == "unchanged"

    # The time that was reached starts the comparison.
    with patch.object(again.automatic, "_async_run", AsyncMock(return_value=[])) as run:
        track.call_args.args[1](dt_util.now())
        await asyncio.sleep(0.05)
    run.assert_awaited_once()

    # Other numbers do not run it, switching off stops it.
    with patch.object(again.automatic, "_async_run") as run:
        await again.automatic.async_set(True, **{**KEEP, "keep_last": 3})
        await again.automatic.async_set(False, **KEEP)
    run.assert_not_called()
    assert again.automatic._stop_timer is None
    off = BackupManager(hass)
    await off.automatic.async_start()
    assert off.automatic._stop_timer is None


@pytest.mark.parametrize(
    ("last", "due"),
    [
        ("2026-12-22T04:30:00+00:00", True),
        ("2026-12-24T01:00:00+00:00", False),
        ("2030-01-01T00:00:00+00:00", False),
        ("2026-12-22T04:30:00", False),
        (7, False),
    ],
)
async def test_a_missed_night_is_made_up_for(
    hass: HomeAssistant,
    gateway: FakeGateway,
    ready: BackupManager,
    later: Any,
    last: Any,
    due: bool,
) -> None:
    """Home Assistant was off when it should have looked."""
    auto = ready.automatic
    now = datetime(2026, 12, 24, 12, tzinfo=dt_util.UTC)
    with (
        patch.object(dt_util, "now", return_value=dt_util.as_local(now)),
        patch.object(dt_util, "utcnow", return_value=now),
        # Its time would already be over by the real clock.
        patch.object(automatic, "async_track_time_change"),
    ):
        await auto.async_set(True, **{**KEEP, "at": "00:30"})
        data = await auto._async_load()
        data["last"]["time"] = last
        await auto._store.async_save(data)
        auto.async_stop()
        later.reset_mock()
        again = BackupManager(hass).automatic
        await again.async_start()
    assert later.call_count == due
    if due:
        assert later.call_args.args[1] == automatic.CATCH_UP_SECONDS
        with patch.object(again, "_async_run", AsyncMock(return_value=[])) as run:
            later.call_args.args[2](now)
            await asyncio.sleep(0.05)
        run.assert_awaited_once()
    again.async_stop()


async def test_a_backup_from_a_wrong_clock_is_followed_by_another(
    gateway: FakeGateway, ready: BackupManager
) -> None:
    """Else the last one would have a date in the future for years."""
    # Noon, because there is no backup in the hour the gateway needs for itself.
    future = dt_util.now().replace(hour=12) + timedelta(days=3000)
    with patch.object(dt_util, "now", return_value=future):
        await ready.automatic.async_set(True, **KEEP)
    entry_id = ready.gateways()[0]["entry_id"]
    health = await async_backup_health(ready, entry_id)
    assert health.gateway is None and "missing" in health.found

    assert (await _night(ready))["outcome"] == "saved"
    assert "the clock was wrong" in ready.job["lines"][0]
    health = await async_backup_health(ready, entry_id)
    assert health.gateway is not None and health.gateway <= dt_util.now()
    assert "missing" not in health.found
    assert (await _night(ready))["outcome"] == "unchanged"


async def test_damaged_settings_switch_it_off(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    """The page itself keeps working."""
    backup = AutomaticBackup(BackupManager(hass))
    with patch.object(backup._store, "async_load", side_effect=HomeAssistantError):
        await backup.async_start()
    assert (await backup.async_info())["enabled"] is False
    assert "cannot be read" in caplog.text


# -- when it does not work -----------------------------------------------------


@pytest.fixture
def later() -> Iterator[Any]:
    """Catch the further attempts instead of waiting for them."""
    with patch.object(automatic, "async_call_later") as call:
        yield call


async def test_a_gateway_without_an_answer_is_tried_again(
    hass: HomeAssistant, gateway: FakeGateway, ready: BackupManager, later: Any
) -> None:
    """After several attempts there is a notice, until it works again."""
    await ready.automatic.async_set(True, **KEEP)
    issues = ir.async_get(hass)
    gateway.status["/devices"] = 500
    for attempt in range(1, automatic.ATTEMPTS):
        assert (await _night(ready, attempt))["outcome"] == "failed"
        assert later.call_count == attempt
        assert issues.async_get_issue(DOMAIN, automatic.ISSUE_FAILED) is None
    assert (await _night(ready, automatic.ATTEMPTS))["error"]
    assert later.call_count == automatic.ATTEMPTS - 1
    assert issues.async_get_issue(DOMAIN, automatic.ISSUE_FAILED) is not None

    # The next attempt only asks those that failed.
    gateway.status.clear()
    later.call_args.args[2](dt_util.now())
    async with asyncio.timeout(10):
        while issues.async_get_issue(DOMAIN, automatic.ISSUE_FAILED):
            await asyncio.sleep(0.02)
    info = await ready.automatic.async_info()
    assert info["last"]["results"][0]["outcome"] == "unchanged"


async def test_an_empty_list_and_a_running_job_are_no_change(
    gateway: FakeGateway, ready: BackupManager, later: Any
) -> None:
    """Neither removes anything, and no two backups run at the same time."""
    await ready.automatic.async_set(True, **KEEP)
    devices, gateway.devices = gateway.devices, []
    assert "no devices" in (await _night(ready))["error"]
    gateway.devices = devices[:1]
    done = asyncio.Event()

    async def work(_: Any) -> dict[str, Any]:
        await done.wait()
        return {}

    ready._start("create", work)
    assert "already running" in (await _night(ready))["error"]
    with pytest.raises(JobError, match="already running"):
        await ready.async_key_change(PASSWORD, PASSWORD)
    done.set()
    await _finish(ready)
    assert (await _night(ready))["removed"] == ["Light 2"]


async def test_an_incomplete_backup_is_the_last_resort(
    hass: HomeAssistant, gateway: FakeGateway, ready: BackupManager, later: Any
) -> None:
    """It is tried again first, then kept and reported."""
    await ready.automatic.async_set(True, **KEEP)
    gateway.devices[0]["location"] = "Kitchen"
    gateway.status["/devices/states"] = 500
    assert "incomplete" in (await _night(ready))["error"]
    result = await _night(ready, automatic.ATTEMPTS)
    assert (result["outcome"], result["incomplete"]) == ("saved", True)
    assert ir.async_get(hass).async_get_issue(DOMAIN, automatic.ISSUE_FAILED)
    await ready.automatic.async_set(False, **KEEP)
    assert not ir.async_get(hass).async_get_issue(DOMAIN, automatic.ISSUE_FAILED)
    # Switched off while it was looking: nothing follows.
    later.reset_mock()
    gateway.status["/devices"] = 500
    await _night(ready)
    later.assert_not_called()


async def test_a_complete_backup_follows_an_incomplete_one(
    hass: HomeAssistant, gateway: FakeGateway, ready: BackupManager, later: Any
) -> None:
    """The notice stays until then, and no complete backup makes room for it."""
    auto = ready.automatic
    await auto.async_set(True, at="05:30", keep_last=1, keep_months=0)
    complete = (await auto.async_info())["last"]["results"][0]["backup_id"]
    issues = ir.async_get(hass)
    gateway.devices[0]["location"] = "Kitchen"
    gateway.status["/devices/states"] = 500
    first = (await _night(ready, automatic.ATTEMPTS))["backup_id"]
    assert ready.store.exists(complete)

    # Still incomplete, and nothing else is different: no further one, one look.
    result = await _night(ready)
    assert (result["outcome"], result["incomplete"]) == ("unchanged", True)
    later.assert_not_called()
    assert issues.async_get_issue(DOMAIN, automatic.ISSUE_FAILED)
    # Incomplete ones only take the place of each other.
    gateway.devices[0]["location"] = "Bath"
    second = (await _night(ready, automatic.ATTEMPTS))["backup_id"]
    assert not ready.store.exists(first)
    assert ready.store.exists(complete)
    # The next one can be either, so both are named.
    preview = await auto.async_preview(keep_last=1, keep_months=0)
    assert preview == [complete, second]

    gateway.status.clear()
    result = await _night(ready)
    assert (result["outcome"], result["incomplete"]) == ("saved", False)
    assert "the last one was incomplete" in ready.job["lines"][0]
    assert not issues.async_get_issue(DOMAIN, automatic.ISSUE_FAILED)
    assert not ready.store.exists(complete)
    assert ready.store.exists(second)
    assert (await _night(ready))["outcome"] == "unchanged"


async def test_an_incomplete_backup_by_hand_is_followed_too(
    gateway: FakeGateway, ready: BackupManager
) -> None:
    """It is the last one, but not good enough."""
    await ready.automatic.async_set(True, **KEEP)
    entry_id = ready.gateways()[0]["entry_id"]
    gateway.status["/devices/states"] = 500
    ready.async_gateway_create(entry_id, await ready.async_backup_key(), radio=False)
    assert (await _finish(ready))["result"]["outcome"] == "incomplete"
    gateway.status.clear()
    assert (await _night(ready))["outcome"] == "saved"
    assert (await _night(ready))["outcome"] == "unchanged"


async def test_a_silent_actuator_in_a_thorough_backup_is_no_reason(
    gateway: FakeGateway, ready: BackupManager
) -> None:
    """Without the radio the same is missing, until the gateway has read it."""
    entry_id = ready.gateways()[0]["entry_id"]
    settings = gateway.devices[0].pop("configuration")
    await ready.automatic.async_set(True, **KEEP)
    gateway.status[f"/devices/{FIRST}/configuration"] = 504
    ready.async_gateway_create(entry_id, await ready.async_backup_key(), radio=True)
    with patch.multiple(gateway_engine, FAILED_REST=0, NO_ANSWER_REST=0, AGAIN_REST=0):
        assert (await _finish(ready))["result"]["outcome"] == "incomplete"
    assert (await _night(ready))["outcome"] == "unchanged"
    gateway.devices[0]["configuration"] = settings
    assert (await _night(ready))["changed"] == ["Light 1"]


async def test_a_thorough_backup_without_the_heating_zones_is_no_reason(
    gateway: FakeGateway, ready: BackupManager
) -> None:
    """The night does not ask for them at all."""
    entry_id = ready.gateways()[0]["entry_id"]
    await ready.automatic.async_set(True, **KEEP)
    gateway.status["/devices?category=Heating"] = 500
    with (
        patch.object(gateway_engine, "_read_actuators", AsyncMock()),
        patch.object(
            gateway_engine,
            "_read_calendars",
            AsyncMock(
                side_effect=lambda client, calendars, errors, progress, zones: (
                    errors.append(
                        {"path": "/devices?category=Heating", "error": "status 500"}
                    )
                )
            ),
        ),
    ):
        ready.async_gateway_create(entry_id, await ready.async_backup_key(), radio=True)
        assert (await _finish(ready))["result"]["outcome"] == "incomplete"
    assert (await _night(ready))["outcome"] == "unchanged"


async def test_the_id_of_a_gateway_is_not_shown(
    gateway: FakeGateway, ready: BackupManager, caplog: pytest.LogCaptureFixture
) -> None:
    """A gateway that is listed without a name is called by its ID."""
    await ready.automatic.async_set(True, **KEEP)
    named = {"deviceId": "0511C0DE", "friendlyId": gateway.eurid, "eeps": []}
    # The gateway itself is no device that has been added.
    gateway.devices += [named, {"deviceId": gateway.eurid, "eeps": []}]
    result = await _night(ready)
    assert result["new"] == ["<gateway-id>"]
    assert ready.store.exists(result["backup_id"])
    assert result["entry_id"] == ready.gateways()[0]["entry_id"]
    assert "  New: <gateway-id>" in ready.job["lines"]
    gateway.status["/devices"] = 500
    with patch.object(
        ready, "async_read_stored", side_effect=JobError(f"no {gateway.eurid}")
    ):
        assert (await _night(ready))["error"] == "no <gateway-id>"
    assert gateway.eurid.casefold() not in caplog.text.casefold()


async def test_the_time_of_the_gateway_is_read_with_the_device_list(
    gateway: FakeGateway, ready: BackupManager
) -> None:
    """With a clock that fell back, a changed value is still backed up."""
    await ready.automatic.async_set(True, **KEEP)
    entry_id = ready.gateways()[0]["entry_id"]
    _set(gateway.devices[0], "timer", 9)
    gateway.devices[0]["configuration"]["lastUpdateTime"] = "2025-07-31T00:05:00+0100"
    assert (await _night(ready))["outcome"] == "unchanged"
    document = gateway.devices_document

    def with_time(time: str) -> Callable[[], dict[str, Any]]:
        return lambda: {
            **document(),
            "header": {"httpStatus": 200, "content": "devices", "timestamp": time},
        }

    now = dt_util.as_local(dt_util.utcnow())
    right = now.isoformat(timespec="milliseconds").replace("+01:00", "+0100")
    with patch.object(gateway, "devices_document", with_time(right)):
        assert (await ready.async_read_stored(entry_id))[2] == right
        assert (await _night(ready))["outcome"] == "unchanged"
    with patch.object(
        gateway, "devices_document", with_time("2025-07-31T00:10:00.000+0100")
    ):
        # By hand as well: this backup holds the new value, so none follows.
        ready.async_gateway_create(
            entry_id, await ready.async_backup_key(), radio=False
        )
        await _finish(ready)
        assert (await _night(ready))["outcome"] == "unchanged"
        _set(gateway.devices[0], "timer", 10)
        assert (await _night(ready))["changed"] == ["Light 1"]


async def test_nothing_is_read_while_a_job_runs(
    gateway: FakeGateway, ready: BackupManager
) -> None:
    """Else what it writes would be read half done."""
    await ready.automatic.async_set(True, **KEEP)
    done = asyncio.Event()

    async def work(_: Any) -> dict[str, Any]:
        await done.wait()
        return {}

    ready._start("create", work)
    gateway.requests.clear()
    assert "already running" in (await _night(ready))["error"]
    assert not [path for method, path, _ in gateway.requests if path == "/devices"]
    done.set()
    await _finish(ready)


async def test_switching_on_in_the_busy_hour_waits_for_the_night(
    ready: BackupManager, later: Any
) -> None:
    """The gateway restarts then; the first look follows at 5 o'clock."""
    busy = dt_util.now().replace(hour=4, minute=20, second=0, microsecond=0)
    with patch.object(dt_util, "now", return_value=busy):
        await ready.automatic.async_set(True, **KEEP)
    assert (await ready.automatic.async_info())["last"] is None
    assert later.call_args.args[1] == 40 * 60
    later.call_args.args[2](dt_util.now())
    async with asyncio.timeout(10):
        while (await ready.automatic.async_info())["last"] is None:
            await asyncio.sleep(0.02)
    info = await ready.automatic.async_info()
    assert info["last"]["results"][0]["outcome"] == "saved"


async def test_settings_that_cannot_be_used_are_replaced(hass: HomeAssistant) -> None:
    """The page opens and the time is waited for."""
    odd = {
        "enabled": True,
        "at": "soon",
        "keep_last": "all",
        "keep_months": -1,
        "gateways": [],
    }
    backup = AutomaticBackup(BackupManager(hass))
    with patch.object(backup._store, "async_load", AsyncMock(return_value=odd)):
        await backup.async_start()
    info = await backup.async_info()
    assert (info["at"], info["keep_last"], info["keep_months"]) == ("05:30", 10, 6)
    assert info["next"]
    backup.async_stop()


async def test_what_only_a_lost_backup_held_is_saved_again(
    gateway: FakeGateway, ready: BackupManager
) -> None:
    """The settings are missing in the first backup with the new password."""
    await ready.automatic.async_set(True, **KEEP)
    await ready.async_key_set("noch-ein-kennwort", replace=True)
    settings = gateway.devices[0].pop("configuration")
    assert (await _night(ready))["outcome"] == "saved"
    gateway.devices[0]["configuration"] = settings
    assert (await _night(ready))["changed"] == ["Light 1"]


@pytest.mark.parametrize("only_one_value", [False, True])
async def test_a_backup_with_a_gap_is_followed_by_one_without(
    gateway: FakeGateway, ready: BackupManager, only_one_value: bool
) -> None:
    """And the earlier one, which holds the missing settings, stays until then."""
    await ready.automatic.async_set(True, at="05:30", keep_last=1, keep_months=0)
    info = await ready.automatic.async_info()
    first = info["last"]["results"][0]["backup_id"]
    whole = copy.deepcopy(gateway.devices[0])
    if only_one_value:
        _set(gateway.devices[0], "timer", None)
    else:
        del gateway.devices[0]["configuration"]
    assert (await _night(ready))["outcome"] == "unchanged"
    gateway.devices[1]["location"] = "Bath"
    assert (await _night(ready))["changed"] == ["Light 2"]
    assert ready.store.exists(first)
    assert (await _night(ready))["outcome"] == "unchanged"

    gateway.devices[0] = whole
    result = await _night(ready)
    assert (result["outcome"], result["changed"]) == ("saved", [])
    assert "the last one was incomplete" in ready.job["lines"][0]
    assert not ready.store.exists(first)
    assert (await _night(ready))["outcome"] == "unchanged"


async def test_no_notice_for_a_gateway_that_is_gone(
    hass: HomeAssistant, gateway: FakeGateway, ready: BackupManager
) -> None:
    """Without it there is no page to switch this off."""
    gateway.status["/devices/states"] = 500
    await ready.automatic.async_set(True, **KEEP)
    await ready.automatic._async_night(None, 1)
    issues = ir.async_get(hass)
    assert issues.async_get_issue(DOMAIN, automatic.ISSUE_FAILED)
    await hass.config_entries.async_remove(ready.gateways()[0]["entry_id"])
    await ready.automatic._async_night(None, 1)
    assert not issues.async_get_issue(DOMAIN, automatic.ISSUE_FAILED)


async def test_half_an_emoji_in_a_name_harms_nothing(
    hass: HomeAssistant, gateway: FakeGateway, ready: BackupManager
) -> None:
    """The page gets its answer and the file is written."""
    await ready.automatic.async_set(True, **KEEP)
    gateway.devices[1] = _actuator("0511A003") | {"friendlyId": "Lamp \ud83d"}
    assert (await _night(ready))["new"] == ["Lamp"]
    json.dumps(await ready.async_info(), ensure_ascii=False).encode()
    again = BackupManager(hass)
    assert (await _night(again))["outcome"] == "unchanged"


async def test_new_numbers_keep_a_pending_attempt(
    gateway: FakeGateway, ready: BackupManager, later: Any
) -> None:
    """Switching off drops it."""
    await ready.automatic.async_set(True, **KEEP)
    gateway.status["/devices"] = 500
    await _night(ready)
    cancel = later.return_value
    await ready.automatic.async_set(True, **{**KEEP, "keep_last": 3})
    cancel.assert_not_called()
    await ready.automatic.async_set(False, **KEEP)
    cancel.assert_called_once()


@pytest.mark.parametrize(
    ("now", "then"), [("03:20", "03:50"), ("03:40", "05:00"), ("04:45", "05:15")]
)
def test_no_attempt_in_the_busy_hour(now: str, then: str) -> None:
    """The gateway restarts between 4 and 5 o'clock."""
    start = datetime.fromisoformat(f"2026-12-24T{now}").replace(
        tzinfo=dt_util.get_default_time_zone()
    )
    with patch.object(dt_util, "utcnow", return_value=dt_util.as_utc(start)):
        end = start + timedelta(seconds=automatic.retry_delay())
    assert end.strftime("%H:%M") == then


async def test_a_firmware_that_was_not_known_at_first(
    gateway: FakeGateway, ready: BackupManager
) -> None:
    """It is remembered once it is known, so the next update counts."""
    gateway.system_info = {}
    await ready.automatic.async_set(True, **KEEP)
    for version, outcome in (("1.21.30", "unchanged"), ("2.1.2", "saved")):
        gateway.system_info = {"version": f"OPUS v{version}_2025-07-31"}
        assert (await _night(ready))["outcome"] == outcome


async def test_other_failures_are_named(
    hass: HomeAssistant, gateway: FakeGateway, ready: BackupManager, later: Any
) -> None:
    """A full disk, a gateway that goes offline and what nobody thought of."""
    await ready.automatic.async_set(True, **KEEP)
    gateway.devices[0]["location"] = "Kitchen"
    with patch.object(ready.store, "write", side_effect=OSError(28, "No space")):
        assert "Unexpected" in (await _night(ready))["error"]
    with patch.object(automatic, "fingerprint", side_effect=TypeError):
        assert "Unexpected" in (await _night(ready))["error"]
    offline = {"interrupted": "gone", "devices": []}, {}, None
    with patch.object(ready, "async_read_stored", AsyncMock(return_value=offline)):
        assert (await _night(ready))["error"] == "gone"
    # A gateway that was removed since the last attempt is not looked for.
    entry_id = ready.gateways()[0]["entry_id"]
    await hass.config_entries.async_remove(entry_id)
    assert await ready.automatic._async_run([entry_id], final=False) == []


async def test_old_automatic_backups_go(
    hass: HomeAssistant,
    gateway: FakeGateway,
    ready: BackupManager,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Only those: not by hand, not uploaded, and not one that is still needed."""
    caplog.set_level("INFO")
    auto = ready.automatic
    keep = {"at": "05:30", "keep_last": 2, "keep_months": 0}
    await auto.async_set(True, **keep)
    entry_id = ready.gateways()[0]["entry_id"]
    data = await auto._async_load()
    content = ready.store.read(data["gateways"][entry_id]["backup_id"])
    ids = {}
    for name, mark in (
        ("old", "-auto"),
        ("open", "-auto"),
        ("gone", "-auto"),
        ("hand", ""),
        ("before", "-before"),
        ("unknown", "-auto"),
    ):
        ids[name] = ready.store.write("gateway", content, datetime(2026, 1, 1), mark)
    ids["upload"] = await ready.async_import(
        content, "opus-gateway-20260101-000000-abcd-auto.ogwp"
    )
    assert "-auto" not in ids["upload"]
    ready.store.delete(ids["gone"])
    # Even if one that was made by hand were noted here.
    made = data["gateways"][entry_id]["made"]
    made += [ids[name] for name in ("old", "open", "gone", "hand", "before")]
    await ready.open_parts.async_set(ids["open"], entry_id, FIRST, {"links"})

    numbers = {"keep_last": 2, "keep_months": 0}
    assert await auto.async_preview(**numbers) == [ids["old"]]
    assert await auto.async_preview(keep_last=9, keep_months=0) == []

    # Not while there is no new one.
    assert (await _night(ready))["outcome"] == "unchanged"
    assert ready.store.exists(ids["old"])
    gateway.devices[0]["location"] = "Kitchen"
    with patch.object(ready.store, "delete", side_effect=OSError("read-only")):
        assert (await _night(ready))["outcome"] == "saved"
    assert "cannot be removed" in caplog.text
    gateway.devices[0]["location"] = "Bath"
    assert (await _night(ready))["outcome"] == "saved"

    left = {name for name, key in ids.items() if ready.store.exists(key)}
    assert left == {"open", "hand", "before", "unknown", "upload"}
    assert f"Old automatic backup removed: {ids['old']}" in ready.job["lines"]
    assert f"Old automatic backup removed: {ids['old']}" in caplog.text


async def test_a_gateway_that_is_set_up_anew_keeps_its_full_backup(
    hass: HomeAssistant,
    gateway: FakeGateway,
    ready: BackupManager,
) -> None:
    """Its small backups must not push out the last one with all devices."""
    devices = [_actuator(f"0511A{number:03d}") for number in range(1, 13)]
    gateway.devices = devices
    auto = ready.automatic
    await auto.async_set(True, at="05:30", keep_last=2, keep_months=0)
    (full,) = (backup["id"] for backup in ready.store.describe_all())
    entry_id = ready.gateways()[0]["entry_id"]
    issue_id = f"automatic_backups_kept_{entry_id}"
    issues = ir.async_get(hass)

    gateway.devices = devices[:11]
    assert (await _night(ready))["outcome"] == "saved"
    assert issues.async_get_issue(DOMAIN, issue_id) is None
    for count in range(1, 5):
        gateway.devices = devices[:count]
        assert (await _night(ready))["outcome"] == "saved"
    assert ready.store.exists(full)
    assert await auto.async_preview(keep_last=1, keep_months=0) == []
    issue = issues.async_get_issue(DOMAIN, issue_id)
    assert issue is not None
    assert issue.translation_placeholders is not None
    assert issue.translation_placeholders["backup"] == full
    assert issue.translation_placeholders["before"] == "12"
    assert issue.translation_placeholders["now"] == "4"

    # Also after a restart, and until really all are back.
    ir.async_delete_issue(hass, DOMAIN, issue_id)
    again = BackupManager(hass)
    await again.automatic.async_start()
    again.automatic.async_stop()
    assert issues.async_get_issue(DOMAIN, issue_id) is not None
    gateway.devices = devices[:11]
    assert (await _night(ready))["outcome"] == "saved"
    assert ready.store.exists(full)
    gateway.devices = devices
    assert (await _night(ready))["outcome"] == "saved"
    assert issues.async_get_issue(DOMAIN, issue_id) is None
    assert not ready.store.exists(full)


async def test_a_list_with_gaps_does_not_count_as_full(
    hass: HomeAssistant,  # noqa: F811
    gateway: FakeGateway,
    ready: BackupManager,
) -> None:
    """What is only known from before is not in that backup."""
    devices = [_actuator(f"0511A{number:03d}") for number in range(1, 13)]
    gateway.devices = devices
    auto = ready.automatic
    await auto.async_set(True, at="05:30", keep_last=1, keep_months=0)
    (full,) = (backup["id"] for backup in ready.store.describe_all())
    entry_id = ready.gateways()[0]["entry_id"]
    # Entries without a valid ID: the missing devices can be among them.
    some = [{**device, "location": "Kitchen"} for device in devices[:3]]
    for listed in ([*some, {"deviceId": "", "friendlyId": "?"}], devices[:3]):
        gateway.devices = listed
        assert (await _night(ready))["outcome"] == "saved"
        fullest = (await auto.async_kept())[entry_id]
        assert (fullest["backup_id"], fullest["devices"]) == (full, 12)
        issue = ir.async_get(hass).async_get_issue(
            DOMAIN, f"automatic_backups_kept_{entry_id}"
        )
        assert issue is not None and issue.translation_placeholders is not None
        assert issue.translation_placeholders["now"] == "3"
    assert ready.store.exists(full)


async def test_deleting_the_full_backup_says_the_smaller_number_is_right(
    hass: HomeAssistant,
    gateway: FakeGateway,
    ready: BackupManager,
) -> None:
    """Then old ones go again."""
    gateway.devices = [_actuator(f"0511A{number:03d}") for number in range(1, 5)]
    auto = ready.automatic
    await auto.async_set(True, at="05:30", keep_last=1, keep_months=0)
    (full,) = (backup["id"] for backup in ready.store.describe_all())
    entry_id = ready.gateways()[0]["entry_id"]
    # Noted by a version that did not count the devices.
    del (await auto._async_load())["gateways"][entry_id]["fullest"]
    gateway.devices = gateway.devices[:1]
    assert (await _night(ready))["outcome"] == "saved"
    assert list(await auto.async_kept()) == [entry_id]
    issues = ir.async_get(hass)
    issue = issues.async_get_issue(DOMAIN, f"automatic_backups_kept_{entry_id}")
    # Goes with the entry, like its other notices.
    assert issue is not None and issue.data == {"config_entry_id": entry_id}

    await ready.async_delete(full)
    assert await auto.async_kept() == {}
    issue_id = f"automatic_backups_kept_{entry_id}"
    assert issues.async_get_issue(DOMAIN, issue_id) is None
    gateway.devices[0]["location"] = "Kitchen"
    assert (await _night(ready))["outcome"] == "saved"
    assert len(ready.store.describe_all()) == 1


async def _made(manager: BackupManager, *backups: tuple[int, str]) -> dict[str, str]:  # noqa: F811
    """Note automatic backups, each with its day and what it lacks."""
    data = await manager.automatic._async_load()
    known: dict[str, Any] = {"made": [], "incomplete": [], "gaps": []}
    ids = {}
    for day, lacks in backups:
        backup_id = f"gateway-202612{day:02}-053000-00{day:02}-auto"
        manager.store.folder.mkdir(mode=0o700, exist_ok=True)
        manager.store.path(backup_id).write_bytes(b"backup")
        known["made"].append(backup_id)
        if lacks:
            known[lacks].append(backup_id)
        known["backup_id"] = backup_id
        ids[f"{day}{lacks}"] = backup_id
    data["gateways"]["entry"] = known
    return ids


async def test_the_backup_just_made_stays_whatever_its_date(
    hass: HomeAssistant,
) -> None:
    """The clock can have been set back: then it looks like the oldest one."""
    manager = BackupManager(hass)  # noqa: F811
    ids = await _made(manager, (20, ""), (21, ""), (2, ""))
    auto = manager.automatic
    assert await auto._async_gone("entry", 1, 0) == [ids["20"]]
    data = await auto._async_load()
    data |= {"keep_last": 1, "keep_months": 0}
    await auto.async_tidy_up("entry")
    assert manager.store.exists(ids["2"])


@pytest.mark.parametrize("lacks", ["incomplete", "gaps"])
async def test_no_complete_backup_goes_after_one_that_lacks_something(
    hass: HomeAssistant, lacks: str
) -> None:
    """Only after a complete one it is certain that they are not needed."""
    manager = BackupManager(hass)  # noqa: F811
    auto = manager.automatic
    some = [(1, ""), (2, ""), (3, lacks), (4, lacks)]
    ids = await _made(manager, *some)
    assert await auto._async_gone("entry", 1, 0) == [ids[f"3{lacks}"]]
    ids = await _made(manager, *some, (5, ""))
    assert await auto._async_gone("entry", 1, 0) == [
        ids["2"],
        ids["1"],
        ids[f"3{lacks}"],
    ]


async def test_one_backup_stays_in_any_case(hass: HomeAssistant) -> None:
    """Also if the file asks for none."""
    auto = BackupManager(hass).automatic
    data = {**await auto._async_load(), "keep_last": 0, "keep_months": 0}
    auto._repair(data)
    assert (data["keep_last"], data["keep_months"]) == (1, 0)


async def test_the_page_switches_it(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
    manager: BackupManager,  # noqa: F811
    login: Login,  # noqa: F811
) -> None:
    """Over the connection, with every value checked."""
    gateway.devices = [_actuator()]
    await setup_bridge(hass, gateway)
    await manager.async_key_set(PASSWORD)
    browser = await login(admin)
    async with browser.connect() as call:
        assert (await call("automatic_preview", keep_last=10, keep_months=6))[
            "result"
        ] == []
        for wrong in (
            {"at": "5:30"},
            {"at": "24:00"},
            {"at": "05:30\n"},
            {"keep_last": 0},
            {"keep_months": -1},
            {"keep_last": 10**9},
        ):
            answer = await call("automatic", enabled=True, **{**KEEP, **wrong})
            assert answer["error"]["code"] == "invalid_format", wrong
        assert (await call("automatic", enabled=True, **KEEP))["success"]
        info = (await call("info"))["result"]
    assert info["automatic"]["enabled"] is True
    assert info["automatic"]["keep_last"] == 10
    assert info["automatic"]["last"]["results"][0]["outcome"] == "saved"
    assert info["backups"][0]["automatic"] is True
    path = hass.config.path(STATE_FILE)
    text = await hass.async_add_executor_job(lambda: open(path).read())
    assert gateway.eurid.casefold() not in text.casefold()
    manager.automatic.async_stop()


async def test_no_backup_of_a_state_that_a_job_wrote_into(
    hass: HomeAssistant, gateway: FakeGateway, ready: BackupManager
) -> None:
    """A job during the read can leave it half before and half after: try again."""
    await ready.automatic.async_set(True, **KEEP)
    _set(gateway.devices[0], "timer", 9)
    original = ready.async_read_stored

    async def read(entry_id: str) -> Any:
        result = await original(entry_id)

        async def work(_: Any) -> dict[str, Any]:
            return {}

        ready._start("gateway_restore", work)
        await _finish(ready)
        return result

    with patch.object(ready, "async_read_stored", read):
        failed = await _night(ready)
    assert failed["outcome"] == "failed"
    assert "nothing was saved" in failed["error"]
    assert len(await hass.async_add_executor_job(ready.store.describe_all)) == 1
    assert (await _night(ready))["outcome"] == "saved"


@pytest.mark.parametrize("ends_first", [True, False])
async def test_no_backup_of_a_state_that_a_setting_was_written_into(
    hass: HomeAssistant,
    gateway: FakeGateway,
    ready: BackupManager,
    ends_first: bool,  # noqa: FBT001
) -> None:
    """An action or a slider writes without a job: also then it is tried again."""
    await ready.automatic.async_set(True, **KEEP)
    coordinator = ready._coordinator(ready.gateways()[0]["entry_id"])
    device_id = gateway.devices[0]["deviceId"]
    _set(gateway.devices[0], "timer", 9)
    sent, go_on = asyncio.Event(), asyncio.Event()

    async def put(*_: Any, **__: Any) -> dict[str, Any]:
        sent.set()
        await go_on.wait()
        return {}

    read_gateway = gateway_engine.read_gateway

    async def read(*args: Any, **kwargs: Any) -> Any:
        result = await read_gateway(*args, **kwargs)
        write = hass.async_create_task(
            coordinator.async_set_device_link_tables(
                device_id, {"inbound": [{"index": 0}]}
            )
        )
        await sent.wait()
        if ends_first:
            go_on.set()
            await write
        return result

    with (
        patch.object(coordinator, "_require_write_access"),
        patch.object(coordinator.client, "async_put", put),
    ):
        with patch.object(gateway_engine, "read_gateway", read):
            failed = await _night(ready)
        assert failed["outcome"] == "failed"
        assert "nothing was saved" in failed["error"]
        if not ends_first:
            # Still being written: the next look would not tell either.
            assert (await _night(ready))["outcome"] == "failed"
        go_on.set()
        await hass.async_block_till_done()
    assert (await _night(ready))["outcome"] == "saved"


async def test_a_backup_at_night_leaves_the_last_result_in_view(
    gateway: FakeGateway, ready: BackupManager
) -> None:
    """What a restore has left to do by hand would be gone in the morning."""
    entry_id = ready.gateways()[0]["entry_id"]
    ready.async_gateway_create(entry_id, await ready.async_backup_key(), radio=False)
    by_hand = await _finish(ready)
    await ready.automatic.async_set(True, **KEEP)
    gateway.devices[0]["location"] = "Bath"
    await ready.automatic._async_night(None, 1)
    info = await ready.automatic.async_info()
    assert info["last"]["results"][0]["outcome"] == "saved"
    assert ready.job is by_hand


async def test_a_file_of_another_kind_switches_it_off(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    with patch.object(automatic.Store, "async_load", return_value=["enabled"]):
        info = await BackupManager(hass).automatic.async_info()
    assert info["enabled"] is False
    assert "cannot be read, so it is off" in caplog.text
