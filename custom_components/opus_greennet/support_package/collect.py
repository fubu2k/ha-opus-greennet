"""Collect what the support package says, as codes and values.

Only fields that are named here are read from the answers of the gateway, never a
whole block: they hold keys and passwords, and a new firmware can add more.
"""

from __future__ import annotations

import logging
import re
from collections import Counter
from collections.abc import Collection, Iterable, Mapping
from contextlib import suppress
from datetime import timedelta
from typing import TYPE_CHECKING, Any, Final

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from ..api import (
    GENERATION_LEGACY,
    OpusApiError,
    OpusGatewayClient,
    OpusResponseError,
)
from ..config_backup.emergency_sheet import RAMP, article, id_ending, natural_key
from ..config_backup.gateway_engine import as_object, as_objects
from ..config_backup.saved_device import (
    PARAMETER_NAMES,
    SavedDevice,
    async_places,
    device_labels,
    link_parameters,
    saved_devices,
    value_text,
)
from ..const import CONF_EAG_ID, CONF_GENERATION, DOMAIN, log_text
from ..coordinator import JOURNAL_TEXT_LENGTH, OpusGreenNetCoordinator
from ..link_plan.plan import async_build_plan
from ..page_log import error_text
from ..protocol import metadata_text
from ..reception_days import median
from ..system_check.checks import (
    BROADCAST_ID,
    gateway_addresses,
    is_actuator,
    last_contact,
    usable_dbm,
)
from ..system_check.reception import RATED_DAYS, reception_of
from ..system_check.telegrams import telegram_log

if TYPE_CHECKING:
    from .. import OpusGreenNetConfigEntry

type Row = dict[str, Any]

LONGEST_VALUE: Final = 120
MOST_SERVICES: Final = 40
FAILED: Final = frozenset(
    {
        "aborted",
        "auth_rejected",
        "connection_error",
        "error",
        "failed",
        "rejected",
        "timeout",
    }
)
_LOGGER = logging.getLogger(__name__)

# What devices reported on their own, kept among the requests.
REPORTED: Final = frozenset({"feedback", "reman_session"})
# What the gateway tells about itself, by its name there.
INFO_FIELDS: Final = (
    "version",
    "os",
    "productId",
    "frequency",
    "appVersion",
    "apiVersion",
    "appDescription",
    "receiveCounter",
    "averageDbm",
    "wMBusMode",
)
LINK_PARAMETERS: Final = frozenset(
    {
        "centralDown",
        "centralOff",
        "centralOn",
        "centralUp",
        "channel",
        "illuminationThreshold",
        "rocker",
        "smartMotionSensor",
    }
)
CONTROL_RE: Final = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]+")
ADDRESS_RE: Final = re.compile(
    r"\b(?:\d{1,3}\.){3}\d{1,3}\b|(?<![\w:])(?:[0-9a-f]{0,4}:){2,}[0-9a-f]{0,4}",
    re.IGNORECASE,
)
# What is left of an address at the end of a text that was cut.
ADDRESS_START_RE: Final = re.compile(
    r"\b(?:(?:\d{1,3}\.){1,3}\d{0,3}|[0-9a-f]{1,4}:[0-9a-f]{0,4})$", re.IGNORECASE
)


def short(value: object, longest: int = LONGEST_VALUE) -> str:
    """Return a value of the gateway as one short line."""
    return CONTROL_RE.sub(" ", metadata_text(value)).strip()[:longest]


def gateway_ids(hass: HomeAssistant) -> set[str]:
    """Return the IDs of all gateways that are set up here."""
    return {
        str(entry.data[CONF_EAG_ID]).upper()
        for entry in hass.config_entries.async_entries(DOMAIN)
        if entry.data.get(CONF_EAG_ID)
    }


def gateway_data(
    entry: OpusGreenNetConfigEntry,
    coordinator: OpusGreenNetCoordinator | None,
    check: Mapping[str, Any],
) -> dict[str, Any]:
    """Return what is known about the gateway itself."""
    data: dict[str, Any] = {
        "title": entry.title,
        "id_ending": id_ending(entry.data.get(CONF_EAG_ID)),
        "access": entry.data.get(CONF_GENERATION, GENERATION_LEGACY),
        # Why there is no fresh list of devices; None if there is one.
        "reason": check["reason"],
        "loaded": coordinator is not None,
        "info": {},
        "services": [],
        "hardware": [],
    }
    if coordinator is None:
        return data
    info = coordinator.gateway_info
    stream = coordinator.stream_diagnostics()
    return data | {
        "info": {key: text for key in INFO_FIELDS if (text := short(info.get(key)))},
        "info_read_at": coordinator.gateway_info_read_at,
        "uptime_seconds": coordinator.gateway_uptime,
        "services": [
            {
                "name": short(service.get("featureId")),
                "version": short(service.get("version")),
                "state": short(service.get("state")),
                "activated": service.get("isActivated") is True,
            }
            for service in as_objects(info.get("processes"))[:MOST_SERVICES]
        ],
        "hardware": [
            {
                "name": short(item.get("hardwareId")),
                "status": short(item.get("status")),
            }
            for item in as_objects(info.get("supportedHardware"))[:MOST_SERVICES]
        ],
        "outages": coordinator.outages,
        "stream": {
            key: stream[key] for key in ("connected", "reconnects", "limit_rejections")
        },
    }


def device_rows(
    hass: HomeAssistant,
    entry: OpusGreenNetConfigEntry,
    coordinator: OpusGreenNetCoordinator | None,
    check: Mapping[str, Any],
) -> list[Row]:
    """Return a line for each device, by room and name.

    Without a fresh list from the gateway they are those Home Assistant knows.
    """
    if coordinator is None:
        return []
    received = {
        device["device_id"]: device
        for device in reception_of(hass, entry, coordinator, gateway_ids(hass))[
            "devices"
        ]
    }
    listed: Iterable[Mapping[str, Any]] = (
        received.values() if check["devices"] is None else check["devices"]
    )
    rows = [
        _device_row(coordinator, found, received.get(found["device_id"], {}))
        for found in listed
    ]
    rows.sort(
        key=lambda row: (
            not row["room"],
            natural_key(row["room"]),
            natural_key(row["name"]),
        )
    )
    return rows


def _device_row(
    coordinator: OpusGreenNetCoordinator,
    found: Mapping[str, Any],
    received: Mapping[str, Any],
) -> Row:
    device_id: str = found["device_id"]
    values = received.get("values", {})
    row: Row = {
        "device_id": device_id,
        "name": found["name"],
        "room": found["room"],
        "status": found.get("status"),
        "findings": [
            {
                "code": finding["code"],
                "status": finding["status"],
                "values": finding["values"],
                "accepted": finding["accepted"],
            }
            for finding in found.get("findings", [])
        ],
        "last_contact": found.get("last_contact"),
        "dbm": found.get("dbm"),
        # The median of the last days, by the way the telegrams came.
        "rated_days": RATED_DAYS,
        "direct_dbm": values.get("direct_dbm"),
        "repeater_dbm": values.get("repeater_dbm"),
        "telegrams": values.get("telegrams", 0),
        "product": "",
        "product_id": "",
        "article": "",
        "article_status": "",
        "eep": "",
        "software": "",
        "hardware": "",
        "manufacturer": "",
        "repeater": None,
        "actuator": False,
        "outputs": None,
        "remote_management": None,
        "settings_read_at": None,
        "blind_times": [],
    }
    if (device := coordinator.get_device(device_id)) is None:
        return row
    number, status = article(
        SavedDevice(
            device_id=device_id,
            name=None,
            location=None,
            eep=None,
            actuator=True,
            parameters={},
            links={},
            product_id=device.product_id,
        )
    )
    channel = device.channels.get(0)
    if "last_contact" not in found:
        # The gateway did not answer: what Home Assistant heard before.
        contact = last_contact(device)
        row["last_contact"] = contact.isoformat() if contact else None
        row["dbm"] = usable_dbm(device)
    return row | {
        "product": short(coordinator.device_model(device)),
        "product_id": short(device.product_id),
        "article": number,
        "article_status": status,
        "eep": short(device.primary_eep),
        "software": short(device.software_revision),
        "hardware": short(device.hardware_revision),
        "manufacturer": short(device.manufacturer),
        "actuator": is_actuator(device),
        "outputs": device.channel_count,
        "remote_management": device.reman_state,
        "settings_read_at": (
            device.settings_read_at.isoformat() if device.settings_read_at else None
        ),
        # A wrong travel time is the usual reason for a wrong position.
        "blind_times": [
            {
                "output": number + 1,
                "travel": output.vertical_movement_time,
                "holding": output.max_holding_time,
                "rotation": output.rotation_time,
            }
            for number, output in sorted(device.channels.items())
        ]
        if device.entity_type == "cover"
        else [],
        "repeater": channel.repeater if channel else None,
    }


def device_links(
    hass: HomeAssistant, entry: OpusGreenNetConfigEntry, rows: Mapping[str, Row]
) -> Row:
    """Return which device controls which, as the gateway last read it.

    The link plan shortens the addresses of whatever nobody knows, and leaves out
    the gateways.
    """
    plan = next(
        (each for each in async_build_plan(hass) if each["entry_id"] == entry.entry_id),
        None,
    )
    if plan is None:
        return {"links": [], "unread": []}
    nodes = {
        node["key"]: {
            "id": node["id"],
            # The same as everywhere else in the report.
            "name": rows.get(node["id"], node)["name"] or "",
            "room": rows[node["id"]]["room"] if node["id"] in rows else node["area"],
            "state": node["state"],
        }
        for node in plan["devices"]
    }
    return {
        "links": [
            {
                "from": nodes[link["source"]],
                "to": nodes[link["target"]],
                # Whose table holds it: the one that is controlled, or the sender.
                "held_by": "to" if link["direction"] == "listens" else "from",
                "eep": short(link["eep"]),
                "rocker": short(link["rocker"]),
                "channel": short(link["channel"]),
                "roles": link["roles"],
                # Named without their value: it could be a code.
                "other": [short(key) for key, _ in link["other"]],
            }
            for link in plan["links"]
        ],
        "unread": [
            node["key"]
            for node in plan["devices"]
            if node["tables_expected"] and not node["tables_known"]
        ],
    }


def request_results(coordinator: OpusGreenNetCoordinator | None) -> dict[str, Any]:
    """Return how the last radio requests ended, and those that failed."""
    journal = coordinator.radio_journal() if coordinator else []
    asked = [entry for entry in journal if entry.get("request") not in REPORTED]
    failed = [entry for entry in asked if entry.get("outcome") in FAILED]
    fields = (
        "at",
        "device_id",
        "request",
        "priority",
        "outcome",
        "http_status",
        "gateway_status",
        "gateway_code",
        "duration_ms",
        "waited_ms",
    )
    host = coordinator.client.host if coordinator else ""
    return {
        "total": len(asked),
        "failed": len(failed),
        "outcomes": dict(Counter(str(entry.get("outcome")) for entry in asked)),
        "by_device": _by_device(asked, failed),
        # Newest first. What was sent is left out: it could be a code.
        "failures": [
            {
                **{field: entry.get(field) for field in fields},
                # Before it is cut: half an address would no longer be found.
                "message": short(_without_host(str(entry.get("message") or ""), host)),
            }
            for entry in reversed(failed)
        ],
    }


def _by_device(
    asked: list[dict[str, object]], failed: list[dict[str, object]]
) -> list[Row]:
    """Return the devices with failed requests, the worst first."""
    total = Counter(str(entry["device_id"]) for entry in asked)
    return [
        {
            "device_id": device_id,
            "failed": count,
            "total": total[device_id],
            "answers": dict(
                Counter(
                    # The code says why, the status only that it failed.
                    str(
                        entry.get("gateway_code")
                        or entry.get("gateway_status")
                        or entry.get("outcome")
                    )
                    for entry in failed
                    if entry["device_id"] == device_id
                )
            ),
        }
        for device_id, count in Counter(
            str(entry["device_id"]) for entry in failed
        ).most_common()
    ]


def _without_host(text: str, host: str) -> str:
    """Return a message without where the gateway is, also where it was cut."""
    if host:
        text = re.sub(re.escape(host), "<host>", text, flags=re.IGNORECASE)
    text = ADDRESS_RE.sub("<host>", text)
    # The journal cuts its texts as well, so an address can end in the middle.
    if len(text) >= JOURNAL_TEXT_LENGTH:
        text = ADDRESS_START_RE.sub("<host>", text)
    return text


async def async_affected(
    hass: HomeAssistant,
    entry: OpusGreenNetConfigEntry,
    coordinator: OpusGreenNetCoordinator,
    row: Row,
    *,
    ask: bool,
) -> tuple[dict[str, Any], bool]:
    """Read what the gateway keeps about one device; nothing is sent by radio.

    The second value says whether the gateway can still be asked: one that does
    not answer would take a timeout for each request and each device.
    """
    device_id: str = row["device_id"]
    today = dt_util.now().date()
    result: dict[str, Any] = {
        "device_id": device_id,
        # None where the gateway did not answer.
        "settings": None,
        "other_settings": [],
        "links": None,
        "log": None,
        "days": [
            {
                "date": day.isoformat(),
                "direct": _strengths(readings.direct),
                "repeater": _strengths(readings.repeater),
            }
            for day, readings in coordinator.reception_days.of(device_id, today).items()
            if today - day < timedelta(days=2 * RATED_DAYS)
        ],
    }
    if not (ask and coordinator.available):
        return result, False
    try:
        with suppress(OpusResponseError):
            document = await coordinator.client.async_get(
                OpusGatewayClient.device_path(device_id)
            )
            result |= _settings_and_links(hass, entry, coordinator, document)
        with suppress(OpusResponseError):
            result["log"] = telegram_log(
                await coordinator.async_read_telegrams(device_id)
            )
    except OpusApiError as err:
        _LOGGER.debug(
            "Support package: %s was not read: %s",
            log_text(device_id),
            error_text(hass, err),
        )
        # No answer, or none for this session: the next device fares no better.
        return result, False
    return result, True


def _settings_and_links(
    hass: HomeAssistant,
    entry: OpusGreenNetConfigEntry,
    coordinator: OpusGreenNetCoordinator,
    document: Mapping[str, Any],
) -> dict[str, Any]:
    """Return what is on the emergency sheet as well, read right now."""
    # Without the ID of the gateway: the link to it is kept and named as such.
    found = saved_devices({"devices": [as_object(document.get("device"))]})
    if not found:
        return {}
    device = next(iter(found.values()))
    settings = [
        {"key": key, "value": value, "unit": device.units.get(key)}
        for key, value in device.parameters.items()
        if _is_known_setting(key)
    ]
    labels = device_labels(found, async_places(hass, entry.entry_id))
    own = gateway_addresses(coordinator.eag_id, coordinator.gateway_info.get("baseId"))
    others = gateway_ids(hass) - own
    return {
        "settings": settings,
        # Named only: what a value this integration does not know says is open.
        "other_settings": [
            short(key) for key in device.parameters if not _is_known_setting(key)
        ],
        "links": {
            side: [
                _link(link, labels, coordinator.switch_names or {}, own, others)
                for link in links
            ]
            for side, links in device.links.items()
        },
    }


def _is_known_setting(key: str) -> bool:
    base = key.partition("#")[0]
    return base in PARAMETER_NAMES or base.startswith(RAMP)


def _link(
    link: dict[str, Any],
    labels: Mapping[str, str],
    switch_names: Mapping[str, str],
    own: Collection[str],
    others: Collection[str],
) -> dict[str, Any]:
    """Return a link with what is at its other end.

    Only the ID of a device is given in full. An address the gateway does not know
    can be a gateway that is out of use, also if the user has given it a name.
    """
    linked = str(link["deviceId"]).upper()
    if linked in own:
        kind = "own_gateway"
    elif linked in others:
        kind = "other_gateway"
    elif linked in labels or linked == BROADCAST_ID:
        kind = "device"
    else:
        kind = "named" if linked in switch_names else "unknown"
    return {
        "name": labels.get(linked) or switch_names.get(linked, ""),
        "device_id": linked if kind == "device" else id_ending(linked),
        "kind": kind,
        "eep": short(link.get("eep")),
        "channel": short(link.get("channel")),
        # A parameter that is not known is named without its value.
        "parameters": {
            short(key): short(value_text(value)) if key in LINK_PARAMETERS else None
            for key, value in link_parameters(link).items()
        },
    }


def _strengths(readings: Counter[int]) -> dict[str, int | None] | None:
    if not readings:
        return None
    return {
        "count": sum(readings.values()),
        "median": median(readings),
        "weakest": min(readings),
        "strongest": max(readings),
    }
