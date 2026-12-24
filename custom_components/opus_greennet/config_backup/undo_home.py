"""Save Home Assistant before a restore changes it, to take that back.

The state before is a normal backup of everything, because a restore also repairs
automations that do not belong to the integration yet. Afterwards only what the
restore has changed is kept of it, so that an undo leaves alone what the user
edits later. If the restore stops halfway, the whole backup stays.

An undo never deletes: what the restore has created is named instead.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from typing import Any

from .gateway_engine import as_object
from .ha_engine import OVERVIEW, blueprint_name

KEY = "safety"

type Item = dict[str, Any]

# How to tell the items of each list apart, and what to call them.
ITEMS: dict[str, tuple[Callable[[Item], Any], Callable[[Item], Any]]] = {
    "floors": (lambda i: i["floor_id"], lambda i: i["name"]),
    "areas": (lambda i: i["area_id"], lambda i: i["name"]),
    "labels": (lambda i: i["label_id"], lambda i: i["name"]),
    "entry_helpers": (lambda i: i["entry_id"], lambda i: i["title"]),
    "storage_helpers": (
        lambda i: f"{i['domain']}|{i['item']['id']}",
        lambda i: i["item"].get("name") or i["entity_id"],
    ),
    "configs": (
        lambda i: f"{i['kind']}|{i['key']}",
        lambda i: i["config"].get("alias") or i["config"].get("name") or i["entity_id"],
    ),
    "blueprints": (blueprint_name, lambda i: f"Blueprint {blueprint_name(i)}"),
    "dashboards": (
        lambda i: i.get("url_path") or OVERVIEW,
        lambda i: i.get("title") or i.get("url_path") or OVERVIEW,
    ),
}
# Lists that an undo goes through on its own. The others also serve to find out
# which device or area is meant, so they stay complete.
NARROWED = (
    "entry_helpers",
    "storage_helpers",
    "configs",
    "blueprints",
    "dashboards",
)


def _by_key(backup: Mapping[str, Any], name: str) -> dict[str, Item]:
    key_of = ITEMS[name][0]
    return {f"{name} {key_of(item)}": item for item in backup.get(name) or []}


def _names(backup: Mapping[str, Any]) -> Iterator[tuple[str, str]]:
    """Yield key and name of everything that a restore can create."""
    for name, (_, label_of) in ITEMS.items():
        for key, item in _by_key(backup, name).items():
            yield key, str(label_of(item))
    for scope, items in as_object(backup.get("categories")).items():
        for item in items:
            yield f"categories {scope}|{item['category_id']}", str(item["name"])


def mark(before: dict[str, Any], source: str) -> dict[str, Any]:
    """Return a fresh backup as the state before restoring ``source``."""
    present = sorted(key for key, _ in _names(before))
    return {**before, KEY: {"source": source, "present": present}}


def narrow(before: dict[str, Any], after: Mapping[str, Any]) -> dict[str, Any]:
    """Keep only what the restore has changed, and note what it has created."""
    kept = {**before, "everything": False}
    for name in NARROWED:
        now = _by_key(after, name)
        kept[name] = [
            item for key, item in _by_key(before, name).items() if now.get(key) != item
        ]
    needed = {item["entity_id"] for item in kept["configs"] + kept["storage_helpers"]}
    needed.update(e for item in kept["entry_helpers"] for e in item["entity_ids"])
    entities = after.get("entities") or []
    kept["entities"] = [
        entity
        for entity in before["entities"]
        if entity["entity_id"] in needed or entity not in entities
    ]
    safety = before[KEY]
    created = {key for key, _ in _names(after)} - set(safety["present"])
    kept[KEY] = {**safety, "created": sorted(created)}
    return kept


def is_whole(backup: Mapping[str, Any]) -> bool:
    """Tell whether the restore stopped before it was known what it changed."""
    return not isinstance(as_object(backup.get(KEY)).get("created"), list)


def stays(backup: Mapping[str, Any], now: Mapping[str, Any]) -> list[str]:
    """Name what was created since and is still there: an undo does not delete it."""
    safety = as_object(backup.get(KEY))
    if is_whole(backup):
        present = safety.get("present")
        known = present if isinstance(present, list) else []
        names = [name for key, name in _names(now) if key not in known]
    else:
        names = [name for key, name in _names(now) if key in safety["created"]]
    return sorted(names, key=str.casefold)
