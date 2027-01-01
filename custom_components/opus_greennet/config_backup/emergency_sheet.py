"""The emergency sheet: what to know about each actuator when all else is gone.

It is made for paper. So it names no device key, no password and, of a gateway's
ID, which is its factory password, the last four characters only. Settings and link
details are printed only if they are listed here; anything else is left out. The
sheet is built from an opened backup for one answer and is never stored.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Mapping, Sequence
from itertools import combinations
from math import acos, atan2, cos, hypot, sin, tan
from typing import Any

from ..const import (
    ARTICLE_NUMBERS,
    D2_01_CHANNEL_COUNTS,
    DISCONTINUED_PRODUCT_IDS,
    EEP_MAPPINGS,
    SUCCESSOR_PRODUCT_IDS,
)
from ..protocol import MAX_SERIAL_NUMBER
from .gateway_engine import Places, as_object, firmware, source_eurid, stored_notes
from .saved_device import (
    PARAMETER_NAMES,
    ROCKER_VALUES,
    SENDER_EEPS,
    VALUE_NAMES,
    Link,
    SavedDevice,
    device_labels,
    link_parameters,
    parameter_name,
    rocker_text,
    saved_devices,
    setting_text,
    unknown_receivers,
    value_text,
)
from .texts import LANGUAGE, day_text, tr, when_text

# Beside PARAMETER_NAMES; a dimmer has one ramp for each rocker.
RAMP = "rampingTime"
HEATING_EEPS = ("A5-20-", "D1-4B-0", "D2-34-", "D2-35-")
ID_LENGTH = 8
# A short serial number would also be found in the middle of other texts.
MIN_SECRET = 6
DAY_RE = re.compile(r"\d{4}-\d\d-\d\d")
# How far apart the numbers on a floor plan are at least; one is 34 wide.
MARK_DISTANCE = 38
SPREAD_ROUNDS = 100


def gateway_secrets(backup: Mapping[str, Any]) -> list[str]:
    """Return what identifies the gateway of a backup and must not be printed."""
    info = as_object(as_object(backup.get("system_info")).get("systemInfo"))
    serial = str(info.get("serialNumber") or "").strip()
    # A text such as "unknown" is no serial number.
    found = (source_eurid(backup), serial if re.search(r"\d", serial) else None)
    return [
        value
        for value in found
        if value and MIN_SECRET <= len(value) <= MAX_SERIAL_NUMBER
    ]


def masked_texts(value: Any, mask: Callable[[str], str]) -> Any:
    """Return the sheet with every text masked; the names of its parts stay."""
    if isinstance(value, dict):
        return {key: masked_texts(item, mask) for key, item in value.items()}
    if isinstance(value, list):
        return [masked_texts(item, mask) for item in value]
    # The numbers of a drawing are no text.
    return mask(value) if isinstance(value, str) else value


def file_name(created: object, gateway: str, kind: str, secrets: list[str]) -> str:
    """Return the name for a file, without its ending: date, gateway and kind.

    The day is that of the backup. The title of a gateway can hold its whole ID, of
    which only the last four characters stay.
    """
    for secret in filter(None, secrets):
        gateway = re.sub(
            re.escape(secret), lambda found: found[0][-4:], gateway, flags=re.IGNORECASE
        )
    # Letters, digits and "_" are allowed on every system.
    gateway = re.sub(r"[\W_]+", "-", gateway).strip("-")[:60].strip("-")
    day = DAY_RE.match(when_text(created))
    return "_".join(filter(None, (day and day[0], gateway or "Gateway", kind)))


def id_ending(identifier: str | None) -> str:
    """Return the last four characters of an ID, nothing of a shorter one."""
    if identifier is None or len(identifier) < ID_LENGTH:
        return tr("unknown")
    return f"…{identifier[-4:]}"


def type_text(eep: str | None) -> str:
    """Name the kind of a device, with its profile."""
    if eep is None:
        return tr("unknown")
    kind = EEP_MAPPINGS.get(eep, ("", ""))[0]
    if eep.startswith(HEATING_EEPS):
        name = tr("Heating")
    elif eep in D2_01_CHANNEL_COUNTS:
        name = tr("Switch, {count} channels", count=D2_01_CHANNEL_COUNTS[eep])
    elif kind == "switch":
        name = tr("Switch")
    elif kind == "light":
        name = tr("Light or dimmer")
    elif kind == "cover":
        name = tr("Blind or shutter")
    elif kind == "event":
        name = tr("Wireless button")
    elif kind:
        name = tr("Sensor")
    else:
        return eep
    return f"{name} ({eep})"


def article(device: SavedDevice) -> tuple[str, str]:
    """Return the number to reorder a device, and whether it is still made.

    Both are empty for a product that is not known.
    """
    product = (device.product_id or "").upper()
    if (number := ARTICLE_NUMBERS.get(product)) is None:
        return "", ""
    if product not in DISCONTINUED_PRODUCT_IDS:
        return number, tr("current")
    if number in {
        other
        for key, other in ARTICLE_NUMBERS.items()
        if key not in DISCONTINUED_PRODUCT_IDS
    }:
        return number, tr(
            "older version, the newer one has the same number and is set up by hand"
        )
    successors = {
        ARTICLE_NUMBERS[key] for key in SUCCESSOR_PRODUCT_IDS.get(product, ())
    }
    if successors:
        numbers = ", ".join(sorted(successors))
        return number, tr("discontinued, successor {number}", number=numbers)
    return number, tr("discontinued")


def article_text(device: SavedDevice) -> str:
    """Return the article number in one text, with the status if it matters."""
    number, status = article(device)
    return f"{number} ({status})" if status not in ("", tr("current")) else number


def _setting(key: str, value: Any, unit: str) -> str:
    """Return a value as it can be read without knowing what the gateway writes."""
    if value == "off":
        return tr("Off")
    base = key.partition("#")[0]
    if VALUE_NAMES.get(base) is ROCKER_VALUES and not isinstance(value, str):
        # A bare number is in no list of the gateway. All 1-channel switches say 0
        # for rocker A, which is most likely not assigned (docs/devices.md).
        if base == "functionRockerA" and value == 0:
            return tr("probably inactive ({value})", value=value_text(value))
        return f"{tr('unknown')} ({value_text(value)})"
    return f"{setting_text(key, value)}{unit}"


def _repeater(mode: str) -> str:
    """Return the repeater mode in words."""
    names = {"off": tr("Off"), "level_1": tr("level 1"), "level_2": tr("level 2")}
    return names.get(mode, mode)


def settings_parts(device: SavedDevice) -> tuple[list[list[str]], str]:
    """Return names and values of the settings, and how many are not on the sheet."""
    shown, left = [], 0
    for key, value in device.parameters.items():
        base = key.partition("#")[0]
        if base in PARAMETER_NAMES or base.startswith(RAMP):
            if isinstance(value, float) and value.is_integer():
                value = int(value)
            unit = f" {device.units[key]}" if key in device.units else ""
            shown.append([parameter_name(key), _setting(key, value, unit)])
        elif base != "lastVerticalMovementTime":
            left += 1
    if device.repeater:
        shown.append([tr("Repeater"), _repeater(device.repeater)])
    return shown, tr("{count} more only in the backup", count=left) if left else ""


def settings_text(device: SavedDevice) -> str:
    """Return the settings in one text."""
    shown, more = settings_parts(device)
    texts = [f"{name}: {value}" for name, value in shown]
    return " · ".join([*texts, more] if more else texts)


def strangers(found: Mapping[str, SavedDevice], labels: Mapping[str, str]) -> set[str]:
    """Return the IDs, in upper case, of unknown devices that actuators report to.

    One of them can be a gateway that is no longer in use. It can be linked like a
    button as well, so its ID is cut there too.
    """
    tables = (device.links for device in found.values())
    return {key.upper() for key in unknown_receivers(tables, labels)}


def link_text(
    link: Link,
    side: str,
    labels: Mapping[str, str],
    gateways: Collection[str],
    unknown: Collection[str] = (),
) -> str:
    """Name the linked device and what the link does."""
    linked = link["deviceId"].upper()
    label = labels.get(linked)
    if linked in gateways:
        name = tr("another gateway ({ending})", ending=id_ending(linked))
    elif label:
        name = f"{label}, {linked}"
    elif linked in labels:
        # Known here, but without a name: it is no gateway.
        name = linked
    elif (
        side == "outbound"
        or linked in unknown
        or not str(link.get("eep")).startswith(SENDER_EEPS)
    ):
        name = tr("unknown device ({ending})", ending=id_ending(linked))
    else:
        name = linked
    parameters = link_parameters(link)
    details = []
    if (channel := link.get("channel", parameters.get("channel"))) is not None:
        details.append(tr("channel {channel}", channel=channel))
    if (rocker := parameters.get("rocker")) is not None:
        details.append(rocker_text(rocker))
    for key, text in (
        ("centralOn", tr("all on")),
        ("centralOff", tr("all off")),
        ("centralUp", tr("all blinds up")),
        ("centralDown", tr("all blinds down")),
        ("illuminationThreshold", tr("only when dark")),
        ("smartMotionSensor", tr("on at motion")),
    ):
        if value_text(parameters.pop(key, None)).lower() == "true":
            details.append(text)
    left = [
        value
        for key, value in parameters.items()
        if key not in ("channel", "rocker")
        and value_text(value).lower() not in ("false", "none")
    ]
    if left:
        details.append(tr("{count} more only in the backup", count=len(left)))
    return f"{name} ({', '.join(details)})" if details else name


def name_and_room(device: SavedDevice, places: Places) -> tuple[str, str]:
    """Return name and room as on the gateway, else as in Home Assistant."""
    here, area = places.get(device.device_id, (None, None))
    return device.name or here or device.device_id, device.location or area or ""


def natural_key(text: str) -> list[tuple[int, int, str]]:
    """Return a key that sorts "Blind 2" before "Blind 10"."""
    return [
        (0, int(part), "") if part.isdecimal() else (1, 0, part)
        for part in re.split(r"(\d{1,18})", text.casefold())
        if part
    ]


def _steps() -> list[str]:
    """Return what to do after everything has failed, in this order."""
    return [
        tr(
            "Check power, network and gateway. Wall switches and linked wireless "
            "buttons usually work even without gateway and Home Assistant."
        ),
        tr(
            "If Home Assistant is gone, install it again and restore its full "
            "backup. If the gateway is missing there, add it under Settings > "
            "Devices & services."
        ),
        tr(
            "Look which devices the gateway still knows. If all are there, go on "
            "with the last step."
        ),
        tr(
            "Turn on write access: Settings > Devices & services > Opus GreenNet "
            "Bridge > Configure > Write access to device settings."
        ),
        tr(
            "Learn in what is missing, room by room: at the gateway in Home "
            "Assistant press “Start learn mode”, then press the learn button on the "
            "device. Tick it off on this sheet."
        ),
        tr(
            "Open the page “Opus GreenNet Bridge” and there the gateway backup "
            "(opus-gateway-….ogwp, upload it if it is not listed). Select the "
            "devices, check, write back. This brings back names, settings and links."
        ),
        tr(
            "Set by hand: rooms, repeaters and sensors as on this sheet, heating "
            "calendars anew, and everything the page names as open. For a new "
            "actuator in place of a broken one, use “Replace an actuator” on that page."
        ),
        tr(
            "Last, check the Home Assistant backup on the same page and restore it. "
            "This brings back areas, helpers, automations and dashboards."
        ),
    ]


def _by_hand(output: Mapping[str, Any]) -> str:
    """Tell which buttons switch an output that needs no Home Assistant."""
    unsure = tr("Not certain, or not at all")
    # A lock is lifted some day, but the paper stays.
    blocked = output["blocked"]
    if not blocked and output["status"] not in ("works", "device", "partly"):
        return unsure
    texts = []
    # Wall switches first: people reach them first.
    for way in sorted(output["ways"], key=lambda way: way["kind"] == "own"):
        if not way["sure"] or way["kind"] not in ("own", "switch", "device"):
            continue
        source = way.get("source") or {}
        name = source.get("name") or source.get("id")
        if way["kind"] == "own":
            text = tr("button on the device")
        elif way["kind"] == "device":
            text = tr("button on “{name}”", name=name)
        else:
            text = tr("wall switch “{name}”", name=name)
        details = []
        if (rocker := way["rocker"]) not in (None, "all"):
            details.append(tr("rocker {value}", value=rocker))
        for effect, words in (
            ("on", tr("all on")),
            ("off", tr("all off")),
            ("up", tr("all blinds up")),
            ("down", tr("all blinds down")),
        ):
            if effect in way["effects"]:
                details.append(words)
        if not way["proof"]:
            details.append(tr("no press seen yet"))
        texts.append(f"{text} ({', '.join(details)})" if details else text)
    if texts and blocked:
        texts.append(tr("was locked on the day of printing"))
    text = "; ".join(texts) or unsure
    return text[:1].upper() + text[1:]


def by_hand(outputs: Collection[Mapping[str, Any]]) -> dict[str, Any]:
    """Return the table for the family: what works without Home Assistant."""
    rows = []
    for output in outputs:
        name = str(output["name"])
        if output["channel"] is not None:
            # Named like the entities, which count from 0.
            channel = tr("channel {channel}", channel=output["channel"] - 1)
            name = f"{name}, {channel}"
        rows.append([output["area"] or tr("Without room"), name, _by_hand(output)])
    rows.sort(key=lambda row: (natural_key(row[0]), natural_key(row[1])))
    return {
        "title": tr("How to switch without Home Assistant and gateway"),
        "text": tr(
            "As set up on the day of printing. Whether a button really works shows "
            "when you press it."
        ),
        "columns": [tr("Room"), tr("Name"), tr("Switch it here")],
        "rows": rows,
    }


# The trees of a garden are drawn, but not each of them is named.
TREE = re.compile(r"(?:Baum|Tree)(?: \d+)?", re.I)
# The place of the gateway on a floor plan, as the plans name it.
PLAN_GATEWAY = "gateway"
# A drawing is this wide; its height follows from the sheet of the plan.
PLAN_WIDTH = 1000


def _outline(corners: Sequence[Sequence[float]] | None, height: float) -> str | None:
    """Return the outline of a room that is no rectangle as an SVG path.

    The same shape as on the page: a third number of a corner says how far from
    it, as a share of the height, a curve begins.
    """
    if not corners:
        return None
    points = [(x * PLAN_WIDTH, y * height, *rounds) for x, y, *rounds in corners]
    steps = []
    for index, (x, y, *rounds) in enumerate(points):
        ends = (points[index - 1], points[(index + 1) % len(points)])
        lengths = [hypot(end[0] - x, end[1] - y) for end in ends]
        steps.append(f"{x:.1f} {y:.1f}")
        if not rounds or not rounds[0] or min(lengths) < 1:
            continue
        # Two curves share the wall between them.
        halves = [
            length / (2 if end[2:] else 1)
            for end, length in zip(ends, lengths, strict=True)
        ]
        reach = min(rounds[0] * height, *halves)
        (a, b), (c, d) = (
            ((end[0] - x) / length, (end[1] - y) / length)
            for end, length in zip(ends, lengths, strict=True)
        )
        angle = acos(max(-1.0, min(1.0, a * c + b * d)))
        if not 0.05 <= angle <= 3.1:
            continue
        radius, sweep = reach * tan(angle / 2), int(a * d - b * c < 0)
        steps[-1] = (
            f"{x + a * reach:.1f} {y + b * reach:.1f}"
            f"A{radius:.1f} {radius:.1f} 0 0 {sweep}"
            f" {x + c * reach:.1f} {y + d * reach:.1f}"
        )
    return f"M{'L'.join(steps)}Z"


def _label(room: Mapping[str, Any], height: float) -> list[float]:
    """Return where the name of a room begins: at its topmost corner on the left."""
    corners = room.get("corners") or [room["box"][:2]]
    x, y = min(((x, y) for x, y, *_ in corners), key=lambda place: (place[1], place[0]))
    return [round(x * PLAN_WIDTH + 10, 1), round(y * height + 28, 1)]


def _spread(places: Sequence[tuple[float, float]]) -> list[tuple[float, float]]:
    """Move numbers that would cover each other apart, a little at a time.

    Those with enough room stay exactly where the device is.
    """
    spread = list(places)
    for _ in range(SPREAD_ROUNDS):
        moved = False
        for one, other in combinations(range(len(spread)), 2):
            (x, y), (x2, y2) = spread[one], spread[other]
            distance = hypot(x2 - x, y2 - y)
            if distance >= MARK_DISTANCE - 0.1:
                continue
            moved = True
            # In the same place there is no direction: each pair takes its own.
            angle = atan2(y2 - y, x2 - x) if distance else float(one + other)
            across = (MARK_DISTANCE - distance) / 2 * cos(angle)
            down = (MARK_DISTANCE - distance) / 2 * sin(angle)
            spread[one] = (x - across, y - down)
            spread[other] = (x2 + across, y2 + down)
        if not moved:
            break
    return spread


def floor_plans(
    floors: Collection[Mapping[str, Any]], names: Mapping[str, tuple[str, str]]
) -> list[dict[str, Any]]:
    """Return the drawn floors for the sheet: rooms, numbered devices and their list.

    ``names`` gives name and type by upper-case device ID. Only the drawing is
    printed, never the picture that was uploaded. A floor without rooms and
    without devices is left out.
    """
    plans = []
    for floor in floors:
        height = PLAN_WIDTH / floor["ratio"]
        rooms: list[dict[str, Any]] = [
            {
                "name": "" if TREE.fullmatch(room["name"]) else room["name"],
                "label": _label(room, height),
                "box": [
                    round(share * (PLAN_WIDTH, height)[index % 2], 1)
                    for index, share in enumerate(room["box"])
                ],
                "path": _outline(room.get("corners"), height),
            }
            for room in floor["rooms"]
        ]
        placed = sorted(
            (
                (at[1] * height, at[0] * PLAN_WIDTH, key)
                for key, at in floor["places"].items()
                if key == PLAN_GATEWAY or key in names
            ),
        )
        marks, legend = [], []
        spread = _spread([(x, y) for y, x, _ in placed])
        for number, ((_, _, key), (x, y)) in enumerate(
            zip(placed, spread, strict=True), start=1
        ):
            name, kind = (tr("Gateway"), "") if key == PLAN_GATEWAY else names[key]
            marks.append({"number": str(number), "at": [round(x, 1), round(y, 1)]})
            legend.append([str(number), name, kind])
        if not rooms and not marks:
            continue
        # Only the part that is drawn, so that it fills the page.
        xs = [x for room in rooms for x in room["box"][::2]]
        ys = [y for room in rooms for y in room["box"][1::2]]
        xs += [mark["at"][0] for mark in marks]
        ys += [mark["at"][1] for mark in marks]
        # Room for a device that sits on the edge.
        edge = 30
        left, top = min(xs) - edge, min(ys) - edge
        plans.append(
            {
                "title": " · ".join(filter(None, (floor.get("unit"), floor["name"]))),
                "view": [
                    round(left, 1),
                    round(top, 1),
                    round(max(xs) + edge - left, 1),
                    round(max(ys) + edge - top, 1),
                ],
                "rooms": rooms,
                "marks": marks,
                "legend": legend,
            }
        )
    return plans


def emergency_sheet(
    backup: Mapping[str, Any],
    places: Places,
    gateways: Collection[str],
    own_notes: Mapping[str, str] | None = None,
    outputs: Collection[Mapping[str, Any]] = (),
    floors: Collection[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """Return the texts of the sheet, in the language of the request.

    ``gateways`` are the IDs of the gateways that are set up here, in upper case.
    ``own_notes`` are the notes in Home Assistant, by upper-case device ID, and
    ``outputs`` what the page about a failure lists for this gateway today.
    ``floors`` are the floor plans of this gateway as they are today.
    """
    found = saved_devices(backup)
    labels = device_labels(found, places)
    unknown = strangers(found, labels)
    notes = stored_notes(backup)
    rooms: dict[str, list[dict[str, Any]]] = {}
    others = []
    names: dict[str, tuple[str, str]] = {}
    for key, device in found.items():
        here = places.get(key, (None, None))[0]
        name, room = name_and_room(device, places)
        names[key.upper()] = (name, type_text(device.eep))
        entry: dict[str, Any] = {
            "name": name,
            "type": type_text(device.eep),
            "id": key,
        }
        if not device.actuator:
            texts = [settings_text(device)]
            if number := article_text(device):
                texts.insert(0, f"{tr('Article number')}: {number}")
            settings = " · ".join(filter(None, texts))
            others.append({**entry, "room": room, "settings": settings})
            continue
        entry["values"], entry["more"] = settings_parts(device)
        lines = []
        for side, title in (
            ("inbound", tr("Switched by")),
            ("outbound", tr("Reports to")),
        ):
            texts = [
                link_text(link, side, labels, gateways, unknown)
                for link in device.links[side]
            ]
            lines.append((title, "; ".join(texts)))
        lines.insert(0, (tr("Article number"), article_text(device)))
        if here and here.strip() != name:
            lines.insert(0, (tr("In Home Assistant"), here))
        lines.append((tr("Note"), " ".join(notes.get(key, []))))
        own = " ".join((own_notes or {}).get(key.upper(), "").split())
        lines.append((tr("Your note"), own))
        entry["lines"] = [[title, text] for title, text in lines if text]
        rooms.setdefault(room, []).append(entry)
    for devices in rooms.values():
        devices.sort(key=lambda entry: natural_key(entry["name"]))
    others.sort(
        key=lambda entry: (natural_key(entry["room"]), natural_key(entry["name"]))
    )
    created = day_text(backup.get("created"))
    warnings = []
    if backup.get("interrupted"):
        warnings.append(
            tr("This backup is incomplete: the gateway stopped answering meanwhile.")
        )
    if not backup.get("radio"):
        warnings.append(
            tr(
                "The values are what the gateway had stored. They were not read from "
                "the actuators by radio."
            )
        )
    return {
        "language": LANGUAGE.get(),
        "title": tr("Emergency sheet for OPUS actuators"),
        "page_line": tr("Emergency sheet, backup of {date}", date=created),
        "facts": [
            [tr("Backup of"), created],
            [tr("Gateway firmware"), firmware(backup) or tr("unknown")],
            [tr("Gateway ID"), id_ending(source_eurid(backup))],
            [tr("Devices that switch"), str(sum(map(len, rooms.values())))],
        ],
        "warnings": warnings,
        "steps_title": tr("After a total failure, in this order"),
        "steps": _steps(),
        "blanks": [
            tr("The backup file is here:"),
            tr("The password of the backup is kept here (do not write it down here):"),
        ],
        "by_hand": by_hand(outputs),
        "plans_title": tr("Where the devices are"),
        "plans_text": tr(
            "The numbers are explained below each plan. A device that is on no "
            "plan is only in the lists."
        ),
        "plans_columns": [tr("No."), tr("Name"), tr("Type")],
        "plans": floor_plans(floors, names),
        "rooms_title": tr("Actuators by room"),
        "rooms": [
            {"name": room or tr("Without room"), "devices": rooms[room]}
            # Those without a room come last.
            for room in sorted(rooms, key=lambda room: (not room, natural_key(room)))
        ],
        "others_title": tr("Buttons, sensors and other devices"),
        "others_columns": [tr("Name"), tr("Room"), tr("Type"), tr("Device ID")],
        "others": others,
        "footer": tr("This sheet holds no keys and no passwords."),
    }
