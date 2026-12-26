"""Floor plans: pictures of the floors and where the devices are on them.

Everything stays in Home Assistant, in the private storage of the integration.
A picture of a home is only ever sent to an administrator over the signed-in
connection of the page; it has no address of its own.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import logging
import re
import secrets
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from math import isfinite
from typing import Any, Final, TypedDict

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.util.hass_dict import HassKey

from ..const import DOMAIN

_LOGGER = logging.getLogger(__name__)

STORE_KEY: Final = f"{DOMAIN}.floor_plan"
STORE_VERSION: Final = 1
# Enough for a house with several apartments.
MAX_FLOORS: Final = 40
MAX_ROOMS: Final = 60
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
# Width to height of a floor that never had a picture.
SHEET_RATIO: Final = 1.3333
_ID_RE = re.compile("[0-9a-f]{16}")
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

    Several with the same name are shown as one room, for example an L.
    """

    name: str
    box: list[float]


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
    if any(type(share) not in (int, float) or not isfinite(share) for share in value):
        return None
    if any(not 0 <= share <= 1 for share in value):
        return None
    return [round(float(share), 4) for share in value]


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
        rooms.append({"name": name, "box": box})
    return rooms


def valid_device(value: object) -> str | None:
    """Return what can have a place, in upper case like the stored IDs."""
    if not isinstance(value, str):
        return None
    if value == GATEWAY:
        return value
    return value.upper() if _DEVICE_RE.fullmatch(value.upper()) else None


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
        floors.append(
            {
                "id": floor_id,
                "name": name,
                "unit": clean_name(item.get("unit")) or "",
                "image": _valid_image(item.get("image")),
                "ratio": _valid_ratio(item.get("ratio")),
                "image_hidden": item.get("image_hidden") is True,
                "rooms": valid_rooms(item.get("rooms")) or [],
                "places": found,
            }
        )
    return floors


async def async_floors(hass: HomeAssistant, entry_id: str) -> list[Floor]:
    """Read the floors of a gateway."""
    try:
        return valid_floors(await _store(hass, entry_id).async_load())
    except (OSError, HomeAssistantError, NotImplementedError) as err:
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
            # Home Assistant only logs it when a file cannot be written.
            saved = valid_floors(await _store(hass, entry_id).async_load()) == floors
        except (OSError, HomeAssistantError) as err:
            raise FloorPlanError("save_failed") from err
        if not saved:
            raise FloorPlanError("save_failed")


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
    hass: HomeAssistant, entry_id: str, floor_id: str, rooms: list[Room], hidden: bool
) -> None:
    """Replace the drawn rooms of a floor; ``hidden`` shows them alone."""
    async with _changing(hass, entry_id) as floors:
        floor = _floor(floors, floor_id)
        floor["rooms"], floor["image_hidden"] = rooms, hidden


async def async_place(
    hass: HomeAssistant, entry_id: str, floor_id: str, device: str, at: Place | None
) -> None:
    """Put a device on a floor, where it is the only time; None takes it away."""
    async with _changing(hass, entry_id) as floors:
        floor = _floor(floors, floor_id)
        if at is None:
            floor["places"].pop(device, None)
            return
        for other in floors:
            other["places"].pop(device, None)
        floor["places"][device] = at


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


async def async_set_image(
    hass: HomeAssistant,
    entry_id: str,
    floor_id: str,
    picture: tuple[str, int, int] | None,
) -> Image | None:
    """Give a floor a picture (data, width, height) or none; the places stay."""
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
            if image is not None:
                # First the picture, so that no floor names one that is missing.
                store = _image_store(hass, entry_id, image["id"])
                try:
                    await store.async_save({"data": data})
                except (OSError, HomeAssistantError) as err:
                    raise FloorPlanError("save_failed") from err
                if await async_image(hass, entry_id, image["id"]) != data:
                    raise FloorPlanError("save_failed")
            old, floor["image"] = floor["image"], image
            if image is not None:
                floor["ratio"] = _valid_ratio(image["width"] / image["height"])
            # A new picture is shown, or nobody could see whether the rooms fit.
            floor["image_hidden"] = False
    except FloorPlanError:
        await _async_drop_image(hass, entry_id, image)
        raise
    await _async_drop_image(hass, entry_id, old)
    return image


async def async_image(hass: HomeAssistant, entry_id: str, image_id: str) -> str | None:
    """Return a picture as base64, None if it is not there."""
    if not _ID_RE.fullmatch(image_id):
        return None
    try:
        saved = await _image_store(hass, entry_id, image_id).async_load()
    except OSError, HomeAssistantError, NotImplementedError:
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
