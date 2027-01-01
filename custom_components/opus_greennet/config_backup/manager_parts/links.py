"""Backup manager: links between senders and actuators."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError

from ...api import OpusApiError
from .. import gateway_restore, undo
from ..errors import JobError, async_error_text, sendable
from ..link_edit import (
    SWITCH_EEPS,
    Output,
    async_choice,
    async_receiver_edit,
    async_sender,
    keeps_receivers,
    link_edit,
    read_rules,
    rocker_settings,
)
from ..saved_device import (
    SavedDevice,
    async_places,
    device_labels,
    links_of,
    saved_devices,
    unknown_receivers,
)
from ..settings_copy import CopyDevice, wanted_device
from ..texts import BAD, LANGUAGE, tr
from . import common
from .common import JobResult, PlanOne, Say, _masked, _say_plan
from .settings_copy import SettingsCopy


class Links(SettingsCopy):
    """Links between senders and actuators."""

    def _entry(self, entry_id: str) -> ConfigEntry[Any]:
        """Return the entry of a gateway that is connected."""
        self._coordinator(entry_id)
        entry = self.hass.config_entries.async_get_entry(entry_id)
        assert entry is not None
        return entry

    @callback
    def async_link_choice(self, entry_id: str) -> dict[str, Any]:
        """Return what can be linked and what is linked now (no radio)."""
        coordinator = self._coordinator(entry_id)
        choice = async_choice(self.hass, self._entry(entry_id))
        return sendable(_masked(choice, self._mask(coordinator, None)))

    @callback
    def async_link_check(
        self,
        entry_id: str,
        *,
        sender: str | None,
        address: str | None,
        rocker: str | None,
        roles: list[str],
        add: list[Output],
        remove: list[Output],
        settings: dict[str, int | str] | None = None,
        tune: Iterable[str] = (),
        uncouple: Iterable[Output] = (),
        couple: Iterable[Output] = (),
    ) -> str:
        """Compare actuators with the links chosen for one button; writes nothing.

        The devices in ``tune`` are to get the ``settings``, linked before or not.
        The own rockers of a switch are to let go of the outputs in ``uncouple`` and
        to switch those in ``couple`` again.
        """
        coordinator = self._coordinator(entry_id)
        chosen = async_sender(self.hass, self._entry(entry_id), sender, address)
        tuned = [device_id.upper() for device_id in tune] if settings else []
        targets = list(
            dict.fromkeys(
                [
                    *(o.device_id.upper() for o in (*add, *remove, *uncouple, *couple)),
                    *tuned,
                ]
            )
        )
        if not targets:
            raise JobError(tr("Select at least one device."))
        if len({*add, *remove}) != len(add) + len(remove):
            raise JobError(tr("A device was selected twice."))
        if chosen.address in targets:
            raise JobError(tr("A device cannot be linked to its own buttons."))

        async def plan_one(
            key: str,
            target: CopyDevice | None,
            now: dict[str, Any],
            label: str,
            labels: dict[str, str],
        ) -> tuple[SavedDevice, gateway_restore.DevicePlan]:
            new, old, free, bound = (
                [o.channel for o in side if o.device_id.upper() == key]
                for side in (add, remove, uncouple, couple)
            )
            raw_id = str(now["deviceId"])
            try:
                if target is None or not target.writable:
                    raise JobError(tr("This device cannot be written to."))
                rules = None
                if new:
                    rules = read_rules(await coordinator.async_get_link_rules(raw_id))
                edit = None
                if new or old:
                    edit = link_edit(chosen, rocker, roles, new, old, rules)
                values = dict(settings or {}) if key in tuned else {}
                eep = (target.device.eep or "").upper()
                if (values or free or bound) and eep not in SWITCH_EEPS:
                    raise JobError(tr("Only switches and sockets have these settings."))
                values |= rocker_settings(
                    target.device.parameters, free, bound, eep == SWITCH_EEPS[1]
                )
            except (JobError, HomeAssistantError, OpusApiError) as err:
                text = str(err)
                if not isinstance(err, JobError):
                    text = tr(
                        "What this device accepts cannot be read: {err}",
                        err=await async_error_text(self.hass, coordinator, err),
                    )
                nothing = saved_devices({"devices": [now]})[key]
                refused = gateway_restore.DevicePlan(raw_id, label, errors=[text])
                return wanted_device(nothing, None, {}), refused
            device = replace(
                wanted_device(target.device, target.device.eep, values), edit=edit
            )
            plan = await gateway_restore.async_plan(
                coordinator, device, now, label=label, labels=labels
            )
            plan.title, plan.place = target.title, target.place
            return device, plan

        return self._start_link_check(entry_id, targets, plan_one)

    @callback
    def async_receiver_check(
        self, entry_id: str, receiver: str, devices: Iterable[str]
    ) -> str:
        """Compare actuators that are to stop reporting somewhere; writes nothing."""
        coordinator = self._coordinator(entry_id)
        edit = async_receiver_edit(self.hass, self._entry(entry_id), receiver)
        targets = list(dict.fromkeys(device_id.upper() for device_id in devices))
        if not targets:
            raise JobError(tr("Select at least one device."))

        async def plan_one(
            key: str,
            target: CopyDevice | None,
            now: dict[str, Any],
            label: str,
            labels: dict[str, str],
        ) -> tuple[SavedDevice, gateway_restore.DevicePlan]:
            raw_id = str(now["deviceId"])
            nothing = wanted_device(saved_devices({"devices": [now]})[key], None, {})
            try:
                if target is None or not target.writable:
                    raise JobError(tr("This device cannot be written to."))
                if keeps_receivers(await coordinator.async_get_link_rules(raw_id)):
                    raise JobError(
                        tr("The receivers of this device cannot be changed by radio.")
                    )
            except (JobError, HomeAssistantError, OpusApiError) as err:
                text = str(err)
                if not isinstance(err, JobError):
                    text = tr(
                        "What this device accepts cannot be read: {err}",
                        err=await async_error_text(self.hass, coordinator, err),
                    )
                return nothing, gateway_restore.DevicePlan(raw_id, label, errors=[text])
            device = replace(
                wanted_device(target.device, target.device.eep, {}), edit=edit
            )
            plan = await gateway_restore.async_plan(
                coordinator, device, now, label=label, labels=labels
            )
            plan.title, plan.place = target.title, target.place
            return device, plan

        return self._start_link_check(entry_id, targets, plan_one)

    def _start_link_check(
        self, entry_id: str, targets: list[str], plan_one: PlanOne
    ) -> str:
        """Check the links of these actuators one after the other."""
        coordinator = self._coordinator(entry_id)

        async def work(say: Say) -> JobResult:
            self._async_hold()
            # The state before writing is encrypted for this key.
            await self.async_backup_key()
            present, found = await self._async_copy_devices(coordinator, entry_id)
            places = async_places(self.hass, entry_id)
            labels = undo.known_labels(
                {},
                device_labels(saved_devices({"devices": [*present.values()]}), places),
            )
            labels |= coordinator.switch_names or {}
            tables = [links_of(device) for device in present.values()]
            mask = self._mask(coordinator, None, *unknown_receivers(tables, labels))
            planned = []
            missing = []
            for number, key in enumerate(targets, start=1):
                target = found.get(key)
                label = mask(target.label if target else key)
                say(f"[{number}/{len(targets)}] {label}")
                if (now := present.get(key)) is None:
                    missing.append(label)
                    text = tr("The gateway did not return the requested device.")
                    say(f"  {BAD}{text}")
                    continue
                device, plan = await plan_one(key, target, now, label, labels)
                planned.append((device, plan))
                _say_plan(lambda line: say(mask(line)), plan)
            assert self.job is not None
            self._link_check = self.job["id"]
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
                # Nothing is remembered: what did not work is simply chosen again.
                {},
            )
            return {
                "entry_id": entry_id,
                "devices": [_masked(plan.as_dict(), mask) for _, plan in planned],
                "missing": missing,
            }

        return self._start("link_check", work)
