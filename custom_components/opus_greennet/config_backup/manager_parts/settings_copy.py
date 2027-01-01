"""Backup manager: copying settings from one device to others."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError

from ...api import OpusApiError
from .. import gateway_engine
from ..errors import JobError, async_error_text, sendable
from ..saved_device import parameter_units, parameter_values
from ..settings_copy import OpenCopy, Source, copyable, shown_settings
from ..texts import tr
from . import common
from .common import JobResult, Say, _masked
from .jobs import Jobs


class SettingsCopy(Jobs):
    """Copying settings from one device to others."""

    async def async_copy_devices(self, entry_id: str) -> list[dict[str, Any]]:
        """List the actuators that settings can be copied from and to."""
        coordinator = self._coordinator(entry_id)
        try:
            _, found = await self._async_copy_devices(coordinator, entry_id)
        except gateway_engine.GatewayError as err:
            raise JobError(str(err)) from err
        shown = [
            {
                "id": key,
                "name": device.label,
                "type": device.type,
                "writable": device.writable,
            }
            for key, device in found.items()
        ]
        return sendable(_masked(shown, self._mask(coordinator, None)))

    @callback
    def async_copy_read(self, entry_id: str, source: str) -> str:
        """Read the settings of the actuator they are to be taken from."""
        coordinator = self._coordinator(entry_id)

        async def work(say: Say) -> JobResult:
            self._source = None
            mask = self._mask(coordinator, None)
            present, found = await self._async_copy_devices(coordinator, entry_id)
            if (device := found.get(source.upper())) is None:
                raise JobError(tr("The gateway did not return the requested device."))
            if source.upper() in self._raised_blinds(entry_id):
                raise JobError(
                    tr(
                        "The travel time of this blind may still be too long from "
                        "measuring. Put the earlier values back under Calibrate a "
                        "blind first."
                    )
                )
            say(device.label)
            raw_id = str(present[source.upper()]["deviceId"])
            try:
                answer = await coordinator.async_read_and_show_settings(raw_id)
            except (HomeAssistantError, OpusApiError) as err:
                text = await async_error_text(self.hass, coordinator, err)
                raise JobError(tr("Settings cannot be read: {err}", err=text)) from err
            parameters = copyable(parameter_values(answer))
            if not parameters:
                raise JobError(
                    tr("This device has no settings that can be copied to another one.")
                )
            units = parameter_units(answer)
            settings = shown_settings(parameters, units)
            for setting in settings:
                say(f"  {setting['name']}: {setting['value']}")
            assert self.job is not None
            self._source = Source(
                self.job["id"], entry_id, common.monotonic(), device, parameters, units
            )
            return _masked(
                {
                    "entry_id": entry_id,
                    "source": device.device.device_id,
                    "name": device.label,
                    "settings": settings,
                },
                mask,
            )

        return self._start("copy_read", work)

    def _read_source(
        self, read_id: str, settings: list[str]
    ) -> tuple[Source, dict[str, Any]]:
        """Return what was read, and the chosen settings of it."""
        source = self._source
        if (
            source is None
            or source.read_id != read_id
            or common.monotonic() - source.time > common.CHECK_SECONDS
        ):
            raise JobError(tr("Please read the settings again first."))
        return source, self._chosen(source.parameters, settings)

    @staticmethod
    def _chosen(parameters: dict[str, Any], settings: list[str]) -> dict[str, Any]:
        if not settings:
            raise JobError(tr("Select at least one setting."))
        if set(settings) - parameters.keys():
            raise JobError(tr("A selected setting does not exist any more."))
        return {key: value for key, value in parameters.items() if key in settings}

    @callback
    def async_copy_check(
        self, read_id: str, settings: list[str], targets: list[str]
    ) -> str:
        """Compare the targets with the chosen settings of the source."""
        source, parameters = self._read_source(read_id, settings)
        device = source.device
        if device.device.device_id in {key.upper() for key in targets}:
            raise JobError(tr("The settings come from this device itself."))
        return self._start_settings_check(
            source.entry_id,
            targets,
            device.type,
            device.device.eep,
            parameters,
            source.units,
        )

    @callback
    def _start_settings_check(
        self,
        entry_id: str,
        targets: list[str],
        device_type: str,
        eep: str | None,
        parameters: dict[str, Any],
        units: Mapping[str, str],
    ) -> str:
        """Compare devices with settings that are the same for all of them."""
        if not targets:
            raise JobError(tr("Select at least one device."))
        copy: OpenCopy = {
            "label": "",
            "type": device_type,
            "eep": eep,
            "parameters": parameters,
            "units": {key: units[key] for key in parameters if key in units},
        }
        ids = dict.fromkeys(key.upper() for key in targets)
        return self._start_copy_check(entry_id, dict.fromkeys(ids, copy))
