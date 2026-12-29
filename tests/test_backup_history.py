"""What changed between two backups."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest
from homeassistant.core import HomeAssistant

from custom_components.opus_greennet.config_backup import store
from custom_components.opus_greennet.config_backup.api import (
    PREFIX,
    async_register_api,
)
from custom_components.opus_greennet.config_backup.gateway_history import (
    DeviceChange,
    compare_states,
    created_at,
    device_states,
    doubt_text,
)
from custom_components.opus_greennet.config_backup.ha_engine import (
    HAError,
    backup_dashboards,
)
from custom_components.opus_greennet.config_backup.ha_history import (
    compare_ha_backups,
)
from custom_components.opus_greennet.config_backup.history import (
    Choice,
    async_history,
)
from custom_components.opus_greennet.config_backup.manager import (
    BackupManager,
    JobError,
)
from custom_components.opus_greennet.config_backup.texts import set_language
from tests.fake_gateway import FakeGateway, device_object
from tests.ha_helpers import setup_bridge
from tests.test_config_backup import MINIMAL, PASSWORD, _finish, admin

__all__ = ["admin"]

pytestmark = pytest.mark.usefixtures("german_backup_texts")

EURID = "A1B2C3D4"
OTHER = "0A0B0C0D"
DEVICE = "0511A001"
KEY = "DEADBEEFDEADBEEFDEADBEEFDEADBEEF"
MONDAY = "2026-12-21T01:00:00+00:00"
TUESDAY = "2026-12-22T01:00:00+00:00"
# What the gateway itself wrote as the time of its last read.
MONDAY_READ = "2026-12-21T00:10:00.000+0100"
TUESDAY_READ = "2026-12-21T04:08:00.000+0100"
LONG_AGO = "2026-11-01T04:08:00.000+0100"

LINK = {
    "deviceId": "FEF00001",
    "eep": "F6-02-01",
    "parameters": [{"key": "rocker", "value": "A0AI"}],
}
OWN_LINK = {"deviceId": EURID, "eep": "D2-05-02"}


def _settings(time: str | None = None, **values: Any) -> dict[str, Any]:
    block: dict[str, Any] = {
        "parameters": [
            {"key": key, "value": value}
            | ({"unit": "s"} if key == "verticalMovementTime" else {})
            for key, value in values.items()
        ]
    }
    return block | ({"lastUpdateTime": time} if time else {})


def _device(**fields: Any) -> dict[str, Any]:
    return device_object(
        DEVICE,
        "D2-05-02",
        **{
            "friendly_id": "Rollo Süd",
            "location": "Bad",
            "remanCode": KEY,
            "keys": {"aesKey": KEY},
            "configuration": _settings(MONDAY_READ, verticalMovementTime=25.5),
            "linkTables": {"inbound": [LINK], "outbound": [OWN_LINK]},
            "repeaterState": "off",
            **fields,
        },
    )


def _backup(
    created: str,
    *devices: dict[str, Any],
    reads: dict[str, Any] | None = None,
    **fields: Any,
) -> dict[str, Any]:
    """Return a gateway backup; ``reads`` is what DEVICE answered by radio."""
    return {
        "format": "opus-gateway-backup",
        "version": 1,
        "created": created,
        "radio": reads is not None,
        "eurid": EURID,
        "devices": list(devices),
        "radio_reads": {} if reads is None else {DEVICE: reads},
        "calendars": {},
        "errors": [],
        "interrupted": None,
        **fields,
    }


def _compare(old: dict[str, Any], new: dict[str, Any]) -> list[DeviceChange]:
    return compare_states(device_states(old), device_states(new), created_at(old))


def _lines(found: list[DeviceChange]) -> list[tuple[Any, ...]]:
    return [(c.name, c.status, c.old, c.new, c.doubt) for d in found for c in d.changes]


def _all_read(device: dict[str, Any]) -> dict[str, Any]:
    """Return radio answers with what the device holds."""
    return {
        part: {part: deepcopy(device[part])}
        for part in ("configuration", "linkTables", "repeaterState")
    }


# -- gateway: what is different -------------------------------------------------


def test_equal_backups_show_nothing() -> None:
    """Another time of reading or a measured value is no change."""
    old = _device(
        configuration=_settings(
            MONDAY_READ, verticalMovementTime=25.5, lastVerticalMovementTime=1
        )
    )
    new = _device(
        configuration=_settings(
            TUESDAY_READ, verticalMovementTime=25.5000001, lastVerticalMovementTime=9
        ),
        lastSeen="2026-12-22T00:00:00.000+0100",
        states=[{"key": "position", "value": 5}],
        remanCode="0" * 32,
    )
    assert _compare(_backup(MONDAY, old), _backup(TUESDAY, new)) == []


def test_every_kind_of_change_has_old_and_new_value() -> None:
    """Name, room, profile, settings, links and repeater in plain words."""
    old = _device(
        configuration=_settings(
            verticalMovementTime=25.5, ledColor="green", timer=5, central=False
        )
    )
    new = _device(
        friendly_id="Rollo Süd 2",
        location=None,
        eeps=[{"eep": "D2-05-00"}],
        configuration=_settings(
            verticalMovementTime=30, ledColor="red", rampingTime=2, central=True
        ),
        linkTables={
            "inbound": [
                {**LINK, "parameters": [*LINK["parameters"], {"key": "x", "value": 1}]},
                {**LINK, "deviceId": "FEF00002"},
            ],
            "outbound": [],
        },
        repeaterState="level_1",
    )
    old_backup = _backup(MONDAY, old, reads=_all_read(old))
    found = _compare(old_backup, _backup(TUESDAY, new, reads=_all_read(new)))
    taster = "F6-02-01, Wippe A0AI"
    assert _lines(found) == [
        ("Name", "changed", "Rollo Süd", "Rollo Süd 2", None),
        ("Raum", "removed", "Bad", None, None),
        ("Profil", "changed", "D2-05-02", "D2-05-00", None),
        ("Laufzeit", "changed", "25.5 s", "30 s", None),
        ("LED-Farbe", "changed", "Grün", "Rot", None),
        ("Timer", "removed", "5", None, None),
        ("central", "changed", "nein", "ja", None),
        ("Dimmrampe", "new", None, "2", None),
        (
            "Taster/Sensor",
            "changed",
            f"FEF00001 ({taster})",
            f"FEF00001 ({taster}, x = 1)",
            None,
        ),
        ("Taster/Sensor", "new", None, f"FEF00002 ({taster})", None),
        ("Empfänger", "removed", "dieses Gateway (D2-05-02)", None, None),
        ("Repeater", "changed", "aus", "Stufe 1", None),
    ]


def test_new_and_removed_devices() -> None:
    """The device list is always current, so both are certain."""
    other = device_object("0511A002", "D2-01-0E")
    found = _compare(_backup(MONDAY, _device()), _backup(TUESDAY, other))
    assert [(d.state.device_id, d.status, d.changes) for d in found] == [
        ("0511A002", "new", []),
        (DEVICE, "removed", []),
    ]


def test_links_are_paired_by_device_rocker_and_channel() -> None:
    """The order says nothing, and one of two equal links can go."""
    second = {**LINK, "parameters": [{"key": "rocker", "value": "B0BI"}]}

    def with_links(*links: dict[str, Any]) -> dict[str, Any]:
        return _device(linkTables={"inbound": list(links), "outbound": []})

    old = _backup(MONDAY, with_links(LINK, second, LINK))
    assert _compare(old, _backup(TUESDAY, with_links(second, LINK, LINK))) == []
    (line,) = _lines(_compare(old, _backup(TUESDAY, with_links(second, LINK))))
    assert line[:2] == ("Taster/Sensor", "removed")


def test_the_link_to_the_own_gateway_is_the_same_on_another_one() -> None:
    """A replaced gateway is no change of every single device."""
    tables = {"inbound": [], "outbound": [{**OWN_LINK, "deviceId": OTHER}]}
    old = _backup(MONDAY, _device(linkTables={**tables, "outbound": [OWN_LINK]}))
    assert _compare(old, _backup(TUESDAY, _device(linkTables=tables), eurid=OTHER)) == (
        []
    )


def test_heating_calendars() -> None:
    """A calendar is compared as a whole; the time of reading does not count."""
    calendar = {"calendars": {"entries": [{"start": "06:30"}], "lastUpdateTime": "a"}}
    same = {"calendars": {"lastUpdateTime": "b", "entries": [{"start": "06:30"}]}}
    other = {"calendars": {"entries": [{"start": "07:30"}]}}
    device = _device()

    def with_calendar(created: str, document: Any) -> dict[str, Any]:
        calendars = {DEVICE: document} if document else {}
        return _backup(created, device, reads=_all_read(device), calendars=calendars)

    old = with_calendar(MONDAY, calendar)
    assert _compare(old, with_calendar(TUESDAY, same)) == []
    assert _lines(_compare(old, with_calendar(TUESDAY, other))) == [
        ("Heizkalender", "changed", None, None, None)
    ]
    (found,) = _compare(old, with_calendar(TUESDAY, None))
    assert not found.changes and found.unknown == {"calendar": (True, False)}


# -- gateway: what is only an old or missing value --------------------------------


@pytest.mark.parametrize(
    ("old_read", "old_time", "new_read", "new_time", "doubt"),
    [
        # Asked both times, or the gateway got it after the older backup.
        (True, None, True, None, None),
        (True, None, False, "2026-12-21T04:08:00.000+0100", None),
        (False, MONDAY_READ, True, None, None),
        (False, MONDAY_READ, False, TUESDAY_READ, None),
        (False, None, False, None, None),
        # The older backup already held an old value.
        (False, LONG_AGO, True, None, "older"),
        (False, None, True, None, "older"),
        (False, LONG_AGO, False, TUESDAY_READ, "older"),
        # The newer one holds a value from before the older backup.
        (True, None, False, LONG_AGO, "newer"),
        (True, None, False, None, "newer"),
        (False, MONDAY_READ, False, LONG_AGO, "newer"),
        # A device out of reach was answered for with what was known last.
        (True, None, True, LONG_AGO, "newer"),
    ],
)
def test_a_change_is_only_certain_if_the_new_value_is_the_later_one(
    old_read: bool,
    old_time: str | None,
    new_read: bool,
    new_time: str | None,
    doubt: str | None,
) -> None:
    """A silent device must not look as if its settings had been changed."""

    def backup(
        created: str, value: int, read: bool, time: str | None
    ) -> dict[str, Any]:
        block = _settings(time, verticalMovementTime=value)
        device = _device(configuration=block)
        if not read:
            return _backup(created, device)
        stored = _device(configuration=_settings(LONG_AGO, verticalMovementTime=1))
        return _backup(created, stored, reads=_all_read(device))

    old = backup(MONDAY, 10, old_read, old_time)
    found = _compare(old, backup(TUESDAY, 20, new_read, new_time))
    (change,) = [c for d in found for c in d.changes]
    assert (change.old, change.new, change.doubt) == ("10 s", "20 s", doubt)
    if doubt:
        text = doubt_text(change)
        assert ("ältere" if doubt == "older" else "neuere") in text.split(".")[0]
        assert (LONG_AGO[:10] in text) == (LONG_AGO in (old_time, new_time))


def test_links_have_no_time_of_their_own() -> None:
    """Stored after a read they are in doubt; stored twice the later one counts."""
    old, new = _device(), _device(linkTables={"inbound": [], "outbound": [OWN_LINK]})
    read = _backup(MONDAY, old, reads=_all_read(old))
    silent = _backup(TUESDAY, new, reads={})
    (line,) = _lines(_compare(read, silent))
    assert line[1] == "removed" and line[4] == "newer"
    (line,) = _lines(_compare(_backup(MONDAY, old), silent))
    assert line[4] is None
    # The gateway had not reached the device for weeks when the older one was made.
    old["configuration"]["lastUpdateTime"] = LONG_AGO
    (line,) = _lines(_compare(_backup(MONDAY, old), silent))
    assert line[4] == "older"


def test_stored_links_beside_settings_that_were_read() -> None:
    """The device answered for its settings only, so its links can be outdated."""
    old, new = _device(), _device(linkTables={"inbound": [], "outbound": [OWN_LINK]})
    answer = _settings(MONDAY, verticalMovementTime=25.5)
    reads = {"configuration": {"configuration": answer}}
    before = _backup(MONDAY, old, reads=reads)
    (line,) = _lines(_compare(before, _backup(TUESDAY, new)))
    assert line[4] == "older"


def test_a_part_that_one_backup_lacks_is_not_removed() -> None:
    """Not read is something else than gone."""
    full, bare = _device(), _device()
    for part in ("configuration", "repeaterState", "linkTables"):
        del bare[part]
    known = {"settings", "inbound", "outbound", "repeater"}
    for old, new, expected in (
        (full, bare, (True, False)),
        (bare, full, (False, True)),
    ):
        (found,) = _compare(_backup(MONDAY, old), _backup(TUESDAY, new))
        assert not found.changes
        assert found.unknown == dict.fromkeys(known, expected)
    # An actuator without any value in both is not called equal either.
    unread = _device(configuration={"parameters": []}, repeaterState=None)
    (found,) = _compare(_backup(MONDAY, unread), _backup(TUESDAY, unread))
    assert found.unknown == {"settings": (False, False)}


def test_a_setting_without_a_usable_value_is_not_removed() -> None:
    """The device still lists it."""
    new = _device(configuration=_settings(TUESDAY_READ, timer=None, ledColor="red"))
    old = _device(configuration=_settings(MONDAY_READ, timer=5, ledColor="red"))
    assert _compare(_backup(MONDAY, old), _backup(TUESDAY, new)) == []

    def channels(value: Any) -> dict[str, Any]:
        rows = [("timer", 5), ("channel", 1), ("timer", value)]
        block = {"parameters": [{"key": k, "value": v} for k, v in rows]}
        return _device(configuration=block)

    old, new = channels(5), channels(None)
    assert _compare(_backup(MONDAY, old), _backup(TUESDAY, new)) == []


def test_a_side_the_device_leaves_out_comes_from_the_gateway() -> None:
    """Else the links of that side would look as if they were removed."""
    device = _device()
    old = _backup(MONDAY, device, reads=_all_read(device))
    reads = {**_all_read(device), "linkTables": {"linkTables": {"inbound": [LINK]}}}
    assert _compare(old, _backup(TUESDAY, device, reads=reads)) == []
    # The gateway knows of none either: it is empty.
    stored = _device(linkTables={"inbound": [LINK]})
    (line,) = _lines(_compare(old, _backup(TUESDAY, stored, reads=reads)))
    assert line[0] == "Empfänger" and line[1] == "removed"


@pytest.mark.parametrize("created", [None, 5, "gestern", "2026-12-21T01:00:00"])
def test_a_backup_without_a_date_can_be_compared(created: Any) -> None:
    """Without a time nothing stored counts as later than a read."""
    old, new = _device(), _device(configuration=_settings(verticalMovementTime=30))
    before = _backup(MONDAY, old, reads=_all_read(old)) | {"created": created}
    (line,) = _lines(_compare(before, _backup(TUESDAY, new)))
    assert line[4] == "newer"


# -- gateway: files and page ------------------------------------------------------


def _store(manager: BackupManager, backup: dict[str, Any], password: str) -> Choice:
    data = store.encrypt(json.dumps(backup).encode(), password)
    return Choice(manager.store.write("gateway", data), password)


async def test_two_encrypted_backups(hass: HomeAssistant) -> None:
    """Older first in any order, with a password each and no secret in the answer."""
    manager = BackupManager(hass)
    old = _device(friendly_id=f"Rollo {EURID}", configuration=_settings(LONG_AGO, a=1))
    new = _device(
        location="Küche",
        configuration=_settings(TUESDAY_READ, a=2),
        linkTables={"inbound": [LINK, {**LINK, "deviceId": OTHER}], "outbound": []},
    )
    del new["repeaterState"]
    info = {"systemInfo": {"serialNumber": "SN-4711", "version": "v1.21.30"}}
    first = _store(
        manager, _backup(MONDAY, old, system_info=info, interrupted="x"), PASSWORD
    )
    broken = [{"path": "/devices", "error": "x"}]
    device = device_object("0511A002", "D2-01-0E", friendly_id="Neu SN-4711")
    second = _store(
        manager,
        _backup(TUESDAY, new, device, eurid=OTHER, errors=broken),
        PASSWORD + "2",
    )
    result = await async_history(manager, (first, second))
    assert result == await async_history(manager, (second, first))
    assert (result["older"], result["newer"]) == (first.backup_id, second.backup_id)
    assert result["firmware"] == ["1.21.30", None] and result["compared"] == 1
    added, changed = result["items"]
    assert (added["status"], added["name"]) == ("new", "Neu <gateway-id>")
    assert (changed["name"], changed["room"]) == ("Rollo Süd", "Küche")
    assert [(c["name"], c["old"]) for c in changed["changes"]] == [
        ("Name", "Rollo <gateway-id>"),
        ("Raum", "Bad"),
    ]
    (doubtful,) = result["doubtful"]
    assert [(c["name"], c["status"]) for c in doubtful["changes"]] == [
        ("a", "changed"),
        ("Taster/Sensor", "new"),
        ("Empfänger", "removed"),
    ]
    assert all("ältere" in c["reason"] for c in doubtful["changes"])
    (unknown,) = result["unknown"]
    assert unknown["texts"] == ["Repeater: nicht in der neueren Sicherung"]
    assert len(result["notes"]) == 4
    text = json.dumps(result)
    for secret in (EURID, OTHER, KEY, "SN-4711", PASSWORD):
        assert secret.casefold() not in text.casefold()


@pytest.mark.parametrize("serial", ["0", "1", " "])
async def test_a_placeholder_for_the_serial_number_is_not_hidden(
    hass: HomeAssistant, serial: str
) -> None:
    """Else it would be replaced in every date, ID and number of the answer."""
    manager = BackupManager(hass)
    info = {"systemInfo": {"serialNumber": serial}}
    old = _backup(MONDAY, _device(friendly_id="Rollo 10"), system_info=info)
    new = _backup(TUESDAY, _device(friendly_id="Rollo 1 0"), system_info=info)
    choices = _store(manager, old, PASSWORD), _store(manager, new, PASSWORD)
    result = await async_history(manager, choices)
    assert (result["older"], result["newer"]) == tuple(c.backup_id for c in choices)
    (item,) = result["items"]
    assert (item["id"], item["name"]) == (DEVICE, "Rollo 1 0")


@pytest.mark.parametrize(
    ("value", "shown"),
    [
        ("https://user:pass@camera.example/live", False),
        (f"/api/camera_proxy/camera.door?{'x' * 200}&access_token=abc", False),
        ("http://camera.example/snap?usr=admin&pwd=geheim", False),
        ("http://camera.example/snap?pass=geheim", False),
        ("http://camera.example/snap?user=admin&pw=geheim", False),
        ("http://camera.example/#/login?pin=1234", False),
        ("https://camera.example/live?size=5", True),
        ("Mail an a@example.org", True),
    ],
)
def test_an_address_with_a_secret_is_not_shown(value: str, shown: bool) -> None:
    """Whatever the field is called."""

    def backup(picture: str) -> dict[str, Any]:
        helper = {
            "domain": "template",
            "entry_id": "t",
            "title": "Door",
            "entity_ids": [],
            "options": {"values": {"picture": picture}},
        }
        lists = ("gateways", "areas", "devices", "entities", "unread")
        return {**{key: [] for key in lists}, "entry_helpers": [helper]}

    items, _ = compare_ha_backups(backup(value), backup("other"))
    ((item,),) = items.values()
    (change,) = item["changes"]
    assert (change["old"], change["new"]) == (
        (value, "other") if shown else (None,) * 2
    )


async def test_a_file_that_cannot_be_opened_is_named(hass: HomeAssistant) -> None:
    """With two passwords it has to be clear which one is wrong."""
    manager = BackupManager(hass)
    good = _store(manager, _backup(MONDAY, _device()), PASSWORD)
    other = _store(manager, _backup(TUESDAY, _device()), PASSWORD)
    stamp = other.backup_id.split("-")[1]
    day = f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:]}"
    with pytest.raises(JobError, match=rf"^Sicherung vom {day} .*Falsches Passwort"):
        await async_history(manager, (good, Choice(other.backup_id, "x" * 12)))
    with pytest.raises(JobError, match="beider"):
        await async_history(manager, (good, Choice(other.backup_id)))
    with pytest.raises(JobError, match="verschiedene"):
        await async_history(manager, (good, good))
    with pytest.raises(JobError, match="derselben Art"):
        await async_history(manager, (good, Choice("ha-20261222-080000-abcd")))
    with pytest.raises(JobError, match="Unbekannte Sicherung"):
        await async_history(manager, (good, Choice("gateway-../x", PASSWORD)))
    odd = _store(
        manager, _backup(TUESDAY, _device(), errors=[], radio_reads=[]), "y" * 12
    )
    assert (await async_history(manager, (good, odd)))["items"] == []


async def test_backups_of_the_simulated_gateway(
    hass: HomeAssistant, gateway: FakeGateway, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A real change is certain, a silent device is not, and nothing is asked."""
    monkeypatch.setattr(
        "custom_components.opus_greennet.config_backup.gateway_engine.AGAIN_REST", 0
    )
    device = _device(configuration=_settings(verticalMovementTime=25.5))
    device["linkTables"]["outbound"] = [{**OWN_LINK, "deviceId": gateway.eurid}]
    gateway.devices = [device]
    entry = await setup_bridge(hass, gateway)
    manager = BackupManager(hass)

    async def save() -> Choice:
        manager.async_gateway_create(entry.entry_id, PASSWORD, radio=True)
        job = await _finish(manager)
        assert job["state"] == "done", job
        return Choice(job["result"]["backup_id"], PASSWORD)

    first = await save()
    device["friendlyId"] = "Rollo Nord"
    device["configuration"]["parameters"][0]["value"] = 30
    second = await save()
    # Out of reach, and the gateway still has the value of before.
    device["configuration"]["parameters"][0]["value"] = 25.5
    gateway.status[f"/devices/{DEVICE}/configuration"] = 504
    third = await save()

    gateway.requests.clear()
    result = await async_history(manager, (first, second))
    (item,) = result["items"]
    assert item["name"] == "Rollo Nord" and item["room"] == "Bad"
    assert [(c["name"], c["old"], c["new"]) for c in item["changes"]] == [
        ("Name", "Rollo Süd", "Rollo Nord"),
        ("Laufzeit", "25.5 s", "30 s"),
    ]
    assert not result["doubtful"] and not result["unknown"] and not result["notes"]
    result = await async_history(manager, (second, third))
    assert not result["items"]
    assert result["doubtful"][0]["changes"][0]["new"] == "25.5 s"
    assert gateway.eurid not in json.dumps(result)
    assert not [path for _, path, _ in gateway.requests if DEVICE in path]


# -- Home Assistant ---------------------------------------------------------------


def _entity(entity_id: str, platform: str, **fields: Any) -> dict[str, Any]:
    return {"entity_id": entity_id, "platform": platform, "unique_id": entity_id} | (
        fields
    )


def _ha_backup(**fields: Any) -> dict[str, Any]:
    config = {"alias": "Rollos", "actions": [1], "api_key": "geheim-1"}
    return deepcopy(
        {
            **MINIMAL,
            "created_at": MONDAY,
            "unread": [],
            "everything": True,
            "areas": [
                {"area_id": "bad", "name": "Bad"},
                {"area_id": "flur", "name": "Flur"},
            ],
            "entities": [
                _entity("cover.rollo", "opus_greennet", key="a", area_id="bad"),
                _entity("automation.rollos", "automation"),
                _entity("input_text.pin", "input_text"),
            ],
            "entry_helpers": [
                {
                    "domain": "group",
                    "entry_id": "g1",
                    "title": "Alle",
                    "entity_ids": ["cover.alle"],
                    "options": {"values": {"entities": ["cover.a"], "hide": False}},
                }
            ],
            "storage_helpers": [
                {
                    "entity_id": "input_text.pin",
                    "domain": "input_text",
                    "item": {"id": "pin", "mode": "password", "initial": "1234"},
                }
            ],
            "configs": [
                {
                    "entity_id": "automation.rollos",
                    "kind": "automation",
                    "key": "1",
                    "config": config,
                    "enabled": True,
                }
            ],
            "blueprints": [{"domain": "automation", "path": "a.yaml", "content": "a"}],
            "dashboards": [{"url_path": "haus", "title": "Haus", "config": {"a": 1}}],
            **fields,
        }
    )


def test_home_assistant_changes_in_plain_words() -> None:
    """Old and new value where they fit in a line, and no secret among them."""
    old, new = _ha_backup(), _ha_backup()
    assert compare_ha_backups(old, new) == ({}, [])
    new["entities"][0] |= {"area_id": "flur", "hidden_by": "user", "labels": ["x"]}
    config = new["configs"][0]
    config["enabled"] = False
    config["config"] |= {"alias": "R" * 200, "actions": [2], "api_key": "geheim-2"}
    new["entry_helpers"][0]["title"] = "Alle Rollos"
    new["entry_helpers"][0]["options"]["values"]["entities"].append("cover.b")
    new["storage_helpers"][0]["item"]["initial"] = "9876"
    new["dashboards"][0]["config"]["a"] = 2
    new["areas"].append({"area_id": "neu", "name": "Neu"})
    items, _ = compare_ha_backups(old, new)

    def change(name: str, one: Any, other: Any) -> dict[str, Any]:
        return {"name": name, "status": "changed", "old": one, "new": other}

    assert items == {
        "Bereiche": [{"status": "new", "name": "Neu", "changes": []}],
        "Entitäten": [
            {
                "status": "changed",
                "name": "cover.rollo",
                "changes": [
                    change("Bereich", "Bad", "Flur"),
                    change("Labels", None, "x"),
                    change("Ausgeblendet", "nein", "ja"),
                ],
            }
        ],
        "Helfer": [
            {
                "status": "changed",
                "name": "Alle Rollos (group)",
                "changes": [
                    change("Name", "Alle", "Alle Rollos"),
                    change("Entitäten", "cover.a", "cover.a, cover.b"),
                ],
            }
        ],
        "Helfer (input_*)": [
            {
                "status": "changed",
                "name": "input_text.pin",
                "changes": [change("initial", None, None)],
            }
        ],
        "Automationen, Skripte, Szenen": [
            {
                "status": "changed",
                "name": "automation.rollos",
                "changes": [
                    change("Name", "Rollos", "R" * 120 + "…"),
                    change("Aktionen", "1", "2"),
                    change("api_key", None, None),
                    change("Automation", "an", "aus"),
                ],
            }
        ],
        "Dashboards": [{"status": "changed", "name": "Haus", "changes": []}],
    }


def test_parts_that_were_left_out_are_not_removed() -> None:
    """Neither is what only a backup of everything holds."""
    full = _ha_backup()
    bare = _ha_backup(skipped=["configs", "dashboards", "helpers"])
    for key in ("entry_helpers", "storage_helpers", "configs", "blueprints"):
        bare[key] = []
    bare["dashboards"] = []
    bare["entities"] = bare["entities"][:1]
    for pair in ((full, bare), (bare, full)):
        items, (note,) = compare_ha_backups(*pair)
        assert items == {} and "Automationen, Skripte, Szenen, Dashboards" in note
    narrow = {**bare, "everything": False, "skipped": []}
    for pair in ((full, narrow), (narrow, full)):
        items, (note,) = compare_ha_backups(*pair)
        assert items == {} and "OPUS-Geräte" in note
    # What the backup of everything lacks as well is really gone.
    items, _ = compare_ha_backups(
        {**full, "everything": False}, {**bare, "skipped": []}
    )
    assert {item["status"] for group in items.values() for item in group} == {"removed"}


def test_a_restored_helper_and_the_overview_are_the_same_ones() -> None:
    """New IDs and the two names of the overview say nothing in a wide backup."""
    narrow, wide = _ha_backup(everything=False), _ha_backup()
    narrow["dashboards"][0]["url_path"] = None
    wide["dashboards"][0]["url_path"] = "lovelace"
    wide["dashboards"][0]["title"] = None
    wide["entry_helpers"][0]["entry_id"] = "g2"
    wide["storage_helpers"][0]["item"]["id"] = "pin_2"
    wide["entities"][2]["unique_id"] = "pin_2"
    assert compare_ha_backups(narrow, wide)[0] == {}


def test_what_could_not_be_read_is_not_removed() -> None:
    """The warnings of the backup are named instead."""
    full = _ha_backup()
    for unread in ("dashboard", "dashboard|haus"):
        silent = _ha_backup(dashboards=[], unread=[unread], warnings=["Haus fehlt"])
        assert compare_ha_backups(full, silent) == (
            {},
            ["Neuere Sicherung: Haus fehlt"],
        )
        assert compare_ha_backups(silent, full) == (
            {},
            ["Ältere Sicherung: Haus fehlt"],
        )
    # The options of a helper: nothing is said about what only one backup has.
    for options in ({"error": "HTTP 500"}, {"stored": {"name": "a", "x": 1}}):
        other = _ha_backup()
        other["entry_helpers"][0]["options"] = options
        assert compare_ha_backups(full, other)[0] == {}
    partly = _ha_backup()
    partly["entry_helpers"][0]["options"] = {
        "values": {"entities": ["cover.a"], "hide": True},
        "stored": {"name": "a", "x": 1},
    }
    items, _ = compare_ha_backups(full, partly)
    assert [c["name"] for c in items["Helfer"][0]["changes"]] == ["hide"]


def test_an_unknown_linked_device_may_be_another_gateway() -> None:
    """Only the end of its ID is shown, on either side."""
    foreign = {"deviceId": OTHER, "eep": "D2-05-02"}
    button = {**foreign, "eep": "F6-02-01"}
    for side, link in (
        ("inbound", foreign),
        ("outbound", foreign),
        ("outbound", button),
    ):
        tables = {"inbound": [LINK], "outbound": [OWN_LINK]}
        tables[side] = [*tables[side], link]
        new = _backup(TUESDAY, _device(linkTables=tables))
        (line,) = _lines(_compare(_backup(MONDAY, _device()), new))
        assert OTHER not in line[3]
        assert line[3].startswith("unbekanntes Gerät (…0C0D)")


def test_an_old_gateway_linked_like_a_button_is_cut_as_well() -> None:
    """A device reports to it and nobody knows it, so it may be a gateway."""
    foreign = {"deviceId": OTHER, "eep": "D2-05-02"}
    button = {**foreign, "eep": "F6-02-01"}
    tables = {"inbound": [LINK, button], "outbound": [OWN_LINK, foreign]}
    new = _backup(TUESDAY, _device(linkTables=tables))
    lines = _lines(_compare(_backup(MONDAY, _device()), new))
    assert len(lines) == 2
    assert all(OTHER not in line[3] for line in lines)
    # Without such a report it is a button like any other.
    tables = {"inbound": [LINK, button], "outbound": [OWN_LINK]}
    new = _backup(TUESDAY, _device(linkTables=tables))
    (line,) = _lines(_compare(_backup(MONDAY, _device()), new))
    assert OTHER in line[3]


def _config(kind: str, key: str, *uses: str, **values: Any) -> dict[str, Any]:
    entity_id = f"{kind}.{key}_entity"
    config = {"uses": list(uses), **values}
    return {"entity_id": entity_id, "kind": kind, "key": key, "config": config}


def _opus_backup(
    *configs: dict[str, Any], shown: str = "cover.alle", **fields: Any
) -> dict[str, Any]:
    """Return a backup of what uses OPUS devices, with a dashboard."""
    backup = _ha_backup(
        **{
            "everything": False,
            "configs": list(configs),
            "blueprints": [],
            "entry_helpers": [],
            "storage_helpers": [],
            "dashboards": [
                {"url_path": "haus", "title": "Haus", "config": {"a": ["", shown]}}
            ],
            "present_helpers": ["g1", "input_text|pin"],
            **fields,
        }
    )
    entities = {c["entity_id"]: c["key"] for c in configs}
    entities |= {h["entity_id"]: "pin" for h in backup["storage_helpers"]}
    entities |= {e: e for h in backup["entry_helpers"] for e in h["entity_ids"]}
    backup["entities"][1:] = [
        _entity(name, name.partition(".")[0], id=f"{number:032x}", unique_id=unique)
        for number, (name, unique) in enumerate(entities.items())
    ]
    return backup


def _names(old: dict[str, Any], new: dict[str, Any]) -> set[tuple[str, str]]:
    """Compare both ways: what is removed in one direction is new in the other."""

    def found(*backups: dict[str, Any]) -> set[tuple[str, str]]:
        items, _ = compare_ha_backups(*backups)
        return {(i["name"], i["status"]) for group in items.values() for i in group}

    result = found(old, new)
    turned = {"new": "removed", "removed": "new", "changed": "changed"}
    assert found(new, old) == {(name, turned[status]) for name, status in result}
    return result


def test_what_is_only_found_through_something_unread_is_not_removed() -> None:
    """Helpers, scripts and a blueprint behind an automation or on a dashboard."""
    helpers = {key: _ha_backup()[key] for key in ("entry_helpers", "storage_helpers")}
    automation = _config(
        "automation",
        "1",
        "cover.rollo",
        "script.eins",
        "input_text.pin",
        use_blueprint={"path": "a.yaml"},
    )
    scripts = [
        _config("script", "eins", "script.zwei_entity"),
        _config("script", "zwei", "script.eins"),
        # Found in another way, for example by its area.
        _config("script", "allein"),
    ]
    blueprint = {"domain": "automation", "path": "a.yaml", "content": "a"}
    old = _opus_backup(automation, *scripts, blueprints=[blueprint], **helpers)
    unread = ["dashboard", "automation|1"]
    new = _opus_backup(dashboards=[], unread=unread)
    alone = {("script.allein_entity", "removed")}
    assert _names(old, new) == alone
    note = compare_ha_backups(old, new)[1][-1]
    assert note.startswith("Nur in einer der Sicherungen enthalten")
    assert note.endswith(
        ": Alle, automation/a.yaml, input_text.pin, script.eins_entity, "
        "script.zwei_entity"
    )
    # Deleted helpers are not there any more, whatever could not be read.
    new["present_helpers"] = []
    assert _names(old, new) == alone | {
        ("Alle (group)", "removed"),
        ("cover.alle", "removed"),
        ("input_text.pin", "removed"),
    }


def test_what_would_have_been_found_anyway_is_removed() -> None:
    """A script that uses a device itself does not need the automation."""
    old = _opus_backup(
        _config("automation", "1", "cover.rollo", "script.zu"),
        _config("script", "zu", "cover.rollo"),
        dashboards=[],
    )
    new = _opus_backup(dashboards=[], unread=["automation|1"])
    assert _names(old, new) == {("script.zu_entity", "removed")}


def test_what_uses_an_unread_script_is_not_removed() -> None:
    """The automation and the dashboard only use a device through the script."""
    old = _opus_backup(
        _config("script", "zu", "cover.rollo"),
        _config("automation", "1", "script.zu"),
        shown="automation.1_entity",
    )
    new = _opus_backup(dashboards=[], unread=["script|zu"])
    assert _names(old, new) == set()


def test_a_gap_that_has_nothing_to_do_with_it_hides_nothing() -> None:
    """An automation from a YAML file is missing in every backup."""
    helpers = _ha_backup()["storage_helpers"]
    unread = ["automation|yaml", "blueprint|template", "timer"]
    before = _config("automation", "1", "cover.rollo")
    after = _config("automation", "1", "cover.rollo", "input_text.pin")
    old = _opus_backup(before, unread=unread)
    new = _opus_backup(after, unread=unread, storage_helpers=helpers)
    assert _names(old, new) == {
        ("automation.1_entity", "changed"),
        ("input_text.pin", "new"),
    }


def test_what_only_shares_a_helper_with_something_unread_is_removed() -> None:
    """The deleted automation was found by its area, not through the other one."""
    helpers = _ha_backup()["storage_helpers"]
    kept = _config("automation", "a", "cover.rollo", "input_text.pin")
    unread = _config("automation", "g", "cover.rollo", "input_text.pin")
    deleted = _config("automation", "k", "input_text.pin", target={"area_id": "bad"})
    old = _opus_backup(kept, unread, deleted, dashboards=[], storage_helpers=helpers)
    new = _opus_backup(
        kept, dashboards=[], storage_helpers=helpers, unread=["automation|g"]
    )
    assert _names(old, new) == {("automation.k_entity", "removed")}
    assert not any("Nur in einer" in note for note in compare_ha_backups(old, new)[1])


def test_a_helper_that_is_still_there_is_never_called_removed() -> None:
    """Also if something that could be read has stopped using it."""
    helpers = _ha_backup()["storage_helpers"]
    old = _opus_backup(
        _config("automation", "a", "cover.rollo", "input_text.pin"),
        _config("automation", "g", "cover.rollo", "input_text.pin"),
        dashboards=[],
        storage_helpers=helpers,
    )
    new = _opus_backup(
        _config("automation", "a", "cover.rollo"),
        dashboards=[],
        unread=["automation|g"],
    )
    assert _names(old, new) == {("automation.a_entity", "changed")}


@pytest.mark.parametrize(
    ("part", "unread"), [("configs", "automation|1"), ("dashboards", "dashboard|haus")]
)
def test_a_gap_in_a_part_that_was_left_out(part: str, unread: str) -> None:
    """Whichever of the backups was made without it."""
    helpers = _ha_backup()["storage_helpers"]
    automation = _config("automation", "1", "cover.rollo", "input_text.pin")
    old = _opus_backup(automation, storage_helpers=helpers, shown="input_text.pin")
    without: dict[str, Any] = {"skipped": [part], part: []}
    new = _opus_backup(automation, shown="input_text.pin", unread=[unread])
    assert _names(old, new | without) - {("automation.1_entity", "removed")} == set()
    assert _names(old | without, new) - {("automation.1_entity", "new")} == set()


def test_a_blueprint_in_use_by_something_unread_is_not_removed() -> None:
    """The other automation with it was deleted."""
    use = {"use_blueprint": {"path": "a.yaml"}}
    blueprint = {"domain": "automation", "path": "a.yaml", "content": "a"}
    old = _opus_backup(
        _config("automation", "a", "cover.rollo", **use),
        _config("automation", "g", "cover.rollo", **use),
        dashboards=[],
        blueprints=[blueprint],
    )
    new = _opus_backup(dashboards=[], unread=["automation|g"])
    assert _names(old, new) == {("automation.a_entity", "removed")}


def test_a_helper_without_an_entity_is_no_damage() -> None:
    """It is hidden like the others."""
    helper = _ha_backup()["entry_helpers"][0] | {"entity_ids": []}
    script = _config("script", "zu", "cover.rollo")
    helper["options"]["values"]["entities"] = ["script.zu"]
    old = _opus_backup(script, entry_helpers=[helper], dashboards=[])
    new = _opus_backup(dashboards=[], unread=["script|zu"])
    assert _names(old, new) == set()


def test_a_list_of_blueprints_that_was_not_read() -> None:
    """Those of the other kind still count."""
    full = _ha_backup()
    full["blueprints"].append({"domain": "script", "path": "b.yaml", "content": "b"})
    silent = _ha_backup(blueprints=[], unread=["blueprint|automation"])
    items, _ = compare_ha_backups(full, silent)
    assert [i["name"] for i in items["Blueprints"]] == ["script/b.yaml"]


def test_the_address_of_a_gateway_that_was_not_read() -> None:
    """It has not changed, but the page says that something is missing."""
    gateway = {
        "title": "Haus",
        "prefix": EURID,
        "entry_id": "1",
        "host": "gateway.example",
        "port": 8080,
        "options": {"values": {"a": 1}},
    }
    silent = {k: v for k, v in gateway.items() if k not in ("host", "port")}
    silent["options"] = {"error": "HTTP 500"}
    full, other = _ha_backup(gateways=[gateway]), _ha_backup(gateways=[silent])
    note = "Adresse oder Optionen von Haus kennt nur eine der Sicherungen."
    assert compare_ha_backups(full, other) == ({}, [note])
    assert compare_ha_backups(other, full) == ({}, [note])
    moved = _ha_backup(gateways=[gateway | {"host": "other.example"}])
    items, notes = compare_ha_backups(full, moved)
    (change,) = items["Gateways"][0]["changes"]
    assert (change["old"], change["new"]) == ("gateway.example", "other.example")
    assert notes == []


def test_travel_times_of_blinds_are_named_and_older_backups_know_none() -> None:
    """A backup from before they were saved does not count as a change."""
    gateway = {
        "title": "Haus",
        "prefix": EURID,
        "entry_id": "1",
        "host": "gateway.example",
        "port": 8080,
        "options": {"values": {"a": 1}},
    }
    times = {"05000001": {"1": 20.0}}
    older = _ha_backup(gateways=[gateway])
    none = _ha_backup(gateways=[gateway | {"travel_times": {}}])
    some = _ha_backup(gateways=[gateway | {"travel_times": times}])
    assert compare_ha_backups(older, some) == ({}, [])
    assert compare_ha_backups(some, older) == ({}, [])
    items, notes = compare_ha_backups(none, some)
    (change,) = items["Gateways"][0]["changes"]
    assert change["name"] == "Fahrzeiten der Jalousien"
    assert notes == []


def _config_change(old: Any, new: Any, **options: Any) -> tuple[Any, Any]:
    backups = [_ha_backup(), _ha_backup()]
    for backup, value in zip(backups, (old, new), strict=True):
        backup["configs"][0]["config"]["conditions"] = value
    items, _ = compare_ha_backups(*backups, **options)
    ((item,),) = items.values()
    (change,) = item["changes"]
    return change["old"], change["new"]


def test_a_difference_far_back_in_a_long_value_is_shown() -> None:
    """Both texts start shortly before it, and no part of an ID gets through."""
    lights = [f"light.zimmer_{number:02}" for number in range(10)]
    old, new = _config_change(lights, [*lights, "light.neu"])
    assert old.startswith("…") and old.endswith("light.zimmer_09")
    assert new == f"{old}, light.neu"
    old, new = _config_change("a" * 100 + "b" * 200, "a" * 100 + "c" * 200)
    assert old == "…" + "a" * 40 + "b" * 80 + "…"
    assert new == "…" + "a" * 40 + "c" * 80 + "…"
    # Cut before it is hidden, the ID would end in the middle.
    text = "x" * (120 - 4) + EURID
    for value in _config_change(
        text, f"y{text}", mask=lambda t: t.replace(EURID, "(versteckt)")
    ):
        assert EURID[:4] not in value


def test_a_value_that_is_too_much_for_a_line_does_not_look_empty() -> None:
    """Then only the change is named, on both sides."""
    assert _config_change("{{ true }}", [{"condition": "sun"}]) == (None, None)
    assert _config_change("{{ true }}", []) == ("{{ true }}", None)


def test_an_added_gateway_is_named() -> None:
    """One that was there before is not."""
    first = {"title": "Haus", "prefix": EURID, "entry_id": "1"}
    second = {"title": "Garten", "prefix": OTHER, "entry_id": "2"}
    old = _ha_backup(gateways=[first])
    items, _ = compare_ha_backups(old, _ha_backup(gateways=[first, second]))
    assert items == {"Gateways": [{"status": "new", "name": "Garten", "changes": []}]}


async def test_the_backup_notes_dashboards_it_could_not_read() -> None:
    """The list as a whole, or a single one."""

    class Client:
        def __init__(self, fails: str) -> None:
            self._fails = fails

        async def ws(self, command: str, **_: Any) -> Any:
            if command == self._fails:
                raise HAError("timeout")
            return [{"url_path": "haus"}]

    for fails, expected in (
        ("lovelace/dashboards/list", {"dashboard"}),
        ("lovelace/config", {"dashboard|lovelace", "dashboard|haus"}),
    ):
        unread: set[str] = set()
        client: Any = Client(fails)
        assert await backup_dashboards(client, set(), True, [], None, unread) == []
        assert unread == expected


def test_an_older_version_saved_less() -> None:
    """The answer says why something can look new."""
    old = _ha_backup(everything=False)
    del old["unread"]
    _, notes = compare_ha_backups(old, _ha_backup(everything=False))
    assert len(notes) == 2 and "älteren Version" in notes[1]


async def test_two_home_assistant_backups(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: Any,  # noqa: F811
) -> None:
    """Two backups of the page itself, and one that names a gateway ID."""
    gateway.devices = [_device()]
    await setup_bridge(hass, gateway)
    manager = BackupManager(hass)
    choices = []
    for _ in range(2):
        manager.async_create(admin, everything=False)
        choices.append(Choice((await _finish(manager))["result"]["backup_id"]))
    result = await async_history(manager, (choices[0], choices[1]))
    assert result["kind"] == "ha" and result["groups"] == []

    gateways = [{"title": f"Opus GreenNet ({EURID})", "prefix": EURID}]
    old = {**MINIMAL, "created_at": MONDAY, "gateways": gateways}
    new = {**MINIMAL, "created_at": "kein Datum"}
    ids = [await manager.async_import(json.dumps(data).encode()) for data in (old, new)]
    result = await async_history(manager, (Choice(ids[0]), Choice(ids[1])))
    (group,) = result["groups"]
    assert group["items"][0]["status"] == "removed"
    assert EURID not in json.dumps(result)
    new["entry_helpers"] = [
        {"domain": "x", "title": "y", "entity_ids": [], "options": {}}
    ]
    new["created_at"] = "2026-13-45T00:00:00+00:00"
    damaged = Choice(await manager.async_import(json.dumps(new).encode()))
    with pytest.raises(JobError, match="beschädigt"):
        await async_history(manager, (Choice(ids[0]), damaged))


# -- command ----------------------------------------------------------------------


async def test_the_command_takes_exactly_two_backups(
    hass: HomeAssistant, tmp_path: Path
) -> None:
    """Only for administrators; the error is in the language of the user."""
    hass.http = MagicMock()
    async_register_api(hass, BackupManager(hass))
    handler, schema = hass.data["websocket_api"][f"{PREFIX}/history"]
    message = {"id": 1, "type": f"{PREFIX}/history"}
    backup = {"backup_id": "ha-20261222-080000-abcd"}
    for backups in ([backup], [backup] * 3, [{**backup, "path": "x"}, backup]):
        with pytest.raises(Exception, match="backups"):
            schema({**message, "backups": backups})
    connection = MagicMock(user=SimpleNamespace(is_admin=True))
    handler(hass, connection, schema({**message, "backups": [backup, backup]}))
    await hass.async_block_till_done(wait_background_tasks=True)
    connection.send_error.assert_called_with(
        1, "backup_error", "Select two different backups."
    )
    set_language("de")
    connection.user.is_admin = False
    with pytest.raises(Exception, match="Unauthorized"):
        handler(hass, connection, schema({**message, "backups": [backup, backup]}))


def test_floor_plans_are_named_but_not_shown() -> None:
    """A picture of a home is no line of the history."""
    gateway = {"title": "Haus", "prefix": EURID, "entry_id": "1"}
    older = _ha_backup(gateways=[gateway])
    none = _ha_backup(gateways=[gateway | {"floor_plans": []}])
    plan = {"name": "Dach", "picture": {"data": "geheim"}}
    some = _ha_backup(gateways=[gateway | {"floor_plans": [plan]}])
    assert compare_ha_backups(older, some) == ({}, [])
    items, _ = compare_ha_backups(none, some)
    (change,) = items["Gateways"][0]["changes"]
    assert change["name"] == "Grundrisse"
    assert "geheim" not in str(items)


def test_notes_about_devices_are_named_but_not_shown() -> None:
    """The history is no place for what somebody wrote."""
    gateway = {"title": "Haus", "prefix": EURID, "entry_id": "1"}
    older = _ha_backup(gateways=[gateway])
    none = _ha_backup(gateways=[gateway | {"device_notes": {}}])
    some = _ha_backup(gateways=[gateway | {"device_notes": {"05000001": "geheim"}}])
    assert compare_ha_backups(older, some) == ({}, [])
    items, _ = compare_ha_backups(none, some)
    (change,) = items["Gateways"][0]["changes"]
    assert change["name"] == "Notizen zu Geräten"
    assert "geheim" not in str(items)
