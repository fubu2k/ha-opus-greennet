"""Runs one backup job at a time and keeps its output for the page."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import threading
from argparse import Namespace
from collections.abc import Awaitable, Callable, Collection, Iterable, Mapping
from contextlib import suppress
from contextvars import copy_context
from copy import deepcopy
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from time import monotonic
from typing import Any, cast
from uuid import uuid4

import probatio as vol
import yaml  # type: ignore[import-untyped]
from homeassistant.auth.models import User
from homeassistant.components.blueprint.schemas import BLUEPRINT_SCHEMA
from homeassistant.components.websocket_api.connection import current_connection
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import CONF_HOST, EVENT_HOMEASSISTANT_STOP, __version__
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.util.yaml import Input

from .. import blind_times, repeater_trial
from ..api import (
    REQUEST_TIMEOUT,
    OpusApiError,
    OpusConnectionError,
)
from ..const import CONF_EAG_ID, DOMAIN
from ..coordinator import OpusGreenNetCoordinator, gateway_mask
from ..device_notes import device_notes
from ..floor_plan.store import Floor, FloorPlanError, async_floors
from ..house.store import DATA_HOUSE
from ..page_log import safe_text
from ..without_ha.outputs import async_outputs
from ..write_access import setting_writes_allowed
from . import (
    gateway_engine,
    gateway_restore,
    ha_engine,
    keys,
    replace_home,
    undo,
    undo_home,
)
from .automatic import LACKING, UPLOADS, AutomaticBackup, lacks_common_parts
from .client import InternalClient
from .copies import StorageCopies
from .deviations import DeviationWarning
from .device_csv import device_csv
from .emergency_sheet import (
    emergency_sheet,
    file_name,
    gateway_secrets,
    masked_texts,
)
from .errors import (
    ChangedMeanwhileError,
    JobError,
    async_error_text,
    left_unanswered,
    no_answer,
    sendable,
)
from .fingerprint import Fingerprint
from .gateway_engine import as_object, source_eurid
from .gateway_history import created_at
from .gateway_restore import accepts, same_value
from .health import async_backup_troubles
from .keys import MIN_PASSWORD_LENGTH, KeyStore, SealingKey
from .link_edit import (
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
from .open_parts import OpenDevices, OpenParts
from .saved_device import (
    SavedDevice,
    async_places,
    async_present_devices,
    device_labels,
    links_of,
    parameter_name,
    parameter_units,
    parameter_values,
    restore_label,
    restore_title,
    saved_devices,
    saved_values,
    setting_text,
    unknown_receivers,
)
from .settings_copy import (
    CopyDevice,
    OpenCopies,
    OpenCopy,
    Source,
    copy_devices,
    copyable,
    shown_settings,
    wanted_device,
)
from .settings_templates import (
    TemplateError,
    async_setting_templates,
    choices,
    editable_settings,
    new_template,
)
from .store import (
    AUTOMATIC,
    FOLDER,
    PARTIAL,
    SAFETY,
    BackupFileError,
    BackupKind,
    BackupStore,
    Seal,
    check_plain,
    created_time,
    describe_ha,
    encrypt,
    firmware_mark,
    other_time,
    parse_gateway_backup,
    parse_ha_backup,
    seal_ha,
    sealer,
    too_short,
)
from .texts import BAD, GOOD, LANGUAGE, WARN, tr

_LOGGER = logging.getLogger(__name__)

# Sent when the state of the backups or an unexpected change can be another one.
SIGNAL_BACKUP_STATE = f"{DOMAIN}_backup_state"
MAX_LINES = 10_000
# The longest blueprint that is read, in characters.
MAX_BLUEPRINT_TEXT = 5_000_000
# The values of a blueprint with every alias written out. Long texts count as
# several. The largest blueprints in use have a few tens of thousands.
MAX_BLUEPRINT_PARTS = 200_000
# How deep the lists and mappings of a blueprint may be nested.
MAX_BLUEPRINT_DEPTH = 200
OUTCOME_MARKS = {"successful": GOOD, "note": WARN, "incomplete": BAD}
NOTIFY_SECONDS = 0.2
# A check is only good for writing this long.
CHECK_SECONDS = 900
# What is told as it is; everything else is unexpected and only logged.
ENGINE_ERRORS = (
    JobError,
    BackupFileError,
    ha_engine.HAError,
    gateway_engine.GatewayError,
    gateway_engine.GatewayOfflineError,
)
# After these there can be a new backup to copy.
STORING_JOBS = (
    "create",
    "create_all",
    "gateway_create",
    "restore",
    "gateway_restore",
    "copy_restore",
    "link_restore",
)
# How many devices of a type are asked what the type accepts, each by radio.
CATALOG_TRIES = 2
RADIO_PATHS: dict[str, Callable[..., Awaitable[Any]]] = {
    "calendar": OpusGreenNetCoordinator.async_get_device_calendar,
    "configuration": OpusGreenNetCoordinator.async_get_device_configuration,
    "linkTables": OpusGreenNetCoordinator.async_get_device_link_tables,
    "repeaterState": OpusGreenNetCoordinator.async_get_repeater_state,
}

type JobResult = dict[str, Any]
type Say = Callable[[str], None]
# Reads what one actuator has and says what would change: its ID, the actuator if it
# can be written to, how the gateway lists it, its name and the names of all others.
type PlanOne = Callable[
    [str, CopyDevice | None, dict[str, Any], str, dict[str, str]],
    Awaitable[tuple[SavedDevice, gateway_restore.DevicePlan]],
]


type GatewayCheck = tuple[
    str,
    str,
    float,
    list[tuple[SavedDevice, gateway_restore.DevicePlan]],
    list[str],  # chosen devices that are missing on the gateway
    str,  # language of the texts in the plans
    str,  # the backup
    str | None,  # the backup whose writing is taken back as a whole
    Callable[[str], str],  # hides the IDs of the gateways
    # Encrypts the state before writing with the password of the backup, as
    # long as no password for gateway backups is set: then its keys are used.
    Seal | None,
    "Replacement | None",
    # Settings that are copied, by device; None if a backup is written back.
    dict[str, OpenCopy] | None,
]


@dataclass(frozen=True)
class Replacement:
    """What replacing a device, or taking that back, needs besides the plans.

    The first plan is that of the replacement; without it the others make no sense.
    """

    home: replace_home.HomePlan | None
    # What the page shows about it.
    shown: dict[str, Any]
    undo: bool = False


@dataclass(frozen=True)
class RestoreCheck:
    """What a check covered and what it showed."""

    job_id: str
    user_id: str
    backup_id: str
    overwrite: bool
    digest: str
    saved: dict[str, Any]  # the backup, so that writing needs no password
    time: float
    plan: tuple[Any, ...]
    language: str


class _GatewayReader:
    """Reads the gateway through the integration's own connection.

    Radio reads use the coordinator's queue, so switching a light still comes
    first while a backup runs.
    """

    def __init__(
        self, hass: HomeAssistant, coordinator: OpusGreenNetCoordinator
    ) -> None:
        self._hass = hass
        # What the gateway takes for the present time, from the device list.
        self.gateway_time: str | None = None
        self._coordinator = coordinator
        self._outages = coordinator.outages

    async def get(
        self, path: str, *, timeout: float = REQUEST_TIMEOUT, query: str = ""
    ) -> Any:
        """Read one document with one request; never writes."""
        parts = path.strip("/").split("/")
        self._raise_if_unloaded()
        try:
            if len(parts) == 3 and (read := RADIO_PATHS.get(parts[2])) is not None:
                return await read(self._coordinator, parts[1])
            return self._noted(
                path + (f"?{query}" if query else ""),
                await self._coordinator.client.async_get(
                    path + (f"?{query}" if query else ""), timeout=timeout
                ),
            )
        except Exception as err:
            self._raise_if_unloaded()
            text = await async_error_text(self._hass, self._coordinator, err)
            if await self._offline(err):
                raise gateway_engine.GatewayOfflineError(text) from err
            if left_unanswered(err):
                raise gateway_engine.GatewayNoAnswerError(text) from err
            raise gateway_engine.GatewayError(text) from err

    def _noted(self, path: str, document: Any) -> Any:
        """Keep the gateway's time from the header of the device list."""
        if path == "/devices":
            header = gateway_engine.as_object(document).get("header")
            time = gateway_engine.as_object(header).get("timestamp")
            self.gateway_time = time if isinstance(time, str) else None
        return document

    async def _offline(self, err: Exception) -> bool:
        """Tell a gateway that is gone from a device that did not answer."""
        coordinator = self._coordinator
        if not coordinator.available or coordinator.outages != self._outages:
            # Also if it is back already: it has restarted meanwhile.
            return True
        if not no_answer(err):
            return False
        # No answer in time can also be the device: ask the gateway itself.
        try:
            await coordinator.client.async_get("/system/info")
        except OpusApiError as answer:
            return isinstance(answer, OpusConnectionError)
        return False

    def _raise_if_unloaded(self) -> None:
        """End the job: every further read would fail and be left out."""
        if self._coordinator.unloaded:
            raise JobError(
                tr(
                    "The gateway was reloaded or removed in Home Assistant "
                    "meanwhile. Please start again."
                )
            )


# They load as sets and tuples, which JSON and the code here do not know.
REFUSED_TAGS = frozenset(
    f"tag:yaml.org,2002:{name}" for name in ("omap", "pairs", "set")
)


class _BlueprintLoader(getattr(yaml, "CSafeLoader", yaml.SafeLoader)):  # type: ignore[misc]
    """Reads a blueprint without following it.

    Home Assistant's own loader opens the files that ``!include`` or
    ``!secret`` name, and a blueprint can come from a backup file. What a blueprint
    never needs and what would grow without end is not read at all.
    """

    def __init__(self, text: str) -> None:
        """Start without any tag found."""
        super().__init__(text)
        # Found in the text itself: equal keys replace each other in the result.
        self.local_tags: set[str] = set()

    def get_single_node(self) -> Any:
        """Return the parsed text once it is known to stay small.

        This comes before merge keys ("<<") are written out.
        """
        root = super().get_single_node()
        if root is not None:
            self._check(root)
        return root

    def _check(self, root: Any) -> None:
        """Refuse what contains itself or is too large; note the local tags."""
        # Size and depth of each node; None while its parts are looked at.
        measured: dict[int, tuple[int, int] | None] = {}
        left = [(root, False)]
        while left:
            node, parts_known = left.pop()
            parts = _node_parts(node)
            if parts_known:
                sizes = [known for part in parts if (known := measured[id(part)])]
                size = 1 + sum(size for size, _ in sizes)
                depth = 1 + max((depth for _, depth in sizes), default=0)
                if size > MAX_BLUEPRINT_PARTS or depth > MAX_BLUEPRINT_DEPTH:
                    raise yaml.YAMLError("too large")
                measured[id(node)] = size, depth
                continue
            if id(node) in measured:
                if measured[id(node)] is None:
                    raise yaml.YAMLError("contains itself")
                continue
            if node.tag in REFUSED_TAGS:
                raise yaml.YAMLError(f"not supported: {node.tag}")
            if node.tag.startswith("!") and node.tag != "!input":
                self.local_tags.add(node.tag)
            if isinstance(node, yaml.ScalarNode):
                measured[id(node)] = 1 + len(node.value) // 50, 1
                continue
            measured[id(node)] = None
            left.append((node, True))
            left.extend((part, False) for part in parts)


def _node_parts(node: Any) -> list[Any]:
    """Return what a list or a mapping holds, keys included."""
    if isinstance(node, yaml.MappingNode):
        return [part for pair in node.value for part in pair]
    return node.value if isinstance(node, yaml.SequenceNode) else []


def _input(_: Any, node: Any) -> Input:
    return Input(node.value if isinstance(node.value, str) else "…")


def _unread(_: Any, suffix: str, node: Any) -> ha_engine.UnreadTag:
    # Lists and mappings may nest themselves many times over: name them only.
    value = node.value if isinstance(node.value, str) else "…"
    return ha_engine.UnreadTag(f"!{suffix}", value)


def _parse_blueprint(text: str) -> tuple[Any, set[str]]:
    """Return what a blueprint says and its tags that were left unread.

    One that cannot be read, or is refused, gives None.
    """
    if len(text) > MAX_BLUEPRINT_TEXT:
        return None, set()
    try:
        loader = _BlueprintLoader(text)
        try:
            return loader.get_single_data(), loader.local_tags
        finally:
            loader.dispose()
    except yaml.YAMLError, ValueError, RecursionError:
        return None, set()


_BlueprintLoader.add_constructor("!input", _input)
_BlueprintLoader.add_multi_constructor("!", _unread)


def _load_yaml(text: str) -> Any:
    """Parse the YAML of a blueprint, or return None."""
    return _parse_blueprint(text)[0]


def _yaml_tags(text: str) -> set[str]:
    """Return the tags of a blueprint that Home Assistant would follow."""
    return _parse_blueprint(text)[1]


def _load_blueprint(text: str) -> Any:
    """Parse a blueprint for a comparison, with all defaults filled in.

    Home Assistant before 2026.12 writes them into the file when it saves one.
    """
    data = _load_yaml(text)
    if not isinstance(data, dict):
        return data
    try:
        return BLUEPRINT_SCHEMA(data)
    except vol.Invalid, HomeAssistantError:
        return data


def _masked[T](value: T, mask: Callable[[str], str]) -> T:
    """Hide the gateways' IDs in every text of what the page shows."""
    # The same names and keys come up again for each device.
    known: dict[str, str] = {}

    def masked(part: Any) -> Any:
        if isinstance(part, str):
            if (text := known.get(part)) is None:
                text = known[part] = mask(part)
            return text
        if isinstance(part, dict):
            return {masked(key): masked(item) for key, item in part.items()}
        if isinstance(part, (list, tuple)):
            return [masked(item) for item in part]
        return part

    shown: T = masked(value)
    return shown


def _not_saved(err: Exception) -> JobError:
    """Say that nothing is written, because it could not be undone."""
    text = err.strerror if isinstance(err, OSError) and err.strerror else str(err)
    return JobError(
        tr(
            "The present state could not be saved, so nothing was changed: {err}",
            err=text,
        )
    )


def _say_checked(say: Say, *, encrypted: bool) -> None:
    """Say what is known about a new file, and what is not.

    ``BackupStore.write`` has compared it with what was to be written.
    """
    text = tr("Read back from the disk and checked: the content is undamaged.")
    say(f"{GOOD}{text}")
    if encrypted:
        say(tr("Not checked: whether your password opens it. That needs the password."))


def _open_lines(plan: gateway_restore.DevicePlan) -> list[str]:
    """Name for the log what stays open because it could not be read."""
    return [
        tr("Not confirmed yet: {reason}", reason=text) for text in plan.open.values()
    ]


def _say_plan(say: Say, plan: gateway_restore.DevicePlan) -> None:
    """Write what a check has found about one device to the log."""
    for line in plan.changes.values():
        say(f"  {line}")
    for line in (*plan.manual.values(), *_open_lines(plan), *plan.notes):
        say(f"  {WARN}{line}")
    for line in plan.errors:
        say(f"  {BAD}{line}")
    if not (plan.changes or plan.manual or plan.open or plan.errors):
        say(f"  {GOOD}{tr('Nothing to write')}")


def _say_home(say: Say, home: replace_home.HomePlan | None) -> None:
    """Write to the log what a check has found about the entities."""
    if home is None or not (home.kept or home.blocked or home.done):
        return
    say("Home Assistant")
    if home.ready:
        say(f"  {_kept(home)}")
        for line in home.manual:
            say(f"  {WARN}{line}")
    for line in home.blocked:
        say(f"  {BAD}{line}")
    if home.done:
        say(f"  {GOOD}{tr('The entities were already taken over.')}")


def _kept(home: replace_home.HomePlan) -> str:
    return tr(
        "{count} entity IDs stay as they are, with name, area, history and automations",
        count=len(home.kept),
    )


def _shown(
    replacement: Replacement | None, mask: Callable[[str], str]
) -> dict[str, Any]:
    """Return what the page shows about a replacement."""
    if replacement is None:
        return {"replace": None, "home": None}
    home = replacement.home.as_dict() if replacement.home else None
    return _masked({"replace": replacement.shown or None, "home": home}, mask)


def _replacement_failed() -> str:
    return tr("Left alone, because nothing could be written to the replacement.")


def _is_waiting(plan: gateway_restore.DevicePlan) -> bool:
    """Tell whether something of a plan has not arrived on the device yet."""
    return bool(plan.changes or plan.open or plan.errors)


def _confirmed(
    parameters: Mapping[str, Any], plan: gateway_restore.DevicePlan, *, written: bool
) -> list[str]:
    """Name the settings the device is known to have.

    What it does not accept is not among them: a gateway can also answer without
    its settings for once.
    """
    if not written and (plan.errors or plan.open):
        return []
    left = plan.manual if written else plan.manual | plan.changes
    return [key for key in parameters if f"parameter {key}" not in left]


def _not_stored() -> str:
    """Return what to do when a password did not reach the disk completely."""
    return tr(
        "The password could not be stored completely. Nothing is lost: "
        "try again with the same passwords."
    )


def _is_about(job: Mapping[str, Any], backup_id: str) -> bool:
    """Tell a job that worked on a backup or made it.

    The ID of a new backup is only known at the end, so it is in the result.
    """
    made = (job["result"] or {}).get("backup_id")
    return backup_id in (job["backup_id"], made)


class BackupManager:
    """Everything the page can do."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Prepare the store; nothing is written before the first backup."""
        self.hass = hass
        self.store = BackupStore(Path(hass.config.path(FOLDER)))
        self.open_parts = OpenParts(hass)
        self.open_copies = OpenCopies(hass)
        self.templates = async_setting_templates(hass)
        # What a type of device accepts, as one of them said it last, and when.
        self._catalogs: dict[str, tuple[float, dict[str, Any]]] = {}
        # The settings that were read last, to be copied or kept as a template.
        self._source: Source | None = None
        self.keys = KeyStore(hass)
        self.automatic = AutomaticBackup(self)
        self.deviations = DeviationWarning(self)
        self.copies = StorageCopies(self)
        # A new password is being given to the backups: nothing else may write.
        self._rekeying = False
        # A backup comes back from the network storage.
        self._adopting = False
        # How many uploads are being stored.
        self._importing = 0
        self.job: dict[str, Any] | None = None
        self._task: asyncio.Task[None] | None = None
        self._deleting = False
        self._listeners: set[Callable[[], None]] = set()
        self._notify_handle: asyncio.TimerHandle | None = None
        self._checked: RestoreCheck | None = None
        self._forget_checked: asyncio.TimerHandle | None = None
        # Ends a backup or restore of Home Assistant between two steps.
        self._stopping = threading.Event()
        # The last gateway check: (job ID, entry ID, time, devices with plan).
        self._gateway_check: GatewayCheck | None = None
        self._forget_check: asyncio.TimerHandle | None = None
        # The check of links that were chosen on the page.
        self._link_check: str | None = None
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, self._async_stop)

    async def async_executor[**P, T](
        self, target: Callable[P, T], *args: P.args, **kwargs: P.kwargs
    ) -> T:
        """Run blocking code in a worker thread, in the caller's language."""
        work = partial(copy_context().run, target, *args, **kwargs)
        return await self.hass.async_add_executor_job(work)

    # -- state for the page --------------------------------------------------

    @callback
    def async_listen(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Call ``listener`` when the job changes, at most every 0.2 s."""
        self._listeners.add(listener)
        return lambda: self._listeners.discard(listener)

    @callback
    def _notify(self) -> None:
        self._notify_handle = None
        for listener in list(self._listeners):
            listener()

    @callback
    def _notify_soon(self) -> None:
        if self._notify_handle is None:
            self._notify_handle = self.hass.loop.call_later(
                NOTIFY_SECONDS, self._notify
            )

    @callback
    def async_state_changed(self) -> None:
        """Let the sensors look again at the backups and at unexpected changes."""
        async_dispatcher_send(self.hass, SIGNAL_BACKUP_STATE)

    @property
    def running(self) -> bool:
        """Whether a job or deletion is in progress."""
        return self._deleting or (
            self.job is not None and self.job["state"] == "running"
        )

    @callback
    def gateways(self) -> list[dict[str, Any]]:
        """Return the gateways that are set up right now."""
        return [
            {
                "entry_id": entry.entry_id,
                "title": entry.title,
                "host": entry.data.get(CONF_HOST),
                "loaded": (loaded := entry.state is ConfigEntryState.LOADED),
                "available": loaded and entry.runtime_data.coordinator.available,
                "writes_allowed": setting_writes_allowed(entry),
                "firmware": gateway_engine.firmware_text(
                    {"systemInfo": entry.runtime_data.coordinator.gateway_info}
                )
                if loaded
                else None,
            }
            for entry in self.hass.config_entries.async_entries(
                DOMAIN, include_ignore=False, include_disabled=False
            )
        ]

    @callback
    def _open_names(self, waiting: dict[str, OpenDevices]) -> dict[str, str]:
        """Name the devices with open parts: the list only knows their IDs."""
        places = async_places(self.hass, None)
        mask = self._gateway_mask()
        ids = {
            device_id
            for entries in waiting.values()
            for devices in entries.values()
            for device_id in devices
        }
        return {
            device_id: sendable(mask(name))
            for device_id in sorted(ids)
            if (name := places.get(device_id.upper(), (None, None))[0])
        }

    async def async_info(self) -> dict[str, Any]:
        """Return everything the page shows besides the job."""
        return {
            "gateways": self.gateways(),
            "backups": (backups := await self.async_executor(self.store.describe_all)),
            "open": (
                waiting := await self.open_parts.async_all(b["id"] for b in backups)
            ),
            "open_names": self._open_names(waiting),
            "copies": _masked(
                await self.open_copies.async_shown(), self._gateway_mask()
            ),
            # None if the file cannot be read.
            "templates": await self.templates.async_shown(),
            # Whether devices of other brands have a place on the house dashboard.
            "other_brands": bool(
                (house := self.hass.data.get(DATA_HOUSE)) and house.places
            ),
            "folder": str(self.store.folder),
            "key": await self._async_key_info(),
            "min_password_length": MIN_PASSWORD_LENGTH,
            "automatic": await self.automatic.async_info(),
            "deviations": await self.deviations.async_info(),
            "storage_copies": await self.copies.async_info(),
            # The blinds whose travel time a measurement could not put back.
            "raised_times": [
                sendable(pending["name"]) for pending in self._blinds_to_put_back()
            ],
            "troubles": await async_backup_troubles(
                self, [gateway["entry_id"] for gateway in self.gateways()]
            ),
            "ha_version": __version__,
        }

    def _blinds_to_put_back(self) -> list[blind_times.measuring.Pending]:
        """Return what still has to go back, apart from the blind being measured."""
        times = blind_times.async_blind_times(self.hass)
        return [
            pending
            for pending in times.pending.values()
            if not times.measuring
            or (session := times.session) is None
            or session.entry_id != pending["entry_id"]
            or session.device_id != pending["device_id"]
        ]

    # -- jobs ----------------------------------------------------------------

    @callback
    def _start(
        self,
        kind: str,
        work: Callable[[Say], Awaitable[JobResult]],
        backup_id: str | None = None,
    ) -> str:
        self.raise_if_busy()
        job: dict[str, Any] = {
            "id": uuid4().hex,
            "kind": kind,
            "backup_id": backup_id,
            "state": "running",
            "started_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "lines": [],
            "result": None,
            "error": None,
        }
        self.job = job
        # Which administrator it was stands only in the log: the page is shared.
        asked = current_connection.get()
        _LOGGER.info(
            "OPUS backup job %s %s started by %s",
            kind,
            job["id"][:8],
            f"user {asked.user.id}" if asked else "the integration itself",
        )
        # Owned by Home Assistant, not by the browser: closing the page or
        # losing the connection does not stop a restore halfway.
        self._task = self.hass.async_create_background_task(
            self._async_run(job, work), f"{DOMAIN} backup {kind}"
        )
        self._notify_soon()
        return str(job["id"])

    def raise_if_busy(self) -> None:
        """Refuse while a job runs, a password is changed or a blind is measured."""
        if self.running or self._rekeying or self._adopting:
            raise JobError(
                tr("Something is already running. Wait until it has finished.")
            )
        self._raise_if_measuring()

    def _raise_if_measuring(self) -> None:
        """Refuse while a blind is measured.

        Its stored times are raised for that. A backup would keep them, a copy of
        its settings would hand them on.
        """
        times = self.hass.data.get(blind_times.DATA_BLIND_TIMES)
        if times is not None and times.measuring:
            raise JobError(
                tr("A blind is being measured. Finish or cancel that first.")
            )

    def _raised_blinds(self, entry_id: str) -> dict[str, str]:
        """Return the blinds whose earlier times could not be put back."""
        times = self.hass.data.get(blind_times.DATA_BLIND_TIMES)
        return {} if times is None else times.not_put_back(entry_id)

    def _raised_times(self, entry_id: str, before: Mapping[str, str]) -> str | None:
        """Say which times in a backup are too long; None if there are none.

        ``before`` are the blinds whose times were too long when reading began.
        """
        if not (blinds := {**before, **self._raised_blinds(entry_id)}):
            return None
        return tr(
            "The travel time of these blinds may still be too long from measuring, "
            "and the backup keeps it that way: {names}. Put the earlier values back "
            "under Calibrate a blind, then make a new backup.",
            names=", ".join(sorted(blinds.values(), key=str.casefold)),
        )

    async def _async_run(
        self, job: dict[str, Any], work: Callable[[Say], Awaitable[JobResult]]
    ) -> None:
        # Named by a device, by the gateway or by an error: on the page it is
        # copied and shared.
        mask = self._gateway_mask()

        def say(text: str) -> None:
            lines: list[str] = job["lines"]
            new = mask(sendable(text)).split("\n")
            for line in new:
                if line.strip():
                    self._log_job(job, line)
            if len(lines) < MAX_LINES:
                lines.extend(new)
                if len(lines) >= MAX_LINES:
                    del lines[MAX_LINES:]
                    lines.append(
                        WARN
                        + tr("The log is too long. What came after this is missing.")
                    )
            self._notify_soon()

        started = monotonic()
        self._log_job(job, "started")
        try:
            job["result"] = sendable(await work(say))
            job["state"] = "done"
        except ENGINE_ERRORS as err:
            job["error"] = mask(sendable(str(err)))
            job["state"] = "failed"
        except Exception:
            _LOGGER.exception("Backup job %s failed", job["kind"])
            job["error"] = tr(
                "Unexpected error, see the Home Assistant log for details."
            )
            job["state"] = "failed"
        finally:
            if job["state"] == "running":
                job["state"] = "failed"
                job["error"] = tr("The job was cancelled.")
            self._log_job(
                job,
                f"{job['state']} after {monotonic() - started:.1f} s, "
                f"error: {job['error'] or 'none'}",
            )
            self._notify_soon()
            if job["kind"] in STORING_JOBS:
                # Also after a failure: the state before writing can be stored.
                self.copies.async_soon()
                self.async_state_changed()

    def _log_job(self, job: dict[str, Any], text: str) -> None:
        """Write a line of a job to the debug log, as the page shows it."""
        if _LOGGER.isEnabledFor(logging.DEBUG):
            _LOGGER.debug(
                "OPUS backup job %s %s: %s",
                job["kind"],
                job["id"][:8],
                safe_text(self.hass, text),
            )

    async def _async_engine[T](self, say: Say, work: Callable[[], Awaitable[T]]) -> T:
        """Run engine code in a worker thread with its own event loop.

        The engine compares every entity with every automation; on Home
        Assistant's own loop that would hold up everything else.
        """
        loop = self.hass.loop

        async def run() -> T:
            ha_engine.OUTPUT.set(lambda text: _hand_over(loop, say, text))
            return await work()

        return await self.async_executor(lambda: asyncio.run(run()))

    def _ha_mask(self, backup: dict[str, Any] | None = None) -> Callable[[str], str]:
        """Return what hides the gateways' IDs in texts about Home Assistant.

        Older versions named entities after the whole ID. It is hidden in what is
        shown only, never in what is saved, compared or written.
        """
        ids = ha_engine.gateway_ids(backup or {})
        for entry in self.hass.config_entries.async_entries(DOMAIN):
            ids.add(entry.data.get(CONF_EAG_ID) or "")
        return gateway_mask(*ids)

    async def _async_load(
        self, backup_id: str, password: str | None = None
    ) -> tuple[dict[str, Any], str]:
        def load() -> tuple[dict[str, Any], str]:
            data = self.store.read(backup_id)
            return parse_ha_backup(data, password), hashlib.sha256(data).hexdigest()

        return await self.async_executor(load)

    async def _async_ha_seal(self) -> Seal:
        """Return what encrypts a Home Assistant backup.

        Without a password for backups it stays plain, as it always was. A key that
        cannot be read is an error: the backup must not turn out plain unnoticed.
        """
        if (sealing := await self._async_key()) is None:
            return bytes
        return partial(seal_ha, sealing=sealing)

    @callback
    def _async_hold(self, *check: Any) -> None:
        """Keep a check of the gateway only as long as it can be written.

        It holds the key that encrypts the state before writing, which was derived
        from the password. Without a check, the last one is forgotten.
        """
        if self._forget_check is not None:
            self._forget_check.cancel()
            self._forget_check = None
        self._gateway_check = cast(GatewayCheck, check) if check else None
        if check:
            self._forget_check = self.hass.loop.call_later(
                CHECK_SECONDS, self._async_hold
            )

    @callback
    def _async_hold_restore(self, check: RestoreCheck | None = None) -> None:
        """Keep a check of a restore as long: it holds the opened backup."""
        if self._forget_checked is not None:
            self._forget_checked.cancel()
            self._forget_checked = None
        self._checked = check
        if check is not None:
            self._forget_checked = self.hass.loop.call_later(
                CHECK_SECONDS, self._async_hold_restore
            )

    @callback
    def _async_stop(self, _: Event) -> None:
        self._stopping.set()
        self._async_hold()
        self._async_hold_restore()
        self.copies.async_shutdown()

    async def _async_keep(
        self,
        say: Say,
        kind: BackupKind,
        document: dict[str, Any],
        *,
        mark: str = "",
        seal: Seal = bytes,
        undoable: bool = True,
    ) -> str:
        """Save the state before something is written; without it nothing is.

        ``undoable`` is off if an undo cannot take all of it back.
        """

        def save() -> str:
            data = json.dumps(document, ensure_ascii=False).encode(errors="replace")
            check_plain(kind, data)
            sealed = seal(data)
            backup_id = self.store.write(kind, sealed, mark=mark + SAFETY)
            if self.store.read(backup_id) != sealed:
                raise BackupFileError(tr("The backup cannot be read."))
            return backup_id

        try:
            backup_id = await self.async_executor(save)
        except (BackupFileError, OSError) as err:
            raise _not_saved(err) from err
        if undoable:
            text = tr("The present state is saved, so this can be undone.")
        else:
            text = tr("The present state is saved.")
        say(f"{GOOD}{text}")
        return backup_id

    async def _async_home(
        self, client: Any, failed: set[str] | None = None
    ) -> dict[str, Any]:
        """Read all of Home Assistant that a restore can change.

        What is there but cannot be read is added to ``failed``.
        """
        failed = set() if failed is None else failed
        args = self._engine_args(
            everything=True, skip=[], failed=failed, other_brands=True
        )
        backup = await self._async_engine(
            lambda _: None, lambda: ha_engine.build_backup(client, args, verbose=False)
        )
        if backup is None:
            raise JobError(tr("No OPUS gateway is set up."))
        return backup

    async def _async_narrow(
        self, client: Any, undo_id: str, before: dict[str, Any], seal: Seal, say: Say
    ) -> None:
        """Leave only what the restore has changed in the state before it."""
        try:
            failed: set[str] = set()
            after = await self._async_home(client, failed)
            if failed - set(before[undo_home.KEY]["unread"]):
                # What is missing there would count as changed. What could not be
                # read before either is not part of the state from before.
                raise JobError(", ".join(sorted(failed)))
            if silent := undo_home.unanswered(before, after):
                raise JobError(", ".join(silent))

            def save() -> None:
                kept = undo_home.narrow(before, after)
                data = json.dumps(kept, ensure_ascii=False).encode(errors="replace")
                self.store.replace(undo_id, seal(data))

            await self.async_executor(save)
        except (JobError, BackupFileError, ha_engine.HAError, OSError) as err:
            # The whole state before is still there, and just as good.
            _LOGGER.debug("The state before a restore stays whole: %s", err)
            text = tr("What the restore has changed could not be determined.")
            say(f"{WARN}{text}")

    async def _async_settle(
        self,
        undo_id: str,
        before: dict[str, Any],
        plans: list[gateway_restore.DevicePlan],
        seal: Seal,
        say: Say,
        *,
        moved: bool = False,
    ) -> str | None:
        """Bring the state before writing in line with what was sent.

        ``moved`` tells whether entities were taken over in Home Assistant.
        """
        if not moved:
            before[undo.KEY].pop(undo.HOME, None)
        if moved or any(plan.sent for plan in plans):
            await self._async_narrow_gateway(undo_id, before, plans, seal, say)
            return undo_id
        # Nothing has left, so there is nothing to undo.
        with suppress(BackupFileError, OSError):
            await self.async_executor(self.store.delete, undo_id)
        return None

    async def _async_narrow_gateway(
        self,
        undo_id: str,
        before: dict[str, Any],
        plans: list[gateway_restore.DevicePlan],
        seal: Seal,
        say: Say,
    ) -> None:
        """Leave only what was sent to the gateway in the state before it."""

        def save() -> None:
            kept = undo.narrow(before, plans)
            data = json.dumps(kept, ensure_ascii=False).encode(errors="replace")
            self.store.replace(undo_id, seal(data))

        try:
            await self.async_executor(save)
        except (BackupFileError, OSError) as err:
            # The whole state before is still there: rather too much than nothing.
            _LOGGER.debug("The state before writing back stays whole: %s", err)
            text = tr(
                "The backup from before writing also holds what was not written "
                "in the end."
            )
            say(f"{WARN}{text}")

    def _engine_args(self, **values: Any) -> Namespace:
        return Namespace(
            integration=DOMAIN,
            config_dir=self.hass.config.config_dir,
            load_yaml=_load_yaml,
            yaml_tags=_yaml_tags,
            load_blueprint=_load_blueprint,
            **values,
        )

    @callback
    def async_create(
        self,
        user: User,
        *,
        everything: bool,
        skip: list[str] | None = None,
        other_brands: bool = False,
    ) -> str:
        """Back up what Home Assistant keeps around the gateways."""
        return self._start(
            "create",
            self._ha_work(
                user, everything=everything, skip=skip, other_brands=other_brands
            ),
        )

    @callback
    def async_create_all(
        self,
        user: User,
        key: SealingKey,
        *,
        everything: bool,
        skip: list[str],
        other_brands: bool = False,
    ) -> str:
        """Back up Home Assistant and then every gateway, without radio requests.

        What fails does not keep the rest from being saved; the result names it.
        """
        entries = self.hass.config_entries.async_entries(
            DOMAIN, include_ignore=False, include_disabled=False
        )
        ha_work = self._ha_work(
            user, everything=everything, skip=skip, other_brands=other_brands
        )

        async def gateway(say: Say, entry_id: str) -> JobResult:
            return await self._gateway_work(entry_id, key, radio=False)(say)

        parts: list[tuple[str, Callable[[Say], Awaitable[JobResult]]]] = [
            ("Home Assistant", ha_work),
            *(
                (entry.title, partial(gateway, entry_id=entry.entry_id))
                for entry in entries
            ),
        ]

        async def work(say: Say) -> JobResult:
            failed: list[str] = []
            noted: list[str] = []
            hints: list[str] = []

            def under(text: str) -> None:
                # Indented, so that the log shows them below their heading.
                say("\n".join(f"  {line}" for line in text.split("\n")))

            for title, part in parts:
                say(f"== {title}")
                try:
                    result = await part(under)
                except ENGINE_ERRORS as err:
                    under(f"{BAD}{err}")
                    failed.append(title)
                    continue
                except Exception:
                    _LOGGER.exception("Backing up %s failed", title)
                    under(
                        BAD
                        + tr(
                            "Unexpected error, see the Home Assistant log for details."
                        )
                    )
                    failed.append(title)
                    continue
                if result.get("warnings") or result.get("outcome") == "incomplete":
                    noted.append(title)
                elif result.get("outcome") == "note":
                    hints.append(title)
            if len(failed) == len(parts):
                raise JobError(tr("Nothing could be backed up, see the log."))
            return {
                "failed": failed,
                "noted": noted,
                "outcome": "incomplete"
                if failed or noted
                else "note"
                if hints
                else "successful",
                "hints": hints,
            }

        return self._start("create_all", work)

    def _ha_work(
        self,
        user: User,
        *,
        everything: bool,
        skip: list[str] | None,
        other_brands: bool,
    ) -> Callable[[Say], Awaitable[JobResult]]:
        """Return the work that backs up the side of Home Assistant."""
        client: Any = InternalClient(self.hass, user, self._stopping)

        async def work(say: Say) -> JobResult:
            mask = self._ha_mask()
            seal = await self._async_ha_seal()
            backup = await self._async_engine(
                lambda text: say(mask(text)),
                lambda: ha_engine.build_backup(
                    client,
                    self._engine_args(
                        everything=everything,
                        skip=skip or [],
                        other_brands=other_brands,
                    ),
                ),
            )
            if backup is None:
                raise JobError(
                    tr("No OPUS gateway is set up, there is nothing to back up.")
                )

            def save() -> str:
                data = json.dumps(backup, ensure_ascii=False, indent=1).encode(
                    errors="replace"
                )
                check_plain("ha", data)
                return self.store.write("ha", seal(data))

            backup_id = await self.async_executor(save)
            _say_checked(say, encrypted=seal is not bytes)
            warnings = [mask(line) for line in backup["warnings"]]
            for line in warnings:
                say(WARN + tr("Note: {line}", line=line))
            return {"backup_id": backup_id, "warnings": warnings}

        return work

    @callback
    def async_compare(
        self, user: User, backup_id: str, password: str | None = None
    ) -> str:
        """Compare a backup with the current state; changes nothing."""
        client: Any = InternalClient(self.hass, user, self._stopping)

        async def work(say: Say) -> JobResult:
            saved, _ = await self._async_load(backup_id, password)
            mask = self._ha_mask(saved)
            result = await self._async_engine(
                lambda text: say(mask(text)),
                lambda: ha_engine.compare_backup(client, saved, self._engine_args()),
            )
            if result is None:
                raise JobError(tr("No OPUS gateway is set up."))
            sections = result.sections
            return await self.async_executor(
                lambda: _masked({"sections": sections}, mask)
            )

        return self._start("compare", work, backup_id)

    @callback
    def async_restore(
        self,
        user: User,
        backup_id: str,
        *,
        apply: bool,
        overwrite: bool,
        check_id: str | None = None,
        password: str | None = None,
    ) -> str:
        """Check (dry run) or run a restore.

        A restore only runs right after the check it names, by the same user
        and with the same file and options. The check is repeated first: if it
        shows anything else now, nothing is changed. The present state is saved
        before, and restoring that backup with ``overwrite`` undoes the restore.
        Only the check needs the password of an encrypted backup.
        """
        client: Any = InternalClient(self.hass, user, self._stopping)
        checked = self._checked
        if apply and (
            checked is None
            or (checked.job_id, checked.user_id, checked.backup_id, checked.overwrite)
            != (check_id, user.id, backup_id, overwrite)
            or monotonic() - checked.time > CHECK_SECONDS
        ):
            raise JobError(tr("Please check first, then restore."))
        if apply and not any(gateway["loaded"] for gateway in self.gateways()):
            raise JobError(tr("The gateway is not connected. Add it again first."))

        async def work(say: Say) -> JobResult:
            self._async_hold_restore()
            if apply and checked is not None:
                # The plans are compared as text: keep the language of the check.
                LANGUAGE.set(checked.language)
            if missing := client.missing(ha_engine.NEEDED_COMMANDS):
                raise JobError(
                    tr(
                        "This version of Home Assistant does not fit: {commands} is "
                        "missing. Nothing was written. Update the integration.",
                        commands=", ".join(missing),
                    )
                )
            if apply and checked is not None:
                # As the check has read it. The file must still be the same, see below.
                saved = deepcopy(checked.saved)
                digest = await self.async_executor(
                    lambda: hashlib.sha256(self.store.read(backup_id)).hexdigest()
                )
            else:
                saved, digest = await self._async_load(backup_id, password)
            loaded = saved
            mask = self._ha_mask(saved)
            seal = await self._async_ha_seal() if apply else bytes
            # By its content: the name of an encrypted backup can say anything.
            undoing = undo_home.KEY in saved

            async def run(apply: bool, say: Say) -> ha_engine.Report:
                # Only what is really written can depend on what was saved before:
                # the check before it has to show the same as the first one.
                unsaved = failed if apply else ()
                restorer = ha_engine.Restorer(
                    client,
                    saved,
                    self._engine_args(
                        apply=apply, overwrite=overwrite or undoing, failed=unsaved
                    ),
                )
                await self._async_engine(say, restorer.run)
                return restorer.report

            undo_id = None
            before: dict[str, Any] = {}
            failed: set[str] = set()
            unsaved: list[str] = []
            by_hand: list[str] = []
            if undoing:
                original, now = saved, await self._async_home(client)
                saved = await self.async_executor(undo_home.prepare, original, now)
                by_hand = await self.async_executor(undo_home.by_hand, original, now)
            if apply:
                if checked is None or checked.digest != digest:
                    raise JobError(
                        tr(
                            "The backup was changed since the check. Please "
                            "check again."
                        )
                    )
                try:
                    state = await self._async_home(client, failed)
                except ha_engine.HAError as err:
                    raise _not_saved(err) from err
                before = undo_home.mark(state, backup_id, failed)
                by_hand += await self.async_executor(
                    undo_home.options_lost, before, saved
                )
                if (await run(False, lambda _: None)).plan != checked.plan:
                    raise JobError(
                        tr(
                            "Home Assistant has changed since the check. "
                            "Nothing was written, please check again."
                        )
                    )
                # Only now: the check had to show the same with all of it. What
                # could not be saved is then not written, and that is said.
                saved, unsaved = await self.async_executor(
                    undo_home.leave_out, saved, failed
                )
                undo_id = await self._async_keep(say, "ha", before, seal=seal)
            report = await run(apply, lambda text: say(mask(text)))
            if undo_id is not None:
                await self._async_narrow(client, undo_id, before, seal, say)
            if not apply:
                assert self.job is not None
                self._async_hold_restore(
                    RestoreCheck(
                        job_id=self.job["id"],
                        user_id=user.id,
                        backup_id=backup_id,
                        overwrite=overwrite,
                        digest=digest,
                        saved=loaded,
                        time=monotonic(),
                        plan=report.plan,
                        language=LANGUAGE.get(),
                    )
                )
            shown = {
                "counts": report.counts,
                "manual": report.manual + by_hand,
                "errors": report.errors
                + [
                    tr("{name} cannot be read and was left alone.", name=name)
                    for name in unsaved
                ],
                "actions": sorted(report.actions),
                "references": report.references,
                "overwrite": overwrite,
                "undo": undoing,
                "undo_id": undo_id,
                # What is not in the log is only counted.
                "log_cut": self.job is not None and len(self.job["lines"]) > MAX_LINES,
                # The list cannot tell it of an encrypted backup.
                "ha_version": gateway_engine.as_text(loaded.get("ha_version")),
            }
            if undoing:
                shown["stays"] = await self.async_executor(
                    undo_home.stays, original, now
                )
                shown["whole"] = undo_home.is_whole(original)
            return await self.async_executor(_masked, shown, mask)

        return self._start("restore" if apply else "check", work, backup_id)

    async def _async_seal(self, own: Seal | None) -> Seal:
        """Return what encrypts the state before writing to the gateway.

        Like every new gateway backup it is made for the keys and signed, so it
        opens with the password for gateway backups. Only while none is set, it
        gets the password of the backup that is written back.
        """
        if (sealing := await self._async_key()) is not None:
            return partial(keys.seal, sealing=sealing)
        if own is None:
            raise JobError(tr("Please check again first."))
        return own

    # -- the password for gateway backups --------------------------------------

    async def _async_key(self) -> SealingKey | None:
        """Return the stored key, or nothing if no password was set yet."""
        try:
            return await self.keys.async_get()
        except keys.KeyUnreadableError as err:
            raise JobError(
                tr(
                    "The key for gateway backups cannot be read. Set a new "
                    "password. Backups made before keep the old one."
                )
            ) from err

    async def _async_key_info(self) -> dict[str, Any] | None:
        """Tell whether a password was set; never the key."""
        try:
            key = await self.keys.async_get()
        except keys.KeyUnreadableError:
            return {"created_at": None, "unreadable": True}
        return {"created_at": self.keys.created_at} if key else None

    async def async_backup_key(self) -> SealingKey:
        """Return what new gateway backups are encrypted for and signed with."""
        if (key := await self._async_key()) is None:
            raise JobError(tr("Set a password for your gateway backups first."))
        return key

    async def async_key_set(self, password: str, *, replace: bool = False) -> None:
        """Make a key pair for ``password``; only the locked key is stored.

        ``replace`` is for a forgotten password: backups made before keep the
        old one, so it is asked for explicitly.
        """
        if len(password) < MIN_PASSWORD_LENGTH:
            raise JobError(too_short())
        self.raise_if_busy()
        self._rekeying = True
        try:
            # A key that cannot be read is only replaced when that is asked for.
            if not replace and await self._async_key() is not None:
                raise JobError(tr("A password is already set. Change it instead."))
            await self.keys.async_set(
                await self.async_executor(keys.create_key, password)
            )
            await self.automatic.async_forget()
        except keys.KeyNotStoredError as err:
            raise JobError(_not_stored()) from err
        finally:
            self._rekeying = False
        _LOGGER.info("A password for gateway backups was set")

    async def async_key_change(self, current: str, new: str) -> dict[str, int]:
        """Change the password without losing a backup.

        New backups get a new key pair. The backups in the folder that the old
        password opens are given the new one. First the files, then the key: if
        it stops halfway, the old password still works here and the change can
        be repeated.
        """
        if len(new) < MIN_PASSWORD_LENGTH:
            raise JobError(too_short())
        self.raise_if_busy()
        if self._importing:
            # It would keep the old password without being counted.
            raise JobError(
                tr("Something is already running. Wait until it has finished.")
            )
        self._rekeying = True
        try:
            key = (await self.async_backup_key()).key

            def work() -> tuple[SealingKey, int, int]:
                try:
                    keys.check_key(key, current)
                except keys.WrongPasswordError as err:
                    raise JobError(tr("The current password is wrong.")) from err
                try:
                    changed, kept = self.store.relock_all(current, new)
                except (BackupFileError, OSError) as err:
                    raise JobError(_not_stored()) from err
                return keys.create_key(new), changed, kept

            await self.copies.async_password_changes()
            fresh, changed, kept = await self.async_executor(work)
            await self.keys.async_set(fresh)
        except keys.KeyNotStoredError as err:
            raise JobError(_not_stored()) from err
        finally:
            self._rekeying = False
            await self.copies.async_password_changes()
            # Every file with the new password is another one now.
            self.copies.async_soon()
        _LOGGER.info(
            "The password for gateway backups was changed: %s backups have the "
            "new one, %s keep another",
            changed,
            kept,
        )
        return {"changed": changed, "kept": kept}

    @callback
    def async_gateway_create(
        self,
        entry_id: str,
        password: str | SealingKey,
        *,
        radio: bool,
    ) -> str:
        """Read the gateway and store the result encrypted.

        With the key of ``async_backup_key`` no password is needed. A password
        of its own, as before the key pair, still works.
        """
        return self._start(
            "gateway_create", self._gateway_work(entry_id, password, radio=radio)
        )

    def _gateway_work(
        self, entry_id: str, password: str | SealingKey, *, radio: bool
    ) -> Callable[[Say], Awaitable[JobResult]]:
        """Return the work that reads one gateway and stores the result."""
        if isinstance(password, str) and len(password) < MIN_PASSWORD_LENGTH:
            raise JobError(too_short())
        coordinator = self._coordinator(entry_id)
        reader: Any = _GatewayReader(self.hass, coordinator)

        async def work(say: Say) -> JobResult:
            if self._trial(entry_id) is not None:
                say(
                    WARN
                    + tr(
                        "A repeater is being tested. This backup can hold the mode the "
                        "test has set and not the one from before."
                    )
                )
            places = async_places(self.hass, entry_id)
            # They can be put back while this reads.
            raised = self._raised_blinds(entry_id)
            backup = await gateway_engine.read_gateway(
                reader,
                radio=radio,
                progress=say,
                places=places,
                gateway_id=coordinator.eag_id,
            )
            # Also known when the gateway did not deliver its own information.
            backup["eurid"] = coordinator.eag_id
            result = await self._async_store_gateway(
                say, entry_id, backup, places, password, raised=raised
            )
            if not result["partial"] and lacks_common_parts(backup):
                await self.automatic.async_note(LACKING, result["backup_id"])
            if isinstance(password, SealingKey) and not result["partial"]:
                await self.automatic.async_made_by_hand(
                    entry_id,
                    result["backup_id"],
                    backup,
                    places,
                    reader.gateway_time,
                    incomplete=lacks_common_parts(backup),
                )
            return result

        return work

    async def _async_store_gateway(
        self,
        say: Say,
        entry_id: str,
        backup: dict[str, Any],
        places: gateway_engine.Places,
        password: str | SealingKey,
        mark: str = "",
        raised: Mapping[str, str] | None = None,
    ) -> JobResult:
        """Encrypt and store what was read, and say what it holds."""
        partial = backup["interrupted"] is not None

        def save() -> str:
            # Half of an emoji in a name must not cost the whole backup.
            data = json.dumps(backup, ensure_ascii=False).encode(errors="replace")
            check_plain("gateway", data)
            firmware = firmware_mark(gateway_engine.firmware(backup))
            return self.store.write(
                "gateway",
                encrypt(data, password)
                if isinstance(password, str)
                else keys.seal(data, password),
                mark=firmware + (PARTIAL if partial else "") + mark,
            )

        backup_id = await self.async_executor(save)
        outcome = gateway_engine.report(backup)[0]
        *summary, result = gateway_engine.summary(backup, places)
        for line in summary:
            # Indented is what one device lacks.
            say(f"  {WARN}{line.strip()}" if line.startswith(" ") else line)
        if too_long := self._raised_times(entry_id, raised or {}):
            say(f"{WARN}{too_long}")
            if outcome == "successful":
                outcome = "note"
        _say_checked(say, encrypted=True)
        say(f"{OUTCOME_MARKS[outcome]}{result}")
        return {
            "backup_id": backup_id,
            "errors": len(backup["errors"]),
            "partial": partial,
            "outcome": outcome,
        }

    # -- the backup at night, see ``automatic`` --------------------------------

    async def async_read_stored(
        self, entry_id: str
    ) -> tuple[dict[str, Any], gateway_engine.Places, str | None]:
        """Read what the gateway has stored, without any radio request.

        The last value is what the gateway takes for the present time. Settings can
        also be written without a job, by an action or a slider: what was read
        meanwhile may be half before and half after.
        """
        coordinator = self._coordinator(entry_id)
        changes = coordinator.stored_changes
        reader: Any = _GatewayReader(self.hass, coordinator)
        places = async_places(self.hass, entry_id)
        backup = await gateway_engine.read_gateway(
            reader, radio=False, progress=lambda _: None, places=places
        )
        if changes % 2 or coordinator.stored_changes != changes:
            raise ChangedMeanwhileError(
                tr(
                    "Something else ran while the gateway was read, "
                    "so nothing was saved."
                )
            )
        backup["eurid"] = coordinator.eag_id
        self._as_before_trial(entry_id, backup)
        return backup, places, reader.gateway_time

    def _trial(self, entry_id: str) -> tuple[str, str] | None:
        """Return the device a repeater trial changes and the mode it had before."""
        trial = self.hass.data.get(repeater_trial.DATA_REPEATER_TRIAL)
        return None if trial is None else trial.original_of(entry_id)

    def _as_before_trial(self, entry_id: str, backup: dict[str, Any]) -> None:
        """Give the device of a repeater trial the mode it will get back.

        Otherwise every day of the trial would look like a change: with a backup of
        its own, and a warning.
        """
        if (changed := self._trial(entry_id)) is None:
            return
        device_id, original = changed
        for device in gateway_engine.as_objects(backup.get("devices")):
            if (
                str(device.get("deviceId")).upper() == device_id.upper()
                and "repeaterState" in device
            ):
                device["repeaterState"] = original

    def masked[T](self, value: T) -> T:
        """Hide the IDs of all gateways that are set up in what is shown or logged."""
        return _masked(value, self._gateway_mask())

    async def async_store_automatic(
        self,
        entry_id: str,
        backup: dict[str, Any],
        places: gateway_engine.Places,
        now: Fingerprint,
        reason: list[str],
    ) -> str:
        """Store what was read at night as a job, then remove old ones."""

        async def work(say: Say) -> JobResult:
            for line in reason:
                say(line)
            key = await self.async_backup_key()
            result = await self._async_store_gateway(
                say, entry_id, backup, places, key, AUTOMATIC
            )
            await self.automatic.async_made(
                entry_id,
                result["backup_id"],
                now,
                automatic=True,
                incomplete=result["outcome"] == "incomplete",
            )
            for old in await self.automatic.async_tidy_up(entry_id):
                say(tr("Old automatic backup removed: {name}", name=old))
                # A check of it must not be written any more.
                self._gateway_check = None
            return result

        before = self.job
        self._start("gateway_create", work)
        job, task = self.job, self._task
        assert job is not None and task is not None
        await asyncio.wait({task})
        if before is not None and self.job is job:
            # Nobody asked for this one: what the last one left to do stays.
            self.job = before
            self._notify_soon()
        if job["state"] != "done":
            raise JobError(job["error"])
        return str(job["result"]["backup_id"])

    def _coordinator(self, entry_id: str) -> OpusGreenNetCoordinator:
        entry = self.hass.config_entries.async_get_entry(entry_id)
        if (
            entry is None
            or entry.domain != DOMAIN
            or entry.state is not ConfigEntryState.LOADED
        ):
            raise JobError(tr("The gateway is not connected."))
        coordinator: OpusGreenNetCoordinator = entry.runtime_data.coordinator
        return coordinator

    def _mask(
        self, coordinator: OpusGreenNetCoordinator, *others: str | None
    ) -> Callable[[str], str]:
        """Return what hides the gateways' IDs, which are their passwords.

        A device can still be linked to the gateway of the backup or to another
        one that is set up here.
        """
        mask = self._gateway_mask(*others)
        return lambda text: mask(coordinator.mask_gateway_identifiers(text))

    @callback
    def async_gateway_check(
        self, entry_id: str, backup_id: str, password: str, devices: list[str]
    ) -> str:
        """Compare the chosen devices with a gateway backup; writes nothing."""
        coordinator = self._coordinator(entry_id)
        # Taking back a replacement can concern Home Assistant only.
        if not devices and SAFETY not in backup_id:
            raise JobError(tr("Select at least one device."))

        def load(
            own: bool,
        ) -> tuple[dict[str, Any], dict[str, SavedDevice], Seal | None]:
            backup = parse_gateway_backup(self.store.read(backup_id), password)
            read = (
                undo.undo_devices if undo.is_undo(backup, backup_id) else saved_devices
            )
            return backup, read(backup), sealer(password) if own else None

        async def work(say: Say) -> JobResult:
            self._async_hold()
            own = await self._async_key() is None
            backup, saved, seal = await self.async_executor(load, own)
            source = source_eurid(backup)
            present = await self._async_gateway_call(
                coordinator, async_present_devices(coordinator)
            )
            # Kept for the restore: writing a name can change one of them.
            places = async_places(self.hass, self._entry_of(source) or entry_id)
            named = coordinator.switch_names or {}
            known = {*present, *places, *named}
            labels = (
                undo.marked_labels(
                    undo.known_labels(backup, device_labels(saved, places), present),
                    known,
                )
                | named
            )
            tables = [links_of(device) for device in present.values()]
            tables += [device.links for device in saved.values()]
            mask = self._mask(coordinator, source, *unknown_receivers(tables, labels))
            planned = []
            missing = []
            selected = dict.fromkeys(key.upper() for key in devices)
            for number, key in enumerate(selected, start=1):
                if (device := saved.get(key)) is None:
                    raise JobError(tr("A selected device is not in the backup."))
                label = mask(restore_label(device, places))
                say(f"[{number}/{len(selected)}] {label}")
                if (now := present.get(device.device_id)) is None:
                    missing.append(label)
                    text = tr("Missing on the gateway: learn it in first")
                    say(f"  {BAD}{text}")
                    await self.open_parts.async_set(
                        backup_id, entry_id, device.device_id, ()
                    )
                    continue
                plan = await gateway_restore.async_plan(
                    coordinator, device, now, label=label, labels=labels, known=known
                )
                plan.title, plan.place = restore_title(device, places)
                await self.open_parts.async_checked(backup_id, entry_id, plan)
                planned.append((device, plan))
                _say_plan(lambda line: say(mask(line)), plan)
            replacement = None
            # Only an undo moves entities, and an uploaded file is not trusted as one.
            pair = undo.home(backup) if undo.is_undo(backup, backup_id) else None
            if pair and self._entry_of(source) == entry_id:
                old, new = pair
                home = self._home_plan(entry_id, new, old, back=True)
                replacement = Replacement(home, {}, undo=True)
                _say_home(lambda line: say(mask(line)), home)
            # Some of the devices only: the others are still to be brought back.
            whole = saved.keys() <= {key.upper() for key in devices}
            undone = undo.is_undo(backup, backup_id) and whole
            assert self.job is not None
            self._async_hold(
                self.job["id"],
                entry_id,
                monotonic(),
                planned,
                missing,
                LANGUAGE.get(),
                backup_id,
                undo.restored(backup) if undone else None,
                mask,
                seal,
                replacement,
                None,
            )
            return {
                **_shown(replacement, mask),
                "entry_id": entry_id,
                "devices": [_masked(plan.as_dict(), mask) for _, plan in planned],
                "missing": missing,
                # Also for a file whose name does not tell it.
                "firmware": gateway_engine.firmware(backup),
                "undo": undo.is_undo(backup, backup_id),
            }

        return self._start("gateway_check", work, backup_id)

    async def async_open_forget(self, backup_id: str, devices: list[str]) -> None:
        """Stop reminding of what is open for these devices; nothing is written."""
        if self.running:
            raise JobError(
                tr("Something is already running. Wait until it has finished.")
            )
        await self.open_parts.async_forget(backup_id, devices)

    @callback
    def async_gateway_restore(self, check_id: str) -> str:
        """Write what the check with this ID showed, and read it back.

        Each device is compared once more right before writing. If anything
        moved since the check, that device is left alone. The state from the check
        is saved first, which makes this undoable: see ``undo.py``.
        """
        check = self._gateway_check
        if (
            check is None
            or check[0] != check_id
            or monotonic() - check[2] > CHECK_SECONDS
        ):
            raise JobError(tr("Please check first, then write back."))
        _, entry_id, _, planned, missing, language, backup_id, undone = check[:8]
        mask, seal, replacement, copies = check[8:]
        home = replacement.home if replacement else None
        coordinator = self._coordinator(entry_id)
        entry = self.hass.config_entries.async_get_entry(entry_id)
        if entry is None or not setting_writes_allowed(entry):
            raise JobError(
                tr(
                    "Write access to devices is off. Turn it on under "
                    "Settings > Devices & services > Opus GreenNet Bridge > "
                    "Configure > Write access to device settings."
                )
            )

        async def work(say: Say) -> JobResult:
            # The result repeats texts of the check, so stay in its language.
            LANGUAGE.set(language)
            self._async_hold()
            changed = [plan for _, plan in planned if plan.changes]
            undo_id = None
            before: dict[str, Any] = {}
            # Used twice: before the first write, and for what was really sent.
            moving = home is not None and home.ready
            seal_state = await self._async_seal(seal) if changed or moving else bytes
            if changed or moving:
                before = undo.document(coordinator, changed, backup_id)
                if copies is None and (replacement is None or replacement.undo):
                    before[undo.KEY][undo.RESTORED] = backup_id
                if home is not None and moving:
                    before[undo.KEY][undo.HOME] = {"old": home.old, "new": home.new}
                mark = firmware_mark(gateway_engine.firmware(before))
                undo_id = await self._async_keep(
                    say,
                    "gateway",
                    before,
                    mark=mark,
                    seal=seal_state,
                    undoable=not any(plan.first_link for plan in changed),
                )
            results = []
            moved, stopped = False, False
            shown_home = home.as_dict() if home is not None else None
            try:
                if copies is not None:
                    # Before the first write: also what a restart cuts off stays open.
                    waiting = [
                        p.device_id.upper() for _, p in planned if _is_waiting(p)
                    ]
                    await self.open_copies.async_add(
                        entry_id, {k: copies[k] for k in copies if k in waiting}
                    )
                elif replacement is None or replacement.undo:
                    # For the same reason.
                    await self.open_parts.async_add(
                        backup_id,
                        entry_id,
                        {
                            plan.device_id.upper(): {
                                *map(gateway_restore.part_of, plan.changes),
                                *plan.open,
                            }
                            for plan in changed
                        },
                    )
                for index, (device, plan) in enumerate(planned):
                    if not plan.changes:
                        if index == 0 and replacement and not replacement.undo:
                            # Silent itself, it must not get what others have.
                            stopped = bool(plan.open or plan.errors)
                        # Nothing to write, but open steps stay on the screen.
                        if plan.manual or plan.errors or plan.open:
                            results.append(_masked(plan.as_dict(), mask))
                        continue
                    if stopped:
                        left_alone = [_replacement_failed()]
                        result = {**plan.as_dict(), "changes": [], "errors": left_alone}
                        results.append(_masked(result, mask))
                        say(plan.label)
                        say(f"  {BAD}{left_alone[0]}")
                        continue
                    say(plan.label)
                    # Settings that are changed in Home Assistant wait until this
                    # device is written and read back.
                    async with coordinator.setting_lock(plan.device_id):
                        result, left, unsure = await self._async_restore_device(
                            coordinator, device, plan, lambda line: say(mask(line))
                        )
                    if copies is not None:
                        if not left and not unsure:
                            await self.open_copies.async_done(
                                entry_id,
                                device.device_id,
                                _confirmed(device.parameters, plan, written=True),
                            )
                    elif replacement is None or replacement.undo:
                        await self.open_parts.async_written(
                            backup_id, entry_id, device.device_id, left, unsure
                        )
                    elif index == 0:
                        # The name alone is only stored at the gateway, and what was
                        # sent but refused is not there either.
                        arrived = {
                            gateway_restore.part_of(key)
                            for key, line in plan.changes.items()
                            if line in result["changes"]
                        }
                        sent = plan.sent - {"name"}
                        # Or it is there from an earlier attempt.
                        in_use = (home is not None and home.done) or (
                            gateway_restore.has_saved_link(device, plan)
                        )
                        stopped = bool(result["errors"] or result["open"]) and not (
                            sent and (in_use or sent & (arrived | left))
                        )
                    results.append(_masked(result, mask))
                if home is not None and moving:
                    # Stopped right then, the entities are moved all the same.
                    moved = not stopped
                    say(tr("The entities in Home Assistant are taken over."))
                    moved, error = await self._async_take_over(entry_id, home, stopped)
                    say(mask(f"  {BAD}{error}" if error else f"  {GOOD}{_kept(home)}"))
                    shown_home = home.as_dict() | {"error": error, "moved": moved}
            finally:
                # Also if this is stopped halfway: the backup must not hold what
                # was never sent.
                if undo_id:
                    undo_id = await asyncio.shield(
                        self._async_settle(
                            undo_id, before, changed, seal_state, say, moved=moved
                        )
                    )
            if undone and not missing:
                left_over = any(d["errors"] or d["open"] for d in results)
                if not left_over:
                    await self.open_parts.async_taken_back(
                        undone,
                        entry_id,
                        [plan.device_id.upper() for _, plan in planned],
                    )
            return {
                **_shown(replacement, mask),
                "home": _masked(shown_home, mask),
                "devices": results,
                "missing": missing,
                "undo_id": undo_id,
            }

        if check_id == self._link_check:
            return self._start("link_restore", work)
        if copies is not None:
            return self._start("copy_restore", work)
        return self._start("gateway_restore", work, backup_id)

    def _home_plan(
        self,
        entry_id: str,
        old: str,
        new: str,
        *,
        back: bool = False,
        successor: bool = False,
    ) -> replace_home.HomePlan | None:
        """Return which entities ``new`` would take over from ``old``."""
        entry = self.hass.config_entries.async_get_entry(entry_id)
        if entry is None:
            return None
        return replace_home.async_plan(
            self.hass, entry, old, new, undo=back, successor=successor
        )

    async def _async_take_over(
        self, entry_id: str, home: replace_home.HomePlan, stopped: bool
    ) -> tuple[bool, str | None]:
        """Let the replacement take over the entities; say what went wrong."""
        if stopped:
            return False, _replacement_failed()
        try:
            coordinator = self._coordinator(entry_id)
        except JobError as err:
            return False, str(err)
        if not home.undo:
            try:
                present = await gateway_restore.async_present_device(
                    coordinator, home.new
                )
            except OpusApiError as err:
                return False, await async_error_text(self.hass, coordinator, err)
            if present is None:
                return False, tr("The gateway did not return the requested device.")
        entry = self.hass.config_entries.async_get_entry(entry_id)
        if (
            entry is None
            or self._home_plan(
                entry_id,
                home.old,
                home.new,
                back=home.undo,
                successor=home.successor,
            )
            != home
        ):
            return False, tr("Changed since the check.")
        # Stopped in between, the gateway would stay unloaded.
        return await asyncio.shield(
            replace_home.async_take_over(self.hass, entry, home)
        )

    # -- copying settings ------------------------------------------------------

    async def _async_copy_devices(
        self, coordinator: OpusGreenNetCoordinator, entry_id: str
    ) -> tuple[dict[str, dict[str, Any]], dict[str, CopyDevice]]:
        """Return the devices of a gateway and its actuators (no radio)."""
        present = await self._async_gateway_call(
            coordinator, async_present_devices(coordinator)
        )
        return present, copy_devices(present, async_places(self.hass, entry_id))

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
                self.job["id"], entry_id, monotonic(), device, parameters, units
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
            or monotonic() - source.time > CHECK_SECONDS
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

    # -- links -----------------------------------------------------------------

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
                monotonic(),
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

    # -- templates -------------------------------------------------------------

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
        if known is not None and monotonic() - known[0] <= CHECK_SECONDS:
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
                self._catalogs[device_type] = (monotonic(), document)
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

    @callback
    def _start_copy_check(self, entry_id: str, copies: dict[str, OpenCopy]) -> str:
        coordinator = self._coordinator(entry_id)

        async def work(say: Say) -> JobResult:
            self._async_hold()
            # The state before writing is encrypted for this key.
            await self.async_backup_key()
            mask = self._mask(coordinator, None)
            present, found = await self._async_copy_devices(coordinator, entry_id)
            planned = []
            missing = []
            labelled: dict[str, OpenCopy] = {}
            for number, (key, copy) in enumerate(copies.items(), start=1):
                target = found.get(key)
                label = mask(target.label if target else copy["label"] or key)
                say(f"[{number}/{len(copies)}] {label}")
                if (now := present.get(key)) is None:
                    missing.append(label)
                    text = tr("Missing on the gateway: learn it in first")
                    say(f"  {BAD}{text}")
                    continue
                if target is None or target.type != copy["type"] or not target.writable:
                    error = tr(
                        "This is not a device of the same type that can be written to. "
                        "Nothing is written."
                    )
                    say(f"  {BAD}{error}")
                    refused = gateway_restore.DevicePlan(key, label, errors=[error])
                    planned.append(
                        (
                            wanted_device(
                                saved_devices({"devices": [now]})[key], None, {}
                            ),
                            refused,
                        )
                    )
                    continue
                labelled[key] = sendable(cast(OpenCopy, {**copy, "label": label}))
                device = wanted_device(target.device, copy["eep"], copy["parameters"])
                plan = await gateway_restore.async_plan(
                    coordinator, device, now, label=label
                )
                plan.title, plan.place = target.title, target.place
                planned.append((device, plan))
                await self.open_copies.async_done(
                    entry_id, key, _confirmed(copy["parameters"], plan, written=False)
                )
                _say_plan(lambda line: say(mask(line)), plan)
            assert self.job is not None
            self._async_hold(
                self.job["id"],
                entry_id,
                monotonic(),
                planned,
                missing,
                LANGUAGE.get(),
                "",
                None,
                mask,
                None,
                None,
                labelled,
            )
            return {
                "entry_id": entry_id,
                "devices": [_masked(plan.as_dict(), mask) for _, plan in planned],
                "missing": missing,
            }

        return self._start("copy_check", work)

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

    async def _async_gateway_call[T](
        self, coordinator: OpusGreenNetCoordinator, call: Awaitable[T]
    ) -> T:
        try:
            return await call
        except OpusApiError as err:
            text = await async_error_text(self.hass, coordinator, err)
            raise JobError(text) from err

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

    @callback
    def _gateway_mask(self, *others: str | None) -> Callable[[str], str]:
        """Return what hides the gateways' IDs, which are their passwords.

        That is all that are set up here, and ``others``: where a backup came from,
        and what could be a gateway.
        """
        entries = self.hass.config_entries.async_entries(DOMAIN)
        hidden = [*others, *(entry.data.get(CONF_EAG_ID) for entry in entries)]
        return gateway_mask(*hidden)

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

    # -- direct answers --------------------------------------------------------

    async def async_show(
        self, backup_id: str, password: str | None = None
    ) -> dict[str, Any]:
        """Return the names of what a Home Assistant backup holds."""
        saved, _ = await self._async_load(backup_id, password)
        mask = self._ha_mask(saved)

        def show() -> dict[str, Any]:
            shown = {
                "contents": _contents(saved),
                "skipped": saved.get("skipped") or [],
                "details": {
                    **describe_ha(saved),
                    "other_time": other_time(backup_id, created_time(saved)),
                    "undo": undo_home.KEY in saved,
                },
            }
            return sendable(_masked(shown, mask))

        return await self.async_executor(show)

    async def async_gateway_show(
        self, backup_id: str, password: str, entry_id: str | None = None
    ) -> dict[str, Any]:
        """Open a gateway backup and list its devices.

        It is compared with the gateway ``entry_id``, or with the one it came from.
        No other gateway is asked: one that is off would only take time.
        Device keys stay out: only a fixed set of fields leaves this method.
        """

        def read() -> tuple[dict[str, Any], str | None, bool]:
            data = self.store.read(backup_id)
            backup = parse_gateway_backup(data, password)
            return backup, source_eurid(backup), keys.is_sealed(data)

        # First the password: a gateway that is off takes a while to find out.
        backup, eurid, signed = await self.async_executor(read)
        source = self._entry_of(eurid)
        asked = entry_id or source
        present = {asked: await self._async_present(asked)} if asked else {}
        places = async_places(self.hass, source)

        def show() -> dict[str, Any]:
            # A gateway that lists itself: its ID is not shown, so it could not be
            # chosen either.
            own = self._gateway_mask(eurid)
            found = {k: d for k, d in saved_devices(backup).items() if own(k) == k}
            labels = undo.known_labels(backup, device_labels(found, places))
            strangers = unknown_receivers((d.links for d in found.values()), labels)
            mask = self._gateway_mask(eurid, *strangers)
            saved = {key: (d, saved_values(d, labels)) for key, d in found.items()}
            notes = gateway_engine.stored_notes(backup)
            devices = [
                {
                    "id": device.device_id,
                    "name": device.name,
                    "location": device.location,
                    "ha_name": places.get(key, (None, None))[0],
                    "ha_area": places.get(key, (None, None))[1],
                    "eep": device.eep,
                    "parameters": len(values["settings"]),
                    "links": len(device.links["inbound"]),
                    "actuator": device.actuator,
                    "present_on": [
                        entry_id
                        for entry_id, ids in present.items()
                        if ids and key in ids
                    ],
                    "values": values,
                    "notes": notes.get(key, []),
                }
                for key, (device, values) in saved.items()
            ]
            result = {
                "summary": gateway_engine.summary(backup, places),
                "devices": devices,
                "compared": [e for e, ids in present.items() if ids is not None],
                "unreachable": [e for e, ids in present.items() if ids is None],
                "source": source,
                "firmware": gateway_engine.firmware(backup),
                "partial": bool(backup.get("interrupted")),
                # It opened, so its signature is the one the password confirmed.
                "signed": signed,
                "other_time": other_time(backup_id, created_at(backup)),
                "undo": undo.is_undo(backup, backup_id),
                "home": undo.is_undo(backup, backup_id)
                and undo.home(backup) is not None,
            }
            return _masked(result, mask)

        try:
            return await self.async_executor(show)
        except (AttributeError, LookupError, TypeError, ValueError) as err:
            # Encrypted properly, but not written by this page.
            raise BackupFileError(tr("The gateway backup is damaged.")) from err

    async def async_gateway_sheet(
        self, backup_id: str, password: str
    ) -> dict[str, Any]:
        """Return the emergency sheet of a gateway backup, only for this answer."""
        # Not from the backup: the family needs what is true today.
        outputs = {
            gateway["entry_id"]: gateway["outputs"]
            for gateway in async_outputs(self.hass)
        }
        # The plans of today as well; without one the sheet is as it was.
        floors: dict[str, list[Floor]] = {}
        for entry in self.hass.config_entries.async_entries(DOMAIN):
            with suppress(FloorPlanError):
                floors[entry.entry_id] = await async_floors(self.hass, entry.entry_id)

        def build(
            backup: Mapping[str, Any],
            places: gateway_engine.Places,
            gateways: Collection[str],
            *,
            mask: Callable[[str], str],
            notes: Mapping[str, str],
        ) -> dict[str, Any]:
            entry_id = self._entry_of(source_eurid(backup)) or ""
            sheet = emergency_sheet(
                backup,
                places,
                gateways,
                notes,
                outputs.get(entry_id, ()),
                floors.get(entry_id, ()),
            )
            masked: dict[str, Any] = masked_texts(sheet, mask)
            return masked

        return await self._async_for_paper(
            backup_id, password, tr("Emergency-sheet"), build
        )

    async def async_gateway_csv(self, backup_id: str, password: str) -> dict[str, Any]:
        """Return the device list of a gateway backup, only for this answer."""
        file = await self._async_for_paper(
            backup_id, password, tr("Device-list"), device_csv
        )
        return {**file, "name": f"{file['name']}.csv"}

    async def _async_for_paper(
        self,
        backup_id: str,
        password: str,
        kind: str,
        build: Callable[..., dict[str, Any]],
    ) -> dict[str, Any]:
        """Open a gateway backup for something that leaves Home Assistant."""
        backup = await self.async_executor(
            lambda: parse_gateway_backup(self.store.read(backup_id), password)
        )
        gateways = {
            str(entry.data.get(CONF_EAG_ID) or "").upper()
            for entry in self.hass.config_entries.async_entries(DOMAIN)
        }
        if undo.is_undo(backup):
            # It would pass for a list of all devices.
            raise BackupFileError(
                tr("This backup holds only the devices that were written to.")
            )
        eurid = source_eurid(backup)
        entry_id = self._entry_of(eurid)
        places = async_places(self.hass, entry_id)
        ids = [*gateways, *gateway_secrets(backup)]
        entry = self.hass.config_entries.async_get_entry(entry_id or "")
        title = entry.title if entry else f"Gateway {eurid or ''}"
        notes = device_notes(entry) if entry else {}
        mask = gateway_mask(*ids)

        try:
            name = file_name(backup.get("created"), title, kind, ids)
            result = await self.async_executor(
                lambda: build(backup, places, gateways, mask=mask, notes=notes)
            )
        except (AttributeError, LookupError, TypeError, ValueError) as err:
            # Encrypted properly, but not written by this page.
            raise BackupFileError(tr("The gateway backup is damaged.")) from err
        return {**result, "name": name}

    async def async_delete(self, backup_id: str) -> None:
        """Delete one backup file."""
        # While the password changes as well: the file would be written again.
        if self.running or self._rekeying:
            raise JobError(tr("Nothing can be deleted while a job is running."))

        async def delete() -> None:
            try:
                await self.async_executor(self.store.delete, backup_id)
                await self.open_parts.async_clear(backup_id)
                await self.automatic.async_tell_kept()
                if self.job is not None and _is_about(self.job, backup_id):
                    # What it made or found cannot be looked at or written any more.
                    self.job = None
                    self._notify_soon()
                self.async_state_changed()
            finally:
                self._deleting = False

        # Invalidate the preview and block new jobs before yielding. Cancelling
        # the caller cannot stop file deletion in the executor.
        self._async_hold()
        self._async_hold_restore()
        self._deleting = True
        await asyncio.shield(self.hass.async_create_task(delete()))

    async def async_import(self, data: bytes, name: str = "") -> str:
        """Store an uploaded backup file; its name may tell when it was made."""
        if self._rekeying:
            # It would keep the old password without being counted.
            raise BackupFileError(
                tr("Something is already running. Wait until it has finished.")
            )
        # Nor may the password change before the file is stored.
        self._importing += 1
        try:
            backup_id = await self.async_executor(self.store.import_file, data, name)
        finally:
            self._importing -= 1
        await self.automatic.async_note(UPLOADS, backup_id)
        self.async_state_changed()
        self.copies.async_soon()
        return backup_id

    async def async_adopt(self, backup_id: str, data: bytes) -> None:
        """Store a backup that comes back from the network storage."""
        # While the password changes it would keep the old one without being counted.
        self.raise_if_busy()
        try:
            self._adopting = True
            try:
                await self.async_executor(self.store.adopt, backup_id, data)
            finally:
                self._adopting = False
        except OSError as err:
            raise BackupFileError(tr("The backup cannot be stored.")) from err
        self.async_state_changed()


def _contents(backup: dict[str, Any]) -> dict[str, list[str]]:
    """Name everything in a Home Assistant backup, by kind."""

    def names(key: str, *fields: str) -> list[str]:
        found = []
        for item in backup.get(key) or []:
            values = (item.get(name) for name in fields)
            found.append(str(next((v for v in values if v), "?")))
        return sorted(found, key=str.casefold)

    configs = [
        {**c, "name": c["config"].get("alias") or c["config"].get("name")}
        for c in backup.get("configs") or []
    ]
    kinds = {
        "automation": tr("Automations"),
        "script": tr("Scripts"),
        "scene": tr("Scenes"),
    }
    areas = ha_engine.area_names(backup)
    result = {
        "Gateways": names("gateways", "title"),
        tr("Devices"): sorted(
            (
                ha_engine.device_title(device, areas)
                for device in backup.get("devices") or []
            ),
            key=str.casefold,
        ),
        tr("Entities"): names("entities", "entity_id"),
        tr("Floors"): names("floors", "name"),
        tr("Areas"): names("areas", "name"),
        "Labels": names("labels", "name"),
        tr("Devices of other brands"): sorted(
            (
                str(as_object(brand).get("name") or "?")
                for gateway in backup.get("gateways") or []
                for brand in as_object(gateway.get(ha_engine.OTHER_BRANDS)).values()
            ),
            key=str.casefold,
        ),
        tr("Helpers"): names("entry_helpers", "title")
        + names("storage_helpers", "entity_id"),
        **{
            title: sorted(
                str(c["name"] or c["entity_id"]) for c in configs if c["kind"] == kind
            )
            for kind, title in kinds.items()
        },
        "Blueprints": names("blueprints", "path"),
        tr("Templates for settings"): names("setting_templates", "name"),
        "Dashboards": [
            d.get("title") or d.get("url_path") or tr("Overview")
            for d in backup.get("dashboards") or []
        ],
    }
    return {title: items for title, items in result.items() if items}


def _hand_over(loop: asyncio.AbstractEventLoop, say: Say, text: str) -> None:
    """Pass one piece of output from the worker thread to Home Assistant."""
    loop.call_soon_threadsafe(say, text)
