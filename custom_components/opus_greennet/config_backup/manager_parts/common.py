"""What the jobs of the backup page share: constants, small classes and helpers."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from time import monotonic as monotonic
from typing import Any

import probatio as vol
import yaml  # type: ignore[import-untyped]
from homeassistant.components.blueprint.schemas import BLUEPRINT_SCHEMA
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util.yaml import Input

from ...api import REQUEST_TIMEOUT, OpusApiError, OpusConnectionError
from ...const import DOMAIN
from ...coordinator import OpusGreenNetCoordinator
from .. import gateway_engine, gateway_restore, ha_engine, replace_home
from ..automatic import lacks_common_parts as lacks_common_parts
from ..emergency_sheet import emergency_sheet as emergency_sheet
from ..errors import JobError, async_error_text, left_unanswered, no_answer
from ..gateway_engine import as_object
from ..gateway_engine import source_eurid as source_eurid
from ..saved_device import SavedDevice
from ..settings_copy import CopyDevice, OpenCopy
from ..store import BackupFileError, Seal
from ..texts import BAD, GOOD, WARN, tr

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


_BlueprintLoader.add_constructor("!input", _input)


_BlueprintLoader.add_multi_constructor("!", _unread)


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
