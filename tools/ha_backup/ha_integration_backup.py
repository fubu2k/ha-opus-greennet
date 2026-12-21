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
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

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
# Entity option domains that an integration owns; they are rebuilt, not copied.
OWNED_OPTION_DOMAINS = frozenset({"switch_as_x"})
OWNED_OPTION_SUFFIX = ".private"

ENTITY_ID_RE = re.compile(r"(?<![\w.])([a-z_][a-z0-9_]*\.[a-z0-9_]+)(?![\w.])")
HEX_ID_RE = re.compile(r"(?<![0-9A-Za-z])([0-9a-f]{32})(?![0-9A-Za-z])")
WS_MAX_MSG = 256 * 1024 * 1024
REGISTRY_WAIT_SECONDS = 15.0


class HAError(Exception):
    """Raised when Home Assistant answers with an error."""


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
            await self._ws.send_json({"id": msg_id, "type": msg_type, **payload})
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

    def __init__(self, dry_run: bool) -> None:
        """Start an empty report."""
        self.dry_run = dry_run
        self.counts: dict[str, int] = {}
        self.manual: list[str] = []
        self.errors: list[str] = []

    def step(self, title: str) -> None:
        """Print a section header."""
        print(f"\n== {title}")

    def action(self, kind: str, text: str) -> None:
        """Record a change."""
        prefix = "[Trockenlauf] würde" if self.dry_run else "  ->"
        print(f"{prefix} {text}")
        self.counts[kind] = self.counts.get(kind, 0) + 1

    def info(self, text: str) -> None:
        """Print a note."""
        print(f"   {text}")

    def todo(self, text: str) -> None:
        """Record something the user has to do by hand."""
        print(f"   !! {text}")
        self.manual.append(text)

    def error(self, text: str) -> None:
        """Record a failure."""
        print(f"   FEHLER: {text}")
        self.errors.append(text)

    def summary(self) -> None:
        """Print the final summary."""
        print("\n== Zusammenfassung")
        if not self.counts:
            print("   Nichts zu tun, alles ist schon so wie in der Sicherung.")
        for kind, count in sorted(self.counts.items()):
            print(f"   {kind}: {count}")
        if self.manual:
            print(f"\n   Von Hand zu erledigen ({len(self.manual)}):")
            for line in self.manual:
                print(f"   - {line}")
        if self.errors:
            print(f"\n   Fehler ({len(self.errors)}):")
            for line in self.errors:
                print(f"   - {line}")
        if self.dry_run:
            print("\n   Das war ein Trockenlauf. Mit --apply wird es ausgeführt.")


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


async def cmd_backup(client: HAClient, args: argparse.Namespace) -> int:
    """Write a backup file."""
    integration: str = args.integration
    snap = await read_snapshot(client)
    gateways = select_gateways(snap.entries, integration, args.gateway)
    if not gateways:
        print(f"Keine Einträge der Integration '{integration}' gefunden.")
        return 1
    entry_ids = {g["entry_id"] for g in gateways}
    prefixes = gateway_prefixes(snap, integration, entry_ids)
    prefix_list = [p for p in prefixes.values() if p]
    warnings: list[str] = []
    print(f"Home Assistant {client.ha_version}, Integration {integration}")
    for gw in gateways:
        print(f"  Eintrag '{gw['title']}' ({gw['state']})")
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
            status, body = await client.rest(
                "GET", f"/api/config/{kind}/config/{reg['unique_id']}"
            )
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

    # Blueprints used by included automations and scripts.
    blueprints: list[dict[str, Any]] = []
    for kind in ("automation", "script"):
        used = {
            cfg["config"]["use_blueprint"]["path"]
            for cfg in included_configs.values()
            if cfg["kind"] == kind
            and isinstance(cfg["config"].get("use_blueprint"), dict)
        }
        if not used:
            continue
        try:
            available = await client.ws("blueprint/list", domain=kind)
        except HAError:
            available = {}
        for path in sorted(used):
            meta = (available.get(path) or {}).get("metadata") or {}
            blueprints.append(
                {"domain": kind, "path": path, "source_url": meta.get("source_url")}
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
        "gateways": [
            {
                "entry_id": g["entry_id"],
                "title": g["title"],
                "prefix": prefixes[g["entry_id"]],
            }
            for g in gateways
        ],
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
        "warnings": sorted(set(warnings)),
    }

    out = Path(args.output or default_backup_name(integration))
    write_private(out, json.dumps(backup, ensure_ascii=False, indent=1))
    print(f"\nGesichert nach {out}")
    print(f"  Geräte:          {len(backup['devices'])}")
    print(f"  Entitäten:       {len(entity_records)}")
    print(f"  Helfer (Eintrag):{len(included_helpers):>4}")
    print(f"  Helfer (input_*):{len(included_storage):>4}")
    for kind in CONFIG_KINDS:
        count = sum(1 for c in included_configs.values() if c["kind"] == kind)
        print(f"  {kind:<16} {count}")
    print(f"  Bereiche:        {len(snap.areas)}")
    for helper in included_helpers.values():
        if "error" in helper["options"] or "menu" in helper["options"]:
            warnings.append(
                f"Optionen von Helfer '{helper['title']}' ({helper['domain']}) "
                "konnten nicht gelesen werden."
            )
    for line in sorted(set(warnings)):
        print(f"  Hinweis: {line}")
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
        self.report = Report(self.dry_run)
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
            old, new = saved.get(flag), full.get(flag)
            if old == "user" and new is None:
                changes[flag] = "user"
            elif old is None and new == "user":
                changes[flag] = None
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
                build=lambda c, scope=scope: {
                    "scope": scope,
                    "name": c["name"],
                    **({"icon": c["icon"]} if c.get("icon") else {}),
                },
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
                "floor_id": self.maps.floors.get(a.get("floor_id"), a.get("floor_id")),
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
            self.report.todo(
                f"Kein Eintrag von {self.integration} vorhanden. Erst das Gateway "
                "hinzufügen, dann den Restore wiederholen."
            )
            return
        entry_ids = {g["entry_id"] for g in gateways}
        prefixes = [
            p
            for p in gateway_prefixes(self.snap, self.integration, entry_ids).values()
            if p
        ]
        for gw in gateways:
            self.report.info(f"Ziel: '{gw['title']}' ({gw['state']})")

        devices_by_key: dict[str, dict[str, Any]] = {}
        for device in self.snap.devices:
            if entry_ids.intersection(device.get("config_entries", [])):
                for key in device_keys(device, self.integration, prefixes):
                    devices_by_key.setdefault(key, device)
        missing_devices = 0
        for saved in self.backup["devices"]:
            target = next(
                (devices_by_key[k] for k in saved["keys"] if k in devices_by_key), None
            )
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
            old_dis, new_dis = saved.get("disabled_by"), target.get("disabled_by")
            if old_dis == "user" and new_dis is None:
                changes["disabled_by"] = "user"
            elif old_dis is None and new_dis == "user":
                changes["disabled_by"] = None
            if changes:
                await self.ws_change(
                    "Geräte angepasst",
                    f"Gerät '{saved.get('name_by_user') or saved.get('name')}' "
                    f"anpassen: {', '.join(sorted(changes))}",
                    "config/device_registry/update",
                    device_id=target["id"],
                    **changes,
                )

        entities_by_key: dict[str, dict[str, Any]] = {}
        for entity in self.snap.entities:
            if entity.get("config_entry_id") in entry_ids:
                entities_by_key.setdefault(entity_key(entity, prefixes), entity)
        saved_entities = [e for e in self.backup["entities"] if "key" in e]
        matched: list[tuple[dict[str, Any], dict[str, Any]]] = []
        missing_entities = 0
        for saved in saved_entities:
            target = entities_by_key.get(saved["key"])
            if target is None:
                missing_entities += 1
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

    def helper_exists(self, helper: dict[str, Any]) -> dict[str, Any] | None:
        """Find an existing helper entity of the same kind."""
        for saved_id in helper["entity_ids"]:
            current = self.snap.by_entity_id.get(self.maps.entity(saved_id))
            if current and current["platform"] == helper["domain"]:
                return current
        if helper["domain"] == "switch_as_x" and helper.get("source_entity_id"):
            source = self.maps.entity(helper["source_entity_id"])
            for entity in self.snap.entities:
                wrapped = (entity.get("options") or {}).get("switch_as_x") or {}
                if (
                    entity["platform"] == "switch_as_x"
                    and wrapped.get("entity_id") == source
                    and entity_domain(entity["entity_id"]) == helper["helper_type"]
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
        return self.maps.rewrite(values)

    def helper_ready(self, helper: dict[str, Any]) -> bool:
        """Whether every entity a helper refers to exists (or will)."""
        refs, _ = referenced_tokens(self.helper_values(helper))
        known = set(self.backup_entities) | set(self.snap.by_entity_id)
        needed = {ref for ref in refs if ref in known}
        return all(self.taken(ref) or ref in self.planned for ref in needed)

    async def restore_entry_helpers(self) -> None:
        """Create Switch as X, group, template and other helpers."""
        self.report.step("Helfer (Schalter als X, Gruppen, Templates, ...)")
        pending = list(self.backup.get("entry_helpers", []))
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
            return
        values = self.helper_values(helper)
        if helper["domain"] != "switch_as_x" and (
            "error" in helper["options"] or "menu" in helper["options"]
        ):
            self.report.todo(
                f"{label}: Optionen fehlen in der Sicherung, von Hand anlegen."
            )
            return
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
            return
        entry_id = await self.run_config_flow(helper, values, label)
        if entry_id is None:
            return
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
        self.report.step("Skripte, Szenen, Automationen")
        await self.check_blueprints()
        configs = sorted(
            self.backup.get("configs", []), key=lambda c: CONFIG_KINDS.index(c["kind"])
        )
        handled: set[tuple[str, str]] = set()
        for record in configs:
            kind, key = record["kind"], record["key"]
            config = record["config"]
            label = f"{kind} '{config.get('alias') or config.get('name') or key}'"
            saved = self.backup_entities.get(record["entity_id"])
            path = f"/api/config/{kind}/config/{key}"
            status, current_cfg = await self.client.rest("GET", path)
            exists = status == 200
            new_cfg = self.maps.rewrite(record["config"])
            if exists and (not self.overwrite or current_cfg == new_cfg):
                current = self.snap.find_entity(CONFIG_KIND_PLATFORM[kind], key)
                await self.adopt_entity(current, saved, label)
                continue
            handled.add((kind, key))
            verb = "überschreiben" if exists else "anlegen"
            self.report.action(
                "Automationen/Skripte/Szenen geschrieben", f"{label} {verb}"
            )
            if self.dry_run:
                self.planned.add(record["entity_id"])
                continue
            status, body = await self.client.rest("POST", path, new_cfg)
            if status != 200:
                self.report.error(f"{label}: HTTP {status}: {body}")
                continue
            found = await self.wait_for_entity(
                CONFIG_KIND_PLATFORM[kind], unique_id=key
            )
            await self.adopt_entity(found[0] if found else None, saved, label)

        await self.repair_references(handled)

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
                path = f"/api/config/{kind}/config/{key}"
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
                    self.report.error(f"{kind} '{name}': HTTP {status}: {body}")

    async def check_blueprints(self) -> None:
        """Warn about blueprints that are missing in the target."""
        for blueprint in self.backup.get("blueprints", []):
            try:
                available = await self.client.ws(
                    "blueprint/list", domain=blueprint["domain"]
                )
            except HAError:
                available = {}
            entry = available.get(blueprint["path"])
            if entry and "error" not in entry:
                continue
            source = blueprint.get("source_url") or "Quelle unbekannt"
            self.report.todo(
                f"Blueprint {blueprint['domain']}/{blueprint['path']} fehlt. Erst "
                f"importieren ({source}), sonst bleiben Automationen damit leer."
            )

    # -- run ---------------------------------------------------------------

    async def run(self) -> int:
        """Run all restore steps."""
        print(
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


def load_backup(path: Path) -> dict[str, Any]:
    """Read and check a backup file."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("format") != FORMAT_NAME:
        raise SystemExit(f"{path} ist keine Sicherung dieses Skripts.")
    if data.get("format_version", 0) > FORMAT_VERSION:
        raise SystemExit(
            "Die Sicherung ist neuer als dieses Skript. Skript aktualisieren."
        )
    return data


async def cmd_restore(client: HAClient, args: argparse.Namespace) -> int:
    """Restore a backup file."""
    backup = load_backup(Path(args.file))
    return await Restorer(client, backup, args).run()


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
        "--everything",
        action="store_true",
        help="alle UI-Automationen, Skripte, Szenen und Helfer sichern, "
        "nicht nur die mit Bezug zur Integration",
    )

    restore = sub.add_parser(
        "restore", help="Sicherung einspielen (Standard: Trockenlauf)"
    )
    restore.add_argument("file", help="Sicherungsdatei")
    restore.add_argument(
        "--apply", action="store_true", help="Änderungen wirklich ausführen"
    )
    restore.add_argument(
        "--overwrite",
        action="store_true",
        help="vorhandene Automationen, Skripte, Szenen und input_* mit der "
        "Sicherung überschreiben",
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
            return await cmd_restore(client, args)
    except HAError as err:
        print(f"Abbruch: {err}", file=sys.stderr)
        return 1


def main() -> None:
    """Command line entry point."""
    args = parse_args()
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    raise SystemExit(asyncio.run(main_async(args)))


if __name__ == "__main__":
    main()
