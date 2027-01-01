"""Backup manager: the backup at night."""

from __future__ import annotations

import asyncio
from typing import Any

from homeassistant.core import callback

from ...api import OpusApiError
from ...write_access import setting_writes_allowed
from .. import gateway_engine, gateway_restore, replace_home, undo
from ..errors import ChangedMeanwhileError, JobError, async_error_text
from ..fingerprint import Fingerprint
from ..saved_device import (
    SavedDevice,
    async_places,
    async_present_devices,
    device_labels,
    links_of,
    restore_label,
    restore_title,
    saved_devices,
    unknown_receivers,
)
from ..store import AUTOMATIC, SAFETY, Seal, firmware_mark, parse_gateway_backup, sealer
from ..texts import BAD, GOOD, LANGUAGE, tr
from . import common
from .common import (
    JobResult,
    Replacement,
    Say,
    _confirmed,
    _GatewayReader,
    _is_waiting,
    _kept,
    _masked,
    _replacement_failed,
    _say_home,
    _say_plan,
    _shown,
)
from .templates import Templates


class NightlyBackup(Templates):
    """The backup at night and what follows it."""

    async def async_read_stored(
        self, entry_id: str
    ) -> tuple[dict[str, Any], gateway_engine.Places, str | None]:
        """Read what the gateway has stored, without any radio request.

        The last value is what the gateway takes for the present time. Settings can
        also be written without a job, by an action or a slider: what was read
        meanwhile may be half before and half after.
        """
        coordinator = self._coordinator(entry_id)
        changes = coordinator.stored_changes
        reader: Any = _GatewayReader(self.hass, coordinator)
        places = async_places(self.hass, entry_id)
        backup = await gateway_engine.read_gateway(
            reader, radio=False, progress=lambda _: None, places=places
        )
        if changes % 2 or coordinator.stored_changes != changes:
            raise ChangedMeanwhileError(
                tr(
                    "Something else ran while the gateway was read, "
                    "so nothing was saved."
                )
            )
        backup["eurid"] = coordinator.eag_id
        self._as_before_trial(entry_id, backup)
        return backup, places, reader.gateway_time

    def _as_before_trial(self, entry_id: str, backup: dict[str, Any]) -> None:
        """Give the device of a repeater trial the mode it will get back.

        Otherwise every day of the trial would look like a change: with a backup of
        its own, and a warning.
        """
        if (changed := self._trial(entry_id)) is None:
            return
        device_id, original = changed
        for device in gateway_engine.as_objects(backup.get("devices")):
            if (
                str(device.get("deviceId")).upper() == device_id.upper()
                and "repeaterState" in device
            ):
                device["repeaterState"] = original

    def masked[T](self, value: T) -> T:
        """Hide the IDs of all gateways that are set up in what is shown or logged."""
        return _masked(value, self._gateway_mask())

    async def async_store_automatic(
        self,
        entry_id: str,
        backup: dict[str, Any],
        places: gateway_engine.Places,
        now: Fingerprint,
        reason: list[str],
    ) -> str:
        """Store what was read at night as a job, then remove old ones."""

        async def work(say: Say) -> JobResult:
            for line in reason:
                say(line)
            key = await self.async_backup_key()
            result = await self._async_store_gateway(
                say, entry_id, backup, places, key, AUTOMATIC
            )
            await self.automatic.async_made(
                entry_id,
                result["backup_id"],
                now,
                automatic=True,
                incomplete=result["outcome"] == "incomplete",
            )
            for old in await self.automatic.async_tidy_up(entry_id):
                say(tr("Old automatic backup removed: {name}", name=old))
                # A check of it must not be written any more.
                self._gateway_check = None
            return result

        before = self.job
        self._start("gateway_create", work)
        job, task = self.job, self._task
        assert job is not None and task is not None
        await asyncio.wait({task})
        if before is not None and self.job is job:
            # Nobody asked for this one: what the last one left to do stays.
            self.job = before
            self._notify_soon()
        if job["state"] != "done":
            raise JobError(job["error"])
        return str(job["result"]["backup_id"])

    @callback
    def async_gateway_check(
        self, entry_id: str, backup_id: str, password: str, devices: list[str]
    ) -> str:
        """Compare the chosen devices with a gateway backup; writes nothing."""
        coordinator = self._coordinator(entry_id)
        # Taking back a replacement can concern Home Assistant only.
        if not devices and SAFETY not in backup_id:
            raise JobError(tr("Select at least one device."))

        def load(
            own: bool,
        ) -> tuple[dict[str, Any], dict[str, SavedDevice], Seal | None]:
            backup = parse_gateway_backup(self.store.read(backup_id), password)
            read = (
                undo.undo_devices if undo.is_undo(backup, backup_id) else saved_devices
            )
            return backup, read(backup), sealer(password) if own else None

        async def work(say: Say) -> JobResult:
            self._async_hold()
            own = await self._async_key() is None
            backup, saved, seal = await self.async_executor(load, own)
            source = common.source_eurid(backup)
            present = await self._async_gateway_call(
                coordinator, async_present_devices(coordinator)
            )
            # Kept for the restore: writing a name can change one of them.
            places = async_places(self.hass, self._entry_of(source) or entry_id)
            named = coordinator.switch_names or {}
            known = {*present, *places, *named}
            labels = (
                undo.marked_labels(
                    undo.known_labels(backup, device_labels(saved, places), present),
                    known,
                )
                | named
            )
            tables = [links_of(device) for device in present.values()]
            tables += [device.links for device in saved.values()]
            mask = self._mask(coordinator, source, *unknown_receivers(tables, labels))
            planned = []
            missing = []
            selected = dict.fromkeys(key.upper() for key in devices)
            for number, key in enumerate(selected, start=1):
                if (device := saved.get(key)) is None:
                    raise JobError(tr("A selected device is not in the backup."))
                label = mask(restore_label(device, places))
                say(f"[{number}/{len(selected)}] {label}")
                if (now := present.get(device.device_id)) is None:
                    missing.append(label)
                    text = tr("Missing on the gateway: learn it in first")
                    say(f"  {BAD}{text}")
                    await self.open_parts.async_set(
                        backup_id, entry_id, device.device_id, ()
                    )
                    continue
                plan = await gateway_restore.async_plan(
                    coordinator, device, now, label=label, labels=labels, known=known
                )
                plan.title, plan.place = restore_title(device, places)
                await self.open_parts.async_checked(backup_id, entry_id, plan)
                planned.append((device, plan))
                _say_plan(lambda line: say(mask(line)), plan)
            replacement = None
            # Only an undo moves entities, and an uploaded file is not trusted as one.
            pair = undo.home(backup) if undo.is_undo(backup, backup_id) else None
            if pair and self._entry_of(source) == entry_id:
                old, new = pair
                home = self._home_plan(entry_id, new, old, back=True)
                replacement = Replacement(home, {}, undo=True)
                _say_home(lambda line: say(mask(line)), home)
            # Some of the devices only: the others are still to be brought back.
            whole = saved.keys() <= {key.upper() for key in devices}
            undone = undo.is_undo(backup, backup_id) and whole
            assert self.job is not None
            self._async_hold(
                self.job["id"],
                entry_id,
                common.monotonic(),
                planned,
                missing,
                LANGUAGE.get(),
                backup_id,
                undo.restored(backup) if undone else None,
                mask,
                seal,
                replacement,
                None,
            )
            return {
                **_shown(replacement, mask),
                "entry_id": entry_id,
                "devices": [_masked(plan.as_dict(), mask) for _, plan in planned],
                "missing": missing,
                # Also for a file whose name does not tell it.
                "firmware": gateway_engine.firmware(backup),
                "undo": undo.is_undo(backup, backup_id),
            }

        return self._start("gateway_check", work, backup_id)

    async def async_open_forget(self, backup_id: str, devices: list[str]) -> None:
        """Stop reminding of what is open for these devices; nothing is written."""
        if self.running:
            raise JobError(
                tr("Something is already running. Wait until it has finished.")
            )
        await self.open_parts.async_forget(backup_id, devices)

    @callback
    def async_gateway_restore(self, check_id: str) -> str:
        """Write what the check with this ID showed, and read it back.

        Each device is compared once more right before writing. If anything
        moved since the check, that device is left alone. The state from the check
        is saved first, which makes this undoable: see ``undo.py``.
        """
        check = self._gateway_check
        if (
            check is None
            or check[0] != check_id
            or common.monotonic() - check[2] > common.CHECK_SECONDS
        ):
            raise JobError(tr("Please check first, then write back."))
        _, entry_id, _, planned, missing, language, backup_id, undone = check[:8]
        mask, seal, replacement, copies = check[8:]
        home = replacement.home if replacement else None
        coordinator = self._coordinator(entry_id)
        entry = self.hass.config_entries.async_get_entry(entry_id)
        if entry is None or not setting_writes_allowed(entry):
            raise JobError(
                tr(
                    "Write access to devices is off. Turn it on under "
                    "Settings > Devices & services > Opus GreenNet Bridge > "
                    "Configure > Write access to device settings."
                )
            )

        async def work(say: Say) -> JobResult:
            # The result repeats texts of the check, so stay in its language.
            LANGUAGE.set(language)
            self._async_hold()
            changed = [plan for _, plan in planned if plan.changes]
            undo_id = None
            before: dict[str, Any] = {}
            # Used twice: before the first write, and for what was really sent.
            moving = home is not None and home.ready
            seal_state = await self._async_seal(seal) if changed or moving else bytes
            if changed or moving:
                before = undo.document(coordinator, changed, backup_id)
                if copies is None and (replacement is None or replacement.undo):
                    before[undo.KEY][undo.RESTORED] = backup_id
                if home is not None and moving:
                    before[undo.KEY][undo.HOME] = {"old": home.old, "new": home.new}
                mark = firmware_mark(gateway_engine.firmware(before))
                undo_id = await self._async_keep(
                    say,
                    "gateway",
                    before,
                    mark=mark,
                    seal=seal_state,
                    undoable=not any(plan.first_link for plan in changed),
                )
            results = []
            moved, stopped = False, False
            shown_home = home.as_dict() if home is not None else None
            try:
                if copies is not None:
                    # Before the first write: also what a restart cuts off stays open.
                    waiting = [
                        p.device_id.upper() for _, p in planned if _is_waiting(p)
                    ]
                    await self.open_copies.async_add(
                        entry_id, {k: copies[k] for k in copies if k in waiting}
                    )
                elif replacement is None or replacement.undo:
                    # For the same reason.
                    await self.open_parts.async_add(
                        backup_id,
                        entry_id,
                        {
                            plan.device_id.upper(): {
                                *map(gateway_restore.part_of, plan.changes),
                                *plan.open,
                            }
                            for plan in changed
                        },
                    )
                for index, (device, plan) in enumerate(planned):
                    if not plan.changes:
                        if index == 0 and replacement and not replacement.undo:
                            # Silent itself, it must not get what others have.
                            stopped = bool(plan.open or plan.errors)
                        # Nothing to write, but open steps stay on the screen.
                        if plan.manual or plan.errors or plan.open:
                            results.append(_masked(plan.as_dict(), mask))
                        continue
                    if stopped:
                        left_alone = [_replacement_failed()]
                        result = {**plan.as_dict(), "changes": [], "errors": left_alone}
                        results.append(_masked(result, mask))
                        say(plan.label)
                        say(f"  {BAD}{left_alone[0]}")
                        continue
                    say(plan.label)
                    # Settings that are changed in Home Assistant wait until this
                    # device is written and read back.
                    async with coordinator.setting_lock(plan.device_id):
                        result, left, unsure = await self._async_restore_device(
                            coordinator, device, plan, lambda line: say(mask(line))
                        )
                    if copies is not None:
                        if not left and not unsure:
                            await self.open_copies.async_done(
                                entry_id,
                                device.device_id,
                                _confirmed(device.parameters, plan, written=True),
                            )
                    elif replacement is None or replacement.undo:
                        await self.open_parts.async_written(
                            backup_id, entry_id, device.device_id, left, unsure
                        )
                    elif index == 0:
                        # The name alone is only stored at the gateway, and what was
                        # sent but refused is not there either.
                        arrived = {
                            gateway_restore.part_of(key)
                            for key, line in plan.changes.items()
                            if line in result["changes"]
                        }
                        sent = plan.sent - {"name"}
                        # Or it is there from an earlier attempt.
                        in_use = (home is not None and home.done) or (
                            gateway_restore.has_saved_link(device, plan)
                        )
                        stopped = bool(result["errors"] or result["open"]) and not (
                            sent and (in_use or sent & (arrived | left))
                        )
                    results.append(_masked(result, mask))
                if home is not None and moving:
                    # Stopped right then, the entities are moved all the same.
                    moved = not stopped
                    say(tr("The entities in Home Assistant are taken over."))
                    moved, error = await self._async_take_over(entry_id, home, stopped)
                    say(mask(f"  {BAD}{error}" if error else f"  {GOOD}{_kept(home)}"))
                    shown_home = home.as_dict() | {"error": error, "moved": moved}
            finally:
                # Also if this is stopped halfway: the backup must not hold what
                # was never sent.
                if undo_id:
                    undo_id = await asyncio.shield(
                        self._async_settle(
                            undo_id, before, changed, seal_state, say, moved=moved
                        )
                    )
            if undone and not missing:
                left_over = any(d["errors"] or d["open"] for d in results)
                if not left_over:
                    await self.open_parts.async_taken_back(
                        undone,
                        entry_id,
                        [plan.device_id.upper() for _, plan in planned],
                    )
            return {
                **_shown(replacement, mask),
                "home": _masked(shown_home, mask),
                "devices": results,
                "missing": missing,
                "undo_id": undo_id,
            }

        if check_id == self._link_check:
            return self._start("link_restore", work)
        if copies is not None:
            return self._start("copy_restore", work)
        return self._start("gateway_restore", work, backup_id)

    def _home_plan(
        self,
        entry_id: str,
        old: str,
        new: str,
        *,
        back: bool = False,
        successor: bool = False,
    ) -> replace_home.HomePlan | None:
        """Return which entities ``new`` would take over from ``old``."""
        entry = self.hass.config_entries.async_get_entry(entry_id)
        if entry is None:
            return None
        return replace_home.async_plan(
            self.hass, entry, old, new, undo=back, successor=successor
        )

    async def _async_take_over(
        self, entry_id: str, home: replace_home.HomePlan, stopped: bool
    ) -> tuple[bool, str | None]:
        """Let the replacement take over the entities; say what went wrong."""
        if stopped:
            return False, _replacement_failed()
        try:
            coordinator = self._coordinator(entry_id)
        except JobError as err:
            return False, str(err)
        if not home.undo:
            try:
                present = await gateway_restore.async_present_device(
                    coordinator, home.new
                )
            except OpusApiError as err:
                return False, await async_error_text(self.hass, coordinator, err)
            if present is None:
                return False, tr("The gateway did not return the requested device.")
        entry = self.hass.config_entries.async_get_entry(entry_id)
        if (
            entry is None
            or self._home_plan(
                entry_id,
                home.old,
                home.new,
                back=home.undo,
                successor=home.successor,
            )
            != home
        ):
            return False, tr("Changed since the check.")
        # Stopped in between, the gateway would stay unloaded.
        return await asyncio.shield(
            replace_home.async_take_over(self.hass, entry, home)
        )
