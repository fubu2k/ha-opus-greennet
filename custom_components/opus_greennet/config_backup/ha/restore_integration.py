"""Restore: the devices and entities of the integration."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Any

from ...alarm_outputs import valid_outputs
from ...device_notes import valid_notes
from ...floor_plan.store import (
    SavedFloor,
    clean_name,
    same_floor,
    valid_place,
    valid_saved,
)
from ..texts import tr
from .backup import plan_name
from .common import (
    BRANDS_BEFORE,
    CONFIRMED_OPTIONS,
    FLOOR_PLANS,
    KEEP,
    LEFT_OUT,
    NOTES_BEFORE,
    OTHER_BRANDS,
    SAFETY,
    TIMES_BEFORE,
    HAError,
    OtherBrand,
    area_names,
    custom_title,
    device_entry_ids,
    device_keys,
    device_title,
    entity_key,
    flag_change,
    flow_payload,
)
from .read import (
    GatewayMatch,
    discovered_gateways,
    extended_entities,
    gateway_prefixes,
    open_options_flow,
    read_entry_options,
    read_gateway_address,
    select_gateways,
    travel_times,
)
from .restore_structure import StructureRestore

# An output as "Find an actuator" names it: device ID and channel.
FIND_OUTPUT_RE = re.compile(r"[0-9A-Fa-f]{8}_\d{1,3}")


def same_plan(
    present: SavedFloor | None, saved: SavedFloor, known: set[str] | None
) -> bool:
    """Whether a floor plan is as it was saved.

    A device that is not ``known`` any more gets no place; putting the plan back
    again would not change that.
    """
    if present is None or known is None:
        return present == saved
    wanted = {device: at for device, at in saved["places"].items() if device in known}
    return {**present, "places": None} == {**saved, "places": None} and {
        device: at for device, at in present["places"].items() if device in known
    } == wanted


def valid_brand(value: Any) -> OtherBrand | None:
    """Return a device of another brand from a backup as it can be placed."""
    if not isinstance(value, dict):
        return None
    floor, place = clean_name(value.get("floor")), valid_place(value.get("at"))
    if floor is None or place is None:
        return None
    return {
        "name": clean_name(value.get("name")) or "?",
        "unit": clean_name(value.get("unit")) or "",
        "floor": floor,
        "at": place,
    }


def same_brand(one: OtherBrand | None, other: OtherBrand) -> bool:
    """Whether a device is at the same place; its name does not matter."""
    return one is not None and brand_place(one) == brand_place(other)


def brand_place(one: Mapping[str, Any]) -> tuple[Any, ...]:
    """Return where a device of another brand is."""
    return (
        str(one.get("unit")).casefold(),
        str(one.get("floor")).casefold(),
        one.get("at"),
    )


def saved_plan(item: Any, present: Iterable[Mapping[str, Any]]) -> SavedFloor | None:
    """Return a floor plan of a backup; one without its picture keeps the present."""
    if not isinstance(item, dict) or item.get("picture") != LEFT_OUT:
        return valid_saved(item)
    plan = valid_saved({**item, "picture": None})
    if plan is None:
        return None
    current = next((p for p in present if same_floor(p, plan)), None)
    if current is not None and current["picture"]:
        plan = {**plan, "picture": current["picture"], "ratio": current["ratio"]}
    return plan


class IntegrationRestore(StructureRestore):
    """Restore of the devices and entities of the integration."""

    async def restore_integration(self) -> None:
        """Match devices and entities of the integration and apply settings."""
        self.report.step(
            tr("Devices and entities of {integration}", integration=self.integration)
        )
        gateways = select_gateways(self.snap.entries, self.integration)
        if not gateways:
            found = await discovered_gateways(self.client, self.integration)
            saved_hosts = [
                g["host"] for g in self.backup.get("gateways", []) if g.get("host")
            ]
            hint = ""
            if found:
                hint = tr(
                    " Home Assistant found a gateway at {names}: "
                    "Settings > Devices & services > Discovered.",
                    names=", ".join(found),
                )
            elif saved_hosts:
                hint = tr(
                    " Address according to the backup: {names}.",
                    names=", ".join(saved_hosts),
                )
            self.report.todo(
                tr(
                    "There is no entry of {integration}. Add the gateway "
                    "first, then repeat the restore.{hint}",
                    integration=self.integration,
                    hint=hint,
                )
            )
            return
        entry_ids = {g["entry_id"] for g in gateways}
        prefix_of = gateway_prefixes(self.snap, self.integration, entry_ids)
        prefixes = [p for p in prefix_of.values() if p]
        devices_by_key: dict[tuple[str, str], dict[str, Any]] = {}
        present_keys: dict[str, set[str]] = {}
        for device in self.snap.devices:
            for entry_id in entry_ids.intersection(device_entry_ids(device)):
                for key in device_keys(device, self.integration, prefixes):
                    devices_by_key.setdefault((entry_id, key), device)
                    present_keys.setdefault(entry_id, set()).add(key)
        match = GatewayMatch(
            self.backup,
            [{"entry_id": entry, "prefix": prefix_of[entry]} for entry in prefix_of],
            present_keys,
        )
        for gw in gateways:
            self.report.info(
                tr("Target: '{title}' ({state})", title=gw["title"], state=gw["state"])
            )
        for saved_gateway in self.backup.get("gateways", []):
            if match.absent(saved_gateway.get("entry_id")):
                self.report.todo(
                    tr(
                        "Gateway '{title}' is not set up. Its devices are "
                        "left out. Add the gateway and restore again.",
                        title=saved_gateway.get("title"),
                    )
                )
        await self.restore_gateway_settings(gateways, match)

        areas = area_names(self.backup)
        areas_now = area_names({"areas": self.snap.areas})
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
                    tr(
                        "Device '{name_by_user}' is missing on the gateway "
                        "(not learned in?).",
                        name_by_user=device_title(saved, areas),
                    )
                )
                continue
            self.replace_id(
                saved,
                target,
                (device_title(saved, areas), device_title(target, areas_now)),
            )
            changes: dict[str, Any] = {}
            area = self.wanted_area(saved, target)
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
                if self.overwrite or saved["id"] != target["id"]:
                    changes["disabled_by"] = wanted_flag
                else:
                    self.differs(
                        tr(
                            "Device '{name}'",
                            name=device_title(saved, areas),
                        )
                    )
            if changes:
                await self.ws_change(
                    tr("Devices adjusted"),
                    tr(
                        "adjust device '{name_by_user}': {names}",
                        name_by_user=device_title(saved, areas),
                        names=", ".join(sorted(changes)),
                    ),
                    "config/device_registry/update",
                    replaces={key: target.get(key) for key in changes},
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
                    for entry_id in match.candidates(
                        owner, [key], saved.get("device_id")
                    )
                    if (entry_id, key) in entities_by_key
                ),
                None,
            )
            if target is None:
                missing_entities += not match.absent(owner)
                continue
            matched.append((target, saved))
        fetched = await extended_entities(
            self.client, [target["entity_id"] for target, _ in matched]
        )
        self.extended = {
            str(target.get("id")): fetched[target["entity_id"]]
            for target, _ in matched
            if target["entity_id"] in fetched
        }
        await self.rename_in_order(matched)
        for target, saved in matched:
            await self.adopt_entity(target, saved, tr("Entity"))
        self.extended = {}
        self.report.info(
            tr(
                "{count} of {count_2} entities matched, {value} of {count_3} devices.",
                count=len(matched),
                count_2=len(saved_entities),
                value=len(self.backup["devices"]) - missing_devices,
                count_3=len(self.backup["devices"]),
            )
        )
        if missing_entities:
            self.report.todo(
                tr(
                    "{missing_entities} saved entities do not exist in the "
                    "target (devices are missing or have other functions).",
                    missing_entities=missing_entities,
                )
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
                        tr(
                            "{label} now runs at {host}, the backup has {host_2}.",
                            label=label,
                            host=current["host"],
                            host_2=saved["host"],
                        )
                    )
            changes: dict[str, Any] = {}
            title = custom_title(saved)
            if title and title != target["title"]:
                changes["title"] = title
            for pref in ("pref_disable_new_entities", "pref_disable_polling"):
                if saved.get(pref) is not None and saved[pref] != target.get(pref):
                    changes[pref] = saved[pref]
            # Added again since the backup, so nobody has chosen its settings yet.
            allowed = self.overwrite or target["entry_id"] != saved.get("entry_id")
            if changes and allowed:
                await self.ws_change(
                    tr("Gateway settings applied"),
                    f"{label}: {', '.join(sorted(changes))}",
                    "config_entries/update",
                    replaces={key: target.get(key) for key in changes},
                    entry_id=target["entry_id"],
                    **changes,
                )
            options = await self.gateway_options(target, saved, label)
            if options and allowed:
                await self.submit_options(
                    target["entry_id"],
                    *options,
                    tr("Gateway settings applied"),
                    label,
                )
            excluded = await self.missing_exclusions(target, saved)
            if excluded and allowed:
                self.report.action(
                    tr("Gateway settings applied"),
                    tr(
                        "{label}: keep out of 'Find an actuator': {names}",
                        label=label,
                        names=", ".join(excluded),
                    ),
                )
                if not self.dry_run:
                    await self.client.exclude_from_find(target["entry_id"], excluded)
            alarms = await self.missing_alarms(target, saved)
            if alarms and allowed:
                self.report.action(
                    tr("Gateway settings applied"),
                    tr(
                        "{label}: show as an alarm system: {names}",
                        label=label,
                        names=", ".join(alarms),
                    ),
                )
                if not self.dry_run:
                    await self.client.add_alarm_outputs(target["entry_id"], alarms)
            times = await self.travel_times_to_set(target["entry_id"], saved)
            if times is not None and allowed:
                await self.set_travel_times(target, *times, label)
            notes = await self.notes_to_set(target["entry_id"], saved)
            if notes is not None and allowed:
                await self.set_notes(target, *notes, label)
            if (
                changes or options or excluded or alarms or times or notes
            ) and not allowed:
                self.differs(label)
            await self.restore_floor_plans(target, saved, label)
            await self.restore_other_brands(target, saved, label)

    async def restore_floor_plans(
        self, target: dict[str, Any], saved: dict[str, Any], label: str
    ) -> None:
        """Put back missing floor plans; one that differs only with overwriting.

        Drawn by hand, so also for a gateway that was added again.
        A plan is told by its apartment and its name. Plans that were added since
        the backup stay.
        """
        wanted = saved.get(FLOOR_PLANS)
        if not isinstance(wanted, list) or not wanted:
            return
        try:
            present = await self.client.floor_plans(target["entry_id"])
            known = await self.client.floor_devices(target["entry_id"])
        except HAError as err:
            self.report.error(f"{label}: {err}")
            return
        seen: list[SavedFloor] = []
        gone: set[str] = set()
        for item in wanted:
            plan = saved_plan(item, present)
            # Of two with the same name only one can be told apart again.
            if plan is None:
                continue
            if any(same_floor(plan, other) for other in seen):
                if not any(
                    same_plan(there, plan, known)
                    for p in present
                    if (there := valid_saved(p)) is not None
                ):
                    self.report.todo(
                        tr(
                            "{label}: the backup has several floor plans called "
                            "'{name}'. Only the first can be put back.",
                            label=label,
                            name=plan_name(plan),
                        )
                    )
                continue
            seen.append(plan)
            name = plan_name(plan)
            if known is not None:
                gone |= plan["places"].keys() - known
            current = next((p for p in present if same_floor(p, plan)), None)
            if current is not None and same_plan(valid_saved(current), plan, known):
                continue
            if current is None:
                kind = tr("Floor plans created")
                text = tr("{label}: create floor plan '{name}'", label=label, name=name)
                # Each device is on one plan only.
                if elsewhere := sum(
                    device in plan["places"] and device in (known or ())
                    for p in present
                    for device in p["places"]
                ):
                    text += (
                        tr(", devices moved there from other plans: {n}", n=elsewhere)
                        if self.overwrite
                        else tr(", devices that stay on another plan: {n}", n=elsewhere)
                    )
            elif not self.overwrite:
                self.differs(tr("{label}: floor plan '{name}'", label=label, name=name))
                continue
            else:
                kind = tr("Floor plans overwritten")
                text = tr(
                    "{label}: overwrite floor plan '{name}'", label=label, name=name
                )
                self.report.replaces(current)
            self.report.action(kind, text)
            if self.dry_run:
                continue
            if not await self.client.set_floor_plan(
                target["entry_id"], plan, move=self.overwrite
            ):
                self.report.undo(kind)
                self.report.error(
                    tr("{text}: the floor plan cannot be stored.", text=text)
                )
        # One the gateway did not have at the time of the backup either is no news.
        if lost := sorted(called for key in gone if (called := self.saved_name(key))):
            self.report.todo(
                tr(
                    "{label}: the gateway does not have these devices any more. They "
                    "get no place on the floor plans: {names}",
                    label=label,
                    names=", ".join(lost),
                )
            )

    def saved_name(self, device_id: str) -> str | None:
        """Return what a device was called in the backup, None if it has none."""
        for device in self.backup.get("devices", []):
            if any(
                key.upper().endswith(f"_{device_id}") for key in device.get("keys", [])
            ):
                return str(
                    device.get("name_by_user") or device.get("name") or device_id
                )
        return None

    async def restore_other_brands(
        self, target: dict[str, Any], saved: dict[str, Any], label: str
    ) -> None:
        """Put devices of other brands back on the plans, if the backup has them.

        One that came later stays. One that Home Assistant does not know any more
        is named and gets no place; nothing is created for it.
        """
        undone = saved.get(BRANDS_BEFORE)
        source: Any = undone if isinstance(undone, dict) else saved.get(OTHER_BRANDS)
        if not isinstance(source, dict):
            return
        present = await self.client.other_brands(target["entry_id"])
        if present is None:
            self.report.error(self._brands_failed(label))
            return
        wanted = {key: b for key, one in source.items() if (b := valid_brand(one))}
        here = await self.client.known_others(wanted)
        if gone := sorted(wanted[key]["name"] for key in wanted.keys() - here):
            self.report.todo(
                tr(
                    "{label}: these devices of other brands do not exist in Home "
                    "Assistant any more. They get no place: {names}",
                    label=label,
                    names=", ".join(gone),
                )
            )
        elsewhere = await self.client.others_elsewhere(target["entry_id"], here)
        if elsewhere:
            self.report.todo(
                tr(
                    "{label}: these devices of other brands are on a floor plan of "
                    "another gateway and stay there: {names}",
                    label=label,
                    names=", ".join(sorted(wanted[key]["name"] for key in elsewhere)),
                )
            )
        changes: dict[str, OtherBrand | None] = {
            key: brand
            for key, brand in wanted.items()
            if key in here - elsewhere and not same_brand(present.get(key), brand)
        }
        safety = self.backup.get(SAFETY)
        if isinstance(safety, dict):
            # An undo takes away what the restore has added. If that one stopped,
            # it is not known what that was, and all is set back as it was.
            taken = {key for key, one in source.items() if one is None}
            if "changed" not in safety:
                taken = {*present} - {*source}
            changes |= dict.fromkeys(taken & present.keys())
        if not self.overwrite and (moved := changes.keys() & present.keys()):
            self.differs(tr("{label}: places of devices of other brands", label=label))
            changes = {key: b for key, b in changes.items() if key not in moved}
        if not changes:
            return
        kind = tr("Devices of other brands placed")
        self.report.action(
            kind,
            tr(
                "{label}: places of devices of other brands: {n}",
                label=label,
                n=len(changes),
            ),
        )
        self.report.replaces({key: present.get(key) for key in changes})
        if self.dry_run:
            return
        if not await self.client.set_other_brands(target["entry_id"], changes):
            self.report.undo(kind)
            self.report.error(self._brands_failed(label))

    @staticmethod
    def _brands_failed(label: str) -> str:
        return tr(
            "{label}: not all places of devices of other brands can be stored.",
            label=label,
        )

    async def missing_exclusions(
        self, target: dict[str, Any], saved: dict[str, Any]
    ) -> list[str]:
        """Return the actuators that were kept out of the search and are not now.

        An exclusion added since the backup stays: it protects something.
        """
        wanted = saved.get("find_excluded")
        if not isinstance(wanted, list):
            return []
        present = await self.client.find_excluded(target["entry_id"])
        # A backup file can hold anything; only what names an output is kept.
        named = {
            key
            for key in wanted
            if isinstance(key, str) and FIND_OUTPUT_RE.fullmatch(key)
        }
        return sorted(named - {*present})

    async def missing_alarms(
        self, target: dict[str, Any], saved: dict[str, Any]
    ) -> list[str]:
        """Return the outputs that were an alarm system and are not now.

        One added since the backup stays: it is kept from being switched.
        """
        wanted = valid_outputs(saved.get("alarm_outputs"))
        if not wanted:
            return []
        present = await self.client.alarm_outputs(target["entry_id"])
        return sorted(wanted - {*present})

    async def travel_times_to_set(
        self, entry_id: str, saved: dict[str, Any]
    ) -> tuple[dict[str, Any], dict[str, Any]] | None:
        """Return the present travel times and those to be set, None if equal."""
        before = saved.get(TIMES_BEFORE)
        if "travel_times" not in saved and not isinstance(before, dict):
            return None
        current = travel_times(await self.client.gateway_travel_times(entry_id))
        wanted = travel_times(before or saved.get("travel_times"))
        safety = self.backup.get(SAFETY)
        if not isinstance(safety, dict) or "changed" in safety:
            # A blind or channel that is not in the backup keeps its time.
            wanted = {
                blind: current.get(blind, {}) | wanted.get(blind, {})
                for blind in current.keys() | wanted.keys()
            }
        for blind, channels in (before or {}).items():
            for channel, seconds in (
                channels.items() if isinstance(channels, dict) else ()
            ):
                if seconds is None:
                    wanted.get(blind, {}).pop(channel, None)
        wanted = {blind: channels for blind, channels in wanted.items() if channels}
        return None if wanted == current else (current, wanted)

    async def set_travel_times(
        self,
        target: dict[str, Any],
        current: dict[str, Any],
        wanted: dict[str, Any],
        label: str,
    ) -> None:
        """Store the travel times; they count once the entry is loaded again."""
        changed = [
            key
            for key in sorted(current.keys() | wanted.keys())
            if current.get(key) != wanted.get(key)
        ]
        kind = tr("Gateway settings applied")
        self.report.action(
            kind,
            tr("{label}: travel times of blinds: {n}", label=label, n=len(changed)),
        )
        self.report.replaces({key: current.get(key) for key in changed})
        if self.dry_run:
            return
        entry_id = target["entry_id"]
        if not await self.client.set_gateway_travel_times(entry_id, wanted):
            self.report.undo(kind)
            self.report.error(
                tr("{label}: the travel times cannot be stored.", label=label)
            )
        elif target.get("state") == "loaded":
            self.to_load[entry_id] = label

    async def notes_to_set(
        self, entry_id: str, saved: dict[str, Any]
    ) -> tuple[dict[str, str], dict[str, str]] | None:
        """Return the present notes about devices and those to be set, None if equal.

        A device without a note in the backup keeps the one it has, unless this takes
        back a restore that stopped before it was known what it changed.
        """
        before = saved.get(NOTES_BEFORE)
        undone = before if isinstance(before, dict) else None
        if undone is None and "device_notes" not in saved:
            return None
        current = await self.client.gateway_notes(entry_id)
        source = saved.get("device_notes") if undone is None else undone
        wanted = {k.upper(): v for k, v in valid_notes(source).items()}
        safety = self.backup.get(SAFETY)
        if not isinstance(safety, dict) or "changed" in safety:
            wanted = current | wanted
        for device, note in (undone or {}).items():
            if note is None:
                wanted.pop(device, None)
        return None if wanted == current else (current, wanted)

    async def set_notes(
        self,
        target: dict[str, Any],
        current: dict[str, str],
        wanted: dict[str, str],
        label: str,
    ) -> None:
        """Store the notes. The report only says how many: it is kept as a log."""
        changed = [
            key
            for key in sorted(current.keys() | wanted.keys())
            if current.get(key) != wanted.get(key)
        ]
        kind = tr("Gateway settings applied")
        self.report.action(
            kind, tr("{label}: notes about devices: {n}", label=label, n=len(changed))
        )
        self.report.replaces({key: current.get(key) for key in changed})
        if self.dry_run:
            return
        if not await self.client.set_gateway_notes(target["entry_id"], wanted):
            self.report.undo(kind)
            self.report.error(tr("{label}: the notes cannot be stored.", label=label))

    async def load_gateways(self) -> None:
        """Load the gateways again whose travel times were set, after all else."""
        for entry_id, label in self.to_load.items():
            status, _ = await self.client.rest(
                "POST", f"/api/config/config_entries/entry/{entry_id}/reload"
            )
            if status != 200:
                self.report.todo(
                    tr(
                        "{label}: please reload the entry, the travel times of the "
                        "blinds only count then.",
                        label=label,
                    )
                )

    async def gateway_options(
        self, target: dict[str, Any], saved: dict[str, Any], label: str
    ) -> tuple[dict[str, Any], dict[str, Any]] | None:
        """Return the present options and those to be set, None if they are equal."""
        wanted = (saved.get("options") or {}).get("values")
        if not wanted or not target.get("supports_options"):
            return None
        current = (await read_entry_options(self.client, target["entry_id"])).get(
            "values"
        )
        if current is None or current == wanted:
            return None
        values = dict(wanted)
        for key in CONFIRMED_OPTIONS:
            if bool(values.get(key)) is bool(current.get(key)):
                continue
            on = values.get(key)
            # Switching it off is up to the user as well: it was allowed on purpose.
            values[key] = current.get(key, False)
            if on:
                self.report.todo(
                    tr(
                        "{label}: '{key}' was on in the backup. Please "
                        "confirm that yourself in the options of the entry.",
                        label=label,
                        key=key,
                    )
                )
        return None if values == current else (current, values)

    async def submit_options(
        self,
        entry_id: str,
        current: dict[str, Any],
        values: dict[str, Any],
        kind: str,
        label: str,
        later: dict[str, Any] | None = None,
    ) -> None:
        """Walk an entry's options flow with ``values``, or only report it.

        ``later`` fills the steps after the first one, if the backup has them.
        """
        keys = {*values, *current}
        changed = sorted(k for k in keys if values.get(k) != current.get(k))
        self.report.action(
            kind, tr("{label}: options {names}", label=label, names=", ".join(changed))
        )
        self.report.replaces({key: current.get(key) for key in changed})
        if self.dry_run:
            return
        status, result = await open_options_flow(self.client, entry_id)
        if status != 200 or not isinstance(result, dict) or "flow_id" not in result:
            self.report.undo(kind)
            self.report.error(
                tr(
                    "{label}: options cannot be changed (HTTP {status})",
                    label=label,
                    status=status,
                )
            )
            return
        flow_id = result["flow_id"]
        payload, _ = flow_payload(result.get("data_schema") or [], values, None)
        for _ in range(8):
            status, result = await self.client.rest(
                "POST", f"/api/config/config_entries/options/flow/{flow_id}", payload
            )
            if (
                not later
                or status != 200
                or not isinstance(result, dict)
                or result.get("type") != "form"
                or result.get("errors")
            ):
                break
            payload, missing = flow_payload(
                result.get("data_schema") or [], later, None
            )
            if missing:
                break
        if status != 200 or not isinstance(result, dict):
            self.report.undo(kind)
            self.report.error(
                tr(
                    "{label}: options: HTTP {status}: {result}",
                    label=label,
                    status=status,
                    result=result,
                )
            )
        elif result.get("type") == "form" and not result.get("errors"):
            # Without the values, or without an end, it is left to the user.
            self.report.undo(kind)
            await self.client.rest(
                "DELETE", f"/api/config/config_entries/options/flow/{flow_id}"
            )
            self.report.todo(
                tr(
                    "{label}: the options have several steps, please set "
                    "them yourself.",
                    label=label,
                )
            )
        elif result.get("type") != "create_entry":
            self.report.undo(kind)
            await self.client.rest(
                "DELETE", f"/api/config/config_entries/options/flow/{flow_id}"
            )
            self.report.error(
                tr(
                    "{label}: options not accepted ({type})",
                    label=label,
                    type=result.get("type"),
                )
            )
