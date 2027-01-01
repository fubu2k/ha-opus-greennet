"""Backup manager: saving, comparing and restoring as jobs."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from argparse import Namespace
from collections.abc import Awaitable, Callable
from contextlib import suppress
from copy import deepcopy
from functools import partial
from typing import Any

from homeassistant.auth.models import User
from homeassistant.core import callback

from ...const import CONF_EAG_ID, DOMAIN
from ...coordinator import gateway_mask
from .. import gateway_engine, gateway_restore, ha_engine, keys, undo, undo_home
from ..client import InternalClient
from ..errors import JobError
from ..keys import SealingKey
from ..store import (
    SAFETY,
    BackupFileError,
    BackupKind,
    Seal,
    check_plain,
    parse_ha_backup,
    seal_ha,
)
from ..texts import BAD, GOOD, LANGUAGE, WARN, tr
from . import common
from .common import (
    ENGINE_ERRORS,
    JobResult,
    RestoreCheck,
    Say,
    _hand_over,
    _load_blueprint,
    _load_yaml,
    _masked,
    _not_saved,
    _say_checked,
    _yaml_tags,
)
from .state import PageState

_LOGGER = logging.getLogger(__name__)


class Jobs(PageState):
    """Saving, comparing and restoring as jobs of the page."""

    async def _async_engine[T](self, say: Say, work: Callable[[], Awaitable[T]]) -> T:
        """Run engine code in a worker thread with its own event loop.

        The engine compares every entity with every automation; on Home
        Assistant's own loop that would hold up everything else.
        """
        loop = self.hass.loop

        async def run() -> T:
            ha_engine.OUTPUT.set(lambda text: _hand_over(loop, say, text))
            return await work()

        return await self.async_executor(lambda: asyncio.run(run()))

    def _ha_mask(self, backup: dict[str, Any] | None = None) -> Callable[[str], str]:
        """Return what hides the gateways' IDs in texts about Home Assistant.

        Older versions named entities after the whole ID. It is hidden in what is
        shown only, never in what is saved, compared or written.
        """
        ids = ha_engine.gateway_ids(backup or {})
        for entry in self.hass.config_entries.async_entries(DOMAIN):
            ids.add(entry.data.get(CONF_EAG_ID) or "")
        return gateway_mask(*ids)

    async def _async_load(
        self, backup_id: str, password: str | None = None
    ) -> tuple[dict[str, Any], str]:
        def load() -> tuple[dict[str, Any], str]:
            data = self.store.read(backup_id)
            return parse_ha_backup(data, password), hashlib.sha256(data).hexdigest()

        return await self.async_executor(load)

    async def _async_ha_seal(self) -> Seal:
        """Return what encrypts a Home Assistant backup.

        Without a password for backups it stays plain, as it always was. A key that
        cannot be read is an error: the backup must not turn out plain unnoticed.
        """
        if (sealing := await self._async_key()) is None:
            return bytes
        return partial(seal_ha, sealing=sealing)

    async def _async_keep(
        self,
        say: Say,
        kind: BackupKind,
        document: dict[str, Any],
        *,
        mark: str = "",
        seal: Seal = bytes,
        undoable: bool = True,
    ) -> str:
        """Save the state before something is written; without it nothing is.

        ``undoable`` is off if an undo cannot take all of it back.
        """

        def save() -> str:
            data = json.dumps(document, ensure_ascii=False).encode(errors="replace")
            check_plain(kind, data)
            sealed = seal(data)
            backup_id = self.store.write(kind, sealed, mark=mark + SAFETY)
            if self.store.read(backup_id) != sealed:
                raise BackupFileError(tr("The backup cannot be read."))
            return backup_id

        try:
            backup_id = await self.async_executor(save)
        except (BackupFileError, OSError) as err:
            raise _not_saved(err) from err
        if undoable:
            text = tr("The present state is saved, so this can be undone.")
        else:
            text = tr("The present state is saved.")
        say(f"{GOOD}{text}")
        return backup_id

    async def _async_home(
        self, client: Any, failed: set[str] | None = None
    ) -> dict[str, Any]:
        """Read all of Home Assistant that a restore can change.

        What is there but cannot be read is added to ``failed``.
        """
        failed = set() if failed is None else failed
        args = self._engine_args(
            everything=True, skip=[], failed=failed, other_brands=True
        )
        backup = await self._async_engine(
            lambda _: None, lambda: ha_engine.build_backup(client, args, verbose=False)
        )
        if backup is None:
            raise JobError(tr("No OPUS gateway is set up."))
        return backup

    async def _async_narrow(
        self, client: Any, undo_id: str, before: dict[str, Any], seal: Seal, say: Say
    ) -> None:
        """Leave only what the restore has changed in the state before it."""
        try:
            failed: set[str] = set()
            after = await self._async_home(client, failed)
            if failed - set(before[undo_home.KEY]["unread"]):
                # What is missing there would count as changed. What could not be
                # read before either is not part of the state from before.
                raise JobError(", ".join(sorted(failed)))
            if silent := undo_home.unanswered(before, after):
                raise JobError(", ".join(silent))

            def save() -> None:
                kept = undo_home.narrow(before, after)
                data = json.dumps(kept, ensure_ascii=False).encode(errors="replace")
                self.store.replace(undo_id, seal(data))

            await self.async_executor(save)
        except (JobError, BackupFileError, ha_engine.HAError, OSError) as err:
            # The whole state before is still there, and just as good.
            _LOGGER.debug("The state before a restore stays whole: %s", err)
            text = tr("What the restore has changed could not be determined.")
            say(f"{WARN}{text}")

    async def _async_settle(
        self,
        undo_id: str,
        before: dict[str, Any],
        plans: list[gateway_restore.DevicePlan],
        seal: Seal,
        say: Say,
        *,
        moved: bool = False,
    ) -> str | None:
        """Bring the state before writing in line with what was sent.

        ``moved`` tells whether entities were taken over in Home Assistant.
        """
        if not moved:
            before[undo.KEY].pop(undo.HOME, None)
        if moved or any(plan.sent for plan in plans):
            await self._async_narrow_gateway(undo_id, before, plans, seal, say)
            return undo_id
        # Nothing has left, so there is nothing to undo.
        with suppress(BackupFileError, OSError):
            await self.async_executor(self.store.delete, undo_id)
        return None

    async def _async_narrow_gateway(
        self,
        undo_id: str,
        before: dict[str, Any],
        plans: list[gateway_restore.DevicePlan],
        seal: Seal,
        say: Say,
    ) -> None:
        """Leave only what was sent to the gateway in the state before it."""

        def save() -> None:
            kept = undo.narrow(before, plans)
            data = json.dumps(kept, ensure_ascii=False).encode(errors="replace")
            self.store.replace(undo_id, seal(data))

        try:
            await self.async_executor(save)
        except (BackupFileError, OSError) as err:
            # The whole state before is still there: rather too much than nothing.
            _LOGGER.debug("The state before writing back stays whole: %s", err)
            text = tr(
                "The backup from before writing also holds what was not written "
                "in the end."
            )
            say(f"{WARN}{text}")

    def _engine_args(self, **values: Any) -> Namespace:
        return Namespace(
            integration=DOMAIN,
            config_dir=self.hass.config.config_dir,
            load_yaml=_load_yaml,
            yaml_tags=_yaml_tags,
            load_blueprint=_load_blueprint,
            **values,
        )

    @callback
    def async_create(
        self,
        user: User,
        *,
        everything: bool,
        skip: list[str] | None = None,
        other_brands: bool = False,
    ) -> str:
        """Back up what Home Assistant keeps around the gateways."""
        return self._start(
            "create",
            self._ha_work(
                user, everything=everything, skip=skip, other_brands=other_brands
            ),
        )

    @callback
    def async_create_all(
        self,
        user: User,
        key: SealingKey,
        *,
        everything: bool,
        skip: list[str],
        other_brands: bool = False,
    ) -> str:
        """Back up Home Assistant and then every gateway, without radio requests.

        What fails does not keep the rest from being saved; the result names it.
        """
        entries = self.hass.config_entries.async_entries(
            DOMAIN, include_ignore=False, include_disabled=False
        )
        ha_work = self._ha_work(
            user, everything=everything, skip=skip, other_brands=other_brands
        )

        async def gateway(say: Say, entry_id: str) -> JobResult:
            return await self._gateway_work(entry_id, key, radio=False)(say)

        parts: list[tuple[str, Callable[[Say], Awaitable[JobResult]]]] = [
            ("Home Assistant", ha_work),
            *(
                (entry.title, partial(gateway, entry_id=entry.entry_id))
                for entry in entries
            ),
        ]

        async def work(say: Say) -> JobResult:
            failed: list[str] = []
            noted: list[str] = []
            hints: list[str] = []

            def under(text: str) -> None:
                # Indented, so that the log shows them below their heading.
                say("\n".join(f"  {line}" for line in text.split("\n")))

            for title, part in parts:
                say(f"== {title}")
                try:
                    result = await part(under)
                except ENGINE_ERRORS as err:
                    under(f"{BAD}{err}")
                    failed.append(title)
                    continue
                except Exception:
                    _LOGGER.exception("Backing up %s failed", title)
                    under(
                        BAD
                        + tr(
                            "Unexpected error, see the Home Assistant log for details."
                        )
                    )
                    failed.append(title)
                    continue
                if result.get("warnings") or result.get("outcome") == "incomplete":
                    noted.append(title)
                elif result.get("outcome") == "note":
                    hints.append(title)
            if len(failed) == len(parts):
                raise JobError(tr("Nothing could be backed up, see the log."))
            return {
                "failed": failed,
                "noted": noted,
                "outcome": "incomplete"
                if failed or noted
                else "note"
                if hints
                else "successful",
                "hints": hints,
            }

        return self._start("create_all", work)

    def _ha_work(
        self,
        user: User,
        *,
        everything: bool,
        skip: list[str] | None,
        other_brands: bool,
    ) -> Callable[[Say], Awaitable[JobResult]]:
        """Return the work that backs up the side of Home Assistant."""
        client: Any = InternalClient(self.hass, user, self._stopping)

        async def work(say: Say) -> JobResult:
            mask = self._ha_mask()
            seal = await self._async_ha_seal()
            backup = await self._async_engine(
                lambda text: say(mask(text)),
                lambda: ha_engine.build_backup(
                    client,
                    self._engine_args(
                        everything=everything,
                        skip=skip or [],
                        other_brands=other_brands,
                    ),
                ),
            )
            if backup is None:
                raise JobError(
                    tr("No OPUS gateway is set up, there is nothing to back up.")
                )

            def save() -> str:
                data = json.dumps(backup, ensure_ascii=False, indent=1).encode(
                    errors="replace"
                )
                check_plain("ha", data)
                return self.store.write("ha", seal(data))

            backup_id = await self.async_executor(save)
            _say_checked(say, encrypted=seal is not bytes)
            warnings = [mask(line) for line in backup["warnings"]]
            for line in warnings:
                say(WARN + tr("Note: {line}", line=line))
            return {"backup_id": backup_id, "warnings": warnings}

        return work

    @callback
    def async_compare(
        self, user: User, backup_id: str, password: str | None = None
    ) -> str:
        """Compare a backup with the current state; changes nothing."""
        client: Any = InternalClient(self.hass, user, self._stopping)

        async def work(say: Say) -> JobResult:
            saved, _ = await self._async_load(backup_id, password)
            mask = self._ha_mask(saved)
            result = await self._async_engine(
                lambda text: say(mask(text)),
                lambda: ha_engine.compare_backup(client, saved, self._engine_args()),
            )
            if result is None:
                raise JobError(tr("No OPUS gateway is set up."))
            sections = result.sections
            return await self.async_executor(
                lambda: _masked({"sections": sections}, mask)
            )

        return self._start("compare", work, backup_id)

    @callback
    def async_restore(
        self,
        user: User,
        backup_id: str,
        *,
        apply: bool,
        overwrite: bool,
        check_id: str | None = None,
        password: str | None = None,
    ) -> str:
        """Check (dry run) or run a restore.

        A restore only runs right after the check it names, by the same user
        and with the same file and options. The check is repeated first: if it
        shows anything else now, nothing is changed. The present state is saved
        before, and restoring that backup with ``overwrite`` undoes the restore.
        Only the check needs the password of an encrypted backup.
        """
        client: Any = InternalClient(self.hass, user, self._stopping)
        checked = self._checked
        if apply and (
            checked is None
            or (checked.job_id, checked.user_id, checked.backup_id, checked.overwrite)
            != (check_id, user.id, backup_id, overwrite)
            or common.monotonic() - checked.time > common.CHECK_SECONDS
        ):
            raise JobError(tr("Please check first, then restore."))
        if apply and not any(gateway["loaded"] for gateway in self.gateways()):
            raise JobError(tr("The gateway is not connected. Add it again first."))

        async def work(say: Say) -> JobResult:
            self._async_hold_restore()
            if apply and checked is not None:
                # The plans are compared as text: keep the language of the check.
                LANGUAGE.set(checked.language)
            if missing := client.missing(ha_engine.NEEDED_COMMANDS):
                raise JobError(
                    tr(
                        "This version of Home Assistant does not fit: {commands} is "
                        "missing. Nothing was written. Update the integration.",
                        commands=", ".join(missing),
                    )
                )
            if apply and checked is not None:
                # As the check has read it. The file must still be the same, see below.
                saved = deepcopy(checked.saved)
                digest = await self.async_executor(
                    lambda: hashlib.sha256(self.store.read(backup_id)).hexdigest()
                )
            else:
                saved, digest = await self._async_load(backup_id, password)
            loaded = saved
            mask = self._ha_mask(saved)
            seal = await self._async_ha_seal() if apply else bytes
            # By its content: the name of an encrypted backup can say anything.
            undoing = undo_home.KEY in saved

            async def run(apply: bool, say: Say) -> ha_engine.Report:
                # Only what is really written can depend on what was saved before:
                # the check before it has to show the same as the first one.
                unsaved = failed if apply else ()
                restorer = ha_engine.Restorer(
                    client,
                    saved,
                    self._engine_args(
                        apply=apply, overwrite=overwrite or undoing, failed=unsaved
                    ),
                )
                await self._async_engine(say, restorer.run)
                return restorer.report

            undo_id = None
            before: dict[str, Any] = {}
            failed: set[str] = set()
            unsaved: list[str] = []
            by_hand: list[str] = []
            if undoing:
                original, now = saved, await self._async_home(client)
                saved = await self.async_executor(undo_home.prepare, original, now)
                by_hand = await self.async_executor(undo_home.by_hand, original, now)
            if apply:
                if checked is None or checked.digest != digest:
                    raise JobError(
                        tr(
                            "The backup was changed since the check. Please "
                            "check again."
                        )
                    )
                try:
                    state = await self._async_home(client, failed)
                except ha_engine.HAError as err:
                    raise _not_saved(err) from err
                before = undo_home.mark(state, backup_id, failed)
                by_hand += await self.async_executor(
                    undo_home.options_lost, before, saved
                )
                if (await run(False, lambda _: None)).plan != checked.plan:
                    raise JobError(
                        tr(
                            "Home Assistant has changed since the check. "
                            "Nothing was written, please check again."
                        )
                    )
                # Only now: the check had to show the same with all of it. What
                # could not be saved is then not written, and that is said.
                saved, unsaved = await self.async_executor(
                    undo_home.leave_out, saved, failed
                )
                undo_id = await self._async_keep(say, "ha", before, seal=seal)
            report = await run(apply, lambda text: say(mask(text)))
            if undo_id is not None:
                await self._async_narrow(client, undo_id, before, seal, say)
            if not apply:
                assert self.job is not None
                self._async_hold_restore(
                    RestoreCheck(
                        job_id=self.job["id"],
                        user_id=user.id,
                        backup_id=backup_id,
                        overwrite=overwrite,
                        digest=digest,
                        saved=loaded,
                        time=common.monotonic(),
                        plan=report.plan,
                        language=LANGUAGE.get(),
                    )
                )
            shown = {
                "counts": report.counts,
                "manual": report.manual + by_hand,
                "errors": report.errors
                + [
                    tr("{name} cannot be read and was left alone.", name=name)
                    for name in unsaved
                ],
                "actions": sorted(report.actions),
                "references": report.references,
                "overwrite": overwrite,
                "undo": undoing,
                "undo_id": undo_id,
                # What is not in the log is only counted.
                "log_cut": self.job is not None
                and len(self.job["lines"]) > common.MAX_LINES,
                # The list cannot tell it of an encrypted backup.
                "ha_version": gateway_engine.as_text(loaded.get("ha_version")),
            }
            if undoing:
                shown["stays"] = await self.async_executor(
                    undo_home.stays, original, now
                )
                shown["whole"] = undo_home.is_whole(original)
            return await self.async_executor(_masked, shown, mask)

        return self._start("restore" if apply else "check", work, backup_id)

    async def _async_seal(self, own: Seal | None) -> Seal:
        """Return what encrypts the state before writing to the gateway.

        Like every new gateway backup it is made for the keys and signed, so it
        opens with the password for gateway backups. Only while none is set, it
        gets the password of the backup that is written back.
        """
        if (sealing := await self._async_key()) is not None:
            return partial(keys.seal, sealing=sealing)
        if own is None:
            raise JobError(tr("Please check again first."))
        return own
