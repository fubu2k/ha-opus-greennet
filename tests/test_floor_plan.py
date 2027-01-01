"""Floor plans: kept in Home Assistant, only for administrators."""

from __future__ import annotations

import base64
import json
import re
import shutil
import stat
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest
from homeassistant.auth.models import User
from homeassistant.config_entries import ConfigEntry, ConfigEntryDisabler
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.storage import Store

from custom_components.opus_greennet import async_remove_config_entry_device, repairs
from custom_components.opus_greennet.alarm_outputs import (
    alarm_outputs,
    async_forget_alarms,
)
from custom_components.opus_greennet.config_backup.client import InternalClient
from custom_components.opus_greennet.config_backup.emergency_sheet import floor_plans
from custom_components.opus_greennet.config_backup.ha_engine import HAError
from custom_components.opus_greennet.const import (
    CONF_ALLOW_SETTING_WRITES,
    DOMAIN,
    EEP_MAPPINGS,
)
from custom_components.opus_greennet.enocean_device import (
    EnOceanDevice,
    LinkedDevice,
    LinkTables,
)
from custom_components.opus_greennet.find_actuator import ActuatorFinder
from custom_components.opus_greennet.floor_plan import (
    COMMAND,
    PAGE_FILES,
    PANEL_FILE,
    READER_FILES,
    async_setup_floor_plan,
    heating,
    store,
    symbols,
)
from custom_components.opus_greennet.link_plan.plan import async_unknown_key
from custom_components.opus_greennet.repeater_trial import DATA_REPEATER_TRIAL
from tests.fake_gateway import EURID, FakeGateway, device_object
from tests.ha_helpers import setup_bridge
from tests.test_system_check import admin, page  # noqa: F401

DEVICE = "0581AB01"
OTHER = "0581AB02"
JPEG = base64.b64encode(store.JPEG_START + b"picture").decode()
PICTURE = {"data": JPEG, "width": 800, "height": 600}


def page_text() -> str:
    """The page as the browser gets it: its parts first, then the page itself."""
    files = (*PAGE_FILES, PANEL_FILE)
    return "".join(file.read_text(encoding="utf-8") for file in files)


@pytest.fixture
async def entry(hass: HomeAssistant, gateway: FakeGateway, admin: User) -> Any:  # noqa: F811
    gateway.devices = [
        device_object(DEVICE, "D2-01-01", friendly_id="Dose", dbm=-60),
        device_object(OTHER, "D2-01-01", friendly_id="Licht", dbm=-84),
    ]
    return await setup_bridge(hass, gateway)


@pytest.fixture
async def ask(entry: Any, page: Any) -> Any:  # noqa: F811
    """Send a command about the gateway as an administrator."""
    async with page() as call:

        async def send(command: str, /, **fields: Any) -> Any:
            if command != "get":
                fields = {"entry_id": entry.entry_id, **fields}
            answer = await call(type=f"{COMMAND}/{command}", **fields)
            return answer["result"] if answer["success"] else answer["error"]["code"]

        yield send


def _files(hass: HomeAssistant) -> list[Path]:
    return sorted(Path(hass.config.path(".storage")).glob("*floor_plan*"))


async def _floors(ask: Any) -> Any:
    floors = (await ask("get"))["gateways"][0]["floors"]
    # What the page sends back has tests of its own.
    return floors and [
        {key: value for key, value in floor.items() if key != "revisions"}
        for floor in floors
    ]


async def test_a_floor_with_a_picture_and_devices(
    hass: HomeAssistant,
    gateway: FakeGateway,
    entry: Any,
    ask: Any,
    caplog: pytest.LogCaptureFixture,
) -> None:
    gateway.requests.clear()
    assert await _floors(ask) == []
    saved = await ask("save_floor", name="  Ground\n floor ")
    assert saved["name"] == "Ground floor"
    floor = saved["floor_id"]
    image = (await ask("set_image", floor_id=floor, image=PICTURE))["image"]
    assert (image["width"], image["height"]) == (800, 600)
    await ask("place", floor_id=floor, device_id=DEVICE.lower(), at=[0.123456, 1])
    await ask("place", floor_id=floor, device_id="gateway", at=[0, 0])

    # It is still there after a restart.
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert await _floors(ask) == [
        {
            "id": floor,
            "name": "Ground floor",
            "unit": "",
            "image": image,
            "ratio": 1.3333,
            "image_hidden": False,
            "rooms": [],
            "places": {DEVICE: [0.1235, 1.0], "gateway": [0.0, 0.0]},
        }
    ]
    assert await ask("image", image_id=image["id"]) == {"data": JPEG}

    # Only the owner of the files can read them, and no name tells the gateway.
    files = _files(hass)
    assert len(files) == 2
    assert all(stat.S_IMODE(file.stat().st_mode) == 0o600 for file in files)
    assert not any(EURID.lower() in file.name.lower() for file in files)
    assert JPEG not in caplog.text
    # Nothing was written to the gateway.
    assert {method for method, _, _ in gateway.requests} == {"GET"}

    # A new picture replaces the old one, the places stay.
    newer = (await ask("set_image", floor_id=floor, image=PICTURE))["image"]
    assert newer["id"] != image["id"]
    assert await ask("image", image_id=image["id"]) == "not_found"
    assert (await _floors(ask))[0]["places"]
    answer = await ask("set_image", floor_id=floor, image=None)
    assert answer["image"] is None
    assert len(_files(hass)) == 1
    assert (await _floors(ask))[0]["image"] is None

    assert (await ask("save_floor", floor_id=floor, name="Cellar"))["floor_id"] == floor
    assert (await _floors(ask))[0]["name"] == "Cellar"


async def test_a_wall_switch_that_only_links_name_gets_a_place(
    hass: HomeAssistant, gateway: FakeGateway, entry: Any, ask: Any
) -> None:
    """Its address may be another gateway's, so the page only gets a random key."""
    known = entry.runtime_data.coordinator.devices
    switch, stranger = "FEF0AA01", "FEF0AA02"
    known[DEVICE].link_tables = LinkTables(
        inbound=(
            LinkedDevice(device_id=switch, eep="F6-02-01"),
            LinkedDevice(device_id=OTHER.lower(), eep="D2-01-01"),
        )
    )
    coordinator = entry.runtime_data.coordinator
    assert store.placeable(coordinator) == {DEVICE, OTHER, f"radio:{switch}"}

    key = async_unknown_key(hass, switch)
    floor = (await ask("save_floor", name="A"))["floor_id"]
    place = {"floor_id": floor, "at": [0.2, 0.3]}
    assert await ask("place", device_id=key.upper(), **place) is None
    answer = await ask("get")
    assert answer["gateways"][0]["floors"][0]["places"] == {key.upper(): [0.2, 0.3]}
    assert switch not in json.dumps(answer)
    # The page cannot name an address itself, nor a key that nobody gave out.
    for wrong in (f"radio:{switch}", f"radio:{stranger}", "unknown-0123456789abcdef"):
        assert await ask("place", device_id=wrong, **place) == "not_found"
    # The file goes to other people, the backup does not.
    assert (await ask("export"))["floors"][0]["places"] == {}
    (saved,) = await store.async_export(hass, entry.entry_id)
    assert saved["places"] == {f"radio:{switch}": [0.2, 0.3]}
    # The page says that it is not in there, and it stays when the plan comes back.
    file = await ask("export")
    assert file["left_out"] == 1
    again = await ask("import_floor", floor=file["floors"][0], replace=True)
    assert again == {"floor_id": floor, **NOBODY}
    assert (await _floors(ask))[0]["places"] == {key.upper(): [0.2, 0.3]}

    # The gateway lists it by now: the place is the device's.
    known[switch] = known[DEVICE]
    assert (await _floors(ask))[0]["places"] == {switch: [0.2, 0.3]}
    (saved,) = await store.async_export(hass, entry.entry_id)
    assert saved["places"] == {switch: [0.2, 0.3]}
    # Neither way of loading a plan gives it a second place.
    second: Any = {**saved, "name": "B"}
    for move, places in (
        (False, [{switch: [0.2, 0.3]}, {}]),
        (True, [{}, {switch: [0.2, 0.3]}]),
    ):
        await store.async_import(
            hass,
            entry.entry_id,
            second,
            replace=True,
            known=lambda device: device == switch,
            move=move,
        )
        assert [f["places"] for f in await _floors(ask)] == places
    await ask("remove_floor", floor_id=(await _floors(ask))[1]["id"])
    await ask("place", device_id=switch, floor_id=floor, at=[0.5, 0.5])
    (saved,) = await store.async_export(hass, entry.entry_id)
    assert saved["places"] == {switch: [0.5, 0.5]}
    del known[switch]

    # Nobody names it any more: it stays, but is not shown.
    await ask("place", device_id=key, floor_id=floor, at=[0.2, 0.3])
    known[DEVICE].link_tables = LinkTables()
    assert (await _floors(ask))[0]["places"] == {}


async def test_rooms_have_any_shape(ask: Any) -> None:
    floor = (await ask("save_floor", name="A"))["floor_id"]
    fields = {"floor_id": floor, "image_hidden": False}
    corners = [[0.4, 0.1], [0.9, 0.1, 0.05], [0.9, 0.9], [0.6, 0.9], [0.6, 0.5]]
    # The box is made from the corners, whatever was sent.
    room = {"name": "Living room", "box": [0, 0, 1, 1], "corners": corners}
    await ask("set_rooms", rooms=[room], **fields)
    [saved] = await _floors(ask)
    assert saved["rooms"] == [{**room, "box": [0.4, 0.1, 0.9, 0.9]}]
    assert (await ask("export"))["floors"][0]["rooms"] == saved["rooms"]
    # The other way round, from a file somebody wrote.
    await ask("set_rooms", rooms=[{**room, "corners": corners[::-1]}], **fields)
    assert (await _floors(ask))[0]["rooms"] == saved["rooms"]
    for bad in (
        "x",
        corners[:2],
        [*corners, "x"],
        [*corners, [0.5]],
        [*corners, [0.5, 1.1]],
        [*corners, [0.5, 0.5, -0.1]],
        [*corners, [0.5, 0.5, 0.1, 0.1]],
        [[0.1, 0.1], [0.1, 0.5], [0.1, 0.9]],
        [[0.1, 0.1], [0.5, 0.1], [0.9, 0.1]],
        [[0.5, 0.5]] * (store.MAX_CORNERS + 1),
    ):
        rooms = [{**room, "corners": bad}]
        assert await ask("set_rooms", rooms=rooms, **fields) == "bad_room"
    assert await _floors(ask) == [saved]


async def test_the_signs_of_an_electrical_plan_wait_for_their_devices(
    ask: Any,
) -> None:
    floor = (await ask("save_floor", name="A"))["floor_id"]
    assert "signs" not in (await _floors(ask))[0]
    signs = [
        {"kind": "light", "at": [0.5, 0.25]},
        {"kind": "smoke", "at": [0.1, 0.9]},
    ]
    await ask("set_signs", floor_id=floor, signs=signs)
    assert (await _floors(ask))[0]["signs"] == signs
    for bad in (
        "x",
        ["x"],
        [{"kind": "siren", "at": [0.5, 0.5]}],
        [{"kind": ["light"], "at": [0.5, 0.5]}],
        [{"kind": "light", "at": [0.5, 1.1]}],
        [{"kind": "light"}],
        signs * store.MAX_SIGNS,
    ):
        assert await ask("set_signs", floor_id=floor, signs=bad) == "bad_sign"
    assert await ask("set_signs", floor_id="0" * 32, signs=signs) == "not_found"
    # They go along with a file and come back.
    saved = (await ask("export"))["floors"]
    assert saved[0]["signs"] == signs
    await ask("remove_floor", floor_id=floor)
    await ask("import_floor", floor=saved[0], replace=False)
    assert (await _floors(ask))[0]["signs"] == signs
    [again] = await _floors(ask)
    await ask("set_signs", floor_id=again["id"], signs=[])
    assert "signs" not in (await _floors(ask))[0]


async def test_a_picture_that_lies_on_its_side_is_turned_with_all_on_it(
    ask: Any,
) -> None:
    """A plan that was scanned sideways: one tap, and nothing has to be redone."""
    floor = (await ask("save_floor", name="A"))["floor_id"]
    await ask("set_image", floor_id=floor, image=PICTURE)
    rooms = [
        {"name": "Bath", "box": [0.1, 0.2, 0.4, 0.5]},
        {
            "name": "Hall",
            "box": [0.4, 0.2, 0.9, 0.8],
            "corners": [[0.4, 0.2, 0.06], [0.9, 0.2], [0.9, 0.8], [0.4, 0.8]],
        },
    ]
    await ask("set_rooms", floor_id=floor, rooms=rooms, image_hidden=True)
    await ask("place", floor_id=floor, device_id=DEVICE, at=[0.2, 0.3])
    await ask("set_signs", floor_id=floor, signs=[{"kind": "light", "at": [0.5, 0.25]}])
    window = {"kind": "window", "at": [0.5, 0.2], "wide": 0.12}
    await ask("set_openings", floor_id=floor, openings=[window])

    upright = {**PICTURE, "width": 600, "height": 800}
    answer = await ask("set_image", floor_id=floor, image=upright, turned=True)
    assert (answer["image"]["width"], answer["image"]["height"]) == (600, 800)
    [turned] = await _floors(ask)
    assert turned["ratio"] == 0.75
    # Who looked at the rooms alone still does.
    assert turned["image_hidden"] is True
    assert turned["rooms"][0] == {"name": "Bath", "box": [0.5, 0.1, 0.8, 0.4]}
    assert turned["rooms"][1]["box"] == [0.2, 0.4, 0.8, 0.9]
    # The curve is a share of the height, which was the width before.
    assert turned["rooms"][1]["corners"] == [
        [0.8, 0.4, 0.045],
        [0.8, 0.9],
        [0.2, 0.9],
        [0.2, 0.4],
    ]
    assert turned["places"] == {DEVICE: [0.7, 0.2]}
    assert turned["signs"] == [{"kind": "light", "at": [0.75, 0.5]}]
    assert turned["openings"] == [{"kind": "window", "at": [0.8, 0.5], "wide": 0.09}]

    # To the left it is three quarters, and then it is as it was.
    await ask("set_image", floor_id=floor, image=PICTURE, turned=3)
    assert await ask("set_image", floor_id=floor, image=PICTURE, turned=4) == (
        "invalid_format"
    )
    [back] = await _floors(ask)
    assert back["rooms"] == rooms
    assert back["places"] == {DEVICE: [0.2, 0.3]}
    assert back["openings"] == [window]

    # A floor without a picture turns as well, but a picture does not come or go.
    assert await ask("set_image", floor_id=floor, image=None, turned=True) == "no_image"
    await ask("set_image", floor_id=floor, image=None)
    assert await ask("set_image", floor_id=floor, image=PICTURE, turned=True) == (
        "no_image"
    )
    await ask("set_image", floor_id=floor, image=None, turned=True)
    [bare] = await _floors(ask)
    assert bare["ratio"] == 0.75
    assert bare["rooms"][0]["box"] == [0.5, 0.1, 0.8, 0.4]


async def test_windows_and_doors_are_kept(ask: Any) -> None:
    floor = (await ask("save_floor", name="A"))["floor_id"]
    openings = [
        {"kind": "window", "at": [0.5, 0.1], "wide": 0.12},
        {"kind": "door", "at": [0.1, 0.5], "wide": 0.08},
        {"kind": "blind", "at": [0.9, 0.5], "wide": 1.0},
        # A roof window lies over its room.
        {"kind": "roof", "at": [0.4, 0.3], "wide": 0.1},
        {"kind": "roof_blind", "at": [0.6, 0.3], "wide": 0.1},
    ]
    await ask("set_openings", floor_id=floor, openings=openings)
    assert (await _floors(ask))[0]["openings"] == openings
    window = openings[0]
    for bad in (
        "x",
        ["x"],
        [{**window, "kind": "gate"}],
        [{**window, "kind": ["door"]}],
        [{**window, "at": [0.5, 1.1]}],
        [{**window, "wide": 0}],
        [{**window, "wide": 1.1}],
        [{**window, "wide": True}],
        [{**window, "wide": "1"}],
        [{"kind": "door", "at": [0.5, 0.5]}],
        openings * store.MAX_OPENINGS,
    ):
        answer = await ask("set_openings", floor_id=floor, openings=bad)
        assert answer == "bad_opening"
    assert (
        await ask("set_openings", floor_id="0" * 32, openings=openings) == "not_found"
    )
    # They go along with a file and come back.
    saved = (await ask("export"))["floors"]
    assert saved[0]["openings"] == openings
    await ask("remove_floor", floor_id=floor)
    await ask("import_floor", floor=saved[0], replace=False)
    [again] = await _floors(ask)
    assert again["openings"] == openings
    await ask("set_openings", floor_id=again["id"], openings=[])
    assert "openings" not in (await _floors(ask))[0]


async def test_rooms_are_drawn(ask: Any) -> None:
    floor = (await ask("save_floor", name="A"))["floor_id"]
    rooms = [
        {"name": " Living  room", "box": [0, 0.1, 0.5, 0.60004]},
        # The second part of an L has the same name.
        {"name": "Living room", "box": [0.5, 0.1, 1, 0.3]},
        {"name": "", "box": [0, 0.6, 0.5, 1]},
    ]
    fields = {"floor_id": floor, "image_hidden": True}
    await ask("set_rooms", rooms=rooms, **fields)
    [saved] = await _floors(ask)
    assert saved["image_hidden"] is True
    assert saved["rooms"] == [
        {"name": "Living room", "box": [0.0, 0.1, 0.5, 0.6]},
        {"name": "Living room", "box": [0.5, 0.1, 1.0, 0.3]},
        {"name": "", "box": [0.0, 0.6, 0.5, 1.0]},
    ]
    good = rooms[0]
    for bad in (
        "x",
        ["x"],
        [{"name": "A"}],
        [{**good, "name": "x" * 61}],
        [{**good, "box": [0.5, 0, 0.5, 1]}],
        [{**good, "box": [0, 1, 1, 0]}],
        [{**good, "box": [0, 0, 1]}],
        [good] * (store.MAX_ROOMS + 1),
    ):
        assert await ask("set_rooms", rooms=bad, **fields) == "bad_room"
    assert await _floors(ask) == [saved]
    # Over a new picture everybody has to see whether the rooms still fit.
    await ask("set_image", floor_id=floor, image=PICTURE)
    [newer] = await _floors(ask)
    assert (newer["image_hidden"], newer["rooms"]) == (False, saved["rooms"])
    # Without the picture the rooms keep their shape.
    await ask("set_image", floor_id=floor, image={**PICTURE, "width": 300})
    await ask("set_image", floor_id=floor, image=None)
    assert (await _floors(ask))[0]["ratio"] == 0.5


async def test_apartments_and_the_order_of_the_floors(ask: Any) -> None:
    ground = (await ask("save_floor", name="Ground floor"))["floor_id"]
    attic = (await ask("save_floor", name="Attic"))["floor_id"]
    flat = (await ask("save_floor", name="Ground floor", unit=" Granny  flat "))[
        "floor_id"
    ]

    async def order() -> list[tuple[str, str]]:
        return [(floor["unit"], floor["name"]) for floor in await _floors(ask)]

    assert await order() == [
        ("", "Ground floor"),
        ("", "Attic"),
        ("Granny flat", "Ground floor"),
    ]
    # A new name leaves the apartment alone, and an apartment can get a name.
    await ask("save_floor", floor_id=flat, name="Flat")
    await ask("save_floor", floor_id=ground, name="Ground floor", unit="House")
    await ask("move_floor", floor_id=attic, to=0)
    assert await order() == [
        ("", "Attic"),
        ("House", "Ground floor"),
        ("Granny flat", "Flat"),
    ]
    # Beyond the end is the end.
    await ask("move_floor", floor_id=attic, to=99)
    await ask("move_floor", floor_id=flat, to=-5)
    assert [name for _, name in await order()] == ["Flat", "Ground floor", "Attic"]
    assert await ask("save_floor", name="B", unit="x" * 61) == "bad_name"
    assert await ask("move_floor", floor_id="0" * 16, to=0) == "not_found"


async def test_a_device_is_in_one_place_only(ask: Any) -> None:
    first = (await ask("save_floor", name="A"))["floor_id"]
    second = (await ask("save_floor", name="B"))["floor_id"]
    await ask("place", floor_id=first, device_id=DEVICE, at=[0.1, 0.1])
    await ask("place", floor_id=first, device_id=OTHER, at=[0.2, 0.2])
    await ask("place", floor_id=second, device_id=DEVICE, at=[0.3, 0.3])
    assert [floor["places"] for floor in await _floors(ask)] == [
        {OTHER: [0.2, 0.2]},
        {DEVICE: [0.3, 0.3]},
    ]
    # Taking it off a floor it has left does not take it off the other one.
    await ask("place", floor_id=first, device_id=DEVICE, at=None)
    assert (await _floors(ask))[1]["places"] == {DEVICE: [0.3, 0.3]}
    await ask("place", floor_id=second, device_id=DEVICE, at=None)
    assert (await _floors(ask))[1]["places"] == {}


async def test_what_is_refused(ask: Any) -> None:
    floor = (await ask("save_floor", name="A"))["floor_id"]
    for name in ("", " \n ", "x" * 61):
        assert await ask("save_floor", name=name) == "bad_name"
    for at in ([0.5], [0.5, 1.1], [-0.1, 0], [True, 0], "0,0", {"x": 1}):
        assert (
            await ask("place", floor_id=floor, device_id=DEVICE, at=at) == "bad_place"
        )
    # The ID of a gateway is its first password.
    for device in ("0581AB99", EURID, "nonsense"):
        assert (
            await ask("place", floor_id=floor, device_id=device, at=[0, 0])
            == "not_found"
        )
    png = base64.b64encode(b"\x89PNG").decode()
    for image in (
        "x",
        {},
        {**PICTURE, "data": 1},
        {**PICTURE, "data": "%%%"},
        {**PICTURE, "data": png},
        {**PICTURE, "width": 0},
        {**PICTURE, "height": "600"},
    ):
        assert await ask("set_image", floor_id=floor, image=image) == "no_image"
    large = {**PICTURE, "data": "/9j/" + "A" * (store.MAX_IMAGE_BYTES * 4 // 3 + 4)}
    assert await ask("set_image", floor_id=floor, image=large) == "too_large"
    for image_id in ("../../auth", "0" * 16):
        assert await ask("image", image_id=image_id) == "not_found"
    unknown = "0" * 16
    assert await ask("save_floor", floor_id=unknown, name="B") == "not_found"
    assert await ask("remove_floor", floor_id=unknown) == "not_found"
    assert await ask("set_image", floor_id=unknown, image=PICTURE) == "not_found"
    assert await ask("remove_floor", entry_id="x", floor_id=floor) == "not_found"
    for _ in range(store.MAX_FLOORS - 1):
        await ask("save_floor", name="More")
    assert await ask("save_floor", name="Too many") == "too_many"


async def test_only_administrators(
    hass: HomeAssistant,
    entry: Any,
    page: Any,  # noqa: F811
) -> None:
    user = await hass.auth.async_create_user("User", group_ids=["system-users"])
    fields = {"entry_id": entry.entry_id, "floor_id": "x"}
    async with page(user) as call:
        for name, more in (
            ("get", {}),
            ("image", {"entry_id": entry.entry_id, "image_id": "x"}),
            ("save_floor", {"entry_id": entry.entry_id, "name": "x"}),
            ("remove_floor", fields),
            ("move_floor", {**fields, "to": 0}),
            ("set_image", {**fields, "image": None}),
            ("set_rooms", {**fields, "rooms": [], "image_hidden": False}),
            ("set_signs", {**fields, "signs": []}),
            ("set_openings", {**fields, "openings": []}),
            (
                "set_alarm",
                {
                    "entry_id": entry.entry_id,
                    "device_id": DEVICE,
                    "channel": 0,
                    "on": True,
                },
            ),
            ("place", {**fields, "device_id": "gateway", "at": None}),
            ("export", {"entry_id": entry.entry_id}),
            (
                "import_floor",
                {"entry_id": entry.entry_id, "floor": {}, "replace": False},
            ),
        ):
            answer = await call(type=f"{COMMAND}/{name}", **more)
            assert answer["error"]["code"] == "unauthorized", name


async def test_everything_goes_with_the_floor_and_the_gateway(
    hass: HomeAssistant, entry: Any, ask: Any
) -> None:
    first = (await ask("save_floor", name="A"))["floor_id"]
    second = (await ask("save_floor", name="B"))["floor_id"]
    for floor in (first, second):
        await ask("set_image", floor_id=floor, image=PICTURE)
    assert len(_files(hass)) == 3
    await ask("remove_floor", floor_id=first)
    assert [floor["id"] for floor in await _floors(ask)] == [second]
    assert len(_files(hass)) == 2
    await hass.config_entries.async_remove(entry.entry_id)
    assert _files(hass) == []
    # A change that comes too late leaves no file behind.
    with pytest.raises(store.FloorPlanError, match="not_found"):
        await store.async_save_floor(hass, entry.entry_id, None, "late")
    assert _files(hass) == []


async def test_no_picture_stays_behind_a_damaged_plan(
    hass: HomeAssistant, entry: Any, ask: Any
) -> None:
    """Nothing names the pictures any more, and they still go with the gateway."""
    floor = (await ask("save_floor", name="A"))["floor_id"]
    await ask("set_image", floor_id=floor, image=PICTURE)
    folder = Path(hass.config.path(".storage"))
    plan = folder / f"{store.STORE_KEY}.{entry.entry_id}"
    await hass.async_add_executor_job(plan.write_text, "{damaged")
    other = folder / f"{store.STORE_KEY}_image.{entry.entry_id}x.0123456789abcdef"
    await hass.async_add_executor_job(other.write_text, "{}")
    assert len(_files(hass)) == 3

    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    # That one belongs to another gateway.
    assert _files(hass) == [other]


async def test_a_removed_gateway_tells_what_it_could_not_delete(
    hass: HomeAssistant, entry: Any, caplog: pytest.LogCaptureFixture
) -> None:
    """A picture that cannot be deleted does not keep the gateway from going."""
    name = f"{store.STORE_KEY}_image.{entry.entry_id}.0123456789abcdef"
    stray = Path(hass.config.path(".storage")) / name
    stray.parent.mkdir(exist_ok=True)
    await hass.async_add_executor_job(stray.write_text, "{}")
    with patch.object(Path, "unlink", side_effect=PermissionError):
        await store.async_remove_plans(hass, entry.entry_id)
    assert "could not be deleted: PermissionError" in caplog.text


async def test_a_removed_device_leaves_the_plan(
    hass: HomeAssistant, entry: Any, ask: Any, caplog: pytest.LogCaptureFixture
) -> None:
    floor = (await ask("save_floor", name="A"))["floor_id"]
    for device in (DEVICE, OTHER):
        await ask("place", floor_id=floor, device_id=device, at=[0.5, 0.5])
    registered = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, f"{EURID}_{DEVICE}"), entry.entry_id
    )
    assert registered is not None
    assert await async_remove_config_entry_device(hass, entry, registered)
    assert (await _floors(ask))[0]["places"] == {OTHER: [0.5, 0.5]}
    await store.async_forget_device(hass, entry.entry_id, DEVICE)

    async def fail(self: Any) -> None:
        raise HomeAssistantError

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(Store, "async_load", fail)
        await store.async_forget_device(hass, entry.entry_id, OTHER)
    assert "could not be changed: unreadable" in caplog.text


async def test_places_wait_for_the_gateway(
    hass: HomeAssistant, entry: Any, ask: Any
) -> None:
    """Without the gateway the plan is there, but no device can be placed."""
    floor = (await ask("save_floor", name="A"))["floor_id"]
    await hass.config_entries.async_unload(entry.entry_id)
    answer = await ask("get")
    assert answer["gateways"][0]["repeaters"] == []
    assert answer["gateways"][0]["floors"][0]["id"] == floor
    assert (
        await ask("place", floor_id=floor, device_id=DEVICE, at=[0, 0]) == "not_found"
    )


async def test_the_heating_tells_what_it_does(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
    page: Any,  # noqa: F811
) -> None:
    states = {
        "temperature": 20.46,
        "temperatureSetpoint": 21,
        "valve": 40,
    }
    reported = [{"key": key, "value": value} for key, value in states.items()]
    gateway.devices = [
        device_object(DEVICE, "A5-20-06", friendly_id="Heizkörper", states=reported),
        device_object(OTHER, "D2-01-01", friendly_id="Licht"),
        device_object("0581AB03", "A5-04-01", friendly_id="Fühler"),
    ]
    entry = await setup_bridge(hass, gateway)
    coordinator = entry.runtime_data.coordinator

    async def shown() -> dict[str, Any]:
        async with page() as call:
            answer = await call(type=f"{COMMAND}/get")
        return dict(answer["result"]["gateways"][0])

    found = await shown()
    assert found["heating"][DEVICE] == {
        "temperature": 20.5,
        "target": 21,
        "valve": 40,
        "warm": True,
    }
    # A lamp has nothing to do with it, and a silent sensor has nothing to tell.
    assert OTHER not in found["heating"]
    assert found["heating"]["0581AB03"] == {}
    assert found["heating_zones"] is False
    coordinator.gateway_info["version"] = "GATEWAY v2.1.002"
    coordinator.devices[DEVICE].channels[0].readings["valve"] = 0.0
    found = await shown()
    assert found["heating"][DEVICE]["warm"] is False
    assert found["heating_zones"] is True


@pytest.mark.parametrize(
    ("eep", "values", "warm"),
    [
        ("D1-4B-07", {"power_state": "active"}, True),
        ("D1-4B-07", {"power_state": "inactive"}, False),
        ("D1-4B-07", {"heater_mode": "heating"}, None),
        ("D2-35-00", {"readings": {"nominalValue": 60.0}}, True),
        ("D2-35-00", {}, None),
        # A plan for the next hour and a mode are no heat.
        ("D1-4B-03", {"valve_position": 80.0, "heater_mode": "heating"}, None),
        ("D1-4B-05", {"heater_mode": "heating"}, None),
    ],
)
def test_only_what_is_known_to_heat_is_warm(
    eep: str, values: dict[str, Any], warm: bool | None
) -> None:
    device = EnOceanDevice(DEVICE, "Heizung", [{"eep": eep}])
    channel = device.get_or_create_channel(0)
    for name, value in values.items():
        setattr(channel, name, value)
    state = heating.heating_state(device)
    assert state is not None
    assert state.get("warm") is warm


async def test_an_alarm_system_hangs_on_an_output(
    hass: HomeAssistant, entry: Any, ask: Any
) -> None:
    """The user says it for each output; it is shown and never switched by a search."""
    device = entry.runtime_data.coordinator.devices[DEVICE]
    gateway = (await ask("get"))["gateways"][0]
    outputs = gateway["alarms"][DEVICE]
    assert [output["alarm"] for output in outputs] == [False] * device.channel_count
    assert outputs[0]["entity"].startswith("switch.")
    before = gateway["symbols"][DEVICE]
    finder = ActuatorFinder(hass, entry, entry.runtime_data.coordinator)
    assert finder.excluded == frozenset()

    answer = await ask("set_alarm", device_id=DEVICE, channel=0, on=True)
    assert answer["symbol"] == "siren"
    assert answer["outputs"][0]["alarm"] is True
    assert entry.options["alarm_outputs"] == [f"{DEVICE}_0"]
    assert (await ask("get"))["gateways"][0]["symbols"][DEVICE] == "siren"
    assert finder.excluded == {f"{device.device_id}_0"}

    for wrong in ({"channel": 9}, {"channel": -1}, {"device_id": "FFFFFF00"}):
        fields = {"device_id": DEVICE, "channel": 0, "on": True} | wrong
        assert await ask("set_alarm", **fields) == "not_found"
    answer = await ask("set_alarm", device_id=DEVICE.lower(), channel=0, on=False)
    assert answer["symbol"] == before
    assert "alarm_outputs" not in entry.options
    assert finder.excluded == frozenset()

    hass.config_entries.async_update_entry(
        entry,
        options={
            **entry.options,
            "alarm_outputs": [f"{DEVICE}_0", 5, "x", "FFFFFF00_1"],
        },
    )
    assert alarm_outputs(entry) == {f"{DEVICE}_0", "FFFFFF00_1"}
    async_forget_alarms(hass, entry, DEVICE.lower())
    assert entry.options["alarm_outputs"] == ["FFFFFF00_1"]
    await hass.config_entries.async_unload(entry.entry_id)
    assert (await ask("get"))["gateways"][0]["alarms"] == {}
    gone = await ask("set_alarm", device_id=DEVICE, channel=0, on=True)
    assert gone == "not_found"
    unknown = {"device_id": "unknown-0123456789abcdef", "at": [0.1, 0.1]}
    assert await ask("place", floor_id="x", **unknown) == "not_found"


@pytest.mark.parametrize("by_gateway", [False, True])
async def test_an_alarm_system_is_known_until_the_gateway_deletes_the_device(
    hass: HomeAssistant, entry: Any, ask: Any, by_gateway: bool
) -> None:
    """Removed only in Home Assistant it comes back, and must not be switched."""
    coordinator = entry.runtime_data.coordinator
    await ask("set_alarm", device_id=DEVICE, channel=0, on=True)
    registered = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, f"{EURID}_{DEVICE}"), entry.entry_id
    )
    assert registered is not None
    with patch.object(
        coordinator, "device_deleted_on_gateway", return_value=by_gateway
    ):
        assert await async_remove_config_entry_device(hass, entry, registered)
    assert alarm_outputs(entry) == (set() if by_gateway else {f"{DEVICE}_0"})
    if by_gateway:
        return
    flow = repairs.RemoveDeviceRepairFlow(entry.entry_id, DEVICE, "Sirene")
    flow.hass = hass
    with patch.object(coordinator, "async_delete_gateway_device") as delete:
        delete.side_effect = HomeAssistantError
        await flow.async_step_confirm({"confirm_delete": True})
        assert alarm_outputs(entry) == {f"{DEVICE}_0"}
        delete.side_effect = None
        await flow.async_step_confirm({"confirm_delete": True})
    assert not alarm_outputs(entry)


async def test_the_page_finds_what_a_device_is_doing(
    hass: HomeAssistant, entry: Any, ask: Any
) -> None:
    live = (await ask("get"))["gateways"][0]["live"]
    registry = dr.async_get(hass)
    for device_id in (DEVICE, OTHER):
        registered = registry.async_get(live[device_id]["id"])
        assert registered is not None
        assert (DOMAIN, f"{EURID}_{device_id}") in registered.identifiers
    shown = (await ask("get"))["gateways"][0]["live_gateway"]
    assert shown == entry.runtime_data.gateway_device_id
    await hass.config_entries.async_unload(entry.entry_id)
    assert (await ask("get"))["gateways"][0]["live"] == {}


def test_the_gateway_shows_only_jobs_there_are() -> None:
    text = page_text()
    jobs = re.search(r"const GATEWAY_JOBS = \{(.*?)\};", text, re.DOTALL)
    assert jobs is not None
    manager = "".join(
        file.read_text("utf-8")
        for file in sorted(
            (PANEL_FILE.parents[2] / "config_backup/manager_parts").glob("*.py")
        )
    )
    for kind, doing in re.findall(r"(\w+): \"(\w+)\"", jobs[1]):
        assert f'"{kind}"' in manager, kind
        # A word in both languages.
        words = re.findall(r"^    live: \{ (.*) \},$", text, re.MULTILINE)
        assert [f'{doing}: "' in line for line in words] == [True, True], doing


def test_the_page_knows_when_the_gateway_is_gone() -> None:
    """All other states of the gateway go, the one of the system says so."""
    text = page_text()
    assert 'translation_key === "system_state"' in text
    assert '?.state === "offline" ? "offline"' in text
    strings = json.loads((PANEL_FILE.parents[2] / "strings.json").read_text("utf-8"))
    assert "offline" in strings["entity"]["sensor"]["system_state"]["state"]


def test_the_page_sends_all_that_a_file_holds() -> None:
    """The page picks what it takes from a file; nothing of a plan may be missing."""
    text = page_text()
    start = text.index("  async _checked(floor) {")
    body = text[start : text.index("  async _import(floors", start)]
    for key in store.FileFloor.__annotations__:
        assert re.search(rf"\b{key}\b", body), key


def test_the_plan_keeps_still_if_movements_are_off() -> None:
    text = page_text()
    # The switch on the page “Start” reaches the styles and the script.
    assert ":host([calm]) *, " in text
    start = PANEL_FILE.parents[2] / "start_page/frontend/opus-start-panel.js"
    (key,) = re.findall(r'MOTION_KEY = "(\w+)"', start.read_text(encoding="utf-8"))
    assert f'getItem("{key}") === "off"' in text
    assert text.count('prefers-reduced-motion: reduce)").matches') == 1


async def test_the_devices_that_repeat_are_named(entry: Any, ask: Any) -> None:
    devices = entry.runtime_data.coordinator.devices
    assert (await ask("get"))["gateways"][0]["repeaters"] == []
    devices[DEVICE].get_or_create_channel(0).repeater = "level_1"
    devices[OTHER].get_or_create_channel(0).repeater = "off"
    assert (await ask("get"))["gateways"][0]["repeaters"] == [DEVICE]


async def test_a_file_that_cannot_be_read_or_written(
    hass: HomeAssistant,
    entry: Any,
    ask: Any,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    floor = (await ask("save_floor", name="A"))["floor_id"]
    image = (await ask("set_image", floor_id=floor, image=PICTURE))["image"]
    files = _files(hass)

    async def fail(self: Any, *_args: Any) -> None:
        raise OSError

    async def nothing(self: Any, *_args: Any) -> None:
        return None

    with monkeypatch.context() as patch:
        # A file of a newer version must stay as it is.
        patch.setattr(Store, "async_load", fail)
        assert await _floors(ask) is None
        assert await ask("save_floor", name="B") == "unreadable"
        assert await ask("image", image_id=image["id"]) == "not_found"
    for broken in (fail, nothing):
        with monkeypatch.context() as patch:
            patch.setattr(Store, "async_save", broken)
            assert await ask("save_floor", name="B") == "save_failed"
            answer = await ask("set_image", floor_id=floor, image=PICTURE)
            assert answer == "save_failed"
    assert _files(hass) == files
    assert (await _floors(ask))[0]["image"] == image
    with monkeypatch.context() as patch:
        patch.setattr(Store, "async_remove", fail)
        answer = await ask("set_image", floor_id=floor, image=None)
        assert answer["image"] is None
    assert "could not be deleted: OSError" in caplog.text


async def test_removing_a_gateway_with_an_unreadable_file(
    hass: HomeAssistant, entry: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    await store.async_save_floor(hass, entry.entry_id, None, "A")

    async def fail(self: Any) -> None:
        raise NotImplementedError

    monkeypatch.setattr(Store, "async_load", fail)
    await store.async_remove_plans(hass, entry.entry_id)
    assert _files(hass) == []


def test_a_file_can_hold_anything() -> None:
    good = {
        "id": "0" * 16,
        "name": "A",
        "unit": "",
        "image": None,
        "ratio": 0.7,
        "image_hidden": False,
        "rooms": [],
        "places": {DEVICE: [0.5, 1]},
    }
    odd = [
        good,
        7,
        {**good, "id": "../x"},
        {**good, "name": None},
        {**good, "places": [1], "image": {"id": "x", "width": 1, "height": 1}},
        {**good, "places": {"x": [0, 0], OTHER: [0, float("nan")], 7: [0, 0]}},
        {**good, "places": {DEVICE: [10**400, 0], OTHER: [float("inf"), 0]}},
        {**good, "rooms": [{"name": 1}], "image_hidden": 1},
        {**good, "ratio": "1"},
        {**good, "ratio": 100},
        {**good, "ratio": True, "unit": 7},
        {**good, "ratio": float("nan")},
    ]
    empty = {**good, "places": {}}
    assert store.valid_floors({"floors": odd}) == [
        good,
        empty,
        empty,
        empty,
        good,
        *[{**good, "ratio": store.SHEET_RATIO}] * 4,
    ]
    for value in (None, [], {"floors": {}}):
        assert store.valid_floors(value) == []


# What the page is told if a file holds nothing that does not exist here.
NOBODY: Any = {"gone": [], "gone_others": [], "others_stored": True}


async def _drawn_floor(ask: Any, name: str = "Attic") -> dict[str, Any]:
    floor = (await ask("save_floor", name=name, unit="Flat"))["floor_id"]
    await ask("set_image", floor_id=floor, image=PICTURE)
    rooms = [{"name": "Bath", "box": [0.1, 0.1, 0.5, 0.6]}]
    await ask("set_rooms", floor_id=floor, rooms=rooms, image_hidden=True)
    await ask("place", floor_id=floor, device_id=DEVICE, at=[0.2, 0.3])
    await ask("place", floor_id=floor, device_id=store.GATEWAY, at=[0, 1])
    (saved,) = (await ask("export"))["floors"]
    return dict(saved)


@pytest.mark.parametrize("loaded", [True, False])
async def test_the_file_never_names_another_gateway(
    hass: HomeAssistant, entry: Any, ask: Any, loaded: bool
) -> None:
    """It was placed as a device before it was set up as a gateway itself."""
    floor = (await ask("save_floor", name="A"))["floor_id"]
    for device in (DEVICE, OTHER):
        await ask("place", floor_id=floor, device_id=device, at=[0.2, 0.3])
    second = ConfigEntry(
        version=1,
        minor_version=2,
        domain=DOMAIN,
        title="Second",
        data={"eag_id": OTHER},
        source="user",
        options={},
        unique_id=OTHER,
        discovery_keys={},
        subentries_data=None,
        disabled_by=ConfigEntryDisabler.USER,
    )
    await hass.config_entries.async_add(second)
    if not loaded:
        assert await hass.config_entries.async_unload(entry.entry_id)
    file = await ask("export")
    (saved,) = file["floors"]
    assert saved["places"] == {DEVICE: [0.2, 0.3]}
    assert OTHER not in json.dumps(file["floors"])
    # The page says that something is missing.
    assert len(file["gone"]) == 1


async def test_plans_leave_as_a_file_and_come_back(
    hass: HomeAssistant, ask: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    saved = await _drawn_floor(ask)
    assert saved == {
        "name": "Attic",
        "unit": "Flat",
        "ratio": 1.3333,
        "image_hidden": True,
        "rooms": [{"name": "Bath", "box": [0.1, 0.1, 0.5, 0.6]}],
        "places": {DEVICE: [0.2, 0.3], store.GATEWAY: [0.0, 1.0]},
        "picture": PICTURE,
        "names": {DEVICE: "Dose"},
    }
    (first,) = await _floors(ask)
    await ask("remove_floor", floor_id=first["id"])
    assert _files(hass) != [] and await _floors(ask) == []
    # A device of another home and the ID of a gateway get no place here.
    foreign = {**saved, "places": {**saved["places"], "0581AB99": [0.5, 0.5]}}
    foreign["places"][EURID] = [0.5, 0.5]
    answer = await ask("import_floor", floor=foreign, replace=False)
    assert answer["gone"] == ["0581AB99", EURID]
    assert (await ask("export"))["floors"] == [saved]
    files = len(_files(hass))
    # The same name in the same apartment: in its place, or as one more.
    other = {**saved, "name": "attic", "picture": None, "rooms": [], "places": {}}
    again = await ask("import_floor", floor=other, replace=True)
    assert again == {"floor_id": answer["floor_id"], **NOBODY}
    (floor,) = await _floors(ask)
    # Without rooms there would be nothing to see behind a hidden picture.
    assert (floor["name"], floor["image"], floor["image_hidden"]) == ("attic", None, 0)
    assert len(_files(hass)) == files - 1
    await ask("import_floor", floor=saved, replace=False)
    one, two = await _floors(ask)
    # A device is on one floor only: the plan that came last has it.
    assert (one["places"], set(two["places"])) == ({}, {DEVICE, store.GATEWAY})
    for bad in (
        7,
        {**saved, "name": ""},
        {**saved, "rooms": [{"name": "x"}]},
        {**saved, "places": []},
        {**saved, "picture": 7},
        {**saved, "picture": {**PICTURE, "width": 0}},
        {**saved, "picture": {**PICTURE, "data": "no picture"}},
    ):
        assert await ask("import_floor", floor=bad, replace=False) == "bad_file"
    monkeypatch.setattr(store, "MAX_FLOORS", 2)
    assert await ask("import_floor", floor=saved, replace=False) == "too_many"
    assert len(await _floors(ask)) == 2 and len(_files(hass)) == files
    # The picture decides how wide the sheet is, whatever the file says.
    tall = {**saved, "ratio": 5, "picture": {**PICTURE, "width": 300}, "places": {}}
    await ask("import_floor", floor=tall, replace=True)
    assert 0.5 in [floor["ratio"] for floor in await _floors(ask)]
    # While the gateway is not connected, every device would lose its place.
    (entry,) = hass.config_entries.async_entries(DOMAIN)
    await hass.config_entries.async_unload(entry.entry_id)
    assert await ask("import_floor", floor=saved, replace=True) == "not_ready"
    assert "floor_id" in await ask("import_floor", floor=tall, replace=True)


async def test_a_picture_that_cannot_be_written_leaves_no_floor(
    hass: HomeAssistant, ask: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    saved = await _drawn_floor(ask)
    (floor,) = await _floors(ask)
    files = _files(hass)
    real = Store.async_save

    async def fail(self: Store[Any], data: Any) -> None:
        if "image" in self.key:
            raise OSError
        await real(self, data)

    monkeypatch.setattr(Store, "async_save", fail)
    assert await ask("import_floor", floor=saved, replace=True) == "save_failed"

    async def lose(self: Store[Any], data: Any) -> None:
        if "image" not in self.key:
            await real(self, data)

    monkeypatch.setattr(Store, "async_save", lose)
    assert await ask("import_floor", floor=saved, replace=False) == "save_failed"
    assert await _floors(ask) == [floor] and _files(hass) == files
    # A picture that got lost does not keep the rest from leaving.
    monkeypatch.undo()
    for file in files:
        if "image" in file.name:
            file.unlink()
    assert (await ask("export"))["floors"] == [{**saved, "picture": None}]


async def test_a_backup_reads_the_plans_and_puts_them_back(
    hass: HomeAssistant,
    entry: Any,
    ask: Any,
    admin: User,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saved = await _drawn_floor(ask)
    client = InternalClient(hass, admin)
    del saved["names"]
    assert await client.floor_plans(entry.entry_id) == [saved]
    changed: Any = store.valid_saved({**saved, "rooms": [], "places": {OTHER: [1, 1]}})
    assert await client.set_floor_plan(entry.entry_id, changed, move=True)
    (floor,) = await _floors(ask)
    assert (floor["rooms"], floor["places"]) == ([], {OTHER: [1.0, 1.0]})
    assert not await client.set_floor_plan("gone", changed, move=True)
    # Without overwriting, a new plan takes no device from another one.
    other: Any = {**changed, "name": "Again", "places": {OTHER: [0, 0], DEVICE: [0, 0]}}
    assert await client.set_floor_plan(entry.entry_id, other, move=False)
    assert [f["places"] for f in await _floors(ask)] == [
        {OTHER: [1.0, 1.0]},
        {DEVICE: [0, 0]},
    ]
    assert await client.floor_devices(entry.entry_id) == {"gateway", DEVICE, OTHER}
    monkeypatch.setattr(store, "MAX_FLOORS", 1)
    assert not await client.set_floor_plan(
        entry.entry_id, {**changed, "name": "New"}, move=True
    )
    # Which devices there are is only known while the gateway runs.
    await hass.config_entries.async_unload(entry.entry_id)
    assert not await client.set_floor_plan(entry.entry_id, changed, move=True)

    async def fail(self: Store[Any]) -> None:
        raise OSError

    monkeypatch.setattr(Store, "async_load", fail)
    with pytest.raises(HAError):
        await client.floor_plans(entry.entry_id)


async def test_every_supported_device_has_a_symbol(
    hass: HomeAssistant, entry: Any, ask: Any
) -> None:
    script = page_text()
    icons = re.search(r"const KIND_ICONS = \{(.*?)\};", script, re.S)
    words = re.findall(r"    kinds: \{(.*?)\},\n", script, re.S)
    assert icons and len(words) == 2
    for eep, (kind, _) in EEP_MAPPINGS.items():
        found = symbols.symbol_of((eep,), kind)
        assert found in symbols.SYMBOLS - {symbols.UNKNOWN}, eep
    for symbol in symbols.SYMBOLS:
        for text in (icons[1], *words):
            assert re.search(rf"\b{symbol}: \"", text), symbol
    assert symbols.symbol_of(("XX-00-00", "F6-05-02"), "sensor") == "smoke"
    assert symbols.symbol_of((), None) == symbols.UNKNOWN
    # What the config tool sells under a profile decides, not the profile's title.
    assert symbols.symbol_of(("A5-08-01",), "sensor") == "motion"
    assert symbols.symbol_of(("D2-14-54",), "sensor") == "temperature"
    assert symbols.symbol_of(("D2-32-02",), "sensor") == "clamp"
    assert symbols.symbol_of(("D1-4B-10",), "sensor") == "meter"
    rocker: Any = SimpleNamespace(
        is_opus_motion_detector=True,
        eep_names=("F6-02-01",),
        entity_type="event",
        product_id="",
    )
    assert symbols.symbol(rocker) == "motion"
    (gateway,) = (await ask("get"))["gateways"]
    assert gateway["symbols"] == {DEVICE: "switch", OTHER: "switch"}
    # A plug-in socket is known by its product, in any spelling of the ID.
    plug = entry.runtime_data.coordinator.devices[DEVICE]
    plug.product_id = "00401000003f"
    assert symbols.symbol(plug) == "switch"
    plug.product_id = "004010000042".lower()
    assert symbols.symbol(plug) == "plug"
    plug.product_id = ""
    await hass.config_entries.async_unload(entry.entry_id)
    assert (await ask("get"))["gateways"][0]["symbols"] == {}


async def test_no_commands_without_the_frontend(hass: HomeAssistant) -> None:
    await async_setup_floor_plan(hass)
    assert not hass.data.get("websocket_api")


def test_the_page_and_the_storage_agree() -> None:
    script = page_text()
    for name, value in (
        ("IMAGE_BYTES", store.MAX_IMAGE_BYTES),
        ("NAME_LENGTH", store.MAX_NAME_LENGTH),
        ("MOST_FLOORS", store.MAX_FLOORS),
        ("MOST_ROOMS", store.MAX_ROOMS),
    ):
        found = re.search(rf"const {name} = (\d+);", script)
        assert found and int(found[1]) == value
    sides = re.search(r"const IMAGE_SIDES = \[([\d, ]+)\];", script)
    assert sides and all(int(side) in store.IMAGE_SIDES for side in sides[1].split(","))
    # What the gateway cannot tell is said on the page.
    assert "does not say which repeater" in script


def test_the_page_knows_a_garden_by_its_name() -> None:
    script = page_text()
    hints = script[script.index("const NAME_HINTS = [") :]
    hints = hints[: hints.index("];")]
    words = [
        re.compile(found, re.I)
        for found in re.findall(r"(?:\[|^  |, )/(\S.*?)/i(?=,|$)", hints, re.M)
    ]
    assert len(words) == 6

    def outside(name: str) -> bool:
        return bool(words[5].search(name)) and not any(
            floor.search(name) for floor in words[:4]
        )

    for name in (
        "Garten",
        "Vorgarten",
        "Garden",
        "Außenbereich",
        "Hof",
        "Dachterrasse",
    ):
        assert outside(name), name
    for name in (
        "Gartenhaus",
        "Gartengeschoss",
        "Garden flat",
        "Erdgeschoss mit Garten",
        "Bahnhofstraße",
        "Garage",
    ):
        assert not outside(name), name


async def test_a_replacement_takes_the_place_of_the_old_device(
    hass: HomeAssistant, entry: Any, ask: Any
) -> None:
    """Replacing a broken device keeps its mark on the plan, and an undo too."""
    floor = (await ask("save_floor", name="A"))["floor_id"]
    await ask("place", floor_id=floor, device_id=DEVICE, at=[0.2, 0.3])
    new = "0581AB09"
    await store.async_rename_device(hass, entry.entry_id, DEVICE.lower(), new)
    assert (await _floors(ask))[0]["places"] == {new: [0.2, 0.3]}
    await store.async_rename_device(hass, entry.entry_id, new, DEVICE)
    assert (await _floors(ask))[0]["places"] == {DEVICE: [0.2, 0.3]}
    # A replacement that was placed already stays where it is.
    await ask("place", floor_id=floor, device_id=OTHER, at=[0.5, 0.5])
    both = {DEVICE: [0.2, 0.3], OTHER: [0.5, 0.5]}
    await store.async_rename_device(hass, entry.entry_id, DEVICE, OTHER)
    assert (await _floors(ask))[0]["places"] == both
    await store.async_rename_device(hass, entry.entry_id, OTHER, DEVICE)
    assert (await _floors(ask))[0]["places"] == both
    # Nothing to move: the file is not touched.
    await store.async_rename_device(hass, entry.entry_id, new, OTHER)
    assert (await _floors(ask))[0]["places"] == both


async def test_the_repeater_is_switched_from_the_plan(
    hass: HomeAssistant, entry: Any, ask: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The plan writes the way the select entity does, and only where it may."""
    coordinator = entry.runtime_data.coordinator
    channel = coordinator.devices[DEVICE].get_or_create_channel(0)
    channel.repeater = "off"
    written: list[tuple[str, str, str]] = []
    fails = False

    async def write(device_id: str, key: str, option: str) -> None:
        if fails:
            raise HomeAssistantError
        written.append((device_id, key, option))
        channel.repeater = option

    monkeypatch.setattr(coordinator, "async_set_device_option", write)
    gateway = (await ask("get"))["gateways"][0]
    assert gateway["repeater_modes"][DEVICE] == "off"
    assert gateway["writes"] is True
    assert DEVICE in gateway["settable"]
    assert "gateway" not in gateway["settable"]
    assert gateway["repeater_trial"] is False

    assert await ask("set_repeater", device_id=DEVICE, on=True) == {"mode": "level_1"}
    assert written == [(DEVICE, "repeaterState", "level_1")]
    # What is on already stays as it is, also at the other level.
    channel.repeater = "level_2"
    assert await ask("set_repeater", device_id=DEVICE, on=True) == {"mode": "level_2"}
    assert len(written) == 1
    assert await ask("set_repeater", device_id=DEVICE, on=False) == {"mode": "off"}
    assert written[-1] == (DEVICE, "repeaterState", "off")

    fails = True
    assert await ask("set_repeater", device_id=DEVICE, on=True) == "repeater_failed"
    assert await ask("set_repeater", device_id="FFFFFF00", on=True) == "not_found"
    fails = False
    hass.data[DATA_REPEATER_TRIAL] = SimpleNamespace(
        active=True, trial={"entry_id": entry.entry_id}
    )
    assert await ask("set_repeater", device_id=DEVICE, on=True) == "repeater_trial"
    del hass.data[DATA_REPEATER_TRIAL]
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, CONF_ALLOW_SETTING_WRITES: False}
    )
    await hass.async_block_till_done()
    assert await ask("set_repeater", device_id=DEVICE, on=True) == "write_access"
    assert len(written) == 2


def test_the_trees_of_a_garden_are_drawn_without_a_name() -> None:
    script = page_text()
    names = re.findall(r'^      found: \{.*?tree: "(\w+)"', script, re.M)
    assert names == ["Tree", "Baum"]
    rooms = [
        {"name": name, "box": [0.1, 0.1, 0.2, 0.2]} for name in (*names, "Baumhaus")
    ]
    (plan,) = floor_plans(
        [{"name": "Garten", "ratio": 1.5, "rooms": rooms, "places": {}}], {}
    )
    assert [room["name"] for room in plan["rooms"]] == ["", "", "Baumhaus"]


def test_the_page_and_the_reader_know_the_same_signs() -> None:
    reader = PANEL_FILE.with_name("opus-electric-plan.js").read_text("utf-8")
    script = page_text()
    icons = script.split("const SIGN_ICONS = {", 1)[1].split("};", 1)[0]
    assert set(re.findall(r"(\w+): \"mdi:", icons)) == store.SIGN_KINDS
    assert f"const MOST_SIGNS = {store.MAX_SIGNS};" in script
    for kind in store.SIGN_KINDS:
        assert f'"{kind}"' in reader


def test_what_the_page_loads_itself_is_served() -> None:
    scripts = [file for file in READER_FILES if file.suffix == ".js"]
    texts = "".join(file.read_text("utf-8") for file in (PANEL_FILE, *scripts))
    for file in READER_FILES:
        assert file.is_file()
        assert file.name in texts, file.name


def test_the_page_gets_from_the_reader_what_it_gives() -> None:
    """A name that is missing on one side leaves the whole script empty."""
    script = page_text()
    reader = PANEL_FILE.with_name("opus-plan-reader.js").read_text("utf-8")
    pattern = r"^%s \{\n(.*?)\n\}%s"
    (taken,) = re.findall(
        pattern
        % ("const", r' = await import\(partOfPage\("opus-plan-reader\.js"\)\);'),
        script,
        re.S | re.M,
    )
    (given,) = re.findall(pattern % ("export", ";"), reader, re.S | re.M)
    names = re.findall(r"\w+", taken)
    assert names == re.findall(r"\w+", given)
    for name in names:
        assert re.search(rf"^(?:const|function) {name}\b", reader, re.M), name
        assert not re.search(rf"^(?:const|function) {name}\b", script, re.M), name


def test_a_device_takes_the_sign_that_its_name_tells() -> None:
    """Two lamps in a room: the one called ceiling is the one in the middle."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("needs node")
    reader = PANEL_FILE.with_name("opus-plan-reader.js").as_uri()
    script = f"""
        const {{ signsFor }} = await import({json.dumps(reader)});
        const signs = [["light", 0.5, 0.5], ["light", 0.12, 0.5],
          ["button", 0.9, 0.2], ["button", 0.15, 0.85], ["socket", 0.3, 0.1],
          ["cover", 0.5, 0.05]].map(([kind, x, y]) => ({{ kind, at: [x, y] }}));
        const button = ["button", "switch", "cover"];
        const wants = [["wall", ["light"], "living wandlampe"],
          ["ceiling", ["light"], "living decke"],
          ["relay", ["light", "socket"], "living steckdose tv"],
          ["blind", button, "taster jalousie"], ["door", button, "taster"],
          ["bed", button, "taster bett"], ["late", ["light"], "living licht"]]
          .map(([id, kinds, name]) => ({{ id, kinds, name }}));
        const middle = [0.5, 0.5];
        const found = signsFor(wants, signs, middle, [[0.95, 0.2]], 1.4);
        const bare = wants.slice(0, 2).map((want) => ({{ ...want, name: "" }}));
        const plain = signsFor(bare, signs, middle, [], 1);
        const places = (all) => [...all].map(([id, {{ at }}]) => [id, at]);
        console.log(JSON.stringify([places(found), places(plain)]));
    """
    done = subprocess.run(  # noqa: S603
        [node, "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    found, plain = json.loads(done.stdout)
    assert dict(found) == {
        "wall": [0.12, 0.5],
        "ceiling": [0.5, 0.5],
        "relay": [0.3, 0.1],
        "blind": [0.5, 0.05],
        "door": [0.9, 0.2],
        "bed": [0.15, 0.85],
    }
    # Without a word the order of the devices and of the plan decides.
    assert plain == [["wall", [0.5, 0.5]], ["ceiling", [0.12, 0.5]]]


def test_the_plan_of_a_garden_planner_is_read() -> None:
    """Flat colours: a red roof, an anthracite garage, earth, gravel and wood."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("needs node")
    reader = PANEL_FILE.with_name("opus-plan-reader.js").as_uri()
    script = f"""
        const {{ findGarden }} = await import({json.dumps(reader)});
        const [width, height] = [300, 200];
        const data = new Uint8ClampedArray(width * height * 4).fill(255);
        const fill = ([left, top, right, bottom], colour) => {{
          for (let y = top; y < bottom; y += 1) {{
            for (let x = left; x < right; x += 1) data.set(colour, (y * width + x) * 4);
          }}
        }};
        fill([0, 0, width, height], [124, 160, 62]);
        fill([60, 30, 160, 100], [153, 74, 53]);
        fill([160, 40, 210, 100], [58, 63, 69]);
        fill([170, 100, 200, 200], [150, 150, 150]);
        fill([60, 100, 160, 140], [192, 134, 86]);
        fill([104, 140, 116, 200], [208, 180, 149]);
        fill([10, 20, 40, 180], [140, 100, 66]);
        const kinds = (found) => found.map(({{ kind }}) => kind).sort();
        const colours = kinds(findGarden({{ data, width, height }}));
        for (let at = 0; at < data.length; at += 4) data.fill(data[at + 1], at, at + 3);
        const grey = kinds(findGarden({{ data, width, height }}));
        console.log(JSON.stringify([colours, grey]));
    """
    done = subprocess.run(  # noqa: S603
        [node, "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    colours, grey = json.loads(done.stdout)
    assert colours == ["bed", "drive", "garage", "house", "path", "patio"]
    # Without colours nothing can be told apart, so nothing is guessed.
    assert grey == []


def test_a_drawn_pdf_names_the_rooms() -> None:
    """The words of the page are read with it and never trusted as more than a name."""
    script = page_text()
    assert "await page.getTextContent()" in script
    assert "this._namedByPlan(rooms, picture.words)" in script
    assert (
        ".slice(0, NAME_LENGTH);"
        in script.split("  _roomWord(", 1)[1].split("\n  }", 1)[0]
    )
    assert "str.length <= PLAN_WORD" in script


def test_the_names_on_a_drawn_pdf_help_to_find_the_rooms() -> None:
    """Nothing is loaded to read a scan: only the words a PDF holds are used."""
    script = page_text()
    assert "this._writtenRooms(picture.words || [])" in script
    assert "createWorker" not in script
    reader = PANEL_FILE.with_name("opus-plan-reader.js").read_text("utf-8")
    assert "if (names.length >= LEAST_NAMES)" in reader
    assert "withoutHoles(joined(joined(" in reader


def test_a_strip_between_rooms_goes_to_the_room_beside_it() -> None:
    """A densely drawn kitchen unit left a hole between kitchen and living room."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("needs node")
    reader = PANEL_FILE.with_name("opus-plan-reader.js").as_uri()
    script = f"""
        const {{ withoutHoles }} = await import({json.dumps(reader)});
        const kitchen = [[0.1, 0.1, 0.3, 0.6], [0.3, 0.1, 0.35, 0.2]];
        const living = [[0.35, 0.1, 0.9, 0.6]];
        const below = [[0.1, 0.6, 0.9, 0.9]];
        // A place as wide as a room stays empty: there a room was not found.
        const wide = [[[0.1, 0.1, 0.3, 0.9]], [[0.5, 0.1, 0.9, 0.9]],
          [[0.3, 0.1, 0.5, 0.2]], [[0.3, 0.8, 0.5, 0.9]]];
        // The strip may end at the outer wall.
        // A corner that closed walls show belongs to its room.
        const open = [[[0.1, 0.1, 0.3, 0.6]], living, below];
        const cut = [[[0.3, 0.1, 0.9, 0.5], [0.1, 0.3, 0.3, 0.5]],
          [[0.1, 0.5, 0.9, 0.9]]];
        console.log(JSON.stringify([withoutHoles([kitchen, living, below]),
          withoutHoles(wide), withoutHoles(open), withoutHoles(cut),
          withoutHoles(cut, [[[0.1, 0.1, 0.9, 0.5]]])]));
    """
    done = subprocess.run(  # noqa: S603
        [node, "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    (kitchen, living, below), wide, at_wall, cut, whole = json.loads(done.stdout)
    assert [0.3, 0.1, 0.35, 0.6] in at_wall[0]
    assert len(cut[0]) == 2
    assert [0.1, 0.1, 0.3, 0.3] in whole[0]
    assert len(whole[1]) == 1
    assert [0.3, 0.2, 0.35, 0.6] in kitchen
    assert len(living) == 1
    assert len(below) == 1
    assert [len(room) for room in wide] == [1, 1, 1, 1]


def test_a_door_is_drawn_once_and_a_room_gets_its_window() -> None:
    """The arc of a door was a second door, and a small room had no window."""
    reader = PANEL_FILE.with_name("opus-plan-reader.js").read_text("utf-8")
    # The second of two doors without wall between them is left out.
    assert "(rooms.length && touching(one, other))" in reader
    # Only a room that has no window yet gets the one that looks like its neighbour.
    assert "behind(one).length === 1 && !lit.has(behind(one)[0])" in reader
    assert "other.sure >= TWIN[1] && inLine(one, other)" in reader


def test_a_roof_window_lies_over_its_room_and_takes_the_blind() -> None:
    script = page_text()
    assert 'const ROOF = new Set(["roof", "roof_blind"]);' in script
    for text in (
        'roof: "Dachfenster einzeichnen"',
        'roof_blind: "Dachfenster mit Jalousie"',
        'roof: "Draw a roof window"',
        'roof_blind: "Roof window with blind"',
    ):
        assert text in script
    # It is not put into a wall, neither when drawn nor when dragged.
    assert script.count("this._inRoof(floor, ") == 3
    # The blind of the room goes to it, a roof window with a blind first.
    assert '["blind", "roof_blind", "window", "roof", "door"]' in script
    # A window in a wall does not become one in the roof by a tap.
    assert "ROOF.has(kind) === ROOF.has(one.kind)" in script


def test_the_blind_and_the_handle_of_a_room_share_their_window() -> None:
    """Without a drawn window each of them had one of its own in the wall."""
    script = page_text()
    # Only where it is clear: one blind and one handle of the room in that wall.
    assert "shades.length === 1 && grips.length === 1" in script
    assert '!this._isDoor(id) && (this._kind(id) === "cover") === cover' in script
    # Both lie on one pane, which is then drawn once with the blind over it.
    assert "at: spot(spots[at] + (side - 0.5) * 0.075 * big), mid, turn" in script


def test_no_window_is_made_up_in_a_room_whose_windows_are_drawn() -> None:
    """A blind far from the drawn window of its room got one of its own."""
    script = page_text()
    assert (
        "_openingFor(floor, openings, id, room, at = null, anywhere = false)" in script
    )
    assert (
        "(anywhere || far(one) < Math.max(0.15, one.half / one.big + 0.05))" in script
    )
    # First what is near, then the rest, so that nobody takes a place that is not his.
    assert "if (!taken.has(id)) this._openingFor(" in script


def test_one_blind_hangs_in_front_of_windows_side_by_side() -> None:
    """Three patio doors with one blind showed it at one of them only."""
    script = page_text()
    # Only next to each other in one wall, and never over a door or a roof window.
    assert "one.half + other.half + 0.02 * one.big" in script
    assert 'one.kind !== "door" && other.kind !== "door"' in script
    # A window with a blind of its own keeps it and ends the row.
    assert "!row.includes(other) && !shaded(other) && beside(one, other)" in script
    # The same device moves all of them.
    assert (
        '"data-window": id },\n        shutter, svg("path", { class: "sill"' in script
    )


def test_the_dashboard_is_found_below_the_plan() -> None:
    """Its switch was only in the third part of the editor."""
    script = page_text()
    assert "!rooming && names, picture, this._dashboardChip());" in script
    # Off: straight to the switch. On: straight to the dashboard.
    assert 'this._setMode("plan");\n      this._render();' in script
    assert """querySelector('[data-focus="dashboard"]')""" in script
    assert 'this._anchor("/opus-house", { className: "chip" }, texts.open)' in script


def test_the_page_turns_a_plan_to_both_sides() -> None:
    script = page_text()
    # Left is three quarters clockwise for the server.
    assert '[["left", 3], ["right", 1]]' in script
    assert "floor_id: floor.id, image, turned: quarters }" in script
    for text in ('turn_left: "Turn left"', 'turn_left: "Nach links drehen"'):
        assert text in script
    # In the card of the floor and where the rooms were just read.
    assert script.count("...this._turnButtons(floor)") == 3
    # While a question about a room is open its place must not move away.
    assert "this._busy || waits || this._asked(floor)" in script


def test_no_method_of_the_page_is_written_twice() -> None:
    """The second one silently replaces the first."""
    # Parts of the class are in files of their own, and the last one wins there too.
    script = page_text()
    names = re.findall(r"^  (?:async )?(_?\w+)\([^;\n]*\) \{$", script, re.M)
    assert len(names) > 100
    assert sorted(names) == sorted(set(names))


def test_a_question_about_a_picture_has_all_its_texts() -> None:
    script = page_text()
    texts = re.findall(r"^    maybe: \{(.*?)\},$", script, re.S | re.M)
    english, german = (re.findall(r"(\w+): \"", text) for text in texts)
    assert english == german
    used = set(
        re.findall(
            r"\btexts\.(\w+)",
            script.split("  _maybeNodes(", 1)[1].split("  async _readSigns", 1)[0],
        )
    )
    assert used <= set(english)


def test_the_last_question_is_gone_before_the_plan_is_saved() -> None:
    """Saving draws the page again; a question without a place broke it."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("needs node")
    text = page_text()
    start = text.index("  _answer(floor, kind) {")
    body = text[start : text.index("\n  }\n", start) + 4]
    script = f"""
        const MOST_ROOMS = 60, MOST_OPENINGS = 200, seen = [];
        const floor = {{ id: "a", rooms: [], openings: [] }};
        const look = () => seen.push(page._maybes.get("a")?.asks.length ?? null);
        const page = {{ {body},
          _maybes: new Map(), _newest: () => floor, _freshName: () => "Room 1",
          _saveRooms: look, _saveOpenings: look, _render: look }};
        const opening = {{ at: [0.5, 0], wide: 0.1 }};
        const room = {{ options: [[{{}}]], pick: 0, openings: [opening] }};
        for (const ask of [{{ opening }}, room]) {{
          page._maybes.set("a", {{ asks: [ask, {{ opening }}], at: 0 }});
          page._answer(floor, "window");
          page._answer(floor, "window");
        }}
        console.log(JSON.stringify(seen));
    """
    done = subprocess.run(  # noqa: S603
        [node, "--input-type=module", "--eval", script],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    one, none = [1, 1], [None, None]
    assert json.loads(done.stdout) == [*one, *none, 1, *one, *none]


def test_kinds_with_a_first_place_exist() -> None:
    """A kind that is misspelled would just land anywhere in its room."""
    text = page_text()
    kinds = text.split("const KIND_ICONS = {", 1)[1].split("};", 1)[0]
    for name in ("STARTS_AT_WALL", "STARTS_IN_MIDDLE", "NAMED_AFTER_OTHERS"):
        (listed,) = re.findall(rf"const {name} = new Set\(\[(.*?)\]\);", text)
        for kind in re.findall(r'"(\w+)"', listed):
            assert re.search(rf"\b{kind}: ", kinds), (name, kind)


def test_an_open_window_is_orange_and_a_dimmer_tells_its_brightness() -> None:
    """Blue is what is switched on, so a window that is not closed is not blue."""
    script = page_text()
    tilted = re.search(r"\.mark\.ajar\.tilted \.dot \{([^}]*)\}", script)
    pane = re.search(r"\.window\.tilted \.leaf \{([^}]*)\}", script)
    assert tilted is not None
    assert pane is not None
    for rule in (tilted.group(1), pane.group(1)):
        assert "#81d4fa" not in rule
        assert "#0288d1" not in rule
    assert ".mark.ajar:not(.tilted):not(.turned) .dot { animation: ajar" in script
    # Only a light that reports a brightness gets the number.
    assert "Number.isFinite(on[0].attributes.brightness)" in script
    # Two lamps that differ have no number that would be true for both.
    assert "attributes.brightness === on[0].attributes.brightness" in script
    assert "dimmed && bright < 0.995" in script
    assert "value: dimmed ? [String(Math.max(1, Math.round(bright * 100)))" in script
    # A switch with two outputs tells when only one of them is on.
    assert "const part = !dimmed && on.length < outputs.length;" in script
    assert "part ? [`${on.length}/${outputs.length}`" in script
    assert 'part: "{on} von {all} an"' in script
    # The number also comes when nothing else on the symbol changes.
    assert "${now.text} ${now.value" in script


def test_a_radiator_that_heats_shows_how_far_its_valve_is_open() -> None:
    """As a dimmer shows its brightness; a closed valve keeps its radiator."""
    script = page_text()
    assert 'typeof heat.valve === "number" && heat.valve > 0' in script
    assert 'mark.style.setProperty("--heat"' in script
    assert 'open === null ? "degrees" : "degrees valve"' in script
    # A thermostat in a warm room stays readable too.
    assert ".mark.warm .dot { color: color-mix(" in script
    # Only what heats itself is filled, so no thermostat looks hotter than its radiator.
    assert ".mark.warm.heats .dot { background:" in script
    assert 'mark.classList.toggle("heats", warm && Boolean(source))' in script
    # A valve that is hardly open is not told as closed, and is read out as a valve.
    assert "Math.max(1, Math.round(heat.valve))" in script
    assert "open === null ? texts.heat.now : texts.heat.valve" in script


def test_a_tilted_door_in_the_wall_does_not_look_open() -> None:
    """A tilted door is an open one too, so its own rule has to come later."""
    script = page_text()
    opened = script.index(".window.doorway.open .leaf {")
    assert script.index(".window.doorway.tilted .leaf {") > opened
    assert ".window.doorway.open:not(.tilted) .swing {" in script


def test_a_motion_detector_tells_the_light_it_measures() -> None:
    """Movement stays the symbol; the brightness stands beside it in words."""
    script = page_text()
    assert "alarm ? texts.motion : texts.still, this._lux(live.id)" in script
    assert 'one.attributes.device_class === "illuminance"' in script


def test_a_device_in_the_wall_is_as_big_as_one_in_the_room() -> None:
    """Handles and blinds were drawn smaller than lamps, which looked wrong."""
    script = page_text()
    style = script.split("const STYLE = `", 1)[1].split("`;", 1)[0]
    rules = [line for line in style.splitlines() if "--size:" in line]
    assert any(line.startswith("  .mark { --size: ") for line in rules)
    assert not [line for line in rules if "inwall" in line]


def test_the_name_of_a_room_is_not_covered_by_a_window_above_it() -> None:
    """A handle or a blind in the upper wall is in the way of the name."""
    script = page_text()
    labels = script.split("  _labels(floor, over) {", 1)[1].split("\n  }\n", 1)[0]
    assert "this._windows(floor)" in labels
    assert 'classList.toggle("under", above)' in labels
    assert ".sheet .label.under { padding-top: " in script


def test_a_number_never_takes_the_place_of_the_symbol() -> None:
    """A blind, a dimmer and a radiator can still be told apart."""
    script = page_text()
    assert ".mark.measures .dot ha-icon" not in script
    assert "degrees === null ? icon(" not in script
    assert "shut || Number.isFinite(at) ? " in script


def test_a_disabled_device_has_a_look_of_its_own() -> None:
    """Whatever its kind, and also when only all its outputs are disabled."""
    script = page_text()
    assert "this._hass?.devices?.[key]?.disabled_by" in script
    assert "!this._outputs().get(key)?.enabled" in script
    assert ".mark.disabled .dot::after {" in script
    assert 'mark.classList.remove("lit", "on", "disabled",' in script


def test_a_plan_drawn_while_hidden_is_drawn_again() -> None:
    """Without a width the whole house was drawn for 800 pixels and stayed so."""
    source = page_text()
    watching = source.split("new ResizeObserver(() => {", 1)[1].split(
        "this._render();", 1
    )[0]
    assert "this._drawnFor !== undefined && this._content.clientWidth &&" in watching


def test_the_rooms_stay_when_the_search_for_windows_fails() -> None:
    """The search can take too long on a slow phone; the rooms were lost with it."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("needs node")
    text = page_text()
    start = text.index("  async _drawFound(picture, floorId) {")
    body = text[start : text.index("\n  }\n", start) + 4]
    script = f"""
        const SURE = 0.5, MOST_ROOMS = 60, told = [], saved = [];
        const tell = (err) => told.push(err.message), circled = (one) => one;
        const roomsOf = async () => [{{ boxes: [[0.1, 0.1, 0.5, 0.5]], sure: 1 }}];
        const page = {{ {body},
          _gateway: {{ floors: [{{ id: "a" }}] }}, isConnected: true,
          _maybes: new Map(),
          _readSigns: async () => ({{ rooms: [], signs: [] }}), _writtenRooms: () => [],
          _freeSigns: () => [], _freshName: () => "Room 1", _ratio: () => 1,
          _oneShape: (rooms) => rooms, _namedByPlan: (rooms) => rooms,
          _openingsIn: async () => {{ throw new Error("too slow"); }},
          _saveRooms: (floor, rooms) => saved.push(rooms.length),
          _saveOpenings: (floor, found) => saved.push(found.length), _doubt() {{}} }};
        await page._drawFound({{}}, "a");
        console.log(JSON.stringify([told, saved]));
    """
    done = subprocess.run(  # noqa: S603
        [node, "--input-type=module", "--eval", script],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    assert json.loads(done.stdout) == [["too slow"], [1, 0]]


def test_walls_of_two_lines_are_filled() -> None:
    """Only outlines count as walls then; solid walls, rooms and tiles stay."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("needs node")
    reader = (PANEL_FILE.parent / "opus-plan-reader.js").as_uri()
    script = f"""
        globalThis.document = {{}};
        const {{ outlinedWalls }} = await import({json.dumps(reader)});
        const side = 400;
        const plan = (solid, tiled) => {{
          const data = new Uint8ClampedArray(side * side * 4).fill(255);
          const box = (left, top, right, bottom, shade) => {{
            for (let y = top; y < bottom; y += 1) for (let x = left; x < right; x += 1)
              data.fill(shade, (y * side + x) * 4, (y * side + x) * 4 + 3);
          }};
          // Outer walls, two rooms and the wall between them.
          box(40, 40, 360, 360, 0);
          if (!solid) box(42, 42, 358, 358, 255);
          for (const [left, right] of [[56, 192], [208, 344]]) {{
            box(left - 2, 54, right + 2, 346, 0);
            box(left, 56, right, 344, 255);
          }}
          if (tiled) for (let at = 60; at < 190; at += 10) {{
            box(at, 56, at + 1, 344, 0);
            box(56, at, 192, at + 1, 0);
          }}
          return {{ data, width: side, height: side }};
        }};
        const look = (seen) => seen && [[48, 200], [200, 200], [125, 125], [280, 200]]
          .map(([x, y]) => seen.data[(y * side + x) * 4]);
        console.log(JSON.stringify([look(outlinedWalls(plan(false, false))),
          look(outlinedWalls(plan(false, true))), outlinedWalls(plan(true, false))]));
    """
    done = subprocess.run(  # noqa: S603
        [node, "--input-type=module", "--eval", script],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    hollow, tiled, solid = json.loads(done.stdout)
    assert hollow == [0, 0, 255, 255]
    assert tiled == [0, 0, 255, 255]
    assert solid is None


def test_every_part_of_the_page_fetches_the_helpers_it_calls() -> None:
    """A helper named like something of the browser (closed, when) would fail unseen."""
    tools, _style, *parts = PAGE_FILES
    given = re.findall(r"^export \{\n(.*?)\n\};", tools.read_text("utf-8"), re.S | re.M)
    assert len(given) == 1
    for file in (*parts, PANEL_FILE):
        text = file.read_text("utf-8")
        lists = re.findall(r"^const \{\n(.*?)\n\} = await import", text, re.S | re.M)
        taken = set(re.findall(r"\w+", "".join(lists)))
        called = {
            name
            for name in re.findall(r"\w+", given[0])
            if re.search(rf"(?<![\w$.]){name}\(", text)
        }
        assert called <= taken, (file.name, called - taken)


@pytest.mark.parametrize(
    ("name", "room", "expected"),
    [
        ("Deckenlicht Flur", "Flur", "Deckenlicht"),
        ("Flur-Licht-2", "Flur", "Licht-2"),
        ("Flur", "Flur", "Flur"),
        ("Kellerflur", "Flur", "Kellerflur"),
        ("Flurlicht", "Flur", "Flurlicht"),
        ("Licht Bad", None, "Licht Bad"),
    ],
)
def test_a_name_on_the_plan_leaves_out_its_room(
    name: str, room: str | None, expected: str
) -> None:
    """The room stands there already, and a shorter name does not have to be cut."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("needs node")
    method = page_text().split("  _shortName(name, room) {", 1)[1]
    method = method.split("\n  }\n", 1)[0]
    script = f"""
        const short = (name, room) => {{ {method} }};
        console.log(JSON.stringify(short({json.dumps(name)}, {json.dumps(room)})));
    """
    done = subprocess.run(  # noqa: S603
        [node, "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    assert json.loads(done.stdout) == expected


def test_the_gaps_in_a_name_are_looked_at_once() -> None:
    """With a pattern that starts at every gap, a name of gaps took many seconds."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("needs node")
    method = page_text().split("  _shortName(name, room) {", 1)[1]
    method = method.split("\n  }\n", 1)[0]
    script = f"""
        const short = (name, room) => {{ {method} }};
        const since = performance.now();
        const kept = short(`a${{" ".repeat(50000)}}b - Flur`, "Flur").length;
        console.log(JSON.stringify([kept, performance.now() - since]));
    """
    done = subprocess.run(  # noqa: S603
        [node, "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    kept, milliseconds = json.loads(done.stdout)
    assert kept == 50002
    assert milliseconds < 500


def test_names_of_devices_are_placed_and_never_cut() -> None:
    """With the names switched on, most of them ended in three dots."""
    script = page_text()
    rules = [
        line
        for line in script.splitlines()
        if ".tag .name {" in line and not line.lstrip().startswith("/*")
    ]
    assert rules
    assert not [line for line in rules if "ellipsis" in line or "line-clamp" in line]
    drawn = script.split("\n  _render() {", 1)[1].split("\n  }\n", 1)[0]
    # Percentages take space as well, and a room that grows cannot be measured.
    assert (
        drawn.index("this._showLive(true);")
        < drawn.index("this._placeNames();")
        < drawn.index("this._grow();")
    )
    # Before the letters are there, every name is measured too wide.
    assert "document.fonts.ready.then(" in drawn
    # On a phone of 360 pixels the name of a room lay across its light.
    placed = script.split("\n  _placeNames() {", 1)[1].split("\n  }\n", 1)[0]
    assert 'label.classList.toggle("covered", !way);' in placed
    # Before the name is left out, the circle of its room moves aside.
    assert placed.index("circle[2].style.translate") < placed.index('"covered", !way')
    # Only its own circle: that of the next room would seem to belong here.
    assert "circle[2]?.dataset.focus === `crowd ${label.textContent}`" in placed
    assert ".sheet .label.covered { visibility: hidden; }" in script


def test_the_walls_of_a_floor_are_looked_at_once() -> None:
    """Every opening looked at all walls twice, at 240 places for each."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("needs node")
    script = f"""
        globalThis.HTMLElement = class {{}};
        globalThis.window = globalThis;
        const node = () => ({{ style: {{}}, append() {{}} }});
        globalThis.document = {{ createElement: node }};
        const known = new Map();
        globalThis.customElements = {{
          define: (name, one) => known.set(name, one), get: (name) => known.get(name),
        }};
        await import({json.dumps(PANEL_FILE.as_uri())});
        const Page = [...known.values()].find((one) => one.prototype._outerWalls);
        const page = Object.create(Page.prototype);
        page._kind = () => "";
        // Two rooms beside each other, and a garden that has no walls.
        const box = (name, left, right) => ({{ name, box: [left, 0.1, right, 0.5] }});
        const rooms = [box("A", 0.1, 0.5), box("B", 0.5, 0.9)];
        const openings = Array.from({{ length: 200 }}, (_, at) => ({{
          kind: at % 2 ? "door" : "window", at: [0.1 + 0.004 * at, 0.1], wide: 0.05,
        }}));
        const floor = (one) => structuredClone({{
          name: "EG", ratio: 1.5, places: {{}}, rooms, openings, ...one,
        }});
        let looked = 0;
        const name = Page.prototype._keyOf;
        page._keyOf = (...all) => {{ looked += 1; return name.apply(page, all); }};
        const first = page._windows(floor()).openings;
        const once = looked;
        // The next reading brings the same plan as new objects.
        const again = page._windows(floor()).openings;
        const short = (wall) => [wall.key, wall.long];
        const same = JSON.stringify(first) === JSON.stringify(again);
        const inner = page._outerWalls(floor(), true).map(short);
        const outer = page._outerWalls(floor()).map(short);
        const repeated = looked;
        const moved = page._outerWalls(floor({{ rooms: [rooms[0]] }})).map(short);
        const garden = page._outerWalls(floor({{ name: "Garten" }}));
        for (let at = 1; at < 60; at += 1) page._outerWalls(floor({{ ratio: at }}));
        console.log(JSON.stringify({{
          openings: first.length, same, once, repeated, inner, outer, moved, garden,
          kept: page._wallsKnown?.size,
        }}));
    """
    done = subprocess.run(  # noqa: S603
        [node, "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    found = json.loads(done.stdout)
    assert found["openings"] == 200
    assert found["same"]
    # One name for each of the eight parts of walls, whatever is drawn on them.
    assert found["once"] == found["repeated"] == 8
    assert [key for key, *_ in found["inner"]] == ["A", "B"]
    assert [key for key, *_ in found["outer"]] == ["A", "A", "A", "B", "B", "B"]
    assert [key for key, *_ in found["moved"]] == ["A"] * 4
    assert found["garden"] == []
    assert found["kept"] <= 24
