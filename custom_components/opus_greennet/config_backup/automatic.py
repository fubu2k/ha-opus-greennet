"""Backs up a gateway at night, but only if something was changed on it.

The gateway reads all its actuators by radio shortly after 4 o'clock. Later in the
morning this looks at what it has stored since, without any radio request, and
compares it with the last backup. New, removed and changed devices and another
firmware lead to a backup; else nothing is written. ``fingerprint.py`` compares.

The backup needs no password, see ``keys.py``. Old automatic backups are removed
after a new one is stored. Those the user made or uploaded are never touched.
"""

from __future__ import annotations

import asyncio
import copy
import logging
from collections.abc import Awaitable, Mapping
from datetime import datetime, time, timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.core import CALLBACK_TYPE, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_call_later, async_track_time_change
from homeassistant.util import dt as dt_util

from ..const import DOMAIN, ISSUE_DATA_CONFIG_ENTRY_ID
from ..stores import Store
from .errors import ChangedMeanwhileError, JobError, sendable
from .fingerprint import (
    Changes,
    Fingerprint,
    device_count,
    fingerprint,
    forget_no_room,
    merge,
)
from .gateway_engine import (
    GatewayError,
    GatewayOfflineError,
    Places,
    as_object,
    as_objects,
    report,
)
from .store import AUTOMATIC, ID_RE, BackupFileError, is_ahead, made_at
from .texts import set_language, tr

if TYPE_CHECKING:
    from .manager import BackupManager

_LOGGER = logging.getLogger(__name__)

# Local time. The gateway restarts and reads its actuators from about 4:08 on, which
# took 3 to 4 minutes for 35 of them.
AT = "05:30"
# Not while it does that: it does not answer for a part of that time.
BUSY_HOUR = 4
# A gateway that does not answer, or a job of the user, may be over soon.
ATTEMPTS = 4
RETRY_SECONDS = 1800
# A night that was missed is made up for once the gateway had time to connect.
CATCH_UP_SECONDS = 600
# How many automatic backups stay: the last ones, and one for each month before.
KEEP_LAST = 10
KEEP_MONTHS = 6
MAX_KEEP_LAST = 50
MAX_KEEP_MONTHS = 24
ISSUE_FAILED = "automatic_backup_failed"
# Backups of a gateway that lost at least this many devices, and a quarter of all.
ISSUE_KEPT = "automatic_backups_kept"
MANY_DEVICES = 3
# What is read at night. All else is only asked for by a thorough backup.
NIGHTLY_PATHS = ("/system/info", "/devices", "/devices/states")


def _month(when: datetime) -> int:
    return when.year * 12 + when.month


def expendable(
    backups: Mapping[str, datetime], now: datetime, last: int, last_months: int
) -> list[str]:
    """Return which automatic backups of one gateway can go, by the time made.

    The ``last`` ones stay, and the latest one of each month back to ``last_months``
    months ago. Those from a time when the clock was wrong come after all others.
    """

    def age(key: str) -> tuple[bool, datetime]:
        return not is_ahead(backups[key], now), backups[key]

    # Of two from the same second, the one added last is the later one.
    latest_first = list(backups)[::-1]
    newest = sorted(latest_first, key=age, reverse=True)
    kept = set(newest[:last])
    months: set[int] = set()
    for backup_id in newest:
        month = _month(backups[backup_id])
        if month not in months and _month(now) - month <= last_months:
            kept.add(backup_id)
        months.add(month)
    return [backup_id for backup_id in newest if backup_id not in kept]


def _fullest(
    before: Mapping[str, Any] | None, backup_id: str, devices: int, complete: bool
) -> dict[str, Any]:
    """Return which backup holds the most devices, and whether a lot is missing now.

    ``short`` stays until all are back: a gateway that is set up anew gets them one
    by one, and the backups of that time must not push out the last full one.
    """
    if before is None or devices >= before["devices"]:
        if before is not None and not complete:
            return {**before, "short": False}
        return {"backup_id": backup_id, "devices": devices, "short": False}
    lost = before["devices"] - devices
    return {
        **before,
        "short": before["short"]
        or (lost >= MANY_DEVICES and lost * 4 >= before["devices"]),
    }


def retry_delay(seconds: int = RETRY_SECONDS) -> float:
    """Return the seconds until the next attempt, which is not in the busy hour."""
    now = dt_util.utcnow()
    then = dt_util.as_local(now + timedelta(seconds=seconds))
    if then.hour == BUSY_HOUR:
        then = then.replace(hour=BUSY_HOUR + 1, minute=0, second=0, microsecond=0)
    return (then - now).total_seconds()


def lacks_common_parts(backup: Mapping[str, Any]) -> bool:
    """Tell whether a backup by hand lacks something that is also read at night.

    What a single device did not answer is missing at night as well. Its settings,
    links and repeater mode count as a change once the gateway has them.
    """
    common = [
        error
        for error in as_objects(backup.get("errors"))
        if error.get("path") in NIGHTLY_PATHS
    ]
    return report({**backup, "errors": common, "radio_reads": {}})[0] == "incomplete"


def reason_lines(changes: Changes | None, damaged: bool = False) -> list[str]:
    """Say for the log why there is a backup."""
    if changes is None:
        return [tr("Automatic backup: there is none yet to compare with.")]
    if not any(changes.as_dict().values()):
        if damaged:
            return [tr("Automatic backup, because the last one is damaged.")]
        return [
            tr(
                "Automatic backup, because the last one was incomplete or the clock "
                "was wrong when it was made."
            )
        ]
    lines = [tr("Automatic backup, because something was changed:")]
    if changes.firmware:
        old, new = changes.firmware
        lines.append(
            tr("  Firmware of the gateway: {old}, now {new}", old=old, new=new)
        )
    if changes.new:
        lines.append(tr("  New: {names}", names=", ".join(changes.new)))
    if changes.removed:
        lines.append(tr("  Removed: {names}", names=", ".join(changes.removed)))
    if changes.changed:
        lines.append(tr("  Changed: {names}", names=", ".join(changes.changed)))
    return lines


# Notes about backups that this did not make: those that lack something common, and
# those from a file, which can be from another gateway.
LACKING = "lacking"
UPLOADS = "uploads"


class AutomaticBackup:
    """The nightly comparison, what it knows about the last backup, and tidying up."""

    def __init__(self, manager: BackupManager) -> None:
        """Prepare the file; nothing runs before ``async_start``."""
        self._manager = manager
        self._hass = manager.hass
        self._store: Store[dict[str, Any]] = Store(
            manager.hass, 1, f"{DOMAIN}.automatic_backup", private=True
        )
        self._data: dict[str, Any] | None = None
        self._unreadable = False
        self._lock = asyncio.Lock()
        self._stop_timer: CALLBACK_TYPE | None = None
        self._stop_retry: CALLBACK_TYPE | None = None

    # -- state -----------------------------------------------------------------

    async def _async_load(self) -> dict[str, Any]:
        if self._data is None:
            loaded = None
            try:
                stored: Any = await self._store.async_load()
                if stored is not None and not isinstance(stored, dict):
                    raise HomeAssistantError("the file does not hold settings")
                loaded = stored
            except HomeAssistantError as err:
                _LOGGER.warning(
                    "The settings of the automatic backup cannot be read, so it is "
                    "off: %s",
                    err,
                )
                self._unreadable = True
            # Two callers can have waited for the file.
            if self._data is None:
                self._data = {
                    "enabled": False,
                    "at": AT,
                    "keep_last": KEEP_LAST,
                    "keep_months": KEEP_MONTHS,
                    "gateways": {},
                    "last": None,
                    LACKING: [],
                    UPLOADS: [],
                    **(loaded or {}),
                }
                self._repair(self._data)
        return self._data

    @staticmethod
    def _repair(data: dict[str, Any]) -> None:
        """Replace settings that cannot be used: the page must still open."""
        try:
            time.fromisoformat(data["at"])
        except TypeError, ValueError:
            data["at"] = AT
        for key, default, highest in (
            ("keep_last", KEEP_LAST, MAX_KEEP_LAST),
            ("keep_months", KEEP_MONTHS, MAX_KEEP_MONTHS),
        ):
            value = data[key]
            if type(value) is not int or not 0 <= value <= highest:
                data[key] = default
        data["keep_last"] = max(data["keep_last"], 1)
        if not isinstance(data["gateways"], dict):
            data["gateways"] = {}
        for known in data["gateways"].values():
            forget_no_room(as_object(known).get("fingerprint"))
        for key in (LACKING, UPLOADS):
            noted = data[key] if isinstance(data[key], list) else []
            data[key] = [
                backup_id
                for backup_id in noted
                if isinstance(backup_id, str) and ID_RE.fullmatch(backup_id)
            ]

    async def async_info(self) -> dict[str, Any]:
        """Return what the page shows."""
        data = await self._async_load()
        shown = ("enabled", "at", "keep_last", "keep_months", "last")
        return {
            **{key: data[key] for key in shown},
            "next": self._next(data["at"]).isoformat() if data["enabled"] else None,
        }

    @staticmethod
    def _next(at: str) -> datetime:
        """Return when it looks next, by the clock on the wall."""
        now = dt_util.now()
        day = now.date()
        if time.fromisoformat(at) <= now.time():
            day += timedelta(days=1)
        return datetime.combine(day, time.fromisoformat(at), now.tzinfo)

    async def async_start(self) -> None:
        """Wait for the night, if this was switched on before."""
        data = await self._async_load()
        await self.async_tell_kept()
        if data["enabled"]:
            self._schedule(data["at"])
            if self._missed(data):
                self._catch_up()

    def _missed(self, data: Mapping[str, Any]) -> bool:
        """Return whether Home Assistant was off when it should have looked."""
        told = (data["last"] or {}).get("time")
        last = dt_util.parse_datetime(told) if isinstance(told, str) else None
        if last is None or last.tzinfo is None:
            return False
        return last < self._next(data["at"]) - timedelta(days=1)

    @callback
    def _catch_up(self) -> None:
        @callback
        def look(_: datetime) -> None:
            self._stop_retry = None
            self._run_soon(None, 1)

        self._stop_retry = async_call_later(
            self._hass, retry_delay(CATCH_UP_SECONDS), look
        )

    @callback
    def _schedule(self, at: str) -> None:
        # An attempt that is still to come stays: it belongs to the last night.
        if self._stop_timer is not None:
            self._stop_timer()
        look = time.fromisoformat(at)

        @callback
        def night(_: datetime) -> None:
            self._run_soon(None, 1)

        self._stop_timer = async_track_time_change(
            self._hass, night, hour=look.hour, minute=look.minute, second=0
        )

    @callback
    def async_stop(self) -> None:
        """Stop waiting."""
        for name in ("_stop_timer", "_stop_retry"):
            if (stop := getattr(self, name)) is not None:
                stop()
                setattr(self, name, None)

    async def async_set(
        self, enabled: bool, *, at: str, keep_last: int, keep_months: int
    ) -> None:
        """Switch it on or off; switching on makes a first backup if needed."""
        try:
            await self._async_set(
                enabled, at=at, keep_last=keep_last, keep_months=keep_months
            )
            self._unreadable = False
        finally:
            self._manager.async_state_changed()

    async def _async_set(
        self, enabled: bool, *, at: str, keep_last: int, keep_months: int
    ) -> None:
        data = await self._async_load()
        if time.fromisoformat(at).hour == BUSY_HOUR:
            raise JobError(
                tr(
                    "Between 4 and 5 o'clock the gateway restarts and reads its "
                    "actuators. Choose another time, best after 5 o'clock."
                )
            )
        kept = {"at": at, "keep_last": keep_last, "keep_months": keep_months}
        if not enabled:
            self.async_stop()
            data |= {"enabled": False, **kept}
            await self._store.async_save(data)
            ir.async_delete_issue(self._hass, DOMAIN, ISSUE_FAILED)
            return
        await self._manager.async_backup_key()
        first = not data["enabled"]
        if first:
            self._manager.raise_if_busy()
        data |= {"enabled": True, **kept}
        await self._store.async_save(data)
        self._schedule(at)
        if not first:
            return
        now = dt_util.now()
        if now.hour != BUSY_HOUR:
            await self._async_run(self._entries(), final=True)
            return

        @callback
        def after(_: datetime) -> None:
            self._stop_retry = None
            self._run_soon(None, 1)

        # Not while the gateway restarts: the first look follows right after.
        then = now.replace(hour=BUSY_HOUR + 1, minute=0, second=0, microsecond=0)
        if self._stop_retry is not None:
            self._stop_retry()
        self._stop_retry = async_call_later(
            self._hass, (then - now).total_seconds(), after
        )

    def _usable(self, known: Mapping[str, Any]) -> bool:
        """Return whether the last backup is still there."""
        backup_id = known.get("backup_id")
        return isinstance(backup_id, str) and self._manager.store.exists(backup_id)

    async def async_made(
        self,
        entry_id: str,
        backup_id: str,
        now: Fingerprint,
        *,
        automatic: bool,
        incomplete: bool,
    ) -> None:
        """Remember what a backup held."""
        data = await self._async_load()
        known = data["gateways"].get(entry_id) or {"made": []}
        # What only a lost backup held is in none any more.
        usable = await self._manager.async_executor(self._usable, known)
        last = known["fingerprint"] if usable else None
        fullest = await self._async_fullest(known)
        if fullest is None and last is not None:
            # Noted by a version that did not count the devices.
            fullest = _fullest(None, known["backup_id"], device_count(last), True)
        merge(last, now)
        gaps = any(device["carried"] for device in now["devices"].values())
        data["gateways"][entry_id] = {
            "backup_id": backup_id,
            "fingerprint": now,
            "incomplete": [
                *known.get("incomplete", []),
                *([backup_id] if incomplete else []),
            ],
            # Complete, but an earlier one holds something this one lacks.
            "gaps": [*known.get("gaps", []), *([backup_id] if gaps else [])],
            "made": [*known["made"], *([backup_id] if automatic else [])],
            "fullest": _fullest(fullest, backup_id, device_count(now), not incomplete),
        }
        await self._store.async_save(data)
        await self.async_tell_kept()

    async def _async_fullest(self, known: Mapping[str, Any]) -> dict[str, Any] | None:
        """Return the backup with the most devices, if it is still there."""
        match known.get("fullest"):
            case {
                "backup_id": str() as backup_id,
                "devices": int() as devices,
                "short": bool() as short,
            } if ID_RE.fullmatch(backup_id):
                if await self._manager.async_executor(
                    self._manager.store.exists, backup_id
                ):
                    return {
                        "backup_id": backup_id,
                        "devices": devices,
                        "short": short,
                    }
        return None

    async def async_kept(self) -> dict[str, dict[str, Any]]:
        """Return the gateways that lost many devices, with their fullest backup.

        None of their automatic backups goes until the devices are back or the user
        deleted that one.
        """
        return {
            entry_id: fullest
            for entry_id, known in (await self._async_load())["gateways"].items()
            if (fullest := await self._async_fullest(known)) and fullest["short"]
        }

    async def async_tell_kept(self) -> None:
        """Tell about gateways whose old backups all stay, and take it back."""
        kept = await self.async_kept()
        gateways = (await self._async_load())["gateways"]
        titles = {g["entry_id"]: g["title"] for g in self._manager.gateways()}
        for entry_id, known in gateways.items():
            issue_id = f"{ISSUE_KEPT}_{entry_id}"
            if (full := kept.get(entry_id)) is None or entry_id not in titles:
                ir.async_delete_issue(self._hass, DOMAIN, issue_id)
                continue
            ir.async_create_issue(
                self._hass,
                DOMAIN,
                issue_id,
                data={ISSUE_DATA_CONFIG_ENTRY_ID: entry_id},
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=ISSUE_KEPT,
                translation_placeholders={
                    "gateway": self._manager.masked(titles[entry_id]),
                    "backup": full["backup_id"],
                    "before": str(full["devices"]),
                    "now": str(device_count(known["fingerprint"])),
                },
            )

    async def async_made_by_hand(
        self,
        entry_id: str,
        backup_id: str,
        backup: dict[str, Any],
        places: Places,
        gateway_time: str | None,
        *,
        incomplete: bool,
    ) -> None:
        """Count a backup of the user as the last one, if this is switched on."""
        if not (await self._async_load())["enabled"]:
            return
        try:
            now = await self._manager.async_executor(
                fingerprint, backup, places, gateway_time
            )
            await self.async_made(
                entry_id, backup_id, now, automatic=False, incomplete=incomplete
            )
        except Exception:
            # The backup itself is stored. At worst there is one more at night.
            _LOGGER.exception("The backup cannot be compared with later ones")

    async def async_forget(self) -> None:
        """Make new backups next time: those so far keep a forgotten password."""
        data = await self._async_load()
        if data["gateways"]:
            for known in data["gateways"].values():
                known["backup_id"] = None
            await self._store.async_save(data)

    async def async_outcome(self, entry_id: str) -> str | None:
        """Return whether the last look at a gateway ended ok or failed.

        None while it is not over: a look is running or is repeated soon.
        """
        data = await self._async_load()
        if self._unreadable:
            # It may have been on, and now nothing is backed up.
            return "failed"
        if not data["enabled"]:
            return "ok"
        if self._lock.locked() or self._stop_retry is not None:
            return None
        for result in (data["last"] or {}).get("results", []):
            if result["entry_id"] == entry_id and result["outcome"] == "failed":
                return "failed"
        return "ok"

    async def async_made_here(self) -> dict[str, tuple[str, bool]]:
        """Return the gateway of each automatic backup, and whether it lacks something.

        For the copies: they are tidied up apart, see ``copies``.
        """
        gateways = (await self._async_load())["gateways"]
        return {
            backup_id: (
                entry_id,
                backup_id in {*known.get("incomplete", []), *known.get("gaps", [])},
            )
            for entry_id, known in gateways.items()
            for backup_id in known["made"]
        }

    async def async_note(self, key: str, backup_id: str) -> None:
        """Note a backup under ``LACKING`` or ``UPLOADS``: its name does not tell."""
        data = await self._async_load()

        noted = list(data[key])

        def gone() -> set[str]:
            store = self._manager.store
            return {backup for backup in noted if not store.exists(backup)}

        # Another one can have been noted while this looked.
        missing = await self._manager.async_executor(gone)
        data[key] = [*(b for b in data[key] if b not in missing), backup_id]
        if not self._unreadable:
            await self._store.async_save(data)

    async def async_incomplete(self) -> set[str]:
        """Return the backups in which something common is known to be missing."""
        data = await self._async_load()
        return {
            *data[LACKING],
            *(
                backup_id
                for known in data["gateways"].values()
                for backup_id in known.get("incomplete", [])
            ),
        }

    async def async_uploads(self) -> set[str]:
        """Return the backups that came from a file."""
        return set((await self._async_load())[UPLOADS])

    async def async_keep(self) -> tuple[int, int]:
        """Return how many automatic backups stay, and for how many months."""
        data = await self._async_load()
        return data["keep_last"], data["keep_months"]

    # -- the night -------------------------------------------------------------

    def _entries(self) -> list[str]:
        return [gateway["entry_id"] for gateway in self._manager.gateways()]

    @callback
    def _run_soon(self, entries: list[str] | None, attempt: int) -> None:
        self._hass.async_create_background_task(
            self._async_night(entries, attempt), f"{DOMAIN} automatic backup"
        )

    async def _async_night(self, entries: list[str] | None, attempt: int) -> None:
        """Look at all gateways, then let the sensors follow."""
        try:
            await self._async_look(entries, attempt)
        finally:
            self._manager.async_state_changed()

    async def _async_look(self, entries: list[str] | None, attempt: int) -> None:
        """Look at all gateways, later again at those that did not work."""
        if self._stop_retry is not None:
            self._stop_retry()
            self._stop_retry = None
        # Nobody asked, so there is no language of a page.
        set_language(self._hass.config.language)
        _LOGGER.debug("Automatic backup: attempt %d of %d", attempt, ATTEMPTS)
        failed = await self._async_run(
            self._entries() if entries is None else entries, final=attempt >= ATTEMPTS
        )
        if self._stop_timer is None:
            # Switched off meanwhile.
            return
        last = (await self._async_load())["last"] or {}
        incomplete = any(r.get("incomplete") for r in last.get("results", []))
        if not failed and not incomplete:
            ir.async_delete_issue(self._hass, DOMAIN, ISSUE_FAILED)
        elif failed and attempt < ATTEMPTS:

            @callback
            def again(_: datetime) -> None:
                self._stop_retry = None
                self._run_soon(failed, attempt + 1)

            self._stop_retry = async_call_later(self._hass, retry_delay(), again)
        else:
            ir.async_create_issue(
                self._hass,
                DOMAIN,
                ISSUE_FAILED,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=ISSUE_FAILED,
            )

    async def _async_run(self, entries: list[str], *, final: bool) -> list[str]:
        """Compare and back up these gateways; return those that failed.

        With ``final`` there is no further attempt.
        """
        async with self._lock:
            failed = []
            results = []
            titles = {g["entry_id"]: g["title"] for g in self._manager.gateways()}
            for entry_id in entries:
                if entry_id not in titles:
                    # Removed since the last attempt.
                    continue
                result: dict[str, Any] = {"entry_id": entry_id}
                try:
                    result |= await self._async_gateway(entry_id, final=final)
                    if result["outcome"] == "saved" and result["incomplete"]:
                        failed.append(entry_id)
                except (
                    BackupFileError,
                    GatewayError,
                    GatewayOfflineError,
                    JobError,
                    OSError,
                ) as err:
                    failed.append(entry_id)
                    result |= {"outcome": "failed", "error": sendable(str(err))}
                    _LOGGER.warning(
                        "The automatic gateway backup failed: %s",
                        self._manager.masked(result["error"]),
                    )
                except Exception:
                    failed.append(entry_id)
                    text = tr(
                        "Unexpected error, see the Home Assistant log for details."
                    )
                    result |= {"outcome": "failed", "error": text}
                    _LOGGER.exception("The automatic gateway backup failed")
                _LOGGER.debug(
                    "Automatic backup of gateway entry %s: outcome=%s incomplete=%s",
                    entry_id,
                    result["outcome"],
                    result.get("incomplete", False),
                )
                # A gateway without a name is listed by its ID, also in another one.
                for key in ("error", *Changes().as_dict()):
                    if key in result:
                        result[key] = self._manager.masked(result[key])
                results.append({**result, "title": titles[entry_id]})
            data = await self._async_load()
            before = data["last"] or {"time": None, "results": []}
            done = {result["entry_id"] for result in results}
            others = [
                result
                for result in before["results"]
                if result["entry_id"] in titles and result["entry_id"] not in done
            ]
            if results or others != before["results"]:
                now = dt_util.utcnow().isoformat(timespec="seconds")
                data["last"] = {
                    "time": now if results else before["time"],
                    "results": others + results,
                }
                await self._store.async_save(data)
            await self._async_warn(self._manager.deviations.async_tell())
            return failed

    @staticmethod
    async def _async_warn(step: Awaitable[None]) -> None:
        """Run a step of the warning about changes; no backup fails because of it."""
        try:
            await step
        except Exception:
            _LOGGER.exception("The state of the gateway cannot be compared")

    async def async_states(self) -> dict[str, Fingerprint]:
        """Return what each gateway has stored now, else what its last backup held.

        Without any radio request, and nothing is remembered here. While the gateway
        restarts, its list may not be complete: then the next look has to do.
        """
        if dt_util.now().hour == BUSY_HOUR:
            return {}
        known = (await self._async_load())["gateways"]
        states = {}
        for entry_id in self._entries():
            before = known.get(entry_id, {}).get("fingerprint")
            try:
                backup, places, time = await self._manager.async_read_stored(entry_id)
                if backup["interrupted"] is None and backup["devices"]:
                    now = await self._manager.async_executor(
                        fingerprint, backup, places, time
                    )
                    # What it does not list at the moment is known from before.
                    merge(before, now)
                    states[entry_id] = now
                    continue
            except ChangedMeanwhileError as err:
                raise JobError(
                    tr("Something else was changed meanwhile. Please look again.")
                ) from err
            except (GatewayError, GatewayOfflineError, JobError) as err:
                _LOGGER.debug(
                    "The gateway was not read: %s", self._manager.masked(str(err))
                )
            if before is not None:
                states[entry_id] = before
        return states

    async def _async_gateway(self, entry_id: str, *, final: bool) -> dict[str, Any]:
        """Back up one gateway if it was changed; the page shows the answer."""
        manager = self._manager
        # Else this would only fail after the gateway was read, and what a job is
        # writing right now would be read half done.
        await manager.async_backup_key()
        manager.raise_if_busy()
        started = dt_util.utcnow()
        job = manager.job
        backup, places, gateway_time = await manager.async_read_stored(entry_id)
        # Reading is no job, so something else could run meanwhile and write to the
        # gateway: then the state may be mixed.
        manager.raise_if_busy()
        if manager.job is not job:
            raise JobError(
                tr(
                    "Something else ran while the gateway was read, "
                    "so nothing was saved."
                )
            )
        if backup["interrupted"] is not None:
            raise JobError(backup["interrupted"])
        data = await self._async_load()
        known = data["gateways"].get(entry_id) or {}
        before = known.get("fingerprint")
        if not backup["devices"] and before and before["devices"]:
            # Reset, or not ready yet. Either way there is nothing worth saving.
            raise JobError(tr("The gateway lists no devices."))

        def compare() -> tuple[Fingerprint, Fingerprint, Changes | None]:
            now = fingerprint(backup, places, gateway_time)
            read = copy.deepcopy(now)
            if before is None or not self._usable(known):
                return read, now, None
            return read, now, merge(before, now)

        read, now, changes = await manager.async_executor(compare)
        await self._async_warn(manager.deviations.async_look(entry_id, read, started))
        # Another one follows an incomplete backup until there is a complete one.
        due = known.get("backup_id") in known.get("incomplete", [])
        due = due or (
            isinstance(known.get("backup_id"), str)
            and is_ahead(
                made_at(known["backup_id"]), dt_util.now().replace(tzinfo=None)
            )
        )
        # What it held is still known, so it is compared with all the same.
        damaged = changes is not None and not await manager.async_executor(
            manager.store.is_intact, known["backup_id"]
        )
        unchanged = changes is not None and not changes
        if unchanged and before and before["firmware"] != now["firmware"]:
            # Only known since now. The next one is to be compared with it.
            before["firmware"] = now["firmware"]
            await self._store.async_save(data)
        if unchanged and not due and not damaged:
            return {"outcome": "unchanged"}
        outcome, text = report(backup, places)
        if incomplete := outcome == "incomplete":
            if unchanged and not damaged:
                # One look per night is enough: a gateway may never answer a part.
                return {"outcome": "unchanged", "incomplete": True}
            # Better than nothing, but only if it does not get any better.
            if not final:
                raise JobError(text)
            _LOGGER.warning(
                "The automatic gateway backup is incomplete: %s", manager.masked(text)
            )
        backup_id = await manager.async_store_automatic(
            entry_id,
            backup,
            places,
            now,
            manager.masked(reason_lines(changes, damaged)),
        )
        return {
            "outcome": "saved",
            "backup_id": backup_id,
            "incomplete": incomplete,
            **(changes or Changes()).as_dict(),
        }

    # -- tidying up ------------------------------------------------------------

    async def _async_gone(
        self, entry_id: str, keep_last: int, keep_months: int, *, before: bool = False
    ) -> list[str]:
        """Return which backups of this gateway are too many.

        Only what is noted here as made automatically, and is named like that. With
        ``before``, as if one more were made right now.

        Complete and incomplete ones are counted apart, and after an incomplete one no
        complete one goes: it never takes the place of those. One that lacks what an
        earlier one holds counts as incomplete here. None goes while the gateway lacks
        many of its devices, see ``async_kept``.
        """
        data = await self._async_load()
        known = data["gateways"].get(entry_id) or {"made": []}
        store = self._manager.store
        if entry_id in await self.async_kept():
            return []
        # Something of these is still to be written back.
        waiting = await self._manager.open_parts.async_all(known["made"])
        now = dt_util.now().replace(tzinfo=None)
        partial = {*known.get("incomplete", []), *known.get("gaps", [])}
        only_partial = not before and known["backup_id"] in partial

        def find() -> list[str]:
            complete: dict[str, datetime] = {}
            others: dict[str, datetime] = {}
            for backup_id in known["made"]:
                if AUTOMATIC in backup_id and store.exists(backup_id):
                    group = others if backup_id in partial else complete
                    group[backup_id] = made_at(backup_id)
            gone = []
            for group in (others,) if only_partial else (complete, others):
                if before:
                    group[""] = now
                gone += expendable(group, now, keep_last, keep_months)
            return [
                backup_id
                for backup_id in gone
                if backup_id
                and backup_id not in waiting
                and (before or backup_id != known["backup_id"])
            ]

        return await self._manager.async_executor(find)

    async def async_preview(self, *, keep_last: int, keep_months: int) -> list[str]:
        """Return what the next automatic backup would remove with these numbers."""
        return [
            backup_id
            for entry_id in self._entries()
            for backup_id in await self._async_gone(
                entry_id, keep_last, keep_months, before=True
            )
        ]

    async def async_tidy_up(self, entry_id: str) -> list[str]:
        """Remove old automatic backups of this gateway and return their IDs."""
        data = await self._async_load()
        gone = await self._async_gone(entry_id, data["keep_last"], data["keep_months"])
        known = data["gateways"][entry_id]
        store = self._manager.store

        def remove() -> tuple[dict[str, list[str]], list[str]]:
            removed = []
            for backup_id in gone:
                try:
                    store.delete(backup_id)
                except (BackupFileError, OSError) as err:
                    # Tried again with the next backup.
                    _LOGGER.warning("%s cannot be removed: %s", backup_id, err)
                else:
                    _LOGGER.info("Old automatic backup removed: %s", backup_id)
                    removed.append(backup_id)
            left = {
                key: [b for b in known[key] if store.exists(b)]
                for key in ("made", "incomplete", "gaps")
            }
            return left, removed

        left, removed = await self._manager.async_executor(remove)
        known |= left
        await self._store.async_save(data)
        return removed
