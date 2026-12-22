"""Write names, settings and links from a gateway backup back to devices.

The gateway cannot create a device from a backup: a deleted device has to be
learned in again first. After that this module compares it with the backup and
writes only what differs. Every write is sent once, never repeated, and read
back afterwards.

Link tables are merged, never replaced: what the device holds now stays exactly
as it is, saved links are added. That is safe whether the gateway replaces or
extends the stored table, which its documentation does not say.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from homeassistant.exceptions import HomeAssistantError

from ..api import OpusApiError, OpusGatewayClient
from ..coordinator import OpusGreenNetCoordinator
from ..protocol import MASKED_GATEWAY_ID
from .gateway_engine import DEVICE_ID_RE, device_id, is_actuator

type Say = Callable[[str], None]
type Link = dict[str, Any]

SIDES = ("inbound", "outbound")
EEP_RE = re.compile(r"[0-9A-F]{2}-[0-9A-F]{2}-[0-9A-F]{2}", re.IGNORECASE)
# Fields of a link and of its parameters that are written, and those that only
# explain a value. A link with any other field is left to the user.
LINK_FIELDS = frozenset({"deviceId", "eep", "channel", "parameters"})
LINK_NOTES = frozenset({"friendlyId"})
LINK_PARAMETER_FIELDS = frozenset({"key", "value"})
LINK_PARAMETER_NOTES = frozenset({"description", "meaning", "unit"})
# Names for the page; any other setting is shown with its own key.
PARAMETER_NAMES = {
    "dimmerMode": "Dimmverfahren",
    "functionExternalInput": "Funktion externer Eingang",
    "functionRockerA": "Funktion Wippe A",
    "functionRockerB": "Funktion Wippe B",
    "illuminationThreshold": "Helligkeitsschwelle",
    "ledChannel": "LED-Kanal",
    "ledColor": "LED-Farbe",
    "longPress": "Zeit langer Druck",
    "lowerLimit": "Untere Dimmgrenze",
    "maxHoldingTime": "Maximale Haltezeit",
    "operationMode": "Betriebsart",
    "rampingTime": "Dimmrampe",
    "rotationTime": "Drehzeit der Lamellen",
    "routingTime": "Routing",
    "shortPress": "Zeit kurzer Druck",
    "switchOffWarning": "Ausschaltwarnung",
    "switchOffWarningSignal": "Dauer des Warnsignals",
    "timer": "Timer",
    "timerLong": "Timer bei langem Druck",
    "upperLimit": "Obere Dimmgrenze",
    "verticalMovementTime": "Laufzeit",
}
# Measured by the device itself, not a setting.
READ_ONLY_PARAMETERS = frozenset({"lastVerticalMovementTime"})


@dataclass(frozen=True)
class SavedDevice:
    """What a backup holds about one device; never any device key."""

    device_id: str
    name: str | None
    location: str | None
    eep: str | None
    actuator: bool
    parameters: dict[str, Any]
    links: dict[str, list[Link]]


@dataclass
class DevicePlan:
    """What a restore would write to one device."""

    device_id: str
    label: str
    name: str | None = None
    parameters: dict[str, Any] = field(default_factory=dict)
    tables: dict[str, list[Link]] | None = None
    changes: list[str] = field(default_factory=list)
    manual: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def writes(self) -> tuple[Any, ...]:
        """Everything that would be sent, for comparing two plans."""
        return (self.name, self.parameters, self.tables)

    def as_dict(self) -> dict[str, Any]:
        """Return what the page shows."""
        return {
            "id": self.device_id,
            "name": self.label,
            "changes": self.changes,
            "manual": self.manual,
            "errors": self.errors,
        }


def _object(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _objects(value: Any) -> list[dict[str, Any]]:
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


def _text(value: Any) -> str | None:
    return value.strip() or None if isinstance(value, str) else None


def _first_eep(device: Mapping[str, Any]) -> str | None:
    eeps = _objects(device.get("eeps"))
    return _text(eeps[0].get("eep")) if eeps else None


def _parameters(document: Any) -> dict[str, Any]:
    """Return key and value of a ``configuration`` block."""
    block = _object(_object(document).get("configuration"))
    return {
        entry["key"]: entry["value"]
        for entry in _objects(block.get("parameters"))
        if isinstance(entry.get("key"), str)
        and isinstance(entry.get("value"), (str, int, float))
    }


def _links(document: Any) -> dict[str, list[Link]]:
    """Return both sides of a ``linkTables`` block."""
    block = _object(_object(document).get("linkTables"))
    return {
        side: [e for e in _objects(block.get(side)) if _text(e.get("deviceId"))]
        for side in SIDES
    }


def saved_devices(backup: Mapping[str, Any]) -> dict[str, SavedDevice]:
    """Read the devices of a backup; radio reads win over the gateway's cache."""
    info = _object(backup.get("system_info"))
    own = _text(_object(info.get("systemInfo")).get("eurid"))
    gateway_ids = {MASKED_GATEWAY_ID, (own or MASKED_GATEWAY_ID).casefold()}
    radio = _object(backup.get("radio_reads"))
    found: dict[str, SavedDevice] = {}
    for device in _objects(backup.get("devices")):
        if (key := device_id(device)) is None:
            continue
        read = _object(radio.get(key))
        links = _links(read.get("linkTables") if "linkTables" in read else device)
        found[key] = SavedDevice(
            device_id=key,
            name=_text(device.get("friendlyId")),
            location=_text(device.get("location")),
            eep=_first_eep(device),
            actuator=is_actuator(device),
            parameters=_parameters(read.get("configuration")) or _parameters(device),
            # The link to the gateway of that time: learning in created the one
            # to the present gateway.
            links={
                side: [
                    e for e in entries if e["deviceId"].casefold() not in gateway_ids
                ]
                for side, entries in links.items()
            },
        )
    return found


def _link_parameters(link: Link) -> dict[str, Any]:
    return {str(p.get("key")): p.get("value") for p in _objects(link.get("parameters"))}


def _link_identity(link: Any) -> tuple[Any, ...] | None:
    """Tell links apart: a wall switch may be linked once per rocker."""
    if not isinstance(link, dict) or not isinstance(link.get("deviceId"), str):
        return None
    return (
        link["deviceId"].casefold(),
        link.get("eep"),
        link.get("channel"),
        _link_parameters(link).get("rocker"),
    )


def _clean_link(link: Link) -> Link | None:
    """Return a saved link with checked fields only, None if it is unusual."""
    parameters = link.get("parameters", [])
    if (
        link.keys() - LINK_FIELDS - LINK_NOTES
        or not DEVICE_ID_RE.fullmatch(link["deviceId"])
        or not isinstance(link.get("eep"), str)
        or not EEP_RE.fullmatch(link["eep"])
        or not isinstance(link.get("channel", 0), (int, str))
        or not isinstance(parameters, list)
    ):
        return None
    for entry in parameters:
        if (
            not isinstance(entry, dict)
            or entry.keys() - LINK_PARAMETER_FIELDS - LINK_PARAMETER_NOTES
            or not isinstance(entry.get("key"), str)
            or not isinstance(entry.get("value"), (str, int, float))
        ):
            return None
    clean: Link = {
        key: link[key] for key in ("deviceId", "eep", "channel") if key in link
    }
    if "parameters" in link:
        clean["parameters"] = [
            {"key": entry["key"], "value": entry["value"]} for entry in parameters
        ]
    return clean


def _describe_link(link: Link) -> str:
    """Name everything that is written for a link."""
    parts = [str(link["eep"])]
    if "channel" in link:
        parts.append(f"Kanal {link['channel']}")
    parts.extend(
        f"Wippe {value}" if key == "rocker" else f"{key} = {value}"
        for key, value in _link_parameters(link).items()
    )
    return f"{link['deviceId']} ({', '.join(parts)})"


def merge_links(
    current: Iterable[Any], saved: Iterable[Link]
) -> tuple[list[Any], list[str], list[str]]:
    """Add saved links to the current ones, which stay as they are.

    Returns the links, what was added and what is left to the user.
    """
    merged = list(current)
    changes: list[str] = []
    manual: list[str] = []
    for link in saved:
        same = [m for m in merged if _link_identity(m) == _link_identity(link)]
        if any(_link_parameters(m) == _link_parameters(link) for m in same):
            continue
        if (clean := _clean_link(link)) is None:
            manual.append(
                f"{link['deviceId']} enthält unbekannte Angaben, bitte von Hand "
                "verknüpfen."
            )
        elif same:
            manual.append(
                f"{_describe_link(clean)} ist schon mit anderen Werten verknüpft, "
                "bitte von Hand prüfen."
            )
        else:
            merged.append(clean)
            changes.append(f"{_describe_link(clean)} ergänzen")
    return merged, changes, manual


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _same(one: Any, other: Any, step: float = 0.0) -> bool:
    if _is_number(one) and _is_number(other):
        return bool(abs(one - other) <= max(step / 2, 1e-6))
    return type(one) is type(other) and bool(one == other)


def _allowed(value: Any, choices: list[dict[str, Any]]) -> tuple[bool, float]:
    """Return whether the catalog lists ``value``, and the step of its range."""
    for choice in choices:
        area = _object(choice.get("range"))
        low, high = area.get("min"), area.get("max")
        if (
            _is_number(value)
            and isinstance(low, (int, float))
            and isinstance(high, (int, float))
            and low <= value <= high
        ):
            step = area.get("step")
            return True, float(step) if isinstance(step, (int, float)) else 0.0
        if "value" in choice and _same(choice["value"], value):
            return True, 0.0
    return False, 0.0


async def async_plan(
    coordinator: OpusGreenNetCoordinator, saved: SavedDevice, present: dict[str, Any]
) -> DevicePlan:
    """Compare one device with the backup; reads only.

    ``present`` is the device object the gateway lists now.
    """
    raw_id = str(present["deviceId"])
    plan = DevicePlan(raw_id, saved.name or raw_id)
    if saved.eep != (eep := _first_eep(present)):
        plan.errors.append(
            f"Das Gerät ist mit einem anderen Profil angelernt ({eep}) als in der "
            f"Sicherung ({saved.eep}). Es wird nichts geschrieben."
        )
        return plan
    if saved.name and saved.name != _text(present.get("friendlyId")):
        plan.name = saved.name
        plan.changes.append(f"Name: {present.get('friendlyId')} → {saved.name}")
    if saved.location and saved.location != _text(present.get("location")):
        plan.manual.append(
            f"Raum „{saved.location}“ im Gateway von Hand setzen, das Gateway "
            "nimmt ihn hier nicht an."
        )
    if saved.actuator:
        await _plan_parameters(coordinator, saved, plan)
        await _plan_links(coordinator, saved, plan)
    elif saved.parameters:
        plan.manual.append(
            "Einstellungen dieses Sensors von Hand prüfen: Er schläft meist und ist "
            "per Funk nicht verlässlich erreichbar."
        )
    return plan


async def _plan_parameters(
    coordinator: OpusGreenNetCoordinator, saved: SavedDevice, plan: DevicePlan
) -> None:
    if not saved.parameters:
        return
    try:
        current = _parameters(
            await coordinator.async_get_device_configuration(plan.device_id)
        )
        different = {
            key: value
            for key, value in saved.parameters.items()
            if key not in READ_ONLY_PARAMETERS
            and not (key in current and _same(current[key], value))
        }
        if not different:
            return
        document = await coordinator.async_get_device_parameters(plan.device_id)
    except (HomeAssistantError, OpusApiError) as err:
        plan.errors.append(f"Einstellungen nicht lesbar: {err}")
        return
    catalog = {
        entry.get("key"): _objects(entry.get("values"))
        for entry in _objects(document.get("parameters"))
    }
    for key, value in different.items():
        name = PARAMETER_NAMES.get(key, key)
        allowed, step = _allowed(value, catalog.get(key, []))
        if key not in current or not allowed:
            plan.manual.append(
                f"{name} = {value}: nimmt das Gerät so nicht an, bitte von Hand prüfen."
            )
        elif not _same(current[key], value, step):
            plan.parameters[key] = value
            plan.changes.append(f"{name}: {current[key]} → {value}")


async def _plan_links(
    coordinator: OpusGreenNetCoordinator, saved: SavedDevice, plan: DevicePlan
) -> None:
    if not any(saved.links.values()):
        return
    try:
        document = await coordinator.async_get_device_link_tables(
            plan.device_id, mask=False
        )
    except (HomeAssistantError, OpusApiError) as err:
        plan.errors.append(f"Verknüpfungen nicht lesbar: {err}")
        return
    block: Any = document.get("linkTables")
    if not isinstance(block, dict) or not all(
        isinstance(block.get(side, []), list) for side in SIDES
    ):
        # Unreadable is not the same as empty: never write over it.
        plan.errors.append("Verknüpfungen nicht lesbar: unerwartete Antwort.")
        return
    # As the device holds them, nothing left out.
    current: dict[str, list[Any]] = {side: block.get(side, []) for side in SIDES}
    tables: dict[str, list[Link]] = {}
    changed = False
    for side, title in zip(SIDES, ("Taster/Sensor", "Empfänger"), strict=True):
        tables[side], changes, manual = merge_links(current[side], saved.links[side])
        plan.changes.extend(f"{title} {line}" for line in changes)
        plan.manual.extend(f"{title} {line}" for line in manual)
        changed = changed or bool(changes)
    if changed:
        plan.tables = tables


async def async_apply(
    coordinator: OpusGreenNetCoordinator, plan: DevicePlan, say: Say
) -> list[str]:
    """Write one checked plan; return what failed. Nothing is repeated."""
    errors: list[str] = []

    async def write(title: str, request: Any) -> None:
        try:
            await request
        except (HomeAssistantError, OpusApiError) as err:
            errors.append(f"{title}: {err}")
        else:
            say(f"  {title} gesendet")

    device = plan.device_id
    if plan.name is not None:
        await write("Name", coordinator.async_rename_gateway_device(device, plan.name))
    if plan.parameters:
        parameters: list[Any] = [
            {"key": key, "value": value} for key, value in plan.parameters.items()
        ]
        await write(
            "Einstellungen",
            coordinator.async_set_device_configuration(
                device, {"configuration": {"parameters": parameters}}
            ),
        )
    if plan.tables is not None:
        tables: dict[str, Any] = dict(plan.tables)
        await write(
            "Verknüpfungen", coordinator.async_set_device_link_tables(device, tables)
        )
    return errors


async def async_present_devices(
    coordinator: OpusGreenNetCoordinator,
) -> dict[str, dict[str, Any]]:
    """Return the devices the gateway knows now (no radio), by upper-case ID."""
    document: dict[str, Any] = dict(await coordinator.client.async_get("/devices"))
    return {
        key: device
        for device in _objects(document.get("devices"))
        if (key := device_id(device)) is not None
    }


async def async_present_device(
    coordinator: OpusGreenNetCoordinator, raw_id: str
) -> dict[str, Any] | None:
    """Return one device as the gateway lists it now (no radio)."""
    document: dict[str, Any] = dict(
        await coordinator.client.async_get(OpusGatewayClient.device_path(raw_id))
    )
    device = _object(document.get("device"))
    return device if device_id(device) else None
