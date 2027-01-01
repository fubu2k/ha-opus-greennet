"""Backup manager: answers that need no job."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Collection, Mapping
from contextlib import suppress
from typing import Any

from ...const import CONF_EAG_ID, DOMAIN
from ...coordinator import gateway_mask
from ...device_notes import device_notes
from ...floor_plan.store import Floor, FloorPlanError, async_floors
from ...without_ha.outputs import async_outputs
from .. import gateway_engine, keys, undo, undo_home
from ..automatic import UPLOADS
from ..device_csv import device_csv
from ..emergency_sheet import file_name, gateway_secrets, masked_texts
from ..errors import JobError, sendable
from ..gateway_history import created_at
from ..saved_device import (
    async_places,
    device_labels,
    saved_devices,
    saved_values,
    unknown_receivers,
)
from ..store import (
    BackupFileError,
    created_time,
    describe_ha,
    other_time,
    parse_gateway_backup,
)
from ..texts import tr
from . import common
from .common import _contents, _is_about, _masked
from .night import NightlyBackup


class BackupManager(NightlyBackup):
    """Answers that need no job."""

    async def async_show(
        self, backup_id: str, password: str | None = None
    ) -> dict[str, Any]:
        """Return the names of what a Home Assistant backup holds."""
        saved, _ = await self._async_load(backup_id, password)
        mask = self._ha_mask(saved)

        def show() -> dict[str, Any]:
            shown = {
                "contents": _contents(saved),
                "skipped": saved.get("skipped") or [],
                "details": {
                    **describe_ha(saved),
                    "other_time": other_time(backup_id, created_time(saved)),
                    "undo": undo_home.KEY in saved,
                },
            }
            return sendable(_masked(shown, mask))

        return await self.async_executor(show)

    async def async_gateway_show(
        self, backup_id: str, password: str, entry_id: str | None = None
    ) -> dict[str, Any]:
        """Open a gateway backup and list its devices.

        It is compared with the gateway ``entry_id``, or with the one it came from.
        No other gateway is asked: one that is off would only take time.
        Device keys stay out: only a fixed set of fields leaves this method.
        """

        def read() -> tuple[dict[str, Any], str | None, bool]:
            data = self.store.read(backup_id)
            backup = parse_gateway_backup(data, password)
            return backup, common.source_eurid(backup), keys.is_sealed(data)

        # First the password: a gateway that is off takes a while to find out.
        backup, eurid, signed = await self.async_executor(read)
        source = self._entry_of(eurid)
        asked = entry_id or source
        present = {asked: await self._async_present(asked)} if asked else {}
        places = async_places(self.hass, source)

        def show() -> dict[str, Any]:
            # A gateway that lists itself: its ID is not shown, so it could not be
            # chosen either.
            own = self._gateway_mask(eurid)
            found = {k: d for k, d in saved_devices(backup).items() if own(k) == k}
            labels = undo.known_labels(backup, device_labels(found, places))
            strangers = unknown_receivers((d.links for d in found.values()), labels)
            mask = self._gateway_mask(eurid, *strangers)
            saved = {key: (d, saved_values(d, labels)) for key, d in found.items()}
            notes = gateway_engine.stored_notes(backup)
            devices = [
                {
                    "id": device.device_id,
                    "name": device.name,
                    "location": device.location,
                    "ha_name": places.get(key, (None, None))[0],
                    "ha_area": places.get(key, (None, None))[1],
                    "eep": device.eep,
                    "parameters": len(values["settings"]),
                    "links": len(device.links["inbound"]),
                    "actuator": device.actuator,
                    "present_on": [
                        entry_id
                        for entry_id, ids in present.items()
                        if ids and key in ids
                    ],
                    "values": values,
                    "notes": notes.get(key, []),
                }
                for key, (device, values) in saved.items()
            ]
            result = {
                "summary": gateway_engine.summary(backup, places),
                "devices": devices,
                "compared": [e for e, ids in present.items() if ids is not None],
                "unreachable": [e for e, ids in present.items() if ids is None],
                "source": source,
                "firmware": gateway_engine.firmware(backup),
                "partial": bool(backup.get("interrupted")),
                # It opened, so its signature is the one the password confirmed.
                "signed": signed,
                "other_time": other_time(backup_id, created_at(backup)),
                "undo": undo.is_undo(backup, backup_id),
                "home": undo.is_undo(backup, backup_id)
                and undo.home(backup) is not None,
            }
            return _masked(result, mask)

        try:
            return await self.async_executor(show)
        except (AttributeError, LookupError, TypeError, ValueError) as err:
            # Encrypted properly, but not written by this page.
            raise BackupFileError(tr("The gateway backup is damaged.")) from err

    async def async_gateway_sheet(
        self, backup_id: str, password: str
    ) -> dict[str, Any]:
        """Return the emergency sheet of a gateway backup, only for this answer."""
        # Not from the backup: the family needs what is true today.
        outputs = {
            gateway["entry_id"]: gateway["outputs"]
            for gateway in async_outputs(self.hass)
        }
        # The plans of today as well; without one the sheet is as it was.
        floors: dict[str, list[Floor]] = {}
        for entry in self.hass.config_entries.async_entries(DOMAIN):
            with suppress(FloorPlanError):
                floors[entry.entry_id] = await async_floors(self.hass, entry.entry_id)

        def build(
            backup: Mapping[str, Any],
            places: gateway_engine.Places,
            gateways: Collection[str],
            *,
            mask: Callable[[str], str],
            notes: Mapping[str, str],
        ) -> dict[str, Any]:
            entry_id = self._entry_of(common.source_eurid(backup)) or ""
            sheet = common.emergency_sheet(
                backup,
                places,
                gateways,
                notes,
                outputs.get(entry_id, ()),
                floors.get(entry_id, ()),
            )
            masked: dict[str, Any] = masked_texts(sheet, mask)
            return masked

        return await self._async_for_paper(
            backup_id, password, tr("Emergency-sheet"), build
        )

    async def async_gateway_csv(self, backup_id: str, password: str) -> dict[str, Any]:
        """Return the device list of a gateway backup, only for this answer."""
        file = await self._async_for_paper(
            backup_id, password, tr("Device-list"), device_csv
        )
        return {**file, "name": f"{file['name']}.csv"}

    async def _async_for_paper(
        self,
        backup_id: str,
        password: str,
        kind: str,
        build: Callable[..., dict[str, Any]],
    ) -> dict[str, Any]:
        """Open a gateway backup for something that leaves Home Assistant."""
        backup = await self.async_executor(
            lambda: parse_gateway_backup(self.store.read(backup_id), password)
        )
        gateways = {
            str(entry.data.get(CONF_EAG_ID) or "").upper()
            for entry in self.hass.config_entries.async_entries(DOMAIN)
        }
        if undo.is_undo(backup):
            # It would pass for a list of all devices.
            raise BackupFileError(
                tr("This backup holds only the devices that were written to.")
            )
        eurid = common.source_eurid(backup)
        entry_id = self._entry_of(eurid)
        places = async_places(self.hass, entry_id)
        ids = [*gateways, *gateway_secrets(backup)]
        entry = self.hass.config_entries.async_get_entry(entry_id or "")
        title = entry.title if entry else f"Gateway {eurid or ''}"
        notes = device_notes(entry) if entry else {}
        mask = gateway_mask(*ids)

        try:
            name = file_name(backup.get("created"), title, kind, ids)
            result = await self.async_executor(
                lambda: build(backup, places, gateways, mask=mask, notes=notes)
            )
        except (AttributeError, LookupError, TypeError, ValueError) as err:
            # Encrypted properly, but not written by this page.
            raise BackupFileError(tr("The gateway backup is damaged.")) from err
        return {**result, "name": name}

    async def async_delete(self, backup_id: str) -> None:
        """Delete one backup file."""
        # While the password changes as well: the file would be written again.
        if self.running or self._rekeying:
            raise JobError(tr("Nothing can be deleted while a job is running."))

        async def delete() -> None:
            try:
                await self.async_executor(self.store.delete, backup_id)
                await self.open_parts.async_clear(backup_id)
                await self.automatic.async_tell_kept()
                if self.job is not None and _is_about(self.job, backup_id):
                    # What it made or found cannot be looked at or written any more.
                    self.job = None
                    self._notify_soon()
                self.async_state_changed()
            finally:
                self._deleting = False

        # Invalidate the preview and block new jobs before yielding. Cancelling
        # the caller cannot stop file deletion in the executor.
        self._async_hold()
        self._async_hold_restore()
        self._deleting = True
        await asyncio.shield(self.hass.async_create_task(delete()))

    async def async_import(self, data: bytes, name: str = "") -> str:
        """Store an uploaded backup file; its name may tell when it was made."""
        if self._rekeying:
            # It would keep the old password without being counted.
            raise BackupFileError(
                tr("Something is already running. Wait until it has finished.")
            )
        # Nor may the password change before the file is stored.
        self._importing += 1
        try:
            backup_id = await self.async_executor(self.store.import_file, data, name)
        finally:
            self._importing -= 1
        await self.automatic.async_note(UPLOADS, backup_id)
        self.async_state_changed()
        self.copies.async_soon()
        return backup_id

    async def async_adopt(self, backup_id: str, data: bytes) -> None:
        """Store a backup that comes back from the network storage."""
        # While the password changes it would keep the old one without being counted.
        self.raise_if_busy()
        try:
            self._adopting = True
            try:
                await self.async_executor(self.store.adopt, backup_id, data)
            finally:
                self._adopting = False
        except OSError as err:
            raise BackupFileError(tr("The backup cannot be stored.")) from err
        self.async_state_changed()
