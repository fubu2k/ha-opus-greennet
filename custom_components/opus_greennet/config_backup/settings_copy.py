"""Copy settings of one actuator to others of the same type.

The source is read by radio once. Each target then gets a plan like a device
that is brought back from a backup, with the chosen settings only: name, room,
links, IDs and keys are not in it, so they cannot be written. Checking, saving the
state before, writing one after another and reading back are those of the restore.
"""

from __future__ import annotations

import logging
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Any, NotRequired, TypedDict

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store

from ..const import (
    DOMAIN,
    KEY_MAX_HOLDING_TIME,
    KEY_ROTATION_TIME,
    KEY_VERTICAL_MOVEMENT_TIME,
)
from .gateway_engine import Places, as_text
from .saved_device import (
    PARAMETER_NAMES,
    READ_ONLY_PARAMETERS,
    SIDES,
    SavedDevice,
    parameter_name,
    restore_label,
    restore_title,
    saved_devices,
    setting_text,
)

_LOGGER = logging.getLogger(__name__)

# They fit one blind and its motor, not the type of the actuator.
MEASURED = frozenset(
    {KEY_VERTICAL_MOVEMENT_TIME, KEY_ROTATION_TIME, KEY_MAX_HOLDING_TIME}
)
# Beside PARAMETER_NAMES; a dimmer has one ramp for each rocker.
RAMP = "rampingTime"


class OpenCopy(TypedDict):
    """The settings a device should have got but has not confirmed."""

    label: str
    type: str
    eep: str | None
    parameters: dict[str, Any]
    # Only to show the values; missing in a file from before.
    units: NotRequired[dict[str, str]]


@dataclass(frozen=True)
class CopyDevice:
    """An actuator that settings can be copied from or to."""

    device: SavedDevice
    label: str
    # Name and place on their own; ``label`` is both in one line.
    title: str
    place: str
    # Equal for devices of the same type.
    type: str
    writable: bool


@dataclass(frozen=True)
class Source:
    """What was read from the source, for the check that follows."""

    read_id: str
    entry_id: str
    time: float
    device: CopyDevice
    parameters: dict[str, Any]
    units: dict[str, str]


def _device_type(present: Mapping[str, Any], eep: str | None) -> str:
    """Name profile, product and manufacturer: each can mean other settings."""
    parts = (
        eep,
        as_text(present.get("productId")),
        as_text(present.get("manufacturer")),
    )
    return " · ".join(part for part in parts if part)


def copy_devices(
    present: Mapping[str, dict[str, Any]], places: Places
) -> dict[str, CopyDevice]:
    """Return the actuators among the devices the gateway lists (no radio)."""
    found = saved_devices({"devices": list(present.values())})
    titles = {key: restore_title(device, places) for key, device in found.items()}
    return {
        key: CopyDevice(
            device=device,
            label=restore_label(device, places),
            title=titles[key][0],
            place=titles[key][1],
            type=_device_type(present[key], device.eep),
            writable=present[key].get("readOnly") is not True,
        )
        for key, device in found.items()
        if device.actuator and device.eep
    }


def copyable(parameters: Mapping[str, Any]) -> dict[str, Any]:
    """Return the settings that can be copied.

    Only known ones, so nothing that identifies or protects a device gets into
    another one. A device that keeps settings for each channel has none: a write
    cannot name the channel.
    """
    if any("#" in key for key in parameters):
        return {}
    return {
        key: value
        for key, value in parameters.items()
        if key not in READ_ONLY_PARAMETERS
        and (key in PARAMETER_NAMES or key.startswith(RAMP))
    }


def shown_settings(
    parameters: Mapping[str, Any], units: Mapping[str, str]
) -> list[dict[str, Any]]:
    """Return the settings for the page; measured ones are not to be preselected."""
    return [
        {
            "key": key,
            "name": parameter_name(key),
            "value": setting_text(key, value, units),
            "measured": key in MEASURED,
        }
        for key, value in parameters.items()
    ]


def wanted_device(
    target: SavedDevice, eep: str | None, parameters: dict[str, Any]
) -> SavedDevice:
    """Return a device of which nothing but these settings can be written."""
    return replace(
        target,
        name=None,
        location=None,
        eep=eep,
        actuator=True,
        parameters=parameters,
        links={side: [] for side in SIDES},
        repeater=None,
        undo=None,
    )


class OpenCopies:
    """Copied settings that have not arrived yet, by config entry and device ID.

    Unlike a backup, the source can be changed or gone by the time a device
    answers. So the values themselves are kept, which are plain settings.
    """

    def __init__(self, hass: HomeAssistant) -> None:
        """Prepare the file; it is read when it is needed first."""
        self._hass = hass
        self._store: Store[dict[str, dict[str, OpenCopy]]] = Store(
            hass, 1, f"{DOMAIN}.open_copies"
        )
        self._data: dict[str, dict[str, OpenCopy]] | None = None

    async def _async_load(self) -> dict[str, dict[str, OpenCopy]]:
        if self._data is None:
            try:
                loaded = await self._store.async_load() or {}
            except HomeAssistantError as err:
                # Only reminders: the page has to work without them.
                _LOGGER.warning("The list of open copies cannot be read: %s", err)
                loaded = {}
            # Two callers can have waited for the file.
            if self._data is None:
                self._data = loaded
        return self._data

    async def _async_save(self) -> None:
        data = await self._async_load()
        known = {e.entry_id for e in self._hass.config_entries.async_entries(DOMAIN)}
        for entry_id in list(data):
            # A gateway that was added again is another entry.
            if not data[entry_id] or entry_id not in known:
                del data[entry_id]
        await self._store.async_save(data)

    async def async_get(self, entry_id: str) -> dict[str, OpenCopy]:
        """Return what is open for the devices of a gateway."""
        return dict((await self._async_load()).get(entry_id, {}))

    async def async_shown(self) -> dict[str, list[dict[str, Any]]]:
        """Return what is open for the page, by gateway."""
        data = await self._async_load()
        return {
            entry_id: [
                {
                    "id": key,
                    "name": copy["label"],
                    "settings": [
                        f"{parameter_name(name)}: "
                        f"{setting_text(name, value, copy.get('units'))}"
                        for name, value in copy["parameters"].items()
                    ],
                }
                for key, copy in devices.items()
            ]
            for entry_id, devices in data.items()
            if devices and self._hass.config_entries.async_get_entry(entry_id)
        }

    async def async_add(self, entry_id: str, copies: Mapping[str, OpenCopy]) -> None:
        """Remember settings before they are written; a newer value counts."""
        if not copies:
            return
        devices = (await self._async_load()).setdefault(entry_id, {})
        for key, copy in copies.items():
            before = devices.get(key)
            same = before is not None and before["type"] == copy["type"]
            kept = before["parameters"] if before and same else {}
            units = before.get("units", {}) if before and same else {}
            devices[key] = {
                **copy,
                "parameters": kept | copy["parameters"],
                "units": units | copy.get("units", {}),
            }
        await self._async_save()

    async def async_done(
        self, entry_id: str, device_id: str, parameters: Collection[str]
    ) -> None:
        """Forget settings the device has by now.

        By name, not by value: the caller has just compared the device with what
        is wanted now. An older value for the same setting is out of date then.
        """
        devices = (await self._async_load()).get(entry_id, {})
        if (copy := devices.get(device_id)) is None:
            return
        left = {
            key: value
            for key, value in copy["parameters"].items()
            if key not in parameters
        }
        if left == copy["parameters"]:
            return
        if left:
            devices[device_id] = {**copy, "parameters": left}
        else:
            del devices[device_id]
        await self._async_save()

    async def async_forget(self, entry_id: str, devices: Iterable[str]) -> None:
        """Give up on these devices."""
        known = (await self._async_load()).get(entry_id, {})
        if [known.pop(key) for key in devices if key in known]:
            await self._async_save()
