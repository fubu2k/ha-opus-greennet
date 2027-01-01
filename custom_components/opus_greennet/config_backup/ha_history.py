"""Compare two Home Assistant backups in plain words.

``ha_engine.Comparison`` finds the differences. Here they get a name, an old and a
new value, and what only one of the two backups was meant to hold is left out: that
is a choice made for the backup, not a change.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable, Iterable
from typing import Any

from .ha_engine import (
    CONFIG_KIND_PLATFORM,
    OPTIONAL_PARTS,
    OVERVIEW,
    Comparison,
    entity_domain,
    referenced_tokens,
)
from .saved_device import parameter_name, setting_text
from .texts import tr

type Item = dict[str, Any]
type Node = tuple[str, int]

# The lists of a backup that belong to a part that can be left out.
PART_LISTS = {
    "helpers": ("entry_helpers", "storage_helpers"),
    "configs": ("configs", "blueprints"),
    "dashboards": ("dashboards",),
}
STATUS = {"+": "new", "-": "removed", "~": "changed"}
MAX_TEXT = 120
# So much of what is the same stays in front of a difference far back in a text.
CONTEXT = 40
# An automation or a helper can hold one; that it changed is enough to know.
SECRET_RE = re.compile(
    r"passw|passcode|pwd|psw|secret|token|credential|key|code|pin$", re.I
)
# An address with a login or a token in it, in whatever field it is. Each place of a
# text is only looked at once: a file can hold one of any length.
LOGIN_RE = re.compile(r"://[^/\s@]++@")
VALUE_NAME_RE = re.compile(r"(?<![^=&\s])([^=&\s]++)=")
SECRET_NAME_RE = re.compile(
    r"pas|pw|psw|psk|pin|code|secret|token|credential|key|auth|sig", re.I
)


def _has_secret(text: str) -> bool:
    """Tell an address with a login, or with a value whose name stands for a secret."""
    if LOGIN_RE.search(text):
        return True
    for found in VALUE_NAME_RE.finditer(text):
        name, start = found[1], found.start()
        if start == 0 or text[start - 1] != "&":
            # The values of an address begin behind one of these.
            name = "".join(re.split("[?#]", name, maxsplit=1)[1:])
        if SECRET_NAME_RE.search(name):
            return True
    return False


def _field_name(name: str) -> str:
    names = {
        "action": tr("Actions"),
        "actions": tr("Actions"),
        "alias": "Name",
        "aliases": tr("Other names"),
        "area": tr("Area"),
        "categories": tr("Categories"),
        "color": tr("Colour"),
        "condition": tr("Conditions"),
        "conditions": tr("Conditions"),
        "description": tr("Description"),
        "device_notes": tr("Notes about devices"),
        "device_class": tr("Shown as"),
        "disabled_by": tr("Disabled"),
        "entities": tr("Entities"),
        "entity_id": tr("Entity ID"),
        "floor_id": tr("Floor"),
        "floor_plans": tr("Floor plans"),
        "other_brands": tr("Devices of other brands"),
        "hidden_by": tr("Hidden"),
        "host": tr("Address"),
        "icon": tr("Icon"),
        "labels": "Labels",
        "level": tr("Level"),
        "mode": tr("Mode"),
        "name": "Name",
        "name_by_user": "Name",
        "options": tr("Options"),
        "picture": tr("Picture"),
        "port": "Port",
        "pref_disable_new_entities": tr("New entities disabled"),
        "pref_disable_polling": tr("Polling disabled"),
        "find_excluded": tr("Kept out of 'Find an actuator'"),
        "alarm_outputs": tr("Alarm systems"),
        "sequence": tr("Actions"),
        "title": "Name",
        "travel_times": tr("Travel times of blinds"),
        "trigger": tr("Triggers"),
        "triggers": tr("Triggers"),
        "use_blueprint": "Blueprint",
        "views": tr("Content"),
    }
    return names.get(name, name)


def _text(name: str, value: Any) -> str | None:
    """Return a value in plain words, None for none or one that is not shown."""
    if name in ("disabled_by", "hidden_by"):
        value = value is not None
    if isinstance(value, bool):
        return tr("yes") if value else tr("no")
    if isinstance(value, list) and all(isinstance(v, (str, int)) for v in value):
        value = ", ".join(map(str, value))
    if not isinstance(value, (str, int, float)) or value == "":
        return None
    return str(value)


def _cut(texts: list[str | None]) -> list[str | None]:
    """Shorten both texts so that the place where they differ stays visible."""
    known = [text for text in texts if text is not None]
    same = len(os.path.commonprefix(known)) if len(known) > 1 else 0
    start = same - CONTEXT if same > MAX_TEXT - CONTEXT else 0

    def cut(text: str) -> str:
        end = start + MAX_TEXT
        return f"{'…' * (start > 0)}{text[start:end]}{'…' * (len(text) > end)}"

    return [None if text is None else cut(text) for text in texts]


class PlainComparison(Comparison):
    """The same differences as a list of items with old and new values."""

    def __init__(
        self,
        old: dict[str, Any],
        new: dict[str, Any],
        load_blueprint: Callable[[str], Any] | None = None,
        mask: Callable[[str], str] = str,
    ) -> None:
        """Compare two backups, the older one first."""
        super().__init__(old, new, load_blueprint)
        self._mask = mask
        # What to know about the differences.
        self.notes: list[str] = []
        self.items: dict[str, list[Item]] = {}
        # What the comparison of the present item has found.
        self._found: list[Item] = []

    def add(self, section: str, line: str) -> None:
        """Record one difference as an item instead of a line."""
        found, self._found = self._found, []
        self.items.setdefault(section, []).append(
            {
                "status": (status := STATUS.get(line[:1], "changed")),
                "name": line[1:].strip() if line[:1] in STATUS else line,
                "changes": found if status == "changed" else [],
            }
        )

    def _change(self, name: str, old: Any, new: Any, *, hidden: bool = False) -> Item:
        texts = [_text(name, value) for value in (old, new)]
        hidden = (
            hidden
            or SECRET_RE.search(name) is not None
            # Before they are cut: the end of an address may be the secret one.
            or any(_has_secret(str(value)) for value in (old, new))
            # Too much for a line. Beside a text it would look as if it were empty.
            or any(
                text is None and value not in (None, "", [], {})
                for text, value in zip(texts, (old, new), strict=True)
            )
        )
        # Masked first, as a part of an ID would not be recognised any more.
        old_text, new_text = _cut([text and self._mask(text) for text in texts])
        return {
            "name": _field_name(name),
            "status": "changed",
            "old": None if hidden else old_text,
            "new": None if hidden else new_text,
        }

    def _diff_records(
        self,
        section: str,
        label: str,
        old: dict[str, Any],
        new: dict[str, Any],
        fields: Iterable[str],
    ) -> None:
        before = self._view(old, fields, old=True)
        after = self._view(new, fields, old=False)
        self._found = [
            self._change(name, before[name], after[name])
            for name in before
            if before[name] != after[name]
        ]
        if self._found:
            self.add(section, f"~ {label}")

    def _values(self, old: Any, new: Any) -> list[Item]:
        """Name the entries that differ, with the IDs that others have now."""
        if not isinstance(old, dict) or not isinstance(new, dict):
            return []
        before = self.maps.rewrite(old)
        # A text helper that hides what is typed also starts with a hidden text.
        hidden = "password" in (before.get("mode"), new.get("mode"))
        return [
            self._change(name, before.get(name), new.get(name), hidden=hidden)
            for name in dict.fromkeys((*before, *new))
            if before.get(name) != new.get(name)
        ]

    def _same_value(self, old: Any, new: Any, *, dashboard: bool = False) -> bool:
        same = super()._same_value(old, new, dashboard=dashboard)
        self._found = [] if same or dashboard else self._values(old, new)
        return same

    def _diff_gateways(self) -> None:
        """Also name a gateway that was added; a restore leaves it alone.

        What only one backup could read of a gateway is no change.
        """
        present = {g.get("entry_id") or "": g for g in self.new.get("gateways", [])}
        pairs = self._match.pairs
        saved = [dict(gateway) for gateway in self.old.get("gateways", [])]
        for gateway in saved:
            match = present.get(pairs.get(gateway.get("entry_id") or "", "-"))
            if match is None:
                continue
            known = [
                {
                    "host": side.get("host"),
                    "port": side.get("port"),
                    "options": (side.get("options") or {}).get("values"),
                }
                for side in (gateway, match)
            ]
            for name in (
                "travel_times",
                "device_notes",
                "floor_plans",
                "other_brands",
            ):
                if name not in gateway or name not in match:
                    # A backup from before they were saved knows nothing about them.
                    gateway.pop(name, None)
            missing = {n for n in known[0] if None in (known[0][n], known[1][n])}
            for name in missing:
                gateway.pop(name, None)
            if any(known[0][name] != known[1][name] for name in missing):
                self.notes.append(
                    tr(
                        "Address or options of {title} are only known to one of the "
                        "backups.",
                        title=match["title"],
                    )
                )
        self.old = {**self.old, "gateways": saved}
        super()._diff_gateways()
        for entry_id, gateway in present.items():
            if entry_id not in pairs.values():
                self.add("Gateways", f"+ {gateway['title']}")

    def _same_helper(self, old: dict[str, Any], new: dict[str, Any]) -> bool:
        options = [dict(side.get("options") or {}) for side in (old, new)]
        # What only one backup could read is no change.
        for key in ("values", "stored"):
            if any(not side.get(key) for side in options):
                for side in options:
                    side.pop(key, None)
        for side in options:
            if "stored" in side:
                # The title once more, as it was when the helper was made.
                side["stored"] = {
                    k: v for k, v in side["stored"].items() if k != "name"
                }
        old, new = (
            {**side, "options": read}
            for side, read in zip((old, new), options, strict=True)
        )
        same = super()._same_helper(old, new)
        found = (
            []
            if same
            else self._values(
                *(
                    {
                        "title": side["title"],
                        **(side.get("options", {}).get("stored") or {}),
                        **(side.get("options", {}).get("values") or {}),
                    }
                    for side in (old, new)
                )
            )
        )
        self._found = found
        return same

    def _template_values(self, template: dict[str, Any]) -> dict[str, Any]:
        """Name each setting, with its value in words."""
        units = template.get("units")
        return {
            "Name": template["name"],
            tr("Type"): template["type"],
            **{
                parameter_name(key): setting_text(key, value, units)
                for key, value in template["parameters"].items()
            },
        }

    def _same_config(self, old: dict[str, Any], new: dict[str, Any]) -> bool:
        same = super()._same_config(old, new)
        found = [] if same else self._values(old["config"], new["config"])
        states = old.get("enabled"), new.get("enabled")
        if None not in states and states[0] != states[1]:
            texts = [tr("on") if state else tr("off") for state in states]
            found.append(
                {
                    "name": tr("Automation"),
                    "status": "changed",
                    "old": texts[0],
                    "new": texts[1],
                }
            )
        self._found = found
        return same


def _without_parts(backup: dict[str, Any], parts: set[str]) -> dict[str, Any]:
    """Leave out these parts, with the entities that are there because of them."""
    left_out = {key for part in parts for key in PART_LISTS[part]}

    def stays(entity: dict[str, Any]) -> bool:
        domain = entity_domain(entity["entity_id"])
        if "key" in entity:
            return True
        config = CONFIG_KIND_PLATFORM.get(domain, "") == entity.get("platform")
        return ("configs" if config else "helpers") not in parts

    kept = {key: value for key, value in backup.items() if key not in left_out}
    return {**kept, "entities": [e for e in backup["entities"] if stays(e)]}


def _identities(key: str, item: dict[str, Any]) -> set[tuple[Any, ...]]:
    """Name what makes an item of a backup the same one in another backup.

    Helpers get a new ID when they are restored, then their entity tells.
    """
    if key == "entry_helpers":
        entities = {(item["domain"], str(e)) for e in item["entity_ids"]}
        return {(str(item.get("entry_id")),), *entities}
    if key == "storage_helpers":
        return {(item["domain"], str(item["item"].get("id"))), (item["entity_id"],)}
    if key == "configs":
        return {(item["kind"], item["key"])}
    if key == "blueprints":
        return {(item["domain"], item["path"])}
    if key == "dashboards":
        return {(str(item.get("url_path") or OVERVIEW),)}
    domain = entity_domain(item["entity_id"])
    unique = (domain, str(item.get("platform")), str(item.get("unique_id")))
    return {unique, (item["entity_id"],)}


def _narrowed(wide: dict[str, Any], narrow: dict[str, Any]) -> dict[str, Any]:
    """Leave out what is only there because this backup was to hold everything."""
    result = dict(wide)
    for key in ("entities", *(name for names in PART_LISTS.values() for name in names)):
        if key not in wide:
            continue
        known = {i for item in narrow.get(key) or [] for i in _identities(key, item)}
        result[key] = [
            item
            for item in wide[key]
            if (key == "entities" and "key" in item) or _identities(key, item) & known
        ]
    return result


def _blueprint(config: dict[str, Any]) -> tuple[str, str]:
    """Return kind and path of the blueprint a saved automation or script uses."""
    used = config["config"].get("use_blueprint")
    return config["kind"], str(used.get("path") if isinstance(used, dict) else None)


def _behind(backup: dict[str, Any], gaps: set[Node]) -> set[Node]:
    """Return what a backup may only hold because of these items of it.

    A backup of what uses OPUS devices finds the rest through references: what an
    item uses, and what uses the item. A script or the like that uses a device
    itself is found in any case. For a helper that makes no difference: whether it is
    still there is known even if it is not saved.
    """
    entities = backup.get("entities") or []
    own = [e for e in entities if "key" in e]
    devices = {str(d.get("id")) for d in backup.get("devices") or []}
    devices |= {str(e.get(name)) for e in own for name in ("entity_id", "id")}
    ids = {e["entity_id"]: str(e.get("id")) for e in entities}
    names: dict[Node, set[str]] = {}
    refs: dict[Node, set[str]] = {}
    for key in ("entry_helpers", "storage_helpers", "configs", "dashboards"):
        for number, item in enumerate(backup.get(key) or []):
            node = key, number
            names[node] = {*(item.get("entity_ids") or []), item.get("entity_id")}
            names[node] |= {ids[name] for name in names[node] if name in ids}
            if item.get("kind") == "script":
                # It is called by its key, whatever its entity is named.
                names[node].add(f"script.{item['key']}")
            used = [
                item.get(name) for name in ("options", "source_entity_id", "config")
            ]
            refs[node] = set().union(*referenced_tokens(used))

    named: dict[str | None, set[Node]] = {}
    for node, texts in names.items():
        for text in texts:
            named.setdefault(text, set()).add(node)
    using: dict[str | None, set[Node]] = {}
    for node, tokens in refs.items():
        for token in tokens:
            using.setdefault(token, set()).add(node)

    def spared(node: Node) -> bool:
        return not node[0].endswith("helpers") and bool(refs[node] & devices)

    # What uses one of them, and what uses that. A dashboard has no name to use.
    users: set[Node] = set()
    queue = list(gaps)
    while queue:
        node = queue.pop()
        more = {
            other
            for name in names[node]
            for other in using.pop(name, ())
            if other not in users and other not in gaps and not spared(other)
        }
        users |= more
        queue += more
    # What all these use. Not the other way round from here: something else that
    # uses the same helper is found without them.
    found = set(users)
    queue = [*gaps, *users]
    # Each name is only followed once, and once more from a dashboard.
    followed: dict[bool, set[str]] = {True: set(), False: set()}
    while queue:
        node = queue.pop()
        new = refs[node] - followed[node[0] == "dashboards"]
        followed[node[0] == "dashboards"] |= new
        more = {
            other
            for name in new
            for other in named.get(name, ())
            if other not in found
            and other not in gaps
            # Of what a dashboard shows only the helpers.
            and not (node[0] == "dashboards" and other[0] == "configs")
            and not spared(other)
        }
        found |= more
        queue += more
    return found


def _readable(
    backup: dict[str, Any], other: dict[str, Any]
) -> tuple[dict[str, Any], set[str]]:
    """Leave out what the other backup may lack because it could not read something.

    That is the dashboards it could not read and, if it is one of what uses OPUS
    devices, all that it may only have found through something it could not read.
    The names of the latter are returned too: nobody can tell whether they changed.
    """
    unread = set(other.get("unread") or []) - set(backup.get("unread") or [])
    dashboards = {
        ("dashboards", number)
        for number, item in enumerate(backup.get("dashboards") or [])
        if {"dashboard", f"dashboard|{item.get('url_path') or OVERVIEW}"} & unread
    }
    configs = {
        ("configs", number)
        for number, item in enumerate(backup.get("configs") or [])
        if {item["kind"], f"{item['kind']}|{item['key']}"} & unread
    }
    behind: set[Node] = set()
    if not other.get("everything"):
        behind = _behind(backup, dashboards | configs)
        kinds = {name.partition("|")[0] for name in unread}
        skipped = backup.get("skipped") or []
        if ("dashboards" in skipped and "dashboard" in kinds) or (
            "configs" in skipped and kinds & set(CONFIG_KIND_PLATFORM)
        ):
            # Made without what could tell where its helpers are used.
            behind |= {
                (key, number)
                for key in PART_LISTS["helpers"]
                for number in range(len(backup.get(key) or []))
            }

    present = set(other.get("present_helpers") or [])
    held_there: dict[str, set[tuple[Any, ...]]] = {}

    def lacks(key: str, item: dict[str, Any]) -> bool:
        """Whether the other backup does not hold it, though it may be there."""
        if key == "entry_helpers" and item.get("entry_id") not in present:
            return False
        if key == "storage_helpers":
            name = f"{item['domain']}|{item['item'].get('id')}"
            if name not in present:
                return False
        if key not in held_there:
            held_there[key] = {
                i for o in other.get(key) or [] for i in _identities(key, o)
            }
        return _identities(key, item).isdisjoint(held_there[key])

    behind = {(key, n) for key, n in behind if lacks(key, backup[key][n])}
    hidden = dashboards | behind
    result = dict(backup)
    for key in {node[0] for node in hidden}:
        result[key] = [
            item for n, item in enumerate(backup[key]) if (key, n) not in hidden
        ]
    items = [(key, backup[key][n]) for key, n in sorted(behind)]
    gone = {
        name
        for _, item in items
        for name in (*(item.get("entity_ids") or []), item.get("entity_id"))
    }
    result["entities"] = [
        e for e in backup["entities"] if "key" in e or e["entity_id"] not in gone
    ]
    labels = {str(i.get("title") or i.get("entity_id")) for _, i in items}
    if "blueprints" in backup and not other.get("everything"):
        held = {(b["domain"], b["path"]) for b in other.get("blueprints") or []}
        used = {_blueprint(backup[k][n]) for k, n in configs | behind if k == "configs"}
        result["blueprints"] = []
        for item in backup["blueprints"]:
            name = item["domain"], item["path"]
            if name in used - held:
                labels.add("/".join(name))
            else:
                result["blueprints"].append(item)
    return result, labels


def compare_ha_backups(
    old: dict[str, Any],
    new: dict[str, Any],
    load_blueprint: Callable[[str], Any] | None = None,
    mask: Callable[[str], str] = str,
) -> tuple[dict[str, list[Item]], list[str]]:
    """Return the differences by section, and what to know about them.

    ``mask`` hides in a text what must not be shown.
    """
    notes = []
    skipped = {
        part
        for backup in (old, new)
        for part in backup.get("skipped") or []
        if part in OPTIONAL_PARTS
    }
    if skipped:
        names = {
            "helpers": tr("Helpers"),
            "configs": tr("Automations, scripts, scenes"),
            "dashboards": "Dashboards",
        }
        notes.append(
            tr(
                "Not compared, because one of the backups was made without it: {parts}",
                parts=", ".join(names[part] for part in sorted(skipped)),
            )
        )
    if bool(old.get("everything")) != bool(new.get("everything")):
        notes.append(
            tr(
                "Only one of the backups holds more than what uses OPUS devices. What "
                "only that one has is not shown."
            )
        )
        if old.get("everything"):
            old = _narrowed(old, new)
        else:
            new = _narrowed(new, old)
    elif not old.get("everything"):
        notes.append(
            tr(
                "Something can also be new or removed here because it began or "
                "stopped using OPUS devices."
            )
        )
    if "unread" not in old:
        notes.append(
            tr(
                "The older backup was made by an older version, which saved less. "
                "What is shown as new can have been there before."
            )
        )
    # What only one of them could not save, such as a dashboard that was not read.
    known = [dict.fromkeys(backup.get("warnings") or []) for backup in (old, new)]
    notes += [
        tr("Older backup: {line}", line=line)
        for line in known[0]
        if line not in known[1]
    ]
    notes += [
        tr("Newer backup: {line}", line=line)
        for line in known[1]
        if line not in known[0]
    ]
    (old, lost), (new, more) = _readable(old, new), _readable(new, old)
    if skipped:
        old, new = (_without_parts(backup, skipped) for backup in (old, new))
    if lost | more:
        notes.append(
            tr(
                "Only in one of the backups, but the other one could not read "
                "everything. So this need not be a change: {names}",
                names=", ".join(sorted(lost | more, key=str.casefold)),
            )
        )
    comparison = PlainComparison(old, new, load_blueprint, mask)
    comparison.run()
    return comparison.items, notes + comparison.notes
