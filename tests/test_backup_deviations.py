"""The warning about changes on the gateway that nobody has confirmed."""

from __future__ import annotations

import asyncio
import copy
import json
import logging
from datetime import timedelta
from typing import Any
from unittest.mock import AsyncMock, Mock, patch

import pytest
from homeassistant.auth.models import User
from homeassistant.components import persistent_notification
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from custom_components.opus_greennet import protocol
from custom_components.opus_greennet.blind_times import DATA_BLIND_TIMES
from custom_components.opus_greennet.config_backup import device_setup
from custom_components.opus_greennet.config_backup.deviations import (
    MAX_NAMED,
    NOTIFICATION,
    DeviationWarning,
)
from custom_components.opus_greennet.config_backup.errors import JobError
from custom_components.opus_greennet.config_backup.fingerprint import fingerprint
from custom_components.opus_greennet.config_backup.manager import BackupManager
from custom_components.opus_greennet.const import CONF_ALLOW_SETTING_WRITES
from tests.fake_gateway import FakeGateway, device_object
from tests.ha_helpers import setup_bridge
from tests.test_backup_api import Login, login, manager
from tests.test_backup_automatic import (
    FIRST,
    KEEP,
    LAST_NIGHT,
    NEXT_NIGHT,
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
from tests.test_config_backup import DEVICE, _finish, admin
from tests.test_config_backup import PASSWORD as PASSWORD_OF_CHECK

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
    await ready.deviations.async_set(True)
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
    assert "**Light 2**" in text and "(/opus-backup/backup)" in text
    paths = {path for method, path, _ in gateway.requests if method == "GET"}
    assert paths <= {"/system/info", "/devices", "/devices/states"}

    # Dismissed by the user: the same does not come back every night.
    persistent_notification.async_dismiss(hass, NOTIFICATION)
    await _night(watched)
    assert _told(hass) is None and len(await _found(watched)) == 3
    _set(first, "timer", 9)
    await _night(watched)
    assert "Light 1" in str(_told(hass))


async def test_not_switched_on_while_a_setting_is_written(
    ready: BackupManager,  # noqa: F811
) -> None:
    """What is half before and half after is nothing to compare with later."""
    await ready.automatic.async_set(True, **KEEP)
    coordinator = ready._coordinator(ready.gateways()[0]["entry_id"])
    with (
        patch.object(coordinator._radio, "_stored_changes", 1),
        pytest.raises(JobError, match="Something else was changed"),
    ):
        await ready.deviations.async_set(True)
    assert (await ready.deviations.async_info())["enabled"] is False
    await ready.deviations.async_set(True)
    assert (await ready.deviations.async_info())["enabled"] is True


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


async def test_confirming_covers_only_what_was_shown(
    hass: HomeAssistant, gateway: FakeGateway, watched: BackupManager
) -> None:
    """What the gateway did not list then is still compared with the old value."""
    device = gateway.devices.pop()
    await _night(watched)
    back = copy.deepcopy(device)
    _set(back, "timer", None)
    _set(back, "ledColor", "red")
    gateway.devices.append(back)
    await _night(watched)
    assert await _found(watched) == {"Light 2": ["changed: LED colour"]}
    gateway.devices[1] = {"deviceId": SECOND, "eeps": back["eeps"], "operable": False}
    await _night(watched)
    assert await _found(watched) == {"Light 2": ["changed: LED colour"]}
    await _confirm(watched, "Light 2")
    gateway.devices[1] = back
    await _night(watched)
    assert await _found(watched) == {}
    _set(back, "timer", 99)
    await _night(watched)
    assert await _found(watched) == {"Light 2": ["changed: Timer"]}


async def test_another_order_is_no_news(
    hass: HomeAssistant, gateway: FakeGateway, watched: BackupManager
) -> None:
    """A dismissed notification stays away."""
    gateway.devices += [_actuator("0511A003"), _actuator("0511A004")]
    await _night(watched)
    persistent_notification.async_dismiss(hass, NOTIFICATION)
    gateway.devices.reverse()
    await _night(watched)
    assert len(await _found(watched)) == 2 and _told(hass) is None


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
    gone[0]["configuration"]["lastUpdateTime"] = NEXT_NIGHT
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
    whole["configuration"]["lastUpdateTime"] = NEXT_NIGHT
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


async def test_a_device_that_comes_back_without_a_value(
    gateway: FakeGateway, watched: BackupManager
) -> None:
    """The confirmed value is still known when it lists another one."""
    device = gateway.devices.pop()
    await _night(watched)
    gateway.devices.append(copy.deepcopy(device))
    _set(gateway.devices[1], "timer", None)
    await _night(watched)
    assert await _found(watched) == {}
    _set(gateway.devices[1], "timer", 99)
    await _night(watched)
    assert await _found(watched) == {"Light 2": ["changed: Timer"]}


async def test_a_device_the_gateway_only_hears_is_not_renamed(
    gateway: FakeGateway, watched: BackupManager
) -> None:
    """While it is reading it in, it knows neither name nor settings."""
    device = gateway.devices[1]
    gateway.devices[1] = {"deviceId": SECOND, "eeps": device["eeps"], "operable": False}
    for _ in range(2):
        await _night(watched)
        assert await _found(watched) == {}
    gateway.devices[1] = device | {"friendlyId": "Lamp"}
    await _night(watched)
    assert await _found(watched) == {"Light 2": ["now called “Lamp”"]}


async def test_the_notification_names_what_is_still_open(
    hass: HomeAssistant, gateway: FakeGateway, watched: BackupManager
) -> None:
    """One of two is set back; and a gateway that was switched off for a while."""
    _set(gateway.devices[0], "timer", 9)
    _set(gateway.devices[1], "timer", 9)
    await _night(watched)
    assert "Light 1" in str(_told(hass))
    _set(gateway.devices[0], "timer", 5)
    await _night(watched)
    assert "Light 1" not in str(_told(hass)) and "Light 2" in str(_told(hass))
    with patch.object(watched, "gateways", return_value=[]):
        await watched.deviations.async_tell()
    assert _told(hass) is None
    await watched.deviations.async_tell()
    assert "Light 2" in str(_told(hass))


async def test_an_added_and_a_removed_setting_are_changes(
    gateway: FakeGateway, watched: BackupManager
) -> None:
    """As long as the gateway does not list them without a value."""
    parameters = gateway.devices[0]["configuration"]["parameters"]
    del parameters[0]
    parameters.append({"key": "somethingNew", "value": 1})
    gateway.devices[0]["configuration"]["lastUpdateTime"] = NEXT_NIGHT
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


class _Watch:
    """Looks at the gateway of ``checked`` without the rest of the night."""

    def __init__(self, gateway: FakeGateway, checked: Checked) -> None:  # noqa: F811
        self.gateway = gateway
        self.manager, self.coordinator, self.check_id = checked
        self.entry_id = self.manager.gateways()[0]["entry_id"]
        self.device = gateway.devices[0]

    async def look(
        self, device: dict[str, Any] | None = None, *, days: float = 1
    ) -> list[str]:
        """Show a state the gateway got so many days from now."""
        shown = copy.deepcopy(device or self.gateway.devices[0])
        time = dt_util.utcnow() + timedelta(days=days)
        shown["configuration"]["lastUpdateTime"] = time.isoformat()
        backup = {"devices": [shown], "eurid": self.coordinator.eag_id}
        now = fingerprint(backup, {})
        await self.manager.deviations.async_look(self.entry_id, now, dt_util.utcnow())
        await self.manager.deviations.async_tell()
        return [
            text for texts in (await _found(self.manager)).values() for text in texts
        ]


@pytest.fixture
async def watch(gateway: FakeGateway, checked: Checked) -> _Watch:  # noqa: F811
    """Confirm the state before anything is written."""
    watch = _Watch(gateway, checked)
    await watch.manager.deviations.async_set(True)
    assert await watch.look(days=-1) == []
    return watch


def _foreign_link(device: dict[str, Any]) -> None:
    device["linkTables"]["inbound"].append({"deviceId": "FEF00077", "eep": "F6-02-01"})


TIME = "changed: Travel time"
LINKS = "links to buttons and sensors"


async def test_what_the_page_writes_is_wanted(
    hass: HomeAssistant, gateway: FakeGateway, watch: _Watch
) -> None:
    """Writing back and undoing it; any other change is still reported."""
    before = copy.deepcopy(gateway.devices[0])
    undo_id = await _written(watch.manager, watch.check_id)
    after = copy.deepcopy(gateway.devices[0])
    # The gateway can show older settings and links for a while.
    assert (
        await watch.look({**before, "friendlyId": after["friendlyId"]}, days=-1) == []
    )
    assert await watch.look() == []
    await _check_undo(watch.manager, undo_id)
    assert not (await _undo(watch.manager))["errors"]
    assert await watch.look(days=2) == [] and _told(hass) is None

    # Now it is not the page any more, although it is the same value.
    assert await watch.look(after, days=3) == [
        "now called “Rollo Süd”",
        f"{TIME}, {LINKS}",
    ]
    assert _told(hass)
    assert await watch.look(before, days=4) == []


async def test_writing_the_wanted_state_back_ends_the_report(
    gateway: FakeGateway, watch: _Watch
) -> None:
    """At once, so that nobody confirms what is not there any more."""
    values = watch.device["configuration"]["parameters"]
    values[0]["value"] = 77.0
    assert await watch.look() == [TIME]
    manager = watch.manager
    assert manager.job is not None
    check_id = manager.async_gateway_check(
        watch.entry_id, manager.job["backup_id"], PASSWORD_OF_CHECK, [DEVICE]
    )
    await _finish(manager)
    await _written(manager, check_id)
    assert await _found(manager) == {}
    assert await watch.look(days=2) == []


async def test_foreign_links_are_not_confirmed_by_adding_one(
    gateway: FakeGateway, watch: _Watch
) -> None:
    """The page sends the whole table, with what somebody else has linked."""
    _foreign_link(watch.device)
    manager = watch.manager
    assert manager.job is not None
    check_id = manager.async_gateway_check(
        watch.entry_id, manager.job["backup_id"], PASSWORD_OF_CHECK, [DEVICE]
    )
    await _finish(manager)
    await _written(manager, check_id)
    assert await watch.look() == [f"changed: {LINKS}"]


@pytest.mark.parametrize("arrived", [True, False])
async def test_what_was_sent_without_an_answer(
    gateway: FakeGateway, watch: _Watch, arrived: bool
) -> None:
    """It is wanted if it has arrived; after that look it is not waited for."""
    old = copy.deepcopy(watch.device["configuration"])

    async def silence(method: str, path: str, body: Any) -> None:
        if method == "PUT" and path.endswith("/configuration"):
            gateway.status[path] = 504

    gateway.on_request = silence
    result = await _restore(watch.manager, watch.check_id)
    assert result["errors"]
    gateway.on_request = None
    gateway.status.clear()
    values = watch.device["configuration"]["parameters"]
    values[0]["value"] = old["parameters"][0]["value"]
    # An older state of the gateway decides nothing.
    assert await watch.look(days=-0.5) == []
    if arrived:
        values[0]["value"] = 25.5
        assert await watch.look() == []
    else:
        assert await watch.look() == []
        values[0]["value"] = 25.5
        assert await watch.look(days=2) == [TIME]


async def test_a_repeater_mode_chosen_after_a_trial_is_wanted(watch: _Watch) -> None:
    deviations = watch.manager.deviations
    device_id = watch.device["deviceId"]
    # A gateway nobody watches.
    await deviations.async_repeater_set("another", device_id, "level_1")
    await deviations.async_repeater_set(watch.entry_id, device_id, "off")
    watch.device["repeaterState"] = "off"
    assert await watch.look(days=1) == []
    await deviations.async_repeater_set(watch.entry_id, device_id, "level_1")
    # The gateway can show the mode from before for a while.
    assert await watch.look(days=-1) == []
    watch.device["repeaterState"] = "level_1"
    assert await watch.look(days=1) == []
    # Anybody else's change is still reported.
    watch.device["repeaterState"] = "level_2"
    assert await watch.look(days=2) == ["changed: repeater mode"]
    with patch.object(deviations, "_async_load", side_effect=OSError):
        await deviations.async_repeater_set(watch.entry_id, device_id, "level_2")


async def test_a_value_changed_after_writing_is_reported(watch: _Watch) -> None:
    """Also if it is the one from before."""
    before = copy.deepcopy(watch.device["configuration"])
    await _written(watch.manager, watch.check_id)
    watch.device["configuration"] = before
    assert await watch.look() == [TIME]


async def test_a_look_during_the_writing_is_put_right(watch: _Watch) -> None:
    """The new values were seen before they were noted as written."""
    note = watch.manager.deviations.async_written

    async def late(*args: Any) -> None:
        assert await watch.look(days=0) == []
        await note(*args)

    with patch.object(watch.manager.deviations, "async_written", late):
        await _written(watch.manager, watch.check_id)
    assert await _found(watch.manager) == {}


@pytest.mark.parametrize("arrived", [True, False])
async def test_a_restart_during_the_writing(
    hass: HomeAssistant, gateway: FakeGateway, watch: _Watch, arrived: bool
) -> None:
    """What had arrived by then is no change that nobody wanted."""
    reached = asyncio.Event()

    async def hold(method: str, path: str, body: Any) -> None:
        if method == "PUT" and path.endswith("/linkTables"):
            reached.set()
            await asyncio.sleep(0.2)

    old = copy.deepcopy(gateway.devices[0])
    gateway.on_request = hold
    watch.manager.async_gateway_restore(watch.check_id)
    await asyncio.wait_for(reached.wait(), 20)
    task = watch.manager._task
    assert task is not None
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    gateway.on_request = None
    await asyncio.sleep(0.3)
    watch.manager = BackupManager(hass)
    if not arrived:
        gateway.devices[0] = old
    assert await watch.look() == []
    # Waited for once only.
    gateway.devices[0]["configuration"]["parameters"][0]["value"] = 77.0
    assert await watch.look(days=2) == [TIME]


async def test_what_was_not_sent_in_the_end_is_not_waited_for(
    gateway: FakeGateway, watch: _Watch
) -> None:
    """Somebody else sets the same links later: that is a change."""
    reads = 0

    async def silent(method: str, path: str, body: Any) -> None:
        nonlocal reads
        if method == "GET" and path.endswith("/linkTables"):
            reads += 1
            # The last look right before the links are sent.
            if reads == 2:
                gateway.status[path] = 504

    gateway.on_request = silent
    await _restore(watch.manager, watch.check_id)
    assert not [
        path
        for method, path, _ in gateway.requests
        if method == "PUT" and path.endswith("/linkTables")
    ]
    data = await watch.manager.deviations._async_load()
    assert not {"inbound", "outbound"} & {
        part
        for parts in data["gateways"][watch.entry_id]["pending"].values()
        for part, values in parts.items()
        if values
    }


async def test_a_look_that_read_before_the_writing_decides_nothing(
    watch: _Watch,
) -> None:
    """It ends after it, with the name and the values of before."""
    started = dt_util.utcnow()
    old = {
        "devices": copy.deepcopy(watch.gateway.devices),
        "eurid": watch.coordinator.eag_id,
    }
    await _written(watch.manager, watch.check_id)
    deviations = watch.manager.deviations
    await deviations.async_look(watch.entry_id, fingerprint(old, {}), started)
    assert await _found(watch.manager) == {}
    assert await watch.look() == []


async def test_links_written_twice_while_the_device_was_silent(
    gateway: FakeGateway, watch: _Watch
) -> None:
    """The second table starts from the first one, which was the page as well."""
    path = f"/devices/{DEVICE}/linkTables"

    async def silence(method: str, asked: str, body: Any) -> None:
        if method == "GET" and any(
            (m, p) == ("PUT", path) for m, p, _ in gateway.requests
        ):
            gateway.status[path] = 504

    gateway.on_request = silence
    undo_id = (await _restore(watch.manager, watch.check_id)) and (
        watch.manager.job or {}
    )["result"]["undo_id"]
    gateway.on_request = None
    gateway.status.clear()
    await _check_undo(watch.manager, undo_id)
    assert not (await _undo(watch.manager))["errors"]
    assert await _found(watch.manager) == {}
    assert await watch.look() == []


async def test_only_what_was_sent_is_wanted(
    gateway: FakeGateway, watch: _Watch
) -> None:
    """Not a link that came from elsewhere, not a value the device refused."""
    path = f"/devices/{DEVICE}/linkTables"

    async def meddle(method: str, asked: str, body: Any) -> None:
        if method == "GET" and any(
            (m, p) == ("PUT", path) for m, p, _ in gateway.requests
        ):
            gateway.on_request = None
            _foreign_link(watch.device)
            watch.device["configuration"]["parameters"][0]["value"] = 99.0

    gateway.on_request = meddle
    assert (await _restore(watch.manager, watch.check_id))["errors"]
    both = [f"{TIME}, {LINKS}"]
    assert [*(await _found(watch.manager)).values()] == [both]
    assert await watch.look() == both
    await _confirm(watch.manager, *await _found(watch.manager))
    assert await watch.look(days=2) == []


async def test_writing_to_a_device_that_was_reported_missing(watch: _Watch) -> None:
    """Learned in again and written back, it is as it was."""
    nothing = {"devices": [], "eurid": watch.coordinator.eag_id}
    await watch.manager.deviations.async_look(
        watch.entry_id, fingerprint(nothing, {}), dt_util.utcnow()
    )
    assert len(await _found(watch.manager)) == 1
    await _written(watch.manager, watch.check_id)
    assert await watch.look() == []


async def test_writing_to_a_device_nobody_has_confirmed(
    watch: _Watch,
) -> None:
    """It stays new until the user confirms it."""
    data = await watch.manager.deviations._async_load()
    data["gateways"][watch.entry_id]["confirmed"]["devices"].clear()
    await _written(watch.manager, watch.check_id)
    assert await watch.look() == ["new on the gateway"]


async def test_writing_works_without_the_warning(
    checked: Checked,  # noqa: F811
    caplog: pytest.LogCaptureFixture,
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


async def test_the_name_for_no_room_is_no_change_after_an_update(
    hass: HomeAssistant, gateway: FakeGateway, watched: BackupManager
) -> None:
    """Earlier versions noted the name firmware 1.21.31 sends as a room."""
    gateway.devices[0]["location"] = protocol.NO_ROOM
    with patch.object(protocol, "NO_ROOM", None):
        await _night(watched)
        await _confirm(watched, "Light 1")
    again = BackupManager(hass)
    await again.deviations.async_start()
    assert (await _night(again))["outcome"] == "unchanged"
    assert await _found(again) == {}

    gateway.devices[0]["location"] = "Bath"
    assert (await _night(again))["outcome"] == "saved"
    assert list(await _found(again)) == ["Light 1"]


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
    await watched.deviations.async_set(True)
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
    data = await watched.deviations._async_load()
    assert gateway.eurid.casefold() not in str(data).casefold()
    shown = str(await watched.async_info())
    assert gateway.eurid.casefold() not in (text + shown).casefold()
    gateway.devices += [
        device_object(f"0511C0{n:02}", "D5-00-01") for n in range(MAX_NAMED + 5)
    ]
    await _night(watched)
    text = str(_told(hass))
    assert text.count("- **") == MAX_NAMED
    assert "and 6 more devices" in text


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
    gateway.devices[0]["configuration"]["lastUpdateTime"] = NEXT_NIGHT
    await _night(watched)
    assert await _found(watched) == {"Light 1": ["changed: Timer"]}


# -- what the third review found ------------------------------------------------


async def test_the_same_change_after_a_write_back_is_told_again(
    hass: HomeAssistant, watch: _Watch
) -> None:
    """Writing back removes the notification; the same value again is news."""
    values = watch.device["configuration"]["parameters"]
    values[0]["value"] = 77.0
    assert await watch.look() == [TIME]
    assert _told(hass)
    manager = watch.manager
    assert manager.job is not None
    check_id = manager.async_gateway_check(
        watch.entry_id, manager.job["backup_id"], PASSWORD_OF_CHECK, [DEVICE]
    )
    await _finish(manager)
    await _written(manager, check_id)
    assert _told(hass) is None
    values[0]["value"] = 77.0
    assert await watch.look(days=2) == [TIME]
    assert _told(hass)


async def test_writing_settings_that_were_not_known(watch: _Watch) -> None:
    """The others of the same device are no change then."""
    data = await watch.manager.deviations._async_load()
    known = data["gateways"][watch.entry_id]
    for state in ("confirmed", "seen"):
        del known[state]["devices"][DEVICE]["parts"]["settings"]
    await _written(watch.manager, watch.check_id)
    assert await _found(watch.manager) == {}
    assert await watch.look() == []


async def test_a_refused_value_is_not_confirmed(
    gateway: FakeGateway, watch: _Watch
) -> None:
    """Also if the links then do not answer, so that nothing is compared."""
    values = watch.device["configuration"]["parameters"]
    values[0]["value"] = 77.0
    assert await watch.look() == [TIME]
    manager = watch.manager
    assert manager.job is not None
    check_id = manager.async_gateway_check(
        watch.entry_id, manager.job["backup_id"], PASSWORD_OF_CHECK, [DEVICE]
    )
    await _finish(manager)
    path = f"/devices/{DEVICE}/linkTables"

    async def stubborn(method: str, asked: str, body: Any) -> None:
        if method == "GET" and any(
            (m, p) == ("PUT", path) for m, p, _ in gateway.requests
        ):
            values = watch.device["configuration"]["parameters"]
            values[0]["value"] = 77.0
            gateway.status[path] = 503

    gateway.on_request = stubborn
    assert (await _restore(manager, check_id))["errors"]
    gateway.on_request = None
    gateway.status.clear()
    assert TIME in (await watch.look(days=2))[0]


async def test_a_device_read_in_when_it_was_switched_on(
    gateway: FakeGateway,
    ready: BackupManager,  # noqa: F811
) -> None:
    """Its name follows later and is none that somebody has changed."""
    device = gateway.devices[1]
    await ready.automatic.async_set(True, **KEEP)
    gateway.devices[1] = device | {"friendlyId": "", "operable": False}
    await ready.deviations.async_set(True)
    gateway.devices[1] = device
    await _night(ready)
    assert await _found(ready) == {}
    gateway.devices[1] = device | {"friendlyId": "Lamp"}
    await _night(ready)
    assert await _found(ready) == {"Light 2": ["now called “Lamp”"]}


async def test_the_present_state_is_confirmed_when_switching_on(
    gateway: FakeGateway,
    ready: BackupManager,  # noqa: F811
) -> None:
    """Not the one of the last backup, unless the gateway does not answer."""
    await ready.automatic.async_set(True, **KEEP)
    _set(gateway.devices[0], "timer", 9)
    await ready.deviations.async_set(True)
    await _night(ready)
    assert await _found(ready) == {}
    await ready.deviations.async_set(False)
    _set(gateway.devices[0], "timer", 10)
    gateway.status["/devices"] = 500
    await ready.deviations.async_set(True)
    gateway.status.clear()
    await _night(ready)
    assert await _found(ready) == {"Light 1": ["changed: Timer"]}


async def test_not_switched_on_while_the_page_writes(
    ready: BackupManager,  # noqa: F811
) -> None:
    """What is read then would be half done."""
    done = asyncio.Event()

    async def work(_: Any) -> dict[str, Any]:
        await done.wait()
        return {}

    states = ready.automatic.async_states

    async def meanwhile() -> Any:
        ready._start("gateway_restore", work)
        return await states()

    with (
        patch.object(ready.automatic, "async_states", meanwhile),
        pytest.raises(JobError, match="Something else"),
    ):
        await ready.deviations.async_set(True)
    with pytest.raises(JobError, match="already running"):
        await ready.deviations.async_set(True)
    done.set()
    await _finish(ready)
    assert not (await ready.deviations.async_info())["enabled"]


async def test_not_switched_on_while_a_blind_is_measured(
    ready: BackupManager,  # noqa: F811
) -> None:
    """Its raised times would count as the normal ones, and later as a change."""

    async def meanwhile() -> Any:
        ready.hass.data[DATA_BLIND_TIMES] = Mock(measuring=True)
        return {}

    times = ready.hass.data.get(DATA_BLIND_TIMES)
    try:
        with (
            patch.object(ready.automatic, "async_states", meanwhile),
            pytest.raises(JobError, match="A blind is being measured"),
        ):
            await ready.deviations.async_set(True)
    finally:
        if times is None:
            ready.hass.data.pop(DATA_BLIND_TIMES)
        else:
            ready.hass.data[DATA_BLIND_TIMES] = times
    assert not (await ready.deviations.async_info())["enabled"]


async def test_switching_off_wins_over_a_slow_switching_on(
    ready: BackupManager,  # noqa: F811
) -> None:
    """Without the nightly look there is no warning."""
    going = asyncio.Event()

    async def slow() -> dict[str, Any]:
        await going.wait()
        return {}

    with patch.object(ready.automatic, "async_states", slow):
        on = asyncio.create_task(ready.deviations.async_set(True))
        await asyncio.sleep(0)
        off = asyncio.create_task(ready.deviations.async_set(False))
        await asyncio.sleep(0)
        going.set()
        await asyncio.gather(on, off)
    assert not (await ready.deviations.async_info())["enabled"]


async def test_nothing_is_read_in_the_busy_hour(
    ready: BackupManager,  # noqa: F811
) -> None:
    """The list may be incomplete while the gateway restarts."""
    busy = dt_util.now().replace(hour=4, minute=10)
    with patch.object(dt_util, "now", return_value=busy):
        assert await ready.automatic.async_states() == {}


async def test_switching_on_without_any_state(
    gateway: FakeGateway,
    ready: BackupManager,  # noqa: F811
) -> None:
    """Then it is what is seen next."""
    devices, gateway.devices = gateway.devices, []
    await ready.deviations.async_set(True)
    assert (await ready.deviations._async_load())["gateways"] == {}
    gateway.devices = devices
    await ready.automatic.async_set(True, **KEEP)
    assert len((await ready.deviations._async_load())["gateways"]) == 1
    assert await _found(ready) == {}


async def test_a_new_device_that_changes_again_has_to_be_seen(
    gateway: FakeGateway, watched: BackupManager
) -> None:
    """Confirming it covers everything about it, so what was shown must be it."""
    gateway.devices.append(_actuator("0511A003"))
    await _night(watched)
    (before,) = (await watched.deviations.async_info())["found"]
    _set(gateway.devices[2], "timer", 9)
    await _night(watched)
    with pytest.raises(JobError):
        await watched.deviations.async_confirm(before["entry_id"], [before["mark"]])
    await _confirm(watched, "Light 3")
    assert await _found(watched) == {}


async def test_ids_and_odd_keys_do_not_reach_the_file(
    hass: HomeAssistant, gateway: FakeGateway, watched: BackupManager
) -> None:
    """A setting named after the gateway, half an emoji, a device without a name."""
    parameters = gateway.devices[0]["configuration"]["parameters"]
    parameters.append({"key": f"x{gateway.eurid}", "value": 1})
    parameters.append({"key": "bad\ud83d", "value": 1})
    gateway.devices[0]["configuration"]["lastUpdateTime"] = NEXT_NIGHT
    gateway.devices.append({"deviceId": "0511C0DE", "eeps": []})
    await _night(watched)
    assert await _found(watched) == {
        "Light 1": ["changed: bad?"],
        "…C0DE": ["new on the gateway"],
    }
    data = await watched.deviations._async_load()
    assert gateway.eurid.casefold() not in str(data).casefold()
    json.dumps([data, await watched.async_info()], ensure_ascii=False).encode()

    # Another gateway in the list is set up here later.
    await _confirm(watched, "…C0DE")
    masked = watched.masked

    def with_another(value: Any) -> Any:
        if isinstance(value, str):
            return masked(value).replace("0511C0DE", "<gateway-id>")
        return masked(value)

    known = next(iter(data["gateways"].values()))
    known["written"]["0511C0DE"] = dt_util.utcnow().isoformat()
    with patch.object(watched, "masked", with_another):
        await _night(watched)
        assert "0511C0DE" not in str(data)
        assert set(await _found(watched)) == {"Light 1"}


@pytest.mark.parametrize(
    "damage",
    [
        lambda data: [],
        lambda data: {"enabled": True, "gateways": []},
        lambda data: {"enabled": True, "gateways": {"x": {}}},
        lambda data: _changed(data, "confirmed", {}),
        lambda data: _changed(data, "seen", {**_state(data), "devices": {FIRST: {}}}),
        lambda data: _changed(data, "told", None),
        lambda data: _changed(data, "written", {FIRST: "soon"}),
        lambda data: _changed(data, "pending", {FIRST: {"settings": None}}),
        lambda data: _changed(data, "pending", {FIRST: []}),
    ],
)
async def test_a_file_somebody_has_edited_harms_nothing(
    hass: HomeAssistant, watched: BackupManager, damage: Any
) -> None:
    """The integration starts, the page opens and the night starts anew."""
    data = copy.deepcopy(await watched.deviations._async_load())
    again = BackupManager(hass)
    with patch.object(
        again.deviations._store, "async_load", AsyncMock(return_value=damage(data))
    ):
        await again.deviations.async_start()
    assert (await again.async_info())["deviations"]["found"] == []
    await _night(again)
    assert await _found(again) == {}


def _state(data: dict[str, Any]) -> dict[str, Any]:
    state: dict[str, Any] = next(iter(data["gateways"].values()))["seen"]
    return state


def _changed(data: dict[str, Any], key: str, value: Any) -> dict[str, Any]:
    next(iter(data["gateways"].values()))[key] = value
    return data


async def _set_up(manager: BackupManager, device: str, name: str | None) -> None:  # noqa: F811
    entry_id = manager.gateways()[0]["entry_id"]
    await manager.deviations.async_set_up(entry_id, device, name)


async def test_a_device_set_up_on_the_page_is_wanted(
    hass: HomeAssistant, gateway: FakeGateway, watched: BackupManager
) -> None:
    """With all the gateway has read in until the next look, but nothing later."""
    await _night(watched)
    device = _actuator("0511A003")
    await _set_up(watched, "0511a003", "Light 3")
    gateway.devices.append({**device, "operable": False})
    await _night(watched)
    assert await _found(watched) == {}
    # Still being read in then. Now it is complete.
    gateway.devices[-1] = device
    await _night(watched)
    assert await _found(watched) == {} and _told(hass) is None
    _set(device, "ledColor", "red")
    gateway.devices.append(_actuator("0511A004"))
    await _night(watched)
    assert await _found(watched) == {
        "Light 3": ["changed: LED colour"],
        "Light 4": ["new on the gateway"],
    }


async def test_a_reported_device_that_is_set_up_is_settled_at_once(
    hass: HomeAssistant, gateway: FakeGateway, watched: BackupManager
) -> None:
    """Somebody took it over elsewhere, the user goes on with it on the page."""
    device = _actuator("0511A003")
    gateway.devices.append(device)
    await _night(watched)
    assert _told(hass)
    device["friendlyId"] = "Lamp"
    await _set_up(watched, "0511A003", "Lamp")
    assert await _found(watched) == {} and _told(hass) is None
    await _night(watched)
    assert await _found(watched) == {}


async def test_naming_a_known_device_confirms_nothing_else(
    gateway: FakeGateway, watched: BackupManager
) -> None:
    """Its other changes stay open, and so does a name the page did not give."""
    await _night(watched)
    device = gateway.devices[0]
    _set(device, "ledColor", "red")
    device["friendlyId"] = "Lamp"
    await _night(watched)
    await _set_up(watched, device["deviceId"], None)
    assert await _found(watched) == {
        "Light 1": ["now called “Lamp”", "changed: LED colour"]
    }
    await _set_up(watched, device["deviceId"], "Lamp")
    for _ in range(2):
        assert await _found(watched) == {"Lamp": ["changed: LED colour"]}
        await _night(watched)
    device["friendlyId"] = "Other"
    await _night(watched)
    assert await _found(watched) == {
        "Lamp": ["now called “Other”", "changed: LED colour"]
    }


async def test_a_device_set_up_during_a_look_waits_for_the_next_one(
    gateway: FakeGateway, watched: BackupManager
) -> None:
    """What was read before the last step is neither reported nor confirmed."""
    entry_id = watched.gateways()[0]["entry_id"]
    device = _actuator("0511A003")
    gateway.devices.append(device)
    started = dt_util.utcnow()
    old = {"devices": copy.deepcopy(gateway.devices)}
    _set(device, "ledColor", "red")
    await _set_up(watched, "0511A003", "Light 3")
    await watched.deviations.async_look(entry_id, fingerprint(old, {}), started)
    assert await _found(watched) == {}
    await _night(watched)
    assert await _found(watched) == {}


async def test_a_device_that_was_set_up_and_is_gone_is_forgotten(
    gateway: FakeGateway, watched: BackupManager
) -> None:
    """If it comes back later, the page had no part in it."""
    await _set_up(watched, "0511A003", "Light 3")
    await _night(watched)
    gateway.devices.append(_actuator("0511A003"))
    await _night(watched)
    assert await _found(watched) == {"Light 3": ["new on the gateway"]}


async def test_the_id_of_a_gateway_is_not_kept_as_a_device(
    hass: HomeAssistant, watched: BackupManager
) -> None:
    """Neither is anything else while the warning is off."""
    known = (await watched.deviations._async_load())["gateways"]
    entry = hass.config_entries.async_entries("opus_greennet")[0]
    await _set_up(watched, entry.runtime_data.coordinator.eag_id, "Gateway")
    assert [notes["adopted"] for notes in known.values()] == [{}]
    await watched.deviations.async_set(False)
    await _set_up(watched, "0511A003", "Light 3")
    assert (await watched.deviations._async_load())["gateways"] == {}


async def test_a_file_from_before_the_guide_stays_usable(
    watched: BackupManager,
) -> None:
    """The confirmed state must not be lost with the update."""
    data = copy.deepcopy(await watched.deviations._async_load())
    for known in data["gateways"].values():
        del known["adopted"]
    repaired = watched.deviations._repaired(data)
    assert len(repaired["gateways"]) == 1


async def test_a_failing_note_does_not_stop_the_guide(
    watched: BackupManager, caplog: pytest.LogCaptureFixture
) -> None:
    """The step itself was done."""
    with patch.object(
        watched.deviations._store, "async_save", side_effect=HomeAssistantError
    ):
        await _set_up(watched, "0511A003", "Light 3")
    assert "can be reported as a change" in caplog.text


async def test_the_assistant_for_new_actuators_tells_the_warning(
    hass: HomeAssistant,
    gateway: FakeGateway,
    watched: BackupManager,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Neither a device it takes over nor a name it gives is reported."""
    monkeypatch.setattr(device_setup, "LOOK_AGAIN_SECONDS", 0)
    entry = hass.config_entries.async_entries("opus_greennet")[0]
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, CONF_ALLOW_SETTING_WRITES: True}
    )
    await hass.async_block_till_done()
    await _night(watched)
    helper = device_setup.DeviceSetup(hass, watched)
    device = _actuator("0511A003")
    gateway.devices.append({**device, "operable": False})
    # Left without a name for now, then named.
    await helper.async_take(entry.entry_id, "0511A003")
    await _night(watched)
    assert await _found(watched) == {}
    await helper.async_take(entry.entry_id, "0511A003", gateway_name="Lamp")
    known = str(gateway.devices[0]["deviceId"])
    await helper.async_take(entry.entry_id, known, gateway_name="Socket")
    assert {"Lamp", "Socket"} <= {d["friendlyId"] for d in gateway.devices}
    await _night(watched)
    assert await _found(watched) == {} and _told(hass) is None
    # Somebody else's device is still reported.
    gateway.devices.append(_actuator("0511A004"))
    await _night(watched)
    assert await _found(watched) == {"Light 4": ["new on the gateway"]}


async def test_the_log_tells_what_was_found_and_what_was_left_out(
    gateway: FakeGateway, watched: BackupManager, caplog: pytest.LogCaptureFixture
) -> None:
    """A value without a newer reading is no deviation, but nobody has to guess why."""
    caplog.set_level(logging.DEBUG, logger="custom_components.opus_greennet")
    await _night(watched)
    first = gateway.devices[0]
    _set(first, "timer", 9, read=False)
    await _night(watched)
    assert await _found(watched) == {}
    line = f"device {FIRST} not counted, no newer reading: settings timer"
    assert line in caplog.text
    assert "0 devices to confirm, notification not sent" in caplog.text
    first["configuration"]["lastUpdateTime"] = NEXT_NIGHT
    gateway.devices.pop()
    await _night(watched)
    assert f"device {FIRST} changed: settings timer" in caplog.text
    assert f"device {SECOND} missing: all of it" in caplog.text
    assert "2 devices to confirm, notification sent" in caplog.text
    told = [
        record.getMessage()
        for record in caplog.records
        if record.getMessage().startswith("Unexpected changes")
    ]
    assert not any(gateway.eurid in line for line in told)


async def test_an_empty_device_list_is_nothing_to_compare_with(
    watched: BackupManager,
) -> None:
    """Else every device would be reported as new the night after."""
    entry_id = watched.gateways()[0]["entry_id"]
    data = await watched.deviations._async_load()
    data["gateways"].clear()
    now = {"firmware": "1", "clock": True, "complete": True, "devices": {}}
    await watched.deviations.async_look(entry_id, now, dt_util.utcnow())
    await _night(watched)
    assert await _found(watched) == {}
