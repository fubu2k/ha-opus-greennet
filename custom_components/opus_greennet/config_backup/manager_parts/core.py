"""Backup manager: its state and what every part of it needs."""

from __future__ import annotations

import asyncio
import logging
import threading
from collections.abc import Awaitable, Callable, Mapping
from contextvars import copy_context
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast
from uuid import uuid4

from homeassistant.components.websocket_api.connection import current_connection
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send

from ... import blind_times, repeater_trial
from ...api import OpusApiError
from ...const import CONF_EAG_ID, DOMAIN
from ...coordinator import OpusGreenNetCoordinator, gateway_mask
from ...page_log import safe_text
from .. import gateway_restore, keys
from ..automatic import AutomaticBackup
from ..copies import StorageCopies
from ..deviations import DeviationWarning
from ..errors import JobError, async_error_text, sendable
from ..keys import KeyStore, SealingKey
from ..open_parts import OpenParts
from ..saved_device import async_places, async_present_devices, saved_devices
from ..settings_copy import (
    CopyDevice,
    OpenCopies,
    OpenCopy,
    Source,
    copy_devices,
    wanted_device,
)
from ..settings_templates import async_setting_templates
from ..store import FOLDER, BackupStore
from ..texts import BAD, LANGUAGE, WARN, tr
from . import common
from .common import (
    ENGINE_ERRORS,
    NOTIFY_SECONDS,
    SIGNAL_BACKUP_STATE,
    STORING_JOBS,
    GatewayCheck,
    JobResult,
    RestoreCheck,
    Say,
    _confirmed,
    _masked,
    _say_plan,
)

_LOGGER = logging.getLogger(__name__)

if TYPE_CHECKING:
    from .answers import BackupManager


class ManagerCore:
    """Everything the page can do."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Prepare the store; nothing is written before the first backup."""
        self.hass = hass
        self.store = BackupStore(Path(hass.config.path(FOLDER)))
        self.open_parts = OpenParts(hass)
        self.open_copies = OpenCopies(hass)
        self.templates = async_setting_templates(hass)
        # What a type of device accepts, as one of them said it last, and when.
        self._catalogs: dict[str, tuple[float, dict[str, Any]]] = {}
        # The settings that were read last, to be copied or kept as a template.
        self._source: Source | None = None
        self.keys = KeyStore(hass)
        self.automatic = AutomaticBackup(cast("BackupManager", self))
        self.deviations = DeviationWarning(cast("BackupManager", self))
        self.copies = StorageCopies(cast("BackupManager", self))
        # A new password is being given to the backups: nothing else may write.
        self._rekeying = False
        # A backup comes back from the network storage.
        self._adopting = False
        # How many uploads are being stored.
        self._importing = 0
        self.job: dict[str, Any] | None = None
        self._task: asyncio.Task[None] | None = None
        self._deleting = False
        self._listeners: set[Callable[[], None]] = set()
        self._notify_handle: asyncio.TimerHandle | None = None
        self._checked: RestoreCheck | None = None
        self._forget_checked: asyncio.TimerHandle | None = None
        # Ends a backup or restore of Home Assistant between two steps.
        self._stopping = threading.Event()
        # The last gateway check: (job ID, entry ID, time, devices with plan).
        self._gateway_check: GatewayCheck | None = None
        self._forget_check: asyncio.TimerHandle | None = None
        # The check of links that were chosen on the page.
        self._link_check: str | None = None
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, self._async_stop)

    async def async_executor[**P, T](
        self, target: Callable[P, T], *args: P.args, **kwargs: P.kwargs
    ) -> T:
        """Run blocking code in a worker thread, in the caller's language."""
        work = partial(copy_context().run, target, *args, **kwargs)
        return await self.hass.async_add_executor_job(work)

    @callback
    def _notify(self) -> None:
        self._notify_handle = None
        for listener in list(self._listeners):
            listener()

    @callback
    def _notify_soon(self) -> None:
        if self._notify_handle is None:
            self._notify_handle = self.hass.loop.call_later(
                NOTIFY_SECONDS, self._notify
            )

    @callback
    def async_state_changed(self) -> None:
        """Let the sensors look again at the backups and at unexpected changes."""
        async_dispatcher_send(self.hass, SIGNAL_BACKUP_STATE)

    @property
    def running(self) -> bool:
        """Whether a job or deletion is in progress."""
        return self._deleting or (
            self.job is not None and self.job["state"] == "running"
        )

    @callback
    def _start(
        self,
        kind: str,
        work: Callable[[Say], Awaitable[JobResult]],
        backup_id: str | None = None,
    ) -> str:
        self.raise_if_busy()
        job: dict[str, Any] = {
            "id": uuid4().hex,
            "kind": kind,
            "backup_id": backup_id,
            "state": "running",
            "started_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "lines": [],
            "result": None,
            "error": None,
        }
        self.job = job
        # Which administrator it was stands only in the log: the page is shared.
        asked = current_connection.get()
        _LOGGER.info(
            "OPUS backup job %s %s started by %s",
            kind,
            job["id"][:8],
            f"user {asked.user.id}" if asked else "the integration itself",
        )
        # Owned by Home Assistant, not by the browser: closing the page or
        # losing the connection does not stop a restore halfway.
        self._task = self.hass.async_create_background_task(
            self._async_run(job, work), f"{DOMAIN} backup {kind}"
        )
        self._notify_soon()
        return str(job["id"])

    def raise_if_busy(self) -> None:
        """Refuse while a job runs, a password is changed or a blind is measured."""
        if self.running or self._rekeying or self._adopting:
            raise JobError(
                tr("Something is already running. Wait until it has finished.")
            )
        self._raise_if_measuring()

    def _raise_if_measuring(self) -> None:
        """Refuse while a blind is measured.

        Its stored times are raised for that. A backup would keep them, a copy of
        its settings would hand them on.
        """
        times = self.hass.data.get(blind_times.DATA_BLIND_TIMES)
        if times is not None and times.measuring:
            raise JobError(
                tr("A blind is being measured. Finish or cancel that first.")
            )

    def _raised_blinds(self, entry_id: str) -> dict[str, str]:
        """Return the blinds whose earlier times could not be put back."""
        times = self.hass.data.get(blind_times.DATA_BLIND_TIMES)
        return {} if times is None else times.not_put_back(entry_id)

    def _raised_times(self, entry_id: str, before: Mapping[str, str]) -> str | None:
        """Say which times in a backup are too long; None if there are none.

        ``before`` are the blinds whose times were too long when reading began.
        """
        if not (blinds := {**before, **self._raised_blinds(entry_id)}):
            return None
        return tr(
            "The travel time of these blinds may still be too long from measuring, "
            "and the backup keeps it that way: {names}. Put the earlier values back "
            "under Calibrate a blind, then make a new backup.",
            names=", ".join(sorted(blinds.values(), key=str.casefold)),
        )

    async def _async_run(
        self, job: dict[str, Any], work: Callable[[Say], Awaitable[JobResult]]
    ) -> None:
        # Named by a device, by the gateway or by an error: on the page it is
        # copied and shared.
        mask = self._gateway_mask()

        def say(text: str) -> None:
            lines: list[str] = job["lines"]
            new = mask(sendable(text)).split("\n")
            for line in new:
                if line.strip():
                    self._log_job(job, line)
            if len(lines) < common.MAX_LINES:
                lines.extend(new)
                if len(lines) >= common.MAX_LINES:
                    del lines[common.MAX_LINES :]
                    lines.append(
                        WARN
                        + tr("The log is too long. What came after this is missing.")
                    )
            self._notify_soon()

        started = common.monotonic()
        self._log_job(job, "started")
        try:
            job["result"] = sendable(await work(say))
            job["state"] = "done"
        except ENGINE_ERRORS as err:
            job["error"] = mask(sendable(str(err)))
            job["state"] = "failed"
        except Exception:
            _LOGGER.exception("Backup job %s failed", job["kind"])
            job["error"] = tr(
                "Unexpected error, see the Home Assistant log for details."
            )
            job["state"] = "failed"
        finally:
            if job["state"] == "running":
                job["state"] = "failed"
                job["error"] = tr("The job was cancelled.")
            self._log_job(
                job,
                f"{job['state']} after {common.monotonic() - started:.1f} s, "
                f"error: {job['error'] or 'none'}",
            )
            self._notify_soon()
            if job["kind"] in STORING_JOBS:
                # Also after a failure: the state before writing can be stored.
                self.copies.async_soon()
                self.async_state_changed()

    def _log_job(self, job: dict[str, Any], text: str) -> None:
        """Write a line of a job to the debug log, as the page shows it."""
        if _LOGGER.isEnabledFor(logging.DEBUG):
            _LOGGER.debug(
                "OPUS backup job %s %s: %s",
                job["kind"],
                job["id"][:8],
                safe_text(self.hass, text),
            )

    @callback
    def _async_hold(self, *check: Any) -> None:
        """Keep a check of the gateway only as long as it can be written.

        It holds the key that encrypts the state before writing, which was derived
        from the password. Without a check, the last one is forgotten.
        """
        if self._forget_check is not None:
            self._forget_check.cancel()
            self._forget_check = None
        self._gateway_check = cast(GatewayCheck, check) if check else None
        if check:
            self._forget_check = self.hass.loop.call_later(
                common.CHECK_SECONDS, self._async_hold
            )

    @callback
    def _async_hold_restore(self, check: RestoreCheck | None = None) -> None:
        """Keep a check of a restore as long: it holds the opened backup."""
        if self._forget_checked is not None:
            self._forget_checked.cancel()
            self._forget_checked = None
        self._checked = check
        if check is not None:
            self._forget_checked = self.hass.loop.call_later(
                common.CHECK_SECONDS, self._async_hold_restore
            )

    @callback
    def _async_stop(self, _: Event) -> None:
        self._stopping.set()
        self._async_hold()
        self._async_hold_restore()
        self.copies.async_shutdown()

    async def _async_key(self) -> SealingKey | None:
        """Return the stored key, or nothing if no password was set yet."""
        try:
            return await self.keys.async_get()
        except keys.KeyUnreadableError as err:
            raise JobError(
                tr(
                    "The key for gateway backups cannot be read. Set a new "
                    "password. Backups made before keep the old one."
                )
            ) from err

    async def async_backup_key(self) -> SealingKey:
        """Return what new gateway backups are encrypted for and signed with."""
        if (key := await self._async_key()) is None:
            raise JobError(tr("Set a password for your gateway backups first."))
        return key

    def _trial(self, entry_id: str) -> tuple[str, str] | None:
        """Return the device a repeater trial changes and the mode it had before."""
        trial = self.hass.data.get(repeater_trial.DATA_REPEATER_TRIAL)
        return None if trial is None else trial.original_of(entry_id)

    def _coordinator(self, entry_id: str) -> OpusGreenNetCoordinator:
        entry = self.hass.config_entries.async_get_entry(entry_id)
        if (
            entry is None
            or entry.domain != DOMAIN
            or entry.state is not ConfigEntryState.LOADED
        ):
            raise JobError(tr("The gateway is not connected."))
        coordinator: OpusGreenNetCoordinator = entry.runtime_data.coordinator
        return coordinator

    def _mask(
        self, coordinator: OpusGreenNetCoordinator, *others: str | None
    ) -> Callable[[str], str]:
        """Return what hides the gateways' IDs, which are their passwords.

        A device can still be linked to the gateway of the backup or to another
        one that is set up here.
        """
        mask = self._gateway_mask(*others)
        return lambda text: mask(coordinator.mask_gateway_identifiers(text))

    async def _async_copy_devices(
        self, coordinator: OpusGreenNetCoordinator, entry_id: str
    ) -> tuple[dict[str, dict[str, Any]], dict[str, CopyDevice]]:
        """Return the devices of a gateway and its actuators (no radio)."""
        present = await self._async_gateway_call(
            coordinator, async_present_devices(coordinator)
        )
        return present, copy_devices(present, async_places(self.hass, entry_id))

    @callback
    def _start_copy_check(self, entry_id: str, copies: dict[str, OpenCopy]) -> str:
        coordinator = self._coordinator(entry_id)

        async def work(say: Say) -> JobResult:
            self._async_hold()
            # The state before writing is encrypted for this key.
            await self.async_backup_key()
            mask = self._mask(coordinator, None)
            present, found = await self._async_copy_devices(coordinator, entry_id)
            planned = []
            missing = []
            labelled: dict[str, OpenCopy] = {}
            for number, (key, copy) in enumerate(copies.items(), start=1):
                target = found.get(key)
                label = mask(target.label if target else copy["label"] or key)
                say(f"[{number}/{len(copies)}] {label}")
                if (now := present.get(key)) is None:
                    missing.append(label)
                    text = tr("Missing on the gateway: learn it in first")
                    say(f"  {BAD}{text}")
                    continue
                if target is None or target.type != copy["type"] or not target.writable:
                    error = tr(
                        "This is not a device of the same type that can be written to. "
                        "Nothing is written."
                    )
                    say(f"  {BAD}{error}")
                    refused = gateway_restore.DevicePlan(key, label, errors=[error])
                    planned.append(
                        (
                            wanted_device(
                                saved_devices({"devices": [now]})[key], None, {}
                            ),
                            refused,
                        )
                    )
                    continue
                labelled[key] = sendable(cast(OpenCopy, {**copy, "label": label}))
                device = wanted_device(target.device, copy["eep"], copy["parameters"])
                plan = await gateway_restore.async_plan(
                    coordinator, device, now, label=label
                )
                plan.title, plan.place = target.title, target.place
                planned.append((device, plan))
                await self.open_copies.async_done(
                    entry_id, key, _confirmed(copy["parameters"], plan, written=False)
                )
                _say_plan(lambda line: say(mask(line)), plan)
            assert self.job is not None
            self._async_hold(
                self.job["id"],
                entry_id,
                common.monotonic(),
                planned,
                missing,
                LANGUAGE.get(),
                "",
                None,
                mask,
                None,
                None,
                labelled,
            )
            return {
                "entry_id": entry_id,
                "devices": [_masked(plan.as_dict(), mask) for _, plan in planned],
                "missing": missing,
            }

        return self._start("copy_check", work)

    async def _async_gateway_call[T](
        self, coordinator: OpusGreenNetCoordinator, call: Awaitable[T]
    ) -> T:
        try:
            return await call
        except OpusApiError as err:
            text = await async_error_text(self.hass, coordinator, err)
            raise JobError(text) from err

    @callback
    def _gateway_mask(self, *others: str | None) -> Callable[[str], str]:
        """Return what hides the gateways' IDs, which are their passwords.

        That is all that are set up here, and ``others``: where a backup came from,
        and what could be a gateway.
        """
        entries = self.hass.config_entries.async_entries(DOMAIN)
        hidden = [*others, *(entry.data.get(CONF_EAG_ID) for entry in entries)]
        return gateway_mask(*hidden)
