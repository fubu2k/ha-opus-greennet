"""Replacing a dimmer that is no longer made with its successor."""

from __future__ import annotations

import json
from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from custom_components.opus_greennet.config_backup import replace
from custom_components.opus_greennet.config_backup.gateway_restore import swap_links
from custom_components.opus_greennet.config_backup.manager import BackupManager
from tests.fake_gateway import FakeGateway, device_object
from tests.ha_helpers import setup_bridge, wait_for_entity
from tests.test_backup_replace import Setup
from tests.test_config_backup import LINK, PASSWORD, ROOT, _finish, _writes

OLD, NEW, OTHER = "0511B001", "0511B002", "0511B003"
# Two old dimmers that switch each other: the same entry on both sides.
CROSSED = {"deviceId": "0511B009", "eep": "F6-03-01"}
OLD_PRODUCT, NEW_PRODUCT = "004000000003", "00400000001E"
DIMMER, OWN_OLD, OWN_NEW = "D2-01-03", "F6-03-01", "F6-02-01"
ROCKER = [{"key": "rocker", "value": "A0AI"}]
FROM_OWN_ROCKER = {"deviceId": OLD, "eep": OWN_OLD, "parameters": ROCKER}
FROM_OUTPUT = {"deviceId": OLD, "eep": DIMMER}
# The rocker of another old dimmer switches the replaced one.
TO_OLD = {"deviceId": OLD, "eep": OWN_OLD}
# A wall switch of its own, which happens to use the profile of the old rocker.
FROM_WALL = {"deviceId": "FEF00009", "eep": OWN_OLD, "parameters": ROCKER}


def _dimmer(
    device_id: str,
    name: str,
    product: str,
    rocker: str,
    settings: dict[str, Any],
    inbound: list[Any],
    outbound: tuple[Any, ...] = (),
) -> dict[str, Any]:
    device = device_object(device_id, DIMMER, friendly_id=name)
    return {
        **device,
        "eeps": [*device["eeps"], {**device["eeps"][0], "eep": rocker}],
        "productId": product,
        "softwareRevision": "1.0",
        "repeaterState": "off",
        "configuration": {
            "parameters": [
                {"key": k, "value": v, "unit": "s"} for k, v in settings.items()
            ]
        },
        "linkTables": {"inbound": inbound, "outbound": [*outbound]},
    }


def _new(product: str = NEW_PRODUCT) -> dict[str, Any]:
    settings = {"rampingTimeRocker1": 2.0, "dimmerMode": "auto"}
    return _dimmer(NEW, "Neu", product, OWN_NEW, settings, [])


@pytest.fixture
async def setup(hass: HomeAssistant, gateway: FakeGateway) -> Setup:
    """Back up an old dimmer and another actuator; then the successor is there."""
    settings = {"rampingTime": 1.5, "shortPress": 0.03, "longPress": 0.5}
    gateway.devices = [
        _dimmer(
            OLD,
            "Licht Flur",
            OLD_PRODUCT,
            OWN_OLD,
            settings,
            [LINK, FROM_OWN_ROCKER, FROM_WALL, CROSSED],
            (CROSSED,),
        ),
        device_object(
            OTHER,
            "D2-01-01",
            friendly_id="Licht Bad",
            linkTables={
                "inbound": [FROM_OWN_ROCKER, FROM_OUTPUT],
                "outbound": [TO_OLD],
            },
        ),
    ]
    for device_id, name in ((OLD, "d2_01_03"), (NEW, "d2_01_03_fw1_21_34")):
        file = ROOT / f"tests/fixtures/parameters_{name}.json"
        gateway.responses[f"/devices/{device_id}/parameters"] = json.loads(
            file.read_text()
        )
    for component in ("automation", "script"):
        assert await async_setup_component(hass, component, {})
    entry = await setup_bridge(hass, gateway)
    light = await wait_for_entity(hass, "light", f"{gateway.eurid}_{OLD}")
    manager = BackupManager(hass)
    manager.async_gateway_create(entry.entry_id, PASSWORD, radio=False)
    job = await _finish(manager)
    assert job["state"] == "done", job
    gateway.devices = [gateway.devices[1], _new()]
    await hass.config_entries.async_reload(entry.entry_id)
    await wait_for_entity(hass, "light", f"{gateway.eurid}_{NEW}")
    gateway.requests.clear()
    return Setup(hass, gateway, manager, entry, job["result"]["backup_id"], light)


async def test_a_dimmer_is_replaced_with_its_successor(setup: Setup) -> None:
    """Name, links and entities go over; settings and the own rocker are named."""
    before = json.loads(json.dumps(setup.device(NEW)["configuration"]))
    entity = setup.registry.entities[setup.entity_id]
    job = await setup.check(old=OLD, new=NEW)
    assert job["state"] == "done", job
    result = job["result"]
    assert "successor model" in " ".join(result["replace"]["notes"])
    assert "different firmware" not in " ".join(result["replace"]["notes"])
    first, other = result["devices"]
    assert first["changes"][0] == "Name: Neu → Licht Flur"
    assert len(first["changes"]) == 4 and not first["errors"]
    old = [line for line in first["manual"] if line.startswith("The old device had")]
    assert len(old) == 3 and "= 1.5 s" in old[0]
    assert any("rocker at the old device" in line for line in first["manual"])
    assert len(other["changes"]) == 2 and DIMMER in other["changes"][0]
    assert len(other["manual"]) == 1 and OWN_OLD in other["manual"][0]
    assert "no counterpart" in " ".join(result["home"]["manual"])
    assert _writes(setup.gateway) == []

    done = await setup.write()
    assert [d["errors"] for d in done["devices"]] == [[], []]
    assert done["home"]["moved"] is True and done["home"]["error"] is None
    new = setup.device(NEW)
    assert new["friendlyId"] == "Licht Flur"
    assert new["configuration"] == before
    assert new["linkTables"]["inbound"] == [LINK, FROM_WALL, CROSSED]
    assert new["linkTables"]["outbound"] == []
    tables = setup.device(OTHER)["linkTables"]
    assert tables["outbound"] == [{**TO_OLD, "deviceId": NEW}]
    links = tables["inbound"]
    assert FROM_OWN_ROCKER in links and {**FROM_OUTPUT, "deviceId": NEW} in links
    assert FROM_OUTPUT not in links
    moved = setup.registry.entities[setup.entity_id]
    assert (moved.id, moved.unique_id) == (
        entity.id,
        f"{setup.gateway.eurid}_{NEW}",
    )

    await setup.undo(done["undo_id"])
    back = await setup.write()
    assert not any(d["errors"] for d in back["devices"])
    assert setup.device(NEW)["friendlyId"] == "Neu"
    # An empty list is never written, so the links stay and are named.
    assert setup.device(NEW)["linkTables"]["inbound"] == [LINK, FROM_WALL, CROSSED]
    left = [line for d in back["devices"] for line in d["manual"]]
    assert sum("remove it by hand" in line for line in left) == 3
    assert FROM_OUTPUT in setup.device(OTHER)["linkTables"]["inbound"]
    assert setup.registry.entities[setup.entity_id].unique_id.endswith(OLD)


async def test_the_list_marks_the_successor(setup: Setup) -> None:
    """One of the same type comes first."""
    same = _dimmer("0511B004", "Gleich", OLD_PRODUCT, OWN_OLD, {}, [])
    setup.gateway.devices.append(same)
    found = await replace.async_candidates(
        setup.manager, setup.entry.entry_id, setup.backup_id, PASSWORD, OLD
    )
    assert [(item["id"], item["successor"]) for item in found] == [
        ("0511B004", False),
        (NEW, True),
    ]


def test_a_successor_that_was_there_before() -> None:
    """Nothing is said about settings being overwritten."""
    notes = replace._notes({}, {}, new_known=True, old_present=False, successor=True)
    assert "name is overwritten, its links stay" in notes[1]
    assert not any("settings are overwritten" in note for note in notes)


@pytest.mark.parametrize(
    ("old", "new", "follows"),
    [
        (OLD_PRODUCT, NEW_PRODUCT, True),
        (OLD_PRODUCT, "00400000001b", True),
        (NEW_PRODUCT, OLD_PRODUCT, False),
        (OLD_PRODUCT, "004000000099", False),
        (OLD_PRODUCT, None, False),
        (None, NEW_PRODUCT, False),
    ],
)
def test_only_listed_products_follow(
    old: str | None, new: str | None, follows: bool
) -> None:
    """The list is fixed, and both have to be dimmers of the same profile."""
    eeps = [{"eep": DIMMER}]
    one, other = {"eeps": eeps, "productId": old}, {"eeps": eeps, "productId": new}
    assert replace.is_successor(one, other) is follows
    assert not replace.is_successor(one, {**other, "eeps": [{"eep": "D2-01-01"}]})


def test_links_with_a_profile_the_new_one_lacks_stay() -> None:
    """They are left to the user instead of being rewritten blindly."""
    links = [FROM_OWN_ROCKER, FROM_OUTPUT]
    left, changes, manual = swap_links(links, OLD, NEW, not_with=frozenset({OWN_OLD}))
    assert left == [FROM_OWN_ROCKER, {**FROM_OUTPUT, "deviceId": NEW}]
    assert len(changes) == len(manual) == 1
