"""The links stored on the devices: who listens to whom."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from homeassistant.exceptions import ServiceValidationError
from homeassistant.util import dt as dt_util

from .. import protocol
from ..api import PRIORITY_QUERY, RECOM_TIMEOUT, OpusGatewayClient
from ..const import DOMAIN
from ..enocean_device import EnOceanDevice
from ..wire import JsonObject, as_object
from .radio import RadioChannel


class DeviceLinks:
    """Read and write the link tables of the devices of one gateway."""

    def __init__(
        self,
        client: OpusGatewayClient,
        radio: RadioChannel,
        eag_id: str,
        *,
        get_device: Callable[[str], EnOceanDevice | None],
        firmware: Callable[[], object],
        require_write_access: Callable[[str], None],
        show: Callable[[EnOceanDevice], None],
    ) -> None:
        """Initialize without a state of its own.

        ``get_device`` returns a known device. ``firmware`` returns the version
        the gateway reports. ``require_write_access`` raises while device settings
        may not be written. ``show`` tells the entities of a device that it changed.
        """
        self._client = client
        self._radio = radio
        self._eag_id = eag_id
        self._get_device = get_device
        self._firmware = firmware
        self._require_write_access = require_write_access
        self._show = show

    async def async_set_device_link_tables(
        self, device_id: str, tables: JsonObject
    ) -> None:
        """Write the link tables of a device; sent once, never repeated.

        Each list in ``tables`` has to be complete and unmasked: the gateway
        replaces the lists it gets and keeps one that is left out. An empty list
        is refused: some actuators may answer wrongly after it. Only used by the
        backup page, for a restore and for links chosen there.
        """
        self._require_write_access(device_id)
        if not all(tables.values()):
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="empty_link_table",
            )
        path = OpusGatewayClient.device_path(device_id, "linkTables")
        body = {"linkTables": tables}
        await self._radio.async_request(
            device_id,
            lambda: self._client.async_put(path, body, timeout=RECOM_TIMEOUT),
            priority=PRIORITY_QUERY,
            kind="link_tables_write",
            before_send=lambda: self._require_write_access(device_id),
        )

    async def async_get_device_link_tables(
        self, device_id: str, *, mask: bool = True
    ) -> JsonObject:
        """Read the link tables stored on a device.

        The wall switches a device listens to and the devices it reports to.
        The gateway's own EURID is masked in the answer unless ``mask`` is off,
        which only the gateway restore needs.
        """
        path = OpusGatewayClient.device_path(device_id, "linkTables")
        document = await self._radio.async_request(
            device_id,
            lambda: self._client.async_get(path, timeout=RECOM_TIMEOUT),
            priority=PRIORITY_QUERY,
            kind="link_tables_read",
        )
        # Read from the device itself, so newer than the list of the gateway. An
        # answer without the inbound links says nothing about them.
        device = self._get_device(device_id)
        block = as_object(document.get("linkTables")) or {}
        if device is not None and isinstance(block.get("inbound"), list):
            tables = protocol.link_tables(document)
            known = device.link_tables
            if tables and known and not isinstance(block.get("outbound"), list):
                # Nor does an answer without the outbound links say anything
                # about those.
                tables = replace(tables, outbound=known.outbound)
            device.link_tables = tables
            self._show(device)
        if not mask:
            return document
        masked = protocol.mask_gateway_id(document, self._eag_id)
        # mask_gateway_id keeps the type of a JSON object.
        return masked if isinstance(masked, dict) else document

    async def async_get_link_rules(self, device_id: str) -> JsonObject:
        """Read which links a device accepts (``GET .../linkTablesMetadata``).

        Documented from firmware 2.1.002 on; 1.21.30 answered it as well for a
        switch, a dimmer and a blind. Older firmware refuses the request.
        """
        path = OpusGatewayClient.device_path(device_id, "linkTablesMetadata")
        return await self._radio.async_request(
            device_id,
            lambda: self._client.async_get(path, timeout=RECOM_TIMEOUT),
            priority=PRIORITY_QUERY,
            kind="link_rules_read",
        )

    async def async_get_device_link_table_capacity(self, device_id: str) -> JsonObject:
        """Read how many entries the link tables of a device hold (read only).

        Read only when asked and only from gateway firmware 1.21.30 on; older
        or unknown firmware is refused before any request. A field missing in
        the answer keeps the value known from an earlier read.
        """
        if not protocol.link_table_capacity_supported(self._firmware()):
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="link_table_capacity_not_supported",
            )
        path = OpusGatewayClient.device_path(device_id, "linkTablesMetadata")
        # Queued like a radio request: the documentation does not say whether
        # the gateway asks the device, so this read never overlaps one.
        document = await self._radio.async_request(
            device_id,
            lambda: self._client.async_get(path, timeout=RECOM_TIMEOUT),
            priority=PRIORITY_QUERY,
            kind="link_table_capacity_read",
        )
        tables = protocol.link_table_capacity(document)
        device = self._get_device(device_id)
        if device is not None and tables:
            device.apply_link_table_capacity(tables, dt_util.utcnow())
            self._show(device)
        return {"linkTablesMetadata": {side: {**t} for side, t in tables.items()}}
