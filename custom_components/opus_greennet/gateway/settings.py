"""The settings stored on the devices: reading, writing and confirming them."""

from __future__ import annotations

import asyncio
import logging
import math
from collections.abc import AsyncIterator, Callable, Iterable, Iterator, Mapping
from contextlib import asynccontextmanager, contextmanager
from decimal import Decimal
from typing import Final

from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.util import dt as dt_util

from .. import protocol
from ..api import PRIORITY_QUERY, RECOM_TIMEOUT, OpusGatewayClient
from ..const import (
    DOMAIN,
    GATEWAY_ERROR_KEYS,
    KEY_REPEATER_STATE,
    KEY_ROUTING_TIME,
    ROUTING_OFF,
    ROUTING_ON,
    ROUTING_ON_SECONDS,
)
from ..enocean_device import EnOceanDevice
from ..wire import JsonObject, WireMapping, as_object, json_body_problem
from .errors import REQUEST_REJECTED_KEYS, request_error
from .radio import RadioChannel
from .radio_journal import journal_values
from .setting_guards import SettingGuards

_LOGGER = logging.getLogger(__name__)

# Codes with which the gateway refuses a setting write as invalid (HTTP 400):
# the setting was not written, so the reason replaces "parameter_write_failed".
_SETTING_REFUSED_KEYS: Final = frozenset(
    {
        GATEWAY_ERROR_KEYS[3804],
        GATEWAY_ERROR_KEYS[4010],
        GATEWAY_ERROR_KEYS[4011],
        GATEWAY_ERROR_KEYS[4012],
    }
)


def snap_to_step(value: float, step: float, minimum: float = 0) -> float | int:
    """Return ``value`` on the parameter's grid, as the device stores it.

    Raises ``ServiceValidationError`` for NaN or infinity, which would not be
    valid JSON. Whole values of a step of 1 or more are sent as integers.
    """
    if not math.isfinite(value):
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="invalid_parameter_value",
        )
    exponent = Decimal(str(step)).as_tuple().exponent
    decimals = max(0, -exponent) if isinstance(exponent, int) else 0
    snapped = round(minimum + round((value - minimum) / step) * step, decimals)
    if step >= 1 and float(snapped).is_integer():
        return int(snapped)
    return snapped


def step_reason(key: str, err: HomeAssistantError) -> str:
    """Return the setting and the gateway's reason of a rejected request."""
    reason = (err.translation_placeholders or {}).get("reason")
    return f"{key}: {reason}" if reason else key


def _write_step_error(
    device_id: str, key: str, err: HomeAssistantError
) -> HomeAssistantError:
    """Translate a rejected setting write.

    A refused write keeps the gateway's reason. Any other rejection, radio
    failures included, leaves open whether the device got the value.
    """
    reason = step_reason(key, err)
    if err.translation_key in _SETTING_REFUSED_KEYS:
        return request_error(err.translation_key, device_id, reason)
    return request_error("parameter_write_failed", device_id, reason)


class DeviceSettings:
    """Own the reading and writing of settings, one write per device at a time."""

    def __init__(
        self,
        client: OpusGatewayClient,
        radio: RadioChannel,
        guards: SettingGuards,
        *,
        get_device: Callable[[str], EnOceanDevice | None],
        firmware: Callable[[], object],
        require_write_access: Callable[[str], None],
        show: Callable[[EnOceanDevice], None],
    ) -> None:
        """Initialize without any write going on.

        ``get_device`` returns a known device. ``firmware`` returns the version
        the gateway reports. ``require_write_access`` raises while device settings
        may not be written. ``show`` tells the entities of a device that it changed.
        """
        self._client = client
        self._radio = radio
        self._guards = guards
        self._get_device = get_device
        self._firmware = firmware
        self._require_write_access = require_write_access
        self._show = show
        # One settings write (with its read-back) per device at a time.
        self._locks: dict[str, asyncio.Lock] = {}
        # Counts the configuration writes of a device (one before and one after
        # each), so a settings read that overlapped a write is recognised and
        # dropped instead of replacing the newer value.
        self._writes: dict[str, int] = {}
        # Write requests that wait for the radio or for the answer right now.
        self._on_their_way = 0
        # Devices whose settings are being read on request right now.
        self._reading: set[str] = set()

    def diagnostics(self) -> dict[str, object]:
        """Return counts of what this part holds: no identifier, no request."""
        return {
            "writes_on_their_way": self._on_their_way,
            "devices_being_read": len(self._reading),
        }

    def forget(self, device_id: str) -> None:
        """Drop what is known about a removed device."""
        self._writes.pop(device_id, None)
        self._reading.discard(device_id)

    async def async_get_device_configuration(
        self, device_id: str, *, priority: int = PRIORITY_QUERY
    ) -> JsonObject:
        """Read the configuration stored on a device."""
        path = OpusGatewayClient.device_path(device_id, "configuration")
        return await self._radio.async_request(
            device_id,
            lambda: self._client.async_get(path, timeout=RECOM_TIMEOUT),
            priority=priority,
            kind="configuration_read",
        )

    async def async_check_device_configuration(
        self, device_id: str, config: WireMapping
    ) -> None:
        """Refuse a configuration the device would not take; sends one or two reads.

        For a configuration that somebody wrote by hand. What the device takes
        is asked anew: nothing else knows its limits. What it holds is only read
        if a value is outside them, because that value may be there already.
        """
        self._require_write_access(device_id)
        problem = json_body_problem(config) or protocol.configuration_shape_problem(
            config
        )
        if problem is None:
            if (device := self._get_device(device_id)) is not None:
                for key in sorted(protocol.configuration_keys(config) or ()):
                    self._require_reported_setting(device, key)
            limits = await self.async_get_device_parameters(device_id)
            problem = protocol.configuration_limit_problem(config, limits)
            if problem is not None:
                stored = await self.async_get_device_configuration(device_id)
                problem = protocol.configuration_limit_problem(config, limits, stored)
        if problem is not None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_configuration",
                translation_placeholders={"device_id": device_id, "reason": problem},
            )

    async def async_set_device_configuration(
        self, device_id: str, config: WireMapping
    ) -> None:
        """Write configuration to a device and wait for the acknowledgement."""
        self._require_write_access(device_id)
        if (problem := json_body_problem(config)) is not None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_configuration",
                translation_placeholders={"device_id": device_id, "reason": problem},
            )
        if (device := self._get_device(device_id)) is not None:
            for key in sorted(protocol.configuration_keys(config) or ()):
                self._require_reported_setting(device, key)
        path = OpusGatewayClient.device_path(device_id, "configuration")
        configuration = as_object(config.get("configuration")) or {}
        self._note_write(device_id)
        try:
            with self._counted_write():
                await self._radio.async_request(
                    device_id,
                    lambda: self._client.async_put(path, config, timeout=RECOM_TIMEOUT),
                    priority=PRIORITY_QUERY,
                    kind="configuration_write",
                    before_send=lambda: self._require_write_access(device_id),
                    values=journal_values(configuration.get("parameters")),
                )
        finally:
            self._note_write(device_id)

    def _note_write(self, device_id: str) -> None:
        """Count a configuration write step of a device (see ``_writes``)."""
        self._writes[device_id] = self._writes.get(device_id, 0) + 1

    @contextmanager
    def _counted_write(self) -> Iterator[None]:
        """Count a write request until it is answered or has failed."""
        self._on_their_way += 1
        try:
            yield
        finally:
            self._on_their_way -= 1

    async def async_reread_device_settings(
        self, device_id: str, *, priority: int = PRIORITY_QUERY
    ) -> None:
        """Read the settings stored on a device and show them.

        One ReCom read over the radio, never repeated. It is started by a button
        press. The values
        the device reports replace what Home Assistant shows, also a value that
        a device list or an earlier write left behind, and end the protection
        of a confirmed write for these
        settings. A setting the device does not report keeps its known value.
        A press while the same device is being read is ignored. An answer that
        arrives after a write to the device started or finished meanwhile is
        dropped: the write is newer.
        """
        device = self._get_device(device_id)
        if device is None:
            raise request_error("device_not_found", device_id)
        if device_id in self._reading:
            return
        self._reading.add(device_id)
        started = self._writes.get(device_id, 0)
        repeater: JsonObject | None = None
        try:
            document = await self.async_get_device_configuration(
                device_id, priority=priority
            )
            if protocol.supports_repeater_state(device):
                # A second, separate read; a failure only leaves the mode as known.
                try:
                    repeater = await self.async_get_repeater_state(
                        device_id, priority=priority
                    )
                except HomeAssistantError as err:
                    _LOGGER.debug(
                        "Repeater mode of device %s not read: %s", device_id, err
                    )
        finally:
            self._reading.discard(device_id)
        if self._writes.get(device_id, 0) != started:
            _LOGGER.debug(
                "Dropped the settings read of device %s: a write overlapped it",
                device_id,
            )
            return
        if self._get_device(device_id) is not device:
            return
        if (keys := protocol.configuration_keys(document)) is not None:
            device.update_reported_settings(keys)
        functions = protocol.configuration_state_functions(document)
        if repeater is not None and (
            function := protocol.repeater_state_function(repeater)
        ):
            functions.append(function)
        if not functions:
            return
        device.update_from_telegram({"functions": functions})
        device.settings_read_at = dt_util.utcnow()
        self._guards.release(device_id, functions)
        self._show(device)

    def setting_lock(self, device_id: str) -> asyncio.Lock:
        """Return the lock that keeps two changes of a device's settings apart."""
        return self._locks.setdefault(device_id, asyncio.Lock())

    @asynccontextmanager
    async def setting_turn(self, device_id: str) -> AsyncIterator[None]:
        """Hold the setting lock of a device, if it is still the same device then.

        Waiting can take minutes. A device that was removed meanwhile may have
        been added again with the same ID: a change meant for the earlier one is
        cancelled.
        """
        validity = self._radio.validity(device_id)
        async with self.setting_lock(device_id):
            validity.after_answer()
            yield

    async def async_read_and_show_settings(
        self, device_id: str, written: Iterable[str] = ()
    ) -> JsonObject:
        """Read the settings of a device for a gateway restore and show them.

        The keys are taken as well: a device that was just learned in may not
        have listed its settings yet, and only listed ones can be written. The
        ``written`` settings are protected from an older device list, like
        after any other confirmed write. Nothing is shown if another write to
        the device started or finished meanwhile: that one is newer.
        """
        started = self._writes.get(device_id, 0)
        document = await self.async_get_device_configuration(device_id)
        if self._writes.get(device_id, 0) == started:
            self._show_read_settings(device_id, document, written)
        return document

    @callback
    def _show_read_settings(
        self, device_id: str, document: JsonObject, written: Iterable[str]
    ) -> None:
        if (device := self._get_device(device_id)) is None:
            return
        if (keys := protocol.configuration_keys(document)) is not None:
            device.update_reported_settings(keys)
        written = frozenset(written)
        for function in protocol.configuration_state_functions(document):
            key = str(function.get("key"))
            previous = device.setting_reading(key)
            device.update_from_telegram({"functions": [function]})
            value = device.setting_reading(key)
            if key in written and value is not None:
                self._guards.protect(device_id, key, previous, value)
        self._show(device)

    async def async_set_device_parameter(
        self,
        device_id: str,
        key: str,
        value: float,
        *,
        step: float,
        minimum: float = 0,
    ) -> None:
        """Write one numeric parameter and show it only once the device confirms.

        The value is snapped to the parameter's step first, because the device
        stores it that way. The acknowledgement only means that the gateway
        accepted the request; the stored value is therefore read back. A
        matching value is adopted; a different one is adopted too, because it
        is what the device now holds, and reported. Neither the write nor the
        read-back is repeated automatically.
        """
        written = snap_to_step(value, step, minimum)
        await self._async_write_setting(
            device_id,
            key,
            written,
            read=protocol.configuration_parameter,
            same=lambda stored: abs(stored - written) <= step / 2,
        )

    async def async_set_device_option(
        self, device_id: str, key: str, option: str
    ) -> None:
        """Write one text setting and show it only once the device confirms.

        Same contract as ``async_set_device_parameter``.
        """
        if key in (KEY_REPEATER_STATE, KEY_ROUTING_TIME):
            device = self._get_device(device_id)
            if device is None:
                raise request_error("device_not_found", device_id)
            if key == KEY_ROUTING_TIME:
                self._require_reported_setting(device, key)
            async with self.setting_turn(device_id):
                if key == KEY_REPEATER_STATE:
                    await self._async_set_repeater_state(device, option)
                else:
                    await self._async_set_routing(device, option)
            return
        await self._async_write_setting(
            device_id,
            key,
            option,
            read=protocol.configuration_option,
            same=lambda stored: stored == option,
        )

    @staticmethod
    def _require_reported_setting(device: EnOceanDevice, key: str) -> None:
        """Refuse to write a setting the device does not list.

        The gateway lists the settings of a device in its configuration; a key
        missing there is one this device (or its generation) does not have, and
        writing it would only produce an error from the gateway or the radio.
        """
        if not device.reports_setting(key):
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="setting_not_reported",
                translation_placeholders={"device_id": device.device_id, "key": key},
            )

    async def _async_write_setting[SettingT: float | str](
        self,
        device_id: str,
        key: str,
        value: SettingT,
        *,
        read: Callable[[JsonObject, str], SettingT | None],
        same: Callable[[SettingT], bool],
    ) -> None:
        self._require_write_access(device_id)
        device = self._get_device(device_id)
        if device is None:
            raise request_error("device_not_found", device_id)
        self._require_reported_setting(device, key)
        async with self.setting_turn(device_id):
            if isinstance(value, (int, float)) and (
                conflicts := device.setting_conflicts(key, value=value)
            ):
                # The OPUS config tool warns about these combinations; a write
                # that creates or worsens one is refused before it is sent.
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key=f"setting_conflict_{conflicts[0]}",
                    translation_placeholders={"device_id": device_id},
                )
            document = await self._async_write_and_read_back(device_id, {key: value})
            stored = read(document, key)
            if stored is None:
                raise request_error("parameter_not_confirmed", device_id, key)
            previous = device.setting_reading(key)
            device.update_from_telegram({"functions": [{"key": key, "value": stored}]})
            self._guards.protect(device_id, key, previous, stored)
            self._show(device)
            if not same(stored):
                raise request_error("parameter_differs", device_id, key)

    async def async_set_blind_times(
        self,
        device_id: str,
        times: Mapping[str, float],
        *,
        before_write: Callable[[], None] | None = None,
    ) -> None:
        """Write times that belong together in one request and read them back.

        For the measuring of blinds, which raises the travel time and the
        maximum holding time and later puts the earlier values back. Those are
        not compared with each other: a combination the blind had before must
        be allowed to return. Everything else is as in
        ``async_set_device_parameter``: what the device reports is adopted, and
        a value that differs from the requested one is an error.
        ``before_write`` runs once no other write to the device is going on and
        raises an error if this one is no longer wanted.
        """
        self._require_write_access(device_id)
        device = self._get_device(device_id)
        if device is None:
            raise request_error("device_not_found", device_id)
        names = ", ".join(times)
        async with self.setting_turn(device_id):
            if before_write is not None:
                before_write()
            document = await self._async_write_and_read_back(device_id, times)
            stored = {
                key: value
                for key in times
                if (value := protocol.configuration_parameter(document, key))
                is not None
            }
            for key, value in stored.items():
                previous = device.setting_reading(key)
                device.update_from_telegram(
                    {"functions": [{"key": key, "value": value}]}
                )
                self._guards.protect(device_id, key, previous, value)
            self._show(device)
            if stored.keys() != times.keys():
                raise request_error("parameter_not_confirmed", device_id, names)
            if any(abs(stored[key] - times[key]) > 0.005 for key in times):
                raise request_error("parameter_differs", device_id, names)

    async def _async_write_and_read_back(
        self, device_id: str, settings: Mapping[str, float | str]
    ) -> JsonObject:
        """Write settings in one request, read the configuration back and return it.

        A rejection by the gateway says different things for the two steps: a
        rejected write means the device may or may not have the value
        (``parameter_write_failed``), unless the gateway refused it as invalid
        (its own message, see ``_write_step_error``); a rejected read-back
        means the write was accepted and the value may be stored
        (``parameter_read_back_failed``).
        A read-back that fails otherwise is ``parameter_not_confirmed``; a
        failed write keeps its own message. Neither step is repeated. The
        caller holds the device's setting lock.
        """
        key = ", ".join(settings)
        try:
            try:
                await self.async_set_device_configuration(
                    device_id,
                    {
                        "configuration": {
                            "parameters": [
                                {"key": name, "value": value}
                                for name, value in settings.items()
                            ]
                        }
                    },
                )
            except HomeAssistantError as err:
                # A rejected write: refused, or unknown whether the device got it.
                if err.translation_key not in REQUEST_REJECTED_KEYS:
                    raise
                raise _write_step_error(device_id, key, err) from err
            try:
                return await self.async_get_device_configuration(device_id)
            except HomeAssistantError as err:
                # Written, but the outcome could not be read back. A rejected
                # read-back means the write was accepted and may be stored.
                if err.translation_key in REQUEST_REJECTED_KEYS:
                    raise request_error(
                        "parameter_read_back_failed",
                        device_id,
                        step_reason(key, err),
                    ) from err
                raise request_error("parameter_not_confirmed", device_id, key) from err
        finally:
            # The read-back ends the write: a settings read that overlapped it
            # is dropped (see ``_writes``).
            self._note_write(device_id)

    async def _async_set_routing(self, device: EnOceanDevice, option: str) -> None:
        """Switch the routing of a device off or on (read back like any setting).

        "off" is written as the text the catalog lists, "on" as the smallest
        routing time. Nothing is written when the device already shows the
        wanted state; the read-back accepts "off" or any positive time.
        """
        device_id = device.device_id
        if device.setting_reading(KEY_ROUTING_TIME) == option:
            return
        value: float | str = ROUTING_ON_SECONDS if option == ROUTING_ON else ROUTING_OFF
        stored = protocol.configuration_routing(
            await self._async_write_and_read_back(device_id, {KEY_ROUTING_TIME: value})
        )
        if stored != option:
            raise request_error("parameter_not_confirmed", device_id, KEY_ROUTING_TIME)
        previous = device.setting_reading(KEY_ROUTING_TIME)
        device.update_from_telegram(
            {"functions": [{"key": KEY_ROUTING_TIME, "value": stored}]}
        )
        self._guards.protect(device_id, KEY_ROUTING_TIME, previous, stored)
        self._show(device)

    async def async_get_repeater_state(
        self, device_id: str, *, priority: int = PRIORITY_QUERY
    ) -> JsonObject:
        """Read the repeater mode of a device (``GET .../repeaterState``)."""
        path = OpusGatewayClient.device_path(device_id, "repeaterState")
        return await self._radio.async_request(
            device_id,
            lambda: self._client.async_get(path, timeout=RECOM_TIMEOUT),
            priority=priority,
            kind="repeater_state_read",
        )

    async def async_get_device_calendar(self, device_id: str) -> JsonObject:
        """Read the calendar of a heating zone (``GET .../calendar``).

        Whether the gateway asks the device for it is not documented, so it
        waits for its turn like a radio request.
        """
        path = OpusGatewayClient.device_path(device_id, "calendar")
        return await self._radio.async_request(
            device_id,
            lambda: self._client.async_get(path, timeout=RECOM_TIMEOUT),
            priority=PRIORITY_QUERY,
            kind="calendar_read",
        )

    async def _async_set_repeater_state(
        self, device: EnOceanDevice, option: str
    ) -> None:
        """Write the repeater mode and adopt it only when the read-back equals it.

        Same contract as the ReCom settings: the acknowledgement means the
        gateway accepted the request, neither step is repeated, and a rejected
        step is reported with its own message.
        """
        device_id = device.device_id
        self._require_write_access(device_id)
        path = OpusGatewayClient.device_path(device_id, "repeaterState")
        body = {KEY_REPEATER_STATE: option}
        self._note_write(device_id)
        try:
            try:
                with self._counted_write():
                    await self._radio.async_request(
                        device_id,
                        lambda: self._client.async_put(
                            path, body, timeout=RECOM_TIMEOUT
                        ),
                        priority=PRIORITY_QUERY,
                        kind="repeater_state_write",
                        before_send=lambda: self._require_write_access(device_id),
                        values={KEY_REPEATER_STATE: option},
                    )
            except HomeAssistantError as err:
                if err.translation_key not in REQUEST_REJECTED_KEYS:
                    raise
                raise _write_step_error(device_id, KEY_REPEATER_STATE, err) from err
            try:
                document = await self.async_get_repeater_state(device_id)
            except HomeAssistantError as err:
                if err.translation_key not in REQUEST_REJECTED_KEYS:
                    raise
                raise request_error(
                    "parameter_read_back_failed",
                    device_id,
                    step_reason(KEY_REPEATER_STATE, err),
                ) from err
        finally:
            self._note_write(device_id)
        function = protocol.repeater_state_function(document)
        if function is None or function["value"] != option:
            raise request_error(
                "parameter_not_confirmed", device_id, KEY_REPEATER_STATE
            )
        previous = device.setting_reading(KEY_REPEATER_STATE)
        device.update_from_telegram({"functions": [function]})
        self._guards.protect(device_id, KEY_REPEATER_STATE, previous, option)
        self._show(device)

    async def async_get_device_parameters(self, device_id: str) -> JsonObject:
        """Read the configurable parameters a device supports."""
        path = OpusGatewayClient.device_path(device_id, "parameters")
        return await self._radio.async_request(
            device_id,
            lambda: self._client.async_get(path, timeout=RECOM_TIMEOUT),
            priority=PRIORITY_QUERY,
            kind="parameters_read",
        )

    async def async_get_device_key_overrides(self, device_id: str) -> JsonObject:
        """Read the measurement corrections of a device (read only).

        Factor, offset, decimal places and unit per measurement, as stored on
        the gateway. Read only when asked and only from gateway firmware
        2.1.002 on; older or unknown firmware is refused before any request. A
        write would replace the whole list and is not offered here.
        """
        if not protocol.key_overrides_supported(self._firmware()):
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="key_overrides_not_supported",
            )
        path = OpusGatewayClient.device_path(device_id, "keyOverrides")
        # Queued like a radio request: the documentation does not say whether
        # the gateway asks the device, so this read never overlaps one.
        document = await self._radio.async_request(
            device_id,
            lambda: self._client.async_get(path, timeout=RECOM_TIMEOUT),
            priority=PRIORITY_QUERY,
            kind="key_overrides_read",
        )
        return {"keyOverrides": protocol.key_overrides(document)}

    async def async_rename_gateway_device(
        self, device_id: str, friendly_id: str
    ) -> None:
        """Give a device a name on the gateway; sent once, never repeated.

        Only used by the backup page.
        """
        self._require_write_access(device_id)
        path = OpusGatewayClient.device_path(device_id)
        body: JsonObject = {
            "device": protocol.device_name_fields(
                self._firmware(), device_id, friendly_id
            )
        }
        await self._radio.async_request(
            device_id,
            lambda: self._client.async_post(path, body),
            priority=PRIORITY_QUERY,
            kind="device_rename",
            before_send=lambda: self._require_write_access(device_id),
            values={"friendlyId": friendly_id},
        )
