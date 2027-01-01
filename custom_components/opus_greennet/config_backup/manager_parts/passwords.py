"""Backup manager: the password and the key pair for gateway backups."""

from __future__ import annotations

import json
import logging
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

from homeassistant.core import callback

from .. import gateway_engine, keys
from ..automatic import LACKING
from ..errors import JobError
from ..keys import MIN_PASSWORD_LENGTH, SealingKey
from ..saved_device import async_places
from ..store import (
    PARTIAL,
    BackupFileError,
    check_plain,
    encrypt,
    firmware_mark,
    too_short,
)
from ..texts import WARN, tr
from . import common
from .common import (
    OUTCOME_MARKS,
    JobResult,
    Say,
    _GatewayReader,
    _not_stored,
    _say_checked,
)
from .core import ManagerCore

_LOGGER = logging.getLogger(__name__)


class BackupKeys(ManagerCore):
    """The password and the key pair for gateway backups."""

    async def _async_key_info(self) -> dict[str, Any] | None:
        """Tell whether a password was set; never the key."""
        try:
            key = await self.keys.async_get()
        except keys.KeyUnreadableError:
            return {"created_at": None, "unreadable": True}
        return {"created_at": self.keys.created_at} if key else None

    async def async_key_set(self, password: str, *, replace: bool = False) -> None:
        """Make a key pair for ``password``; only the locked key is stored.

        ``replace`` is for a forgotten password: backups made before keep the
        old one, so it is asked for explicitly.
        """
        if len(password) < MIN_PASSWORD_LENGTH:
            raise JobError(too_short())
        self.raise_if_busy()
        self._rekeying = True
        try:
            # A key that cannot be read is only replaced when that is asked for.
            if not replace and await self._async_key() is not None:
                raise JobError(tr("A password is already set. Change it instead."))
            await self.keys.async_set(
                await self.async_executor(keys.create_key, password)
            )
            await self.automatic.async_forget()
        except keys.KeyNotStoredError as err:
            raise JobError(_not_stored()) from err
        finally:
            self._rekeying = False
        _LOGGER.info("A password for gateway backups was set")

    async def async_key_change(self, current: str, new: str) -> dict[str, int]:
        """Change the password without losing a backup.

        New backups get a new key pair. The backups in the folder that the old
        password opens are given the new one. First the files, then the key: if
        it stops halfway, the old password still works here and the change can
        be repeated.
        """
        if len(new) < MIN_PASSWORD_LENGTH:
            raise JobError(too_short())
        self.raise_if_busy()
        if self._importing:
            # It would keep the old password without being counted.
            raise JobError(
                tr("Something is already running. Wait until it has finished.")
            )
        self._rekeying = True
        try:
            key = (await self.async_backup_key()).key

            def work() -> tuple[SealingKey, int, int]:
                try:
                    keys.check_key(key, current)
                except keys.WrongPasswordError as err:
                    raise JobError(tr("The current password is wrong.")) from err
                try:
                    changed, kept = self.store.relock_all(current, new)
                except (BackupFileError, OSError) as err:
                    raise JobError(_not_stored()) from err
                return keys.create_key(new), changed, kept

            await self.copies.async_password_changes()
            fresh, changed, kept = await self.async_executor(work)
            await self.keys.async_set(fresh)
        except keys.KeyNotStoredError as err:
            raise JobError(_not_stored()) from err
        finally:
            self._rekeying = False
            await self.copies.async_password_changes()
            # Every file with the new password is another one now.
            self.copies.async_soon()
        _LOGGER.info(
            "The password for gateway backups was changed: %s backups have the "
            "new one, %s keep another",
            changed,
            kept,
        )
        return {"changed": changed, "kept": kept}

    @callback
    def async_gateway_create(
        self,
        entry_id: str,
        password: str | SealingKey,
        *,
        radio: bool,
    ) -> str:
        """Read the gateway and store the result encrypted.

        With the key of ``async_backup_key`` no password is needed. A password
        of its own, as before the key pair, still works.
        """
        return self._start(
            "gateway_create", self._gateway_work(entry_id, password, radio=radio)
        )

    def _gateway_work(
        self, entry_id: str, password: str | SealingKey, *, radio: bool
    ) -> Callable[[Say], Awaitable[JobResult]]:
        """Return the work that reads one gateway and stores the result."""
        if isinstance(password, str) and len(password) < MIN_PASSWORD_LENGTH:
            raise JobError(too_short())
        coordinator = self._coordinator(entry_id)
        reader: Any = _GatewayReader(self.hass, coordinator)

        async def work(say: Say) -> JobResult:
            if self._trial(entry_id) is not None:
                say(
                    WARN
                    + tr(
                        "A repeater is being tested. This backup can hold the mode the "
                        "test has set and not the one from before."
                    )
                )
            places = async_places(self.hass, entry_id)
            # They can be put back while this reads.
            raised = self._raised_blinds(entry_id)
            backup = await gateway_engine.read_gateway(
                reader,
                radio=radio,
                progress=say,
                places=places,
                gateway_id=coordinator.eag_id,
            )
            # Also known when the gateway did not deliver its own information.
            backup["eurid"] = coordinator.eag_id
            result = await self._async_store_gateway(
                say, entry_id, backup, places, password, raised=raised
            )
            if not result["partial"] and common.lacks_common_parts(backup):
                await self.automatic.async_note(LACKING, result["backup_id"])
            if isinstance(password, SealingKey) and not result["partial"]:
                await self.automatic.async_made_by_hand(
                    entry_id,
                    result["backup_id"],
                    backup,
                    places,
                    reader.gateway_time,
                    incomplete=common.lacks_common_parts(backup),
                )
            return result

        return work

    async def _async_store_gateway(
        self,
        say: Say,
        entry_id: str,
        backup: dict[str, Any],
        places: gateway_engine.Places,
        password: str | SealingKey,
        mark: str = "",
        raised: Mapping[str, str] | None = None,
    ) -> JobResult:
        """Encrypt and store what was read, and say what it holds."""
        partial = backup["interrupted"] is not None

        def save() -> str:
            # Half of an emoji in a name must not cost the whole backup.
            data = json.dumps(backup, ensure_ascii=False).encode(errors="replace")
            check_plain("gateway", data)
            firmware = firmware_mark(gateway_engine.firmware(backup))
            return self.store.write(
                "gateway",
                encrypt(data, password)
                if isinstance(password, str)
                else keys.seal(data, password),
                mark=firmware + (PARTIAL if partial else "") + mark,
            )

        backup_id = await self.async_executor(save)
        outcome = gateway_engine.report(backup)[0]
        *summary, result = gateway_engine.summary(backup, places)
        for line in summary:
            # Indented is what one device lacks.
            say(f"  {WARN}{line.strip()}" if line.startswith(" ") else line)
        if too_long := self._raised_times(entry_id, raised or {}):
            say(f"{WARN}{too_long}")
            if outcome == "successful":
                outcome = "note"
        _say_checked(say, encrypted=True)
        say(f"{OUTCOME_MARKS[outcome]}{result}")
        return {
            "backup_id": backup_id,
            "errors": len(backup["errors"]),
            "partial": partial,
            "outcome": outcome,
        }
