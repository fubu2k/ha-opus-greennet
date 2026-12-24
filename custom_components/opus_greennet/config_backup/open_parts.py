"""Remembers which parts of a device could not be read when it was brought back.

An actuator at the edge of the radio range often answers hours later. Until then
the page names what is still to be written, also after a restart. Only the ID of
the device and the parts are kept, no value of the backup.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import TypedDict

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from ..const import DOMAIN
from .gateway_restore import DevicePlan, part_of


class OpenDevice(TypedDict):
    """What is open for one device, and on which gateway."""

    entry_id: str
    parts: list[str]


type OpenDevices = dict[str, OpenDevice]


class OpenParts:
    """Open parts by backup and device ID."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Prepare the file; it is read when it is needed first."""
        self._store: Store[dict[str, OpenDevices]] = Store(
            hass, 1, f"{DOMAIN}.open_parts"
        )
        self._data: dict[str, OpenDevices] | None = None

    async def _async_load(self) -> dict[str, OpenDevices]:
        if self._data is None:
            loaded = await self._store.async_load() or {}
            # Two callers can have waited for the file.
            if self._data is None:
                self._data = loaded
        return self._data

    async def async_all(self, backup_ids: Iterable[str]) -> dict[str, OpenDevices]:
        """Return what is open for these backups."""
        data = await self._async_load()
        return {key: data[key] for key in backup_ids if key in data}

    async def async_set(
        self, backup_id: str, entry_id: str, device_id: str, parts: Iterable[str]
    ) -> None:
        """Remember the open parts of a device; none means that it is done."""
        if not (parts := list(parts)):
            await self.async_clear(backup_id, device_id)
            return
        data = await self._async_load()
        data.setdefault(backup_id, {})[device_id] = {
            "entry_id": entry_id,
            "parts": parts,
        }
        await self._store.async_save(data)

    async def async_checked(
        self, backup_id: str, entry_id: str, plan: DevicePlan
    ) -> None:
        """Remember what a check could not read.

        A part that was open and can be read now stays open until it is written.
        """
        if plan.errors:
            return
        key = plan.device_id.upper()
        before = (await self._async_load()).get(backup_id, {}).get(key)
        waiting = {part_of(change) for change in plan.changes}
        parts = dict.fromkeys(plan.open)
        if before and before["entry_id"] == entry_id:
            parts |= dict.fromkeys(p for p in before["parts"] if p in waiting)
        await self.async_set(backup_id, entry_id, key, parts)

    async def async_clear(self, backup_id: str, device_id: str | None = None) -> None:
        """Forget one device, or a whole backup."""
        data = await self._async_load()
        if (devices := data.get(backup_id)) is None:
            return
        if device_id is not None and devices.pop(device_id, None) is None:
            return
        if device_id is None or not devices:
            del data[backup_id]
        await self._store.async_save(data)
