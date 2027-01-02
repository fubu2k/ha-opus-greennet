"""The gateway's rooms as suggested areas (options dialog)."""

from __future__ import annotations

import asyncio
from typing import Any
from unittest.mock import patch

import pytest
import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType, InvalidData
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr

from custom_components.opus_greennet import rooms
from custom_components.opus_greennet.const import DOMAIN
from custom_components.opus_greennet.rooms import (
    RoomChange,
    RoomDevice,
    RoomPlan,
    RoomTarget,
    async_apply_changes,
    async_plan_rooms,
    escape_markdown,
    similar_names,
)
from tests.fake_gateway import EURID, FakeGateway, device_object
from tests.ha_helpers import setup_bridge, wait_until

SWITCH = "D2-01-01"


def _device(hass: HomeAssistant, device_id: str) -> dr.DeviceEntry:
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, f"{EURID}_{device_id}"), entry.entry_id
    )
    assert device is not None
    return device


def _area_of(hass: HomeAssistant, device_id: str) -> str | None:
    area_id = _device(hass, device_id).area_id
    if area_id is None:
        return None
    area = ar.async_get(hass).async_get_area(area_id)
    assert area is not None
    return area.name


def _assign(hass: HomeAssistant, device_id: str, area: ar.AreaEntry) -> None:
    dr.async_get(hass).async_update_device(_device(hass, device_id).id, area_id=area.id)


def _area_names(hass: HomeAssistant) -> set[str]:
    return {area.name for area in ar.async_get(hass).async_list_areas()}


async def _setup(
    hass: HomeAssistant, gateway: FakeGateway, rooms: dict[str, object]
) -> ConfigEntry:
    """Set up a gateway with one switch per device ID and its room."""
    gateway.devices = [
        device_object(
            device_id,
            SWITCH,
            friendly_id=f"switch_{device_id[-1]}",
            **({} if room is None else {"location": room}),
        )
        for device_id, room in rooms.items()
    ]
    entry = await setup_bridge(hass, gateway)
    registry = dr.async_get(hass)
    await wait_until(
        lambda: all(
            registry.async_get_device_by_identifier(
                (DOMAIN, f"{EURID}_{device_id}"), entry.entry_id
            )
            for device_id in rooms
        )
    )
    return entry


async def _open_rooms(hass: HomeAssistant, entry: ConfigEntry) -> Any:
    menu = await hass.config_entries.options.async_init(entry.entry_id)
    assert menu["type"] is FlowResultType.MENU
    return await hass.config_entries.options.async_configure(
        menu["flow_id"], {"next_step_id": "rooms"}
    )


async def _submit(hass: HomeAssistant, flow: Any, data: dict[str, Any]) -> Any:
    return await hass.config_entries.options.async_configure(flow["flow_id"], data)


def _fields(flow: Any) -> dict[str, Any]:
    return {str(marker): value for marker, value in flow["data_schema"].schema.items()}


def _labels(flow: Any, field: str) -> list[str]:
    return [option["label"] for option in _fields(flow)[field].config["options"]]


def _default(flow: Any) -> str | None:
    """Return the preselected area of the question about a room."""
    (marker,) = flow["data_schema"].schema
    return None if marker.default is vol.UNDEFINED else marker.default()


# ── names ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("left", "right"),
    [
        ("Wohnzimmer", "Wohnzimmer EG"),
        ("EG Wohnzimmer", "Wohnzimmer EG"),
        ("Kueche", "Küche"),
        ("Ku\u0308che", "Küche"),
        ("Café", "Cafe"),
        ("Wohnzimer", "Wohnzimmer"),
        ("Bad", "Badezimmer"),
        ("Wohnzimmer", "Offenes Wohnzimmer"),
        ("Bad 1 OG", "Bad OG"),
        ("WC", "WC EG"),
        ("WC", "Gäste WC"),
        ("Zimmer 01", "Zimmer 1"),
        ("Flur Erdgeschoss", "Flur EG"),
        ("EG", "Erdgeschoss"),
        ("Flur KG", "Flur UG"),
        ("Flur-EG", "flur eg"),
        ("Zimmer 1, 2. OG", "2. OG Zimmer 1"),
    ],
)
def test_similar_names(left: str, right: str) -> None:
    assert similar_names(left, right)
    assert similar_names(right, left)


@pytest.mark.parametrize(
    ("left", "right"),
    [
        ("Flur EG", "Flur OG"),
        ("Flur Erdgeschoss", "Flur Obergeschoss"),
        ("Flur Erdgeschoss", "Flur OG"),
        ("Kinderzimmer 1", "Kinderzimmer 2"),
        ("1. OG Zimmer 1", "1. OG Zimmer 2"),
        ("Raum 1.1", "Raum 1.2"),
        ("Kinderzimmer Max", "Kinderzimmer Mia"),
        ("Schlafzimmer", "Wohnzimmer"),
        ("Esszimmer", "Lesezimmer"),
        ("EG", "Flur EG"),
        ("WC", "EG"),
        ("Ba", "Bad"),
        ("!!!", "Flur"),
        ("!!!", "???"),
    ],
)
def test_different_names(left: str, right: str) -> None:
    assert not similar_names(left, right)
    assert not similar_names(right, left)


def test_markdown_of_a_name_is_escaped() -> None:
    assert escape_markdown("a|b [x](http://y) <b>") == (
        r"a\|b \[x\]\(http\:\/\/y\) \<b\>"
    )


# ── the dialog ─────────────────────────────────────────────────────────────


async def test_nothing_happens_without_the_dialog(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    await _setup(hass, gateway, {"01000001": "Flur"})

    assert _area_of(hass, "01000001") is None
    assert _area_names(hass) == set()


async def test_only_the_selected_device_is_assigned(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    entry = await _setup(
        hass,
        gateway,
        {"01000001": "Flur", "01000002": "Flur", "01000003": None, "01000004": 7},
    )
    options = dict(entry.options)
    hall = ar.async_get(hass).async_create("flur")
    gateway.requests.clear()

    flow = await _open_rooms(hass, entry)

    assert flow["step_id"] == "room_devices"
    assert flow["description_placeholders"]["devices"].splitlines() == [
        r"| switch\_4 | 7 | – | \+ 7 |",
        r"| switch\_1 | Flur | – | flur |",
        r"| switch\_2 | Flur | – | flur |",
        r"| switch\_3 | – | – | – |",
    ]
    # Nothing is preselected.
    assert flow["data_schema"]({}) == {
        "all_without_area": False,
        "devices_without_area": [],
    }
    assert _labels(flow, "devices_without_area") == [
        "switch_4 → + 7",
        "switch_1 → flur",
        "switch_2 → flur",
    ]

    done = await _submit(
        hass, flow, {"devices_without_area": [_device(hass, "01000002").id]}
    )

    assert done["type"] is FlowResultType.ABORT
    assert done["reason"] == "rooms_applied"
    assert done["description_placeholders"] == {
        "assigned": "1",
        "created": "0",
        "skipped": "0",
    }
    assert _device(hass, "01000002").area_id == hall.id
    assert _area_of(hass, "01000001") is None
    assert _area_names(hass) == {"flur"}
    # The gateway was only read, the options are the same.
    assert [method for method, _, _ in gateway.requests] == ["GET"]
    assert entry.options == options


async def test_all_devices_without_area_leaves_existing_areas_alone(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    entry = await _setup(
        hass,
        gateway,
        {"01000001": "Flur", "01000002": "Flur", "01000003": "Keller"},
    )
    _assign(hass, "01000002", ar.async_get(hass).async_create("Büro"))

    flow = await _open_rooms(hass, entry)
    flow = await _submit(hass, flow, {"area": "new_area"})
    assert _labels(flow, "devices_with_area") == ["switch_2: Büro → + Flur"]
    done = await _submit(hass, flow, {"all_without_area": True})

    assert done["description_placeholders"] == {
        "assigned": "2",
        "created": "2",
        "skipped": "0",
    }
    assert _area_of(hass, "01000001") == "Flur"
    assert _area_of(hass, "01000002") == "Büro"
    assert _area_of(hass, "01000003") == "Keller"


async def test_an_existing_area_is_replaced_only_when_selected(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    entry = await _setup(hass, gateway, {"01000001": "Flur", "01000002": "Flur"})
    office = ar.async_get(hass).async_create("Büro")
    _assign(hass, "01000001", office)
    _assign(hass, "01000002", office)

    flow = await _open_rooms(hass, entry)
    flow = await _submit(hass, flow, {"area": "new_area"})
    assert set(_fields(flow)) == {"devices_with_area"}
    await _submit(hass, flow, {"devices_with_area": [_device(hass, "01000001").id]})

    assert _area_of(hass, "01000001") == "Flur"
    assert _area_of(hass, "01000002") == "Büro"


async def test_no_selection_changes_nothing(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    entry = await _setup(hass, gateway, {"01000001": "Flur"})

    flow = await _open_rooms(hass, entry)
    done = await _submit(hass, flow, {})

    assert done["reason"] == "rooms_unchanged"
    assert _area_names(hass) == set()


async def test_a_device_that_was_not_offered_cannot_be_selected(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    entry = await _setup(hass, gateway, {"01000001": "Flur", "01000002": None})

    flow = await _open_rooms(hass, entry)
    with pytest.raises(InvalidData):
        await _submit(
            hass, flow, {"devices_without_area": [_device(hass, "01000002").id]}
        )


async def test_matching_devices_are_shown_but_not_offered(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    entry = await _setup(hass, gateway, {"01000001": "Diele"})
    _assign(
        hass,
        "01000001",
        ar.async_get(hass).async_create("Flur", aliases={"diele"}),
    )

    flow = await _open_rooms(hass, entry)

    assert flow["description_placeholders"]["devices"] == (
        r"| switch\_1 | Diele | Flur | ✓ |"
    )
    assert _fields(flow) == {}
    # Opening the step again without input shows it again.
    again = await hass.config_entries.options.async_configure(flow["flow_id"])
    assert again["step_id"] == "room_devices"


# ── similar names ──────────────────────────────────────────────────────────


async def test_a_listed_device_without_a_usable_id_is_ignored(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    entry = await _setup(hass, gateway, {"01000001": "Flur"})
    gateway.devices.insert(0, {"deviceId": ["01000002"], "location": "Bad"})

    flow = await _open_rooms(hass, entry)

    assert flow["step_id"] == "room_devices"
    assert _labels(flow, "devices_without_area") == ["switch_1 → + Flur"]


async def test_the_area_most_devices_are_in_is_preselected(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """A name such as "HWR" resembles nothing, but its devices are sorted."""
    entry = await _setup(
        hass,
        gateway,
        {f"0100000{number}": "HWR" for number in range(1, 6)},
    )
    areas = ar.async_get(hass)
    # Alphabetically first, but with fewer devices.
    cellar = areas.async_create("Abstellraum [alt]")
    utility = areas.async_create("Hauswirtschaftsraum")
    areas.async_create("Küche")
    _assign(hass, "01000001", cellar)
    for device_id in ("01000002", "01000003", "01000004"):
        _assign(hass, device_id, utility)

    flow = await _open_rooms(hass, entry)
    assert flow["step_id"] == "room"
    assert flow["description_placeholders"] == {
        "room": "HWR",
        "areas": r"Hauswirtschaftsraum: 3, Abstellraum \[alt\]: 1, –: 1",
    }
    assert _labels(flow, "area") == [
        "Hauswirtschaftsraum",
        "Abstellraum [alt]",
        "new_area",
        "leave_out",
    ]
    assert _default(flow) == "candidate_0"

    flow = await _submit(hass, flow, {})
    assert flow["description_placeholders"]["devices"].count("✓") == 3
    assert _labels(flow, "devices_without_area") == ["switch_5 → Hauswirtschaftsraum"]
    assert _labels(flow, "devices_with_area") == [
        "switch_1: Abstellraum [alt] → Hauswirtschaftsraum"
    ]
    await _submit(hass, flow, {"all_without_area": True})

    assert _area_of(hass, "01000005") == "Hauswirtschaftsraum"
    assert _area_of(hass, "01000001") == "Abstellraum [alt]"
    assert "HWR" not in _area_names(hass)


async def test_no_area_is_preselected_without_a_majority(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    entry = await _setup(hass, gateway, {"01000001": "Kochen", "01000002": "Kochen"})
    _assign(hass, "01000001", ar.async_get(hass).async_create("Küche"))

    flow = await _open_rooms(hass, entry)

    assert _labels(flow, "area") == ["Küche", "new_area", "leave_out"]
    assert _default(flow) is None


@pytest.mark.parametrize(
    ("room", "areas", "others"),
    [
        # One device may be there by mistake.
        ("Kochen", {"Küche": 1}, ()),
        # Another floor or number, whatever the words are.
        ("Bad OG", {"Badezimmer EG": 2}, ()),
        ("HWR 1", {"Hauswirtschaftsraum 2": 2}, ()),
        ("Flur OG", {"Flure EG": 2}, ()),
        # A shared word, but another room.
        ("Kinderzimmer Max", {"Kinderzimmer Mia": 2}, ()),
        # Another area has the name of the room.
        ("Wohnzimmer", {"Flur": 2}, ("Wohnzimmer EG",)),
        # Half of the devices is no majority.
        ("Kochen", {"Flur": 2, "Küche": 2}, ()),
    ],
)
async def test_no_area_is_preselected_when_something_speaks_against_it(
    hass: HomeAssistant,
    gateway: FakeGateway,
    room: str,
    areas: dict[str, int],
    others: tuple[str, ...],
) -> None:
    count = sum(areas.values()) + 1
    ids = [f"0100000{number}" for number in range(1, count + 1)]
    entry = await _setup(hass, gateway, dict.fromkeys(ids, room))
    registry = ar.async_get(hass)
    for name in others:
        registry.async_create(name)
    remaining = iter(ids)
    for name, devices in areas.items():
        area = registry.async_create(name)
        for _ in range(devices):
            _assign(hass, next(remaining), area)

    flow = await _open_rooms(hass, entry)

    assert flow["step_id"] == "room"
    assert _labels(flow, "area")[0] == next(iter(areas))
    assert _default(flow) is None


async def test_an_alias_of_another_area_prevents_the_preselection(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    ids = ("01000001", "01000002")
    entry = await _setup(hass, gateway, dict.fromkeys(ids, "Wohnzimmer"))
    registry = ar.async_get(hass)
    hall = registry.async_create("Flur")
    registry.async_create("Stube", aliases={"Wohnzimmer EG"})
    for device_id in ids:
        _assign(hass, device_id, hall)

    flow = await _open_rooms(hass, entry)

    assert _labels(flow, "area") == ["Flur", "Stube", "new_area", "leave_out"]
    assert _default(flow) is None


async def test_the_area_with_the_name_of_the_room_comes_first(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """The name decides, not where the devices are."""
    entry = await _setup(hass, gateway, {"01000001": "Bad"})
    areas = ar.async_get(hass)
    areas.async_create("Bad")
    _assign(hass, "01000001", areas.async_create("Flur"))

    flow = await _open_rooms(hass, entry)

    assert _labels(flow, "devices_with_area") == ["switch_1: Flur → Bad"]


async def test_a_similar_area_is_asked_about_and_used(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    entry = await _setup(hass, gateway, {"01000001": "Wohn_zimmer", "01000002": "Bad"})
    living = ar.async_get(hass).async_create("Wohnzimmer EG")
    gateway.devices[0]["location"] = "Wohnzimmer"

    # The room comes from a fresh device list.
    flow = await _open_rooms(hass, entry)

    assert flow["step_id"] == "room"
    assert flow["description_placeholders"] == {"room": "Wohnzimmer", "areas": "–: 1"}
    assert _labels(flow, "area") == ["Wohnzimmer EG", "new_area", "leave_out"]
    # Opening the step again without an answer asks again.
    again = await hass.config_entries.options.async_configure(flow["flow_id"])
    assert again["step_id"] == "room"
    # Nothing is preselected, and an empty answer is asked about again. The
    # field is optional: the frontend would tick the first area of a required one.
    (marker,) = flow["data_schema"].schema
    assert isinstance(marker, vol.Optional)
    empty = await _submit(hass, flow, {})
    assert empty["step_id"] == "room"
    assert empty["errors"] == {"area": "room_area_required"}
    flow = await _submit(hass, flow, {"area": "candidate_0"})
    assert flow["step_id"] == "room_devices"
    await _submit(hass, flow, {"all_without_area": True})

    assert _device(hass, "01000001").area_id == living.id
    assert _area_names(hass) == {"Wohnzimmer EG", "Bad"}


@pytest.mark.parametrize(
    ("choice", "area", "names"),
    [
        ("new_area", "Wohnzimmer", {"Wohnzimmer", "Wohnzimmer EG"}),
        ("leave_out", None, {"Wohnzimmer EG"}),
    ],
)
async def test_a_similar_area_can_be_declined(
    hass: HomeAssistant,
    gateway: FakeGateway,
    choice: str,
    area: str | None,
    names: set[str],
) -> None:
    entry = await _setup(hass, gateway, {"01000001": "Wohnzimmer"})
    ar.async_get(hass).async_create("Wohnzimmer EG")

    flow = await _submit(hass, await _open_rooms(hass, entry), {"area": choice})
    await _submit(
        hass, flow, {"all_without_area": True} if choice == "new_area" else {}
    )

    assert _area_of(hass, "01000001") == area
    assert _area_names(hass) == names


async def test_two_similar_rooms_can_share_one_new_area(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    entry = await _setup(
        hass, gateway, {"01000001": "Wohnzimmer", "01000002": "Wohnzimmer EG"}
    )

    flow = await _open_rooms(hass, entry)
    assert _labels(flow, "area")[0] == "+ Wohnzimmer"
    flow = await _submit(hass, flow, {"area": "candidate_0"})
    done = await _submit(hass, flow, {"all_without_area": True})

    assert done["description_placeholders"]["created"] == "1"
    assert _area_of(hass, "01000002") == "Wohnzimmer"
    assert _area_names(hass) == {"Wohnzimmer"}


async def test_a_room_already_in_a_similar_area_is_not_asked_about(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    entry = await _setup(hass, gateway, {"01000001": "Wohnzimmer"})
    _assign(hass, "01000001", ar.async_get(hass).async_create("Wohnzimmer EG"))

    flow = await _open_rooms(hass, entry)

    assert flow["step_id"] == "room_devices"
    assert flow["description_placeholders"]["devices"].endswith(
        r"| Wohnzimmer | Wohnzimmer EG | ✓ |"
    )


async def test_a_room_with_another_number_on_the_same_floor_is_another_room(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    entry = await _setup(hass, gateway, {"01000001": "1. OG Zimmer 1"})
    _assign(hass, "01000001", ar.async_get(hass).async_create("1. OG Zimmer 2"))

    flow = await _open_rooms(hass, entry)
    # The device is there, but the name says that it is another room.
    assert _default(flow) is None
    flow = await _submit(hass, flow, {"area": "new_area"})

    assert _labels(flow, "devices_with_area") == [
        "switch_1: 1. OG Zimmer 2 → + 1. OG Zimmer 1"
    ]


@pytest.mark.parametrize(
    ("room", "area"),
    [
        ("Zimmer 1, 2. OG", "Zimmer 2, 1. OG"),
        ("Zimmer 1", "1. OG Zimmer"),
        ("Zimmer 1", "1. OG Zimmer 2"),
    ],
)
async def test_numbers_that_may_mean_something_else_are_asked_about(
    hass: HomeAssistant, gateway: FakeGateway, room: str, area: str
) -> None:
    entry = await _setup(hass, gateway, {"01000001": room})
    _assign(hass, "01000001", ar.async_get(hass).async_create(area))

    flow = await _open_rooms(hass, entry)

    assert flow["step_id"] == "room"


async def test_a_device_in_a_merely_similar_area_can_be_moved(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """ "Hanna" looks like a typo of "Anna", but may be the wrong area."""
    entry = await _setup(hass, gateway, {"01000001": "Kinderzimmer Anna"})
    _assign(hass, "01000001", ar.async_get(hass).async_create("Kinderzimmer Hanna"))

    flow = await _open_rooms(hass, entry)
    assert flow["step_id"] == "room"
    flow = await _submit(hass, flow, {"area": "new_area"})

    assert _labels(flow, "devices_with_area") == [
        "switch_1: Kinderzimmer Hanna → + Kinderzimmer Anna"
    ]


async def test_an_alias_of_two_areas_is_asked_about(hass: HomeAssistant) -> None:
    registry = ar.async_get(hass)
    registry.async_create("Oben", aliases={"Galerie"})
    registry.async_create("Unten", aliases={"Galerie"})

    plan = async_plan_rooms(hass, [RoomDevice("x", "Lampe", "Galerie", None)], {})

    assert plan.question is not None
    assert [c.name for c in plan.question.candidates] == ["Oben", "Unten"]


def test_endless_words_are_not_compared_letter_by_letter() -> None:
    first, second = "a" * 400 + "b", "a" * 400 + "c"
    with patch.object(rooms, "SequenceMatcher") as matcher:
        assert not similar_names(first, second)
        assert similar_names(first, first)
    matcher.assert_not_called()


async def test_a_home_with_endless_rooms_is_not_compared_by_name(
    hass: HomeAssistant,
) -> None:
    """Every room would be compared with every other one before it."""
    areas = ar.async_get(hass)
    kitchen, hall = areas.async_create("Kueche"), areas.async_create("Flur")

    def plan(number: int) -> RoomPlan:
        many = [
            RoomDevice(str(at), "Lampe", f"Raum {at}", None) for at in range(number)
        ]
        return async_plan_rooms(
            hass,
            [
                RoomDevice("x", "Lampe", "Küche", None),
                RoomDevice("y", "Lampe", "Flur", None),
                RoomDevice("z", "Lampe", "Gang", hall.id),
                *many,
            ],
            {"gang": None},
        )

    asked = plan(10)
    assert asked.question is not None and asked.question.room == "Küche"
    with patch.object(rooms, "similar_names") as compared:
        shown = plan(rooms.MAX_COMPARED_ROOMS)
    compared.assert_not_called()
    assert shown.question is None
    targets = {change.device.registry_id: change.target for change in shown.changes}
    assert targets["x"].area_id is None
    assert targets["y"].area_id == hall.id != kitchen.id


# ── nothing to suggest, and changes in the meantime ────────────────────────


async def test_a_gateway_without_rooms(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    entry = await _setup(hass, gateway, {"01000001": None, "01000002": " \n"})

    assert (await _open_rooms(hass, entry))["reason"] == "no_rooms"
    gateway.status["/devices"] = 500
    assert (await _open_rooms(hass, entry))["reason"] == "rooms_unavailable"


async def test_known_rooms_are_not_offered_when_the_gateway_does_not_answer(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    entry = await _setup(hass, gateway, {"01000001": "Flur"})

    # An answer without a list is no answer either.
    gateway.responses["/devices"] = {"header": {"httpStatus": 200}}
    assert (await _open_rooms(hass, entry))["reason"] == "rooms_unavailable"
    gateway.status["/devices"] = 500
    assert (await _open_rooms(hass, entry))["reason"] == "rooms_unavailable"
    entry.runtime_data.coordinator._connection._set_available(False)
    assert (await _open_rooms(hass, entry))["reason"] == "rooms_unavailable"


async def test_refused_credentials_start_the_reauthentication(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    entry = await _setup(hass, gateway, {"01000001": "Flur"})
    gateway.status["/devices"] = 401

    assert (await _open_rooms(hass, entry))["reason"] == "rooms_unavailable"
    await hass.async_block_till_done()

    assert [
        flow["context"]["source"]
        for flow in hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    ] == ["reauth"]


async def test_the_dialog_does_not_bring_back_a_deleted_device(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    entry = await _setup(hass, gateway, {"01000001": "Flur", "01000002": "Flur"})
    deleted = _device(hass, "01000002")
    entry.runtime_data.coordinator.async_forget_device("01000002")
    dr.async_get(hass).async_remove_device(deleted.id)
    await hass.async_block_till_done()

    flow = await _open_rooms(hass, entry)
    await hass.async_block_till_done()

    assert _labels(flow, "devices_without_area") == ["switch_1 → + Flur"]
    assert "01000002" not in entry.runtime_data.coordinator.devices


async def test_the_integration_has_to_run(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    entry = await _setup(hass, gateway, {"01000001": "Wohnzimmer"})
    ar.async_get(hass).async_create("Wohnzimmer EG")
    flow = await _open_rooms(hass, entry)
    await hass.config_entries.async_unload(entry.entry_id)

    assert (await _submit(hass, flow, {"area": "new_area"}))["reason"] == (
        "entry_not_loaded"
    )
    assert (await _open_rooms(hass, entry))["reason"] == "entry_not_loaded"


async def test_a_device_deleted_on_the_gateway_is_not_shown(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    entry = await _setup(hass, gateway, {"01000001": "Flur", "01000002": "Flur"})
    gateway.devices.pop()
    entry.runtime_data.coordinator._inventory.mark_deleted({"deviceId": "01000002"})

    flow = await _open_rooms(hass, entry)

    assert _labels(flow, "devices_without_area") == ["switch_1 → + Flur"]


async def test_only_the_dialog_takes_a_missing_room_as_none(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    entry = await _setup(hass, gateway, {"01000001": "Flur\n1", "01000002": "Bad"})
    coordinator = entry.runtime_data.coordinator
    device = coordinator.devices["01000001"]
    del gateway.devices[0]["location"]

    # The event stream's list may leave fields out.
    await coordinator._inventory.async_refresh()
    assert device.location == "Flur 1"
    flow = await _open_rooms(hass, entry)

    assert device.location == ""
    assert _labels(flow, "devices_without_area") == ["switch_2 → + Bad"]


async def test_a_room_cleared_on_the_gateway_is_forgotten(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    entry = await _setup(hass, gateway, {"01000001": "Flur"})
    gateway.devices[0]["location"] = ""

    assert (await _open_rooms(hass, entry))["reason"] == "no_rooms"


async def test_the_name_for_no_room_makes_no_area(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """Firmware 1.21.31 gives it to every device without a room."""
    rooms_ = {"01000001": "Raum<unbenannt>", "01000002": " Raum<unbenannt> "}
    entry = await _setup(hass, gateway, rooms_)
    assert {d.location for d in entry.runtime_data.coordinator.devices.values()} == {""}
    assert (await _open_rooms(hass, entry))["reason"] == "no_rooms"

    gateway.devices[0]["location"] = "Flur"
    flow = await _open_rooms(hass, entry)
    assert _labels(flow, "devices_without_area") == ["switch_1 → + Flur"]


async def test_rooms_only_of_devices_home_assistant_does_not_have(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    entry = await _setup(hass, gateway, {"01000001": "Flur"})
    dr.async_get(hass).async_remove_device(_device(hass, "01000001").id)

    assert (await _open_rooms(hass, entry))["reason"] == "rooms_without_device"


@pytest.mark.parametrize("reload", [True, False])
async def test_a_reload_while_the_gateway_answers_ends_the_dialog(
    hass: HomeAssistant, gateway: FakeGateway, reload: bool
) -> None:
    """The former coordinator must not take the late answer."""
    entry = await _setup(hass, gateway, {"01000001": "Flur"})
    former = entry.runtime_data.coordinator
    release = asyncio.Event()
    asked = asyncio.Event()

    async def hold(method: str, path: str, _body: Any) -> None:
        if path == "/devices" and not asked.is_set():
            asked.set()
            await release.wait()

    gateway.on_request = hold
    dialog = hass.async_create_task(_open_rooms(hass, entry))
    await asyncio.wait_for(asked.wait(), 5)
    if reload:
        await hass.config_entries.async_reload(entry.entry_id)
    else:
        await hass.config_entries.async_unload(entry.entry_id)
    former.devices["01000001"].location = "before"
    release.set()
    assert (await dialog)["reason"] == "entry_not_loaded"
    assert former.devices["01000001"].location == "before"


async def test_a_change_in_the_meantime_is_not_overwritten(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    entry = await _setup(hass, gateway, {"01000001": "Flur", "01000002": "Flur"})
    flow = await _open_rooms(hass, entry)
    registry = ar.async_get(hass)
    _assign(hass, "01000001", registry.async_create("Büro"))
    # Created by hand while the dialog was open: used, not created twice.
    registry.async_create("Flur")

    done = await _submit(hass, flow, {"all_without_area": True})

    assert done["description_placeholders"] == {
        "assigned": "1",
        "created": "0",
        "skipped": "1",
    }
    assert _area_of(hass, "01000001") == "Büro"
    assert _area_of(hass, "01000002") == "Flur"


async def test_a_deleted_device_or_area_is_skipped(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    await _setup(hass, gateway, {"01000001": "Flur"})
    known = RoomDevice(_device(hass, "01000001").id, "a", "Flur", None)

    result = async_apply_changes(
        hass,
        [
            RoomChange(RoomDevice("gone", "b", "Flur", None), RoomTarget(None, "Flur")),
            RoomChange(known, RoomTarget("gone", "Flur")),
        ],
    )

    assert (result.assigned, result.created, result.skipped) == (0, 0, 2)
    assert _area_names(hass) == set()
