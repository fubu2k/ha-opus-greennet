"""Adding, taking over and deleting devices on the gateway."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Iterable
from contextlib import AbstractAsyncContextManager

from .. import protocol
from ..api import (
    PRIORITY_COMMAND,
    OpusApiError,
    OpusAuthError,
    OpusGatewayClient,
    OpusPermissionError,
    OpusTokenExpiredError,
)
from ..wire import JsonObject, as_object
from .errors import request_error
from .radio import RadioChannel


class DeviceInventoryError(OpusApiError):
    """The gateway inventory could not be checked before creation."""


class DevicePairing:
    """Change which devices the gateway has, only when the user asks for it."""

    def __init__(
        self,
        client: OpusGatewayClient,
        radio: RadioChannel,
        *,
        firmware: Callable[[], object],
        require_write_access: Callable[[str], None],
        setting_turn: Callable[[str], AbstractAsyncContextManager[None]],
        get_known_ids: Callable[[], Iterable[str]],
        show_listed: Callable[[JsonObject], None],
        on_auth_refused: Callable[[], None],
    ) -> None:
        """Initialize without a request.

        ``firmware`` returns the version the gateway reports.
        ``require_write_access`` raises while device settings may not be
        written. ``setting_turn`` returns the turn that is held while the
        settings of a device are written, ``get_known_ids`` the known devices.
        ``show_listed`` receives a device object the gateway answered with,
        ``on_auth_refused`` is called when the gateway refuses the login.
        """
        self._client = client
        self._radio = radio
        self._firmware = firmware
        self._require_write_access = require_write_access
        self._setting_turn = setting_turn
        self._get_known_ids = get_known_ids
        self._show_listed = show_listed
        self._on_auth_refused = on_auth_refused
        self._add_lock = asyncio.Lock()
        self._closed = False

    def diagnostics(self) -> dict[str, object]:
        """Return counts of what this part holds: no identifier, no request."""
        return {"adding": self._add_lock.locked()}

    def close(self) -> None:
        """Add nothing any more, for unloading."""
        self._closed = True

    async def async_adopt(self, device_id: str, friendly_id: str) -> None:
        """Take over a device the gateway found (REST API 5.4).

        One ``POST /devices/{id}`` with ``operable: true`` and the required
        ``friendlyId``, nothing else: the gateway answers an unknown field with
        code 2005. Firmware 1.21 also gets the device ID, see
        ``device_name_fields``.
        It is sent once and never repeated, whatever the outcome.
        The device object in the answer is applied like a device list; without
        one the next device list adds the device.
        """
        self._require_write_access(device_id)
        path = OpusGatewayClient.device_path(device_id)
        body: JsonObject = {
            "device": {
                "operable": True,
                **protocol.device_name_fields(
                    self._firmware(),
                    device_id,
                    friendly_id,
                    if_unknown=False,
                ),
            }
        }
        answer = await self._radio.async_request(
            device_id,
            lambda: self._client.async_post(path, body),
            priority=PRIORITY_COMMAND,
            kind="device_adoption",
            before_send=lambda: self._require_write_access(device_id),
            values={"friendlyId": friendly_id},
        )
        adopted = as_object(answer.get("device"))
        if adopted is not None and adopted.get("deviceId") == device_id:
            self._show_listed(adopted)

    async def async_delete(self, device_id: str, *, force: bool = False) -> None:
        """Delete a device on the gateway (REST API 5.4).

        One ``DELETE /devices/{id}`` without a body, sent once and never
        repeated, whatever the outcome. ``force`` adds ``forceDelete=true``,
        which the caller only sets after the user confirmed that the host device
        and its other devices are deleted as well (answer 3808).
        """
        self._require_write_access(device_id)
        path = OpusGatewayClient.device_path(device_id)
        if force:
            path = f"{path}?forceDelete=true"
        # Not while its settings are written, for example by a restore.
        async with self._setting_turn(device_id):
            await self._radio.async_request(
                device_id,
                lambda: self._client.async_delete(path),
                priority=PRIORITY_COMMAND,
                kind="device_delete",
                before_send=lambda: self._require_write_access(device_id),
                values={"forceDelete": True} if force else None,
            )

    async def _async_inventory_contains(self, device_id: str) -> bool:
        """Check the complete list, including devices awaiting adoption."""
        try:
            document = await self._client.async_get("/devices")
        except OpusAuthError, OpusTokenExpiredError, OpusPermissionError:
            raise
        except OpusApiError as err:
            raise DeviceInventoryError("Could not read the device list") from err
        devices = document.get("devices")
        if not isinstance(devices, list):
            raise DeviceInventoryError("Missing device list")
        for item in devices:
            entry = as_object(item) or {}
            device = as_object(entry.get("device", entry)) or {}
            identifier = device.get("deviceId")
            if not isinstance(identifier, str) or not identifier.strip():
                raise DeviceInventoryError("Incomplete device list")
            if identifier.strip().upper() == device_id:
                return True
        return False

    async def async_add(self, iot_label: str, friendly_id: str, device_id: str) -> bool:
        """Create a device on the gateway from its IoT label (REST API 5.4).

        The request is sent once and never repeated: after a timeout the gateway
        may already have created the device. The label carries the device's
        remote management code, so it is neither logged nor kept. Nothing is
        added here; the gateway's own device documents decide what appears.
        """
        async with self._add_lock:
            if self._closed:
                raise request_error("request_cancelled", device_id)
            self._require_write_access(device_id)
            try:
                # POST updates an existing ID. Serialize read and write, and
                # recheck stream updates, lifecycle and consent after the read.
                if await self._async_inventory_contains(device_id) or any(
                    known.upper() == device_id for known in self._get_known_ids()
                ):
                    return False
                if self._closed:
                    raise request_error("request_cancelled", device_id)
                self._require_write_access(device_id)
                body = {"device": {"iotLabel": iot_label, "friendlyId": friendly_id}}
                await self._client.async_post("/devices", body)
            except OpusAuthError:
                self._on_auth_refused()
                raise
            return True
