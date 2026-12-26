"""Put the service report into words: an overview and the technical details."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from typing import Any, Final

from homeassistant.util import dt as dt_util

from ..config_backup.saved_device import parameter_name, setting_text
from ..config_backup.texts import when_text
from ..const import SIGNAL_POOR_DBM
from ..system_check.checks import WEAK_ACTUATOR_DBM
from .collect import Row
from .texts import say

type Section = dict[str, Any]

MOST_FAILURES: Final = 40
MOST_TELEGRAMS: Final = 60


def _section(title: str, *blocks: Section | None) -> Section:
    return {"title": title, "blocks": [block for block in blocks if block]}


def _text(text: str) -> Section:
    return {"type": "text", "text": text}


def _facts(*pairs: tuple[str, object]) -> Section:
    """Return names and values; what is not known is left out."""
    return {
        "type": "facts",
        "rows": [
            [say(key), str(value)] for key, value in pairs if value not in ("", None)
        ],
    }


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
            _facts(("contact", data["contact"])) if data["contact"] else None,
        ),
        _section(
            say("gateway"),
            _facts(
                ("created", when_text(data["created"])),
                ("state", _state_text(gateway)),
                ("firmware", gateway["info"].get("version")),
                ("gateway_id", gateway["id_ending"]),
                ("devices", len(devices) if gateway["loaded"] else None),
            ),
            _text(say("id_hint")),
        ),
    ]
    if not gateway["loaded"]:
        return [*sections, _section(say("devices"), _text(say("no_connection")))]
    if affected:
        sections.append(
            _section(
                say("affected"),
                _table(
                    ("device", "room", "article", "reception", "last_contact"),
                    [
                        [
                            row["name"],
                            row["room"],
                            _article_text(row) or row["product"],
                            _reception_text(row),
                            when_text(row["last_contact"]),
                        ]
                        for row in devices
                        if row["device_id"] in affected
                    ],
                ),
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
            _text(say("rated_by", actuator=WEAK_ACTUATOR_DBM, sensor=SIGNAL_POOR_DBM)),
        ]
    repeaters = [row["name"] for row in devices if _repeats(row)]
    products = Counter(
        (_article_text(row), row["product"] or say("unknown"), row["software"])
        for row in devices
    )
    # What has no article number, such as a push button, comes last.
    listed = sorted(products.items(), key=lambda item: (not item[0][0], item[0]))
    return [
        *sections,
        _section(say("stands_out"), *rated),
        _section(
            say("products"),
            _table(
                ("article", "product", "software", "count"),
                [[*key, str(count)] for key, count in listed],
            ),
        ),
        _section(say("repeaters"), _text(", ".join(repeaters) or say("none"))),
    ]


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
        texts.append(f"Code {entry['gateway_status']}")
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
                    " · ".join(filter(None, (row["name"], row["room"]))),
                    row["device_id"],
                    row["product_id"],
                    row["eep"],
                    " / ".join(filter(None, (row["software"], row["hardware"]))),
                    _reception_text(row),
                    when_text(row["last_contact"]),
                    "; ".join(
                        [
                            say(f"status_{row['status'] or 'none'}"),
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
