#!/usr/bin/env python3
"""Back up and restore what Home Assistant keeps around one integration.

The backup covers the integration's devices and entities (names, entity IDs,
areas, labels, aliases, categories, icons, hidden/disabled flags, entity
options), every helper that builds on them (Switch as X, groups, template
helpers and other config entry helpers, input_* and similar storage helpers),
the automations, scripts and scenes that use them, and the floors, areas,
labels and categories they live in.

The restore matches devices and entities by their unique ID with the gateway
prefix taken off, so a backup also fits after the gateway was deleted and added
again, or after it was replaced by another gateway that learned the same
EnOcean devices. A restore is a dry run unless ``--apply`` is given.

Only the Home Assistant API is used (WebSocket and REST), so the script runs on
any machine that reaches Home Assistant. Credentials come from the environment
(``HA_URL``, ``HA_TOKEN``, optional ``HA_CA_FILE``) or a hidden prompt.
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import json
import os
import re
import ssl
import sys
from collections.abc import Callable, Iterable
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import partial
from importlib import import_module
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any
from urllib.parse import quote

try:
    import aiohttp
except ImportError:  # pragma: no cover - only hit outside a prepared venv
    sys.stderr.write(
        "Das Paket 'aiohttp' fehlt. Installieren mit: python -m pip install aiohttp\n"
    )
    raise SystemExit(2) from None

FORMAT_NAME = "ha-integration-backup"
FORMAT_VERSION = 1
DEFAULT_INTEGRATION = "opus_greennet"
GATEWAY_PLACEHOLDER = "@GW@"

STORAGE_HELPER_DOMAINS = (
    "input_boolean",
    "input_button",
    "input_datetime",
    "input_number",
    "input_select",
    "input_text",
    "counter",
    "timer",
    "schedule",
)
CONFIG_KINDS = ("script", "scene", "automation")
# Registry platform of the entities each kind creates.
CONFIG_KIND_PLATFORM = {
    "automation": "automation",
    "script": "script",
    "scene": "homeassistant",
}
CATEGORY_SCOPES = ("automation", "script", "scene", "helpers")
BLUEPRINT_DOMAINS = ("automation", "script", "template")
# Entity option domains that an integration owns; they are rebuilt, not copied.
OWNED_OPTION_DOMAINS = frozenset({"switch_as_x"})
OWNED_OPTION_SUFFIX = ".private"
# Gateway options that switch on something the integration asks the user to
# confirm after a warning. A restore never switches them on by itself.
CONFIRMED_OPTIONS = frozenset({"allow_setting_writes"})
DEFAULT_DASHBOARD_TITLE = "Übersicht"
# What a backup may leave out. Gateways, devices, entities, floors, areas and
# labels are always in it: nothing else could be matched without them.
OPTIONAL_PARTS = ("helpers", "configs", "dashboards")

ENTITY_ID_RE = re.compile(r"(?<![\w.])([a-z_][a-z0-9_]*\.[a-z0-9_]+)(?![\w.])")
HEX_ID_RE = re.compile(r"(?<![0-9A-Za-z])([0-9a-f]{32})(?![0-9A-Za-z])")
WS_MAX_MSG = 256 * 1024 * 1024
REGISTRY_WAIT_SECONDS = 15.0


class HAError(Exception):
    """Raised when Home Assistant answers with an error."""


# Where the output goes; the command line prints it, the integration's page
# collects it per job.
OUTPUT: ContextVar[Callable[[str], None] | None] = ContextVar("OUTPUT", default=None)


def say(text: str = "") -> None:
    """Hand one piece of output to the caller, or print it."""
    if (sink := OUTPUT.get()) is None:
        print(text)
    else:
        sink(text)


# --------------------------------------------------------------------------
# Connection
# --------------------------------------------------------------------------


class HAClient:
    """Minimal Home Assistant WebSocket and REST client."""

    def __init__(self, url: str, token: str, ssl_context: ssl.SSLContext | None):
        """Store connection settings; connect in __aenter__."""
        self._url = url.rstrip("/")
        self._token = token
        self._ssl = ssl_context
        self._session: aiohttp.ClientSession | None = None
        self._ws: aiohttp.ClientWebSocketResponse | None = None
        self._msg_id = 0
        self._lock = asyncio.Lock()

    async def __aenter__(self) -> HAClient:
        """Open the session and authenticate the WebSocket."""
        timeout = aiohttp.ClientTimeout(total=None, sock_connect=15)
        self._session = aiohttp.ClientSession(
            headers={"Authorization": f"Bearer {self._token}"}, timeout=timeout
        )
        ws_url = (
            self._url.replace("https://", "wss://", 1).replace("http://", "ws://", 1)
            + "/api/websocket"
        )
        try:
            self._ws = await self._session.ws_connect(
                ws_url, ssl=self._ssl if self._ssl else True, max_msg_size=WS_MAX_MSG
            )
            hello = await self._ws.receive_json()
            if hello.get("type") != "auth_required":
                raise HAError(f"Unerwartete Begrüßung: {hello.get('type')}")
            await self._ws.send_json({"type": "auth", "access_token": self._token})
            answer = await self._ws.receive_json()
        except (aiohttp.ClientError, TimeoutError) as err:
            await self._session.close()
            raise HAError(f"Keine Verbindung zu Home Assistant: {err}") from err
        if answer.get("type") != "auth_ok":
            await self._session.close()
            raise HAError("Anmeldung abgelehnt. Token prüfen (HA_TOKEN).")
        self.ha_version = answer.get("ha_version", "?")
        return self

    async def __aexit__(self, *exc: object) -> None:
        """Close WebSocket and session."""
        if self._ws is not None:
            await self._ws.close()
        if self._session is not None:
            await self._session.close()

    async def ws(self, msg_type: str, **payload: Any) -> Any:
        """Send one WebSocket command and return its result."""
        assert self._ws is not None
        async with self._lock:
            self._msg_id += 1
            msg_id = self._msg_id
            # Last, so that no payload field can replace the command.
            await self._ws.send_json({**payload, "id": msg_id, "type": msg_type})
            while True:
                msg = await self._ws.receive()
                if msg.type in (
                    aiohttp.WSMsgType.CLOSE,
                    aiohttp.WSMsgType.CLOSED,
                    aiohttp.WSMsgType.ERROR,
                ):
                    raise HAError("WebSocket-Verbindung wurde getrennt")
                data = json.loads(msg.data)
                if data.get("id") != msg_id or data.get("type") != "result":
                    continue
                if not data.get("success"):
                    error = data.get("error") or {}
                    raise HAError(
                        f"{msg_type}: {error.get('code')} {error.get('message')}"
                    )
                return data.get("result")

    async def rest(
        self, method: str, path: str, payload: Any | None = None
    ) -> tuple[int, Any]:
        """Call the REST API; return status and decoded body."""
        assert self._session is not None
        async with self._session.request(
            method,
            f"{self._url}{path}",
            json=payload,
            ssl=self._ssl if self._ssl else True,
        ) as resp:
            text = await resp.text()
            try:
                body: Any = json.loads(text) if text else None
            except json.JSONDecodeError:
                body = text
            return resp.status, body


# --------------------------------------------------------------------------
# Shared helpers
# --------------------------------------------------------------------------


def entity_domain(entity_id: str) -> str:
    """Return the domain part of an entity ID."""
    return entity_id.split(".", 1)[0]


def config_path(kind: str, key: str) -> str:
    """Return the REST path of one automation, script or scene."""
    # The key can come from a file: it must stay one part of the path.
    return f"/api/config/{kind}/config/{quote(key, safe='')}"


def referenced_tokens(obj: Any) -> tuple[set[str], set[str]]:
    """Return entity-ID-like and 32-hex tokens found anywhere in obj."""
    text = json.dumps(obj, ensure_ascii=False)
    return set(ENTITY_ID_RE.findall(text)), set(HEX_ID_RE.findall(text))


def find_gateway_prefix(identifiers: Iterable[str]) -> str | None:
    """Find the gateway ID that prefixes all device identifiers of an entry.

    The gateway device carries the bare gateway ID, every other device
    ``<gateway>_<device>``. Returns None when no such prefix exists.
    """
    values = sorted(set(identifiers), key=len)
    for candidate in values:
        others = [value for value in values if value != candidate]
        if others and all(value.startswith(f"{candidate}_") for value in others):
            return candidate
    return None


def portable(value: str, prefixes: Iterable[str]) -> str:
    """Replace a known gateway prefix by a placeholder."""
    for prefix in prefixes:
        if value == prefix:
            return GATEWAY_PLACEHOLDER
        if value.startswith(f"{prefix}_"):
            return GATEWAY_PLACEHOLDER + value[len(prefix) :]
    return value


def device_keys(
    device: dict[str, Any], integration: str, prefixes: list[str]
) -> list[str]:
    """Return the portable keys of a device for one integration."""
    return sorted(
        portable(str(ident), prefixes)
        for domain, ident in device.get("identifiers", [])
        if domain == integration
    )


def entity_key(entry: dict[str, Any], prefixes: list[str]) -> str:
    """Return the portable key of an integration entity."""
    uid = portable(str(entry["unique_id"]), prefixes)
    return f"{entity_domain(entry['entity_id'])}|{uid}"


def flow_values(fields: list[dict[str, Any]]) -> dict[str, Any]:
    """Read the current values a flow form shows (suggested values, defaults)."""
    values: dict[str, Any] = {}
    for item in fields:
        name = item.get("name")
        if not name:
            continue
        if item.get("type") == "expandable":
            nested = flow_values(item.get("schema") or [])
            if nested:
                values[name] = nested
            continue
        description = item.get("description") or {}
        if isinstance(description, dict) and "suggested_value" in description:
            values[name] = description["suggested_value"]
        elif "default" in item:
            values[name] = item["default"]
    return values


def flow_payload(
    fields: list[dict[str, Any]], values: dict[str, Any], title: str | None
) -> tuple[dict[str, Any], list[str]]:
    """Fill a config flow form from saved values; return payload and gaps."""
    payload: dict[str, Any] = {}
    missing: list[str] = []
    for item in fields:
        name = item.get("name")
        if not name:
            continue
        if item.get("type") == "expandable":
            nested_values = values.get(name)
            nested, gaps = flow_payload(
                item.get("schema") or [],
                nested_values if isinstance(nested_values, dict) else {},
                None,
            )
            if nested:
                payload[name] = nested
            missing.extend(f"{name}.{gap}" for gap in gaps)
            continue
        if values.get(name) is not None:
            payload[name] = values[name]
        elif name == "name" and title:
            payload[name] = title
        elif item.get("required") and "default" not in item:
            missing.append(name)
    return payload, missing


def category_payload(scope: str, category: dict[str, Any]) -> dict[str, Any]:
    """Build the values that create a category."""
    payload = {"scope": scope, "name": category["name"]}
    if category.get("icon"):
        payload["icon"] = category["icon"]
    return payload


KEEP = object()


def custom_title(gateway: dict[str, Any]) -> str | None:
    """Return a gateway title the user chose, None for the generated one.

    The integration names a new entry after the gateway ID (the whole ID or
    its last four characters, e.g. "Opus GreenNet (5569)"); such a title
    belongs to the old gateway and is not carried over to a new one.
    """
    title = gateway.get("title")
    prefix = gateway.get("prefix")
    if not title:
        return None
    if prefix and (prefix in title or f"({prefix[-4:]})" in title):
        return None
    return str(title)


def flag_change(saved: str | None, current: str | None) -> Any:
    """Decide how to set disabled_by or hidden_by; KEEP leaves it alone.

    Home Assistant accepts only None and "user". An entity that was on in the
    backup is switched on again, also when the integration switched it off
    (the default for diagnostic entities). One the user switched off is
    switched off again. Other reasons (integration, helper, config entry,
    device) are set by Home Assistant itself and left alone.
    """
    if saved is None and current in ("user", "integration"):
        return None
    if saved == "user" and current is None:
        return "user"
    return KEEP


@dataclass
class Maps:
    """Old-to-new ID maps used to rewrite references."""

    entity_ids: dict[str, str] = field(default_factory=dict)
    hex_ids: dict[str, str] = field(default_factory=dict)
    areas: dict[str, str] = field(default_factory=dict)
    floors: dict[str, str] = field(default_factory=dict)
    labels: dict[str, str] = field(default_factory=dict)
    categories: dict[str, str] = field(default_factory=dict)

    def area(self, value: str | None) -> str | None:
        """Map an area ID."""
        return self.areas.get(value, value) if value else value

    def floor(self, value: str | None) -> str | None:
        """Map a floor ID."""
        return self.floors.get(value, value) if value else value

    def label_list(self, values: Iterable[str]) -> list[str]:
        """Map label IDs."""
        return sorted(self.labels.get(value, value) for value in values)

    def entity(self, entity_id: str) -> str:
        """Map an entity ID."""
        return self.entity_ids.get(entity_id, entity_id)

    def _string(self, text: str) -> str:
        if self.hex_ids:
            text = HEX_ID_RE.sub(
                lambda m: self.hex_ids.get(m.group(1), m.group(1)), text
            )
        if self.entity_ids:
            text = ENTITY_ID_RE.sub(
                lambda m: self.entity_ids.get(m.group(1), m.group(1)), text
            )
        return text

    def rewrite(self, obj: Any) -> Any:
        """Return a copy of obj with all known references mapped."""
        if isinstance(obj, str):
            return self._string(obj)
        if isinstance(obj, list):
            return [self.rewrite(item) for item in obj]
        if isinstance(obj, dict):
            result: dict[str, Any] = {}
            for key, value in obj.items():
                new_key = self._string(key) if isinstance(key, str) else key
                if key == "area_id":
                    result[new_key] = self._map_value(value, self.areas)
                elif key == "floor_id":
                    result[new_key] = self._map_value(value, self.floors)
                elif key == "label_id":
                    result[new_key] = self._map_value(value, self.labels)
                else:
                    result[new_key] = self.rewrite(value)
            return result
        return obj

    @staticmethod
    def _map_value(value: Any, mapping: dict[str, str]) -> Any:
        if isinstance(value, str):
            return mapping.get(value, value)
        if isinstance(value, list):
            return [mapping.get(v, v) if isinstance(v, str) else v for v in value]
        return value


class Report:
    """Collects what the run did or would do."""

    apply_hint = "Mit --apply wird es ausgeführt."

    def __init__(self, dry_run: bool, keeps_existing: bool = False) -> None:
        """Start an empty report."""
        self.dry_run = dry_run
        # Without overwrite, existing items are left alone and not reported.
        self.keeps_existing = keeps_existing
        self.counts: dict[str, int] = {}
        self.manual: list[str] = []
        self.errors: list[str] = []
        # What the automations, scripts and scenes to be written will do.
        self.actions: set[str] = set()

    def step(self, title: str) -> None:
        """Print a section header."""
        say(f"\n== {title}")

    def action(self, kind: str, text: str) -> None:
        """Record a change."""
        prefix = "[Trockenlauf] würde" if self.dry_run else "  ->"
        say(f"{prefix} {text}")
        self.counts[kind] = self.counts.get(kind, 0) + 1

    def undo(self, kind: str) -> None:
        """Take back a change that was recorded and then failed."""
        self.counts[kind] -= 1
        if not self.counts[kind]:
            del self.counts[kind]

    def info(self, text: str) -> None:
        """Print a note."""
        say(f"   {text}")

    def todo(self, text: str) -> None:
        """Record something the user has to do by hand."""
        say(f"   !! {text}")
        self.manual.append(text)

    def error(self, text: str) -> None:
        """Record a failure."""
        say(f"   FEHLER: {text}")
        self.errors.append(text)

    def summary(self) -> None:
        """Print the final summary."""
        say("\n== Zusammenfassung")
        if not self.counts and (self.manual or self.errors):
            # A write without an answer may have arrived, so claim no more than this.
            say(
                "   Automatisch geändert wird nichts."
                if self.dry_run
                else "   Keine Änderung bestätigt."
            )
        elif not self.counts and self.keeps_existing:
            say("   Es fehlt nichts. Vorhandenes bleibt, auch wenn es abweicht.")
        elif not self.counts:
            say("   Nichts zu tun.")
        for kind, count in sorted(self.counts.items()):
            say(f"   {kind}: {count}")
        if self.actions:
            say("\n   Die Inhalte aus der Sicherung führen aus:")
            for line in sorted(self.actions):
                say(f"   - {line}")
        if self.manual:
            say(f"\n   Von Hand zu erledigen ({len(self.manual)}):")
            for line in self.manual:
                say(f"   - {line}")
        if self.errors:
            say(f"\n   Fehler ({len(self.errors)}):")
            for line in self.errors:
                say(f"   - {line}")
        if self.dry_run:
            say(f"\n   Das war ein Trockenlauf. {self.apply_hint}")


# --------------------------------------------------------------------------
# Reading Home Assistant
# --------------------------------------------------------------------------


@dataclass
class Snapshot:
    """Registries and states as Home Assistant has them right now."""

    entities: list[dict[str, Any]]
    devices: list[dict[str, Any]]
    areas: list[dict[str, Any]]
    floors: list[dict[str, Any]]
    labels: list[dict[str, Any]]
    categories: dict[str, list[dict[str, Any]]]
    states: dict[str, dict[str, Any]]
    entries: list[dict[str, Any]]

    _index: tuple[int, dict[str, dict[str, Any]]] | None = None

    @property
    def by_entity_id(self) -> dict[str, dict[str, Any]]:
        """Entity registry entries by entity ID (cached per list)."""
        if self._index is None or self._index[0] != id(self.entities):
            self._index = (
                id(self.entities),
                {entry["entity_id"]: entry for entry in self.entities},
            )
        return self._index[1]

    def entities_of_entry(self, entry_id: str) -> list[dict[str, Any]]:
        """Entity registry entries of one config entry."""
        return [e for e in self.entities if e.get("config_entry_id") == entry_id]

    def find_entity(self, platform: str, unique_id: str) -> dict[str, Any] | None:
        """Find an entity registry entry by platform and unique ID."""
        for entry in self.entities:
            if entry["platform"] == platform and entry["unique_id"] == unique_id:
                return entry
        return None


async def read_snapshot(client: HAClient) -> Snapshot:
    """Read everything the backup and restore compare against."""
    entities = await client.ws("config/entity_registry/list")
    devices = await client.ws("config/device_registry/list")
    areas = await client.ws("config/area_registry/list")
    floors = await client.ws("config/floor_registry/list")
    labels = await client.ws("config/label_registry/list")
    categories: dict[str, list[dict[str, Any]]] = {}
    for scope in CATEGORY_SCOPES:
        categories[scope] = await client.ws(
            "config/category_registry/list", scope=scope
        )
    states = {state["entity_id"]: state for state in await client.ws("get_states")}
    entries = await client.ws("config_entries/get")
    return Snapshot(
        entities, devices, areas, floors, labels, categories, states, entries
    )


async def extended_entities(
    client: HAClient, entity_ids: Iterable[str]
) -> dict[str, dict[str, Any]]:
    """Fetch full registry entries (aliases, device class) in chunks."""
    ids = sorted(set(entity_ids))
    result: dict[str, dict[str, Any]] = {}
    for start in range(0, len(ids), 200):
        chunk = await client.ws(
            "config/entity_registry/get_entries", entity_ids=ids[start : start + 200]
        )
        result.update({key: value for key, value in chunk.items() if value})
    return result


async def read_entry_options(client: HAClient, entry_id: str) -> dict[str, Any]:
    """Read a config entry's options by opening and aborting its options flow."""
    status, result = await client.rest(
        "POST",
        "/api/config/config_entries/options/flow",
        {"handler": entry_id, "show_advanced_options": True},
    )
    if status != 200 or not isinstance(result, dict):
        return {"error": f"HTTP {status}"}
    flow_id = result.get("flow_id")
    try:
        if result.get("type") == "form":
            return {
                "step_id": result.get("step_id"),
                "values": flow_values(result.get("data_schema") or []),
            }
        if result.get("type") == "menu":
            return {"menu": result.get("menu_options")}
        return {"error": f"Optionsfluss endete mit {result.get('type')}"}
    finally:
        if flow_id:
            await client.rest(
                "DELETE", f"/api/config/config_entries/options/flow/{flow_id}"
            )


async def read_gateway_address(
    client: HAClient, integration: str, entry_id: str
) -> dict[str, Any]:
    """Read a gateway's host and port from its reconfigure form.

    Home Assistant exposes a config entry's data nowhere else. The form also
    carries the stored password as a suggested value: only host and port are
    taken, the rest of the answer is dropped right here.
    """
    status, result = await client.rest(
        "POST",
        "/api/config/config_entries/flow",
        {"handler": integration, "entry_id": entry_id},
    )
    if status != 200 or not isinstance(result, dict):
        return {}
    flow_id = result.get("flow_id")
    try:
        if result.get("type") != "form":
            return {}
        fields = [
            item
            for item in result.get("data_schema") or []
            if item.get("name") in ("host", "port")
        ]
        values = flow_values(fields)
        return {key: values[key] for key in ("host", "port") if key in values}
    finally:
        if flow_id:
            await client.rest("DELETE", f"/api/config/config_entries/flow/{flow_id}")


async def discovered_gateways(client: HAClient, integration: str) -> list[str]:
    """Return the addresses of gateways Home Assistant found but has not added."""
    try:
        flows = await client.ws("config_entries/flow/progress")
    except HAError:
        return []
    hosts: list[str] = []
    for flow in flows:
        context = flow.get("context") or {}
        host = (context.get("title_placeholders") or {}).get("host")
        if flow.get("handler") == integration and host and host not in hosts:
            hosts.append(str(host))
    return hosts


async def gateway_record(
    client: HAClient, integration: str, entry: dict[str, Any], prefix: str | None
) -> dict[str, Any]:
    """Collect what the backup keeps about one gateway entry."""
    record: dict[str, Any] = {
        "entry_id": entry["entry_id"],
        "title": entry["title"],
        "prefix": prefix,
        "disabled_by": entry.get("disabled_by"),
        "pref_disable_new_entities": entry.get("pref_disable_new_entities"),
        "pref_disable_polling": entry.get("pref_disable_polling"),
        "options": {},
    }
    record.update(await read_gateway_address(client, integration, entry["entry_id"]))
    if entry.get("supports_options"):
        record["options"] = await read_entry_options(client, entry["entry_id"])
    return record


async def backup_dashboards(
    client: HAClient,
    entity_ids: set[str],
    everything: bool,
    warnings: list[str],
    always: set[str | None] | None = None,
) -> list[dict[str, Any]]:
    """Save the dashboards that show at least one of the given entities.

    Dashboards named in always are kept whatever they show (the compare uses
    it for the dashboards of the saved backup).
    """
    try:
        listed = await client.ws("lovelace/dashboards/list")
    except HAError:
        return []
    candidates: list[dict[str, Any]] = [
        {"url_path": None, "title": DEFAULT_DASHBOARD_TITLE, "mode": "storage"},
        *listed,
    ]
    saved: list[dict[str, Any]] = []
    for dash in candidates:
        try:
            config = await client.ws("lovelace/config", url_path=dash["url_path"])
        except HAError:
            # Not saved yet (the generated default view) or not readable.
            continue
        refs, _ = referenced_tokens(config)
        if (
            not everything
            and not refs & entity_ids
            and dash["url_path"] not in (always or set())
        ):
            continue
        title = dash.get("title") or dash["url_path"] or DEFAULT_DASHBOARD_TITLE
        if dash.get("mode") == "yaml":
            warnings.append(
                f"Dashboard '{title}' ist in YAML definiert. Es wird gesichert, "
                "beim Restore aber nicht geschrieben."
            )
        saved.append(
            {
                "url_path": dash["url_path"],
                "title": dash.get("title"),
                "icon": dash.get("icon"),
                "show_in_sidebar": dash.get("show_in_sidebar", True),
                "require_admin": dash.get("require_admin", False),
                "mode": dash.get("mode", "storage"),
                "config": config,
            }
        )
    return saved


def select_gateways(
    entries: list[dict[str, Any]], integration: str, wanted: list[str]
) -> list[dict[str, Any]]:
    """Pick the integration's config entries, optionally by ID or title."""
    found = [e for e in entries if e["domain"] == integration]
    if wanted:
        lowered = {value.casefold() for value in wanted}
        found = [
            e
            for e in found
            if e["entry_id"].casefold() in lowered or e["title"].casefold() in lowered
        ]
    return found


def gateway_prefixes(
    snap: Snapshot, integration: str, entry_ids: set[str]
) -> dict[str, str | None]:
    """Find the gateway ID prefix of each selected config entry."""
    prefixes: dict[str, str | None] = {}
    for entry_id in entry_ids:
        idents = [
            str(ident)
            for device in snap.devices
            if entry_id in device.get("config_entries", [])
            for domain, ident in device.get("identifiers", [])
            if domain == integration
        ]
        prefixes[entry_id] = find_gateway_prefix(idents)
    return prefixes


class GatewayMatch:
    """Which saved gateway corresponds to which present one.

    Portable keys leave the gateway ID out, so with several gateways they are
    only unique together with the gateway they belong to: every gateway has the
    same diagnostic entities, and one sensor can be learned in on two of them.
    """

    def __init__(self, backup: dict[str, Any], present: list[dict[str, Any]]) -> None:
        """Pair equal gateway IDs, then the one left over on each side."""
        self.pairs: dict[str, str] = {}
        free = list(present)
        left: list[str] = []
        for saved in backup.get("gateways", []):
            entry_id = saved.get("entry_id") or ""
            prefix = saved.get("prefix")
            same = next((g for g in free if prefix and g.get("prefix") == prefix), None)
            if same is None:
                left.append(entry_id)
                continue
            free.remove(same)
            self.pairs[entry_id] = same.get("entry_id") or ""
        if len(left) == 1 and len(free) == 1:
            self.pairs[left.pop()] = free.pop().get("entry_id") or ""
        self._all = [g.get("entry_id") or "" for g in present]
        self._free = [g.get("entry_id") or "" for g in free]
        self._left = set(left)
        self.owners = device_owners(backup)

    def candidates(self, entry_id: str | None, keys: Iterable[str]) -> list[str]:
        """Return the present entries that may hold an item of a saved one."""
        if entry_id in self.pairs:
            return [self.pairs[entry_id]]
        if entry_id not in self._left:
            return self._all
        # Several gateways were replaced at once. A device can be found by its
        # own ID; what belongs to the gateway itself cannot be told apart.
        return [] if any(own_gateway_key(key) for key in keys) else self._free

    def absent(self, entry_id: str | None) -> bool:
        """Whether a saved gateway has no present counterpart at all."""
        return entry_id in self._left and not self._free


def own_gateway_key(key: str) -> bool:
    """Whether a device or entity key belongs to the gateway device itself."""
    uid = key.rsplit("|", 1)[-1]
    return uid == GATEWAY_PLACEHOLDER or uid.startswith(
        f"{GATEWAY_PLACEHOLDER}_gateway_"
    )


def device_owners(backup: dict[str, Any]) -> dict[str, str]:
    """Return the config entry of each saved device, taken from its entities."""
    return {
        entity["device_id"]: entity["config_entry_id"]
        for entity in backup.get("entities", [])
        if "key" in entity and entity.get("device_id") and entity.get("config_entry_id")
    }


# --------------------------------------------------------------------------
# Backup
# --------------------------------------------------------------------------


def registry_record(entry: dict[str, Any]) -> dict[str, Any]:
    """Keep the user-facing fields of an entity registry entry."""
    keep = (
        "entity_id",
        "id",
        "unique_id",
        "platform",
        "device_id",
        "config_entry_id",
        "name",
        "original_name",
        "icon",
        "area_id",
        "labels",
        "aliases",
        "categories",
        "device_class",
        "original_device_class",
        "hidden_by",
        "disabled_by",
        "entity_category",
        "options",
    )
    return {key: entry.get(key) for key in keep if key in entry}


def blueprint_file(config_dir: str, domain: str, path: str) -> Path | None:
    """Return the file of one blueprint, or None for a path that leaves its folder.

    Domain and path come from Home Assistant or a file. They are checked as text
    first: resolving "\\\\host\\share" on Windows would already contact that host.
    """
    if domain not in BLUEPRINT_DOMAINS:
        return None
    for flavour in (PurePosixPath, PureWindowsPath):
        parts = flavour(path)
        if parts.anchor or ".." in parts.parts:
            return None
    base = (Path(config_dir) / "blueprints" / domain).resolve()
    file = (base / path).resolve()
    # A link below the folder could still point out of it.
    return file if file.is_relative_to(base) else None


def read_blueprint(config_dir: str, domain: str, path: str) -> str | None:
    """Read one blueprint from the configuration folder, if it can be read."""
    file = blueprint_file(config_dir, domain, path)
    if file is None or not file.is_file():
        return None
    try:
        return file.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        # Locked, not readable or not UTF-8.
        return None


def used_actions(config: Any, seen: set[int] | None = None) -> set[str]:
    """Return what an automation or script does when it runs."""
    found: set[str] = set()
    # YAML aliases repeat one object over and over: visit each only once.
    seen = set() if seen is None else seen
    if isinstance(config, (dict, list)):
        if id(config) in seen:
            return found
        seen.add(id(config))
    if isinstance(config, list):
        for item in config:
            found |= used_actions(item, seen)
    if not isinstance(config, dict):
        return found
    for key, value in config.items():
        if key in ("action", "service", "service_template") and isinstance(value, str):
            # Buttons of a notification also have an "action"; services have a dot.
            if "." in value or "{" in value:
                found.add(value)
        elif key in ("action", "service") and not isinstance(
            value, (str, list, dict, type(None))
        ):
            found.add("eine Aktion aus einer Eingabe (!input)")
        elif key == "scene" and isinstance(value, str):
            found.add("scene.turn_on")
        elif key == "use_blueprint" and isinstance(value, dict):
            found.add(f"Blueprint {value.get('path')}")
        found |= used_actions(value, seen)
    # A device action names no service; triggers and conditions look alike.
    if {"device_id", "domain", "type"} <= config.keys() and not (
        config.keys() & {"trigger", "platform", "condition"}
    ):
        found.add(f"{config['domain']}: {config['type']} (Geräteaktion)")
    return found


def same_data(old: Any, new: Any, seen: set[tuple[int, int]] | None = None) -> bool:
    """Compare parsed YAML; unlike ``==`` it stays fast with nested aliases."""
    seen = set() if seen is None else seen
    if isinstance(old, dict) and isinstance(new, dict):
        if (id(old), id(new)) in seen:
            return True
        seen.add((id(old), id(new)))
        return old.keys() == new.keys() and all(
            same_data(value, new[key], seen) for key, value in old.items()
        )
    if isinstance(old, list) and isinstance(new, list):
        if (id(old), id(new)) in seen:
            return True
        seen.add((id(old), id(new)))
        return len(old) == len(new) and all(
            same_data(a, b, seen) for a, b in zip(old, new, strict=True)
        )
    return type(old) is type(new) and bool(old == new)


def yaml_actions(text: str) -> set[str]:
    """Return the service names written in a blueprint, without parsing it."""
    name = r"""(?<![\w-])(?:action|service|service_template)['"]?[ \t]*:[ \t]*['"]?"""
    found = set(re.findall(name + r"([a-z0-9_]+\.[a-z0-9_]+)", text))
    if re.search(name + r"\{[{%]", text):
        found.add("eine Aktion, deren Name erst beim Ausführen entsteht")
    return found


async def backup_blueprint(
    client: HAClient,
    domain: str,
    path: str,
    entry: dict[str, Any],
    config_dir: str | None,
) -> dict[str, Any]:
    """Save one blueprint: metadata plus its YAML where it can be read."""
    meta = entry.get("metadata") or {}
    record: dict[str, Any] = {
        "domain": domain,
        "path": path,
        "name": meta.get("name"),
        "source_url": meta.get("source_url"),
        "content": None,
        "origin": None,
    }
    if config_dir:
        # Unreadable: try the source URL instead.
        record["content"] = read_blueprint(config_dir, domain, path)
        if record["content"] is not None:
            record["origin"] = "config_dir"
            return record
    if record["source_url"]:
        try:
            imported = await client.ws("blueprint/import", url=record["source_url"])
        except HAError:
            imported = None
        if isinstance(imported, dict) and imported.get("raw_data"):
            record["content"] = imported["raw_data"]
            record["origin"] = "source_url"
    return record


async def build_backup(
    client: HAClient, args: argparse.Namespace, *, verbose: bool = True
) -> dict[str, Any] | None:
    """Read everything that belongs to the integration into a backup dict."""
    integration: str = args.integration
    snap = await read_snapshot(client)
    gateways = select_gateways(snap.entries, integration, args.gateway)
    if not gateways:
        say(f"Keine Einträge der Integration '{integration}' gefunden.")
        return None
    prefixes = gateway_prefixes(snap, integration, {g["entry_id"] for g in gateways})
    wanted_prefixes = getattr(args, "match_prefixes", None)
    if wanted_prefixes:
        # Compare: only the gateways of the saved backup. After a swap one of
        # them does not match; then all entries are compared.
        matching = [g for g in gateways if prefixes[g["entry_id"]] in wanted_prefixes]
        if len(matching) == len(wanted_prefixes):
            gateways = matching
    entry_ids = {g["entry_id"] for g in gateways}
    prefix_list = [p for p in prefixes.values() if p]
    warnings: list[str] = []
    gateway_records = [
        await gateway_record(client, integration, gw, prefixes[gw["entry_id"]])
        for gw in gateways
    ]
    if verbose:
        say(f"Home Assistant {client.ha_version}, Integration {integration}")
    for gw, record in zip(gateways, gateway_records, strict=True):
        if verbose:
            address = record.get("host") or "Adresse unbekannt"
            say(f"  Eintrag '{gw['title']}' ({gw['state']}), Gateway {address}")
        if not prefixes[gw["entry_id"]]:
            warnings.append(
                f"Für '{gw['title']}' wurde keine Gateway-ID gefunden. Zuordnung "
                "läuft dann über die volle unique_id (nur gleiches Gateway)."
            )

    # Integration devices and entities.
    devices = [
        d for d in snap.devices if entry_ids.intersection(d.get("config_entries", []))
    ]
    device_ids = {d["id"] for d in devices}
    core_entities = {
        e["entity_id"] for e in snap.entities if e.get("config_entry_id") in entry_ids
    }
    core_hex = set(device_ids) | {
        e["id"] for e in snap.entities if e["entity_id"] in core_entities
    }

    # Config entry helpers.
    helper_entries = await client.ws("config_entries/get", type_filter=["helper"])
    helpers: list[dict[str, Any]] = []
    for helper in helper_entries:
        ents = snap.entities_of_entry(helper["entry_id"])
        options: dict[str, Any] = {}
        if helper.get("supports_options"):
            options = await read_entry_options(client, helper["entry_id"])
        record = {
            "domain": helper["domain"],
            "entry_id": helper["entry_id"],
            "title": helper["title"],
            "helper_type": entity_domain(ents[0]["entity_id"]) if ents else None,
            "options": options,
            "entity_ids": [e["entity_id"] for e in ents],
        }
        if helper["domain"] == "switch_as_x" and ents:
            wrapped = (ents[0].get("options") or {}).get("switch_as_x") or {}
            record["source_entity_id"] = wrapped.get("entity_id")
            record["invert"] = wrapped.get("invert")
        helpers.append(record)

    # Storage helpers (input_* and friends).
    storage_items: dict[str, dict[str, Any]] = {}
    for domain in STORAGE_HELPER_DOMAINS:
        try:
            items = await client.ws(f"{domain}/list")
        except HAError:
            continue
        for item in items:
            reg = snap.find_entity(domain, item["id"])
            entity_id = reg["entity_id"] if reg else f"{domain}.{item['id']}"
            storage_items[entity_id] = {"domain": domain, "item": item}

    # Automations, scripts, scenes saved through the UI.
    configs: dict[str, dict[str, Any]] = {}
    for kind in CONFIG_KINDS:
        platform = CONFIG_KIND_PLATFORM[kind]
        for reg in snap.entities:
            if reg["platform"] != platform or entity_domain(reg["entity_id"]) != kind:
                continue
            status, body = await client.rest("GET", config_path(kind, reg["unique_id"]))
            if status != 200 or not isinstance(body, dict):
                continue
            configs[reg["entity_id"]] = {
                "kind": kind,
                "key": reg["unique_id"],
                "config": body,
            }

    # Which helpers and configs belong to the integration (forward closure).
    helper_by_entity = {eid: h for h in helpers for eid in h["entity_ids"]}
    included_helpers: dict[str, dict[str, Any]] = {}
    included_storage: dict[str, dict[str, Any]] = {}
    included_configs: dict[str, dict[str, Any]] = {}

    def refs_of_helper(helper: dict[str, Any]) -> tuple[set[str], set[str]]:
        return referenced_tokens([helper["options"], helper.get("source_entity_id")])

    changed = True
    while changed:
        changed = False
        for helper in helpers:
            if helper["entry_id"] in included_helpers:
                continue
            ent_refs, hex_refs = refs_of_helper(helper)
            if args.everything or ent_refs & core_entities or hex_refs & core_hex:
                included_helpers[helper["entry_id"]] = helper
                core_entities.update(helper["entity_ids"])
                core_hex.update(
                    e["id"]
                    for e in snap.entities
                    if e.get("config_entry_id") == helper["entry_id"]
                )
                changed = True
        for entity_id, cfg in configs.items():
            if entity_id in included_configs:
                continue
            ent_refs, hex_refs = referenced_tokens(cfg["config"])
            if args.everything or ent_refs & core_entities or hex_refs & core_hex:
                included_configs[entity_id] = cfg
                core_entities.add(entity_id)
                changed = True
    if args.everything:
        included_storage.update(storage_items)

    # Pull in what the included items need (backward closure).
    queue: list[Any] = [h["options"] for h in included_helpers.values()]
    queue += [c["config"] for c in included_configs.values()]
    while queue:
        ent_refs, _ = referenced_tokens(queue.pop())
        for ref in sorted(ent_refs):
            if ref in storage_items and ref not in included_storage:
                included_storage[ref] = storage_items[ref]
            elif ref in configs and ref not in included_configs:
                included_configs[ref] = configs[ref]
                queue.append(configs[ref]["config"])
            elif ref in helper_by_entity:
                helper = helper_by_entity[ref]
                if helper["entry_id"] not in included_helpers:
                    included_helpers[helper["entry_id"]] = helper
                    queue.append([helper["options"], helper.get("source_entity_id")])
            elif (
                ref in snap.by_entity_id
                and snap.by_entity_id[ref]["platform"] in ("template", "group")
                and not snap.by_entity_id[ref].get("config_entry_id")
            ):
                warnings.append(
                    f"{ref} ist in YAML definiert und wird nicht gesichert "
                    "(liegt in der configuration.yaml bzw. in packages)."
                )

    # Left out on request. This comes after the search for what belongs
    # together, so the other parts hold the same as in a full backup.
    skipped = set(getattr(args, "skip", None) or ())
    if "configs" in skipped:
        included_configs.clear()
    if "helpers" in skipped:
        if (included_helpers or included_storage) and included_configs:
            warnings.append(
                "Helfer sind nicht gesichert. Automationen, die welche nutzen, "
                "laufen nach dem Wiederherstellen nur, wenn die Helfer noch da sind."
            )
        included_helpers.clear()
        included_storage.clear()

    # Blueprints: the ones used by included automations and scripts, or all
    # of them with --everything. Their YAML comes from the config folder
    # (exact copy) or, failing that, from the source URL they were imported from.
    blueprints: list[dict[str, Any]] = []
    for kind in BLUEPRINT_DOMAINS:
        used = {
            cfg["config"]["use_blueprint"]["path"]
            for cfg in included_configs.values()
            if cfg["kind"] == kind
            and isinstance(cfg["config"].get("use_blueprint"), dict)
        }
        try:
            available = await client.ws("blueprint/list", domain=kind)
        except HAError:
            available = {}
        take_all = args.everything and "configs" not in skipped
        wanted = sorted(set(available) if take_all else used)
        for path in wanted:
            record = await backup_blueprint(
                client, kind, path, available.get(path) or {}, args.config_dir
            )
            if record.get("content") is None:
                warnings.append(
                    f"Blueprint {kind}/{path}: Inhalt nicht lesbar (kein "
                    "Konfigurationsordner, keine Quelle). Nur der Verweis ist "
                    "gesichert."
                )
            blueprints.append(record)

    # Dashboards that show any of the entities kept so far.
    dashboards: list[dict[str, Any]] = []
    if "dashboards" not in skipped:
        dashboards = await backup_dashboards(
            client,
            core_entities,
            args.everything,
            warnings,
            getattr(args, "keep_dashboards", None),
        )

    # Full registry entries for everything we keep.
    all_entity_ids = (
        {e["entity_id"] for e in snap.entities if e.get("config_entry_id") in entry_ids}
        | {eid for h in included_helpers.values() for eid in h["entity_ids"]}
        | set(included_storage)
        | set(included_configs)
    )
    extended = await extended_entities(client, all_entity_ids)
    entity_records: list[dict[str, Any]] = []
    for entity_id in sorted(all_entity_ids):
        reg = extended.get(entity_id)
        if reg is None:
            continue
        record = registry_record(reg)
        if reg.get("config_entry_id") in entry_ids:
            record["key"] = entity_key(reg, prefix_list)
        entity_records.append(record)

    backup = {
        "format": FORMAT_NAME,
        "format_version": FORMAT_VERSION,
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "ha_version": client.ha_version,
        "integration": integration,
        "everything": bool(args.everything),
        "skipped": sorted(skipped),
        "gateways": gateway_records,
        "floors": snap.floors,
        "areas": snap.areas,
        "labels": snap.labels,
        "categories": snap.categories,
        "devices": [
            {
                "id": d["id"],
                "keys": device_keys(d, integration, prefix_list),
                "name": d.get("name"),
                "name_by_user": d.get("name_by_user"),
                "area_id": d.get("area_id"),
                "labels": d.get("labels", []),
                "disabled_by": d.get("disabled_by"),
                "model": d.get("model"),
            }
            for d in devices
        ],
        "entities": entity_records,
        "entry_helpers": list(included_helpers.values()),
        "storage_helpers": [
            {"entity_id": eid, **value}
            for eid, value in sorted(included_storage.items())
        ],
        "configs": [
            {"entity_id": eid, **value}
            for eid, value in sorted(included_configs.items())
        ],
        "blueprints": blueprints,
        "dashboards": dashboards,
        "warnings": [],
    }
    for helper in included_helpers.values():
        if "error" in helper["options"] or "menu" in helper["options"]:
            warnings.append(
                f"Optionen von Helfer '{helper['title']}' ({helper['domain']}) "
                "konnten nicht gelesen werden."
            )
    backup["warnings"] = sorted(set(warnings))
    return backup


async def cmd_backup(client: HAClient, args: argparse.Namespace) -> int:
    """Write a backup file."""
    backup = await build_backup(client, args)
    if backup is None:
        return 1
    out = Path(args.output or default_backup_name(backup["integration"]))
    write_private(out, json.dumps(backup, ensure_ascii=False, indent=1))
    configs = backup["configs"]
    blueprints = backup["blueprints"]
    say(f"\nGesichert nach {out}")
    say(f"  Geräte:          {len(backup['devices'])}")
    say(f"  Entitäten:       {len(backup['entities'])}")
    disabled = sum(1 for e in backup["entities"] if e.get("disabled_by"))
    hidden = sum(1 for e in backup["entities"] if e.get("hidden_by"))
    say(f"    davon deaktiviert {disabled}, versteckt {hidden}")
    say(f"  Helfer (Eintrag):{len(backup['entry_helpers']):>4}")
    say(f"  Helfer (input_*):{len(backup['storage_helpers']):>4}")
    for kind in CONFIG_KINDS:
        count = sum(1 for c in configs if c["kind"] == kind)
        say(f"  {kind:<16} {count}")
    say(f"  Etagen:          {len(backup['floors'])}")
    say(f"  Bereiche:        {len(backup['areas'])}")
    say(f"  Labels:          {len(backup['labels'])}")
    say(f"  Dashboards:      {len(backup['dashboards'])}")
    say(
        f"  Blueprints:      {sum(1 for b in blueprints if b.get('content'))} "
        f"von {len(blueprints)} mit Inhalt"
    )
    for line in backup["warnings"]:
        say(f"  Hinweis: {line}")
    return 0


def default_backup_name(integration: str) -> str:
    """Build a file name with a timestamp."""
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return f"ha-backup-{integration}-{stamp}.json"


def write_private(path: Path, text: str) -> None:
    """Write a file readable only by the current user where the OS supports it."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    fd = os.open(path, flags, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)


# --------------------------------------------------------------------------
# Restore
# --------------------------------------------------------------------------


class Restorer:
    """Plans and applies a restore."""

    def __init__(
        self, client: HAClient, backup: dict[str, Any], args: argparse.Namespace
    ) -> None:
        """Prepare a restore run."""
        self.client = client
        self.backup = backup
        self.args = args
        self.dry_run = not args.apply
        self.overwrite = args.overwrite
        self.report = Report(self.dry_run, keeps_existing=not args.overwrite)
        self.maps = Maps()
        self.snap: Snapshot
        self.integration: str = backup["integration"]
        self.backup_entities = {e["entity_id"]: e for e in backup["entities"]}
        # Entity IDs that the dry run pretends exist after earlier steps.
        self.planned: set[str] = set()
        # Full registry entries fetched ahead, by entity ID.
        self.extended: dict[str, dict[str, Any]] = {}

    # -- generic -----------------------------------------------------------

    async def refresh(self) -> None:
        """Reload the registries."""
        self.snap = await read_snapshot(self.client)

    def taken(self, entity_id: str) -> bool:
        """Whether an entity ID is in use in the target."""
        return entity_id in self.snap.by_entity_id or entity_id in self.snap.states

    async def ws_change(
        self, kind: str, text: str, msg_type: str, **payload: Any
    ) -> Any:
        """Run a changing WebSocket command, or only report it in a dry run."""
        self.report.action(kind, text)
        if self.dry_run:
            return None
        try:
            return await self.client.ws(msg_type, **payload)
        except HAError as err:
            self.report.undo(kind)
            self.report.error(f"{text}: {err}")
            return None

    async def wait_for_entity(
        self, platform: str, unique_id: str | None = None, entry_id: str | None = None
    ) -> list[dict[str, Any]]:
        """Wait until a freshly created entity shows up in the registry."""
        deadline = asyncio.get_running_loop().time() + REGISTRY_WAIT_SECONDS
        while True:
            entities = await self.client.ws("config/entity_registry/list")
            found = [
                e
                for e in entities
                if (entry_id is not None and e.get("config_entry_id") == entry_id)
                or (
                    unique_id is not None
                    and e["platform"] == platform
                    and e["unique_id"] == unique_id
                )
            ]
            if found or asyncio.get_running_loop().time() > deadline:
                self.snap.entities = entities
                return found
            await asyncio.sleep(0.5)

    async def adopt_entity(
        self, current: dict[str, Any] | None, saved: dict[str, Any] | None, label: str
    ) -> None:
        """Give a target entity the entity ID and settings it had in the backup."""
        if saved is None:
            return
        if current is None:
            if self.dry_run:
                self.planned.add(saved["entity_id"])
            return
        wanted = saved["entity_id"]
        entity_id = current["entity_id"]
        if entity_id != wanted:
            if self.taken(wanted) and wanted not in self.planned:
                self.report.todo(
                    f"{label}: {entity_id} kann nicht in {wanted} umbenannt werden, "
                    "die ID ist schon vergeben. Verweise werden auf "
                    f"{entity_id} umgeschrieben."
                )
                self.maps.entity_ids[wanted] = entity_id
            else:
                result = await self.ws_change(
                    "Entitäten umbenannt",
                    f"{entity_id} in {wanted} umbenennen",
                    "config/entity_registry/update",
                    entity_id=entity_id,
                    new_entity_id=wanted,
                )
                if result is not None or self.dry_run:
                    entity_id = wanted
                if self.dry_run:
                    self.planned.add(wanted)
        if saved.get("id") and current.get("id") and saved["id"] != current["id"]:
            self.maps.hex_ids[saved["id"]] = current["id"]
        await self.apply_entity_settings(entity_id, current, saved)

    async def apply_entity_settings(
        self, entity_id: str, current: dict[str, Any], saved: dict[str, Any]
    ) -> None:
        """Copy name, area, labels and the other user settings."""
        full = self.extended.get(current["entity_id"])
        if full is None:
            fetched = await extended_entities(self.client, [current["entity_id"]])
            full = fetched.get(current["entity_id"], current)
        maps = self.maps
        changes: dict[str, Any] = {}
        for key in ("name", "icon"):
            if saved.get(key) != full.get(key):
                changes[key] = saved.get(key)
        area = maps.area(saved.get("area_id"))
        if area != full.get("area_id"):
            changes["area_id"] = area
        labels = maps.label_list(saved.get("labels") or [])
        if labels != sorted(full.get("labels") or []):
            changes["labels"] = labels
        if "aliases" in saved and (saved.get("aliases") or []) != (
            full.get("aliases") or []
        ):
            changes["aliases"] = saved.get("aliases") or []
        if saved.get("device_class") != full.get("device_class"):
            changes["device_class"] = saved.get("device_class")
        categories = {
            scope: maps.categories.get(cat, cat)
            for scope, cat in (saved.get("categories") or {}).items()
        }
        for scope in full.get("categories") or {}:
            categories.setdefault(scope, None)
        if categories and categories != (full.get("categories") or {}):
            changes["categories"] = categories
        for flag in ("hidden_by", "disabled_by"):
            wanted_flag = flag_change(saved.get(flag), full.get(flag))
            if wanted_flag is not KEEP:
                changes[flag] = wanted_flag
        if changes:
            await self.ws_change(
                "Entitäten angepasst",
                f"{entity_id} anpassen: {', '.join(sorted(changes))}",
                "config/entity_registry/update",
                entity_id=entity_id,
                **changes,
            )
        current_options = full.get("options") or {}
        for domain, values in (saved.get("options") or {}).items():
            if (
                domain in OWNED_OPTION_DOMAINS
                or domain.endswith(OWNED_OPTION_SUFFIX)
                or current_options.get(domain) == values
            ):
                continue
            await self.ws_change(
                "Entitäts-Optionen gesetzt",
                f"{entity_id}: Optionen '{domain}' setzen",
                "config/entity_registry/update",
                entity_id=entity_id,
                options_domain=domain,
                options=values,
            )

    # -- floors, labels, categories, areas ---------------------------------

    async def restore_structure(self) -> None:
        """Create missing floors, labels, categories and areas."""
        self.report.step("Etagen, Labels, Kategorien, Bereiche")
        snap = self.snap
        await self._restore_named(
            self.backup.get("floors", []),
            snap.floors,
            id_key="floor_id",
            mapping=self.maps.floors,
            kind="Etagen angelegt",
            msg_type="config/floor_registry/create",
            build=lambda f: {
                "name": f["name"],
                "level": f.get("level"),
                "icon": f.get("icon"),
                "aliases": f.get("aliases") or [],
            },
        )
        await self._restore_named(
            self.backup.get("labels", []),
            snap.labels,
            id_key="label_id",
            mapping=self.maps.labels,
            kind="Labels angelegt",
            msg_type="config/label_registry/create",
            build=lambda lb: {
                key: lb.get(key)
                for key in ("name", "icon", "color", "description")
                if lb.get(key) is not None
            },
        )
        for scope, saved in (self.backup.get("categories") or {}).items():
            await self._restore_named(
                saved,
                snap.categories.get(scope, []),
                id_key="category_id",
                mapping=self.maps.categories,
                kind="Kategorien angelegt",
                msg_type="config/category_registry/create",
                build=partial(category_payload, scope),
            )
        await self._restore_named(
            self.backup.get("areas", []),
            snap.areas,
            id_key="area_id",
            mapping=self.maps.areas,
            kind="Bereiche angelegt",
            msg_type="config/area_registry/create",
            build=lambda a: {
                "name": a["name"],
                "floor_id": self.maps.floor(a.get("floor_id")),
                "icon": a.get("icon"),
                "aliases": a.get("aliases") or [],
                "labels": self.maps.label_list(a.get("labels") or []),
            },
        )
        changed_areas = {k: v for k, v in self.maps.areas.items() if k != v}
        if changed_areas:
            self.report.info(
                "Bereiche mit neuer ID (Verweise werden umgeschrieben): "
                + ", ".join(f"{k} -> {v}" for k, v in changed_areas.items())
            )
            self.report.todo(
                "Templates mit area_entities('...') o. ä. auf die neuen "
                "Bereichs-IDs prüfen: " + ", ".join(changed_areas)
            )

    async def _restore_named(
        self,
        saved: list[dict[str, Any]],
        current: list[dict[str, Any]],
        *,
        id_key: str,
        mapping: dict[str, str],
        kind: str,
        msg_type: str,
        build: Callable[[dict[str, Any]], dict[str, Any]],
    ) -> None:
        by_id = {item[id_key]: item for item in current}
        by_name = {str(item.get("name", "")).casefold(): item for item in current}
        for item in saved:
            old_id = item[id_key]
            if old_id in by_id:
                mapping[old_id] = old_id
                continue
            match = by_name.get(str(item.get("name", "")).casefold())
            if match is not None:
                mapping[old_id] = match[id_key]
                continue
            payload = {k: v for k, v in build(item).items() if v is not None}
            result = await self.ws_change(
                kind, f"'{item.get('name')}' anlegen", msg_type, **payload
            )
            mapping[old_id] = result[id_key] if isinstance(result, dict) else old_id

    # -- integration devices and entities ----------------------------------

    async def restore_integration(self) -> None:
        """Match devices and entities of the integration and apply settings."""
        self.report.step(f"Geräte und Entitäten von {self.integration}")
        gateways = select_gateways(
            self.snap.entries, self.integration, self.args.gateway
        )
        if not gateways:
            found = await discovered_gateways(self.client, self.integration)
            saved_hosts = [
                g["host"] for g in self.backup.get("gateways", []) if g.get("host")
            ]
            hint = ""
            if found:
                hint = (
                    f" Home Assistant hat ein Gateway unter {', '.join(found)} "
                    "gefunden: Einstellungen > Geräte & Dienste > Entdeckt."
                )
            elif saved_hosts:
                hint = f" Adresse laut Sicherung: {', '.join(saved_hosts)}."
            self.report.todo(
                f"Kein Eintrag von {self.integration} vorhanden. Erst das Gateway "
                f"hinzufügen, dann den Restore wiederholen.{hint}"
            )
            return
        entry_ids = {g["entry_id"] for g in gateways}
        prefix_of = gateway_prefixes(self.snap, self.integration, entry_ids)
        prefixes = [p for p in prefix_of.values() if p]
        match = GatewayMatch(
            self.backup,
            [{"entry_id": entry, "prefix": prefix_of[entry]} for entry in prefix_of],
        )
        for gw in gateways:
            self.report.info(f"Ziel: '{gw['title']}' ({gw['state']})")
        for saved_gateway in self.backup.get("gateways", []):
            if match.absent(saved_gateway.get("entry_id")):
                self.report.todo(
                    f"Gateway '{saved_gateway.get('title')}' ist nicht eingerichtet. "
                    "Seine Geräte werden ausgelassen. Gateway hinzufügen und noch "
                    "einmal wiederherstellen."
                )
        await self.restore_gateway_settings(gateways, match)

        devices_by_key: dict[tuple[str, str], dict[str, Any]] = {}
        for device in self.snap.devices:
            for entry_id in entry_ids.intersection(device.get("config_entries", [])):
                for key in device_keys(device, self.integration, prefixes):
                    devices_by_key.setdefault((entry_id, key), device)
        missing_devices = 0
        for saved in self.backup["devices"]:
            owner = match.owners.get(saved["id"])
            target = next(
                (
                    devices_by_key[entry_id, key]
                    for entry_id in match.candidates(owner, saved["keys"])
                    for key in saved["keys"]
                    if (entry_id, key) in devices_by_key
                ),
                None,
            )
            if target is None and match.absent(owner):
                missing_devices += 1
                continue
            if target is None:
                missing_devices += 1
                self.report.todo(
                    f"Gerät '{saved.get('name_by_user') or saved.get('name')}' fehlt "
                    "am Gateway (nicht angelernt?)."
                )
                continue
            if saved["id"] != target["id"]:
                self.maps.hex_ids[saved["id"]] = target["id"]
            changes: dict[str, Any] = {}
            area = self.maps.area(saved.get("area_id"))
            if area != target.get("area_id"):
                changes["area_id"] = area
            if saved.get("name_by_user") != target.get("name_by_user"):
                changes["name_by_user"] = saved.get("name_by_user")
            labels = self.maps.label_list(saved.get("labels") or [])
            if labels != sorted(target.get("labels") or []):
                changes["labels"] = labels
            wanted_flag = flag_change(
                saved.get("disabled_by"), target.get("disabled_by")
            )
            if wanted_flag is not KEEP:
                changes["disabled_by"] = wanted_flag
            if changes:
                await self.ws_change(
                    "Geräte angepasst",
                    f"Gerät '{saved.get('name_by_user') or saved.get('name')}' "
                    f"anpassen: {', '.join(sorted(changes))}",
                    "config/device_registry/update",
                    device_id=target["id"],
                    **changes,
                )

        entities_by_key: dict[tuple[str, str], dict[str, Any]] = {}
        for entity in self.snap.entities:
            entry_id = entity.get("config_entry_id")
            if entry_id is not None and entry_id in entry_ids:
                entities_by_key.setdefault(
                    (entry_id, entity_key(entity, prefixes)), entity
                )
        saved_entities = [e for e in self.backup["entities"] if "key" in e]
        matched: list[tuple[dict[str, Any], dict[str, Any]]] = []
        missing_entities = 0
        for saved in saved_entities:
            key, owner = saved["key"], saved.get("config_entry_id")
            target = next(
                (
                    entities_by_key[entry_id, key]
                    for entry_id in match.candidates(owner, [key])
                    if (entry_id, key) in entities_by_key
                ),
                None,
            )
            if target is None:
                missing_entities += not match.absent(owner)
                continue
            matched.append((target, saved))
        self.extended = await extended_entities(
            self.client, [target["entity_id"] for target, _ in matched]
        )
        for target, saved in matched:
            await self.adopt_entity(target, saved, "Entität")
        self.extended = {}
        self.report.info(
            f"{len(matched)} von {len(saved_entities)} Entitäten zugeordnet, "
            f"{len(self.backup['devices']) - missing_devices} von "
            f"{len(self.backup['devices'])} Geräten."
        )
        if missing_entities:
            self.report.todo(
                f"{missing_entities} gesicherte Entitäten gibt es am Ziel nicht "
                "(Geräte fehlen oder Funktionen sind anders)."
            )

    async def restore_gateway_settings(
        self, gateways: list[dict[str, Any]], match: GatewayMatch
    ) -> None:
        """Copy title, entry preferences and options to the matching gateway."""
        by_id = {g["entry_id"]: g for g in gateways}
        for saved in self.backup.get("gateways", []):
            target = by_id.get(match.pairs.get(saved.get("entry_id") or "", ""))
            if target is None:
                continue
            label = f"Gateway '{target['title']}'"
            if saved.get("host"):
                current = await read_gateway_address(
                    self.client, self.integration, target["entry_id"]
                )
                if current.get("host") and current["host"] != saved["host"]:
                    self.report.info(
                        f"{label} läuft jetzt unter {current['host']}, "
                        f"gesichert war {saved['host']}."
                    )
            changes: dict[str, Any] = {}
            title = custom_title(saved)
            if title and title != target["title"]:
                changes["title"] = title
            for pref in ("pref_disable_new_entities", "pref_disable_polling"):
                if saved.get(pref) is not None and saved[pref] != target.get(pref):
                    changes[pref] = saved[pref]
            if changes:
                await self.ws_change(
                    "Gateway-Einstellungen gesetzt",
                    f"{label}: {', '.join(sorted(changes))}",
                    "config_entries/update",
                    entry_id=target["entry_id"],
                    **changes,
                )
            await self.restore_gateway_options(target, saved, label)

    async def restore_gateway_options(
        self, target: dict[str, Any], saved: dict[str, Any], label: str
    ) -> None:
        """Submit the saved options through the options flow when they differ."""
        wanted = (saved.get("options") or {}).get("values")
        if not wanted or not target.get("supports_options"):
            return
        current = (await read_entry_options(self.client, target["entry_id"])).get(
            "values"
        )
        if current is None or current == wanted:
            return
        values = dict(wanted)
        for key in CONFIRMED_OPTIONS:
            if values.get(key) and not current.get(key):
                values[key] = current.get(key, False)
                self.report.todo(
                    f"{label}: '{key}' war in der Sicherung eingeschaltet. Das "
                    "bestätigst du bitte selbst in den Optionen des Eintrags."
                )
        if values == current:
            return
        await self.submit_options(
            target["entry_id"], current, values, "Gateway-Einstellungen gesetzt", label
        )

    async def submit_options(
        self,
        entry_id: str,
        current: dict[str, Any],
        values: dict[str, Any],
        kind: str,
        label: str,
    ) -> None:
        """Walk an entry's options flow with ``values``, or only report it."""
        keys = {*values, *current}
        changed = sorted(k for k in keys if values.get(k) != current.get(k))
        self.report.action(kind, f"{label}: Optionen {', '.join(changed)}")
        if self.dry_run:
            return
        status, result = await self.client.rest(
            "POST",
            "/api/config/config_entries/options/flow",
            {"handler": entry_id},
        )
        if status != 200 or not isinstance(result, dict) or "flow_id" not in result:
            self.report.undo(kind)
            self.report.error(f"{label}: Optionen nicht änderbar (HTTP {status})")
            return
        flow_id = result["flow_id"]
        payload, _ = flow_payload(result.get("data_schema") or [], values, None)
        status, result = await self.client.rest(
            "POST", f"/api/config/config_entries/options/flow/{flow_id}", payload
        )
        if status != 200 or not isinstance(result, dict):
            self.report.undo(kind)
            self.report.error(f"{label}: Optionen: HTTP {status}: {result}")
        elif result.get("type") == "form" and not result.get("errors"):
            self.report.undo(kind)
            await self.client.rest(
                "DELETE", f"/api/config/config_entries/options/flow/{flow_id}"
            )
            self.report.todo(
                f"{label}: Die Optionen haben mehrere Schritte, bitte selbst setzen."
            )
        elif result.get("type") != "create_entry":
            self.report.undo(kind)
            await self.client.rest(
                "DELETE", f"/api/config/config_entries/options/flow/{flow_id}"
            )
            self.report.error(
                f"{label}: Optionen nicht übernommen ({result.get('type')})"
            )

    # -- storage helpers ---------------------------------------------------

    async def restore_storage_helpers(self) -> None:
        """Create input_* and similar helpers that are missing."""
        self.report.step("Helfer (input_*, Zähler, Timer, Zeitpläne)")
        lists: dict[str, list[dict[str, Any]]] = {}
        for record in self.backup.get("storage_helpers", []):
            domain = record["domain"]
            item = record["item"]
            saved = self.backup_entities.get(record["entity_id"])
            if domain not in lists:
                try:
                    lists[domain] = await self.client.ws(f"{domain}/list")
                except HAError as err:
                    self.report.error(f"{domain} nicht verfügbar: {err}")
                    lists[domain] = []
            existing = next((i for i in lists[domain] if i["id"] == item["id"]), None)
            if existing is not None:
                if self.overwrite and existing != item:
                    fields = {k: v for k, v in item.items() if k != "id"}
                    await self.ws_change(
                        "Helfer aktualisiert",
                        f"{record['entity_id']} auf Stand der Sicherung bringen",
                        f"{domain}/update",
                        **{f"{domain}_id": item["id"]},
                        **fields,
                    )
                current = self.snap.find_entity(domain, item["id"])
                await self.adopt_entity(current, saved, "Helfer")
                continue
            if self.taken(record["entity_id"]):
                self.report.info(
                    f"{record['entity_id']} existiert schon (YAML?), nicht angelegt."
                )
                continue
            fields = {k: v for k, v in item.items() if k != "id"}
            result = await self.ws_change(
                "Helfer angelegt",
                f"{record['entity_id']} anlegen ('{item.get('name')}')",
                f"{domain}/create",
                **fields,
            )
            if self.dry_run:
                self.planned.add(record["entity_id"])
                continue
            if isinstance(result, dict):
                found = await self.wait_for_entity(domain, unique_id=result["id"])
                await self.adopt_entity(found[0] if found else None, saved, "Helfer")

    # -- config entry helpers ----------------------------------------------

    def is_leftover(self, entity: dict[str, Any]) -> bool:
        """Whether an entity outlived its config entry.

        Home Assistant saves entries and entities at different times. After a
        power cut the entity of a deleted helper can still be registered.
        """
        entry_id = entity.get("config_entry_id")
        return entry_id is not None and all(
            entry["entry_id"] != entry_id for entry in self.snap.entries
        )

    async def remove_leftovers(self, helper: dict[str, Any]) -> None:
        """Free the entity IDs that leftovers of this helper still hold."""
        for saved_id in helper["entity_ids"]:
            entity = self.snap.by_entity_id.get(self.maps.entity(saved_id))
            if (
                entity is None
                or entity["platform"] != helper["domain"]
                or not self.is_leftover(entity)
            ):
                continue
            entity_id = entity["entity_id"]
            failures = len(self.report.errors)
            await self.ws_change(
                "Reste gelöschter Helfer entfernt",
                f"{entity_id} entfernen (der Helfer dazu fehlt)",
                "config/entity_registry/remove",
                entity_id=entity_id,
            )
            if len(self.report.errors) > failures:
                continue  # Still registered: its ID stays taken.
            self.snap.entities = [e for e in self.snap.entities if e is not entity]
            self.snap.states.pop(entity_id, None)

    def helper_exists(self, helper: dict[str, Any]) -> dict[str, Any] | None:
        """Find an existing helper entity of the same kind."""
        for saved_id in helper["entity_ids"]:
            current = self.snap.by_entity_id.get(self.maps.entity(saved_id))
            if (
                current
                and current["platform"] == helper["domain"]
                and not self.is_leftover(current)
            ):
                return current
        if helper["domain"] == "switch_as_x" and helper.get("source_entity_id"):
            source = self.maps.entity(helper["source_entity_id"])
            for entity in self.snap.entities:
                wrapped = (entity.get("options") or {}).get("switch_as_x") or {}
                if (
                    entity["platform"] == "switch_as_x"
                    and wrapped.get("entity_id") == source
                    and entity_domain(entity["entity_id"]) == helper["helper_type"]
                    and not self.is_leftover(entity)
                ):
                    return entity
        return None

    def helper_values(self, helper: dict[str, Any]) -> dict[str, Any]:
        """Values to fill into the helper's config flow."""
        values = dict(helper["options"].get("values") or {})
        if helper["domain"] == "switch_as_x":
            values["entity_id"] = helper.get("source_entity_id")
            values["target_domain"] = helper.get("helper_type")
            if helper.get("invert") is not None:
                values.setdefault("invert", helper["invert"])
        rewritten: dict[str, Any] = self.maps.rewrite(values)
        return rewritten

    def helper_ready(self, helper: dict[str, Any]) -> bool:
        """Whether every entity a helper refers to exists (or will)."""
        refs, _ = referenced_tokens(self.helper_values(helper))
        known = set(self.backup_entities) | set(self.snap.by_entity_id)
        needed = {ref for ref in refs if ref in known}
        return all(self.taken(ref) or ref in self.planned for ref in needed)

    async def known_helpers(self) -> list[dict[str, Any]]:
        """Return the saved helpers that Home Assistant lists as helpers.

        The domain can come from a file and decides which config flow is
        started with the saved values. A backup holds nothing but helpers, so
        any other integration is refused before anything is done with it.
        """
        saved: list[dict[str, Any]] = list(self.backup.get("entry_helpers", []))
        if not saved:
            return []
        try:
            listed = await self.client.ws("integration/descriptions")
        except HAError as err:
            self.report.error(f"Helfer übersprungen, Integrationen unlesbar: {err}")
            return []
        domains = {*listed["core"]["helper"], *listed["custom"]["helper"]}
        # An error in the dry run would keep the rest from being restored.
        refuse = self.report.todo if self.dry_run else self.report.error
        known: list[dict[str, Any]] = []
        for helper in saved:
            if helper["domain"] in domains:
                known.append(helper)
                continue
            refuse(
                f"Helfer '{helper['title']}' übersprungen: Die Integration "
                f"'{helper['domain']}' ist in diesem Home Assistant kein Helfer "
                "oder nicht installiert."
            )
        return known

    async def restore_entry_helpers(self) -> None:
        """Create Switch as X, group, template and other helpers."""
        self.report.step("Helfer (Schalter als X, Gruppen, Templates, ...)")
        pending = await self.known_helpers()
        for _ in range(len(pending) + 1):
            if not pending:
                break
            waiting: list[dict[str, Any]] = []
            for helper in pending:
                if self.helper_exists(helper) is None and not self.helper_ready(helper):
                    waiting.append(helper)
                    continue
                await self.restore_entry_helper(helper)
            if len(waiting) == len(pending):
                for helper in waiting:
                    await self.restore_entry_helper(helper)
                break
            pending = waiting

    async def restore_entry_helper(self, helper: dict[str, Any]) -> None:
        """Create or adjust one config entry helper."""
        label = f"Helfer '{helper['title']}' ({helper['domain']})"
        saved_entities = [
            self.backup_entities[eid]
            for eid in helper["entity_ids"]
            if eid in self.backup_entities
        ]
        existing = self.helper_exists(helper)
        if existing is not None:
            saved = next(
                (
                    s
                    for s in saved_entities
                    if entity_domain(s["entity_id"])
                    == entity_domain(existing["entity_id"])
                ),
                None,
            )
            await self.adopt_entity(existing, saved, label)
            if self.overwrite:
                await self.update_helper_options(helper, existing, label)
            return
        values = self.helper_values(helper)
        if helper["domain"] != "switch_as_x" and (
            "error" in helper["options"] or "menu" in helper["options"]
        ):
            self.report.todo(
                f"{label}: Optionen fehlen in der Sicherung, von Hand anlegen."
            )
            return
        source = values.get("entity_id")
        if (
            helper["domain"] == "switch_as_x"
            and not self.taken(str(source))
            and source not in self.planned
        ):
            self.report.todo(f"{label}: {source} fehlt noch, Helfer nicht angelegt.")
            return
        await self.remove_leftovers(helper)
        self.report.action(
            "Helfer angelegt",
            f"{label} anlegen"
            + (
                f" für {values.get('entity_id')}"
                if helper["domain"] == "switch_as_x"
                else ""
            ),
        )
        if self.dry_run:
            self.planned.update(e["entity_id"] for e in saved_entities)
            self.report.actions |= used_actions(values)
            return
        entry_id = await self.run_config_flow(helper, values, label)
        if entry_id is None:
            self.report.undo("Helfer angelegt")
            return
        self.report.actions |= used_actions(values)
        try:
            # The flow names the entry itself, e.g. after the wrapped switch.
            await self.client.ws(
                "config_entries/update", entry_id=entry_id, title=helper["title"]
            )
        except HAError as err:
            self.report.error(f"{label}: Titel nicht gesetzt ({err})")
        created = await self.wait_for_entity(helper["domain"], entry_id=entry_id)
        for saved in saved_entities:
            current = next(
                (
                    c
                    for c in created
                    if entity_domain(c["entity_id"])
                    == entity_domain(saved["entity_id"])
                ),
                None,
            )
            await self.adopt_entity(current, saved, label)
            if current is not None:
                created.remove(current)

    async def update_helper_options(
        self, helper: dict[str, Any], existing: dict[str, Any], label: str
    ) -> None:
        """Set the options of an existing helper back to the saved ones."""
        options = helper.get("options") or {}
        wanted = options.get("values")
        entry_id = existing.get("config_entry_id")
        unreadable = "error" in options or "menu" in options
        current = None
        if wanted is not None and entry_id:
            current = (await read_entry_options(self.client, entry_id)).get("values")
            unreadable = current is None
        if unreadable:
            self.report.todo(
                f"{label}: Optionen ließen sich nicht vergleichen, bitte selbst prüfen."
            )
        if current is None or not entry_id:
            return
        # The saved fields as a whole: what is not among them was empty then,
        # and Home Assistant clears an optional field that is left out.
        values = self.maps.rewrite(wanted)
        if values == current:
            return
        failures = len(self.report.errors), len(self.report.manual)
        await self.submit_options(
            entry_id, current, values, "Helfer aktualisiert", label
        )
        if (len(self.report.errors), len(self.report.manual)) == failures:
            self.report.actions |= used_actions(values)

    async def run_config_flow(
        self, helper: dict[str, Any], values: dict[str, Any], label: str
    ) -> str | None:
        """Walk a helper's config flow with the saved values."""
        status, result = await self.client.rest(
            "POST",
            "/api/config/config_entries/flow",
            {"handler": helper["domain"], "show_advanced_options": True},
        )
        if status != 200 or not isinstance(result, dict):
            self.report.error(f"{label}: Flow startet nicht (HTTP {status}: {result})")
            return None
        flow_id = result.get("flow_id")
        submitted_steps: set[str] = set()
        try:
            for _ in range(8):
                kind = result.get("type")
                if kind == "create_entry":
                    flow_id = None
                    return str(result["result"]["entry_id"])
                if kind == "abort":
                    flow_id = None
                    self.report.error(f"{label}: abgebrochen ({result.get('reason')})")
                    return None
                if kind == "menu":
                    options = result.get("menu_options") or []
                    choices = list(options)
                    if helper.get("helper_type") not in choices:
                        self.report.error(
                            f"{label}: Typ '{helper.get('helper_type')}' "
                            f"nicht im Menü {choices}"
                        )
                        return None
                    payload: dict[str, Any] = {"next_step_id": helper["helper_type"]}
                elif kind == "form":
                    step = str(result.get("step_id"))
                    if result.get("errors") and step in submitted_steps:
                        self.report.error(f"{label}: abgelehnt {result['errors']}")
                        return None
                    payload, missing = flow_payload(
                        result.get("data_schema") or [], values, helper["title"]
                    )
                    if missing:
                        self.report.error(f"{label}: Werte fehlen für {missing}")
                        return None
                    submitted_steps.add(step)
                else:
                    self.report.error(f"{label}: unerwartete Antwort {kind}")
                    return None
                status, result = await self.client.rest(
                    "POST", f"/api/config/config_entries/flow/{flow_id}", payload
                )
                if status != 200 or not isinstance(result, dict):
                    self.report.error(f"{label}: HTTP {status}: {result}")
                    return None
            self.report.error(f"{label}: Flow endet nicht")
            return None
        finally:
            if flow_id:
                await self.client.rest(
                    "DELETE", f"/api/config/config_entries/flow/{flow_id}"
                )

    # -- automations, scripts, scenes --------------------------------------

    async def restore_configs(self) -> None:
        """Create missing scripts, scenes and automations."""
        await self.restore_blueprints()
        self.report.step("Skripte, Szenen, Automationen")
        configs = sorted(
            self.backup.get("configs", []), key=lambda c: CONFIG_KINDS.index(c["kind"])
        )
        handled: set[tuple[str, str]] = set()
        for record in configs:
            kind, key = record["kind"], record["key"]
            config = record["config"]
            label = f"{kind} '{config.get('alias') or config.get('name') or key}'"
            saved = self.backup_entities.get(record["entity_id"])
            path = config_path(kind, key)
            status, current_cfg = await self.client.rest("GET", path)
            exists = status == 200
            new_cfg = self.maps.rewrite(record["config"])
            if exists and (not self.overwrite or current_cfg == new_cfg):
                current = self.snap.find_entity(CONFIG_KIND_PLATFORM[kind], key)
                await self.adopt_entity(current, saved, label)
                continue
            handled.add((kind, key))
            verb = "überschreiben" if exists else "anlegen"
            actions = used_actions(new_cfg)
            if kind == "scene":
                actions |= {
                    f"{entity_domain(entity)} (Szene)"
                    for entity in new_cfg.get("entities") or {}
                }
            self.report.action(
                "Automationen/Skripte/Szenen geschrieben", f"{label} {verb}"
            )
            if self.dry_run:
                self.planned.add(record["entity_id"])
                self.report.actions |= actions
                continue
            status, body = await self.client.rest("POST", path, new_cfg)
            if status != 200:
                self.report.undo("Automationen/Skripte/Szenen geschrieben")
                self.report.error(f"{label}: HTTP {status}: {body}")
                continue
            self.report.actions |= actions
            found = await self.wait_for_entity(
                CONFIG_KIND_PLATFORM[kind], unique_id=key
            )
            await self.adopt_entity(found[0] if found else None, saved, label)

        await self.repair_references(handled)
        await self.restore_dashboards()

    async def restore_dashboards(self) -> None:
        """Create missing dashboards and point existing ones to the new IDs."""
        saved = self.backup.get("dashboards", [])
        if not saved:
            return
        self.report.step("Dashboards")
        try:
            listed = await self.client.ws("lovelace/dashboards/list")
        except HAError as err:
            self.report.error(f"Dashboards nicht lesbar: {err}")
            return
        existing = {d["url_path"]: d for d in listed}
        for dash in saved:
            url = dash.get("url_path")
            title = dash.get("title") or url or DEFAULT_DASHBOARD_TITLE
            label = f"Dashboard '{title}'"
            if dash.get("mode") == "yaml":
                self.report.todo(f"{label} ist YAML, bitte von Hand übernehmen.")
                continue
            wanted = self.maps.rewrite(dash["config"])
            current: Any = None
            if url is not None and url not in existing:
                create: dict[str, Any] = {
                    "url_path": url,
                    "title": title,
                    "show_in_sidebar": dash.get("show_in_sidebar", True),
                    "require_admin": dash.get("require_admin", False),
                    "mode": "storage",
                }
                if dash.get("icon"):
                    create["icon"] = dash["icon"]
                result = await self.ws_change(
                    "Dashboards angelegt",
                    f"{label} anlegen",
                    "lovelace/dashboards/create",
                    **create,
                )
                if result is None and not self.dry_run:
                    continue
            else:
                try:
                    current = await self.client.ws("lovelace/config", url_path=url)
                except HAError as err:
                    if "config_not_found" not in str(err):
                        # Unreadable is not the same as empty: never write over it.
                        self.report.error(f"{label}: nicht lesbar ({err})")
                        continue
                    current = None
            if current == wanted:
                continue
            target = wanted
            verb = "schreiben"
            if current is not None and not self.overwrite:
                target = self.maps.rewrite(current)
                if target == current:
                    self.report.info(
                        f"{label} weicht von der Sicherung ab. Mit "
                        "'Überschreiben' wird die gesicherte Fassung eingespielt."
                    )
                    continue
                verb = "Verweise reparieren"
            elif current is not None:
                verb = "überschreiben"
            await self.ws_change(
                "Dashboards geschrieben",
                f"{label} {verb}",
                "lovelace/config/save",
                url_path=url,
                config=target,
            )

    async def repair_references(self, skip: set[tuple[str, str]]) -> None:
        """Point existing automations, scripts and scenes to the new IDs.

        After a gateway was added again its devices and entities get new
        registry IDs; device triggers, conditions and actions still hold the
        old ones. Only IDs from the backup are replaced, nothing else changes.
        """
        if not self.maps.hex_ids and not self.maps.entity_ids:
            return
        for kind in CONFIG_KINDS:
            platform = CONFIG_KIND_PLATFORM[kind]
            for reg in self.snap.entities:
                key = reg["unique_id"]
                if (
                    reg["platform"] != platform
                    or entity_domain(reg["entity_id"]) != kind
                    or (kind, key) in skip
                ):
                    continue
                path = config_path(kind, key)
                status, current = await self.client.rest("GET", path)
                if status != 200 or not isinstance(current, dict):
                    continue
                fixed = self.maps.rewrite(current)
                if fixed == current:
                    continue
                name = current.get("alias") or current.get("name") or key
                self.report.action(
                    "Verweise repariert",
                    f"{kind} '{name}': alte Geräte-/Entitäts-IDs ersetzen",
                )
                if self.dry_run:
                    continue
                status, body = await self.client.rest("POST", path, fixed)
                if status != 200:
                    self.report.undo("Verweise repariert")
                    self.report.error(f"{kind} '{name}': HTTP {status}: {body}")

    async def restore_blueprints(self) -> None:
        """Put back blueprints that are missing in the target."""
        saved = self.backup.get("blueprints", [])
        if not saved:
            return
        self.report.step("Blueprints")
        available: dict[str, dict[str, Any]] = {}
        for blueprint in saved:
            domain, path = blueprint["domain"], blueprint["path"]
            if domain not in available:
                try:
                    available[domain] = await self.client.ws(
                        "blueprint/list", domain=domain
                    )
                except HAError:
                    available[domain] = {}
            entry = available[domain].get(path)
            if entry and "error" not in entry:
                if self.overwrite:
                    await self.update_blueprint(blueprint)
                continue
            content = blueprint.get("content")
            label = f"Blueprint {domain}/{path}"
            if content is None and blueprint.get("source_url"):
                if self.dry_run:
                    self.report.actions.add(f"{label} (Inhalt noch nicht geprüft)")
                    self.report.action(
                        "Blueprints angelegt",
                        f"{label} von {blueprint['source_url']} importieren",
                    )
                    continue
                try:
                    imported = await self.client.ws(
                        "blueprint/import", url=blueprint["source_url"]
                    )
                    content = imported.get("raw_data")
                except HAError as err:
                    self.report.error(f"{label}: Import fehlgeschlagen ({err})")
                    continue
            if not content:
                self.report.todo(
                    f"{label} fehlt und der Inhalt ist nicht in der Sicherung. "
                    "Von Hand importieren, sonst bleiben Automationen damit leer."
                )
                continue
            payload: dict[str, Any] = {"domain": domain, "path": path, "yaml": content}
            if entry and self.overwrite:
                payload["allow_override"] = True
            if blueprint.get("source_url"):
                payload["source_url"] = blueprint["source_url"]
            await self.save_blueprint(
                "Blueprints angelegt", f"{label} anlegen", label, payload
            )

    def same_yaml(self, old: str, new: str) -> bool:
        """Home Assistant rewrites a saved blueprint: compare what it says."""
        load = getattr(self.args, "load_yaml", None)
        if load is not None:
            before, after = load(old), load(new)
            if before is not None and after is not None:
                return same_data(before, after)
        return old.strip() == new.strip()

    def blueprint_actions(self, text: str) -> set[str]:
        """Return what a blueprint runs, parsed where a YAML loader is at hand."""
        load = getattr(self.args, "load_yaml", None)
        if load is not None:
            parsed = load(text)
            if parsed is not None:
                return used_actions(parsed)
        return yaml_actions(text) | {"Blueprint nur grob durchsucht, bitte ansehen"}

    async def save_blueprint(
        self, kind: str, text: str, label: str, payload: dict[str, Any]
    ) -> None:
        """Write one blueprint and note what it will run."""
        failures = len(self.report.errors)
        await self.ws_change(kind, text, "blueprint/save", **payload)
        if len(self.report.errors) == failures:
            self.report.actions |= {label, *self.blueprint_actions(payload["yaml"])}

    async def update_blueprint(self, blueprint: dict[str, Any]) -> None:
        """Set an existing blueprint back to the saved content if it differs."""
        domain, path = blueprint["domain"], blueprint["path"]
        label = f"Blueprint {domain}/{path}"
        config_dir = getattr(self.args, "config_dir", None)
        current = read_blueprint(config_dir, domain, path) if config_dir else None
        content = blueprint.get("content")
        if current is not None and content and self.same_yaml(current, content):
            return
        # A copy from the source address is not what was in the folder.
        if current is None or not content or blueprint.get("origin") != "config_dir":
            self.report.todo(
                f"{label} ist vorhanden, ließ sich aber nicht mit der Sicherung "
                "vergleichen. Bitte selbst prüfen."
            )
            return
        payload: dict[str, Any] = {
            "domain": domain,
            "path": path,
            "yaml": content,
            "allow_override": True,
        }
        if blueprint.get("source_url"):
            payload["source_url"] = blueprint["source_url"]
        await self.save_blueprint(
            "Blueprints überschrieben",
            f"{label} überschreiben (Kommentare im YAML gehen verloren)",
            label,
            payload,
        )

    # -- run ---------------------------------------------------------------

    async def run(self) -> int:
        """Run all restore steps."""
        say(
            f"Sicherung vom {self.backup.get('created_at')} "
            f"(HA {self.backup.get('ha_version')}), "
            f"Ziel HA {self.client.ha_version}"
        )
        for line in self.backup.get("warnings", []):
            self.report.info(f"Hinweis aus der Sicherung: {line}")
        await self.refresh()
        sections = set(
            self.args.only or ["structure", "integration", "helpers", "configs"]
        )
        if "structure" in sections:
            await self.restore_structure()
        else:
            self.maps.areas = {a["area_id"]: a["area_id"] for a in self.backup["areas"]}
        if "integration" in sections:
            await self.restore_integration()
            await self.refresh()
        if "helpers" in sections:
            await self.restore_storage_helpers()
            await self.restore_entry_helpers()
            await self.refresh()
        if "configs" in sections:
            await self.restore_configs()
        self.report.summary()
        return 1 if self.report.errors else 0


def valid_storage_helper(record: dict[str, Any]) -> bool:
    """Whether a saved input_* or similar helper is one the backup writes.

    Domain and fields can come from a file and end up in a WebSocket message:
    the domain names the command, and "type", which no such helper has, would
    replace it.
    """
    return record["domain"] in STORAGE_HELPER_DOMAINS and "type" not in record["item"]


def load_backup(path: Path) -> dict[str, Any]:
    """Read and check a backup file."""
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    if data.get("format") != FORMAT_NAME:
        raise SystemExit(f"{path} ist keine Sicherung dieses Skripts.")
    if data.get("format_version", 0) > FORMAT_VERSION:
        raise SystemExit(
            "Die Sicherung ist neuer als dieses Skript. Skript aktualisieren."
        )
    if not all(map(valid_storage_helper, data.get("storage_helpers", []))):
        raise SystemExit(f"{path} ist beschädigt (storage_helpers).")
    return data


async def cmd_restore(client: HAClient, args: argparse.Namespace) -> int:
    """Restore a backup file."""
    backup = load_backup(Path(args.file))
    # The file names the integration whose entries and options get changed.
    if backup["integration"] != args.integration:
        raise SystemExit(
            f"Die Sicherung gehört zur Integration '{backup['integration']}'. "
            "Wenn das stimmt, mit --integration angeben."
        )
    return await Restorer(client, backup, args).run()


# --------------------------------------------------------------------------
# Compare
# --------------------------------------------------------------------------

ENTITY_COMPARE_FIELDS = (
    "entity_id",
    "name",
    "icon",
    "area",
    "labels",
    "aliases",
    "device_class",
    "hidden_by",
    "disabled_by",
    "options",
)
DEVICE_COMPARE_FIELDS = ("name_by_user", "area", "labels", "disabled_by")
GATEWAY_COMPARE_FIELDS = (
    "title",
    "host",
    "port",
    "options",
    "pref_disable_new_entities",
    "pref_disable_polling",
)
COMPARE_LIST_LIMIT = 40


class Comparison:
    """Differences between a backup and the current state, by section."""

    def __init__(self, old: dict[str, Any], new: dict[str, Any]) -> None:
        """Compare two backups; old is the file, new the live state."""
        self.old = old
        self.new = new
        self.sections: dict[str, list[str]] = {}
        self.maps = Maps()
        self._match = GatewayMatch(old, new.get("gateways", []))
        self._old_area = {a["area_id"]: a["name"] for a in old.get("areas", [])}
        self._new_area = {a["area_id"]: a["name"] for a in new.get("areas", [])}
        self._old_label = {lb["label_id"]: lb["name"] for lb in old.get("labels", [])}
        self._new_label = {lb["label_id"]: lb["name"] for lb in new.get("labels", [])}

    def add(self, section: str, line: str) -> None:
        """Record one difference."""
        self.sections.setdefault(section, []).append(line)

    @property
    def empty(self) -> bool:
        """Whether nothing differs."""
        return not self.sections

    def _view(
        self, record: dict[str, Any], fields: Iterable[str], *, old: bool
    ) -> dict[str, Any]:
        """Turn a record into comparable values (names instead of IDs)."""
        areas = self._old_area if old else self._new_area
        labels = self._old_label if old else self._new_label
        view: dict[str, Any] = {}
        for name in fields:
            if name == "area":
                view[name] = areas.get(record.get("area_id") or "", None)
            elif name == "labels":
                view[name] = sorted(
                    labels.get(x, x) for x in record.get("labels") or []
                )
            elif name == "aliases":
                view[name] = sorted(record.get("aliases") or [], key=str)
            elif name == "options":
                view[name] = {
                    key: value
                    for key, value in (record.get("options") or {}).items()
                    if key not in OWNED_OPTION_DOMAINS
                    and not key.endswith(OWNED_OPTION_SUFFIX)
                }
            else:
                view[name] = record.get(name)
        return view

    def _diff_records(
        self,
        section: str,
        label: str,
        old: dict[str, Any],
        new: dict[str, Any],
        fields: Iterable[str],
    ) -> None:
        """Record which fields of one item changed."""
        before = self._view(old, fields, old=True)
        after = self._view(new, fields, old=False)
        changed = [name for name in before if before[name] != after[name]]
        if not changed:
            return
        parts = []
        for name in changed:
            if name in ("options",):
                parts.append(name)
            else:
                parts.append(f"{name} {before[name]!r} -> {after[name]!r}")
        self.add(section, f"~ {label}: {'; '.join(parts)}")

    def _diff_named(self, section: str, key: str) -> None:
        """Compare floors, areas or labels by their names."""
        before = {item["name"] for item in self.old.get(key, [])}
        after = {item["name"] for item in self.new.get(key, [])}
        for name in sorted(after - before):
            self.add(section, f"+ {name}")
        for name in sorted(before - after):
            self.add(section, f"- {name}")

    def run(self) -> Comparison:
        """Compare all sections."""
        self._diff_named("Etagen", "floors")
        self._diff_named("Bereiche", "areas")
        self._diff_named("Labels", "labels")
        self._diff_gateways()
        self._diff_devices()
        self._diff_entities()
        self._diff_keyed(
            "Helfer",
            "entry_helpers",
            lambda h: f"{h['domain']}|{h['title']}",
            lambda h: h.get("options", {}).get("values"),
            lambda h: f"{h['title']} ({h['domain']})",
        )
        self._diff_keyed(
            "Helfer (input_*)",
            "storage_helpers",
            lambda h: h["entity_id"],
            lambda h: h["item"],
            lambda h: h["entity_id"],
        )
        self._diff_keyed(
            "Automationen, Skripte, Szenen",
            "configs",
            lambda c: f"{c['kind']}|{c['key']}",
            lambda c: c["config"],
            lambda c: c["entity_id"],
        )
        self._diff_keyed(
            "Blueprints",
            "blueprints",
            lambda b: f"{b['domain']}/{b['path']}",
            lambda b: b.get("content"),
            lambda b: f"{b['domain']}/{b['path']}",
            skip_unknown=True,
        )
        self._diff_keyed(
            "Dashboards",
            "dashboards",
            lambda d: d.get("url_path") or "",
            lambda d: d["config"],
            lambda d: d.get("title") or d.get("url_path") or DEFAULT_DASHBOARD_TITLE,
        )
        return self

    def _diff_gateways(self) -> None:
        new = {g.get("entry_id") or "": g for g in self.new.get("gateways", [])}
        for saved in self.old.get("gateways", []):
            match = new.get(self._match.pairs.get(saved.get("entry_id") or "", "-"))
            if match is not None and saved.get("prefix") != match.get("prefix"):
                self.add(
                    "Gateways",
                    f"~ Gateway getauscht: {saved.get('prefix')} -> "
                    f"{match.get('prefix')}",
                )
            if match is None:
                self.add("Gateways", f"- {saved['title']}")
                continue
            # Options come as the form values; compare only those. A title
            # made from the gateway ID only counts when the user chose one.
            before = {
                **saved,
                "title": custom_title(saved),
                "options": (saved.get("options") or {}).get("values"),
            }
            after = {
                **match,
                "title": custom_title(match),
                "options": (match.get("options") or {}).get("values"),
            }
            fields = [name for name in GATEWAY_COMPARE_FIELDS if name in saved]
            self._diff_records("Gateways", saved["title"], before, after, fields)

    def _diff_devices(self) -> None:
        owners = device_owners(self.new)
        entries = [g.get("entry_id") or "" for g in self.new.get("gateways", [])]
        new_by_key = {
            (entry_id, key): device
            for device in self.new.get("devices", [])
            for entry_id in (
                [owners[device["id"]]] if device["id"] in owners else entries
            )
            for key in device["keys"]
        }
        seen: set[str] = set()
        for saved in self.old.get("devices", []):
            label = saved.get("name_by_user") or saved.get("name") or saved["id"]
            owner = self._match.owners.get(saved["id"])
            match = next(
                (
                    new_by_key[entry_id, key]
                    for entry_id in self._match.candidates(owner, saved["keys"])
                    for key in saved["keys"]
                    if (entry_id, key) in new_by_key
                ),
                None,
            )
            if match is None:
                self.add("Geräte", f"- {label}")
                continue
            seen.add(match["id"])
            if match["id"] != saved["id"]:
                self.maps.hex_ids[saved["id"]] = match["id"]
            self._diff_records("Geräte", label, saved, match, DEVICE_COMPARE_FIELDS)
        for device in self.new.get("devices", []):
            if device["id"] not in seen:
                self.add(
                    "Geräte", f"+ {device.get('name_by_user') or device.get('name')}"
                )

    def _diff_entities(self) -> None:
        new: dict[tuple[str, str], dict[str, Any]] = {}
        for entity in self.new.get("entities", []):
            entry_id = entity.get("config_entry_id") if "key" in entity else None
            new[entity.get("key") or entity["entity_id"], entry_id or ""] = entity
        old: dict[tuple[str, str], dict[str, Any]] = {}
        for entity in self.old.get("entities", []):
            key = entity.get("key")
            if key is None:
                old[entity["entity_id"], ""] = entity
                continue
            owner = entity.get("config_entry_id")
            targets = self._match.candidates(owner, [key])
            found = next((e for e in targets if (key, e) in new), owner or "")
            old[key, found] = entity
        for name in sorted(old.keys() - new.keys()):
            self.add("Entitäten", f"- {old[name]['entity_id']}")
        for name in sorted(new.keys() - old.keys()):
            self.add("Entitäten", f"+ {new[name]['entity_id']}")
        for name in sorted(old.keys() & new.keys()):
            before, after = old[name], new[name]
            if before.get("id") and after.get("id") and before["id"] != after["id"]:
                self.maps.hex_ids[before["id"]] = after["id"]
            if before["entity_id"] != after["entity_id"]:
                self.maps.entity_ids[before["entity_id"]] = after["entity_id"]
            self._diff_records(
                "Entitäten", before["entity_id"], before, after, ENTITY_COMPARE_FIELDS
            )

    def _diff_keyed(
        self,
        section: str,
        list_key: str,
        key: Callable[[dict[str, Any]], str],
        value: Callable[[dict[str, Any]], Any],
        label: Callable[[dict[str, Any]], str],
        *,
        skip_unknown: bool = False,
    ) -> None:
        """Compare a list of items by key; old values see the new IDs."""
        if list_key not in self.old:
            # Older backups did not hold this section yet.
            return
        old = {key(item): item for item in self.old.get(list_key, [])}
        new = {key(item): item for item in self.new.get(list_key, [])}
        for name in sorted(old.keys() - new.keys()):
            self.add(section, f"- {label(old[name])}")
        for name in sorted(new.keys() - old.keys()):
            self.add(section, f"+ {label(new[name])}")
        for name in sorted(old.keys() & new.keys()):
            before = value(old[name])
            after = value(new[name])
            if skip_unknown and (
                before is None
                or after is None
                or old[name].get("origin") != new[name].get("origin")
            ):
                # Not comparable: a file copy against a download, or no content.
                continue
            if self.maps.rewrite(before) != after:
                self.add(section, f"~ {label(new[name])}")

    def print(self) -> None:
        """Print the differences in a readable form."""
        if self.empty:
            say("\nKeine Unterschiede: der aktuelle Stand entspricht der Sicherung.")
            return
        say("\nUnterschiede (+ neu seit der Sicherung, - fehlt jetzt, ~ geändert):")
        for section, lines in self.sections.items():
            say(f"\n== {section} ({len(lines)})")
            for line in lines[:COMPARE_LIST_LIMIT]:
                say(f"  {line}")
            if len(lines) > COMPARE_LIST_LIMIT:
                say(f"  ... und {len(lines) - COMPARE_LIST_LIMIT} weitere")
        total = sum(len(lines) for lines in self.sections.values())
        say(f"\nZusammen {total} Unterschied{'' if total == 1 else 'e'}.")


async def compare_backup(
    client: HAClient, saved: dict[str, Any], args: argparse.Namespace
) -> Comparison | None:
    """Compare a loaded backup with the current state of Home Assistant."""
    say(
        f"Sicherung vom {saved.get('created_at')} (HA {saved.get('ha_version')}) "
        f"gegen jetzt (HA {client.ha_version})"
    )
    args.integration = saved["integration"]
    args.everything = bool(saved.get("everything"))
    args.skip = saved.get("skipped") or []
    args.keep_dashboards = {d.get("url_path") for d in saved.get("dashboards", [])}
    if not args.gateway:
        args.match_prefixes = {
            g["prefix"] for g in saved.get("gateways", []) if g.get("prefix")
        }
    current = await build_backup(client, args, verbose=False)
    return None if current is None else Comparison(saved, current).run()


async def cmd_compare(client: HAClient, args: argparse.Namespace) -> int:
    """Compare a backup file with the current state of Home Assistant."""
    result = await compare_backup(client, load_backup(Path(args.file)), args)
    if result is None:
        return 1
    result.print()
    return 0


async def cmd_gateways(client: HAClient, args: argparse.Namespace) -> int:
    """List configured and discovered gateways with their addresses.

    Each gateway is also printed as one "@gateway {json}" line for the
    Windows program, which shows the address and offers to add a gateway.
    """
    entries = await client.ws("config_entries/get", domain=args.integration)
    for entry in entries:
        address = await read_gateway_address(
            client, args.integration, entry["entry_id"]
        )
        info = {
            "kind": "entry",
            "title": entry["title"],
            "state": entry["state"],
            "host": address.get("host"),
        }
        say(f"Eingerichtet: '{entry['title']}' unter {info['host'] or '?'}")
        say("@gateway " + json.dumps(info, ensure_ascii=False))
    for host in await discovered_gateways(client, args.integration):
        say(f"Gefunden, noch nicht eingerichtet: {host}")
        say("@gateway " + json.dumps({"kind": "discovered", "host": host}))
    if not entries:
        say(f"Kein Eintrag von {args.integration} eingerichtet.")
    return 0


# --------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------


def build_ssl_context(url: str, ca_file: str | None) -> ssl.SSLContext | None:
    """Return a verifying TLS context; a custom CA file is added on request."""
    if not url.startswith("https://"):
        return None
    context = ssl.create_default_context()
    if ca_file:
        context.load_verify_locations(cafile=ca_file)
    return context


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse the command line."""
    parser = argparse.ArgumentParser(
        description=(
            "Sichert Geräte, Entitäten, Bereiche, Helfer und Automationen einer "
            "Integration und spielt sie wieder ein."
        )
    )
    parser.add_argument(
        "--url",
        default=os.environ.get("HA_URL"),
        help="z. B. http://homeassistant.local:8123 (Standard: HA_URL)",
    )
    parser.add_argument(
        "--ca-file",
        default=os.environ.get("HA_CA_FILE"),
        help="eigene Root-CA (PEM) für https, Standard: HA_CA_FILE",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    backup = sub.add_parser("backup", help="Sicherung schreiben")
    backup.add_argument("-o", "--output", help="Zieldatei (Standard: mit Zeitstempel)")
    backup.add_argument("--integration", default=DEFAULT_INTEGRATION)
    backup.add_argument(
        "--gateway",
        action="append",
        default=[],
        help="nur dieses Gateway (Titel oder Eintrags-ID), mehrfach möglich",
    )
    backup.add_argument(
        "--config-dir",
        default=os.environ.get("HA_CONFIG_DIR"),
        help="HA-Konfigurationsordner, z. B. \\\\homeassistant\\config (Samba); "
        "daraus werden Blueprints exakt gesichert. Standard: HA_CONFIG_DIR",
    )
    backup.add_argument(
        "--everything",
        action="store_true",
        help="alle UI-Automationen, Skripte, Szenen und Helfer sichern, "
        "nicht nur die mit Bezug zur Integration",
    )
    backup.add_argument(
        "--skip",
        action="append",
        default=[],
        choices=OPTIONAL_PARTS,
        help="diesen Teil weglassen (Helfer; Automationen, Skripte, Szenen und "
        "Blueprints; Dashboards), mehrfach möglich",
    )

    restore = sub.add_parser(
        "restore", help="Sicherung einspielen (Standard: Trockenlauf)"
    )
    restore.add_argument("file", help="Sicherungsdatei")
    restore.add_argument("--integration", default=DEFAULT_INTEGRATION)
    restore.add_argument(
        "--config-dir",
        default=os.environ.get("HA_CONFIG_DIR"),
        help="HA-Konfigurationsordner, damit --overwrite auch Blueprints vergleicht",
    )
    restore.add_argument(
        "--apply", action="store_true", help="Änderungen wirklich ausführen"
    )
    restore.add_argument(
        "--overwrite",
        action="store_true",
        help="vorhandene Automationen, Skripte, Szenen, Blueprints und Helfer "
        "mit der Sicherung überschreiben",
    )
    restore.add_argument(
        "--gateway",
        action="append",
        default=[],
        help="nur auf dieses Gateway zuordnen (Titel oder Eintrags-ID)",
    )
    restore.add_argument(
        "--only",
        action="append",
        choices=["structure", "integration", "helpers", "configs"],
        help="nur diese Teile einspielen, mehrfach möglich",
    )

    compare = sub.add_parser(
        "compare", help="Sicherung mit dem aktuellen Stand vergleichen (ändert nichts)"
    )
    compare.add_argument("file", help="Sicherungsdatei")
    compare.add_argument(
        "--gateway",
        action="append",
        default=[],
        help="nur dieses Gateway (Titel oder Eintrags-ID)",
    )
    compare.add_argument(
        "--config-dir",
        default=os.environ.get("HA_CONFIG_DIR"),
        help="HA-Konfigurationsordner, damit auch Blueprints verglichen werden",
    )

    gateways = sub.add_parser(
        "gateways", help="eingerichtete und gefundene Gateways mit Adresse zeigen"
    )
    gateways.add_argument("--integration", default=DEFAULT_INTEGRATION)
    return parser.parse_args(argv)


def read_token() -> str:
    """Take the token from HA_TOKEN or ask for it without echo."""
    token = os.environ.get("HA_TOKEN", "").strip()
    if token:
        return token
    if not sys.stdin.isatty():
        raise SystemExit("HA_TOKEN ist nicht gesetzt.")
    return getpass.getpass("Langlebiges Zugriffstoken (Eingabe unsichtbar): ").strip()


async def main_async(args: argparse.Namespace) -> int:
    """Connect and run the chosen command."""
    if not args.url:
        raise SystemExit("HA-Adresse fehlt: HA_URL setzen oder --url angeben.")
    token = read_token()
    context = build_ssl_context(args.url, args.ca_file)
    try:
        async with HAClient(args.url, token, context) as client:
            if args.command == "backup":
                return await cmd_backup(client, args)
            if args.command == "compare":
                return await cmd_compare(client, args)
            if args.command == "gateways":
                return await cmd_gateways(client, args)
            return await cmd_restore(client, args)
    except HAError as err:
        print(f"Abbruch: {err}", file=sys.stderr)
        return 1


def main() -> None:
    """Command line entry point."""
    if len(sys.argv) > 1 and sys.argv[1] == "gateway":
        # Read-only backup of the gateway itself (no Home Assistant involved).
        raise SystemExit(import_module("gateway_backup").main(sys.argv[2:]))
    args = parse_args()
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    raise SystemExit(asyncio.run(main_async(args)))


if __name__ == "__main__":
    main()
