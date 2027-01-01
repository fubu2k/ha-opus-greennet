"""Notices under Repairs for the devices of one gateway."""

from __future__ import annotations

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir

from .. import protocol
from ..const import (
    DOMAIN,
    ISSUE_DATA_CONFIG_ENTRY_ID,
    ISSUE_DATA_DEVICE_ID,
    ISSUE_NEW_DEVICE,
    markdown_placeholders,
)
from ..wire import JsonObject

# Repair notice for a device that the gateway reported as deleted
# (``"deleted": true`` in a stream device document, REST API 5.7).
ISSUE_DEVICE_DELETED = "device_deleted_on_gateway"
# Repair notice for a registered device the first device list of a start no
# longer contains: it was deleted while Home Assistant was not listening.
ISSUE_DEVICE_MISSING = "device_missing_on_gateway"
# Repair notice for a gateway with more devices than Home Assistant takes.
ISSUE_TOO_MANY_DEVICES = "too_many_devices"
# More notices at once help nobody; the next ones come as these are settled.
MAX_OFFERED_DEVICES = 200


def deleted_issue_id(config_entry_id: str | None, device_id: str) -> str:
    """Return the ID of the notice that a device was deleted or is missing."""
    return f"{ISSUE_DEVICE_DELETED}_{config_entry_id}_{device_id}"


class DeviceNotices:
    """Show what the user should know or decide about a device.

    A notice sends nothing to the gateway.
    """

    def __init__(self, hass: HomeAssistant, config_entry_id: str | None) -> None:
        """Initialize without a notice.

        Without ``config_entry_id`` no found device is offered.
        """
        self._hass = hass
        self._config_entry_id = config_entry_id
        # The notices about found devices that are shown.
        self._offered: set[str] = set()

    @callback
    def show_deleted(self, device_id: str, name: str) -> None:
        """Tell that the gateway deleted a device."""
        self._warn(device_id, name, ISSUE_DEVICE_DELETED)

    @callback
    def show_missing(self, device_id: str, name: str) -> None:
        """Tell that the gateway did not list a device at this start."""
        self._warn(device_id, name, ISSUE_DEVICE_MISSING)

    def _warn(self, device_id: str, name: str, key: str) -> None:
        ir.async_create_issue(
            self._hass,
            DOMAIN,
            deleted_issue_id(self._config_entry_id, device_id),
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=key,
            translation_placeholders=markdown_placeholders(
                device_name=name, device_id=device_id
            ),
        )

    @callback
    def clear_deleted(self, device_id: str) -> None:
        """Remove the notice about a deleted or missing device."""
        ir.async_delete_issue(
            self._hass, DOMAIN, deleted_issue_id(self._config_entry_id, device_id)
        )

    @callback
    def show_too_many(self, most: int) -> None:
        """Tell that the gateway lists more devices than are added."""
        ir.async_create_issue(
            self._hass,
            DOMAIN,
            self._too_many_issue_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_TOO_MANY_DEVICES,
            translation_placeholders={"most": str(most)},
        )

    @callback
    def clear_too_many(self) -> None:
        """Remove that notice."""
        ir.async_delete_issue(self._hass, DOMAIN, self._too_many_issue_id)

    @property
    def _too_many_issue_id(self) -> str:
        return f"{ISSUE_TOO_MANY_DEVICES}_{self._config_entry_id}"

    @callback
    def offer_adoption(self, device_id: str, data: JsonObject) -> None:
        """Show a found, not yet adopted device under Repairs.

        The notice is not persistent: every device list decides again. Its fix
        flow takes the device over after a confirmation; showing it sends
        nothing to the gateway.
        """
        if (issue_id := self._adoption_issue_id(device_id)) is None or (
            issue_id not in self._offered and len(self._offered) >= MAX_OFFERED_DEVICES
        ):
            return
        self._offered.add(issue_id)
        ir.async_create_issue(
            self._hass,
            DOMAIN,
            issue_id,
            data={
                ISSUE_DATA_CONFIG_ENTRY_ID: self._config_entry_id,
                ISSUE_DATA_DEVICE_ID: device_id,
            },
            is_fixable=True,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_NEW_DEVICE,
            translation_placeholders=markdown_placeholders(
                device_id=device_id,
                name=protocol.device_name(data) or device_id,
            ),
        )

    @callback
    def withdraw_adoption(self, device_id: str) -> None:
        """Clear the notice once the device is operable or known."""
        if (issue_id := self._adoption_issue_id(device_id)) is not None:
            self._offered.discard(issue_id)
            ir.async_delete_issue(self._hass, DOMAIN, issue_id)

    def _adoption_issue_id(self, device_id: str) -> str | None:
        if self._config_entry_id is None:
            return None
        return f"{ISSUE_NEW_DEVICE}_{self._config_entry_id}_{device_id}"
