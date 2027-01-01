"""Backup manager: templates of settings."""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping
from typing import Any

from homeassistant.exceptions import HomeAssistantError

from ...api import OpusApiError
from ...const import CONF_EAG_ID, DOMAIN
from ...coordinator import OpusGreenNetCoordinator
from .. import gateway_engine, gateway_restore
from ..errors import JobError, async_error_text
from ..gateway_restore import accepts, same_value
from ..saved_device import (
    SavedDevice,
    async_present_devices,
    parameter_name,
    setting_text,
)
from ..settings_templates import TemplateError, choices, editable_settings, new_template
from ..texts import BAD, GOOD, WARN, tr
from . import common
from .common import CATALOG_TRIES, Say, _open_lines
from .links import Links

_LOGGER = logging.getLogger(__name__)


class Templates(Links):
    """Templates of settings and the devices they are written to."""

    async def async_template_save(
        self, read_id: str, name: str, settings: list[str], replaces: str | None
    ) -> str:
        """Keep settings that were read as a template, or replace one with them."""
        source, parameters = self._read_source(read_id, settings)
        device = source.device
        try:
            if (
                replaces is not None
                and (await self.templates.async_get(replaces))["type"] != device.type
            ):
                raise JobError(
                    tr("This template is for another type of device. Nothing is saved.")
                )
            template = new_template(
                name,
                device.type,
                device.device.eep,
                parameters,
                source.units,
                replaces,
            )
            await self.templates.async_save(template)
        except TemplateError as err:
            raise JobError(str(err)) from err
        return template["id"]

    async def _async_choices(
        self, device_type: str, keys: Iterable[str]
    ) -> dict[str, Any] | None:
        """Ask a device of this type which values it accepts, by radio.

        None if there is no such device now, or if none answers. The answer is
        the same for every device of a type, so it is kept for a while: opening
        a template and saving it ask once, and saving does not depend on the
        device answering a second time.
        """
        known = self._catalogs.get(device_type)
        if known is not None and common.monotonic() - known[0] <= common.CHECK_SECONDS:
            return choices(known[1], keys)
        # A job reads or writes by radio itself; this can wait.
        self.raise_if_busy()
        tries = 0
        for gateway in self.gateways():
            if not gateway["loaded"]:
                continue
            coordinator = self._coordinator(gateway["entry_id"])
            try:
                present, found = await self._async_copy_devices(
                    coordinator, gateway["entry_id"]
                )
            except gateway_engine.GatewayError, JobError:
                continue
            for key, device in found.items():
                if device.type != device_type:
                    continue
                if tries == CATALOG_TRIES:
                    return None
                tries += 1
                try:
                    document = await coordinator.async_get_device_parameters(
                        str(present[key]["deviceId"])
                    )
                except HomeAssistantError, OpusApiError:
                    _LOGGER.debug("A device did not tell the values it accepts")
                    continue
                self._catalogs[device_type] = (common.monotonic(), document)
                return choices(document, keys)
        return None

    async def async_template_open(self, template_id: str) -> dict[str, Any]:
        """Return a template to be changed, with the values a device accepts."""
        try:
            template = await self.templates.async_get(template_id)
        except TemplateError as err:
            raise JobError(str(err)) from err
        parameters = template["parameters"]
        found = await self._async_choices(template["type"], parameters)
        return {
            "id": template_id,
            "name": template["name"],
            "known": found is not None,
            "settings": editable_settings(
                parameters, template.get("units", {}), found or {}
            ),
        }

    async def async_template_change(
        self, template_id: str, name: str, parameters: dict[str, Any]
    ) -> None:
        """Give a template another name, other values or fewer settings."""
        try:
            before = await self.templates.async_get(template_id)
            old = before["parameters"]
            # In the order of before, whatever the order of the message.
            self._chosen(old, list(parameters))
            values = {key: parameters[key] for key in old if key in parameters}
            changed = {k: v for k, v in values.items() if not same_value(v, old[k])}
            # A number keeps its form, such as 600.0 for 600: the page sends 900
            # where the device said 900.0.
            changed = {
                k: float(v) if isinstance(old[k], float) and type(v) is int else v
                for k, v in changed.items()
            }
            values = {k: changed.get(k, old[k]) for k in values}
            if changed:
                found = await self._async_choices(before["type"], changed)
                if found is None:
                    raise JobError(
                        tr(
                            "No device of this type answers right now, so new values "
                            "cannot be checked. Nothing is saved."
                        )
                    )
                for key, value in changed.items():
                    choice = found.get(key, {})
                    listed = [{"value": v} for v in choice.get("values", [])]
                    if not accepts(value, [*listed, {"range": choice.get("range")}])[0]:
                        raise JobError(
                            tr(
                                "{name} = {value}: devices of this type do not accept "
                                "this. Nothing is saved.",
                                name=parameter_name(key),
                                value=setting_text(key, value, before.get("units")),
                            )
                        )
            await self.templates.async_save(
                new_template(
                    name,
                    before["type"],
                    before["eep"],
                    values,
                    before.get("units", {}),
                    template_id,
                )
            )
        except TemplateError as err:
            raise JobError(str(err)) from err

    async def async_template_delete(self, template_id: str) -> None:
        """Delete a template; devices keep what they got from it."""
        try:
            await self.templates.async_delete(template_id)
        except TemplateError as err:
            raise JobError(str(err)) from err

    async def async_template_check(
        self, entry_id: str, template_id: str, settings: list[str], targets: list[str]
    ) -> str:
        """Compare the targets with the chosen settings of a template."""
        try:
            template = await self.templates.async_get(template_id)
        except TemplateError as err:
            raise JobError(str(err)) from err
        return self._start_settings_check(
            entry_id,
            targets,
            template["type"],
            template["eep"],
            self._chosen(template["parameters"], settings),
            template.get("units", {}),
        )

    async def async_copy_check_open(self, entry_id: str, devices: list[str]) -> str:
        """Compare devices again that have not confirmed all copied settings."""
        waiting = await self.open_copies.async_get(entry_id)
        copies = {key: waiting[key] for key in devices if key in waiting}
        if not copies:
            raise JobError(tr("Select at least one device."))
        return self._start_copy_check(entry_id, copies)

    async def async_copy_forget(self, entry_id: str, devices: list[str]) -> None:
        """Stop reminding of these devices; nothing is written."""
        if self.running:
            raise JobError(
                tr("Something is already running. Wait until it has finished.")
            )
        if self._gateway_check is not None and self._gateway_check[-1] is not None:
            # It would still write to them.
            self._async_hold()
        await self.open_copies.async_forget(entry_id, devices)

    async def _async_restore_device(
        self,
        coordinator: OpusGreenNetCoordinator,
        device: SavedDevice,
        plan: gateway_restore.DevicePlan,
        say: Say,
    ) -> tuple[dict[str, Any], set[str], set[str]]:
        """Compare one device again, write it and read it back.

        Returns what the page shows, the parts that are still open and those
        that are not known to be done.
        """
        result = plan.as_dict()
        now = await self._async_replan(coordinator, device, plan, skip=plan.open)
        # A part that has fallen silent since the check is left out.
        shown = plan.without(now.open)
        if (
            now.errors
            or (now.writes, now.changes) != (shown.writes, shown.changes)
            or now.only_listed - plan.only_listed
        ):
            nothing = tr("Nothing is written to this device. Please check again.")
            errors = now.errors or [tr("Changed since the check.")]
            result["changes"] = []
            result["errors"] = list(dict.fromkeys((*errors, nothing)))
            for line in result["errors"]:
                say(f"  {BAD}{line}")
            return result, set(now.open), set(gateway_restore.PARTS)
        if not shown.changes:
            result["changes"], result["open"] = [], list(now.open.values())
            result["wrong_code"] = now.wrong_code
            for line in _open_lines(now):
                say(f"  {WARN}{line}")
            return result, set(now.open), set()
        # Shared, so that it is also known if this ends in an error.
        now.sent = plan.sent
        # Links that turn out to be unreadable are taken out of the plan.
        unsure = {gateway_restore.part_of(key) for key in now.changes}
        gateway = self._entry_of(coordinator.eag_id), coordinator.eag_id
        await self.deviations.async_sending(*gateway, now)
        errors = await gateway_restore.async_apply(coordinator, now, say)
        after = await self._async_replan(
            coordinator, device, plan, now.parameters, skip=now.open
        )
        await self.deviations.async_written(*gateway, now, after)
        # Written, but it could not be read back.
        unread = after.open.keys() - now.open.keys()
        unread &= {gateway_restore.part_of(key) for key in now.changes}
        for part in sorted(unread - now.sent):
            unread.remove(part)
            now.open[part] = after.open[part]
            now.changes = now.without([part]).changes
        # The links can have fallen silent right before they were sent.
        result["open"] = list(now.open.values())
        result["wrong_code"] = now.wrong_code or after.wrong_code
        left = now.open.keys() | unread
        if after.errors:
            # Sent is not the same as arrived: claim nothing.
            result["changes"] = []
            nothing = tr("Nothing is written to this device. Please check again.")
            errors.extend(line for line in after.errors if line != nothing)
            errors.append(
                tr(
                    "The device could not be read afterwards. Possibly only a "
                    "part has arrived. Please check again."
                )
            )
        else:
            # By key, not by text: the text names the value before. What is now
            # up to the user was stored differently.
            wrong = after.changes | {
                key: line for key, line in after.manual.items() if key in now.changes
            }
            unsure = {gateway_restore.part_of(key) for key in wrong}
            for key, line in wrong.items():
                # What was not sent is not refused either: see side_effects.
                if key not in now.changes and key in now.present:
                    continue
                if gateway_restore.part_of(key) in now.sent:
                    errors.append(tr("Not accepted: {c}", c=line))
                elif key not in now.changes:
                    errors.append(
                        tr("{name}: different now, but not written.", name=line)
                    )
            errors.extend(gateway_restore.unexpected_links(now, after))
            errors.extend(gateway_restore.side_effects(now, after))
            result["changes"] = [
                line
                for key, line in now.changes.items()
                if key not in wrong and gateway_restore.part_of(key) not in unread
            ]
            errors.extend(
                tr("{reason} Sent, but not confirmed.", reason=after.open[part])
                for part in sorted(unread)
            )
        result["errors"] = errors
        if not result["changes"]:
            result["notes"] = []
        for line in errors:
            say(f"  {BAD}{line}")
        for line in _open_lines(now):
            say(f"  {WARN}{line}")
        if result["changes"] and not errors:
            say(f"  {GOOD}{tr('Read back and confirmed')}")
        return result, left, unsure

    async def _async_replan(
        self,
        coordinator: OpusGreenNetCoordinator,
        device: SavedDevice,
        plan: gateway_restore.DevicePlan,
        written: Iterable[str] = (),
        *,
        skip: Mapping[str, str],
    ) -> gateway_restore.DevicePlan:
        """Read a device again and compare it; a failure is an error of the plan."""
        raw_id = plan.device_id
        try:
            now = await gateway_restore.async_present_device(coordinator, raw_id)
        except OpusApiError as err:
            error = await async_error_text(self.hass, coordinator, err)
        else:
            if now is not None:
                return await gateway_restore.async_plan(
                    coordinator,
                    device,
                    now,
                    written,
                    label=plan.label,
                    labels=plan.labels,
                    skip=skip,
                )
            error = tr("The gateway did not return the requested device.")
        return gateway_restore.DevicePlan(raw_id, plan.label, errors=[error])

    def _entry_of(self, eurid: str | None) -> str | None:
        """Return the entry of the gateway a backup came from; never its ID."""
        for entry in self.hass.config_entries.async_entries(
            DOMAIN, include_ignore=False, include_disabled=False
        ):
            if eurid and str(entry.data.get(CONF_EAG_ID)).upper() == eurid:
                return entry.entry_id
        return None

    async def _async_present(self, entry_id: str) -> set[str] | None:
        """Return the devices a gateway has now, None if it does not say.

        The gateway's own list, not Home Assistant's: a device deleted there may
        still be known here for a while.
        """
        try:
            return set(await async_present_devices(self._coordinator(entry_id)))
        except JobError, OpusApiError, gateway_engine.GatewayError:
            return None
