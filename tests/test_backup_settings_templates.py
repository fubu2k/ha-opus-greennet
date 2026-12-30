"""Settings of an actuator are kept as a template and written to others."""

from __future__ import annotations

import json
from copy import deepcopy
from typing import Any
from unittest.mock import patch

import pytest
from homeassistant.auth.models import User
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store

from custom_components.opus_greennet.config_backup import manager as manager_module
from custom_components.opus_greennet.config_backup import settings_templates
from custom_components.opus_greennet.config_backup.ha_engine import HAError
from custom_components.opus_greennet.config_backup.history import (
    Choice,
    async_history,
)
from custom_components.opus_greennet.config_backup.manager import (
    BackupManager,
    JobError,
)
from custom_components.opus_greennet.config_backup.settings_templates import (
    DATA_TEMPLATES,
    SettingTemplates,
    TemplateError,
    choices,
    valid_template,
)
from custom_components.opus_greennet.config_backup.store import (
    parse_ha_backup,
)
from tests.fake_gateway import FakeGateway
from tests.test_backup_api import Login, login, manager
from tests.test_backup_engine_edges import DEAD, _Home, _restorer
from tests.test_backup_settings_copy import (
    BLIND_2,
    FIRST,
    OTHER,
    SECOND,
    SECRET,
    SOURCE,
    Setup,
    _configuration,
    _result,
    _values,
    _waiting,
    _write,
    setup,
)
from tests.test_config_backup import MINIMAL, PASSWORD, _finish, _writes, admin

__all__ = ["admin", "login", "manager", "setup"]

KEY = "a" * 32
RECORD: dict[str, Any] = {
    "id": KEY,
    "name": "Steckdose Standard",
    "type": "D2-01-01 · 004000000001 · Jaeger Direkt",
    "eep": "D2-01-01",
    "parameters": {"timer": 600.0, "ledColor": "red"},
    "units": {"timer": "s"},
}


async def _read(jobs: BackupManager, entry: ConfigEntry, source: str = SOURCE) -> str:
    read_id = jobs.async_copy_read(entry.entry_id, source)
    await _result(jobs)
    return read_id


async def _saved(
    setup: Setup,  # noqa: F811
    *settings: str,
    name: str = "Steckdose Standard",
    source: str = SOURCE,
) -> str:
    jobs, entry = setup
    read_id = await _read(jobs, entry, source)
    return await jobs.async_template_save(read_id, name, list(settings), None)


async def _shown(jobs: BackupManager) -> list[dict[str, Any]]:
    """Return the templates like the page gets them after a restart."""
    fresh = await SettingTemplates(jobs.hass).async_shown()
    assert fresh == (await jobs.async_info())["templates"]
    assert fresh is not None
    return fresh


async def test_a_template_holds_settings_and_a_type_only(
    gateway: FakeGateway,
    setup: Setup,  # noqa: F811
) -> None:
    """No name, room, link, ID or key of the device it was made from."""
    jobs, _ = setup
    key = await _saved(setup, "timer", "ledColor", name="  Steckdose \n Standard ")
    stored = await jobs.templates.async_get(key)
    assert stored == {
        **RECORD,
        "id": key,
        "parameters": {"timer": 600.0, "ledColor": "off"},
    }
    text = json.dumps(stored)
    for part in (SOURCE, "Vorlage", "Flur", "FEF00001", SECRET, gateway.eurid):
        assert part not in text
    (shown,) = await _shown(jobs)
    assert [(s["name"], s["value"]) for s in shown["settings"]] == [
        ("Timer", "600.0 s"),
        ("LED colour", "Off"),
    ]
    assert _writes(gateway) == []


async def test_what_cannot_be_saved(gateway: FakeGateway, setup: Setup) -> None:  # noqa: F811
    jobs, entry = setup
    key = await _saved(setup, "timer")
    read_id = await _read(jobs, entry)
    for name, settings, replaces, text in (
        (" ", ["timer"], None, "Give the template a name"),
        ("x" * 61, ["timer"], None, "at most 60"),
        ("steckdose STANDARD", ["timer"], None, "already a template"),
        ("Neu", [], None, "at least one setting"),
        ("Neu", ["remanCode"], None, "does not exist any more"),
        ("Neu", ["timer"], "b" * 32, "no longer exists"),
    ):
        with pytest.raises(JobError, match=text):
            await jobs.async_template_save(read_id, name, settings, replaces)
    with pytest.raises(JobError, match="read the settings again"):
        await jobs.async_template_save("other", "Neu", ["timer"], None)
    other = await _read(jobs, entry, OTHER)
    with pytest.raises(JobError, match="another type"):
        await jobs.async_template_save(other, "Neu", ["timer"], key)
    with (
        patch.object(settings_templates, "MAX_TEMPLATES", 1),
        pytest.raises(JobError, match="too many"),
    ):
        await jobs.async_template_save(other, "Neu", ["timer"], None)
    assert [t["name"] for t in await _shown(jobs)] == ["Steckdose Standard"]

    # The same type can take its place, under the same or another name.
    read_id = await _read(jobs, entry, FIRST)
    assert await jobs.async_template_save(read_id, "Neu", ["timer"], key) == key
    (shown,) = await _shown(jobs)
    assert (shown["name"], shown["settings"][0]["value"]) == ("Neu", "300.0 s")


async def test_a_template_is_written_like_copied_settings(
    gateway: FakeGateway,
    setup: Setup,  # noqa: F811
) -> None:
    """Checked, saved before, read back; a silent device stays open."""
    jobs, entry = setup
    key = await _saved(setup, "timer", "timerLong")
    # The device it was made from is a target like any other, or gone.
    del gateway.devices[0]
    before = deepcopy(gateway.devices)
    gateway.status[_configuration(FIRST)] = 504
    with pytest.raises(JobError, match="at least one device"):
        await jobs.async_template_check(entry.entry_id, key, ["timer"], [])
    check_id = await jobs.async_template_check(
        entry.entry_id, key, ["timer"], [FIRST, SECOND, OTHER]
    )
    first, second, other = (await _result(jobs))["devices"]
    assert first["open"] and "of the same type" in other["errors"][0]
    assert second["changes"] == ["Timer: 300.0 s → 600.0 s"]
    assert _writes(gateway) == []

    # What was checked counts, not what the template is by now.
    await jobs.async_template_change(key, "Anders", {"timer": 900})
    result = await _write(jobs, check_id)
    assert _writes(gateway) == [("PUT", _configuration(SECOND))]
    assert _values(gateway, SECOND)["timer"] == 600.0
    assert result["undo_id"] is not None
    # Also after the template was deleted.
    await jobs.async_template_delete(key)
    assert await _waiting(jobs, entry) == {FIRST: {"timer": 600.0}}
    (still,) = (await jobs.async_info())["copies"][entry.entry_id]
    assert still["settings"] == ["Timer: 600.0 s"]
    del gateway.status[_configuration(FIRST)]
    check_id = await jobs.async_copy_check_open(entry.entry_id, [FIRST])
    await _result(jobs)
    await _write(jobs, check_id)
    assert _values(gateway, FIRST)["timer"] == 600.0
    assert await _waiting(jobs, entry) == {}
    assert gateway.devices[2:] == before[2:]
    with pytest.raises(JobError, match="no longer exists"):
        await jobs.async_template_check(entry.entry_id, key, ["timer"], [FIRST])


async def test_measured_values_are_marked_in_a_template(setup: Setup) -> None:  # noqa: F811
    jobs, _ = setup
    await _saved(setup, "maxHoldingTime", "functionRockerA", source=BLIND_2)
    (shown,) = await _shown(jobs)
    assert {s["key"]: s["measured"] for s in shown["settings"]} == {
        "maxHoldingTime": True,
        "functionRockerA": False,
    }


async def test_a_template_can_be_changed(
    gateway: FakeGateway,
    setup: Setup,  # noqa: F811
) -> None:
    """New values are checked against what a device of the type accepts."""
    jobs, _ = setup
    key = await _saved(setup, "timer", "ledColor", "routingTime")
    opened = await jobs.async_template_open(key)
    assert opened["known"] and opened["name"] == "Steckdose Standard"
    timer, routing, led = (
        next(s for s in opened["settings"] if s["key"] == name)
        for name in ("timer", "routingTime", "ledColor")
    )
    assert timer["range"] == {"min": 60, "max": 7200, "step": 1}
    assert timer["raw"] == 600.0 and timer["unit"] == "s" and not timer["values"]
    assert routing["range"] and routing["values"] == [{"value": "off", "text": "off"}]
    assert {"value": "red", "text": "Red"} in led["values"] and not led["range"]

    for name, parameters, text in (
        ("x", {"timer": 5}, "do not accept"),
        ("x", {"ledColor": "blue"}, "do not accept"),
        ("x", {"timer": True}, "do not accept"),
        ("x", {"timerLong": 100}, "does not exist any more"),
        ("x", {}, "at least one setting"),
        ("", {"timer": 600}, "Give the template a name"),
    ):
        with pytest.raises(JobError, match=text):
            await jobs.async_template_change(key, name, parameters)
    await jobs.async_template_change(key, "Rot", {"ledColor": "red", "timer": 600})
    stored = await jobs.templates.async_get(key)
    await jobs.async_template_change(key, "Rot", {"ledColor": "red", "timer": 900})
    assert repr((await jobs.templates.async_get(key))["parameters"]["timer"]) == "900.0"
    await jobs.async_template_change(key, "Rot", {"ledColor": "red", "timer": 600})
    stored = await jobs.templates.async_get(key)
    assert stored["name"] == "Rot"
    assert stored["parameters"] == {"timer": 600.0, "ledColor": "red"}
    assert isinstance(stored["parameters"]["timer"], float)
    assert _writes(gateway) == []
    with pytest.raises(JobError, match="no longer exists"):
        await jobs.async_template_open("b" * 32)
    with pytest.raises(JobError, match="no longer exists"):
        await jobs.async_template_change("b" * 32, "x", {"timer": 1})


@pytest.mark.parametrize("silent", [True, False])
async def test_without_a_device_only_name_and_selection_change(
    hass: HomeAssistant,
    gateway: FakeGateway,
    setup: Setup,  # noqa: F811
    silent: bool,
) -> None:
    jobs, entry = setup
    key = await _saved(setup, "timer", "ledColor")
    if silent:
        # Two are asked, the third one is left alone.
        for device in (SOURCE, FIRST):
            gateway.status[f"/devices/{device}/parameters"] = 504
    else:
        await hass.config_entries.async_unload(entry.entry_id)
    gateway.requests.clear()
    opened = await jobs.async_template_open(key)
    assert not opened["known"] and opened["settings"][0]["range"] is None
    assert len(_asked(gateway)) == (2 if silent else 0)
    with pytest.raises(JobError, match="cannot be checked"):
        await jobs.async_template_change(key, "x", {"timer": 900})
    await jobs.async_template_change(key, "Kurz", {"timer": 600})
    (shown,) = await _shown(jobs)
    assert shown["name"] == "Kurz" and len(shown["settings"]) == 1


def _asked(gateway: FakeGateway) -> list[str]:
    """Return the devices that were asked by radio what they accept."""
    return [path for _, path, _ in gateway.requests if path.endswith("/parameters")]


async def test_what_a_type_accepts_is_asked_once(
    gateway: FakeGateway,
    admin: User,  # noqa: F811
    setup: Setup,  # noqa: F811
) -> None:
    """Not while a job runs, from the next device if one is silent, then kept."""
    jobs, entry = setup
    key = await _saved(setup, "timer")
    gateway.status[f"/devices/{SOURCE}/parameters"] = 504
    gateway.requests.clear()
    jobs.async_copy_read(entry.entry_id, SOURCE)
    with pytest.raises(JobError, match="already running"):
        await jobs.async_template_open(key)
    with pytest.raises(JobError, match="already running"):
        await jobs.async_template_change(key, "x", {"timer": 900})
    # The name alone needs no device.
    await jobs.async_template_change(key, "Kurz", {"timer": 600})
    await _result(jobs)
    assert _asked(gateway) == []

    assert (await jobs.async_template_open(key))["known"]
    assert _asked(gateway) == [
        f"/devices/{SOURCE}/parameters",
        f"/devices/{FIRST}/parameters",
    ]
    gateway.status[f"/devices/{FIRST}/parameters"] = 504
    jobs.async_copy_read(entry.entry_id, SOURCE)
    await jobs.async_template_change(key, "Lang", {"timer": 900})
    await _result(jobs)
    with pytest.raises(JobError, match="do not accept"):
        await jobs.async_template_change(key, "Lang", {"timer": 5})
    assert len(_asked(gateway)) == 2
    with patch.object(manager_module, "CHECK_SECONDS", -1):
        assert not (await jobs.async_template_open(key))["known"]
    assert len(_asked(gateway)) == 4


async def test_no_device_of_the_type_is_left(
    gateway: FakeGateway,
    setup: Setup,  # noqa: F811
) -> None:
    jobs, _ = setup
    key = await _saved(setup, "timer")
    del gateway.devices[:3]
    assert not (await jobs.async_template_open(key))["known"]


def test_a_list_of_values_without_sense() -> None:
    """Ranges and values that are no plain ones are left out."""
    document = {
        "parameters": [
            {"key": "timer", "values": [{"range": {"min": "x"}}, {"value": [1]}]},
            {"key": "other", "values": [{"value": 1}]},
        ]
    }
    assert choices(document, ["timer"]) == {"timer": {"values": [], "range": None}}


async def test_a_file_that_cannot_be_read_is_not_overwritten(
    hass: HomeAssistant,
    caplog: pytest.LogCaptureFixture,
    setup: Setup,  # noqa: F811
) -> None:
    jobs, entry = setup
    read_id = await _read(jobs, entry)
    with patch.object(Store, "async_load", side_effect=HomeAssistantError("x")):
        assert (await jobs.async_info())["templates"] is None
        with pytest.raises(JobError, match="cannot be read"):
            await jobs.async_template_save(read_id, "Neu", ["timer"], None)
        with pytest.raises(JobError, match="cannot be read"):
            await jobs.async_template_delete(KEY)
    broken = {"x": RECORD, KEY: RECORD, "b" * 32: {"id": "b" * 32}}
    with patch.object(Store, "async_load", return_value=broken):
        assert list(await SettingTemplates(hass).async_all()) == [KEY]
    assert "2 of 3 templates" in caplog.text
    with patch.object(Store, "async_load", return_value=[RECORD]):
        assert await SettingTemplates(hass).async_shown() is None


@pytest.mark.parametrize(
    "change",
    [
        {"id": "../x"},
        {"name": ""},
        {"name": "a\nb"},
        {"name": " a"},
        {"name": "x" * 61},
        {"type": 1},
        {"eep": ""},
        {"parameters": {}},
        {"parameters": {"remanCode": SECRET}},
        {"parameters": {"friendlyId": "Name"}},
        {"parameters": {"timer": {"a": 1}}},
        {"parameters": {"timer": float("nan")}},
        {"parameters": {"timer": 10**400}},
        {"parameters": {"timer": 1, "timer#1": 2}},
        {"parameters": {f"rampingTime{n}": 1 for n in range(101)}},
        {"units": {"other": "s"}},
        {"units": {"timer": 1}},
        {"units": []},
    ],
)
def test_only_real_templates_come_from_a_backup(change: dict[str, Any]) -> None:
    """An uploaded file can hold anything."""
    assert valid_template(RECORD) and not valid_template("x")
    record = {**RECORD, **change}
    assert not valid_template(record)
    with pytest.raises(TemplateError):
        settings_templates.as_template(record)
    # One of them must not cost the whole backup.
    saved = {**MINIMAL, "setting_templates": [record, RECORD]}
    backup = parse_ha_backup(json.dumps(saved).encode())
    assert backup["setting_templates"] == [RECORD]
    assert backup["setting_templates_left_out"] == 1


async def _restore(
    jobs: BackupManager,
    user: User,
    backup_id: str,
    *,
    overwrite: bool = False,
    password: str | None = PASSWORD,
) -> dict[str, Any]:
    """Restore a backup. One of Home Assistant is encrypted once a password is set."""
    check = jobs.async_restore(
        user, backup_id, apply=False, overwrite=overwrite, password=password
    )
    await _result(jobs)
    jobs.async_restore(
        user,
        backup_id,
        apply=True,
        overwrite=overwrite,
        check_id=check,
        password=password,
    )
    return await _result(jobs)


async def test_templates_are_in_the_home_assistant_backup(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
    setup: Setup,  # noqa: F811
) -> None:
    """Missing ones come back, others only on request, and it can be undone."""
    jobs, _ = setup
    key = await _saved(setup, "timer", "ledColor")
    jobs.async_create(admin, everything=False)
    backup_id = (await _result(jobs))["backup_id"]
    contents = (await jobs.async_show(backup_id, PASSWORD))["contents"]
    assert contents["Templates for settings"] == ["Steckdose Standard"]
    gateway.requests.clear()

    jobs.async_compare(admin, backup_id, PASSWORD)
    assert (await _result(jobs))["sections"] == {}
    original = await jobs.templates.async_get(key)
    await jobs.async_template_delete(key)
    jobs.async_compare(admin, backup_id, PASSWORD)
    assert (await _result(jobs))["sections"] == {
        "Templates for settings": ["- Steckdose Standard"]
    }
    result = await _restore(jobs, admin, backup_id)
    assert result["counts"] == {"Templates created": 1}
    assert await jobs.templates.async_get(key) == original
    # Also in the file, not only in memory.
    assert (await _shown(jobs))[0]["id"] == key

    # An undo deletes nothing and says so.
    check = jobs.async_restore(
        admin, result["undo_id"], apply=False, overwrite=True, password=PASSWORD
    )
    undo = await _result(jobs)
    assert check and undo["stays"] == ["Steckdose Standard"] and not undo["counts"]

    await jobs.async_template_change(key, "Neu", {"timer": 900})
    assert (await _restore(jobs, admin, backup_id))["counts"] == {}
    assert (await jobs.templates.async_get(key))["name"] == "Neu"
    jobs.async_create(admin, everything=False)
    later = (await _result(jobs))["backup_id"]
    history = await async_history(
        jobs, (Choice(backup_id, PASSWORD), Choice(later, PASSWORD))
    )
    text = json.dumps(history, ensure_ascii=False)
    assert "Templates for settings" in text and '"600.0 s"' in text
    assert '"900.0 s"' in text and '"LED colour"' in text

    result = await _restore(jobs, admin, backup_id, overwrite=True)
    assert result["counts"] == {"Templates overwritten": 1}
    assert await jobs.templates.async_get(key) == original
    result = await _restore(jobs, admin, result["undo_id"], overwrite=True)
    assert result["counts"] == {"Templates overwritten": 1}
    assert (await jobs.templates.async_get(key))["name"] == "Neu"
    assert _writes(gateway) == []


async def test_a_backup_from_before_there_were_templates(
    admin: User,  # noqa: F811
    setup: Setup,  # noqa: F811
) -> None:
    """It says nothing about them, so nothing counts as new or gone."""
    jobs, _ = setup
    jobs.async_create(admin, everything=False)
    backup = parse_ha_backup(
        jobs.store.read((await _result(jobs))["backup_id"]), PASSWORD
    )
    del backup["setting_templates"]
    backup_id = await jobs.async_import(json.dumps(backup).encode())
    await _saved(setup, "timer")
    jobs.async_compare(admin, backup_id)
    assert (await _result(jobs))["sections"] == {}
    assert (await _restore(jobs, admin, backup_id, overwrite=True, password=None))[
        "counts"
    ] == {}
    assert len(await _shown(jobs)) == 1


async def test_unread_templates_are_no_deleted_ones(
    admin: User,  # noqa: F811
    setup: Setup,  # noqa: F811
) -> None:
    jobs, _ = setup
    key = await _saved(setup, "timer")
    jobs.async_create(admin, everything=False)
    backup_id = (await _result(jobs))["backup_id"]
    await jobs.async_template_change(key, "Neu", {"timer": 600})
    jobs.hass.data[DATA_TEMPLATES] = SettingTemplates(jobs.hass)
    load = Store.async_load

    async def fail(store: Store[Any]) -> Any:
        if store.key.endswith("setting_templates"):
            raise HomeAssistantError("x")
        return await load(store)

    with patch.object(Store, "async_load", fail):
        jobs.async_compare(admin, backup_id, PASSWORD)
        assert (await _result(jobs))["sections"] == {}
        jobs.async_create(admin, everything=False)
        assert "cannot be read" in (await _result(jobs))["warnings"][0]
        check = jobs.async_restore(
            admin, backup_id, apply=False, overwrite=True, password=PASSWORD
        )
        assert "cannot be read" in (await _result(jobs))["errors"][0]
        jobs.async_restore(
            admin,
            backup_id,
            apply=True,
            overwrite=True,
            check_id=check,
            password=PASSWORD,
        )
        # Without the state before there would be no way back.
        errors = (await _result(jobs))["errors"]
    assert any("Steckdose Standard" in line for line in errors)
    assert (await _shown(jobs))[0]["name"] == "Neu"


async def test_restoring_templates_that_were_made_again() -> None:
    """The name decides if the ID is another one; no name is given twice."""
    again = {**RECORD, "id": "b" * 32}
    backup = {**MINIMAL, "setting_templates": [RECORD]}
    home = _Home()
    home.templates = [again]
    restorer = _restorer(home, backup, overwrite=True)
    await restorer.restore_templates()
    assert not home.sent and not restorer.report.counts

    home.templates = [{**again, "parameters": {"timer": 1}}]
    await _restorer(home, backup).restore_templates()
    assert not home.sent
    await _restorer(home, backup, overwrite=True).restore_templates()
    assert home.sent_to("template") == [again]

    # Renamed, while another one got the name.
    home.sent.clear()
    home.templates = [{**RECORD, "name": "Alt"}, again]
    restorer = _restorer(home, backup, overwrite=True)
    await restorer.restore_templates()
    assert not home.sent and "another template" in restorer.report.manual[0]

    home.templates, home.template_answer = [], HAError("full")
    restorer = _restorer(home, backup)
    await restorer.restore_templates()
    assert "full" in restorer.report.errors[0] and not restorer.report.counts
    home.templates = DEAD
    restorer = _restorer(home, backup)
    await restorer.restore_templates()
    assert restorer.report.errors == ["down"]


async def test_the_commands_for_templates(
    hass: HomeAssistant,
    gateway: FakeGateway,
    # Home Assistant's own server has to be there before the client's connection.
    manager: BackupManager,  # noqa: F811
    login: Login,  # noqa: F811
    admin: User,  # noqa: F811
    setup: Setup,  # noqa: F811
) -> None:
    """The whole way over a real connection, for administrators only."""
    _, entry = setup
    async with (await login(admin)).connect() as call:
        read = await call("copy_read", entry_id=entry.entry_id, source=SOURCE)
        await _result(manager)
        new = {"read_id": read["result"], "name": "Eins", "settings": ["timer"]}
        key = (await call("template_save", **new))["result"]
        again = await call("template_save", **{**new, "name": "Zwei"}, template_id=key)
        assert again["result"] == key
        one = {"template_id": key}
        assert (await call("template_open", **one))["result"]["name"] == "Zwei"
        change = {**one, "name": "Drei", "parameters": {"timer": 900}}
        assert (await call("template_change", **change))["success"]
        check = {
            **one,
            "entry_id": entry.entry_id,
            "settings": ["timer"],
            "targets": [FIRST],
        }
        assert (await call("template_check", **check))["success"]
        assert (await _finish(manager))["kind"] == "copy_check"
        bad = {**change, "parameters": {"timer": {"a": 1}}}
        assert not (await call("template_change", **bad))["success"]
        assert (await call("template_delete", **one))["success"]
        assert (await call("info"))["result"]["templates"] == []
    user = await hass.auth.async_create_user("Gast", group_ids=["system-users"])
    async with (await login(user)).connect() as call:
        for name, message in {
            "template_save": new,
            "template_open": one,
            "template_change": change,
            "template_delete": one,
            "template_check": check,
        }.items():
            assert (await call(name, **message))["error"]["code"] == "unauthorized"
