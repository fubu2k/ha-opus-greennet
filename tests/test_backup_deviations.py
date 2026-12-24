"""The warning about changes on the gateway that nobody has confirmed."""

from __future__ import annotations

import copy
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.auth.models import User
from homeassistant.components import persistent_notification
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from custom_components.opus_greennet.config_backup.deviations import (
    MAX_NAMED,
    NOTIFICATION,
    DeviationWarning,
)
from custom_components.opus_greennet.config_backup.errors import JobError
from custom_components.opus_greennet.config_backup.fingerprint import fingerprint
from custom_components.opus_greennet.config_backup.manager import BackupManager
from tests.fake_gateway import FakeGateway, device_object
from tests.ha_helpers import setup_bridge
from tests.test_backup_api import Login, login, manager
from tests.test_backup_automatic import (
    FIRST,
    KEEP,
    LAST_NIGHT,
    NIGHT,
    PASSWORD,
    SECOND,
    _actuator,
    _english,
    _links,
    _night,
    _quick_scrypt,
    _set,
    ready,
)
from tests.test_backup_restore_races import Checked, _restore, checked
from tests.test_backup_undo import _check_undo, _undo, _written
from tests.test_config_backup import admin

__all__ = [
    "_english",
    "_quick_scrypt",
    "admin",
    "checked",
    "login",
    "manager",
    "ready",
]

STATE_FILE = ".storage/opus_greennet.deviations"


@pytest.fixture
async def watched(hass: HomeAssistant, ready: BackupManager) -> BackupManager:  # noqa: F811
    """Switch on the nightly look and the warning."""
    await ready.automatic.async_set(True, **KEEP)
    await ready.deviations.async_set(True, await ready.automatic.async_states())
    return ready


async def _found(manager: BackupManager) -> dict[str, list[str]]:  # noqa: F811
    found = (await manager.deviations.async_info())["found"]
    return {device["name"]: device["changes"] for device in found}


async def _confirm(manager: BackupManager, *names: str) -> None:  # noqa: F811
    found = (await manager.deviations.async_info())["found"]
    await manager.deviations.async_confirm(
        manager.gateways()[0]["entry_id"],
        [device["mark"] for device in found if device["name"] in names],
    )


def _told(hass: HomeAssistant) -> str | None:
    """Return the text of the notification, None without one."""
    notifications = persistent_notification._async_get_or_create_notifications(hass)
    notification = notifications.get(NOTIFICATION)
    return notification["message"] if notification else None


async def test_it_is_off_until_it_is_switched_on(
    hass: HomeAssistant,
    gateway: FakeGateway,
    ready: BackupManager,  # noqa: F811
) -> None:
    """Nothing is kept and nobody is told."""
    await ready.automatic.async_set(True, **KEEP)
    gateway.devices.pop()
    await _night(ready)
    assert await ready.deviations.async_info() == {"enabled": False, "found": []}
    assert _told(hass) is None
    assert (await ready.deviations._async_load())["gateways"] == {}


async def test_every_kind_of_change_is_in_one_notification(
    hass: HomeAssistant, gateway: FakeGateway, watched: BackupManager
) -> None:
    """Missing, new and changed devices; only the first time, without any radio."""
    await _night(watched)
    assert _told(hass) is None and await _found(watched) == {}
    gateway.requests.clear()
    first = gateway.devices[0]
    first |= {"friendlyId": "Lamp", "location": "Bath", "repeaterState": "level_1"}
    _set(first, "ledColor", "red")
    _links(first, [])
    gateway.devices[1] = _actuator("0511A003")
    await _night(watched)
    assert await _found(watched) == {
        "Light 1": [
            "now called “Lamp”",
            "changed: Room, LED colour, links to buttons and sensors, repeater mode",
        ],
        "Light 2": ["not on the gateway any more"],
        "Light 3": ["new on the gateway"],
    }
    text = _told(hass)
    assert text and "**Light 1**: now called “Lamp”\\; changed\\: Room" in text
    assert "**Light 2**" in text and "(/opus-backup)" in text
    paths = {path for method, path, _ in gateway.requests if method == "GET"}
    assert paths <= {"/system/info", "/devices", "/devices/states"}

    # Dismissed by the user: the same does not come back every night.
    persistent_notification.async_dismiss(hass, NOTIFICATION)
    await _night(watched)
    assert _told(hass) is None and len(await _found(watched)) == 3
    _set(first, "timer", 9)
    await _night(watched)
    assert "Light 1" in str(_told(hass))


async def test_what_is_confirmed_is_not_reported_again(
    hass: HomeAssistant, gateway: FakeGateway, watched: BackupManager
) -> None:
    """One device or all of them; a later change of it counts again."""
    _set(gateway.devices[0], "timer", 9)
    gateway.devices[1] = _actuator("0511A003")
    await _night(watched)
    before = (await watched.deviations.async_info())["found"]
    await _confirm(watched, "Light 1")
    assert set(await _found(watched)) == {"Light 2", "Light 3"}
    assert _told(hass) is None
    await _confirm(watched, "Light 2", "Light 3")
    await _night(watched)
    assert await _found(watched) == {} and _told(hass) is None

    # Not what the user has not seen.
    entry_id = watched.gateways()[0]["entry_id"]
    _set(gateway.devices[0], "timer", 10)
    _set(gateway.devices[1], "timer", 10)
    await _night(watched)
    assert set(await _found(watched)) == {"Light 1", "Light 3"}
    for wrong_entry, mark in ((entry_id, before[0]["mark"]), ("other", "x")):
        with pytest.raises(JobError, match="Something else was changed"):
            await watched.deviations.async_confirm(wrong_entry, [mark])
    assert set(await _found(watched)) == {"Light 1", "Light 3"}


async def test_a_value_that_is_set_back_is_no_deviation(
    hass: HomeAssistant, gateway: FakeGateway, watched: BackupManager
) -> None:
    """The notification goes as well."""
    gone = copy.deepcopy(gateway.devices)
    _set(gateway.devices[0], "timer", 9)
    gateway.devices.pop()
    await _night(watched)
    assert _told(hass)
    gateway.devices = gone
    await _night(watched)
    assert await _found(watched) == {} and _told(hass) is None


async def test_a_silent_actuator_is_not_missing(
    hass: HomeAssistant, gateway: FakeGateway, watched: BackupManager
) -> None:
    """The gateway still lists it, with old values, gaps or none at all."""
    silent = gateway.devices[0]
    whole = copy.deepcopy(silent)
    _set(silent, "timer", None)
    await _night(watched)
    for part in ("configuration", "linkTables", "repeaterState"):
        del silent[part]
    await _night(watched)
    assert await _found(watched) == {} and _told(hass) is None
    # A change that was seen before stays while it does not answer.
    _set(whole, "timer", 9)
    gateway.devices[0] = copy.deepcopy(whole)
    await _night(watched)
    for part in ("configuration", "linkTables"):
        del gateway.devices[0][part]
    await _night(watched)
    assert await _found(watched) == {"Light 1": ["changed: Timer"]}


async def test_a_missing_device_that_comes_back_with_gaps(
    gateway: FakeGateway, watched: BackupManager
) -> None:
    """What it does not say yet is compared once it does."""
    device = gateway.devices.pop()
    await _night(watched)
    bare = {
        key: value
        for key, value in device.items()
        if key not in ("configuration", "linkTables")
    }
    gateway.devices.append(bare)
    await _night(watched)
    assert await _found(watched) == {}
    changed = copy.deepcopy(device)
    _set(changed, "timer", 9)
    gateway.devices[1] = changed
    await _night(watched)
    assert await _found(watched) == {"Light 2": ["changed: Timer"]}


async def test_an_added_and_a_removed_setting_are_changes(
    gateway: FakeGateway, watched: BackupManager
) -> None:
    """As long as the gateway does not list them without a value."""
    parameters = gateway.devices[0]["configuration"]["parameters"]
    del parameters[0]
    parameters.append({"key": "somethingNew", "value": 1})
    for _ in range(2):
        await _night(watched)
        assert await _found(watched) == {"Light 1": ["changed: somethingNew, Timer"]}
    await _confirm(watched, "Light 1")
    assert await _found(watched) == {}


async def test_no_list_at_all_reports_nothing(
    hass: HomeAssistant, gateway: FakeGateway, watched: BackupManager
) -> None:
    """A gateway that is reset, off or half ready has its own notice."""
    devices, gateway.devices = gateway.devices, []
    with patch(
        "custom_components.opus_greennet.config_backup.automatic.async_call_later"
    ):
        assert (await _night(watched))["outcome"] == "failed"
        gateway.devices = devices
        gateway.status["/devices"] = 500
        assert (await _night(watched))["outcome"] == "failed"
    assert await _found(watched) == {} and _told(hass) is None


async def test_what_the_page_writes_is_wanted(
    hass: HomeAssistant, gateway: FakeGateway, checked: Checked
) -> None:
    """Writing back and undoing it; any other change is still reported."""
    manager, coordinator, check_id = checked  # noqa: F811
    deviations = manager.deviations
    entry_id = manager.gateways()[0]["entry_id"]

    async def look(device: dict[str, Any] | None = None) -> dict[str, list[str]]:
        backup = {
            "created": dt_util.utcnow().isoformat(),
            "devices": [device or copy.deepcopy(gateway.devices[0])],
            "eurid": coordinator.eag_id,
        }
        await deviations.async_look(entry_id, fingerprint(backup, {}))
        await deviations.async_tell()
        return await _found(manager)

    await deviations.async_set(True)
    before = copy.deepcopy(gateway.devices[0])
    assert await look() == {}
    undo_id = await _written(manager, check_id)
    after = copy.deepcopy(gateway.devices[0])
    # The gateway can show the state of before for a while.
    assert await look(before) == {}
    assert await look() == {}

    await _check_undo(manager, undo_id)
    assert not (await _undo(manager))["errors"]
    assert await look(after) == {}
    assert await look() == {} and _told(hass) is None

    # Now it is not the page any more, although it is the same value.
    assert await look(after) != {}
    assert _told(hass)
    assert await look(before) == {}


async def test_a_look_during_the_writing_is_put_right(
    gateway: FakeGateway, checked: Checked
) -> None:
    """The new value was seen before it was noted as written."""
    manager, coordinator, check_id = checked  # noqa: F811
    deviations = manager.deviations
    entry_id = manager.gateways()[0]["entry_id"]
    note = deviations.async_written

    async def look() -> None:
        backup = {
            "devices": copy.deepcopy(gateway.devices),
            "eurid": coordinator.eag_id,
        }
        await deviations.async_look(entry_id, fingerprint(backup, {}))

    async def late(*args: Any) -> None:
        await look()
        assert await _found(manager)
        await note(*args)

    await deviations.async_set(True)
    await look()
    with patch.object(deviations, "async_written", late):
        await _written(manager, check_id)
    assert await _found(manager) == {}


async def test_only_what_was_sent_is_wanted(
    gateway: FakeGateway, checked: Checked
) -> None:
    """Not a link that came from elsewhere, not a value the device refused."""
    manager, coordinator, check_id = checked  # noqa: F811
    deviations = manager.deviations
    entry_id = manager.gateways()[0]["entry_id"]

    async def look() -> dict[str, list[str]]:
        backup = {
            "devices": copy.deepcopy(gateway.devices),
            "eurid": coordinator.eag_id,
        }
        await deviations.async_look(entry_id, fingerprint(backup, {}))
        return await _found(manager)

    await deviations.async_set(True)
    await look()
    device = gateway.devices[0]
    path = f"/devices/{device['deviceId']}/linkTables"

    async def meddle(method: str, asked: str, body: Any) -> None:
        if method == "GET" and any(
            (m, p) == ("PUT", path) for m, p, _ in gateway.requests
        ):
            gateway.on_request = None
            device["linkTables"]["inbound"].append(
                {"deviceId": "FEF00077", "eep": "F6-02-01"}
            )
            device["configuration"]["parameters"][0]["value"] = 99.0

    gateway.on_request = meddle
    assert (await _restore(manager, check_id))["errors"]
    (changes,) = (await look()).values()
    assert changes == ["changed: Travel time, links to buttons and sensors"]
    # Confirmed, this is the wanted value, and no longer the one the page sent.
    await _confirm(manager, *await _found(manager))
    assert await look() == {}
    device["configuration"]["parameters"][0]["value"] = 25.5
    assert list((await look()).values()) == [["changed: Travel time"]]


async def test_writing_works_without_the_warning(
    checked: Checked, caplog: pytest.LogCaptureFixture
) -> None:
    """A failure here does not hide what was written."""
    manager, _, check_id = checked  # noqa: F811
    with patch.object(manager.deviations, "_async_note", side_effect=TypeError):
        await _written(manager, check_id)
    assert "can be reported as a change" in caplog.text


async def test_a_failure_does_not_stop_the_backup(
    gateway: FakeGateway, watched: BackupManager, caplog: pytest.LogCaptureFixture
) -> None:
    """The backup is worth more than the warning."""
    gateway.devices[0]["location"] = "Kitchen"
    with patch.object(watched.deviations, "async_look", side_effect=TypeError):
        assert (await _night(watched))["outcome"] == "saved"
    gateway.devices[0]["location"] = "Bath"
    with patch.object(watched.deviations._store, "async_save", side_effect=OSError):
        assert (await _night(watched))["outcome"] == "saved"
    assert "cannot be compared" in caplog.text


async def test_it_survives_a_restart(
    hass: HomeAssistant, gateway: FakeGateway, watched: BackupManager
) -> None:
    """What is still open is shown again, and what is confirmed is known."""
    _set(gateway.devices[0], "timer", 9)
    await _night(watched)
    persistent_notification.async_dismiss(hass, NOTIFICATION)
    again = BackupManager(hass)
    await again.deviations.async_start()
    assert "Light 1" in str(_told(hass))
    await _confirm(again, "Light 1")
    assert (await _night(again))["outcome"] == "unchanged"
    assert await _found(again) == {}
    await BackupManager(hass).deviations.async_start()
    assert _told(hass) is None


async def test_switching_off_forgets_everything(
    hass: HomeAssistant, gateway: FakeGateway, watched: BackupManager
) -> None:
    """Switched on again, the last backup is the confirmed state."""
    _set(gateway.devices[0], "timer", 9)
    await _night(watched)
    await watched.deviations.async_set(False)
    assert _told(hass) is None
    assert (await watched.deviations._async_load())["gateways"] == {}
    await watched.deviations.async_start()
    await watched.deviations.async_set(True, await watched.automatic.async_states())
    await _night(watched)
    assert await _found(watched) == {}


async def test_a_gateway_that_was_removed_is_forgotten(
    hass: HomeAssistant, gateway: FakeGateway, watched: BackupManager
) -> None:
    """Its devices are not reported as missing."""
    _set(gateway.devices[0], "timer", 9)
    await _night(watched)
    await hass.config_entries.async_remove(watched.gateways()[0]["entry_id"])
    await watched.automatic._async_night(None, 1)
    assert _told(hass) is None
    assert (await watched.deviations._async_load())["gateways"] == {}


async def test_names_are_shown_as_they_are(
    hass: HomeAssistant, gateway: FakeGateway, watched: BackupManager
) -> None:
    """No link or picture out of a name, no ID of a gateway, and a short list."""
    gateway.devices[0]["friendlyId"] = "[x](https://example.com)\n<img src=y>"
    gateway.devices.append({"deviceId": gateway.eurid, "eeps": []})
    await _night(watched)
    text = str(_told(hass))
    assert "\\[x\\]\\(https\\:\\/\\/example\\.com\\) \\<img src\\=y\\>" in text
    assert "gateway\\-id" in text
    shown = str(await watched.async_info())
    assert gateway.eurid.casefold() not in (text + shown).casefold()
    gateway.devices += [
        device_object(f"0511C0{n:02}", "D5-00-01") for n in range(MAX_NAMED + 5)
    ]
    await _night(watched)
    text = str(_told(hass))
    assert text.count("- **") == MAX_NAMED
    assert "and 7 more devices" in text


async def test_the_notification_is_in_the_language_of_home_assistant(
    hass: HomeAssistant, gateway: FakeGateway, watched: BackupManager
) -> None:
    """Whoever has the page open, and that page keeps its own."""
    hass.config.language = "de"
    gateway.devices.pop()
    await _night(watched)
    assert "nicht mehr am Gateway" in str(_told(hass))


async def test_a_damaged_file_switches_it_off(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    """The page itself keeps working."""
    warning = DeviationWarning(BackupManager(hass))
    with patch.object(
        warning._store, "async_load", AsyncMock(side_effect=HomeAssistantError)
    ):
        await warning.async_start()
    assert await warning.async_info() == {"enabled": False, "found": []}
    assert "cannot be read" in caplog.text


async def test_the_page_switches_and_confirms(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
    manager: BackupManager,  # noqa: F811
    login: Login,  # noqa: F811
) -> None:
    """Over the connection; without the nightly look there is no warning."""
    gateway.devices = [_actuator(), _actuator(SECOND)]
    await setup_bridge(hass, gateway)
    await manager.async_key_set(PASSWORD)
    browser = await login(admin)
    async with browser.connect() as call:
        await call("automatic", enabled=True, **KEEP)
        assert not (await call("info"))["result"]["deviations"]["enabled"]
        await call("automatic", enabled=True, warn=True, **KEEP)
        gateway.devices.pop()
        await manager.automatic._async_run(
            [manager.gateways()[0]["entry_id"]], final=True
        )
        # Left out, it stays as it is.
        await call("automatic", enabled=True, **KEEP)
        (found,) = (await call("info", language="de"))["result"]["deviations"]["found"]
        assert (found["name"], found["changes"]) == (
            "Light 2",
            ["nicht mehr am Gateway"],
        )
        assert FIRST not in str(found) and SECOND not in str(found)
        path = hass.config.path(STATE_FILE)
        text = await hass.async_add_executor_job(lambda: open(path).read())
        for secret in (gateway.eurid, PASSWORD, '"green"'):
            assert secret.casefold() not in text.casefold()
        entry_id = found["entry_id"]
        answer = await call("confirm_changes", entry_id=entry_id, marks=["x"])
        assert answer["error"]["code"] == "backup_error"
        answer = await call("confirm_changes", entry_id=entry_id, marks=[])
        assert answer["error"]["code"] == "invalid_format"
        await call("confirm_changes", entry_id=entry_id, marks=[found["mark"]])
        assert (await call("info"))["result"]["deviations"] == {
            "enabled": True,
            "found": [],
        }
        await call("automatic", enabled=False, warn=True, **KEEP)
        assert not (await call("info"))["result"]["deviations"]["enabled"]
    manager.automatic.async_stop()


async def test_an_older_value_after_a_newer_one_is_no_change(
    gateway: FakeGateway, watched: BackupManager
) -> None:
    """The gateway's time tells that it is only what it had stored before."""
    _set(gateway.devices[0], "timer", 9)
    gateway.devices[0]["configuration"]["lastUpdateTime"] = LAST_NIGHT
    await _night(watched)
    assert await _found(watched) == {}
    gateway.devices[0]["configuration"]["lastUpdateTime"] = NIGHT
    await _night(watched)
    assert await _found(watched) == {"Light 1": ["changed: Timer"]}
