"""A new actuator takes the place of a broken one."""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers import label_registry as lr
from homeassistant.setup import async_setup_component

from custom_components.opus_greennet.config_backup import replace, replace_home, undo
from custom_components.opus_greennet.config_backup.gateway_restore import swap_links
from custom_components.opus_greennet.config_backup.manager import (
    BackupManager,
    JobError,
)
from custom_components.opus_greennet.config_backup.saved_device import saved_devices
from custom_components.opus_greennet.config_backup.store import (
    SAFETY,
    BackupFileError,
    parse_gateway_backup,
)
from custom_components.opus_greennet.const import DOMAIN
from custom_components.opus_greennet.coordinator import (
    ISSUE_DEVICE_DELETED,
    deleted_issue_id,
)
from custom_components.opus_greennet.device_notes import async_set_note, device_notes
from tests.fake_gateway import FakeGateway, device_object
from tests.ha_helpers import setup_bridge, wait_for_entity, wait_until
from tests.test_config_backup import (
    DEVICE_KEY,
    LINK,
    NEW_LINK,
    PASSWORD,
    ROOT,
    _entry,
    _finish,
    _writes,
)

OLD, NEW, OTHER, LAMP = "0511A001", "0511A002", "0511A003", "0511A004"
BUTTON = "FEF00001"
EEP = "D2-05-02"
TO_OLD = {
    "deviceId": OLD,
    "eep": "F6-02-01",
    "parameters": [{"key": "rocker", "value": "B0BI"}],
}
TO_NEW = {**TO_OLD, "deviceId": NEW}
FAILED = "Left alone, because nothing could be written to the replacement."


def _blind(
    device_id: str, name: str, travel: float, inbound: list[Any], **fields: Any
) -> dict[str, Any]:
    return device_object(
        device_id,
        EEP,
        friendly_id=name,
        configuration={
            "parameters": [
                {"key": "verticalMovementTime", "value": travel},
                {"key": "routingTime", "value": "off"},
            ]
        },
        linkTables={
            "inbound": inbound,
            "outbound": [{"deviceId": "AABB0011", "eep": EEP}],
        },
        **{"productId": "004000002001", "softwareRevision": "1.0", **fields},
    )


@dataclass
class Setup:
    """A backup with the old device, which is gone, and the new one."""

    hass: HomeAssistant
    gateway: FakeGateway
    manager: BackupManager
    entry: ConfigEntry
    backup_id: str
    entity_id: str

    @property
    def registry(self) -> er.EntityRegistry:
        """The entities of Home Assistant."""
        return er.async_get(self.hass)

    def device(self, device_id: str) -> dict[str, Any]:
        """Return a device as the gateway has it."""
        return next(d for d in self.gateway.devices if d["deviceId"] == device_id)

    async def check(self, **options: Any) -> dict[str, Any]:
        """Check a replacement and return its job."""
        replace.async_replace_check(
            self.manager,
            self.entry.entry_id,
            self.backup_id,
            PASSWORD,
            options.pop("old", OLD),
            options.pop("new", NEW),
            **options,
        )
        return await _finish(self.manager)

    async def write(self) -> dict[str, Any]:
        """Write what the last check has shown and return the result."""
        assert self.manager.job is not None
        self.manager.async_gateway_restore(self.manager.job["id"])
        job = await _finish(self.manager)
        assert job["state"] == "done", job
        await self.hass.async_block_till_done()
        result: dict[str, Any] = job["result"]
        return result

    async def undo(self, undo_id: str) -> dict[str, Any]:
        """Check and take back what was written; return the result of the check."""
        ids = [
            d["id"]
            for d in (await self.manager.async_gateway_show(undo_id, PASSWORD))[
                "devices"
            ]
        ]
        self.manager.async_gateway_check(self.entry.entry_id, undo_id, PASSWORD, ids)
        job = await _finish(self.manager)
        assert job["state"] == "done", job
        return dict(job["result"])


@pytest.fixture
async def setup(hass: HomeAssistant, gateway: FakeGateway) -> Setup:
    """Back up three actuators; one is then replaced by a new one."""
    gateway.devices = [
        _blind(
            OLD,
            "Rollo Süd",
            25.5,
            [LINK],
            location="Bad",
            remanCode=DEVICE_KEY,
            repeaterState="level_1",
        ),
        _blind(OTHER, "Rollo Nord", 20.0, [TO_OLD, NEW_LINK]),
        _blind(LAMP, "Rollo West", 21.0, [LINK]),
    ]
    catalog = json.loads((ROOT / "tests/fixtures/parameters_d2_05_02.json").read_text())
    for device_id in (OLD, NEW, OTHER, LAMP):
        gateway.responses[f"/devices/{device_id}/parameters"] = catalog
    for component in ("automation", "script"):
        assert await async_setup_component(hass, component, {})
    entry = await setup_bridge(hass, gateway)
    cover = await wait_for_entity(hass, "cover", f"{gateway.eurid}_{OLD}")
    area = ar.async_get(hass).async_create("Bad")
    er.async_get(hass).async_update_entity(
        cover, new_entity_id="cover.bad", name="Mein Rollo", area_id=area.id
    )
    manager = BackupManager(hass)
    manager.async_gateway_create(entry.entry_id, PASSWORD, radio=False)
    job = await _finish(manager)
    assert job["state"] == "done", job
    gateway.devices = [
        *gateway.devices[1:],
        _blind(NEW, "Neu", 12.0, [], repeaterState="off"),
    ]
    await hass.config_entries.async_reload(entry.entry_id)
    await wait_for_entity(hass, "cover", f"{gateway.eurid}_{NEW}")
    gateway.requests.clear()
    return Setup(hass, gateway, manager, entry, job["result"]["backup_id"], "cover.bad")


async def test_what_is_open_in_the_backup_stays_open(setup: Setup) -> None:
    """Undoing a replacement says nothing about an earlier restore."""
    parts = setup.manager.open_parts
    await parts.async_add(setup.backup_id, setup.entry.entry_id, {OTHER: ["links"]})
    await setup.check()
    done = await setup.write()
    await setup.undo(done["undo_id"])
    assert not any(device["errors"] for device in (await setup.write())["devices"])
    assert await parts.async_all([setup.backup_id]) == {
        setup.backup_id: {setup.entry.entry_id: {OTHER: ["links"]}}
    }


async def test_replacing_and_taking_it_back(setup: Setup) -> None:
    """Everything goes to the new device, and an undo brings everything back."""
    before = json.loads(json.dumps(setup.gateway.devices))
    own = setup.registry.async_get_entity_id(
        "cover", DOMAIN, f"{setup.gateway.eurid}_{NEW}"
    )
    old_entry = setup.registry.entities["cover.bad"]
    job = await setup.check()
    assert job["state"] == "done", job
    result = job["result"]
    assert result["replace"] == {
        "old": f"Rollo Süd (Bad), {OLD}",
        "new": f"Neu, {NEW}",
        "notes": [],
    }
    first, other = result["devices"]
    assert first["changes"] == [
        "Name: Neu → Rollo Süd",
        "Travel time: 12.0 → 25.5",
        f"Button/sensor {BUTTON} (F6-02-01, rocker A0AI): add",
    ]
    assert [line.split()[0:3] for line in first["manual"]] == [
        ["Set", "the", "room"],
        ["Set", "the", "repeater"],
    ]
    assert (other["id"], other["changes"]) == (
        OTHER,
        [f"Button/sensor Rollo Süd, {OLD} (F6-02-01, rocker B0BI): now Neu, {NEW}"],
    )
    assert "cover.bad" in result["home"]["kept"]
    assert own in result["home"]["dropped"] and not result["home"]["blocked"]
    # Nothing is written, no key is shown and no gateway ID.
    assert _writes(setup.gateway) == []
    text = json.dumps(job)
    assert DEVICE_KEY not in text and setup.gateway.eurid not in text

    done = await setup.write()
    assert [d["errors"] for d in done["devices"]] == [[], []]
    assert [d["changes"] for d in done["devices"]] == [
        first["changes"],
        other["changes"],
    ]
    assert done["home"]["moved"] is True and done["home"]["error"] is None
    new = setup.device(NEW)
    assert new["friendlyId"] == "Rollo Süd"
    assert new["configuration"]["parameters"][0]["value"] == 25.5
    assert new["linkTables"]["inbound"] == [LINK]
    assert setup.device(OTHER)["linkTables"]["inbound"] == [TO_NEW, NEW_LINK]
    assert setup.device(LAMP) == before[1]
    assert DEVICE_KEY not in json.dumps(setup.gateway.requests)
    assert len(_writes(setup.gateway)) == 4

    # The same entry: name, area, history and automations go on.
    entity = setup.registry.entities["cover.bad"]
    assert (entity.id, entity.name, entity.area_id, entity.device_id) == (
        old_entry.id,
        "Mein Rollo",
        old_entry.area_id,
        old_entry.device_id,
    )
    assert entity.unique_id == f"{setup.gateway.eurid}_{NEW}"
    assert own not in setup.registry.entities
    assert setup.entry.state is ConfigEntryState.LOADED
    state = setup.hass.states.get("cover.bad")
    assert state is not None and state.state != "unavailable"
    names = [
        identifier[1]
        for device in dr.async_entries_for_config_entry(
            dr.async_get(setup.hass), setup.entry.entry_id
        )
        for identifier in device.identifiers
    ]
    assert not any(OLD in name for name in names)
    assert not any(OLD in str(key) for key in ir.async_get(setup.hass).issues)
    assert await setup.manager.open_parts.async_all([setup.backup_id]) == {}

    # Once more: nothing is left to do.
    again = (await setup.check())["result"]
    assert [d["changes"] for d in again["devices"]] == [[]]
    assert again["home"]["done"] is True and not again["home"]["kept"]

    undo_id = done["undo_id"]
    assert undo_id and SAFETY in undo_id
    shown = await setup.manager.async_gateway_show(undo_id, PASSWORD)
    assert shown["home"] is True
    plan = await setup.undo(undo_id)
    assert plan["undo"] is True and "cover.bad" in plan["home"]["kept"]
    back = await setup.write()
    assert not any(d["errors"] for d in back["devices"])
    assert back["home"]["moved"] is True
    # Taking a link away and adding one changes the order only.
    now = {d["deviceId"]: d for d in setup.gateway.devices}
    # An empty list is never written, so this link stays and is named.
    assert any("remove it by hand" in m for d in back["devices"] for m in d["manual"])
    assert now[NEW]["linkTables"]["inbound"] == [LINK]
    now[NEW]["linkTables"]["inbound"] = []
    for device in before:
        for table in (device, now[device["deviceId"]]):
            table["linkTables"]["inbound"].sort(key=str)
        assert now[device["deviceId"]] == device
    entity = setup.registry.entities["cover.bad"]
    assert entity.unique_id == f"{setup.gateway.eurid}_{OLD}"
    assert entity.id == old_entry.id
    assert own in setup.registry.entities
    plan = await setup.undo(undo_id)
    assert not plan["home"]["kept"]
    assert not any(d["changes"] for d in plan["devices"])

    # And the undo can be taken back itself, like any other.
    redo = await setup.undo(back["undo_id"])
    assert "cover.bad" in redo["home"]["kept"]
    await setup.write()
    entity = setup.registry.entities["cover.bad"]
    assert entity.unique_id == f"{setup.gateway.eurid}_{NEW}"


async def test_the_notice_about_the_old_device_goes_with_it(setup: Setup) -> None:
    notices = ir.async_get(setup.hass)
    issue = deleted_issue_id(setup.entry.entry_id, OLD)
    ir.async_create_issue(
        setup.hass,
        DOMAIN,
        issue,
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key=ISSUE_DEVICE_DELETED,
    )
    await setup.check()
    done = await setup.write()
    assert done["home"]["moved"] is True
    assert notices.async_get_issue(DOMAIN, issue) is None


async def test_candidates_are_of_the_same_type(setup: Setup) -> None:
    """The new one comes first; another product or profile is not offered."""
    setup.gateway.devices += [
        _blind("0511A005", "Other product", 1.0, [], productId="004000009999"),
        device_object("0511A006", "D2-01-0E", linkTables={"inbound": []}),
        device_object("0511A007", EEP),
    ]
    found = await replace.async_candidates(
        setup.manager, setup.entry.entry_id, setup.backup_id, PASSWORD, OLD.lower()
    )
    assert [(item["id"], item["known"]) for item in found] == [
        (NEW, False),
        (OTHER, True),
        (LAMP, True),
    ]
    assert _writes(setup.gateway) == []


@pytest.mark.parametrize(
    ("fields", "same"),
    [
        ({}, True),
        ({"productId": None}, True),
        ({"productId": None, "physicalDevice": None}, True),
        ({"productId": None, "physicalDevice": "B"}, False),
        ({"productId": "2"}, False),
        ({"eeps": []}, False),
        ({"eeps": [{"eep": EEP}, {"eep": "F6-02-01"}]}, False),
    ],
)
def test_same_type(fields: dict[str, Any], same: bool) -> None:
    """All profiles count, and the product as far as both devices name it."""
    one = {"eeps": [{"eep": EEP}], "productId": "1", "physicalDevice": "A"}
    assert replace.same_type(one, {**one, **fields}) is same


@pytest.mark.parametrize(
    ("options", "error"),
    [
        ({"new": OLD}, "Choose another device"),
        ({"new": "0511A0FF"}, "Learn it in first"),
        ({"new": "0511A006"}, "another type"),
        ({"old": "0511A0FF"}, "not in the backup"),
    ],
)
async def test_what_cannot_be_replaced(
    setup: Setup, options: dict[str, str], error: str
) -> None:
    """Nothing can be written after such a check."""
    setup.gateway.devices.append(device_object("0511A006", "D2-01-0E"))
    try:
        job = await setup.check(**options)
    except JobError as err:
        assert error in str(err)
        return
    assert job["state"] == "failed" and error in job["error"]
    with pytest.raises(JobError, match="check first"):
        setup.manager.async_gateway_restore(job["id"])


async def test_a_broken_name_does_not_stop_the_list(setup: Setup) -> None:
    """The gateway can cut a name in the middle of an emoji."""
    present = {NEW: {**setup.device(NEW), "friendlyId": "Neu \ud83d"}}
    with patch.object(
        replace, "async_present_devices", AsyncMock(return_value=present)
    ):
        (found,) = await replace.async_candidates(
            setup.manager, setup.entry.entry_id, setup.backup_id, PASSWORD, OLD
        )
    assert found["name"].startswith("Neu ")
    found["name"].encode()


async def test_sensors_and_undo_backups_are_refused(setup: Setup) -> None:
    """A sensor sleeps; a backup before writing does not hold all devices."""
    setup.gateway.devices.append(device_object("0511A008", "A5-04-01"))
    setup.manager.async_gateway_create(setup.entry.entry_id, PASSWORD, radio=False)
    backup_id = (await _finish(setup.manager))["result"]["backup_id"]
    args = (setup.manager, setup.entry.entry_id)
    with pytest.raises(JobError, match="Only actuators"):
        await replace.async_candidates(*args, backup_id, PASSWORD, "0511A008")
    await setup.check()
    undo_id = (await setup.write())["undo_id"]
    with pytest.raises(BackupFileError, match="only the devices"):
        await replace.async_candidates(*args, undo_id, PASSWORD, OLD)


async def test_warnings_before_writing(setup: Setup) -> None:
    """Other firmware, a device in use and an old one that is still there."""
    lamp = setup.device(LAMP)
    lamp["softwareRevision"] = "2.0"
    setup.gateway.devices.append(_blind(OLD, "Rollo Süd", 25.5, []))
    notes = (await setup.check(new=LAMP))["result"]["replace"]["notes"]
    assert len(notes) == 3
    assert "(old: 1.0, new: 2.0)" in notes[0]
    assert "already there when the backup was made" in notes[1]
    assert "still at the gateway" in notes[2]
    del lamp["softwareRevision"]
    notes = (await setup.check(new=LAMP))["result"]["replace"]["notes"]
    assert "new: unknown" in notes[0]


async def test_an_old_device_that_stays_is_not_taken_over_twice(setup: Setup) -> None:
    """It gets new entities, which must not replace the right ones."""
    setup.gateway.devices.append(_blind(OLD, "Rollo Süd", 25.5, []))
    await setup.hass.config_entries.async_reload(setup.entry.entry_id)
    await setup.check()
    assert (await setup.write())["home"]["moved"]
    await wait_for_entity(setup.hass, "cover", f"{setup.gateway.eurid}_{OLD}")
    home = (await setup.check())["result"]["home"]
    assert home["done"] and not home["kept"]
    entity = setup.registry.entities["cover.bad"]
    assert entity.unique_id == f"{setup.gateway.eurid}_{NEW}"


async def test_the_replacement_is_silent(setup: Setup) -> None:
    """What cannot be read is open; the same replacement writes it later."""
    path = f"/devices/{NEW}/configuration"
    setup.gateway.status[path] = 504
    (first, _) = (await setup.check())["result"]["devices"]
    assert first["open"][0].startswith("Settings cannot be read")
    done = await setup.write()
    assert done["home"]["moved"] and not done["devices"][0]["errors"]
    assert done["devices"][0]["open"]
    # The backup's own list of open parts is for bringing back the same device.
    assert await setup.manager.open_parts.async_all([setup.backup_id]) == {}
    setup.gateway.status.clear()
    (first,) = (await setup.check())["result"]["devices"]
    assert first["changes"] == ["Travel time: 12.0 → 25.5"]
    assert not (await setup.write())["devices"][0]["errors"]


async def test_an_actuator_without_a_repeater(setup: Setup) -> None:
    """There is nothing to set by hand then."""
    (first, *_) = (await setup.check(old=LAMP))["result"]["devices"]
    assert not any("repeater" in line for line in first["manual"])


async def test_nothing_goes_on_without_the_replacement(setup: Setup) -> None:
    """If it was changed after the check, the others and the entities stay."""
    await setup.check()
    setup.device(NEW)["friendlyId"] = "Someone else"
    done = await setup.write()
    assert "Changed since the check." in done["devices"][0]["errors"]
    assert done["devices"][1]["errors"] == [FAILED]
    assert done["home"]["error"] == FAILED and not done["home"]["moved"]
    assert _writes(setup.gateway) == [] and done["undo_id"] is None
    # Each of them says so in the log, below its own name.
    assert setup.manager.job is not None
    assert setup.manager.job["lines"].count(f"  ✗ {FAILED}") == 2
    entity = setup.registry.entities["cover.bad"]
    assert entity.unique_id == f"{setup.gateway.eurid}_{OLD}"


@pytest.mark.parametrize("status", [400, 502])
async def test_nothing_goes_on_if_only_the_name_is_taken(
    setup: Setup, status: int
) -> None:
    """Settings and links that were sent but refused are not on the replacement."""
    await setup.check()
    for part in ("configuration", "linkTables"):
        setup.gateway.status[f"PUT /devices/{NEW}/{part}"] = status
    done = await setup.write()
    assert done["devices"][0]["errors"]
    assert done["devices"][1]["errors"] == [FAILED]
    assert done["home"]["error"] == FAILED and not done["home"]["moved"]
    assert {path.split("/")[2] for _, path in _writes(setup.gateway)} == {NEW}
    entity = setup.registry.entities["cover.bad"]
    assert entity.unique_id == f"{setup.gateway.eurid}_{OLD}"


@pytest.mark.parametrize("refused", ["configuration", "linkTables"])
async def test_it_goes_on_if_a_part_has_arrived(setup: Setup, refused: str) -> None:
    """The rest can be written later: the replacement is in use already."""
    await setup.check()
    setup.gateway.status[f"PUT /devices/{NEW}/{refused}"] = 502
    done = await setup.write()
    assert done["devices"][0]["errors"]
    assert done["home"]["moved"]


@pytest.mark.parametrize("by", ["entities", "link"])
async def test_the_others_follow_later_although_a_setting_is_refused(
    setup: Setup, by: str
) -> None:
    """The second attempt has only this setting left for the replacement."""
    gateway = setup.gateway

    async def refuse(method: str, path: str, body: Any) -> None:
        if (method, path) == ("PUT", f"/devices/{NEW}/configuration"):
            body["configuration"]["parameters"].clear()

    gateway.on_request = refuse
    links = f"GET /devices/{OTHER}/linkTables"
    gateway.status[links] = 504
    await setup.check(entities=by == "entities")
    done = await setup.write()
    assert done["devices"][0]["errors"] and done["devices"][1]["open"]
    del gateway.status[links]
    if by == "entities":
        # Then only these tell that it is in use.
        setup.device(NEW)["linkTables"]["inbound"] = []
        gateway.status[f"PUT /devices/{NEW}/linkTables"] = 502
    await setup.check(entities=by == "entities")
    first, other = (await setup.write())["devices"]
    assert first["errors"] and not other["errors"]
    assert setup.device(OTHER)["linkTables"]["inbound"] == [TO_NEW, NEW_LINK]


async def test_a_replacement_that_is_still_read_in(setup: Setup) -> None:
    """Then the others are not even asked."""
    setup.device(NEW)["operable"] = False
    result = (await setup.check())["result"]
    (first,) = result["devices"]
    assert "still reading in" in first["errors"][0] and result["home"] is None


async def test_entities_can_stay_as_they_are(setup: Setup) -> None:
    """The user can leave Home Assistant alone."""
    assert (await setup.check(entities=False))["result"]["home"] is None
    done = await setup.write()
    assert done["home"] is None and not done["devices"][0]["errors"]
    entity = setup.registry.entities["cover.bad"]
    assert entity.unique_id == f"{setup.gateway.eurid}_{OLD}"
    # Later only the entities are left, and that can be undone as well.
    assert (await setup.check())["result"]["home"]["kept"]
    setup.gateway.requests.clear()
    done = await setup.write()
    assert done["home"]["moved"] and done["undo_id"]
    assert _writes(setup.gateway) == []
    data = setup.manager.store.read(done["undo_id"])
    backup = parse_gateway_backup(data, PASSWORD)
    assert backup["devices"] == [] and undo.home(backup) == (OLD, NEW)
    assert (await setup.undo(done["undo_id"]))["home"]["kept"]
    assert (await setup.write())["home"]["moved"]
    assert setup.registry.entities["cover.bad"].unique_id.endswith(OLD)


async def test_a_link_that_does_not_arrive_is_reported(setup: Setup) -> None:
    """The gateway takes the old link away but drops the new one."""
    await setup.check()

    async def drop(method: str, path: str, body: Any) -> None:
        if method == "PUT" and path == f"/devices/{OTHER}/linkTables":
            body["linkTables"]["inbound"].remove(TO_NEW)

    setup.gateway.on_request = drop
    other = (await setup.write())["devices"][1]
    assert other["changes"] == [] and "Not accepted" in other["errors"][0]


async def test_a_helper_on_the_replacement_stops_the_takeover(setup: Setup) -> None:
    """Home Assistant would delete it together with the entity."""
    own = setup.registry.async_get_entity_id(
        "cover", DOMAIN, f"{setup.gateway.eurid}_{NEW}"
    )
    assert own is not None
    for options in (
        {"entity_id": setup.registry.entities[own].id},
        {"parts": [{"n": 1, "template": f"{{{{ states('{own}') }}}}"}]},
    ):
        helper = _entry("switch_as_x", {}, options)
        with patch.object(
            type(setup.hass.config_entries),
            "async_entries",
            return_value=[helper],
        ):
            plan = replace_home.async_plan(setup.hass, setup.entry, OLD, NEW)
        assert not plan.ready and "“Test”" in plan.blocked[0]
        assert plan.as_dict()["kept"] == []
    helper = _entry("switch_as_x", {}, {"entity_id": f"{own}_2"})
    with patch.object(
        type(setup.hass.config_entries), "async_entries", return_value=[helper]
    ):
        assert replace_home.async_plan(setup.hass, setup.entry, OLD, NEW).ready


async def test_automations_with_the_replacement_are_named(setup: Setup) -> None:
    """Their entity or device is gone afterwards."""
    with (
        patch.object(
            replace_home, "automations_with_entity", return_value=["automation.a"]
        ),
        patch.object(replace_home, "scripts_with_device", return_value=["script.b"]),
    ):
        home = (await setup.check())["result"]["home"]
    assert [line.split()[0] for line in home["manual"]] == ["automation.a", "script.b"]
    assert home["kept"]


async def test_an_old_device_that_home_assistant_does_not_know(setup: Setup) -> None:
    """The values still go to the new device."""
    registry = dr.async_get(setup.hass)
    device_id = setup.registry.entities["cover.bad"].device_id
    assert device_id is not None
    registry.async_remove_device(device_id)
    await setup.hass.async_block_till_done()
    result = (await setup.check())["result"]
    assert "not in Home Assistant" in result["home"]["blocked"][0]
    done = await setup.write()
    assert not done["devices"][0]["errors"] and "moved" not in done["home"]


@pytest.mark.parametrize("failure", ["gone", "refused", "unloaded", "changed"])
async def test_the_takeover_only_runs_for_a_present_device(
    setup: Setup, failure: str
) -> None:
    """Each reason is told and the entities stay."""
    await setup.check(entities=False)
    await setup.write()
    await setup.check()
    path = f"/devices/{NEW}"
    if failure == "gone":
        setup.gateway.responses[path] = {"header": {"httpStatus": 200}}
    elif failure == "refused":
        setup.gateway.status[path] = 500
    elif failure == "changed":
        setup.registry.async_update_entity("cover.bad", new_entity_id="cover.anders")
    coordinator = setup.manager._coordinator
    answers: list[Any] = [coordinator(setup.entry.entry_id), JobError("away")]
    with patch.object(
        setup.manager,
        "_coordinator",
        side_effect=answers if failure == "unloaded" else coordinator,
    ):
        done = await setup.write()
    assert done["home"]["error"] and not done["home"]["moved"]
    assert done["undo_id"] is None
    old_id = f"{setup.gateway.eurid}_{OLD}"
    assert setup.registry.async_get_entity_id("cover", DOMAIN, old_id)


async def test_home_assistant_does_not_unload_or_load(setup: Setup) -> None:
    """Without unloading nothing is changed; a slow start is only named."""
    plan = replace_home.async_plan(setup.hass, setup.entry, OLD, NEW)
    entries = setup.hass.config_entries
    take_over = replace_home.async_take_over
    for answer in (
        {"return_value": False},
        {"side_effect": replace_home.OperationNotAllowed},
    ):
        with patch.object(entries, "async_unload", AsyncMock(**answer)):
            done, error = await take_over(setup.hass, setup.entry, plan)
        assert not done and error is not None and "unloaded" in error
    with patch.object(replace_home, "_check", side_effect=ValueError("taken")):
        assert await take_over(setup.hass, setup.entry, plan) == (False, "taken")
    assert setup.entry.state is ConfigEntryState.LOADED
    # Stopped halfway: something was changed, so an undo has to be offered.
    with patch.object(replace_home, "_move", side_effect=ValueError("half")):
        assert await take_over(setup.hass, setup.entry, plan) == (True, "half")
    assert setup.entry.state is ConfigEntryState.LOADED
    with (
        patch.object(replace_home, "_move", side_effect=KeyError("odd")),
        pytest.raises(KeyError),
    ):
        await take_over(setup.hass, setup.entry, plan)
    await setup.hass.async_block_till_done()
    assert setup.entry.state is ConfigEntryState.LOADED
    with patch.object(
        entries, "async_setup", AsyncMock(side_effect=replace_home.OperationNotAllowed)
    ):
        assert await take_over(setup.hass, setup.entry, plan) == (True, None)
    back = replace_home.async_plan(setup.hass, setup.entry, NEW, OLD, undo=True)
    assert back.ready
    await entries.async_setup(setup.entry.entry_id)
    await wait_until(lambda: setup.entry.state is ConfigEntryState.LOADED)
    with patch.object(entries, "async_setup", AsyncMock(return_value=False)):
        done, error = await take_over(setup.hass, setup.entry, back)
    assert done and error is not None and "keeps trying" in error


async def test_the_old_device_is_gone_while_unloading(setup: Setup) -> None:
    """Then there is nothing to move, and nothing breaks."""
    before = dict(setup.registry.entities.data)
    plan = replace_home.HomePlan("0511A0FF", NEW)
    replace_home._move(setup.hass, setup.entry, plan, {})
    assert dict(setup.registry.entities.data) == before


def test_options_follow_the_device() -> None:
    """Travel times by device, and lists of outputs; the old values win."""
    options = {
        "cover_travel_times": {OLD: {"0": 20.0}, NEW: {"0": 5.0}, OTHER: {"0": 1.0}},
        "find_excluded": [f"{OLD.lower()}_1", NEW, OLD, f"{OLD}F", 5],
        "allow_setting_writes": True,
    }
    assert replace_home._renamed(options, OLD, NEW) == {
        "cover_travel_times": {OTHER: {"0": 1.0}, NEW: {"0": 20.0}},
        "find_excluded": [f"{NEW}_1", NEW, f"{OLD}F", 5],
        "allow_setting_writes": True,
    }


async def test_options_are_moved_with_the_entities(setup: Setup) -> None:
    """A travel time entered for the old blind counts for the new one."""
    options = {**setup.entry.options, "cover_travel_times": {OLD: {"0": 20.0}}}
    setup.hass.config_entries.async_update_entry(setup.entry, options=options)
    await setup.check()
    await setup.write()
    assert setup.entry.options["cover_travel_times"] == {NEW: {"0": 20.0}}


async def test_the_note_moves_with_the_entities(setup: Setup) -> None:
    """Its text stays as it was written, also if it names the old device."""
    text = f"{OLD} behind the cupboard"
    async_set_note(setup.hass, setup.entry, OLD.lower(), text)
    await setup.check()
    done = await setup.write()
    assert device_notes(setup.entry) == {NEW: text}
    await setup.undo(done["undo_id"])
    await setup.write()
    assert device_notes(setup.entry) == {OLD: text}


async def test_a_note_of_the_replacement_comes_back_with_an_undo(setup: Setup) -> None:
    """The note of the old device takes its place meanwhile."""
    async_set_note(setup.hass, setup.entry, OLD, "old")
    async_set_note(setup.hass, setup.entry, NEW, "own")
    manual = (await setup.check())["result"]["home"]["manual"]
    assert any("note of its own" in line for line in manual)
    done = await setup.write()
    assert done["home"]["error"] is None
    assert device_notes(setup.entry) == {NEW: "old"}
    await setup.undo(done["undo_id"])
    await setup.write()
    assert device_notes(setup.entry) == {OLD: "old", NEW: "own"}


async def test_a_note_comes_back_although_the_other_was_deleted(setup: Setup) -> None:
    """The one of the replacement was only put aside."""
    async_set_note(setup.hass, setup.entry, OLD, "old")
    async_set_note(setup.hass, setup.entry, NEW, "own")
    await setup.check()
    done = await setup.write()
    async_set_note(setup.hass, setup.entry, NEW, "")
    await setup.undo(done["undo_id"])
    await setup.write()
    assert device_notes(setup.entry) == {NEW: "own"}


async def test_the_only_note_stays_with_the_replacement(setup: Setup) -> None:
    """It was not taken over, so an undo does not give it to the old device."""
    async_set_note(setup.hass, setup.entry, NEW, "own")
    await setup.check()
    done = await setup.write()
    assert device_notes(setup.entry) == {NEW: "own"}
    await setup.undo(done["undo_id"])
    back = await setup.write()
    assert device_notes(setup.entry) == {NEW: "own"}
    await setup.undo(back["undo_id"])
    await setup.write()
    assert device_notes(setup.entry) == {NEW: "own"}


async def test_an_entity_only_the_replacement_has(setup: Setup) -> None:
    """It moves to the device that stays, and an undo gives it back."""
    target = replace_home._device(setup.hass, setup.entry, NEW)
    source = replace_home._device(setup.hass, setup.entry, OLD)
    assert target is not None and source is not None
    extra = setup.registry.async_get_or_create(
        "sensor",
        DOMAIN,
        f"{setup.gateway.eurid}_{NEW}_extra",
        config_entry=setup.entry,
        device_id=target[0].id,
    )
    await setup.check()
    undo_id = (await setup.write())["undo_id"]
    assert setup.registry.entities[extra.entity_id].device_id == source[0].id
    await setup.undo(undo_id)
    assert (await setup.write())["home"]["moved"]
    assert extra.entity_id not in setup.registry.entities


def test_links_to_the_old_device_lead_to_the_new_one() -> None:
    """Unusual links and those with other values are left to the user."""
    odd = {**TO_OLD, "secret": 1}
    channel = {**TO_OLD, "channel": 1}
    links = [TO_OLD, LINK, "odd", channel, odd]
    left, changes, manual = swap_links(links, OLD.lower(), NEW)
    assert left == [TO_NEW, LINK, "odd", {**channel, "deviceId": NEW}, odd]
    assert len(changes) == 2 and len(manual) == 1
    # There already: the old one only goes.
    left, changes, _ = swap_links([TO_NEW, TO_OLD], OLD, NEW)
    assert left == [TO_NEW]
    assert [line.endswith(": remove") for line in changes.values()] == [True]
    left, changes, manual = swap_links([TO_OLD, TO_OLD], OLD, NEW)
    assert left == [TO_NEW] and len(changes) == 2
    other = {
        **TO_NEW,
        "parameters": [*TO_NEW["parameters"], {"key": "centralOn", "value": True}],
    }
    left, changes, manual = swap_links([other, TO_OLD], OLD, NEW)
    assert left == [other, TO_OLD] and not changes and len(manual) == 1


def test_actuators_that_may_lead_to_the_old_one() -> None:
    """The gateway, the backup and the old device's own links tell them."""
    empty: dict[str, Any] = {"inbound": [], "outbound": [{"deviceId": "X"}]}
    to_old = {"inbound": [TO_OLD], "outbound": []}
    to_partner = {"inbound": [], "outbound": [{"deviceId": "0511A005"}]}
    devices = {
        key: device_object(key, EEP, linkTables=tables)
        for key, tables in {
            OLD: to_partner,
            NEW: to_old,
            OTHER: to_old,
            LAMP: empty,
            "0511A005": empty,
            "0511A006": empty,
        }.items()
    }
    saved_lamp = {**devices[LAMP], "linkTables": to_old}
    saved = saved_devices({"devices": [devices[OLD], saved_lamp]})
    present = {**devices, "0511A007": device_object("0511A007", "A5-04-01")}
    found = replace.linked_actuators(OLD, NEW, saved, present)
    assert found == [OTHER, LAMP, "0511A005"]


@pytest.mark.parametrize("pair", [None, 5, {}, {"old": OLD}, {"old": OLD, "new": "x"}])
def test_a_damaged_undo_moves_no_entities(pair: Any) -> None:
    """Only two device IDs count."""
    assert undo.home({"undo": {"home": pair}}) is None


def test_an_entry_from_another_way_of_setup() -> None:
    """A foreign unique ID is no entity of the device."""
    prefix = f"AABB0011_{OLD}"
    assert replace_home._suffix(None, prefix) is None
    assert replace_home._suffix(f"{prefix}F_x", prefix) is None
    assert replace_home._suffix(f"{prefix.lower()}_ch1", prefix) == "_ch1"


async def test_after_an_undo_the_other_way_round_works(setup: Setup) -> None:
    """Chosen the wrong way round at first: the undo leaves no trace that stops it."""
    await setup.check()
    undo_id = (await setup.write())["undo_id"]
    await setup.undo(undo_id)
    assert (await setup.write())["home"]["moved"]
    own = setup.registry.async_get_entity_id(
        "cover", DOMAIN, f"{setup.gateway.eurid}_{NEW}"
    )
    plan = replace_home.async_plan(setup.hass, setup.entry, NEW, OLD)
    assert plan.ready and not plan.done
    assert own in plan.kept and "cover.bad" in plan.dropped
    # And the first way again does not take the given-back entities for moved ones.
    plan = replace_home.async_plan(setup.hass, setup.entry, OLD, NEW)
    assert plan.ready and "cover.bad" in plan.kept


async def test_an_undo_names_what_only_the_replacement_has(setup: Setup) -> None:
    """Such an entity goes with the undo, so a helper on it stops the undo."""
    target = replace_home._device(setup.hass, setup.entry, NEW)
    assert target is not None
    extra = setup.registry.async_get_or_create(
        "sensor",
        DOMAIN,
        f"{setup.gateway.eurid}_{NEW}_extra",
        config_entry=setup.entry,
        device_id=target[0].id,
    )
    await setup.check()
    await setup.write()
    plan = replace_home.async_plan(setup.hass, setup.entry, NEW, OLD, undo=True)
    assert extra.entity_id in plan.dropped and plan.ready
    helper = _entry("switch_as_x", {}, {"entity_id": extra.id})
    with patch.object(
        type(setup.hass.config_entries), "async_entries", return_value=[helper]
    ):
        plan = replace_home.async_plan(setup.hass, setup.entry, NEW, OLD, undo=True)
    assert not plan.ready and "“Test”" in plan.blocked[0]


def _output(setup: Setup, device: str, suffix: str, name: str) -> er.RegistryEntry:
    found = replace_home._device(setup.hass, setup.entry, device)
    assert found is not None
    return setup.registry.async_get_or_create(
        "switch",
        DOMAIN,
        f"{setup.gateway.eurid}_{device}{suffix}",
        config_entry=setup.entry,
        device_id=found[0].id,
        suggested_object_id=name,
    )


@pytest.mark.parametrize(("before", "now"), [("", "_ch0"), ("_ch0", "")])
async def test_an_output_of_an_earlier_version_is_taken_over(
    setup: Setup, before: str, now: str
) -> None:
    """It gets the ID the replacement uses, else the next start would remove it."""
    old = _output(setup, OLD, before, "kitchen")
    new = _output(setup, NEW, now, "fresh")
    plan = replace_home.async_plan(setup.hass, setup.entry, OLD, NEW)
    assert old.entity_id in plan.kept and new.entity_id in plan.dropped
    replace_home._move(setup.hass, setup.entry, plan, {})
    moved = setup.registry.entities[old.entity_id]
    assert moved.unique_id == f"{setup.gateway.eurid}_{NEW}{now}"
    assert new.entity_id not in setup.registry.entities
    # An undo gives it the ID it had.
    back = replace_home.async_plan(setup.hass, setup.entry, NEW, OLD, undo=True)
    replace_home._move(setup.hass, setup.entry, back, {})
    assert setup.registry.entities[old.entity_id].unique_id == old.unique_id


async def test_an_output_without_a_counterpart_stops_the_takeover(
    setup: Setup,
) -> None:
    """Home Assistant would remove it as obsolete when the gateway is loaded."""
    old = _output(setup, OLD, "_ch3", "kitchen")
    _output(setup, NEW, "_ch0", "fresh")
    plan = replace_home.async_plan(setup.hass, setup.entry, OLD, NEW)
    assert not plan.ready and old.entity_id in plan.blocked[0]
    # Both forms on the old device: none is renamed.
    _output(setup, OLD, "_ch0", "first")
    _output(setup, OLD, "", "plain")
    plan = replace_home.async_plan(setup.hass, setup.entry, OLD, NEW)
    assert len(plan.blocked) == 2


async def test_an_id_that_is_taken_changes_nothing(setup: Setup) -> None:
    """An entry without a gateway can hold the ID an entity would get."""
    plan = replace_home.async_plan(setup.hass, setup.entry, OLD, NEW)
    own = setup.registry.async_get_entity_id(
        "cover", DOMAIN, f"{setup.gateway.eurid}_{NEW}"
    )
    assert own is not None
    setup.registry.async_update_entity(
        own, new_unique_id=f"{setup.gateway.eurid}_{NEW}_x"
    )
    stray = setup.registry.async_get_or_create(
        "cover", DOMAIN, f"{setup.gateway.eurid}_{NEW}"
    )
    done, error = await replace_home.async_take_over(setup.hass, setup.entry, plan)
    assert not done and error is not None and stray.entity_id in error
    assert setup.registry.entities["cover.bad"].unique_id.endswith(OLD)
    assert own in setup.registry.entities


@pytest.mark.parametrize(
    "mark", [None, 5, {}, {"device": OLD}, {"device": 1, "suffix": ""}]
)
async def test_a_damaged_note_is_no_takeover(setup: Setup, mark: Any) -> None:
    """Only a device and the end of an ID count."""
    own = setup.registry.async_get_entity_id(
        "cover", DOMAIN, f"{setup.gateway.eurid}_{NEW}"
    )
    assert own is not None
    setup.registry.async_update_entity_options(own, DOMAIN, {replace_home.MARK: mark})
    assert replace_home._mark(setup.registry.entities[own]) is None
    assert not replace_home.async_plan(setup.hass, setup.entry, OLD, NEW).done


async def test_a_stop_during_the_takeover_keeps_the_undo(setup: Setup) -> None:
    """The entities are moved all the same, so the backup has to say so."""
    await setup.check()
    started = asyncio.Event()
    take_over = replace_home.async_take_over

    async def slow(*args: Any) -> tuple[bool, str | None]:
        started.set()
        await asyncio.sleep(0.05)
        return await take_over(*args)

    with patch.object(replace_home, "async_take_over", slow):
        assert setup.manager.job is not None
        setup.manager.async_gateway_restore(setup.manager.job["id"])
        await started.wait()
        assert setup.manager._task is not None
        setup.manager._task.cancel()
        await _finish(setup.manager)
        await asyncio.sleep(0.2)
        await setup.hass.async_block_till_done()
    assert setup.registry.entities["cover.bad"].unique_id.endswith(NEW)
    (undo_id,) = [
        b["id"] for b in (await setup.manager.async_info())["backups"] if b["safety"]
    ]
    backup = parse_gateway_backup(setup.manager.store.read(undo_id), PASSWORD)
    assert undo.home(backup) == (OLD, NEW)


async def test_old_and_new_were_linked_with_each_other(setup: Setup) -> None:
    """The replacement does not become its own partner; the rest is named."""
    lamp = setup.device(LAMP)
    lamp["linkTables"]["inbound"].append({**TO_OLD})
    setup.gateway.devices.insert(
        0, _blind(OLD, "Rollo Süd", 25.5, [LINK, {**TO_OLD, "deviceId": LAMP}])
    )
    setup.manager.async_gateway_create(setup.entry.entry_id, PASSWORD, radio=False)
    setup.backup_id = (await _finish(setup.manager))["result"]["backup_id"]
    del setup.gateway.devices[0]
    (first, *_) = (await setup.check(new=LAMP))["result"]["devices"]
    assert not any(LAMP in line for line in first["changes"])
    assert [line.split(".")[0] for line in first["manual"][-2:]] == [
        "The old device was linked with the replacement itself",
        "The replacement is still linked with the old device",
    ]
    await setup.write()
    inbound = setup.device(LAMP)["linkTables"]["inbound"]
    assert not any(link["deviceId"] == LAMP for link in inbound)


async def test_an_undo_with_the_old_device_still_there(setup: Setup) -> None:
    """Trying it out with two working actuators ends where it began."""
    setup.gateway.devices.append(_blind(OLD, "Rollo Süd", 25.5, [LINK]))
    await setup.hass.config_entries.async_reload(setup.entry.entry_id)
    await setup.hass.async_block_till_done()
    before = json.loads(json.dumps(setup.gateway.devices))
    entry = setup.registry.entities["cover.bad"]
    fresh = setup.registry.async_get_entity_id(
        "cover", DOMAIN, f"{setup.gateway.eurid}_{NEW}"
    )
    assert fresh is not None
    # What the user has set for the replacement itself comes back as well.
    area = ar.async_get(setup.hass).async_create("Keller")
    await lr.async_load(setup.hass)
    label = lr.async_get(setup.hass).async_create("Test")
    setup.registry.async_update_entity(fresh, name="Meins", area_id=area.id)
    own = setup.registry.entities[fresh].device_id
    assert own is not None
    dr.async_get(setup.hass).async_update_device(
        own, area_id=area.id, name_by_user="Mein Gerät", labels={label.label_id}
    )
    await setup.check()
    undo_id = (await setup.write())["undo_id"]
    # The old one is found again and gets entities of its own.
    second = await wait_for_entity(setup.hass, "cover", f"{setup.gateway.eurid}_{OLD}")
    assert second != "cover.bad"
    plan = await setup.undo(undo_id)
    assert second in plan["home"]["dropped"]
    back = await setup.write()
    assert back["home"]["moved"] and not any(d["errors"] for d in back["devices"])
    await wait_for_entity(setup.hass, "cover", f"{setup.gateway.eurid}_{NEW}")
    now = setup.registry.entities["cover.bad"]
    assert (now.id, now.unique_id, now.device_id) == (
        entry.id,
        entry.unique_id,
        entry.device_id,
    )
    assert fresh in setup.registry.entities and second not in setup.registry.entities
    # All but the link of a list that would be empty without it.
    (link,) = setup.device(NEW)["linkTables"]["inbound"]
    assert link == LINK
    setup.device(NEW)["linkTables"]["inbound"] = []
    after = json.loads(json.dumps(setup.gateway.devices))
    for device in (*before, *after):
        device["linkTables"]["inbound"].sort(key=str)
    assert after == before
    again = setup.registry.entities[fresh]
    assert (again.name, again.area_id) == ("Meins", area.id)
    device = dr.async_get(setup.hass).async_get(again.device_id or "")
    assert device is not None
    assert (device.area_id, device.name_by_user) == (area.id, "Mein Gerät")
    assert device.labels == {label.label_id}


async def test_a_damaged_place_is_left_out(setup: Setup) -> None:
    """Only an area and labels that still exist are set again."""
    await lr.async_load(setup.hass)
    before = len(dr.async_get(setup.hass).devices)
    for place in (None, {"area": "gone", "name": 5, "labels": ["gone"]}):
        setup.registry.async_update_entity_options(
            "cover.bad", DOMAIN, {replace_home.MARK: {"place": place}}
        )
        entity = setup.registry.entities["cover.bad"]
        replace_home._place_again(
            setup.hass, setup.entry, "0511A0FF", {("cover", ""): entity}
        )
    assert len(dr.async_get(setup.hass).devices) == before


async def test_a_name_that_is_taken_is_named_before(setup: Setup) -> None:
    """The gateway allows each name only once: it follows when the old one is gone."""
    setup.gateway.devices.append(_blind(OLD, "Rollo Süd", 25.5, [LINK]))
    first = (await setup.check())["result"]["devices"][0]
    assert not any(line.startswith("Name") for line in first["changes"])
    assert "still belongs to the old device" in first["manual"][0]
    done = await setup.write()
    assert not any(d["errors"] for d in done["devices"])
    assert first["manual"][0] in done["devices"][0]["manual"]
    assert setup.device(NEW)["friendlyId"] == "Neu"
    assert done["home"]["moved"] is True

    setup.gateway.devices.pop()
    again = (await setup.check())["result"]
    assert again["devices"][0]["changes"] == ["Name: Neu → Rollo Süd"]
    assert again["home"]["done"] is True
    last = await setup.write()
    assert not any(d["errors"] for d in last["devices"])
    assert setup.device(NEW)["friendlyId"] == "Rollo Süd"


async def test_a_name_that_another_device_has(setup: Setup) -> None:
    """The device that has the name by now is named."""
    setup.device(LAMP)["friendlyId"] = "Rollo Süd"
    first = (await setup.check())["result"]["devices"][0]
    assert not any(line.startswith("Name") for line in first["changes"])
    assert f"belongs to Rollo Süd, {LAMP}" in first["manual"][0]


async def test_the_log_marks_the_takeover(setup: Setup) -> None:
    """The page makes a section of it, green only once it has worked."""
    kept = "entity IDs stay as they are"
    lines = (await setup.check())["lines"]
    start = lines.index("Home Assistant")
    assert kept in lines[start + 1] and "✓" not in lines[start + 1]
    done = await setup.write()
    assert setup.manager.job is not None
    assert setup.manager.job["lines"][-2] == (
        "The entities in Home Assistant are taken over."
    )
    last = setup.manager.job["lines"][-1]
    assert last.startswith("  ✓ ") and kept in last
    lines = (await setup.check())["lines"]
    assert lines[-2:] == ["Home Assistant", "  ✓ The entities were already taken over."]
    # An undo has the same section, and says what went wrong.
    await setup.undo(done["undo_id"])
    assert setup.manager.job["lines"][-2] == "Home Assistant"
    with patch.object(
        replace_home, "async_take_over", AsyncMock(return_value=(True, "Half."))
    ):
        await setup.write()
    assert setup.manager.job["lines"][-1] == "  ✗ Half."
    assert not any(kept in line for line in setup.manager.job["lines"])


async def test_the_log_says_why_entities_stay(setup: Setup) -> None:
    """What stops the takeover is marked as well."""
    home = replace_home.HomePlan(OLD, NEW, kept=["cover.bad"], blocked=["A helper."])
    with patch.object(replace_home, "async_plan", return_value=home):
        lines = (await setup.check())["lines"]
    assert lines[-2:] == ["Home Assistant", "  ✗ A helper."]


async def test_an_uploaded_undo_moves_no_entities(setup: Setup) -> None:
    """Only the name of a file that was made here tells an undo."""
    await setup.check()
    done = await setup.write()
    data = setup.manager.store.read(done["undo_id"])
    with patch.object(setup.manager.store, "read", return_value=data):
        setup.manager.async_gateway_check(
            setup.entry.entry_id, "gateway-20261224-120000", PASSWORD, [NEW]
        )
        assert setup.manager.job is not None
        await wait_until(lambda: setup.manager.job["state"] != "running")
    assert setup.manager.job["state"] == "done", setup.manager.job["error"]
    assert setup.manager.job["result"]["home"] is None


async def test_a_replacement_that_does_not_answer_is_not_put_in_place(
    setup: Setup,
) -> None:
    """Else the old device would lose its entities for one that has nothing."""
    for part in ("configuration", "linkTables"):
        setup.gateway.status[f"/devices/{NEW}/{part}"] = 504
    await setup.check()
    done = await setup.write()
    assert not done["home"]["moved"]


async def test_a_link_of_a_partner_that_is_gone_is_named(setup: Setup) -> None:
    setup.device(OTHER)["linkTables"]["inbound"] = [NEW_LINK]
    job = await setup.check()
    assert any("Rollo Nord" in str(device) for device in job["result"]["devices"])
