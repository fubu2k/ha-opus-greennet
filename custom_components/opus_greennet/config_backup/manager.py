"""Runs one backup job at a time and keeps its output for the page."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from argparse import Namespace
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from homeassistant.auth.models import User
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant, callback

from ..api import OpusApiError
from ..const import DOMAIN
from ..coordinator import OpusGreenNetCoordinator
from . import gateway_engine, ha_engine
from .client import InternalClient
from .store import (
    FOLDER,
    MIN_PASSWORD_LENGTH,
    BackupFileError,
    BackupStore,
    decrypt,
    encrypt,
    parse_ha_backup,
)

_LOGGER = logging.getLogger(__name__)

MAX_LINES = 10_000
NOTIFY_SECONDS = 0.2
RADIO_PATHS = {
    "configuration": OpusGreenNetCoordinator.async_get_device_configuration,
    "linkTables": OpusGreenNetCoordinator.async_get_device_link_tables,
    "repeaterState": OpusGreenNetCoordinator.async_get_repeater_state,
}

type JobResult = dict[str, Any]
type Say = Callable[[str], None]


class JobError(Exception):
    """A job cannot start or finish; the text is meant for the user."""


class _GatewayReader:
    """Reads the gateway through the integration's own connection.

    Radio reads use the coordinator's queue, so switching a light still comes
    first while a backup runs.
    """

    def __init__(self, coordinator: OpusGreenNetCoordinator) -> None:
        self._coordinator = coordinator

    async def get(self, path: str, *, timeout: float = 15.0, query: str = "") -> Any:
        """Read one document; never writes and never repeats."""
        parts = path.strip("/").split("/")
        try:
            if len(parts) == 3 and (read := RADIO_PATHS.get(parts[2])) is not None:
                return await read(self._coordinator, parts[1])
            return await self._coordinator.client.async_get(
                path + (f"?{query}" if query else ""), timeout=timeout
            )
        except Exception as err:
            if not isinstance(err, OpusApiError):
                _LOGGER.debug("Gateway backup read failed", exc_info=True)
            raise gateway_engine.GatewayError(f"{path}: {err}") from err


class BackupManager:
    """Everything the page can do."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Prepare the store; nothing is written before the first backup."""
        self.hass = hass
        self.store = BackupStore(Path(hass.config.path(FOLDER)))
        self.job: dict[str, Any] | None = None
        self._task: asyncio.Task[None] | None = None
        self._listeners: set[Callable[[], None]] = set()
        self._notify_handle: asyncio.TimerHandle | None = None
        # What the last check covered: (backup ID, content hash, overwrite).
        self._checked: tuple[str, str, bool] | None = None

    # -- state for the page --------------------------------------------------

    @callback
    def async_listen(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Call ``listener`` when the job changes, at most every 0.2 s."""
        self._listeners.add(listener)
        return lambda: self._listeners.discard(listener)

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

    @property
    def running(self) -> bool:
        """Whether a job is running."""
        return self.job is not None and self.job["state"] == "running"

    @callback
    def gateways(self) -> list[dict[str, Any]]:
        """Return the gateways that are set up right now."""
        return [
            {
                "entry_id": entry.entry_id,
                "title": entry.title,
                "host": entry.data.get(CONF_HOST),
                "loaded": entry.state is ConfigEntryState.LOADED,
            }
            for entry in self.hass.config_entries.async_entries(DOMAIN)
        ]

    async def async_info(self) -> dict[str, Any]:
        """Return everything the page shows besides the job."""
        return {
            "gateways": self.gateways(),
            "backups": await self.hass.async_add_executor_job(self.store.describe_all),
            "folder": str(self.store.folder),
            "min_password_length": MIN_PASSWORD_LENGTH,
        }

    # -- jobs ----------------------------------------------------------------

    @callback
    def _start(
        self,
        kind: str,
        work: Callable[[Say], Awaitable[JobResult]],
        backup_id: str | None = None,
    ) -> str:
        if self.running:
            raise JobError("Es läuft schon ein Vorgang. Warte, bis er fertig ist.")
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
        # Owned by Home Assistant, not by the browser: closing the page or
        # losing the connection does not stop a restore halfway.
        self._task = self.hass.async_create_background_task(
            self._async_run(job, work), f"{DOMAIN} backup {kind}"
        )
        self._notify_soon()
        return str(job["id"])

    async def _async_run(
        self, job: dict[str, Any], work: Callable[[Say], Awaitable[JobResult]]
    ) -> None:
        def say(text: str) -> None:
            lines: list[str] = job["lines"]
            if len(lines) < MAX_LINES:
                lines.extend(text.split("\n"))
            self._notify_soon()

        try:
            job["result"] = await work(say)
            job["state"] = "done"
        except (
            JobError,
            BackupFileError,
            ha_engine.HAError,
            gateway_engine.GatewayError,
        ) as err:
            job["error"] = str(err)
            job["state"] = "failed"
        except Exception:
            _LOGGER.exception("Backup job %s failed", job["kind"])
            job["error"] = "Unerwarteter Fehler, Details stehen im Protokoll."
            job["state"] = "failed"
        finally:
            if job["state"] == "running":
                job["state"] = "failed"
                job["error"] = "Der Vorgang wurde abgebrochen."
            self._notify_soon()

    async def _async_engine[T](self, say: Say, work: Callable[[], Awaitable[T]]) -> T:
        """Run engine code in a worker thread with its own event loop.

        The engine compares every entity with every automation; on Home
        Assistant's own loop that would hold up everything else.
        """
        loop = self.hass.loop

        async def run() -> T:
            ha_engine.OUTPUT.set(lambda text: _hand_over(loop, say, text))
            return await work()

        return await self.hass.async_add_executor_job(lambda: asyncio.run(run()))

    async def _async_load(self, backup_id: str) -> tuple[dict[str, Any], str]:
        def load() -> tuple[dict[str, Any], str]:
            data = self.store.read(backup_id)
            return parse_ha_backup(data), hashlib.sha256(data).hexdigest()

        return await self.hass.async_add_executor_job(load)

    def _engine_args(self, **values: Any) -> Namespace:
        return Namespace(
            integration=DOMAIN,
            gateway=[],
            config_dir=self.hass.config.config_dir,
            **values,
        )

    @callback
    def async_create(self, user: User, *, everything: bool) -> str:
        """Back up what Home Assistant keeps around the gateways."""
        client: Any = InternalClient(self.hass, user)

        async def work(say: Say) -> JobResult:
            backup = await self._async_engine(
                say,
                lambda: ha_engine.build_backup(
                    client, self._engine_args(everything=everything)
                ),
            )
            if backup is None:
                raise JobError(
                    "Es ist kein OPUS-Gateway eingerichtet, es gibt nichts zu sichern."
                )

            def save() -> str:
                data = json.dumps(backup, ensure_ascii=False, indent=1).encode()
                return self.store.write("ha", data)

            backup_id = await self.hass.async_add_executor_job(save)
            for line in backup["warnings"]:
                say(f"Hinweis: {line}")
            return {"backup_id": backup_id, "warnings": backup["warnings"]}

        return self._start("create", work)

    @callback
    def async_compare(self, user: User, backup_id: str) -> str:
        """Compare a backup with the current state; changes nothing."""
        client: Any = InternalClient(self.hass, user)

        async def work(say: Say) -> JobResult:
            saved, _ = await self._async_load(backup_id)
            result = await self._async_engine(
                say,
                lambda: ha_engine.compare_backup(client, saved, self._engine_args()),
            )
            if result is None:
                raise JobError("Es ist kein OPUS-Gateway eingerichtet.")
            return {"sections": result.sections}

        return self._start("compare", work, backup_id)

    @callback
    def async_restore(
        self, user: User, backup_id: str, *, apply: bool, overwrite: bool
    ) -> str:
        """Check (dry run) or run a restore.

        A restore only runs right after a check of the same file with the same
        options, so nobody applies changes they could not see before.
        """
        client: Any = InternalClient(self.hass, user)
        checked = self._checked
        if apply and (checked is None or checked[0::2] != (backup_id, overwrite)):
            raise JobError("Bitte zuerst prüfen, dann wiederherstellen.")
        if apply and not any(gateway["loaded"] for gateway in self.gateways()):
            raise JobError(
                "Das Gateway ist nicht verbunden. Füge es zuerst wieder hinzu."
            )

        async def work(say: Say) -> JobResult:
            self._checked = None
            saved, digest = await self._async_load(backup_id)
            if apply and (checked is None or checked[1] != digest):
                raise JobError(
                    "Die Sicherung wurde seit dem Prüfen geändert. Bitte neu prüfen."
                )
            restorer = ha_engine.Restorer(
                client,
                saved,
                self._engine_args(apply=apply, overwrite=overwrite, only=None),
            )
            report = restorer.report
            report.apply_hint = "Geändert wurde nichts."
            await self._async_engine(say, restorer.run)
            if not apply:
                self._checked = (backup_id, digest, overwrite)
            return {
                "counts": report.counts,
                "manual": report.manual,
                "errors": report.errors,
                "overwrite": overwrite,
            }

        return self._start("restore" if apply else "check", work, backup_id)

    @callback
    def async_gateway_create(self, entry_id: str, password: str, *, radio: bool) -> str:
        """Read the gateway and store the result encrypted with ``password``."""
        if len(password) < MIN_PASSWORD_LENGTH:
            raise JobError(
                f"Das Passwort braucht mindestens {MIN_PASSWORD_LENGTH} Zeichen."
            )
        entry = self.hass.config_entries.async_get_entry(entry_id)
        if (
            entry is None
            or entry.domain != DOMAIN
            or entry.state is not ConfigEntryState.LOADED
        ):
            raise JobError("Das Gateway ist nicht verbunden.")
        reader: Any = _GatewayReader(entry.runtime_data.coordinator)

        async def work(say: Say) -> JobResult:
            backup = await gateway_engine.read_gateway(
                reader, radio=radio, progress=say
            )

            def save() -> str:
                data = json.dumps(backup, ensure_ascii=False).encode()
                return self.store.write("gateway", encrypt(data, password))

            backup_id = await self.hass.async_add_executor_job(save)
            summary = gateway_engine.summary(backup)
            for line in summary:
                say(line)
            return {"backup_id": backup_id, "errors": len(backup["errors"])}

        return self._start("gateway_create", work)

    # -- direct answers --------------------------------------------------------

    async def async_gateway_show(self, backup_id: str, password: str) -> dict[str, Any]:
        """Open a gateway backup and return what helps to learn devices again.

        Device keys stay out: only a fixed set of fields leaves this method.
        """

        def show() -> dict[str, Any]:
            data = decrypt(self.store.read(backup_id), password)
            backup = gateway_engine.decode_file(data)
            devices = [
                {
                    "id": device.get("deviceId"),
                    "name": device.get("friendlyId"),
                    "location": device.get("location"),
                    "eeps": [e.get("eep") for e in device.get("eeps") or []],
                }
                for device in backup.get("devices") or []
            ]
            return {"summary": gateway_engine.summary(backup), "devices": devices}

        return await self.hass.async_add_executor_job(show)

    async def async_delete(self, backup_id: str) -> None:
        """Delete one backup file."""
        if self.running:
            raise JobError("Während eines Vorgangs lässt sich nichts löschen.")
        await self.hass.async_add_executor_job(self.store.delete, backup_id)

    async def async_import(self, data: bytes) -> str:
        """Store an uploaded backup file."""
        return await self.hass.async_add_executor_job(self.store.import_file, data)


def _hand_over(loop: asyncio.AbstractEventLoop, say: Say, text: str) -> None:
    """Pass one piece of output from the worker thread to Home Assistant."""
    loop.call_soon_threadsafe(say, text)
