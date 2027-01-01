"""Put the support package into words: an overview and the technical details."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Collection, Iterable, Mapping
from typing import Any, Final

from homeassistant.util import dt as dt_util

from ..config_backup.emergency_sheet import natural_key
from ..config_backup.saved_device import parameter_name, setting_text
from ..config_backup.texts import when_text
from ..const import SIGNAL_GOOD_DBM, SIGNAL_POOR_DBM
from ..system_check.checks import WEAK_ACTUATOR_DBM
from .collect import Row
from .texts import ENGLISH, say

type Section = dict[str, Any]

MOST_FAILURES: Final = 40
MOST_TELEGRAMS: Final = 60
# States of the remote management in which a device cannot be read or set by radio.
LOCKED: Final = frozenset(
    {
        "invalid_product_id",
        "no_response",
        "unlock_failed",
        "unsupported_eep",
        "unsupported_product_id",
        "wrong_secure_code",
    }
)


def _section(title: str, *blocks: Section | None) -> Section:
    return {"title": title, "blocks": [block for block in blocks if block]}


def _text(text: str) -> Section:
    return {"type": "text", "text": text}


def _facts(*pairs: tuple[str, object]) -> Section | None:
    """Return names and values; what is not known is left out."""
    rows = [[say(key), str(value)] for key, value in pairs if value not in ("", None)]
    return {"type": "facts", "rows": rows} if rows else None


def _table(columns: Iterable[str], rows: list[list[str]]) -> Section | None:
    if not rows:
        return None
    return {"type": "table", "columns": [say(key) for key in columns], "rows": rows}


def _clock(value: object) -> str:
    """Return a time with its seconds, as the clock shows it here."""
    time = dt_util.parse_datetime(value) if isinstance(value, str) else None
    return f"{dt_util.as_local(time):%Y-%m-%d %H:%M:%S}" if time else say("unknown")


def _finding_text(finding: Mapping[str, Any]) -> str:
    values = {
        key: say("unknown") if value is None else value
        for key, value in finding["values"].items()
    }
    text = say(f"find_{finding['code']}", **values)
    return f"{text} ({say('accepted')})" if finding["accepted"] else text


def _reception_text(row: Row) -> str:
    texts = [
        say(f"reception_{way}", dbm=row[f"{way}_dbm"])
        for way in ("direct", "repeater")
        if row[f"{way}_dbm"] is not None
    ]
    if not texts and row["dbm"] is not None:
        texts = [say("reception_last", dbm=row["dbm"])]
    return ", ".join(texts) or say("unknown")


def _article_text(row: Row) -> str:
    return " ".join(
        filter(
            None,
            (row["article"], row["article_status"] and f"({row['article_status']})"),
        )
    )


def _state_text(gateway: Mapping[str, Any]) -> str:
    return say(f"state_{gateway['reason'] or 'ok'}")


def overview(data: Mapping[str, Any]) -> list[Section]:
    """Return the part for somebody who helps on the phone or on site."""
    gateway, devices = data["gateway"], data["devices"]
    open_rows = [
        (row, texts)
        for row in devices
        if (
            texts := [
                _finding_text(finding)
                for finding in row["findings"]
                if not finding["accepted"] and finding["status"] != "ok"
            ]
        )
    ]
    # Problems first, else by room.
    open_rows.sort(key=lambda item: item[0]["status"] != "problem")
    accepted = sum(f["accepted"] for row in devices for f in row["findings"])
    affected = {found["device_id"] for found in data["affected"]}
    sections = [
        _section(
            say("problem"),
            _text(data["problem"] or say("no_problem")),
            _facts(
                ("since", data["since"]),
                ("by_hand", data["by_hand"] and say(f"by_hand_{data['by_hand']}")),
                ("tried", data["tried"]),
                ("contact", data["contact"]),
            ),
        ),
        _section(
            say("gateway"),
            _facts(
                ("created", when_text(data["created"])),
                ("state", _state_text(gateway)),
                ("firmware", gateway["info"].get("version")),
                ("api", gateway["info"].get("apiVersion")),
                ("uptime", _uptime_text(gateway.get("uptime_seconds"))),
                ("gateway_id", gateway["id_ending"]),
            ),
            _text(say("id_hint")),
        ),
    ]
    if not gateway["loaded"]:
        return [*sections, _section(say("devices"), _text(say("no_connection")))]
    actuators = [row for row in devices if row["actuator"]]
    sections.append(
        _section(
            say("glance"),
            _facts(
                ("devices", len(devices)),
                ("actuators", len(actuators)),
                (
                    "standing_out",
                    None if gateway["reason"] is not None else len(open_rows),
                ),
                ("weak", sum(_rating(row) == "weak" for row in actuators)),
                ("failed", _of(data["requests"]["failed"], data["requests"]["total"])),
                ("outages", gateway["outages"]),
            ),
        )
    )
    if affected:
        chosen = [row for row in devices if row["device_id"] in affected]
        sections.append(
            _section(
                say("affected"),
                _table(
                    ("device", "article", "firmware", "reception", "last_contact"),
                    [
                        [
                            _place(row),
                            _article_text(row) or row["product"],
                            row["software"],
                            _rated_reception(row),
                            when_text(row["last_contact"]),
                        ]
                        for row in chosen
                    ],
                ),
                _links_table(data["links"]["links"], affected),
            )
        )
    if gateway["reason"] is not None:
        rated = [_text(say("not_checked"))]
    else:
        rated = [
            _table(
                ("device", "room", "article", "finding"),
                [
                    [row["name"], row["room"], _article_text(row), "; ".join(texts)]
                    for row, texts in open_rows
                ],
            )
            or _text(say("nothing")),
            *([_text(say("ticked_off", count=accepted))] if accepted else []),
            _text(say("rated_by", actuator=WEAK_ACTUATOR_DBM, other=SIGNAL_POOR_DBM)),
        ]
    sections.append(_section(say("stands_out"), *rated))
    return [
        *sections,
        *_trouble(data, {row["device_id"]: row for row in devices}),
        _firmware(devices),
        *_reception(actuators),
        *_blinds(devices),
        *_all_links(data["links"], {row["device_id"]: row for row in devices}),
        _section(
            say("repeaters"),
            _text(
                ", ".join(row["name"] for row in devices if _repeats(row))
                or say("none")
            ),
        ),
    ]


def _place(row: Mapping[str, Any]) -> str:
    """Return the name and the room, unless the name already says it."""
    name, room = row["name"], row["room"] or ""
    # As a word of its own: "Cellarstairs" need not be in the room "Cellar".
    said = re.search(rf"(?<!\w){re.escape(room)}(?!\w)", name, re.IGNORECASE)
    return name if not room or said else f"{name} · {room}"


def _of(part: int, total: int) -> str:
    return say("of", part=part, total=total)


def _dbm(row: Row) -> int | None:
    """Return the strength to compare, the first one that is printed as well."""
    values = (row["direct_dbm"], row["repeater_dbm"], row["dbm"])
    return next((value for value in values if value is not None), None)


def _rating(row: Row) -> str | None:
    """Rate the reception of an actuator like the system check."""
    if (dbm := _dbm(row)) is None:
        return None
    if dbm > SIGNAL_GOOD_DBM:
        return "good"
    if dbm > WEAK_ACTUATOR_DBM:
        return "close"
    relayed = row["repeater_dbm"]
    return "relayed" if relayed and relayed > WEAK_ACTUATOR_DBM else "weak"


def _rated_reception(row: Row) -> str:
    rating = _rating(row) if row["actuator"] else None
    text = _reception_text(row)
    return f"{text} ({say(f'signal_{rating}')})" if rating else text


def _trouble(data: Mapping[str, Any], rows: Mapping[str, Row]) -> list[Section]:
    """Return what failed by device: with a weak reception that is the reason."""
    sections = []
    if data["requests"]["by_device"]:
        sections.append(
            _section(
                say("trouble"),
                _table(
                    ("device", "failed", "answer", "reception"),
                    [
                        [
                            _place(row) if row else found["device_id"],
                            _of(found["failed"], found["total"]),
                            ", ".join(
                                f"{count} x {_answer_name(answer)}"
                                for answer, count in found["answers"].items()
                            ),
                            _rated_reception(row) if row else "",
                        ]
                        for found in data["requests"]["by_device"]
                        for row in (rows.get(found["device_id"]),)
                    ],
                ),
            )
        )
    if locked := [
        row
        for row in rows.values()
        if row["actuator"] and row["remote_management"] in LOCKED
    ]:
        sections.append(
            _section(
                say("locked"),
                _text(say("locked_note")),
                _table(
                    ("device", "article", "reman", "reception"),
                    [
                        [
                            _place(row),
                            _article_text(row),
                            say(f"reman_{row['remote_management']}"),
                            _rated_reception(row),
                        ]
                        for row in locked
                    ],
                ),
            )
        )
    return sections


def _answer_name(answer: str) -> str:
    """Name the codes of the gateway that stand for a radio problem."""
    key = f"answer_{answer}"
    return f"{answer} ({say(key)})" if key in ENGLISH else answer


def _firmware(devices: list[Row]) -> Section:
    """Return the products, and where the same one has different firmware."""
    products = Counter(
        (_article_text(row), row["product"] or say("unknown"), row["software"])
        for row in devices
    )
    # What has no article number, such as a push button, comes last.
    listed = sorted(products.items(), key=lambda item: (not item[0][0], item[0]))
    versions: dict[tuple[str, str], set[str]] = {}
    for article, product, software in products:
        if article and software:
            versions.setdefault((article, product), set()).add(software)
    mixed = [
        f"{article}: {', '.join(sorted(found, key=natural_key))}"
        for (article, _), found in sorted(versions.items())
        if len(found) > 1
    ]
    return _section(
        say("products"),
        _table(
            ("article", "product", "firmware", "count"),
            [[*key, str(count)] for key, count in listed],
        ),
        _text(say("mixed", products="; ".join(mixed))) if mixed else None,
    )


def _reception(actuators: list[Row]) -> list[Section]:
    """Return the firmware and the reception of every actuator, the weakest first."""
    if not actuators:
        return []
    ratings = Counter(_rating(row) for row in actuators)
    return [
        _section(
            say("signal"),
            _text(
                say(
                    "signal_note",
                    good=ratings["good"],
                    close=ratings["close"],
                    relayed=ratings["relayed"],
                    weak=ratings["weak"],
                    unknown=ratings[None],
                    good_dbm=SIGNAL_GOOD_DBM,
                    weak_dbm=WEAK_ACTUATOR_DBM,
                )
            ),
            _table(
                ("device", "article", "firmware", "reception", "last_contact"),
                [
                    [
                        _place(row),
                        _article_text(row),
                        row["software"],
                        _rated_reception(row),
                        when_text(row["last_contact"]),
                    ]
                    for row in sorted(
                        actuators,
                        key=lambda row: (_dbm(row) is None, _dbm(row) or 0),
                    )
                ],
            ),
        )
    ]


def _blinds(devices: list[Row]) -> list[Section]:
    """Return the travel times: with wrong ones a blind stops in the wrong place."""
    rows = [
        [
            _place(row)
            + (
                f" · {say('output', channel=times['output'])}"
                if len(row["blind_times"]) > 1
                else ""
            ),
            *(
                say("unknown") if times[key] is None else f"{times[key]:g} s"
                for key in ("travel", "holding", "rotation")
            ),
        ]
        for row in devices
        for times in row["blind_times"]
    ]
    table = _table(("device", "travel", "holding", "rotation"), rows)
    return [_section(say("blinds"), _text(say("blinds_note")), table)] if table else []


def _end_text(end: Mapping[str, Any], *, full: bool = False) -> str:
    """Name one end of a link; what nobody knows only has the end of its ID."""
    strange = end["state"] in ("unknown", "base", "receiver")
    texts = [
        _place(end) if end["name"] else say(f"end_{end['state']}") if strange else "",
        end["id"] if full or strange or not end["name"] else "",
        say("end_deleted") if end["state"] == "deleted" else "",
    ]
    return " · ".join(filter(None, texts))


def _link_details(link: Mapping[str, Any]) -> str:
    return ", ".join(
        filter(
            None,
            (
                link["rocker"] and say("rocker", rocker=link["rocker"]),
                link["channel"] and say("output", channel=link["channel"]),
                *(say(f"role_{role}") for role in link["roles"]),
                *link["other"],
            ),
        )
    )


def _links_table(
    links: list[Mapping[str, Any]], only: Collection[str]
) -> Section | None:
    """Return the links of some devices, whichever end they are at."""
    return _table(
        ("from", "to", "link"),
        [
            [_end_text(link["from"]), _end_text(link["to"]), _link_details(link)]
            for link in links
            if link["from"]["id"] in only or link["to"]["id"] in only
        ],
    )


def _all_links(data: Mapping[str, Any], rows: Mapping[str, Row]) -> list[Section]:
    """Return for each device what controls it, by room and name.

    A status report is no control: whom a device reports to has its own table.
    """
    unread = [_place(rows[key]) for key in data["unread"] if key in rows]
    return [
        _section(
            say("links"),
            _grouped_links(data["links"], "to", "from", "switched_by"),
            _grouped_links(data["links"], "from", "to", "reports_to"),
            None if data["links"] else _text(say("no_links")),
            _text(say("links_unread", names=", ".join(unread))) if unread else None,
        )
    ]


def _grouped_links(
    links: Iterable[Mapping[str, Any]], holder: str, other: str, heading: str
) -> Section | None:
    """Return the links one side keeps in its table, a line for each device."""
    others: dict[str, list[str]] = {}
    names: dict[str, str] = {}
    for link in links:
        if link["held_by"] != holder:
            continue
        details = _link_details(link)
        key = link[holder]["id"] + link[holder]["state"]
        names[key] = _end_text(link[holder])
        others.setdefault(key, []).append(
            _end_text(link[other]) + (f" ({details})" if details else "")
        )
    return _table(
        ("device", heading),
        [
            [names[key], "; ".join(dict.fromkeys(texts))]
            for key, texts in sorted(
                others.items(), key=lambda item: natural_key(names[item[0]])
            )
        ],
    )


def _repeats(row: Row) -> bool:
    return row["repeater"] not in (None, "off")


def technical(data: Mapping[str, Any]) -> list[Section]:
    """Return the part for a developer."""
    gateway = data["gateway"]
    info, stream = gateway["info"], gateway.get("stream", {})
    dbm = info.get("averageDbm")
    names = {row["device_id"]: row["name"] for row in data["devices"]}
    sections = [
        _section(
            say("installation"),
            _facts(
                ("firmware", info.get("version")),
                ("application", _joined(info, "appDescription", "appVersion")),
                ("api", info.get("apiVersion")),
                ("os", info.get("os")),
                ("product_id", info.get("productId")),
                ("frequency", info.get("frequency")),
                ("access", say(f"access_{gateway['access']}")),
                ("uptime", _uptime_text(gateway.get("uptime_seconds"))),
                ("received", info.get("receiveCounter")),
                ("average", f"{dbm} dBm" if dbm else None),
                ("outages", gateway.get("outages")),
                ("reconnects", stream.get("reconnects")),
                ("limits", stream.get("limit_rejections")),
                ("integration", data["integration"]),
                ("home_assistant", data["home_assistant"]),
            ),
        )
    ]
    if not gateway["loaded"]:
        return sections
    services = _table(
        ("service", "version", "running", "activated"),
        [
            [
                item["name"],
                item["version"],
                item["state"],
                say("yes" if item["activated"] else "no"),
            ]
            for item in gateway["services"]
        ],
    )
    if services:
        sections.append(_section(say("services"), services))
    if gateway["hardware"]:
        hardware = [f"{item['name']}: {item['status']}" for item in gateway["hardware"]]
        sections.append(_section(say("hardware_list"), _text(", ".join(hardware))))
    sections.append(_failures(data["requests"], names))
    sections.append(_all_devices(data["devices"]))
    links = _table(
        ("from", "to", "profile", "link", "held_by"),
        [
            [
                _end_text(link["from"], full=True),
                _end_text(link["to"], full=True),
                link["eep"],
                _link_details(link),
                say(f"held_{link['held_by']}"),
            ]
            for link in data["links"]["links"]
        ],
    )
    if links:
        sections.append(_section(say("link_tables"), links))
    for found in data["affected"]:
        sections += _affected(found, names[found["device_id"]])
    return sections


def _joined(info: Mapping[str, str], *keys: str) -> str:
    return " ".join(info[key] for key in keys if key in info)


def _uptime_text(seconds: str | None) -> str | None:
    """Return how long the gateway has been running, read at the last look."""
    if seconds is None:
        return None
    hours = int(float(seconds)) // 3600
    return say("uptime_value", days=hours // 24, hours=hours % 24)


def _failures(requests: Mapping[str, Any], names: Mapping[str, str]) -> Section:
    if not requests["failed"]:
        key = "no_failures" if requests["total"] else "no_requests"
        return _section(say("failures"), _text(say(key, total=requests["total"])))
    shown = requests["failures"][:MOST_FAILURES]
    return _section(
        say("failures"),
        _text(
            say(
                "failures_note",
                failed=requests["failed"],
                total=requests["total"],
                shown=len(shown),
            )
        ),
        _table(
            ("time", "device", "request", "answer", "duration"),
            [
                [
                    _clock(entry["at"]),
                    names.get(entry["device_id"], entry["device_id"]),
                    str(entry["request"]),
                    _answer_text(entry),
                    f"{entry['duration_ms']} ms" if entry["duration_ms"] else "",
                ]
                for entry in shown
            ],
        ),
    )


def _answer_text(entry: Mapping[str, Any]) -> str:
    texts = [str(entry["outcome"])]
    if entry["http_status"] is not None:
        texts.append(f"HTTP {entry['http_status']}")
    if entry["gateway_status"] is not None:
        texts.append(f"Status {entry['gateway_status']}")
    if entry["gateway_code"] is not None:
        texts.append(f"Code {entry['gateway_code']}")
    return ", ".join([*texts, entry["message"]] if entry["message"] else texts)


def _all_devices(devices: list[Row]) -> Section:
    return _section(
        say("all_devices"),
        _text(say("reception_note")),
        _table(
            (
                "device",
                "device_id",
                "product_id",
                "profile",
                "version",
                "reception",
                "last_contact",
                "status",
            ),
            [
                [
                    _place(row),
                    row["device_id"],
                    row["product_id"],
                    row["eep"],
                    " / ".join(filter(None, (row["software"], row["hardware"]))),
                    _reception_text(row),
                    when_text(row["last_contact"]),
                    "; ".join(
                        [
                            say(f"status_{row['status'] or 'none'}"),
                            *(
                                [f"{say('reman')}: {say(state)}"]
                                if (state := f"reman_{row['remote_management']}")
                                in ENGLISH
                                else []
                            ),
                            *map(_finding_text, row["findings"]),
                        ]
                    ),
                ]
                for row in devices
            ],
        ),
    )


def _affected(found: Mapping[str, Any], name: str) -> list[Section]:
    """Return everything about one device the user pointed out."""
    settings, links = found["settings"], found["links"] or {}
    details = (
        [_text(say("details_failed"))]
        if settings is None
        else [
            _settings_facts(settings) if settings else None,
            _text(say("other_settings", names=", ".join(found["other_settings"])))
            if found["other_settings"]
            else None,
            _table(("switched_by",), [[_link_text(link)] for link in links["inbound"]]),
            _table(("reports_to",), [[_link_text(link)] for link in links["outbound"]]),
        ]
    )
    days = _table(
        ("day", "direct", "repeated"),
        [
            [
                day["date"],
                *(
                    say("strengths", **day[way]) if day[way] else ""
                    for way in ("direct", "repeater")
                ),
            ]
            for day in found["days"]
        ],
    )
    sections = [_section(say("details", name=name), *details)]
    if days:
        sections.append(_section(f"{name}: {say('days')}", days))
    return [*sections, _log(found["log"], name)]


def _settings_facts(settings: list[dict[str, Any]]) -> Section:
    return {
        "type": "facts",
        "rows": [
            [
                parameter_name(item["key"]),
                setting_text(
                    item["key"],
                    item["value"],
                    {item["key"]: item["unit"]} if item["unit"] else None,
                ),
            ]
            for item in settings
        ],
    }


def _link_text(link: Mapping[str, Any]) -> str:
    name = link["name"]
    if not name and link["kind"] != "device":
        name = say(f"link_{link['kind']}")
    details = [
        link["eep"],
        link["channel"] and say("channel", channel=link["channel"]),
        *(
            key if value is None else f"{key} = {value}"
            for key, value in link["parameters"].items()
        ),
    ]
    return " · ".join(filter(None, (name, link["device_id"], *details)))


def _log(log: Mapping[str, Any] | None, name: str) -> Section:
    title = f"{name}: {say('log')}"
    if log is None:
        return _section(title, _text(say("log_none")))
    shown = log["telegrams"][:MOST_TELEGRAMS]
    if not shown:
        return _section(title, _text(say("log_empty")))
    return _section(
        title,
        _text(
            say(
                "log_note",
                shown=len(shown),
                total=log["total"],
                since=when_text(log["since"]),
            )
        ),
        _table(
            ("time", "direction", "way", "content"),
            [
                [
                    _clock(entry["at"]),
                    say("sent" if entry["sent"] else "heard"),
                    _way_text(entry),
                    _content_text(entry),
                ]
                for entry in shown
            ],
        ),
    )


def _way_text(entry: Mapping[str, Any]) -> str:
    if entry["dbm"] is None:
        return ""
    way = "unknown" if entry["level"] is None else f"way_{entry['level']}"
    return f"{say(way)}, {entry['dbm']} dBm"


def _content_text(entry: Mapping[str, Any]) -> str:
    """Return the functions as the gateway names them, for a developer."""
    if entry["session"]:
        return say("session", result=entry["session"])
    texts = []
    for function in entry["functions"]:
        text = function["key"]
        if function["value"] is not None:
            text += f" = {function['value']} {function['unit']}".rstrip()
        if function["channel"] is not None:
            text += f" ({say('output', channel=function['channel'])})"
        texts.append(text)
    return ", ".join(texts)
