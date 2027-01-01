"""Floor plans: pictures of the floors and where the devices are on them.

Everything stays in Home Assistant, in the private storage of the integration.
A picture of a home is only ever sent to an administrator over the signed-in
connection of the page; it has no address of its own.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import hashlib
import json
import logging
import re
import secrets
from collections.abc import AsyncIterator, Callable, Mapping
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Final, NotRequired, TypedDict

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import STORAGE_DIR
from homeassistant.util.hass_dict import HassKey

from ..const import CONF_EAG_ID, DOMAIN
from ..coordinator import OpusGreenNetCoordinator
from ..stores import Store

_LOGGER = logging.getLogger(__name__)

STORE_KEY: Final = f"{DOMAIN}.floor_plan"
STORE_VERSION: Final = 1
# Enough for a house with several apartments.
MAX_FLOORS: Final = 40
MAX_ROOMS: Final = 60
# Signs of an electrical plan that no device was put on yet.
MAX_SIGNS: Final = 300
SIGN_KINDS: Final = frozenset(
    {
        "light",
        "button",
        "switch",
        "socket",
        "cover",
        "motion",
        "smoke",
        "handle",
        "panel",
    }
)
# Windows and doors in the walls, with or without a device.
MAX_OPENINGS: Final = 200
# A roof window lies in the room, not in a wall.
OPENING_KINDS: Final = frozenset({"window", "door", "blind", "roof", "roof_blind"})
MIN_CORNERS: Final = 3
MAX_CORNERS: Final = 24
# Twice the smallest area of a room with corners, as a share of the sheet.
MIN_AREA: Final = 0.0001
MAX_NAME_LENGTH: Final = 60
# Home Assistant takes messages of up to 4 MiB, and base64 adds a third. The
# page makes a picture smaller until it fits.
MAX_IMAGE_BYTES: Final = 1_500_000
IMAGE_SIDES: Final = range(1, 4001)
# The page turns every picture into this format, which also drops what a photo
# says about where it was taken.
JPEG_START: Final = b"\xff\xd8\xff"
# Stands for the gateway among the device IDs.
GATEWAY: Final = "gateway"
# In front of the address of a wall switch or sensor that is only known from link
# tables. The page gets a random key for it, a file does not hold it.
RADIO: Final = "radio:"
# Width to height of a floor that never had a picture.
SHEET_RATIO: Final = 1.3333
# What a file with plans says it is, so that no other file is taken for one.
EXPORT_FORMAT: Final = "opus-greennet-floor-plan"
EXPORT_VERSION: Final = 1
_ID_RE = re.compile("[0-9a-f]{16}")
# What is drawn on a floor and turns with its picture.
_DRAWN: Final = ("rooms", "signs", "openings")
_DEVICE_RE = re.compile("[0-9A-F]{8}")
# One change at a time, so none is lost.
DATA_LOCK: HassKey[asyncio.Lock] = HassKey(f"{DOMAIN}_floor_plan_lock")

type Place = list[float]


class Image(TypedDict):
    """A picture that is saved in a file of its own."""

    id: str
    width: int
    height: int


class Room(TypedDict):
    """A drawn room: left, top, right and bottom as shares of the picture.

    Several with the same name are shown as one room. Without corners it is a
    rectangle. Corners go clockwise; a third number makes one round: how far from
    the corner the curve begins, as a share of the height of the sheet.
    """

    name: str
    box: list[float]
    corners: NotRequired[list[list[float]]]


class Sign(TypedDict):
    """A sign of an electrical plan: what it stands for and where it is."""

    kind: str
    at: Place


class Opening(TypedDict):
    """A window or a door: its middle and its width in heights of the sheet.

    The page puts it into the nearest wall, so it goes along with that wall. A roof
    window stays where it is, over its room.
    """

    kind: str
    at: Place
    wide: float


class Floor(TypedDict):
    """One floor. A place is a share of the width and of the height."""

    id: str
    name: str
    # The apartment or building it belongs to; empty in a home that has only one.
    unit: str
    image: Image | None
    # Width to height; stays when the picture goes, or the rooms would be warped.
    ratio: float
    # Whether only the drawn rooms are shown.
    image_hidden: bool
    rooms: list[Room]
    places: dict[str, Place]
    signs: NotRequired[list[Sign]]
    openings: NotRequired[list[Opening]]


class Picture(TypedDict):
    """A picture as it travels: JPEG as base64 and its size."""

    data: str
    width: int
    height: int


class SavedFloor(TypedDict):
    """A floor as a file or a backup holds it: with its picture, without IDs."""

    name: str
    unit: str
    ratio: float
    image_hidden: bool
    rooms: list[Room]
    places: dict[str, Place]
    signs: NotRequired[list[Sign]]
    openings: NotRequired[list[Opening]]
    picture: Picture | None


class FileFloor(SavedFloor):
    """A floor in a file: also what is kept elsewhere for the devices on it."""

    # Devices of other brands on the house dashboard, by their ID in Home Assistant.
    others: NotRequired[dict[str, Place]]
    # What the devices are called, to name those that do not exist any more.
    names: NotRequired[dict[str, str]]
    # Outputs that an alarm system hangs on, as device ID and channel.
    alarms: NotRequired[list[str]]


class FloorPlanError(Exception):
    """A change that was not made; the page has a text for each code."""

    def __init__(self, code: str) -> None:
        """Keep the code."""
        super().__init__(code)
        self.code = code


def _store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    # Not named after the gateway's ID: that is its factory password and Home
    # Assistant logs the name of a file it cannot write.
    return Store(hass, STORE_VERSION, f"{STORE_KEY}.{entry_id}", private=True)


def _image_store(
    hass: HomeAssistant, entry_id: str, image_id: str
) -> Store[dict[str, str]]:
    return Store(
        hass, STORE_VERSION, f"{STORE_KEY}_image.{entry_id}.{image_id}", private=True
    )


def clean_name(value: object) -> str | None:
    """Return a name on one line, None for one that cannot be used."""
    if not isinstance(value, str):
        return None
    name = " ".join("".join(c if c.isprintable() else " " for c in value).split())
    return name if len(name) <= MAX_NAME_LENGTH else None


def valid_place(value: object, length: int = 2) -> Place | None:
    """Return a place on the picture, None for anything else."""
    if not isinstance(value, list) or len(value) != length:
        return None
    # Not a number and numbers of any size fail the comparison as well.
    if any(type(share) not in (int, float) or not 0 <= share <= 1 for share in value):
        return None
    return [round(float(share), 4) for share in value]


def _valid_corners(value: object) -> list[list[float]] | None:
    """Return the corners of a room, None if they make no shape."""
    if not isinstance(value, list) or not MIN_CORNERS <= len(value) <= MAX_CORNERS:
        return None
    corners = []
    for item in value:
        length = len(item) if isinstance(item, list) else 0
        if length not in (2, 3) or (corner := valid_place(item, length)) is None:
            return None
        corners.append(corner)
    around = zip(corners, [*corners[1:], corners[0]], strict=True)
    area = sum(x * v - u * y for (x, y, *_), (u, v, *_) in around)
    if abs(area) < MIN_AREA:
        return None
    # Clockwise, as the page expects them.
    return corners if area > 0 else corners[::-1]


def valid_rooms(value: object) -> list[Room] | None:
    """Return drawn rooms, None if one of them is none."""
    if not isinstance(value, list) or len(value) > MAX_ROOMS:
        return None
    rooms: list[Room] = []
    for item in value:
        if not isinstance(item, Mapping):
            return None
        name, box = clean_name(item.get("name")), valid_place(item.get("box"), 4)
        if name is None or box is None or box[0] >= box[2] or box[1] >= box[3]:
            return None
        room: Room = {"name": name, "box": box}
        if (value_corners := item.get("corners")) is not None:
            if (corners := _valid_corners(value_corners)) is None:
                return None
            across, down = [x for x, *_ in corners], [y for _, y, *_ in corners]
            # The box always is the one around the corners.
            room["box"] = [min(across), min(down), max(across), max(down)]
            room["corners"] = corners
        rooms.append(room)
    return rooms


def valid_signs(value: object) -> list[Sign] | None:
    """Return the signs of an electrical plan, None if one of them is none."""
    if not isinstance(value, list) or len(value) > MAX_SIGNS:
        return None
    signs: list[Sign] = []
    for item in value:
        if not isinstance(item, Mapping):
            return None
        kind, at = item.get("kind"), valid_place(item.get("at"))
        if not isinstance(kind, str) or kind not in SIGN_KINDS or at is None:
            return None
        signs.append({"kind": kind, "at": at})
    return signs


def valid_openings(value: object) -> list[Opening] | None:
    """Return windows and doors as they can be kept, None if one of them is none."""
    if not isinstance(value, list) or len(value) > MAX_OPENINGS:
        return None
    openings: list[Opening] = []
    for item in value:
        if not isinstance(item, Mapping):
            return None
        kind, at, wide = item.get("kind"), valid_place(item.get("at")), item.get("wide")
        if (
            not isinstance(kind, str)
            or kind not in OPENING_KINDS
            or at is None
            or isinstance(wide, bool)
            or not isinstance(wide, int | float)
            or not 0 < wide <= 1
        ):
            return None
        openings.append({"kind": kind, "at": at, "wide": float(wide)})
    return openings


def valid_device(value: object) -> str | None:
    """Return what can have a place, in upper case like the stored IDs."""
    if not isinstance(value, str):
        return None
    if value == GATEWAY:
        return value
    prefix = RADIO if value.startswith(RADIO) else ""
    address = value.removeprefix(prefix).upper()
    return f"{prefix}{address}" if _DEVICE_RE.fullmatch(address) else None


def _spellings(device: str) -> set[str]:
    """Return how the place of a device can be stored, listed or only linked."""
    address = device.removeprefix(RADIO)
    return {address, f"{RADIO}{address}"}


def _by_now(
    hass: HomeAssistant, entry_id: str, places: dict[str, Place]
) -> dict[str, Place]:
    """Return the places, with the senders the gateway lists by now as devices."""
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None or entry.state is not ConfigEntryState.LOADED:
        return places
    listed = {key.upper() for key in entry.runtime_data.coordinator.devices}
    # The ID of a gateway is its first password and is not written down.
    listed -= {
        str(other.data.get(CONF_EAG_ID, "")).upper()
        for other in hass.config_entries.async_entries(DOMAIN)
    }
    shown = {key: at for key, at in places.items() if not key.startswith(RADIO)}
    for key in places.keys() - shown.keys():
        address = key.removeprefix(RADIO)
        shown.setdefault(address if address in listed else key, places[key])
    return shown


def placeable(coordinator: OpusGreenNetCoordinator) -> set[str]:
    """Return what can have a place besides the gateway.

    These are the devices of the gateway, and the senders their link tables name.
    """
    devices = {device_id.upper() for device_id in coordinator.devices}
    return devices | {
        f"{RADIO}{linked.device_id.upper()}"
        for device in coordinator.devices.values()
        if device.link_tables is not None
        for linked in device.link_tables.inbound
        if linked.device_id.upper() not in devices
    }


def _valid_image(value: object) -> Image | None:
    if not isinstance(value, Mapping):
        return None
    image_id, width, height = (value.get(key) for key in ("id", "width", "height"))
    if (
        not isinstance(image_id, str)
        or not _ID_RE.fullmatch(image_id)
        or type(width) is not int
        or type(height) is not int
        or width not in IMAGE_SIDES
        or height not in IMAGE_SIDES
    ):
        return None
    return {"id": image_id, "width": width, "height": height}


def _valid_ratio(value: object) -> float:
    # A file can hold anything, also true or not a number.
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return SHEET_RATIO
    return round(float(value), 4) if 0.05 <= value <= 20 else SHEET_RATIO


def valid_floors(value: object) -> list[Floor]:
    """Return the usable floors; a file can hold anything."""
    floors: list[Floor] = []
    stored = value.get("floors") if isinstance(value, Mapping) else None
    for item in stored if isinstance(stored, list) else []:
        if not isinstance(item, Mapping):
            continue
        floor_id, name, places = (item.get(key) for key in ("id", "name", "places"))
        if (
            not isinstance(floor_id, str)
            or not _ID_RE.fullmatch(floor_id)
            or not isinstance(name, str)
        ):
            continue
        found = {
            device: place
            for key, at in (places if isinstance(places, Mapping) else {}).items()
            if (device := valid_device(key)) and (place := valid_place(at))
        }
        floor: Floor = {
            "id": floor_id,
            "name": name,
            "unit": clean_name(item.get("unit")) or "",
            "image": _valid_image(item.get("image")),
            "ratio": _valid_ratio(item.get("ratio")),
            "image_hidden": item.get("image_hidden") is True,
            "rooms": valid_rooms(item.get("rooms")) or [],
            "places": found,
        }
        if signs := valid_signs(item.get("signs")):
            floor["signs"] = signs
        if openings := valid_openings(item.get("openings")):
            floor["openings"] = openings
        floors.append(floor)
    return floors


async def async_floors(hass: HomeAssistant, entry_id: str) -> list[Floor]:
    """Read the floors of a gateway."""
    try:
        return valid_floors(await _store(hass, entry_id).async_load())
    except (OSError, HomeAssistantError, NotImplementedError) as err:
        _LOGGER.debug("The floor plan could not be read: %s", type(err).__name__)
        # The last one: a file of a newer version. It must not be overwritten.
        raise FloorPlanError("unreadable") from err


@asynccontextmanager
async def _changing(hass: HomeAssistant, entry_id: str) -> AsyncIterator[list[Floor]]:
    """Hand out the floors and save them if they were changed."""
    async with hass.data.setdefault(DATA_LOCK, asyncio.Lock()):
        if hass.config_entries.async_get_entry(entry_id) is None:
            # Removed in the meantime, and its files with it.
            raise FloorPlanError("not_found")
        floors = await async_floors(hass, entry_id)
        yield floors
        try:
            await _store(hass, entry_id).async_save({"floors": floors})
            # A file that cannot be written is only logged (see stores.py).
            saved = valid_floors(await _store(hass, entry_id).async_load()) == floors
        except (OSError, HomeAssistantError) as err:
            raise FloorPlanError("save_failed") from err
        if not saved:
            raise FloorPlanError("save_failed")


def revisions(floor: Floor) -> dict[str, str]:
    """Return a short mark for each part of a floor that is saved as a whole.

    A page sends back the marks it read. So a list that is older than the one
    saved here is noticed, and does not replace what somebody else drew.
    """
    parts = {
        "image": [floor["image"], floor["ratio"]],
        "rooms": floor["rooms"],
        "signs": floor.get("signs", []),
        "openings": floor.get("openings", []),
    }
    return {
        part: hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()[
            :16
        ]
        for part, value in parts.items()
    }


def _unchanged(floor: Floor, known: Mapping[str, Any] | None, *parts: str) -> None:
    """Refuse a change that was made to something else than what is saved.

    A page from before an update sends no marks.
    """
    if known is None:
        return
    now = revisions(floor)
    if any(known.get(part) != now[part] for part in parts):
        raise FloorPlanError("changed")


def _floor(floors: list[Floor], floor_id: str) -> Floor:
    for floor in floors:
        if floor["id"] == floor_id:
            return floor
    raise FloorPlanError("not_found")


async def async_save_floor(
    hass: HomeAssistant,
    entry_id: str,
    floor_id: str | None,
    name: str,
    unit: str | None = None,
) -> str:
    """Add a floor or give it another name, and return its ID.

    Without ``unit`` a floor stays in its apartment, and a new one has none.
    """
    async with _changing(hass, entry_id) as floors:
        if floor_id is not None:
            floor = _floor(floors, floor_id)
            floor["name"] = name
            if unit is not None:
                floor["unit"] = unit
            return floor_id
        if len(floors) >= MAX_FLOORS:
            raise FloorPlanError("too_many")
        new_id = secrets.token_hex(8)
        floors.append(
            {
                "id": new_id,
                "name": name,
                "unit": unit or "",
                "image": None,
                "ratio": SHEET_RATIO,
                "image_hidden": False,
                "rooms": [],
                "places": {},
            }
        )
    return new_id


async def async_move_floor(
    hass: HomeAssistant, entry_id: str, floor_id: str, to: int
) -> None:
    """Put a floor at another place in the order."""
    async with _changing(hass, entry_id) as floors:
        floor = _floor(floors, floor_id)
        floors.remove(floor)
        floors.insert(max(0, min(to, len(floors))), floor)


async def async_remove_floor(hass: HomeAssistant, entry_id: str, floor_id: str) -> None:
    """Remove a floor with its picture and all places on it."""
    async with _changing(hass, entry_id) as floors:
        floor = _floor(floors, floor_id)
        floors.remove(floor)
    await _async_drop_image(hass, entry_id, floor["image"])


async def async_set_rooms(
    hass: HomeAssistant,
    entry_id: str,
    floor_id: str,
    rooms: list[Room],
    hidden: bool,
    known: Mapping[str, Any] | None = None,
) -> dict[str, str]:
    """Replace the drawn rooms of a floor; ``hidden`` shows them alone."""
    async with _changing(hass, entry_id) as floors:
        floor = _floor(floors, floor_id)
        _unchanged(floor, known, "rooms")
        floor["rooms"], floor["image_hidden"] = rooms, hidden
    return revisions(floor)


async def async_set_signs(
    hass: HomeAssistant,
    entry_id: str,
    floor_id: str,
    signs: list[Sign],
    known: Mapping[str, Any] | None = None,
) -> dict[str, str]:
    """Replace the signs of a floor that wait for their devices."""
    async with _changing(hass, entry_id) as floors:
        floor = _floor(floors, floor_id)
        _unchanged(floor, known, "signs")
        floor.pop("signs", None)
        if signs:
            floor["signs"] = signs
    return revisions(floor)


async def async_set_openings(
    hass: HomeAssistant,
    entry_id: str,
    floor_id: str,
    openings: list[Opening],
    known: Mapping[str, Any] | None = None,
) -> dict[str, str]:
    """Replace the windows and doors of a floor."""
    async with _changing(hass, entry_id) as floors:
        floor = _floor(floors, floor_id)
        _unchanged(floor, known, "openings")
        floor.pop("openings", None)
        if openings:
            floor["openings"] = openings
    return revisions(floor)


async def async_place(
    hass: HomeAssistant, entry_id: str, floor_id: str, device: str, at: Place | None
) -> None:
    """Put a device on a floor, where it is the only time; None takes it away."""
    async with _changing(hass, entry_id) as floors:
        floor = _floor(floors, floor_id)
        # The gateway can have got to know a sender since it was placed.
        same = _spellings(device)
        for other in floors if at is not None else [floor]:
            for key in same & other["places"].keys():
                del other["places"][key]
        if at is None:
            return
        floor["places"][device] = at


async def async_rename_device(
    hass: HomeAssistant, entry_id: str, old: str, new: str
) -> None:
    """Give the place of a device to the one that took over from it.

    A replacement that has a place of its own keeps that one, and the old device
    keeps its place too: an undo then finds everything as it was.
    """
    old, new = old.upper(), new.upper()
    try:
        if not any(
            old in floor["places"] for floor in await async_floors(hass, entry_id)
        ):
            return
        async with _changing(hass, entry_id) as floors:
            if any(new in floor["places"] for floor in floors):
                return
            for floor in floors:
                if (at := floor["places"].pop(old, None)) is not None:
                    floor["places"][new] = at
    except FloorPlanError as err:
        # The devices are exchanged anyway; the place can be set again by hand.
        _LOGGER.warning("The floor plan could not be changed: %s", err.code)


async def async_forget_device(
    hass: HomeAssistant, entry_id: str, device_id: str
) -> None:
    """Take a device that was removed from Home Assistant off all floors."""
    try:
        if not any(
            device_id.upper() in floor["places"]
            for floor in await async_floors(hass, entry_id)
        ):
            return
        async with _changing(hass, entry_id) as floors:
            for floor in floors:
                floor["places"].pop(device_id.upper(), None)
    except FloorPlanError as err:
        # The device goes anyway; the page shows its place as unknown.
        _LOGGER.warning("The floor plan could not be changed: %s", err.code)


def _decoded(data: str) -> bytes:
    """Return the picture, or say why it is none."""
    if len(data) > MAX_IMAGE_BYTES * 4 / 3 + 4:
        raise FloorPlanError("too_large")
    try:
        content = base64.b64decode(data, validate=True)
    except (binascii.Error, ValueError) as err:
        raise FloorPlanError("no_image") from err
    if not content.startswith(JPEG_START):
        raise FloorPlanError("no_image")
    return content


def _turned(floor: Floor) -> None:
    """Turn all that is on a floor a quarter clockwise, as its picture is turned.

    Widths and curves are shares of the height, which is the old width now.
    """
    ratio = floor["ratio"]

    def place(at: Place) -> Place:
        return [round(1 - at[1], 4), at[0]]

    def length(value: float) -> float:
        return round(min(1.0, value / ratio), 4)

    for room in floor["rooms"]:
        left, top, right, bottom = room["box"]
        room["box"] = [round(1 - bottom, 4), left, round(1 - top, 4), right]
        if "corners" in room:
            room["corners"] = [
                [*place(corner[:2]), *(length(curve) for curve in corner[2:])]
                for corner in room["corners"]
            ]
    floor["places"] = {device: place(at) for device, at in floor["places"].items()}
    for sign in floor.get("signs", []):
        sign["at"] = place(sign["at"])
    for opening in floor.get("openings", []):
        opening["at"] = place(opening["at"])
        opening["wide"] = length(opening["wide"])
    floor["ratio"] = _valid_ratio(1 / ratio)


async def async_set_image(
    hass: HomeAssistant,
    entry_id: str,
    floor_id: str,
    picture: tuple[str, int, int] | None,
    *,
    turned: int = 0,
    known: Mapping[str, Any] | None = None,
) -> tuple[Image | None, dict[str, str]]:
    """Give a floor a picture (data, width, height) or none; the places stay.

    ``turned`` says that it is the old picture turned by so many quarters
    clockwise: then rooms, places, signs, windows and doors turn with it in the
    same step.
    """
    image: Image | None = None
    data = ""
    if picture is not None:
        data, width, height = picture
        _decoded(data)
        image = _valid_image(
            {"id": secrets.token_hex(8), "width": width, "height": height}
        )
        if image is None:
            raise FloorPlanError("no_image")
    old: Image | None = None
    try:
        async with _changing(hass, entry_id) as floors:
            floor = _floor(floors, floor_id)
            # Turned twice, for example from two pages, it would lie wrong.
            _unchanged(floor, known, "image", *(_DRAWN if turned else ()))
            if image is not None:
                # First the picture, so that no floor names one that is missing.
                store = _image_store(hass, entry_id, image["id"])
                try:
                    await store.async_save({"data": data})
                except (OSError, HomeAssistantError) as err:
                    raise FloorPlanError("save_failed") from err
                if await async_image(hass, entry_id, image["id"]) != data:
                    raise FloorPlanError("save_failed")
            if turned:
                if (floor["image"] is None) != (image is None):
                    raise FloorPlanError("no_image")
                for _ in range(turned % 4):
                    _turned(floor)
            old, floor["image"] = floor["image"], image
            if image is not None:
                floor["ratio"] = _valid_ratio(image["width"] / image["height"])
            # A new picture is shown, or nobody could see whether the rooms fit.
            if not turned:
                floor["image_hidden"] = False
    except FloorPlanError:
        await _async_drop_image(hass, entry_id, image)
        raise
    await _async_drop_image(hass, entry_id, old)
    return image, revisions(floor)


async def async_image(hass: HomeAssistant, entry_id: str, image_id: str) -> str | None:
    """Return a picture as base64, None if it is not there."""
    if not _ID_RE.fullmatch(image_id):
        return None
    try:
        saved = await _image_store(hass, entry_id, image_id).async_load()
    except (OSError, HomeAssistantError, NotImplementedError) as err:
        _LOGGER.debug("A picture could not be read: %s", type(err).__name__)
        return None
    data = saved.get("data") if isinstance(saved, Mapping) else None
    return data if isinstance(data, str) else None


async def _async_drop_image(
    hass: HomeAssistant, entry_id: str, image: Image | None
) -> None:
    if image is None:
        return
    try:
        await _image_store(hass, entry_id, image["id"]).async_remove()
    except OSError as err:
        _LOGGER.warning(
            "A picture of a floor could not be deleted: %s", type(err).__name__
        )


async def async_export(hass: HomeAssistant, entry_id: str) -> list[SavedFloor]:
    """Return all floors of a gateway with their pictures, for a file or a backup."""
    return [saved for _, saved in await async_export_by_id(hass, entry_id)]


async def async_export_by_id(
    hass: HomeAssistant, entry_id: str
) -> list[tuple[str, SavedFloor]]:
    """Return all floors with their pictures, each with its ID.

    No change comes in between: a picture that is replaced right then would be
    gone before it is read.
    """
    async with hass.data.setdefault(DATA_LOCK, asyncio.Lock()):
        return await _exported(hass, entry_id)


async def _exported(hass: HomeAssistant, entry_id: str) -> list[tuple[str, SavedFloor]]:
    saved: list[tuple[str, SavedFloor]] = []
    for floor in await async_floors(hass, entry_id):
        picture: Picture | None = None
        if (image := floor["image"]) is not None and (
            data := await async_image(hass, entry_id, image["id"])
        ) is not None:
            picture = {"data": data, "width": image["width"], "height": image["height"]}
        kept: SavedFloor = {
            "name": floor["name"],
            "unit": floor["unit"],
            "ratio": floor["ratio"],
            "image_hidden": floor["image_hidden"],
            "rooms": floor["rooms"],
            "places": _by_now(hass, entry_id, floor["places"]),
            "picture": picture,
        }
        if signs := floor.get("signs"):
            kept["signs"] = signs
        if openings := floor.get("openings"):
            kept["openings"] = openings
        saved.append((floor["id"], kept))
    return saved


def valid_saved(value: object) -> SavedFloor | None:
    """Return a floor from a file as it can be kept, None if it is none."""
    if not isinstance(value, Mapping) or not (name := clean_name(value.get("name"))):
        return None
    rooms = valid_rooms(value.get("rooms", []))
    places = value.get("places", {})
    picture = value.get("picture")
    if rooms is None or not isinstance(places, Mapping):
        return None
    kept: Picture | None = None
    if picture is not None:
        if not isinstance(picture, Mapping) or not isinstance(picture.get("data"), str):
            return None
        size = _valid_image({**picture, "id": "0" * 16})
        if size is None:
            return None
        try:
            _decoded(picture["data"])
        except FloorPlanError:
            return None
        kept = {
            "data": picture["data"],
            "width": size["width"],
            "height": size["height"],
        }
    floor: SavedFloor = {
        "name": name,
        "unit": clean_name(value.get("unit")) or "",
        "ratio": _valid_ratio(value.get("ratio")),
        "image_hidden": value.get("image_hidden") is True,
        "rooms": rooms,
        "places": {
            device: place
            for key, at in places.items()
            if (device := valid_device(key)) and (place := valid_place(at))
        },
        "picture": kept,
    }
    if signs := valid_signs(value.get("signs")):
        floor["signs"] = signs
    if openings := valid_openings(value.get("openings")):
        floor["openings"] = openings
    return floor


def same_floor(one: Mapping[str, Any], other: Mapping[str, Any]) -> bool:
    """Whether two floors are the same one for the user: apartment and name."""
    return (one["unit"].casefold(), one["name"].casefold()) == (
        other["unit"].casefold(),
        other["name"].casefold(),
    )


async def async_import(
    hass: HomeAssistant,
    entry_id: str,
    saved: SavedFloor,
    *,
    replace: bool,
    known: Callable[[str], bool],
    move: bool = True,
    keep_senders: bool = False,
) -> tuple[str, int]:
    """Add a floor from a file or a backup; return its ID and the devices left out.

    With ``replace`` it takes the place of the floor with the same name in the same
    apartment. A device that is not ``known`` here gets no place. Without ``move``
    one that is on another floor stays there. With ``keep_senders`` those that only
    link tables name stay on a floor that is replaced: a file does not hold them.
    """
    places = {
        device: at
        for device, at in saved["places"].items()
        if device == GATEWAY or known(device)
    }
    senders: dict[str, Place] = {}
    image: Image | None = None
    if (picture := saved["picture"]) is not None:
        image = {
            "id": secrets.token_hex(8),
            "width": picture["width"],
            "height": picture["height"],
        }
    old: Image | None = None
    try:
        async with _changing(hass, entry_id) as floors:
            present = next(
                (floor for floor in floors if replace and same_floor(floor, saved)),
                None,
            )
            if present is None and len(floors) >= MAX_FLOORS:
                raise FloorPlanError("too_many")
            if image is not None and picture is not None:
                # First the picture, so that no floor names one that is missing.
                try:
                    await _image_store(hass, entry_id, image["id"]).async_save(
                        {"data": picture["data"]}
                    )
                except (OSError, HomeAssistantError) as err:
                    raise FloorPlanError("save_failed") from err
                if await async_image(hass, entry_id, image["id"]) != picture["data"]:
                    raise FloorPlanError("save_failed")
            if keep_senders and present is not None:
                senders = {
                    key: at
                    for key, at in present["places"].items()
                    if key.startswith(RADIO) and key.removeprefix(RADIO) not in places
                }
            for other in floors:
                # A device is on one floor only.
                if move or other is present:
                    for device in places:
                        for key in _spellings(device):
                            other["places"].pop(key, None)
                else:
                    for device in other["places"]:
                        for key in _spellings(device):
                            places.pop(key, None)
            floor: Floor = {
                "id": present["id"] if present else secrets.token_hex(8),
                "name": saved["name"],
                "unit": saved["unit"],
                "image": image,
                # A picture decides it, whatever the file says.
                "ratio": saved["ratio"]
                if image is None
                else _valid_ratio(image["width"] / image["height"]),
                # Without rooms there would be nothing to see.
                "image_hidden": saved["image_hidden"] and bool(saved["rooms"]),
                "rooms": saved["rooms"],
                "places": {**places, **senders},
            }
            if signs := saved.get("signs"):
                floor["signs"] = signs
            if openings := saved.get("openings"):
                floor["openings"] = openings
            if present is None:
                floors.append(floor)
            else:
                old = present["image"]
                floors[floors.index(present)] = floor
    except FloorPlanError:
        await _async_drop_image(hass, entry_id, image)
        raise
    await _async_drop_image(hass, entry_id, old)
    return floor["id"], len(saved["places"]) - len(places)


async def async_floor_ids(hass: HomeAssistant) -> set[str] | None:
    """Return the IDs of all floors, None if those of a gateway cannot be read.

    Also of a gateway that is disabled: it can come back.
    """
    try:
        return {
            floor["id"]
            for entry in hass.config_entries.async_entries(DOMAIN)
            for floor in await async_floors(hass, entry.entry_id)
        }
    except FloorPlanError:
        return None


async def async_remove_plans(hass: HomeAssistant, entry_id: str) -> None:
    """Delete all floors and pictures of a gateway that is removed."""
    async with hass.data.setdefault(DATA_LOCK, asyncio.Lock()):
        try:
            floors = await async_floors(hass, entry_id)
        except FloorPlanError:
            floors = []
        for floor in floors:
            await _async_drop_image(hass, entry_id, floor["image"])
        await _store(hass, entry_id).async_remove()
        await hass.async_add_executor_job(
            _drop_rest, Path(hass.config.path(STORAGE_DIR)), entry_id
        )


def _drop_rest(folder: Path, entry_id: str) -> None:
    """Delete what no plan names any more, because it could not be read.

    Home Assistant keeps a damaged file under another name, also to this one.
    """
    names = (f"{STORE_KEY}_image.{entry_id}.", f"{STORE_KEY}.{entry_id}.corrupt")
    for file in list(folder.glob("*")):
        if not file.name.startswith(names):
            continue
        try:
            file.unlink(missing_ok=True)
        except OSError as err:
            _LOGGER.warning(
                "A picture of a floor could not be deleted: %s", type(err).__name__
            )
