"""Sensors that tell whether the installation and its backups are all right.

They are there for automations, above all for a message to a phone: see the
blueprint ``health_notification.yaml``. A check reads the device list from the
gateway's memory every 30 minutes. No radio telegram is sent.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any, Final

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.event import async_call_later, async_track_time_interval
from homeassistant.helpers.restore_state import (
    ExtraStoredData,
    RestoredExtraData,
    RestoreEntity,
)
from homeassistant.util import dt as dt_util

from . import OpusGreenNetConfigEntry
from .config_backup import DATA_MANAGER
from .config_backup.health import BackupHealth, BackupState, async_backup_health
from .config_backup.manager import SIGNAL_BACKUP_STATE, BackupManager
from .const import CONF_EAG_ID, DOMAIN
from .coordinator import SIGNAL_AVAILABILITY_UPDATE
from .system_check import async_check_gateway
from .system_check.accepted import is_accepted, signal_accepted
from .system_check.checks import Status, parse_time
from .system_check.standing import CHECK_EVERY, SETTLE, Standing, findings

_LOGGER = logging.getLogger(__name__)

# The entry is set up completely by then and the first telegrams are in.
FIRST_LOOK_SECONDS: Final = 60
OFFLINE: Final = "offline"
# With the third regular look in a row that finds out nothing: by then the last
# state may hide trouble. In time, as a changed backup makes a sensor look as well.
UNKNOWN_AFTER: Final = 2 * SETTLE


@callback
def health_sensors(
    hass: HomeAssistant, entry: OpusGreenNetConfigEntry
) -> list[SensorEntity]:
    """Return the sensors of a gateway; without the page there are no backups."""
    manager = hass.data.get(DATA_MANAGER)
    sensors: list[SensorEntity] = [OpusGreenNetSystemStateSensor(entry, manager)]
    if manager is not None:
        sensors += [
            OpusGreenNetBackupStateSensor(entry, manager),
            OpusGreenNetLastBackupSensor(entry, manager),
        ]
    return sensors


class _HealthSensor(SensorEntity):
    """A sensor of the gateway's device that looks again when something changed."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, entry: OpusGreenNetConfigEntry, key: str) -> None:
        """Initialize the sensor ``key``."""
        eag_id = entry.data[CONF_EAG_ID]
        self._entry = entry
        self._look_lock = asyncio.Lock()
        # Since when every look has found out nothing, and whether that is too long.
        self._failing_since: datetime | None = None
        self._outdated = False
        self._attr_translation_key = key
        self._attr_unique_id = f"{eag_id}_{key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, eag_id)})

    async def _async_look(self) -> None:
        """Find out what the sensor shows, and note whether that worked."""
        raise NotImplementedError

    @callback
    def _worked(self) -> None:
        self._failing_since = None
        self._outdated = False

    @callback
    def _failed(self) -> None:
        now = dt_util.utcnow()
        if self._failing_since is None:
            self._failing_since = now
        self._outdated = self._outdated or now - self._failing_since >= UNKNOWN_AFTER

    @callback
    def _log(self, text: str, **values: object) -> None:
        """Write what a look has found out to the debug log."""
        _LOGGER.debug(
            "Health sensor %s: %s%s",
            self.translation_key,
            text,
            "".join(f" {name}={value}" for name, value in values.items()),
        )

    async def _async_safely(self, look: Callable[[], Awaitable[None]]) -> None:
        async with self._look_lock:
            try:
                await look()
            except Exception:
                # The next look follows; the state stays unless that goes on.
                _LOGGER.exception("The state of the installation is not known")
                self._failed()
        self.async_write_ha_state()

    @callback
    def _start(self, look: Callable[[], Awaitable[None]]) -> None:
        # Ends with the entry, so nothing is written after a reload.
        self._entry.async_create_background_task(
            self.hass, self._async_safely(look), f"{DOMAIN} {self.translation_key}"
        )

    @callback
    def _look(self, _now: datetime | None = None) -> None:
        self._start(self._async_look)

    @callback
    def _follow(self) -> None:
        """Look again from time to time."""
        self.async_on_remove(
            async_track_time_interval(self.hass, self._look, CHECK_EVERY)
        )


class OpusGreenNetSystemStateSensor(_HealthSensor, RestoreEntity):
    """The worst that stands out on this gateway and its devices.

    What the user ticked off on the page does not count.
    """

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [Status.OK, Status.ATTENTION, Status.PROBLEM, OFFLINE]

    def __init__(
        self, entry: OpusGreenNetConfigEntry, manager: BackupManager | None
    ) -> None:
        """Initialize the sensor."""
        super().__init__(entry, "system_state")
        self._coordinator = entry.runtime_data.coordinator
        self._manager = manager
        self._devices = Standing()
        # Name and time of each unexpected change that is not confirmed yet.
        self._changes: dict[str, tuple[str, datetime]] = {}
        # The devices as the last check found them, and when that was.
        self._checked: list[dict[str, Any]] = []
        self._checked_at = dt_util.utcnow()
        # Whether anything is known at all.
        self._known = False

    @property
    def native_value(self) -> str | None:
        """Return the state; None before the first check or without any for long."""
        if not self._coordinator.available:
            return OFFLINE
        if not self._known or self._outdated:
            return None
        if self._devices.status is Status.OK and self._changes:
            return Status.ATTENTION
        return self._devices.status

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return what stands out, and since when there is something new."""
        times = [time for _, time in self._changes.values()]
        if (since := self._devices.since()) is not None:
            times.append(since)
        problem_since = self._devices.since(Status.PROBLEM)
        return {
            "devices": self._devices.names(),
            "unexpected_changes": sorted(
                {name for name, _ in self._changes.values()}, key=str.casefold
            ),
            "since": max(times).isoformat() if times else None,
            # The same for problems alone.
            "problems": self._devices.names(Status.PROBLEM),
            "problem_since": problem_since.isoformat() if problem_since else None,
            # The time of each, so that a new one does not hold up the others.
            "devices_since": self._devices.each(),
            "problems_since": self._devices.each(Status.PROBLEM),
            "changes_since": [
                {"name": name, "since": time.isoformat()}
                for name, time in sorted(
                    self._changes.values(), key=lambda change: (change[1], change[0])
                )
            ],
        }

    @property
    def extra_restore_state_data(self) -> ExtraStoredData:
        """Return what is kept over a restart."""
        return RestoredExtraData(
            {
                "known": self._known and not self._outdated,
                "devices": self._devices.as_dict(),
                "changes": {
                    key: [name, time.isoformat()]
                    for key, (name, time) in self._changes.items()
                },
            }
        )

    async def async_added_to_hass(self) -> None:
        """Take over the last state, then follow what can change it."""
        await super().async_added_to_hass()
        if (extra := await self.async_get_last_extra_data()) is not None:
            self._restore(extra.as_dict())
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                f"{SIGNAL_AVAILABILITY_UPDATE}_{self._coordinator.eag_id}",
                self.async_write_ha_state,
            )
        )
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, SIGNAL_BACKUP_STATE, self._look_at_changes
            )
        )
        self._follow()
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, signal_accepted(self._entry.entry_id), self._look_at_ticks
            )
        )
        self.async_on_remove(
            async_call_later(self.hass, FIRST_LOOK_SECONDS, self._look)
        )

    @callback
    def async_entity_id_changed(self, old_entity_id: str) -> None:
        """Keep running under the new entity ID; nothing here depends on it."""
        super().async_entity_id_changed(old_entity_id)

    def _restore(self, saved: dict[str, Any]) -> None:
        self._known = saved.get("known") is True
        self._devices.restore(saved.get("devices"))
        changes = saved.get("changes")
        for key, value in changes.items() if isinstance(changes, dict) else ():
            match value:
                case [str(name), time] if (noted := parse_time(time)) is not None:
                    self._changes[key] = (name, noted)

    @callback
    def _look_at_ticks(self) -> None:
        self._start(self._async_ticks)

    async def _async_ticks(self) -> None:
        """Apply what was ticked off to the last check; the gateway is not asked."""
        accepted = self._coordinator.accepted_findings
        if accepted is None or not self._checked:
            return
        for device in self._checked:
            known = accepted.get(device["device_id"].upper(), ())
            for finding in device["findings"]:
                finding["accepted"] = finding["acceptable"] and is_accepted(
                    finding, known
                )
        # With the time of that check: this is no second one.
        self._devices.update(findings(self._checked), self._checked_at)

    @callback
    def _look_at_changes(self) -> None:
        self._start(self._async_changes)

    async def _async_changes(self) -> None:
        """Take over the unexpected changes; the gateway is not asked."""
        if self._manager is None:
            return
        info = await self._manager.deviations.async_info()
        now = dt_util.utcnow()
        self._changes = {
            found["mark"]: (
                found["name"],
                self._changes.get(found["mark"], (None, now))[1],
            )
            for found in info["found"]
            if found["entry_id"] == self._entry.entry_id
        }

    async def _async_look(self) -> None:
        await self._async_changes()
        ticks_known = self._coordinator.accepted_findings is not None
        if not ticks_known and self._entry.state is not ConfigEntryState.LOADED:
            # They are read at the end of the setup.
            self._log("waits for the end of the setup")
            return
        result = await async_check_gateway(self.hass, self._entry)
        devices = result["devices"]
        if not isinstance(devices, list):
            # Not asked or no usable answer: that says nothing about the devices.
            self._log(
                "nothing found out",
                reason=result.get("reason"),
                failing_since=self._failing_since,
            )
            if self._coordinator.available:
                self._failed()
            else:
                # Shown as such, and the time without a connection does not count.
                self._failing_since = None
            return
        self._checked, self._checked_at = devices, dt_util.utcnow()
        # If the ticks could not be read, only what nobody can tick off counts.
        self._devices.update(
            findings(devices, ticks_known=ticks_known), self._checked_at
        )
        self._known = True
        self._worked()
        self._log(
            "looked",
            state=self.native_value,
            since=self.extra_state_attributes["since"],
            devices=len(devices),
            standing_out=len(self._devices.names()),
            unexpected_changes=len(self._changes),
            ticks_known=ticks_known,
        )


class _BackupSensor(_HealthSensor):
    """A sensor about the backups; Home Assistant keeps them, not the gateway."""

    def __init__(
        self, entry: OpusGreenNetConfigEntry, manager: BackupManager, key: str
    ) -> None:
        """Initialize the sensor ``key``."""
        super().__init__(entry, key)
        self._manager = manager

    async def _async_health(self) -> BackupHealth:
        return await async_backup_health(self._manager, self._entry.entry_id)


class OpusGreenNetBackupStateSensor(_BackupSensor, RestoreEntity):
    """Whether the backups of this gateway are all right."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [state.value for state in reversed(BackupState)]

    def __init__(self, entry: OpusGreenNetConfigEntry, manager: BackupManager) -> None:
        """Initialize the sensor."""
        super().__init__(entry, manager, "backup_state")
        self._known = False
        # Since when each thing is not all right.
        self._since: dict[BackupState, datetime] = {}

    @property
    def native_value(self) -> str | None:
        """Return the state; None before the first look or without any for long."""
        if not self._known or self._outdated:
            return None
        return next(
            (state for state in BackupState if state in self._since), BackupState.OK
        )

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return everything that is not all right, and since when."""
        return {
            "problems": {
                state.value: self._since[state].isoformat()
                for state in BackupState
                if state in self._since
            }
        }

    async def async_added_to_hass(self) -> None:
        """Take over the last state, then follow the backups."""
        await super().async_added_to_hass()
        if (last := await self.async_get_last_state()) is not None:
            self._known = last.state in self._attr_options
            # Also if the state was not known in the end: they are not new.
            problems = last.attributes.get("problems")
            for state, time in problems.items() if isinstance(problems, dict) else ():
                if state in self._attr_options and (since := parse_time(time)):
                    self._since[BackupState(state)] = since
        self.async_on_remove(
            async_dispatcher_connect(self.hass, SIGNAL_BACKUP_STATE, self._look)
        )
        self._follow()
        self._look()

    @callback
    def async_entity_id_changed(self, old_entity_id: str) -> None:
        """Keep running under the new entity ID; nothing here depends on it."""
        super().async_entity_id_changed(old_entity_id)

    async def _async_look(self) -> None:
        health = await self._async_health()
        now = dt_util.utcnow()
        # What cannot be told yet is neither solved nor new.
        shown = health.found | (health.undecided & self._since.keys())
        self._since = {state: self._since.get(state, now) for state in shown}
        self._known = True
        self._worked()
        self._log(
            "looked",
            state=self.native_value,
            found=[state.value for state in sorted(health.found)],
            undecided=[state.value for state in sorted(health.undecided)],
        )


class OpusGreenNetLastBackupSensor(_BackupSensor):
    """When the last complete backup of the gateway was made."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, entry: OpusGreenNetConfigEntry, manager: BackupManager) -> None:
        """Initialize the sensor."""
        super().__init__(entry, manager, "last_backup")
        self._health: BackupHealth | None = None

    @property
    def native_value(self) -> datetime | None:
        """Return the time; None if there is no backup or that is not known."""
        return self._health.gateway if self._health and not self._outdated else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return when the last backup of Home Assistant was made."""
        known = self._health if not self._outdated else None
        made = known.home_assistant if known else None
        return {"home_assistant": made.isoformat() if made else None}

    async def async_added_to_hass(self) -> None:
        """Follow the backups."""
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(self.hass, SIGNAL_BACKUP_STATE, self._look)
        )
        self._follow()
        self._look()

    @callback
    def async_entity_id_changed(self, old_entity_id: str) -> None:
        """Keep running under the new entity ID; nothing here depends on it."""
        super().async_entity_id_changed(old_entity_id)

    async def _async_look(self) -> None:
        self._health = await self._async_health()
        self._worked()
        self._log(
            "looked",
            gateway=self._health.gateway,
            home_assistant=self._health.home_assistant,
        )
