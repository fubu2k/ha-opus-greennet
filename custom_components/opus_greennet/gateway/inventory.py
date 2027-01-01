"""The devices of one gateway: which there are and what the gateway tells of them."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Coroutine
from time import monotonic

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr

from .. import protocol
from ..api import EventLoopPauses, OpusApiError, OpusAuthError, OpusGatewayClient
from ..const import (
    DEFAULT_CHANNEL,
    DOMAIN,
    KEY_UNLOCK,
    UNLOCK_ALLOWED,
    UNLOCK_NOT_ALLOWED,
    log_eurid,
    log_text,
)
from ..enocean_device import DeviceProfile, EnOceanDevice
from ..radio_path import Reception
from ..wire import JsonObject, WireFunction, WireMapping, as_object, object_items
from .device_notices import DeviceNotices

_LOGGER = logging.getLogger(__name__)

# A telegram from a device missing in the device list triggers one lookup of
# that device; failed lookups are retried after this many seconds.
UNKNOWN_DEVICE_RETRY_SECONDS = 3600.0
# Unknown senders remembered for that pause; the oldest is dropped beyond it.
UNKNOWN_DEVICE_LIMIT = 256
# The gateway answers commands on the same few connections: that many lookups run
# at once, and that many more wait. Others start with a later telegram.
UNKNOWN_DEVICE_LOOKUPS = 2
UNKNOWN_DEVICE_LOOKUPS_WAITING = 32
# Far above any real gateway. Every device gets entities in Home Assistant, so no
# further ones are added; those that are registered already always stay.
MAX_DEVICES = 2000


class DeviceInventory:
    """Own the devices of one gateway.

    A device that a list does not name is never removed for that reason.
    """

    def __init__(
        self,
        hass: HomeAssistant,
        client: OpusGatewayClient,
        eag_id: str,
        notices: DeviceNotices,
        *,
        config_entry_id: str | None,
        get_profile: Callable[[tuple[str, ...]], DeviceProfile | None],
        local_travel_times: Callable[[str], dict[int, float]] | None,
        without_stale: Callable[[str, list[WireFunction]], list[WireFunction]],
        is_available: Callable[[], bool],
        show: Callable[[EnOceanDevice], None],
        on_discovered: Callable[[EnOceanDevice], None],
        on_listed: Callable[[EnOceanDevice, list[WireFunction], str], None],
        on_new_start: Callable[[str], None],
        on_deleted: Callable[[str], None],
        on_availability_changed: Callable[[], None],
        on_auth_refused: Callable[[], None],
    ) -> None:
        """Initialize without a device.

        ``get_profile`` returns the profile for announced EEPs,
        ``local_travel_times`` the travel times entered in Home Assistant for a
        device, ``without_stale`` drops older values of a confirmed setting, and
        ``is_available`` tells whether the gateway answers. ``show`` tells the
        entities of a device, ``on_discovered`` that a device is new.

        ``on_listed`` receives the state a list or a device object named and
        where it came from. ``on_new_start`` is called for a deleted device that
        is back: nothing it did before counts. ``on_deleted`` is called when the
        gateway deleted a device, ``on_availability_changed`` when a device
        became unavailable or available for such a reason, ``on_auth_refused``
        when the gateway refuses the login.
        """
        self._hass = hass
        self._client = client
        self._eag_id = eag_id
        self._notices = notices
        self._config_entry_id = config_entry_id
        self._get_profile = get_profile
        self._local_travel_times = local_travel_times
        self._without_stale = without_stale
        self._is_available = is_available
        self._show = show
        self._on_discovered = on_discovered
        self._on_listed = on_listed
        self._on_new_start = on_new_start
        self._on_deleted = on_deleted
        self._on_availability_changed = on_availability_changed
        self._on_auth_refused = on_auth_refused
        self._devices: dict[str, EnOceanDevice] = {}
        # Devices the gateway reported as deleted, with the monotonic time of
        # that report. They stay in ``devices`` and in the registries but are
        # unavailable until the gateway lists them again.
        self._deleted: dict[str, float] = {}
        # Senders the gateway does not know, with the time of the last lookup.
        self._unknown: dict[str, float] = {}
        self._lookups = asyncio.Semaphore(UNKNOWN_DEVICE_LOOKUPS)
        self._lookup_count = 0
        # Monotonic time of the last received telegram per device; a device
        # list requested before it never replaces its signal strength and
        # last-seen time (finding B-5).
        self._heard_at: dict[str, float] = {}
        # Incremented when a device is deleted: requests queued for it before
        # are never sent.
        self._generations: dict[str, int] = {}
        # Last vertical run duration per device and channel from the device
        # list (diagnostics only, REST phase 02). Never used for estimates,
        # timers or queries.
        self._last_movement_times: dict[str, dict[int, float]] = {}
        self._tasks: set[asyncio.Task[None]] = set()
        self._told_too_many = False
        self._closed = False

    def diagnostics(self) -> dict[str, object]:
        """Return counts of what this part holds: no identifier, no request."""
        return {
            "devices": len(self._devices),
            "deleted": len(self._deleted),
            "unknown": len(self._unknown),
            "heard": len(self._heard_at),
            "tasks": len(self._tasks),
        }

    @property
    def devices(self) -> dict[str, EnOceanDevice]:
        """Return the known devices by ID."""
        return self._devices

    @property
    def deleted_ids(self) -> frozenset[str]:
        """Return the devices the gateway deleted or did not list at the start."""
        return frozenset(self._deleted)

    @property
    def last_movement_times(self) -> dict[str, dict[int, float]]:
        """Return the last run durations by device and channel (diagnostics)."""
        return self._last_movement_times

    def is_deleted(self, device_id: str) -> bool:
        """Return whether the gateway reported this device as deleted."""
        return device_id in self._deleted

    def generation(self, device_id: str) -> int:
        """Return a number that changes when the device is deleted."""
        return self._generations.get(device_id, 0)

    def heard_at(self, device_id: str) -> float | None:
        """Return when a device was heard last, on the monotonic clock."""
        return self._heard_at.get(device_id)

    def heard(self, device_id: str, at: float) -> None:
        """Note when a telegram of a device arrived."""
        self._heard_at[device_id] = at

    @callback
    def forget(self, device_id: str) -> None:
        """Discard a device that Home Assistant removes; nothing is sent.

        Its entities still exist until then. An availability update would show
        their last state again and could trigger automations, so there is none.
        """
        if self._deleted.pop(device_id, None) is not None:
            self._notices.clear_deleted(device_id)
        self._devices.pop(device_id, None)
        self._heard_at.pop(device_id, None)
        self._last_movement_times.pop(device_id, None)
        self._drop_requests(device_id)

    def _drop_requests(self, device_id: str) -> None:
        """Let requests already queued for a device end before they are sent."""
        self._generations[device_id] = self._generations.get(device_id, 0) + 1

    @callback
    def close(self) -> None:
        """Remove the notices about the devices and stop, for unloading."""
        self._closed = True
        if self._told_too_many:
            self._notices.clear_too_many()
        for device_id in list(self._deleted):
            self._clear_deleted(device_id)
        for task in self._tasks:
            task.cancel()

    async def async_close(self) -> None:
        """Close, and wait until every lookup has ended."""
        self.close()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
            self._tasks.clear()

    async def async_refresh(self) -> None:
        """Refresh metadata and discover newly paired devices."""
        if not self._is_available():
            return
        try:
            await self.async_read()
        except OpusApiError as err:
            _LOGGER.debug("Could not refresh the OPUS device list: %s", err)

    async def async_read(self, *, discover: bool = True) -> JsonObject:
        """Read the gateway's device list, apply its metadata and return it.

        The gateway answers from its own memory, without radio traffic. Without
        ``discover`` only devices that are already known are updated, and those
        that were missing until now come back.
        """
        requested_at = monotonic()
        document = await self._client.async_get("/devices")
        pauses = EventLoopPauses()
        for part in protocol.device_list_parts(document):
            if self._closed:
                break
            self.apply_list(
                part,
                authoritative=False,
                requested_at=requested_at,
                discover=discover,
            )
            await pauses.async_pause_if_due()
        return document

    async def async_refresh_rooms(self) -> bool | None:
        """Read the rooms of the known devices from the device list (no radio).

        Nothing else of the list is applied: the periodic refresh would bring
        back a device that was just deleted in Home Assistant. The list is
        complete, so a device it names no room for has none.

        Returns whether the gateway stores a room for any listed device, None
        when no list could be read.
        """
        if not self._is_available():
            return None
        try:
            document = await self._client.async_get("/devices")
        except OpusApiError as err:
            _LOGGER.debug("Could not read the OPUS rooms: %s", err)
            if isinstance(err, OpusAuthError) and not self._closed:
                self._on_auth_refused()
            return None
        # Awaited by the options dialog, outside the tracked tasks: after a reload
        # the entities belong to a new coordinator.
        if self._closed or not isinstance(document.get("devices"), list):
            return None
        rooms: dict[str, str] = {}
        for entry in object_items(document.get("devices")):
            data = as_object(entry.get("device", entry))
            if data and isinstance(device_id := data.get("deviceId"), str):
                rooms[device_id] = protocol.device_room(data) or ""
        for device in self._devices.values():
            device.location = rooms.get(device.device_id, "")
        return any(rooms.values())

    @callback
    def apply_list(
        self,
        document: WireMapping,
        *,
        authoritative: bool,
        requested_at: float | None = None,
        discover: bool = True,
    ) -> None:
        """Apply a device list, or a part of a long one.

        ``authoritative`` lists (the start of every stream) carry the current
        state. A periodic refresh only updates metadata, because the stream
        may already have delivered newer state; ``requested_at`` is when that
        refresh was requested (finding B-5). Without ``discover`` devices that are
        not known yet are left out.
        """
        devices = object_items(document.get("devices"))
        for entry in devices:
            data = as_object(entry.get("device", entry))
            if data is None:
                continue
            device_id = data.get("deviceId")
            if discover or (
                isinstance(device_id, str)
                and (device_id in self._devices or device_id in self._deleted)
            ):
                self.apply_device(
                    data, authoritative=authoritative, requested_at=requested_at
                )
        _LOGGER.debug("Applied OPUS device list with %d devices", len(devices))

    @callback
    def apply_device(
        self,
        data: JsonObject,
        *,
        authoritative: bool,
        requested_at: float | None = None,
        position_origin: str = "device list",
    ) -> None:
        """Create or refresh one device from its gateway object.

        A device list requested at ``requested_at`` keeps the signal strength
        and last-seen time of a telegram received after that moment: the
        telegram is newer than the list (finding B-5).
        """
        device_id = data.get("deviceId")
        if not protocol.is_device_id(device_id):
            _LOGGER.debug("Ignoring an OPUS device without a usable ID")
            return
        if device_id.upper() == self._eag_id.upper():
            # Some firmware lists the gateway itself in /devices (often with
            # operable: false). It is already represented by the bridge device,
            # so skip it without creating a child device or an adoption notice.
            _LOGGER.debug(
                "Skipping OPUS gateway self-entry %s in device list",
                log_eurid(device_id),
            )
            self._notices.withdraw_adoption(device_id)
            return
        deleted_at = self._deleted.get(device_id)
        if (
            deleted_at is not None
            and requested_at is not None
            and requested_at < deleted_at
        ):
            # A list requested before the deletion is older than it.
            return
        existing = self._devices.get(device_id)
        if (
            existing is None
            and len(self._devices) >= MAX_DEVICES
            and not self._is_registered(device_id)
        ):
            self._tell_too_many()
            return
        if (
            existing is None
            and data.get("operable") is False
            and not self._is_registered(device_id)
        ):
            # Found by the gateway but not yet taken over in its web interface
            # (REST API 5.3, 5.4): no new device in Home Assistant. A missing
            # field keeps today's behaviour; a registered device stays.
            # It can be another gateway, whose address is its factory password.
            _LOGGER.debug(
                "Skipping OPUS device %s: not operable yet", log_eurid(device_id)
            )
            self._notices.offer_adoption(device_id, data)
            return
        self._notices.withdraw_adoption(device_id)
        self._unknown.pop(device_id, None)
        listed = EnOceanDevice(
            device_id=device_id,
            friendly_id=protocol.device_name(data) or device_id,
            eeps=protocol.device_eeps(data),
            manufacturer=protocol.device_text(data, "manufacturer"),
            physical_device=protocol.device_text(data, "physicalDevice"),
            product_id=protocol.device_text(data, "productId"),
            software_revision=protocol.device_text(data, "softwareRevision"),
            hardware_revision=protocol.device_text(data, "hardwareRevision"),
            first_seen=protocol.device_text(data, "firstSeen"),
            last_seen=protocol.device_text(data, "lastSeen"),
            location=protocol.device_room(data),
            dbm=EnOceanDevice._parse_integer(data.get("dbm")),
            read_only=data.get("readOnly") is True,
            reman_state=protocol.reman_state(data),
            link_tables=protocol.link_tables(data),
            transmit_modes=protocol.transmit_modes(data),
            settings_read_at=protocol.configuration_read_time(data),
            reported_settings=protocol.configuration_keys(data),
        )
        was_known = existing is not None and bool(existing.eeps)
        if existing is None:
            device = listed
            device.profile = self._get_profile(device.eep_names)
            if self._local_travel_times is not None:
                device.local_travel_times = self._local_travel_times(device_id)
        else:
            # Update in place (REST phase 02, E6/B-4): channels, the last
            # command error and update timestamps stay on the same object that
            # entities and running commands hold.
            device = existing
            telegram_at = self._heard_at.get(device_id)
            newer_telegram = (
                requested_at is not None
                and telegram_at is not None
                and telegram_at >= requested_at
            )
            if deleted_at is not None and not newer_telegram:
                # This is the first snapshot of a re-added device, even during
                # a metadata refresh. Missing readings must start unknown.
                device.channels.clear()
                device.reception = Reception()
                self._on_new_start(device_id)
                authoritative = True
            device.apply_listed_metadata(listed, keep_signal=newer_telegram)
            if device.profile is None:
                device.profile = self._get_profile(device.eep_names)
            # A device list refreshes metadata and state, never a previous
            # rocker occurrence.
            device.clear_button_occurrence()
            if not authoritative and requested_at is not None:
                self._take_unlock_answer(device, data, requested_at)
        self._record_last_movement_times(device_id, data)
        listed_state = False
        functions = self._without_stale(
            device_id,
            protocol.device_state_functions(data)
            if authoritative or existing is None
            else protocol.configuration_functions(data),
        )
        if functions:
            device.update_from_telegram({"functions": functions})
            if authoritative or existing is None:
                listed_state = True
                # The latency log measures from here, not from the device's
                # last telegram.
                device.last_update_source = "device list"
                device.last_update_received_monotonic = monotonic()
                device.last_update_dispatched_monotonic = (
                    device.last_update_received_monotonic
                )
        self._devices[device_id] = device
        if listed_state:
            self._on_listed(device, functions, position_origin)
        if deleted_at is not None:
            # Availability writes state immediately, including to automations.
            # Publish it only after the new readings have replaced the old ones.
            self._clear_deleted(device_id)
            _LOGGER.info(
                "Device %s is listed by the gateway again", log_text(device_id)
            )
        if not was_known:
            _LOGGER.info(
                "Device discovered: %s (%s) - EEPs: %s - Type: %s",
                log_text(device.friendly_id),
                log_text(device_id),
                [log_text(eep.get("eep")) for eep in device.eeps],
                device.entity_type,
            )
            self._on_discovered(device)
        else:
            self._show(device)

    def _tell_too_many(self) -> None:
        """Explain once why a further device does not appear."""
        if self._told_too_many:
            return
        self._told_too_many = True
        _LOGGER.warning(
            "OPUS gateway %s lists more than %d devices; the others are left out",
            log_eurid(self._eag_id),
            MAX_DEVICES,
        )
        self._notices.show_too_many(MAX_DEVICES)

    @callback
    def _record_last_movement_times(self, device_id: str, data: JsonObject) -> None:
        """Keep the last run durations a device list reports (diagnostics)."""
        if durations := protocol.last_vertical_movement_times(data):
            self._last_movement_times.setdefault(device_id, {}).update(durations)

    @callback
    def mark_deleted(self, data: JsonObject) -> None:
        """Make a device the gateway deleted unavailable and explain why.

        Nothing is removed: registry entries, unique IDs and entity IDs stay
        until the user deletes the device in Home Assistant. Nothing is sent
        to the gateway.
        """
        device_id = data.get("deviceId")
        if protocol.is_device_id(device_id):
            self._notices.withdraw_adoption(device_id)
        if (
            not protocol.is_device_id(device_id)
            or (device := self._devices.get(device_id)) is None
        ):
            _LOGGER.debug("Ignoring deletion of an unknown OPUS device")
            return
        known = device_id in self._deleted
        self._drop_requests(device_id)
        self._deleted[device_id] = monotonic()
        if known:
            # Every entity of the gateway would write its state again.
            return
        _LOGGER.warning(
            "Device %s (%s) was deleted at the gateway; its entities stay "
            "unavailable until the gateway lists it again or it is deleted "
            "in Home Assistant",
            log_text(device.friendly_id),
            log_text(device_id),
        )
        self._on_deleted(device_id)
        self._notices.show_deleted(device_id, device.friendly_id)
        self._on_availability_changed()

    @callback
    def flag_missing(self, device_id: str, name: str) -> None:
        """Explain a registered device the gateway did not list at this start.

        Like a reported deletion, nothing is removed and nothing is sent: a
        list without the device is no order to delete it. The notice ends when
        the gateway lists the device again or the user deletes it in Home
        Assistant.
        """
        if device_id.upper() == self._eag_id.upper():
            # Added by an earlier version: the gateway is no device of its own.
            return
        if device_id in self._devices or device_id in self._deleted:
            return
        _LOGGER.warning(
            "Device %s (%s) is no longer listed by the gateway; it stays in "
            "Home Assistant until it is deleted there",
            log_text(name),
            log_text(device_id),
        )
        self._deleted[device_id] = monotonic()
        self._notices.show_missing(device_id, name)

    @callback
    def _clear_deleted(self, device_id: str) -> None:
        """Forget a deletion report and its notice."""
        if self._deleted.pop(device_id, None) is None:
            return
        self._notices.clear_deleted(device_id)
        self._on_availability_changed()

    def _is_registered(self, device_id: str) -> bool:
        """Return whether Home Assistant already has this child device."""
        return (
            self._config_entry_id is not None
            and dr.async_get(self._hass).async_get_device_by_identifier(
                (DOMAIN, f"{self._eag_id}_{device_id}"), self._config_entry_id
            )
            is not None
        )

    @callback
    def lookup_unknown(self, device_id: str) -> None:
        """Fetch a device that reported before it appeared in a device list."""
        now = monotonic()
        last = self._unknown.get(device_id)
        if last is not None and now - last < UNKNOWN_DEVICE_RETRY_SECONDS:
            return
        if (
            self._lookup_count
            >= UNKNOWN_DEVICE_LOOKUPS + UNKNOWN_DEVICE_LOOKUPS_WAITING
        ):
            return
        if len(self._unknown) >= UNKNOWN_DEVICE_LIMIT:
            # Senders the gateway does not know (devices of neighbours) never
            # leave this table on their own: keep the most recent ones.
            del self._unknown[min(self._unknown, key=self._unknown.__getitem__)]
        self._unknown[device_id] = now
        self._lookup_count += 1
        self._create_task(
            self._async_lookup_in_turn(device_id), "device lookup"
        ).add_done_callback(self._lookup_done)

    @callback
    def _lookup_done(self, _task: asyncio.Task[None]) -> None:
        self._lookup_count -= 1

    async def _async_lookup_in_turn(self, device_id: str) -> None:
        async with self._lookups:
            # A list may have named it while this one waited.
            if device_id not in self._devices:
                await self._async_lookup(device_id)

    async def _async_lookup(self, device_id: str) -> None:
        requested_at = monotonic()
        generation = self._generations.get(device_id, 0)
        try:
            document = await self._client.async_get(
                OpusGatewayClient.device_path(device_id)
            )
        except OpusApiError as err:
            # It can be another gateway, whose address is its factory password.
            _LOGGER.debug(
                "OPUS device …%s is not known to the gateway (%s)",
                device_id[-4:],
                type(err).__name__,
            )
            return
        if (
            self._closed
            or device_id in self._devices
            or generation != self._generations.get(device_id, 0)
        ):
            return
        if (data := as_object(document.get("device"))) is not None:
            self.apply_device(data, authoritative=True, requested_at=requested_at)

    @staticmethod
    def _take_unlock_answer(
        device: EnOceanDevice, data: JsonObject, requested_at: float
    ) -> None:
        """Apply the answer stored for a handle, unless it changed since then.

        The handle asks for it at its next use, so no telegram reports a change.
        """
        if not device.has_autolock:
            return
        channel = device.get_or_create_channel(DEFAULT_CHANNEL)
        if channel.unlock_allowed_at >= requested_at:
            return
        for function in protocol.device_state_functions(data):
            if function.get("key") == KEY_UNLOCK and function.get("value") in (
                UNLOCK_ALLOWED,
                UNLOCK_NOT_ALLOWED,
            ):
                channel.set_unlock_allowed(function["value"] == UNLOCK_ALLOWED)

    @callback
    def read_unlock_answer(self, device_id: str) -> None:
        """Read which answer the gateway stores for a handle (no radio)."""
        if not self._closed:
            self._create_task(
                self._async_read_unlock_answer(device_id), "stored answer"
            )

    async def _async_read_unlock_answer(self, device_id: str) -> None:
        requested_at = monotonic()
        try:
            document = await self._client.async_get(
                OpusGatewayClient.device_path(device_id)
            )
        except OpusApiError as err:
            _LOGGER.debug(
                "The stored answer for OPUS device %s could not be read (%s)",
                device_id,
                type(err).__name__,
            )
            return
        device = self._devices.get(device_id)
        data = as_object(document.get("device"))
        if self._closed or device is None or data is None:
            return
        self._take_unlock_answer(device, data, requested_at)
        self._show(device)

    def _create_task(
        self, coroutine: Coroutine[object, object, None], name: str
    ) -> asyncio.Task[None]:
        """Own every background operation until unload."""
        task = self._hass.async_create_background_task(
            coroutine, f"{DOMAIN} {log_eurid(self._eag_id)} {name}"
        )
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task
