"""What the house dashboard keeps: whether it is shown and its own devices.

The floors and the devices of the gateways stay in the floor plan. Here are only
the places of devices of other integrations, and what the gateways told last
about their own, so that the page also works while a gateway is not reachable.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from collections.abc import Iterable, Mapping
from typing import Any, Final, TypedDict

from homeassistant.core import CoreState, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store
from homeassistant.util.hass_dict import HassKey

from ..const import DOMAIN
from ..floor_plan.store import Place, async_floor_ids, clean_name, valid_place
from ..floor_plan.symbols import SYMBOLS

_LOGGER = logging.getLogger(__name__)

STORE_KEY: Final = f"{DOMAIN}.house"
STORE_VERSION: Final = 1
MAX_DEVICES: Final = 500
SAVE_DELAY: Final = 10
# Buttons above the plan; more of them would crowd it.
MAX_SCENES: Final = 6
_FLOOR_RE = re.compile("[0-9a-f]{16}")
# The ID of a device in Home Assistant, or of an entity without a device.
_KEY_RE = re.compile(r"[0-9a-z]{26,32}|[a-z0-9_]+\.[a-z0-9_]+")
_ENTITY_RE = re.compile(r"[a-z0-9_]+\.[a-z0-9_]+")
_SCENE_RE = re.compile(r"(scene|script)\.[a-z0-9_]+")


class Known(TypedDict):
    """What a gateway told about one of its devices."""

    symbol: str
    alarms: list[dict[str, Any]]


class HouseError(Exception):
    """The page gets the code and has a sentence for it."""

    def __init__(self, code: str) -> None:
        """Keep the code."""
        super().__init__(code)
        self.code = code


def valid_key(value: object) -> str | None:
    """Return what names a device on this page."""
    return value if isinstance(value, str) and _KEY_RE.fullmatch(value) else None


def valid_scenes(value: object) -> list[str] | None:
    """Return the scenes and scripts of the buttons, each once, or None."""
    if not isinstance(value, list) or len(value) > MAX_SCENES:
        return None
    scenes: list[str] = []
    for one in value:
        if not isinstance(one, str) or not _SCENE_RE.fullmatch(one) or one in scenes:
            return None
        scenes.append(one)
    return scenes


@callback
def async_is_other(hass: HomeAssistant, key: str) -> bool:
    """Return whether this is a device or an entity of another integration.

    The devices of a gateway have their places in the floor plan.
    """
    device = dr.async_get(hass).async_get(key)
    known: object = device
    if "." in key:
        # One that is disabled has no state, but it is still there.
        known = hass.states.get(key) or er.async_get(hass).async_get(key)
    return known is not None and not (
        device is not None
        and any(identifier[0] == DOMAIN for identifier in device.identifiers)
    )


@callback
def async_other_name(hass: HomeAssistant, key: str) -> str:
    """Return what a device or an entity of another integration is called."""
    if (device := dr.async_get(hass).async_get(key)) is not None:
        return device.name_by_user or device.name or key
    state = hass.states.get(key) if "." in key else None
    return state.name if state else key


def _mapping(value: object) -> Mapping[Any, Any]:
    return value if isinstance(value, Mapping) else {}


def _valid_places(value: object) -> dict[str, dict[str, Place]]:
    places: dict[str, dict[str, Place]] = {}
    seen: set[str] = set()
    for floor_id, devices in _mapping(value).items():
        if not isinstance(floor_id, str) or not _FLOOR_RE.fullmatch(floor_id):
            continue
        for key, at in _mapping(devices).items():
            place = valid_place(at)
            if valid_key(key) and place and key not in seen and len(seen) < MAX_DEVICES:
                seen.add(key)
                places.setdefault(floor_id, {})[key] = place
    return places


def _valid_known(value: object) -> dict[str, Known]:
    known: dict[str, Known] = {}
    for key, item in _mapping(value).items():
        symbol = _mapping(item).get("symbol")
        if not valid_key(key) or symbol not in SYMBOLS:
            continue
        alarms = _mapping(item).get("alarms")
        known[key] = {
            "symbol": symbol,
            "alarms": [
                {
                    "channel": one["channel"],
                    "entity": one["entity"],
                    "alarm": one.get("alarm") is True,
                }
                for one in (alarms if isinstance(alarms, list) else [])
                if isinstance(one, Mapping)
                and type(one.get("channel")) is int
                and isinstance(one.get("entity"), str)
                and _ENTITY_RE.fullmatch(one["entity"])
            ],
        }
    return known


class HouseStore:
    """The one file of the dashboard."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Start with an empty dashboard that is switched off."""
        self._hass = hass
        self._store: Store[dict[str, Any]] = Store(
            hass, STORE_VERSION, STORE_KEY, private=True, atomic_writes=True
        )
        self._lock = asyncio.Lock()
        self._readable = True
        self.shown = False
        # Whether users without administrator rights see the automations.
        self.automations = False
        # The scenes and scripts an administrator chose as buttons, in their order.
        self.scenes: list[str] = []
        self.places: dict[str, dict[str, Place]] = {}
        self.known: dict[str, Known] = {}
        # What the placed devices are called, for the time when one is gone.
        self.names: dict[str, str] = {}

    async def async_load(self) -> None:
        """Read the file; one that cannot be read is not overwritten."""
        try:
            stored = _mapping(await self._store.async_load())
        except (OSError, HomeAssistantError, NotImplementedError) as err:
            _LOGGER.warning(
                "The house dashboard could not be read: %s", type(err).__name__
            )
            self._readable = False
            return
        self.shown = stored.get("shown") is True
        self.automations = stored.get("automations") is True
        self.scenes = valid_scenes(stored.get("scenes")) or []
        self.places = _valid_places(stored.get("places"))
        self.known = _valid_known(stored.get("known"))
        self.names = {
            key: name
            for key, value in _mapping(stored.get("names")).items()
            if valid_key(key) and (name := clean_name(value))
        }

    @property
    def readable(self) -> bool:
        """Whether the file could be read; otherwise the places are not known."""
        return self._readable

    @callback
    def name_of(self, key: str) -> str:
        """Return what a device is called, or was called while it existed."""
        if (name := async_other_name(self._hass, key)) != key:
            return name
        return self.names.get(key, key)

    @callback
    def gone_of(self, floor_ids: Iterable[str]) -> list[str]:
        """Return the devices on these floors that Home Assistant does not know.

        While it starts, other integrations have not told theirs yet.
        """
        if self._hass.state is not CoreState.running:
            return []
        return [
            key
            for floor_id in floor_ids
            for key in self.places.get(floor_id, {})
            if not async_is_other(self._hass, key)
        ]

    @callback
    def _data(self) -> dict[str, Any]:
        return {
            "shown": self.shown,
            "automations": self.automations,
            "scenes": self.scenes,
            "places": self.places,
            "known": self.known,
            "names": self.names,
        }

    async def _async_save(self) -> None:
        if not self._readable:
            raise HouseError("save_failed")
        # As it is read again: a file has lists only.
        data = json.loads(json.dumps(self._data()))
        try:
            await self._store.async_save(data)
            # A failed save is only logged by Home Assistant, so look.
            disk: Store[dict[str, Any]] = Store(self._hass, STORE_VERSION, STORE_KEY)
            stored = await disk.async_load()
        except (OSError, HomeAssistantError) as err:
            raise HouseError("save_failed") from err
        if stored != data:
            raise HouseError("save_failed")

    async def async_show(self, shown: bool) -> None:
        """Switch the dashboard on or off; its devices stay for the next time."""
        async with self._lock:
            before, self.shown = self.shown, shown
            try:
                await self._async_save()
            except HouseError:
                self.shown = before
                raise

    async def async_share_automations(self, shared: bool) -> None:
        """Show the automations to every user, or only to administrators."""
        async with self._lock:
            before, self.automations = self.automations, shared
            try:
                await self._async_save()
            except HouseError:
                self.automations = before
                raise

    async def async_set_scenes(self, scenes: list[str]) -> None:
        """Keep which scenes and scripts have a button."""
        async with self._lock:
            before, self.scenes = self.scenes, scenes
            try:
                await self._async_save()
            except HouseError:
                self.scenes = before
                raise

    async def async_place(
        self, floor_id: str, changes: Mapping[str, Place | None]
    ) -> None:
        """Put devices on a floor, or with None take them off all floors.

        The places on floors that do not exist any more are dropped.
        """
        async with self._lock:
            # Only now: a plan that is loaded from a file meanwhile is one of them.
            floors = await async_floor_ids(self._hass)
            before = self.places
            places = {
                floor: {key: at for key, at in devices.items() if key not in changes}
                for floor, devices in before.items()
                if floors is None or floor in floors
            }
            for key, at in changes.items():
                if at is not None:
                    places.setdefault(floor_id, {})[key] = at
            if sum(map(len, places.values())) > MAX_DEVICES:
                raise HouseError("too_many")
            self.places = {
                floor: devices for floor, devices in places.items() if devices
            }
            named = self.names
            self.names = {
                key: self.name_of(key) for devices in places.values() for key in devices
            }
            try:
                await self._async_save()
            except HouseError:
                self.places, self.names = before, named
                raise

    async def async_turn(self, floor_id: str, quarters: int) -> None:
        """Turn the devices of a floor clockwise with its picture."""
        async with self._lock:
            before = self.places
            if not quarters % 4 or not (devices := before.get(floor_id)):
                return
            for _ in range(quarters % 4):
                devices = {
                    key: [round(1 - at[1], 4), at[0]] for key, at in devices.items()
                }
            self.places = {**before, floor_id: devices}
            try:
                await self._async_save()
            except HouseError:
                self.places = before
                raise

    async def async_renamed(self, old: str, new: str) -> None:
        """Follow an entity that got another entity ID; its place and button stay."""
        async with self._lock:
            before = self.places, self.names, self.scenes
            if old not in self.scenes and not any(
                old in at for at in before[0].values()
            ):
                return
            self.places = {
                floor: {new if key == old else key: at for key, at in devices.items()}
                for floor, devices in self.places.items()
            }
            self.names = {
                new if key == old else key: name for key, name in self.names.items()
            }
            self.scenes = list(
                dict.fromkeys(new if one == old else one for one in self.scenes)
            )
            try:
                await self._async_save()
            except HouseError as err:
                self.places, self.names, self.scenes = before
                _LOGGER.warning(
                    "The house dashboard could not be changed: %s", err.code
                )

    @callback
    def async_remember(self, known: dict[str, Known]) -> None:
        """Keep what a gateway told, for the time when it cannot be reached."""
        if known != self.known and self._readable:
            self.known = known
            self._store.async_delay_save(self._data, SAVE_DELAY)


DATA_HOUSE: HassKey[HouseStore] = HassKey(f"{DOMAIN}_house")
