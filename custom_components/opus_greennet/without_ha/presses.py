"""Remember which buttons have been pressed, as proof that they exist.

The settings of an actuator say what its button does, but not whether one is
mounted where somebody can reach it. A press the gateway received does. Only the
time of the last press of each rocker is kept, in Home Assistant. This listens to
the telegrams the coordinator receives anyway and sends nothing.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from homeassistant.util.hass_dict import HassKey

from ..const import DOMAIN
from ..coordinator import OpusGreenNetCoordinator
from ..enocean_device import EnOceanDevice
from ..link_plan.finder import button_action
from ..wire import JsonObject

_LOGGER = logging.getLogger(__name__)

STORE_KEY = f"{DOMAIN}.button_presses"
STORE_VERSION = 1
SAVE_DELAY = 60
ROCKERS = frozenset("ABCD")

type StoredPresses = dict[str, dict[str, str]]


def _rocker(button: object) -> str | None:
    """Return the rocker of "buttonA0"; several buttons at once name none."""
    if not isinstance(button, str):
        return None
    side = button.removeprefix("button")
    return side[0] if len(side) == 2 and side[0] in ROCKERS else None


def store(hass: HomeAssistant, entry_id: str) -> Store[StoredPresses]:
    """Return where the presses of a gateway's devices are saved.

    The file is not named after the gateway's ID: that is its factory password
    and Home Assistant logs the name of a file it cannot write.
    """
    return Store(hass, STORE_VERSION, f"{STORE_KEY}.{entry_id}")


class ButtonPresses:
    """The last press of each rocker of one gateway's devices."""

    def __init__(self) -> None:
        """Start empty; without a store nothing is saved."""
        self._last: dict[str, dict[str, datetime]] = {}
        self._store: Store[StoredPresses] | None = None
        self._unsaved = False

    async def async_restore(self, saved_in: Store[StoredPresses]) -> None:
        """Take the presses saved before the last restart, and keep them saved."""
        saved = await saved_in.async_load()
        for device_id, rockers in (saved if isinstance(saved, dict) else {}).items():
            for rocker, text in (rockers if isinstance(rockers, dict) else {}).items():
                at = dt_util.parse_datetime(text) if isinstance(text, str) else None
                if rocker in ROCKERS and at is not None and at.tzinfo is not None:
                    self._last.setdefault(device_id, {})[rocker] = at
        self._store = saved_in
        _LOGGER.debug("Last button presses of %d devices loaded", len(self._last))

    def of(self, device_id: str) -> dict[str, datetime]:
        """Return the last press of each rocker of a device."""
        return dict(self._last.get(device_id, {}))

    @callback
    def add(self, device_id: str, rocker: str, at: datetime) -> None:
        """Remember a press unless a later one is known."""
        rockers = self._last.setdefault(device_id, {})
        before = rockers.get(rocker)
        if before is not None and at <= before:
            return
        rockers[rocker] = at
        # The page shows the day; more presses on one day need no writing.
        if before is None or at.date() != before.date():
            self._save_later()

    @callback
    def forget(self, device_id: str) -> None:
        """Drop a device that was removed."""
        if self._last.pop(device_id, None) is not None:
            self._save_later()

    @callback
    def _save_later(self) -> None:
        # Asking again would put the save off.
        if self._store is None or self._unsaved:
            return
        self._unsaved = True

        def data() -> StoredPresses:
            self._unsaved = False
            return self._for_storage()

        self._store.async_delay_save(data, SAVE_DELAY)

    async def async_close(self) -> None:
        """Save what is not saved yet; nothing is saved afterwards."""
        saved_in, self._store = self._store, None
        if saved_in is None or not self._unsaved:
            return
        self._unsaved = False
        try:
            await saved_in.async_save(self._for_storage())
        except (HomeAssistantError, OSError) as err:
            _LOGGER.warning(
                "The last button presses could not be saved: %s", type(err).__name__
            )

    def _for_storage(self) -> StoredPresses:
        return {
            device_id: {rocker: at.isoformat() for rocker, at in rockers.items()}
            for device_id, rockers in self._last.items()
        }


DATA_PRESSES: HassKey[dict[str, ButtonPresses]] = HassKey(f"{DOMAIN}_button_presses")


@callback
def async_presses(hass: HomeAssistant, entry_id: str) -> ButtonPresses:
    """Return the presses of a gateway; empty while nobody watches them."""
    return hass.data.get(DATA_PRESSES, {}).get(entry_id) or ButtonPresses()


async def async_watch_presses(hass: HomeAssistant, entry: ConfigEntry[Any]) -> None:
    """Remember the presses of a gateway's devices until it is unloaded."""
    coordinator: OpusGreenNetCoordinator = entry.runtime_data.coordinator
    presses = ButtonPresses()
    hass.data.setdefault(DATA_PRESSES, {})[entry.entry_id] = presses

    @callback
    def heard(telegram: JsonObject) -> None:
        address = telegram.get("deviceId")
        device = coordinator.get_device(address) if isinstance(address, str) else None
        # A motion detector sends its motion as a button.
        if device is None or device.is_opus_motion_detector:
            return
        if (found := button_action(telegram, known=True)) is not None and (
            rocker := _rocker(found[0])
        ) is not None:
            presses.add(device.device_id, rocker, dt_util.utcnow())

    entry.async_on_unload(coordinator.async_listen_to_telegrams(heard))
    entry.async_on_unload(presses.async_close)
    try:
        await presses.async_restore(store(hass, entry.entry_id))
    except (OSError, HomeAssistantError, NotImplementedError) as err:
        # A file that a newer version wrote must not be overwritten.
        _LOGGER.warning(
            "The last button presses could not be read: %s", type(err).__name__
        )


@callback
def async_forget_presses(hass: HomeAssistant, entry_id: str, device_id: str) -> None:
    """Drop the presses of a device that is removed from Home Assistant."""
    async_presses(hass, entry_id).forget(device_id)


async def async_forget_saved_presses(
    hass: HomeAssistant, entry_id: str, device_id: str
) -> None:
    """Drop the saved presses of a device while its gateway is not loaded."""
    saved_in = store(hass, entry_id)
    try:
        saved = await saved_in.async_load()
        if isinstance(saved, dict) and saved.pop(device_id, None) is not None:
            await saved_in.async_save(saved)
    except (HomeAssistantError, OSError, NotImplementedError) as err:
        _LOGGER.warning(
            "The button presses of a removed device could not be deleted: %s",
            type(err).__name__,
        )


async def async_remove_presses(hass: HomeAssistant, entry_id: str) -> None:
    """Delete what is saved for a gateway that is removed."""
    hass.data.get(DATA_PRESSES, {}).pop(entry_id, None)
    await store(hass, entry_id).async_remove()


@callback
def async_last_presses(
    hass: HomeAssistant, entry: ConfigEntry[Any], device: EnOceanDevice
) -> dict[str, datetime]:
    """Return the last press of each rocker of a device.

    The event entity of the device remembers one press as well, also from the
    time before this was counted.
    """
    presses = async_presses(hass, entry.entry_id)
    unique_id = f"{entry.runtime_data.coordinator.eag_id}_{device.device_id}"
    if device.entity_type != "event":
        unique_id += "_buttons"
    entity_id = er.async_get(hass).async_get_entity_id("event", DOMAIN, unique_id)
    if entity_id and (state := hass.states.get(entity_id)) is not None:
        at = dt_util.parse_datetime(state.state)
        event_type = str(state.attributes.get("event_type"))
        rocker = _rocker(event_type.partition("_")[0])
        if at is not None and at.tzinfo is not None and rocker is not None:
            presses.add(device.device_id, rocker, at)
    return presses.of(device.device_id)
