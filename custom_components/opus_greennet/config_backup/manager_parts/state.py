"""Backup manager: what the page shows."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any, cast

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST, __version__
from homeassistant.core import callback

from ... import blind_times
from ...const import DOMAIN
from ...house.store import DATA_HOUSE
from ...write_access import setting_writes_allowed
from .. import gateway_engine
from ..errors import sendable
from ..health import async_backup_troubles
from ..keys import MIN_PASSWORD_LENGTH
from ..open_parts import OpenDevices
from ..saved_device import async_places
from .common import _masked
from .passwords import BackupKeys

if TYPE_CHECKING:
    from .answers import BackupManager


class PageState(BackupKeys):
    """What the page shows of the jobs and the backups."""

    @callback
    def async_listen(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Call ``listener`` when the job changes, at most every 0.2 s."""
        self._listeners.add(listener)
        return lambda: self._listeners.discard(listener)

    @callback
    def gateways(self) -> list[dict[str, Any]]:
        """Return the gateways that are set up right now."""
        return [
            {
                "entry_id": entry.entry_id,
                "title": entry.title,
                "host": entry.data.get(CONF_HOST),
                "loaded": (loaded := entry.state is ConfigEntryState.LOADED),
                "available": loaded and entry.runtime_data.coordinator.available,
                "writes_allowed": setting_writes_allowed(entry),
                "firmware": gateway_engine.firmware_text(
                    {"systemInfo": entry.runtime_data.coordinator.gateway_info}
                )
                if loaded
                else None,
            }
            for entry in self.hass.config_entries.async_entries(
                DOMAIN, include_ignore=False, include_disabled=False
            )
        ]

    @callback
    def _open_names(self, waiting: dict[str, OpenDevices]) -> dict[str, str]:
        """Name the devices with open parts: the list only knows their IDs."""
        places = async_places(self.hass, None)
        mask = self._gateway_mask()
        ids = {
            device_id
            for entries in waiting.values()
            for devices in entries.values()
            for device_id in devices
        }
        return {
            device_id: sendable(mask(name))
            for device_id in sorted(ids)
            if (name := places.get(device_id.upper(), (None, None))[0])
        }

    async def async_info(self) -> dict[str, Any]:
        """Return everything the page shows besides the job."""
        return {
            "gateways": self.gateways(),
            "backups": (backups := await self.async_executor(self.store.describe_all)),
            "open": (
                waiting := await self.open_parts.async_all(b["id"] for b in backups)
            ),
            "open_names": self._open_names(waiting),
            "copies": _masked(
                await self.open_copies.async_shown(), self._gateway_mask()
            ),
            # None if the file cannot be read.
            "templates": await self.templates.async_shown(),
            # Whether devices of other brands have a place on the house dashboard.
            "other_brands": bool(
                (house := self.hass.data.get(DATA_HOUSE)) and house.places
            ),
            "folder": str(self.store.folder),
            "key": await self._async_key_info(),
            "min_password_length": MIN_PASSWORD_LENGTH,
            "automatic": await self.automatic.async_info(),
            "deviations": await self.deviations.async_info(),
            "storage_copies": await self.copies.async_info(),
            # The blinds whose travel time a measurement could not put back.
            "raised_times": [
                sendable(pending["name"]) for pending in self._blinds_to_put_back()
            ],
            "troubles": await async_backup_troubles(
                cast("BackupManager", self),
                [gateway["entry_id"] for gateway in self.gateways()],
            ),
            "ha_version": __version__,
        }

    def _blinds_to_put_back(self) -> list[blind_times.measuring.Pending]:
        """Return what still has to go back, apart from the blind being measured."""
        times = blind_times.async_blind_times(self.hass)
        return [
            pending
            for pending in times.pending.values()
            if not times.measuring
            or (session := times.session) is None
            or session.entry_id != pending["entry_id"]
            or session.device_id != pending["device_id"]
        ]
