"""Guide through setting up a new actuator, step by step.

Learn in, name and room, settings, reception, backup. Only the first step has to
come first. What is still open is kept in a file of Home Assistant, so the page
can be closed and any other step done later.

Nothing is taken over unasked: the learn mode of the gateway only finds devices.
Settings are written like settings that are copied, see ``settings_copy.py``.
"""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from statistics import median_low
from time import monotonic
from typing import Any, NotRequired, TypedDict

from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.event import async_call_later
from homeassistant.util import dt as dt_util

from ..api import OpusApiError
from ..const import CONF_EAG_ID, DOMAIN, EEP_MAPPINGS, SIGNAL_GOOD_DBM
from ..coordinator import (
    LEARN_MODE_DURATION,
    RECEIVE_MODE_PATH,
    SIGNAL_DEVICE_STATE_UPDATE,
    OpusGreenNetCoordinator,
    certainly_refused,
)
from ..listeners import async_listen_while_set_up
from ..protocol import learn_mode_supported
from ..stores import Store
from ..write_access import setting_writes_allowed
from .errors import JobError, async_error_text, sendable
from .gateway_engine import (
    GatewayError,
    as_text,
    first_eep,
    is_actuator,
)
from .manager import BackupManager, _masked
from .saved_device import (
    async_places,
    async_present_devices,
    name_text,
    parameter_units,
    parameter_values,
)
from .settings_copy import CopyDevice, copy_devices, copyable, device_type
from .settings_templates import choices, editable_settings
from .texts import tr

_LOGGER = logging.getLogger(__name__)

STEPS = ("name", "settings", "reception", "backup")
# REST API 5.4; the gateway compares names without upper and lower case.
FRIENDLY_ID = re.compile(r"[A-Za-z0-9_-]{1,60}")
MAX_NAME = 100
# Actuators: they answer when they are asked for their state.
ACTUATOR_EEPS = ("D2-01-", "D2-05-")
QUESTIONS = 3
QUESTION_PAUSE = 1.0
# How long the answer of a device can follow the one of the gateway.
ANSWER_SECONDS = 3.0
# From here on reads by radio failed on a real installation, so sooner than what
# the sensor for the signal quality calls poor.
WEAK_DBM = -82
# The gateway lists what it was told only a moment later.
LOOK_AGAIN_SECONDS = 2.0
# Given to the gateway to end learn mode itself, before it is looked after.
LEARN_GRACE_SECONDS = 2.0


class Reception(TypedDict):
    """How well the gateway hears a device."""

    rating: str
    dbm: int | None
    answered: int
    asked: int
    at: str


class HomePlace(TypedDict):
    """Name and room a device gets as soon as Home Assistant has it."""

    name: str | None
    area_id: str | None
    # "No room" was chosen; without it a missing area keeps the present one.
    no_area: NotRequired[bool]
    # The name at the gateway; missing if it is not known for sure.
    gateway_name: NotRequired[str | None]


class SetupRecord(TypedDict):
    """A device that is being set up, and what is done."""

    raw_id: str
    started: str
    done: dict[str, str]
    reception: NotRequired[Reception]
    home: NotRequired[HomePlace]
    # Only kept until Home Assistant has the device and ``home`` is given to it.
    finished: NotRequired[bool]


@dataclass(frozen=True)
class _Read:
    """The settings of a device, as they were read to be changed by hand."""

    type: str
    eep: str | None
    parameters: dict[str, Any]
    units: dict[str, str]


def rate(dbm: int | None, answered: int, asked: int) -> str:
    """Put reception into one word for the page."""
    if not answered:
        return "none"
    if answered < asked or (dbm is not None and dbm <= WEAK_DBM):
        return "weak"
    if dbm is None:
        return "unknown"
    return "good" if dbm > SIGNAL_GOOD_DBM else "fair"


def _now() -> str:
    return dt_util.utcnow().isoformat(timespec="seconds")


def _dbm(value: Any) -> int | None:
    """Return a signal strength; the gateway sends 0 if there is none."""
    return value if type(value) is int and value < 0 else None


class DeviceSetup:
    """The assistant for new devices, for all gateways."""

    def __init__(self, hass: HomeAssistant, manager: BackupManager) -> None:
        """Prepare the file; it is read when it is needed first."""
        self.hass = hass
        self._manager = manager
        self._store: Store[dict[str, dict[str, SetupRecord]]] = Store(
            hass, 1, f"{DOMAIN}.device_setups"
        )
        self._data: dict[str, dict[str, SetupRecord]] | None = None
        # What each gateway knew before learn mode was started here.
        self._known: dict[str, set[str]] = {}
        # What had come by the end of it. A device from later came another way.
        self._came: dict[str, set[str]] = {}
        self._learn_end: dict[str, CALLBACK_TYPE] = {}
        # Starting, ending and looking after it: one at a time.
        self._learning = asyncio.Lock()
        self._reads: dict[tuple[str, str], _Read] = {}
        self._taking = asyncio.Lock()
        # The last job whose result was taken over.
        self._settled: str | None = None
        self._stop_listening: CALLBACK_TYPE | None = None
        async_listen_while_set_up(
            hass,
            lambda: hass.bus.async_listen(
                dr.EVENT_DEVICE_REGISTRY_UPDATED, self._device_added
            ),
        )

    # -- the file --------------------------------------------------------------

    async def _async_load(self) -> dict[str, dict[str, SetupRecord]]:
        if self._data is None:
            try:
                loaded = await self._store.async_load() or {}
            except HomeAssistantError as err:
                # Only reminders: the page has to work without them.
                _LOGGER.warning("The list of devices to set up is unreadable: %s", err)
                loaded = {}
            # Two callers can have waited for the file.
            if self._data is None:
                self._data = loaded
        return self._data

    async def _async_save(self) -> None:
        data = await self._async_load()
        known = {e.entry_id for e in self.hass.config_entries.async_entries(DOMAIN)}
        for entry_id in list(data):
            if not data[entry_id] or entry_id not in known:
                del data[entry_id]
        await self._store.async_save(data)

    async def _async_record(self, entry_id: str, key: str) -> SetupRecord:
        record = (await self._async_load()).get(entry_id, {}).get(key.upper())
        if record is None or record.get("finished"):
            raise JobError(tr("This device is not being set up any more."))
        return record

    async def _async_open(self, entry_id: str) -> dict[str, SetupRecord]:
        """Return the devices the page still shows."""
        records = (await self._async_load()).get(entry_id, {})
        return {k: r for k, r in records.items() if not r.get("finished")}

    async def async_count(self) -> int:
        """Return how many devices are still being set up."""
        await self._async_load()
        return sum(
            [
                len(await self._async_open(entry.entry_id))
                for entry in self.hass.config_entries.async_entries(DOMAIN)
            ]
        )

    async def _async_done(self, entry_id: str, key: str, step: str) -> None:
        record = (await self._async_load()).get(entry_id, {}).get(key)
        if record is not None:
            record["done"][step] = _now()
            await self._async_save()

    # -- what the page shows ---------------------------------------------------

    async def _async_present(
        self, coordinator: OpusGreenNetCoordinator
    ) -> dict[str, dict[str, Any]]:
        """Return the devices the gateway lists now (no radio), without itself."""
        try:
            present = await async_present_devices(coordinator)
        except OpusApiError as err:
            text = await async_error_text(self.hass, coordinator, err)
            raise JobError(text) from err
        except GatewayError as err:
            raise JobError(str(err)) from err
        present.pop(coordinator.eag_id.upper(), None)
        return present

    async def async_state(self, entry_id: str) -> dict[str, Any]:
        """Return learn mode, what was found and what is being set up."""
        coordinator = self._manager._coordinator(entry_id)
        await self._async_settle()
        present = await self._async_present(coordinator)
        await self._async_places(entry_id)
        records = await self._async_open(entry_id)
        places = async_places(self.hass, entry_id)
        devices = copy_devices(present, places)
        came = self._found(entry_id, present)
        ends_at = coordinator.learn_mode_ends_at
        found = []
        others = []
        for key, device in present.items():
            if key in records:
                continue
            waiting = device.get("operable") is False
            shown = self._shown(key, device, devices.get(key), places)
            if waiting or key in came:
                found.append(shown | {"waiting": waiting})
            elif shown["actuator"]:
                others.append(shown)
        state = {
            "entry_id": entry_id,
            "learning": max(0, round((ends_at - dt_util.utcnow()).total_seconds()))
            if ends_at is not None
            else None,
            "learn_supported": learn_mode_supported(
                coordinator.gateway_info.get("version")
            ),
            "found": sorted(found, key=lambda d: (not d["waiting"], d["name"])),
            "others": sorted(others, key=lambda d: d["name"].casefold()),
            "setups": [
                self._shown_record(
                    key,
                    record,
                    self._shown(key, present[key], devices.get(key), places)
                    | {"waiting": present[key].get("operable") is False}
                    if key in present
                    else None,
                )
                for key, record in records.items()
            ],
            "names": sorted(
                name.casefold()
                for device in present.values()
                if (name := name_text(device.get("friendlyId")))
            ),
            "areas": sorted(
                (
                    {"id": area.id, "name": area.name}
                    for area in ar.async_get(self.hass).async_list_areas()
                ),
                key=lambda area: area["name"].casefold(),
            ),
        }
        return sendable(_masked(state, self._manager._mask(coordinator, None)))

    @staticmethod
    def _shown(
        key: str,
        device: Mapping[str, Any],
        actuator: CopyDevice | None,
        places: Mapping[str, tuple[str | None, str | None]],
    ) -> dict[str, Any]:
        eep = first_eep(device)
        gateway_name = name_text(device.get("friendlyId"))
        here, area = places.get(key, (None, None))
        return {
            "id": key,
            "name": here or gateway_name or key,
            "gateway_name": gateway_name,
            "area": area,
            "type": device_type(device, eep),
            "eep": eep,
            "kind": EEP_MAPPINGS.get(eep or "", (None,))[0],
            "product": as_text(device.get("physicalDevice")),
            "manufacturer": as_text(device.get("manufacturer")),
            "dbm": _dbm(device.get("dbm")),
            "first_seen": as_text(device.get("firstSeen")),
            "actuator": is_actuator(dict(device))
            or (eep or "").upper().startswith(ACTUATOR_EEPS),
            # The gateway has read its settings, so they can be written.
            "readable": actuator is not None,
            "read_only": device.get("readOnly") is True,
            "in_home": key in places,
        }

    def _shown_record(
        self, key: str, record: SetupRecord, shown: dict[str, Any] | None
    ) -> dict[str, Any]:
        # What was typed in, until Home Assistant has the device.
        home: dict[str, Any] = {}
        if "home" in record:
            area = ar.async_get(self.hass).async_get_area(
                record["home"]["area_id"] or ""
            )
            home = {
                "name": record["home"]["name"] or key,
                "area": area.name if area else None,
            }
        return {
            "id": key,
            "name": key,
            **(shown or {}),
            **home,
            "missing": shown is None,
            "started": record["started"],
            "done": [step for step in STEPS if step in record["done"]],
            "reception": record.get("reception"),
        }

    # -- learn in --------------------------------------------------------------

    def _require_writes(self, entry_id: str) -> None:
        entry = self.hass.config_entries.async_get_entry(entry_id)
        if entry is None or not setting_writes_allowed(entry):
            raise JobError(
                tr(
                    "Write access to devices is off. Turn it on under "
                    "Settings > Devices & services > Opus GreenNet Bridge > "
                    "Configure > Write access to device settings."
                )
            )

    def _found(self, entry_id: str, present: Mapping[str, Any]) -> set[str]:
        """Return what came in learn mode, also in an earlier round."""
        came = self._came.get(entry_id, set()) & present.keys()
        if (known := self._known.get(entry_id)) is not None:
            came |= present.keys() - known
        return came

    async def async_learn(self, entry_id: str, *, active: bool) -> None:
        """Start or end the learn mode of the gateway.

        The gateway ends it after three minutes. Whether it did is looked after
        here and not by the page, which may be closed by then.
        """
        async with self._learning:
            coordinator = self._manager._coordinator(entry_id)
            # What was started here can be ended also without write access.
            ours = not active and entry_id in self._learn_end
            if not ours:
                self._require_writes(entry_id)
            before = (self._known.get(entry_id), self._came.get(entry_id))
            if active and (
                coordinator.learn_mode_ends_at is None or entry_id not in self._known
            ):
                present = await self._async_present(coordinator)
                self._came[entry_id] = self._found(entry_id, present)
                # What is listed later and not here is new.
                self._known[entry_id] = set(present)
            started = active
            try:
                await coordinator.async_set_learn_mode(active, clean_up=ours)
            except HomeAssistantError as err:
                # One that somebody else starts later is not ours to end.
                # Nothing was sent if write access was turned off just before.
                refused = isinstance(err, ServiceValidationError) or certainly_refused(
                    err
                )
                started = active and not refused
                if active and not started:
                    # What is listed from now on did not come in learn mode.
                    self._restore_found(entry_id, *before)
                raise JobError(
                    await async_error_text(self.hass, coordinator, err)
                ) from err
            else:
                if not active:
                    if cancel := self._learn_end.pop(entry_id, None):
                        # Learn mode that is started elsewhere now is not ours to end.
                        cancel()
                    await self._async_note_found(entry_id, coordinator)
            finally:
                if started:
                    # Also if the answer is lost: the gateway may have started it.
                    self._watch_learn_end(entry_id)

    @callback
    def _restore_found(
        self, entry_id: str, known: set[str] | None, came: set[str] | None
    ) -> None:
        for found, value in ((self._known, known), (self._came, came)):
            if value is None:
                found.pop(entry_id, None)
            else:
                found[entry_id] = value

    async def _async_note_found(
        self, entry_id: str, coordinator: OpusGreenNetCoordinator
    ) -> None:
        """Learn mode is over: keep what came with it, and only that."""
        if entry_id not in self._known:
            return
        try:
            present = await self._async_present(coordinator)
        except JobError as err:
            _LOGGER.debug("What learn mode has found is not settled: %s", err)
            # Else a device from much later would count as found.
            self._watch_learn_end(entry_id)
            return
        self._came[entry_id] = self._found(entry_id, present)
        self._known.pop(entry_id, None)

    @callback
    def _watch_learn_end(self, entry_id: str, ends_at: datetime | None = None) -> None:
        if cancel := self._learn_end.pop(entry_id, None):
            cancel()

        async def ended(_: Any) -> None:
            self._learn_end.pop(entry_id, None)
            async with self._learning:
                if entry_id not in self._learn_end:
                    await self._async_learn_ended(entry_id)

        left = LEARN_MODE_DURATION.total_seconds()
        if ends_at is not None:
            left = max(0.0, (ends_at - dt_util.utcnow()).total_seconds())
        self._learn_end[entry_id] = async_call_later(
            self.hass, left + LEARN_GRACE_SECONDS, ended
        )

    async def _async_learn_ended(self, entry_id: str) -> None:
        """Look whether the gateway has ended learn mode, and end it if not."""
        try:
            # The entry can have been reloaded since learn mode was started.
            coordinator = self._manager._coordinator(entry_id)
        except JobError:
            self._known.pop(entry_id, None)
            return
        try:
            learning = (
                coordinator.learn_mode_ends_at is None
                and (await coordinator.client.async_get(RECEIVE_MODE_PATH)).get(
                    "receiveMode"
                )
                == "learnMode"
            )
            if (ends_at := coordinator.learn_mode_ends_at) is not None:
                # Started once more elsewhere, maybe just now: that one ends later.
                self._watch_learn_end(entry_id, ends_at)
                return
            if learning:
                await coordinator.async_set_learn_mode(False, clean_up=True)
        except (HomeAssistantError, OpusApiError) as err:
            _LOGGER.warning(
                "Whether learn mode has ended is unknown: %s",
                coordinator.mask_gateway_identifiers(str(err)),
            )
        await self._async_note_found(entry_id, coordinator)

    # -- name and room ---------------------------------------------------------

    async def async_take(
        self,
        entry_id: str,
        key: str,
        *,
        gateway_name: str | None = None,
        name: str | None = None,
        area_id: str | None = None,
        new_area: str | None = None,
        no_area: bool = False,
    ) -> str | None:
        """Take over a device the user has chosen, or name one that is there.

        Without ``gateway_name`` the step is left for later: a found device then
        keeps the name the gateway gave it. Returns a note for the user, if any.
        """
        coordinator = self._manager._coordinator(entry_id)
        key = key.upper()
        name = " ".join((name or "").split())[:MAX_NAME] or None
        new_area = " ".join((new_area or "").split())[:MAX_NAME] or None
        if gateway_name is not None and FRIENDLY_ID.fullmatch(gateway_name) is None:
            raise JobError(
                tr(
                    "The name for the gateway can have up to 60 letters without "
                    "accents, digits, “-” and “_”."
                )
            )
        if area_id and ar.async_get(self.hass).async_get_area(area_id) is None:
            raise JobError(tr("This area no longer exists."))
        # Two pages must not send the same twice.
        async with self._taking:
            present = await self._async_present(coordinator)
            if (device := present.get(key)) is None:
                raise JobError(tr("The gateway did not return the requested device."))
            waiting = device.get("operable") is False
            before = name_text(device.get("friendlyId"))
            taken = {
                other.casefold()
                for k, d in present.items()
                if k != key and (other := name_text(d.get("friendlyId")))
            }
            wanted = gateway_name
            if wanted is None and waiting:
                usable = before and FRIENDLY_ID.fullmatch(before)
                wanted = (
                    before if usable and str(before).casefold() not in taken else key
                )
            if wanted is not None and wanted.casefold() in taken:
                raise JobError(
                    tr(
                        "Another device on the gateway is already named “{name}”. "
                        "Please choose another name.",
                        name=wanted,
                    )
                )
            note = has_now = None
            named = sure = gateway_name is not None
            at_gateway = before
            if wanted is not None and (waiting or wanted != before):
                self._require_writes(entry_id)
                self._manager.raise_if_busy()
                if waiting and coordinator.learn_mode_ends_at is not None:
                    await self._async_stop_learning(entry_id)
                note, arrived = await self._async_send_name(
                    coordinator, str(device["deviceId"]), key, wanted, waiting
                )
                sure = arrived is True
                if arrived is not False:
                    at_gateway = wanted if arrived else None
                if arrived and note is None:
                    has_now = wanted
            # Wanted by the user, so the warning about changes must not report it.
            await self._manager.deviations.async_set_up(entry_id, key, has_now)
            await self._async_begin(entry_id, key, str(device["deviceId"]))
            if entry_id in self._known:
                # From now on it is no stranger, also once it is finished.
                self._known[entry_id].add(key)
            self._came.get(entry_id, set()).discard(key)
            record = await self._async_record(entry_id, key)
            if named:
                if new_area:
                    areas = ar.async_get(self.hass)
                    area = areas.async_get_area_by_name(new_area)
                    area_id = (area or areas.async_create(new_area)).id
                # Its entities may still be on their way to Home Assistant.
                record["home"] = {
                    "name": name or gateway_name,
                    "area_id": area_id,
                    "no_area": no_area and not area_id,
                    "gateway_name": at_gateway,
                }
                if sure:
                    record["done"]["name"] = _now()
                await self._async_save()
            await self._async_places(entry_id)
        return note

    async def _async_stop_learning(self, entry_id: str) -> None:
        """End learn mode before a device is taken over, so no other one comes."""
        try:
            await self.async_learn(entry_id, active=False)
        except JobError as err:
            # It ends by itself.
            _LOGGER.debug("Learn mode was not ended: %s", err)

    @staticmethod
    def _unknown_outcome() -> str:
        return tr(
            "The gateway stopped answering after the request. Whether it "
            "took it over is unknown. Wait a moment, then open “Name and "
            "room” again."
        )

    async def _async_send_name(
        self,
        coordinator: OpusGreenNetCoordinator,
        raw_id: str,
        key: str,
        wanted: str,
        waiting: bool,
    ) -> tuple[str | None, bool | None]:
        """Send once, then look at what the gateway made of it.

        Returns a note for the user, and whether the device has the name or will;
        None if that is unknown.
        """
        error: str | None = None
        refused = False
        try:
            if waiting:
                await coordinator.async_adopt_device(raw_id, wanted)
            else:
                await coordinator.async_rename_gateway_device(raw_id, wanted)
        except (HomeAssistantError, OpusApiError) as err:
            error = await async_error_text(self.hass, coordinator, err)
            refused = isinstance(err, ServiceValidationError) or (
                isinstance(err, HomeAssistantError) and certainly_refused(err)
            )

        device: dict[str, Any] = {}
        for pause in (0, LOOK_AGAIN_SECONDS):
            await asyncio.sleep(pause)
            try:
                device = (await self._async_present(coordinator)).get(key, {})
            except JobError:
                # It was sent, so the device must not be forgotten.
                return self._unknown_outcome(), None
            operable = bool(device) and device.get("operable") is not False
            named = name_text(device.get("friendlyId")) == wanted
            if operable and named:
                coordinator.async_show_listed_device(device)
                return None, True
        if waiting and operable:
            coordinator.async_show_listed_device(device)
            return tr("The device is taken over, but it kept its old name."), False
        if error is not None and not refused:
            # It may still be at it: reading in a device takes about a minute.
            return self._unknown_outcome(), None
        if error is not None:
            raise JobError(
                tr("The gateway did not take it over: {err}", err=error)
                if waiting
                else tr("The gateway did not take the name: {err}", err=error)
            )
        if waiting and device:
            return tr(
                "The gateway is still reading in the device. That takes about a "
                "minute, then it appears in Home Assistant."
            ), True
        raise JobError(
            tr("The gateway has answered, but it does not list the new name.")
        )

    async def _async_begin(self, entry_id: str, key: str, raw_id: str) -> None:
        records = (await self._async_load()).setdefault(entry_id, {})
        if key not in records:
            records[key] = {
                "raw_id": raw_id,
                "started": dt_util.utcnow().isoformat(timespec="seconds"),
                "done": {},
            }
            await self._async_save()
        elif records[key].pop("finished", False):
            await self._async_save()

    @callback
    def _device_added(self, event: Event[dr.EventDeviceRegistryUpdatedData]) -> None:
        if event.data["action"] != "create":
            return
        device = dr.async_get(self.hass).async_get(event.data["device_id"])
        for entry in self.hass.config_entries.async_entries(DOMAIN):
            entry_id = entry.entry_id
            # The file is read for it: the name can be from before a restart.
            if device is not None and device.config_entry_id == entry_id:
                self.hass.async_create_task(
                    self._async_places(entry_id), f"{DOMAIN} name of a new device"
                )

    async def _async_places(self, entry_id: str) -> None:
        """Give devices their name and room, as far as Home Assistant has them."""
        records = (await self._async_load()).get(entry_id, {})
        entry = self.hass.config_entries.async_get_entry(entry_id)
        if entry is None or not any("home" in r for r in records.values()):
            return
        registry = dr.async_get(self.hass)
        areas = ar.async_get(self.hass)
        changed = False
        for key, record in list(records.items()):
            if "home" not in record:
                continue
            found = registry.async_get_device_by_identifier(
                (DOMAIN, f"{entry.data[CONF_EAG_ID]}_{record['raw_id']}"), entry_id
            )
            if found is None:
                continue
            changed = True
            home = record.pop("home")
            name, area_id = home["name"], home["area_id"]
            # The registry gets a new name of the gateway only with the next reload.
            same = name == found.name and name == home.get("gateway_name")
            registry.async_update_device(
                found.id,
                name_by_user=None if same else name,
                area_id=area_id
                if area_id and areas.async_get_area(area_id)
                else None
                if home.get("no_area")
                else found.area_id,
            )
            if record.get("finished"):
                del records[key]
        if changed:
            await self._async_save()

    # -- settings --------------------------------------------------------------

    async def async_settings(self, entry_id: str, key: str) -> list[dict[str, Any]]:
        """Read the settings of a new device, to be changed by hand."""
        self._manager._coordinator(entry_id)
        self._manager.raise_if_busy()
        await self._async_record(entry_id, key.upper())
        return await self.async_device_settings(entry_id, key)

    async def async_device_settings(
        self, entry_id: str, key: str
    ) -> list[dict[str, Any]]:
        """Read the settings of any actuator, to be changed by hand."""
        coordinator = self._manager._coordinator(entry_id)
        self._manager.raise_if_busy()
        key = key.upper()
        self._refuse_raised(entry_id, key)
        present = await self._async_present(coordinator)
        device = self._actuator(entry_id, present, key)
        raw_id = str(present[key]["deviceId"])
        try:
            answer = await coordinator.async_read_and_show_settings(raw_id)
            catalog = await coordinator.async_get_device_parameters(raw_id)
        except (HomeAssistantError, OpusApiError) as err:
            text = await async_error_text(self.hass, coordinator, err)
            raise JobError(tr("Settings cannot be read: {err}", err=text)) from err
        parameters = copyable(parameter_values(answer))
        if not parameters:
            raise JobError(tr("This device has no settings that can be changed here."))
        units = parameter_units(answer)
        self._reads[entry_id, key] = _Read(
            device.type, device.device.eep, parameters, units
        )
        return sendable(
            editable_settings(parameters, units, choices(catalog, parameters))
        )

    def _refuse_raised(self, entry_id: str, key: str) -> None:
        """Leave a blind alone whose travel time is still that of measuring it."""
        if key in self._manager._raised_blinds(entry_id):
            raise JobError(
                tr(
                    "The travel time of this blind may still be too long from "
                    "measuring. Put the earlier values back under Calibrate a "
                    "blind first."
                )
            )

    async def async_device_check(
        self, entry_id: str, key: str, parameters: dict[str, Any]
    ) -> str:
        """Compare any actuator with own values for the settings that were read."""
        coordinator = self._manager._coordinator(entry_id)
        key = key.upper()
        self._refuse_raised(entry_id, key)
        self._actuator(entry_id, await self._async_present(coordinator), key)
        return self._check_own(entry_id, key, parameters)

    def _check_own(self, entry_id: str, key: str, parameters: dict[str, Any]) -> str:
        if (read := self._reads.get((entry_id, key))) is None:
            raise JobError(tr("Please read the settings again first."))
        self._manager._chosen(read.parameters, list(parameters))
        values = {
            # The page sends 900 where the device said 900.0.
            k: float(v)
            if isinstance(read.parameters[k], float) and type(v) is int
            else v
            for k, v in parameters.items()
        }
        return self._manager._start_settings_check(
            entry_id, [key], read.type, read.eep, values, read.units
        )

    def _actuator(
        self, entry_id: str, present: Mapping[str, dict[str, Any]], key: str
    ) -> CopyDevice:
        if key not in present:
            raise JobError(tr("The gateway did not return the requested device."))
        found = copy_devices(present, async_places(self.hass, entry_id))
        if present[key].get("operable") is False or key not in found:
            raise JobError(
                tr(
                    "The gateway has not read the settings of this device yet. Wait "
                    "about a minute, then try again."
                )
            )
        return found[key]

    async def async_check(
        self,
        entry_id: str,
        key: str,
        *,
        settings: list[str] | None = None,
        template_id: str | None = None,
        read_id: str | None = None,
        parameters: dict[str, Any] | None = None,
    ) -> str:
        """Compare the device with a template, another device or own values.

        Without any of them: with what was sent before and has not arrived.
        """
        manager = self._manager
        coordinator = manager._coordinator(entry_id)
        key = key.upper()
        await self._async_record(entry_id, key)
        self._actuator(entry_id, await self._async_present(coordinator), key)
        if template_id is not None:
            job_id = await manager.async_template_check(
                entry_id, template_id, settings or [], [key]
            )
        elif read_id is not None:
            job_id = manager.async_copy_check(read_id, settings or [], [key])
        elif parameters is not None:
            job_id = self._check_own(entry_id, key, parameters)
        else:
            job_id = await manager.async_copy_check_open(entry_id, [key])
        self._tag(entry_id, key)
        return job_id

    async def async_read(self, entry_id: str, key: str, source: str) -> str:
        """Read the actuator whose settings the new one is to get."""
        await self._async_record(entry_id, key)
        job_id = self._manager.async_copy_read(entry_id, source)
        self._tag(entry_id, key.upper())
        return job_id

    async def async_write(self, entry_id: str, key: str, check_id: str) -> str:
        """Write what the check has shown."""
        await self._async_record(entry_id, key)
        job = self._manager.job
        if (
            job is None
            or job["id"] != check_id
            or job.get("setup") != [entry_id, key.upper()]
        ):
            raise JobError(tr("Please check first, then write back."))
        job_id = self._manager.async_gateway_restore(check_id)
        self._tag(entry_id, key.upper())
        return job_id

    # -- backup ----------------------------------------------------------------

    async def async_backup(self, entry_id: str, key: str, *, radio: bool) -> str:
        """Back up the gateway with the new device."""
        await self._async_record(entry_id, key)
        job_id = self._manager.async_gateway_create(
            entry_id, await self._manager.async_backup_key(), radio=radio
        )
        self._tag(entry_id, key.upper())
        return job_id

    @callback
    def _tag(self, entry_id: str, key: str) -> None:
        """Mark the job that was just started as one of this device."""
        assert self._manager.job is not None
        self._manager.job["setup"] = [entry_id, key]
        if self._stop_listening is None:
            self._stop_listening = self._manager.async_listen(self._job_changed)
        self._job_changed()

    @callback
    def _job_changed(self) -> None:
        job = self._manager.job
        if job is None or job["state"] == "running":
            return
        if self._stop_listening is not None:
            self._stop_listening()
            self._stop_listening = None
        if job.get("setup") and job["state"] == "done":
            self.hass.async_create_task(
                self._async_settle(), f"{DOMAIN} setup step done"
            )

    async def _async_settle(self) -> None:
        """Take over what a finished job has done for a device."""
        job = self._manager.job
        if (
            job is None
            or not job.get("setup")
            or job["state"] != "done"
            or job["id"] == self._settled
        ):
            return
        self._settled = job["id"]
        entry_id, key = job["setup"]
        result = job["result"]
        if job["kind"] == "gateway_create":
            if result["outcome"] != "incomplete":
                await self._async_done(entry_id, key, "backup")
        elif job["kind"] in ("copy_check", "copy_restore"):
            if key in await self._manager.open_copies.async_get(entry_id):
                # Also something that was sent earlier and never arrived.
                record = (await self._async_load()).get(entry_id, {}).get(key)
                if record and record["done"].pop("settings", None):
                    await self._async_save()
                return
            devices = result["devices"]
            left = ["errors", "open", "manual"]
            if job["kind"] == "copy_check":
                # The device had all of it already.
                left.append("changes")
            if devices and not any(device[part] for device in devices for part in left):
                await self._async_done(entry_id, key, "settings")

    # -- reception -------------------------------------------------------------

    async def async_measure(self, entry_id: str, key: str) -> Reception:
        """Ask the device for its state a few times and note how loud it answers.

        That switches nothing. A device that is not asked keeps the strength of
        what the gateway heard last.
        """
        coordinator = self._manager._coordinator(entry_id)
        self._manager.raise_if_busy()
        key = key.upper()
        record = await self._async_record(entry_id, key)
        raw_id = record["raw_id"]
        listed = (await self._async_present(coordinator)).get(key)
        if listed is None:
            raise JobError(tr("The gateway did not return the requested device."))
        if listed.get("operable") is False:
            raise JobError(
                tr(
                    "The gateway is still reading in this device. Wait about a "
                    "minute, then try again."
                )
            )
        heard: list[int | None] = []
        asked = 0
        if (first_eep(listed) or "").upper().startswith(ACTUATOR_EEPS):
            for asked in range(1, QUESTIONS + 1):
                if asked > 1:
                    await asyncio.sleep(QUESTION_PAUSE)
                answer, dbm = await self._async_ask(coordinator, raw_id)
                if answer:
                    heard.append(dbm)
            if not coordinator.available:
                # Says nothing about the device.
                raise JobError(tr("The gateway does not answer."))
            values = [dbm for dbm in heard if dbm is not None]
            strength = median_low(values) if values else None
        else:
            strength = _dbm(listed.get("dbm"))
        reception: Reception = {
            "rating": rate(strength, len(heard) or int(not asked), asked),
            "dbm": strength,
            "answered": len(heard),
            "asked": asked,
            "at": dt_util.utcnow().isoformat(timespec="seconds"),
        }
        record["reception"] = reception
        if reception["rating"] in ("none", "unknown"):
            record["done"].pop("reception", None)
            await self._async_save()
        else:
            await self._async_done(entry_id, key, "reception")
        return reception

    async def _async_ask(
        self, coordinator: OpusGreenNetCoordinator, raw_id: str
    ) -> tuple[bool, int | None]:
        """Ask once; return whether the device was heard and how loud."""
        heard = asyncio.Event()
        started = monotonic()

        @callback
        def reported(_: Any) -> None:
            if (coordinator.telegram_received_at(raw_id) or 0) > started:
                heard.set()

        remove = async_dispatcher_connect(
            self.hass,
            f"{SIGNAL_DEVICE_STATE_UPDATE}_{coordinator.eag_id}_{raw_id}",
            reported,
        )
        try:
            await coordinator.async_query_device_status(raw_id)
            async with asyncio.timeout(ANSWER_SECONDS):
                await heard.wait()
        except (HomeAssistantError, TimeoutError) as err:
            if isinstance(err, HomeAssistantError) and certainly_refused(err):
                # The device was never asked, so this says nothing about it.
                raise JobError(
                    await async_error_text(self.hass, coordinator, err)
                ) from err
            if not heard.is_set():
                return False, None
        finally:
            remove()
        device = coordinator.get_device(raw_id)
        return True, _dbm(device.dbm) if device is not None else None

    # -- the end ---------------------------------------------------------------

    async def async_finish(self, entry_id: str, key: str) -> None:
        """Stop reminding of a device; nothing is changed on it."""
        key = key.upper()
        self._reads.pop((entry_id, key), None)
        await self._async_places(entry_id)
        records = (await self._async_load()).get(entry_id, {})
        if (record := records.get(key)) is None:
            return
        if "home" in record:
            # Its name and room are still to be given to it.
            record["finished"] = True
        else:
            del records[key]
        await self._async_save()
