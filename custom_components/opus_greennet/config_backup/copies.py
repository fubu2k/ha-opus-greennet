"""Copies every encrypted backup to a network storage of Home Assistant.

The backup in Home Assistant is made first and counts on its own: a storage that is
off never makes a backup fail. What is missing there is copied later, and until then
a notification says so. ``storage.py`` reaches the files.

Backups that are not encrypted are never copied. Those are the ones of Home Assistant
from before a password was set.

Which files on the storage are ours is noted here with their checksum. Nothing else
there is ever replaced or removed.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from contextlib import suppress
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.components import persistent_notification
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_call_later, async_track_time_interval
from homeassistant.helpers.start import async_at_started
from homeassistant.util import dt as dt_util

from ..const import DOMAIN
from ..stores import Store
from . import storage
from .automatic import expendable
from .errors import JobError
from .keys import BackupKey, KeyUnreadableError, is_sealed, key_of
from .storage import (
    StorageAwayError,
    StorageConflictError,
    StorageError,
    StorageFileError,
)
from .store import (
    AUTOMATIC,
    HA_MAGIC,
    UPLOADED,
    BackupFileError,
    check_encrypted,
    is_encrypted_name,
    kind_of,
    made_at,
)
from .texts import set_language, tr

if TYPE_CHECKING:
    from .manager import BackupManager

_LOGGER = logging.getLogger(__name__)

NOTIFICATION = f"{DOMAIN}_backup_copy"
# Until the next attempt; the last one is repeated until it works.
RETRY_SECONDS = (300, 1800, 3600)
# A storage that is off is given up by the system after about half a minute.
PATIENCE = 120
# So long it can be off without counting as not working: until the third attempt.
LASTING = timedelta(seconds=sum(RETRY_SECONDS[:-1]))
# Also without a new backup: the copies can be gone from the storage.
LOOK_AGAIN = timedelta(hours=24)
# What is noted of each copy; other notes are from an older version.
NOTED = {"content", "sha256", "file", "made"}
# Counts the password changes here, and tells of each copy up to which one it is known
# to be in step. Notes from an older version lack it and count as not in step.
CHANGES = "password_changes"
# Which key was in use here when that was so. Each new password brings another one, and
# unlike these notes the key is known to have reached the disk.
KEY = "key"


def _job_error(err: StorageError) -> JobError:
    """Return the error for a dialog, with what Home Assistant told."""
    return JobError(f"{err} {err.state}" if err.state else str(err))


def _has_other_lock(data: bytes, present: BackupKey | None) -> bool:
    """Return whether a backup for the present key holds it locked in another way.

    Nothing else tells without the password that this part of a file is damaged.
    """
    sealed = data.removeprefix(HA_MAGIC)
    if present is None or not is_sealed(sealed):
        return False
    found = key_of(sealed)
    return found.bound == present.bound and found.locked != present.locked


class StorageCopies:
    """The chosen storage, what was copied to it, and what is still missing."""

    def __init__(self, manager: BackupManager) -> None:
        """Prepare the file; nothing runs before ``async_start``."""
        self._manager = manager
        self._hass: HomeAssistant = manager.hass
        self._store: Store[dict[str, Any]] = Store(
            manager.hass, 1, f"{DOMAIN}.backup_copies", private=True
        )
        self._data: dict[str, Any] = {"storage": None, "copies": {}, CHANGES: 0}
        self._loaded = False
        self._unreadable = False
        self._error: str | None = None
        # What Home Assistant told about the connection at that attempt.
        self._storage_state: str | None = None
        # Held for one file at a time, so that the page never waits for all of them.
        self._lock = asyncio.Lock()
        self._again = False
        self._task: asyncio.Task[None] | None = None
        self._thread: asyncio.Future[Any] | None = None
        self._failures = 0
        # Since when no attempt worked, and whether that is so for long.
        self._failed_since: datetime | None = None
        self._lasting = False
        self._told: str | None = None
        self._stop_retry: CALLBACK_TYPE | None = None
        self._stop_looking: CALLBACK_TYPE | None = None
        # Right after a start the network may follow later: that is no news yet.
        self._starting = True

    # -- state -----------------------------------------------------------------

    async def async_start(self) -> None:
        """Copy what is missing once Home Assistant has started."""
        await self._async_load()

        @callback
        def started(_: HomeAssistant) -> None:
            self.async_soon()

        async_at_started(self._hass, started)

        @callback
        def look(_: datetime) -> None:
            self.async_soon()

        if self._stop_looking is None:
            self._stop_looking = async_track_time_interval(self._hass, look, LOOK_AGAIN)

    async def _async_load(self) -> None:
        if self._loaded:
            return
        try:
            loaded = await self._store.async_load()
        except HomeAssistantError as err:
            _LOGGER.warning(
                "The settings of the backup copies cannot be read, so nothing is "
                "copied: %s",
                err,
            )
            loaded = None
            self._unreadable = True
        if not self._loaded and isinstance(loaded, dict):
            chosen, copies = loaded.get("storage"), loaded.get("copies")
            changes = loaded.get(CHANGES)
            self._data = {
                "storage": chosen if isinstance(chosen, str) else None,
                "copies": {
                    name: {
                        backup_id: copy
                        for backup_id, copy in noted.items()
                        if isinstance(copy, dict) and copy.keys() >= NOTED
                    }
                    for name, noted in (
                        copies if isinstance(copies, dict) else {}
                    ).items()
                    if isinstance(noted, dict)
                },
                CHANGES: changes if isinstance(changes, int) else 0,
            }
        self._loaded = True

    @property
    def _chosen(self) -> str | None:
        name: str | None = self._data["storage"]
        return name

    def _copies(self, name: str) -> dict[str, dict[str, Any]]:
        copies: dict[str, dict[str, Any]] = self._data["copies"].setdefault(name, {})
        return copies

    @property
    def failing(self) -> bool | None:
        """Return whether copying does not work, and not only for a moment.

        None if that is not known yet: the storage may only be off for a moment.
        """
        if self._unreadable:
            return True
        if self._chosen is None:
            return False
        if self._lasting or not storage.supported(self._hass):
            return True
        # The first attempt after a start is still to come.
        return None if self._failures or self._starting else False

    async def async_info(self) -> dict[str, Any]:
        """Return what the page shows; this never waits for the storage."""
        await self._async_load()
        name = self._chosen
        missing = 0
        if name is not None:
            copies = self._copies(name)
            local = await self._manager.async_executor(
                self._manager.store.encrypted_files
            )
            missing = sum(
                not self._is_copied(copies.get(backup_id), found)
                for backup_id, found in local.items()
            )
        return {
            "supported": storage.supported(self._hass),
            "storage": name,
            "missing": missing,
            "error": self._error,
            "storage_state": self._storage_state,
            "running": self._task is not None and not self._task.done(),
        }

    @staticmethod
    def _is_copied(copy: dict[str, Any] | None, found: tuple[int, int]) -> bool:
        return copy is not None and copy["file"] == list(found)

    async def _async_work[T](self, work: Callable[[], T]) -> T:
        """Reach the storage in a thread, but do not wait for it forever.

        A thread that hangs cannot be stopped. No second one is started then.
        """
        async with self._lock:
            if self._thread is not None and not self._thread.done():
                raise StorageAwayError(tr("The network storage does not answer."))
            self._thread = thread = asyncio.ensure_future(
                self._manager.async_executor(work)
            )
            # Its error is of no interest any more once nobody waits for it.
            thread.add_done_callback(lambda done: done.cancelled() or done.exception())
            try:
                async with asyncio.timeout(PATIENCE):
                    return await asyncio.shield(thread)
            except TimeoutError as err:
                raise StorageAwayError(
                    tr("The network storage does not answer.")
                ) from err

    async def _async_on[T](self, name: str, work: Callable[[], T]) -> T:
        """Work on a storage; if it is away, say what Home Assistant knows of it."""
        try:
            return await self._async_work(work)
        except StorageAwayError as err:
            # Asked only now: before, it may still have been connected.
            with suppress(StorageError):
                for found in await storage.async_storages(self._hass):
                    if found.name == name:
                        err.state = storage.state_text(found.state)
            raise

    async def _async_usable(self, name: str) -> None:
        """Refuse a storage that is gone, or that is not for writing any more."""
        storages = await storage.async_storages(self._hass)
        if not any(found.name == name and found.usable for found in storages):
            raise StorageError(
                tr(
                    "The network storage {name} is not set up any more, or not "
                    "as a writable share.",
                    name=name,
                )
            )

    # -- commands --------------------------------------------------------------

    async def async_options(self) -> list[dict[str, Any]]:
        """Return the network storages to choose from."""
        try:
            return [s.as_dict() for s in await storage.async_storages(self._hass)]
        except StorageError as err:
            raise JobError(str(err)) from err

    async def async_set(self, name: str | None) -> None:
        """Choose a storage, or none. What was copied stays where it is."""
        await self._async_load()
        if name is not None:
            try:
                await self._async_usable(name)
                await self._async_on(name, lambda: storage.probe(name))
            except StorageError as err:
                raise _job_error(err) from err
        # A copy that is running notices this after the file it is at.
        self._data["storage"] = name
        self._unreadable = False
        await self._store.async_save(self._data)
        self._async_settled()
        self.async_soon()

    async def async_password_changes(self) -> None:
        """Let the copies follow the backups that get a new password.

        Called before, in case Home Assistant stops halfway, and after: a copy that
        was made in between may still be of the backup with the password before.
        """
        await self._async_load()
        self._data[CHANGES] += 1
        if any(self._data["copies"].values()) and not self._unreadable:
            await self._store.async_save(self._data)

    async def async_list(self) -> list[dict[str, Any]]:
        """Return the backups on the storage that are not here any more."""
        try:
            name = await self._async_ready()
            there = await self._async_on(name, lambda: storage.listing(name))
        except StorageError as err:
            raise _job_error(err) from err
        local = await self._manager.async_executor(self._manager.store.encrypted_files)
        found = []
        for file, size in there.items():
            backup_id = file.rpartition(".")[0]
            if backup_id in local:
                continue
            try:
                made = made_at(backup_id)
            except ValueError:
                # A day that does not exist: not one of ours.
                continue
            found.append(
                {
                    "id": backup_id,
                    "kind": backup_id.partition("-")[0],
                    "size": size,
                    "stored_at": made.isoformat(),
                    "uploaded": backup_id.endswith(UPLOADED),
                }
            )
        return sorted(found, key=lambda b: str(b["stored_at"]), reverse=True)

    async def async_fetch(self, backup_id: str) -> None:
        """Bring one backup back from the storage, under its own name."""
        store = self._manager.store
        file = store.path(backup_id).name
        if not is_encrypted_name(file):
            raise JobError(tr("Unknown backup."))
        try:
            name = await self._async_ready()
            data = await self._async_on(name, lambda: storage.read(name, file))
            copy = self._copies(name).get(backup_id)
            if copy and copy["content"] != storage.content_digest(data):
                # An older backup of ours would open under this name as well.
                raise StorageError(tr("The copy was changed on the network storage."))
        except StorageError as err:
            raise _job_error(err) from err
        await self._manager.async_adopt(backup_id, data)
        # It is a new file here: compare it with the copy, then both are in step again.
        self.async_soon()

    async def _async_ready(self) -> str:
        await self._async_load()
        if (name := self._chosen) is None:
            raise StorageError(tr("No network storage is chosen."))
        await self._async_usable(name)
        return name

    # -- copying ---------------------------------------------------------------

    @callback
    def async_soon(self) -> None:
        """Copy what is missing, in the background."""
        if self._chosen is None or not storage.supported(self._hass):
            return
        self._again = True
        if self._task is None or self._task.done():
            self._task = self._hass.async_create_background_task(
                self._async_run(), f"{DOMAIN} backup copies"
            )

    @callback
    def async_stop(self) -> None:
        """Stop waiting for the next attempt."""
        if self._stop_retry is not None:
            self._stop_retry()
            self._stop_retry = None

    @callback
    def async_shutdown(self) -> None:
        """Stop for good: Home Assistant is stopping."""
        self.async_stop()
        if self._stop_looking is not None:
            self._stop_looking()
            self._stop_looking = None

    async def _async_run(self) -> None:
        # Nobody asked, so there is no language of a page.
        set_language(self._hass.config.language)
        while self._again:
            self._again = False
            self.async_stop()
            error: str | None
            state: str | None = None
            if (name := self._chosen) is None:
                return
            try:
                error = await self._async_sync(name)
            except StorageError as err:
                error, state = str(err), err.state
            except Exception:
                _LOGGER.exception("The backups could not be copied")
                error = tr("Unexpected error, see the Home Assistant log for details.")
            if self._chosen != name:
                # Switched off, or another one: that starts over on its own.
                continue
            if error is None:
                _LOGGER.debug("The copies on the network storage are complete")
                self._async_settled()
            else:
                self._async_failed(error, state)
            self._starting = False

    @callback
    def _async_settled(self) -> None:
        self.async_stop()
        self._error = self._told = self._storage_state = None
        self._failures = 0
        self._failed_since = None
        self._lasting = False
        persistent_notification.async_dismiss(self._hass, NOTIFICATION)
        self._manager.async_state_changed()

    @callback
    def _async_failed(self, error: str, state: str | None = None) -> None:
        """Say so, and try again later.

        The state may change from one attempt to the next, so it is no news by itself.
        """
        if error != self._error:
            # Not every hour for as long as the storage is off.
            told = f"{error} {state}" if state else error
            _LOGGER.warning("The backups could not be copied: %s", told)
        self._error = error
        self._storage_state = state
        delay = RETRY_SECONDS[min(self._failures, len(RETRY_SECONDS) - 1)]
        self._failures += 1
        _LOGGER.debug(
            "The copies are not complete, failure %d, next attempt in %d s",
            self._failures,
            delay,
        )
        # Not the number of attempts: each new backup makes one at once.
        now = dt_util.utcnow()
        self._failed_since = self._failed_since or now
        self._lasting = now - self._failed_since >= LASTING
        # Once per reason: one that was read and closed must not come back every hour.
        if not self._starting and error != self._told:
            self._told = error
            persistent_notification.async_create(
                self._hass,
                tr(
                    "The copy on the network storage {name} is not complete. The "
                    "backup page tells why.\n\nNothing was changed in your backups "
                    "in Home Assistant. The copy is made up for on its own once the "
                    "storage works again.",
                    name=self._chosen,
                ),
                tr("OPUS backups not copied"),
                NOTIFICATION,
            )

        @callback
        def again(_: datetime) -> None:
            self._stop_retry = None
            self.async_soon()

        self._stop_retry = async_call_later(self._hass, delay, again)
        self._manager.async_state_changed()

    async def _async_key(self) -> tuple[str | None, BackupKey | None]:
        """Return the present key and what tells it from those before.

        The name is None if the key cannot be read.
        """
        try:
            sealing = await self._manager.keys.async_get()
        except KeyUnreadableError:
            return None, None
        return (sealing.key.public.hex(), sealing.key) if sealing else ("", None)

    async def _async_sync(self, name: str) -> str | None:
        """Copy what is missing and tidy up; return what did not work."""
        await self._async_usable(name)
        there = await self._async_on(name, lambda: storage.listing(name))
        store = self._manager.store
        copies = self._copies(name)
        made = await self._manager.automatic.async_made_here()
        # First this: a password that changes from here on makes another round.
        changes = self._data[CHANGES]
        local = await self._manager.async_executor(store.encrypted_files)
        key, present = await self._async_key()
        problems: list[str] = []
        for backup_id in copies.keys() & made.keys():
            # Its file can have been copied before it was noted as automatic.
            copies[backup_id]["made"] = list(made[backup_id])
        # The latest first: it is the one that is needed most.
        for backup_id in sorted(local, key=lambda b: b.split("-", 1)[1], reverse=True):
            if self._chosen != name:
                return None
            copy = copies.get(backup_id)
            file = store.path(backup_id).name
            if (
                self._is_copied(copy, local[backup_id])
                and there.get(file) == local[backup_id][1]
            ):
                if copy:
                    copy |= {CHANGES: changes, KEY: key}
                continue
            try:
                data = await self._manager.async_executor(store.read, backup_id)
            except BackupFileError:
                # Deleted just now.
                continue
            except OSError as err:
                problems.append(f"{file}: {storage.reason(err)}")
                continue
            if kind_of(data) is None:
                # Its name says otherwise, but this is what counts.
                problems.append(
                    tr("{file} is not encrypted and is not copied.", file=file)
                )
                continue
            try:
                check_encrypted(
                    "ha" if backup_id.startswith("ha-") else "gateway", data
                )
            except BackupFileError:
                # It must not take the place of a good copy.
                problems.append(
                    tr("{file} is damaged here and is not copied.", file=file)
                )
                continue
            relocked = (
                copy
                and there.get(file) == len(data)
                and copy["content"] == storage.content_digest(data)
                and copy["sha256"] != storage.digest_of(data)
            )
            if (
                copy
                and relocked
                and copy.get(CHANGES) == self._data[CHANGES]
                # Notes from an older version do not name the key.
                and key in (None, copy.get(KEY, key))
            ):
                if key is None:
                    # Whether the password is another one is not known.
                    problems.append(
                        tr(
                            "{file} is another one than its copy, but the key for "
                            "backups cannot be read. The copy was left alone.",
                            file=file,
                        )
                    )
                    continue
                # Only the locked key is another one, but no password was changed here.
                # The signature does not cover it, so it can be damaged: keep the copy.
                copy["file"] = list(local[backup_id])
                continue
            if relocked and _has_other_lock(data, present):
                problems.append(
                    tr(
                        "{file} is another one than its copy, but its locked key is "
                        "not the one that is stored here. The copy was left alone.",
                        file=file,
                    )
                )
                continue
            known = copy["sha256"] if copy else None

            def work(
                file: str = file, data: bytes = data, known: str | None = known
            ) -> str:
                return storage.write(name, file, data, known)

            try:
                digest = await self._async_on(name, work)
            except StorageFileError as err:
                problems.append(str(err))
                continue
            # The gateway it belongs to, for tidying up. None if it is not automatic.
            # One that was brought back is only known from the copy.
            known_made = copy["made"] if copy else None
            copies[backup_id] = {
                # Of the file there, and of the backup whatever its password is.
                "sha256": digest,
                "content": storage.content_digest(data),
                "file": list(local[backup_id]),
                "made": list(made[backup_id]) if backup_id in made else known_made,
                CHANGES: changes,
                KEY: key,
            }
            there[file] = len(data)
            await self._store.async_save(self._data)
        await self._async_tidy_up(name, there, problems)
        return "\n".join(dict.fromkeys(problems)) or None

    async def _async_tidy_up(
        self, name: str, there: dict[str, int], problems: list[str]
    ) -> None:
        """Remove old automatic backups from the storage, by the same rules as here.

        Only what was copied from here, and what is not here any more: the backups
        here were tidied up already, with all exceptions.
        """
        store = self._manager.store
        copies = self._copies(name)
        # Not the list from before copying: one may have been brought back since.
        local = await self._manager.async_executor(store.encrypted_files)
        groups: dict[tuple[str, bool], dict[str, datetime]] = {}
        for backup_id, copy in list(copies.items()):
            if store.path(backup_id).name not in there:
                if backup_id not in local:
                    # Somebody removed it there.
                    del copies[backup_id]
            elif copy["made"] and AUTOMATIC in backup_id:
                entry_id, partial = copy["made"]
                groups.setdefault((entry_id, partial), {})[backup_id] = made_at(
                    backup_id
                )
        now = dt_util.now().replace(tzinfo=None)
        last, months = await self._manager.automatic.async_keep()
        kept = await self._manager.automatic.async_kept()
        for (entry_id, _), group in groups.items():
            if entry_id in kept:
                continue
            for backup_id in expendable(group, now, last, months):
                if backup_id in local:
                    continue
                file = store.path(backup_id).name
                content = copies[backup_id]["content"]

                def work(file: str = file, content: str = content) -> None:
                    storage.remove(name, file, content)

                try:
                    await self._async_on(name, work)
                except StorageConflictError as err:
                    # Not ours any more: do not touch it again.
                    problems.append(str(err))
                except StorageFileError as err:
                    # Still ours, so it is tried again.
                    problems.append(str(err))
                    continue
                else:
                    _LOGGER.info("Old copy on the network storage removed: %s", file)
                del copies[backup_id]
        await self._store.async_save(self._data)
