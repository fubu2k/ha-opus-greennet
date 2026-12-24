"""Warns if something was changed on a gateway that nobody has confirmed.

It uses what the nightly look of ``automatic.py`` reads, so it asks nothing itself
and needs no password. Per gateway it keeps two fingerprints, see ``fingerprint.py``:
the state the user has confirmed and the one seen last. Everything that differs
between them is a deviation, until the user confirms it or it is set back.

Values are only known as hashes, so a deviation names a setting but not its values.
"""

from __future__ import annotations

import copy
import logging
import re
from collections.abc import Iterable, Mapping
from datetime import datetime
from typing import TYPE_CHECKING, Any

from homeassistant.components import persistent_notification
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from ..const import DOMAIN
from .errors import JobError
from .fingerprint import OWN, Fingerprint, fingerprint, hashed, merge
from .gateway_restore import DevicePlan, unexpected_links
from .saved_device import SIDES, parameter_name
from .texts import LANGUAGE, set_language, tr

if TYPE_CHECKING:
    from .manager import BackupManager

_LOGGER = logging.getLogger(__name__)

NOTIFICATION = f"{DOMAIN}_deviations"
PAGE = "/opus-backup"
# How many devices the notification names. The page shows all of them.
MAX_NAMED = 20

type Device = dict[str, Any]


def _different(confirmed: Device, seen: Device) -> list[tuple[str, str]]:
    """Return part and key of each value that is another one now.

    What one of the two does not know says nothing: a part the gateway did not
    list, or a setting it listed without a value. Neither do name, room and profile
    of a device the gateway only hears, for example while it is reading it in.
    """
    unknown = {*confirmed["unread"], *seen["unread"]}
    found = []
    for part, values in seen["parts"].items():
        if (old := confirmed["parts"].get(part)) is None:
            continue
        if part == OWN and seen.get("found"):
            continue
        for key in sorted({*old, *values}):
            if old.get(key) == values.get(key):
                continue
            if (
                part == "settings"
                and key in unknown
                and not (key in old and key in values)
            ):
                continue
            found.append((part, key))
    return found


def _arrived(pending: dict[str, Any], part: str, key: str, now: Device) -> bool:
    """Return whether a value the page sent, but could not read back, is there now.

    It is waited for until the gateway shows a state from after the writing.
    """
    waiting = pending.get(part, {})
    if (sent := waiting.get(key)) is None:
        return False
    arrived: bool = now["parts"][part].get(key) == sent["value"]
    time = now["times"].get(part)
    if arrived or not time or _time(time) > _time(sent["time"]):
        del waiting[key]
    return arrived


def _time(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _settle(known: dict[str, Any]) -> None:
    """Take over into the confirmed state all that needs no confirmation."""
    seen = known["seen"]["devices"]
    for key, confirmed in known["confirmed"]["devices"].items():
        if (now := seen.get(key)) is None:
            continue
        pending = known["pending"].get(key, {})
        arrived = {
            (part, name)
            for part in now["parts"]
            for name in list(pending.get(part, {}))
            if _arrived(pending, part, name, now)
        }
        settled = copy.deepcopy(now)
        settled["parts"] = {**copy.deepcopy(confirmed["parts"]), **settled["parts"]}
        if now.get("found"):
            settled["parts"][OWN] = confirmed["parts"][OWN]
            settled["name"] = confirmed["name"]
        before = confirmed["parts"].get("settings", {})
        for name in now["unread"]:
            # Compared again once the gateway lists a value.
            if name in before:
                settled["parts"].setdefault("settings", {}).setdefault(
                    name, before[name]
                )
        for part, name in _different(confirmed, now):
            if (part, name) in arrived:
                continue
            if (old := confirmed["parts"][part].get(name)) is None:
                del settled["parts"][part][name]
            else:
                settled["parts"][part][name] = old
            if (part, name) == (OWN, "name"):
                settled["name"] = confirmed["name"]
        confirmed.clear()
        confirmed.update(settled)


def _deviations(known: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """Return what the user has not confirmed, by device ID.

    ``mark`` tells one deviation from any other one, also of the same device.
    """
    confirmed = known["confirmed"]["devices"]
    seen = known["seen"]["devices"]
    found = {}
    for key in {**confirmed, **seen}:
        before, now = confirmed.get(key), seen.get(key)
        different: list[tuple[str, str]] = []
        if before is None:
            status = "new"
        elif now is None:
            status = "missing"
        elif different := _different(before, now):
            status = "changed"
        else:
            continue
        values = [[*d, now["parts"][d[0]].get(d[1])] for d in different] if now else []
        found[key] = {
            "status": status,
            "name": (before or now)["name"],
            "new_name": now["name"] if (OWN, "name") in different else None,
            "different": different,
            "mark": hashed([key, status, values]),
        }
    return found


def _changes(found: Mapping[str, Any]) -> list[str]:
    """Say in the present language what is different about a device."""
    if found["status"] == "new":
        return [tr("new on the gateway")]
    if found["status"] == "missing":
        return [tr("not on the gateway any more")]
    names = {
        (OWN, "room"): tr("Room"),
        (OWN, "eeps"): tr("Profile"),
        ("inbound", ""): tr("links to buttons and sensors"),
        ("outbound", ""): tr("links to receivers"),
        ("repeater", ""): tr("repeater mode"),
    }
    texts = []
    if (new := found["new_name"]) is not None:
        texts.append(tr("now called “{name}”", name=new))
    changed = [
        names.get((part, key)) or parameter_name(key)
        for part, key in found["different"]
        if (part, key) != (OWN, "name")
    ]
    if changed:
        texts.append(tr("changed: {names}", names=", ".join(changed)))
    return texts


def _plain_text(text: str) -> str:
    """Return a text that a notification shows as it is, on one line."""
    return re.sub(r"([!-/:-@\[-`{-~])", r"\\\1", " ".join(text.split()))


class DeviationWarning:
    """The confirmed state of each gateway and what differs from it."""

    def __init__(self, manager: BackupManager) -> None:
        """Prepare the file; it is only written once this is switched on."""
        self._manager = manager
        self._hass = manager.hass
        self._store: Store[dict[str, Any]] = Store(
            manager.hass, 1, f"{DOMAIN}.deviations", private=True
        )
        self._data: dict[str, Any] | None = None

    async def _async_load(self) -> dict[str, Any]:
        if self._data is None:
            loaded = None
            try:
                loaded = await self._store.async_load()
            except HomeAssistantError as err:
                _LOGGER.warning(
                    "The confirmed state of the gateways cannot be read, so the "
                    "warning about changes is off: %s",
                    err,
                )
            # Two callers can have waited for the file.
            if self._data is None:
                self._data = {"enabled": False, "gateways": {}, **(loaded or {})}
        return self._data

    async def async_start(self) -> None:
        """Show again what is still open: a restart removes all notifications."""
        data = await self._async_load()
        if data["enabled"]:
            for known in data["gateways"].values():
                known["told"] = []
            await self.async_tell()

    async def async_set(
        self, enabled: bool, states: Mapping[str, Fingerprint] | None = None
    ) -> None:
        """Switch it on or off.

        What the last backup of each gateway held counts as confirmed from then on.
        For a gateway without one it is what is seen next.
        """
        data = await self._async_load()
        if data["enabled"] == enabled:
            return
        data["enabled"] = enabled
        data["gateways"] = {
            entry_id: self._known(self._without_ids(copy.deepcopy(state)))
            for entry_id, state in (states or {}).items()
            if enabled
        }
        if not enabled:
            persistent_notification.async_dismiss(self._hass, NOTIFICATION)
        await self._store.async_save(data)

    def _without_ids(self, state: Fingerprint) -> Fingerprint:
        """Leave out a gateway that lists itself: its ID is a password."""
        masked = self._manager.masked
        state["devices"] = {
            key: {**device, "name": masked(device["name"])}
            for key, device in state["devices"].items()
            if masked(key) == key
        }
        return state

    @staticmethod
    def _known(state: Fingerprint) -> dict[str, Any]:
        """Return the notes on a gateway whose present state is confirmed."""
        return {
            "confirmed": state,
            "seen": copy.deepcopy(state),
            # What the page sent without an answer, by device, part and key.
            "pending": {},
            # When the page wrote to a device since the last look.
            "written": {},
            # The marks of what the user was told about.
            "told": [],
        }

    async def async_look(
        self, entry_id: str, now: Fingerprint, started: datetime
    ) -> None:
        """Compare what was read from a gateway; the user is told separately.

        ``started`` is when the reading began. A device the page has written to since
        may have been read before that, so it waits for the next look.
        """
        data = await self._async_load()
        if not data["enabled"]:
            return
        now = self._without_ids(now)
        if (known := data["gateways"].get(entry_id)) is None:
            merge(None, now)
            data["gateways"][entry_id] = self._known(now)
        else:
            for key, time in known["written"].items():
                if _time(time) >= started and key in known["seen"]["devices"]:
                    device = copy.deepcopy(known["seen"]["devices"][key])
                    now["devices"][key] = device
            known["written"] = {}
            # What the gateway does not deliver right now stays as it was seen.
            merge(known["seen"], now)
            for key, device in now["devices"].items():
                if "settings" in device["carried"]:
                    # Taken over as a whole, so with its gaps.
                    device["unread"] = known["seen"]["devices"][key]["unread"]
            known["seen"] = now
            _settle(known)
        await self._store.async_save(data)

    async def async_written(
        self, entry_id: str | None, eurid: str, plan: DevicePlan, after: DevicePlan
    ) -> None:
        """Note what the page has sent to a device: this is no deviation.

        A failure must not hide what became of the writing itself.
        """
        try:
            await self._async_note(entry_id, eurid, plan, after)
        except Exception:
            _LOGGER.exception("What was written can be reported as a change")

    async def _async_note(
        self, entry_id: str | None, eurid: str, plan: DevicePlan, after: DevicePlan
    ) -> None:
        """Take what was written into both states, as far as it was read back.

        What was sent without an answer is waited for. A value that was refused is
        not confirmed, and neither is a link that somebody else has added.
        """
        data = await self._async_load()
        known = data["gateways"].get(entry_id or "")
        present = plan.read.get("device")
        if known is None or present is None or not plan.sent:
            return
        key = plan.device_id.upper()
        time = dt_util.utcnow().isoformat()
        known["written"][key] = time

        def parts_of(device: Any, radio: Mapping[str, Any]) -> dict[str, Any]:
            backup = {"devices": [device], "radio_reads": {key: radio}, "eurid": eurid}
            parts: dict[str, Any] = fingerprint(backup, {})["devices"][key]["parts"]
            return parts

        parameters = [{"key": k, "value": v} for k, v in plan.parameters.items()]
        sent = parts_of(
            {
                **present,
                "friendlyId": plan.name,
                "configuration": {"parameters": parameters},
                "linkTables": plan.tables or {},
            },
            {},
        )
        before = parts_of({**present, "linkTables": plan.links or {}}, {})
        read = dict(after.read)
        after_parts = (
            parts_of(device, read) if (device := read.pop("device", 0)) else {}
        )
        confirmed = known["confirmed"]["devices"].get(key)
        states = (confirmed, known["seen"]["devices"].get(key))

        def note(part: str, name: str, *, answered: bool, refused: bool) -> None:
            value = sent.get(part, {}).get(name)
            old = confirmed["parts"].get(part, {}).get(name) if confirmed else None
            waiting = known["pending"].get(key, {}).get(part, {}).get(name, {})
            there = before.get(part, {}).get(name)
            wanted = (old, waiting.get("value"))
            if part in SIDES and old is not None and there not in wanted:
                # Sent with links nobody has confirmed: they are still to be.
                refused = True
            if not answered:
                if value is not None and not refused:
                    pending = known["pending"].setdefault(key, {})
                    pending.setdefault(part, {})[name] = {"value": value, "time": time}
                return
            now = after_parts.get(part, {}).get(name)
            foreign = part in SIDES and unexpected_links(plan, after)
            for state in states:
                if state is None or now is None:
                    continue
                if state is confirmed and (refused or now == old):
                    continue
                state["parts"].setdefault(part, {})[name] = (
                    value if state is confirmed and foreign else now
                )
                if part != OWN:
                    # What the gateway still has from before is older than this.
                    state["times"][part] = time
                elif name == "name":
                    state["name"] = self._manager.masked(plan.name)
            known["pending"].get(key, {}).get(part, {}).pop(name, None)

        wrong = after.changes | after.manual
        if "name" in plan.sent and plan.name is not None:
            note(OWN, "name", answered=bool(after_parts), refused="name" in wrong)
        if "settings" in plan.sent:
            for name in plan.parameters:
                note(
                    "settings",
                    name,
                    answered="configuration" in read,
                    refused=f"parameter {name}" in wrong,
                )
        if "links" in plan.sent:
            for side in plan.tables or {}:
                note(side, "", answered="linkTables" in read, refused=False)
        await self._store.async_save(data)

    def _present(self, data: Mapping[str, Any]) -> Iterable[tuple[dict[str, Any], Any]]:
        """Yield each gateway that is set up, with the notes on it."""
        for gateway in self._manager.gateways():
            if (known := data["gateways"].get(gateway["entry_id"])) is not None:
                yield gateway, known

    async def async_info(self) -> dict[str, Any]:
        """Return what the page shows."""
        data = await self._async_load()
        found = [
            {
                "entry_id": gateway["entry_id"],
                "mark": deviation["mark"],
                **self._manager.masked(
                    {"name": deviation["name"], "changes": _changes(deviation)}
                ),
            }
            for gateway, known in self._present(data)
            for deviation in _deviations(known).values()
        ]
        found.sort(key=lambda device: device["name"].casefold())
        return {"enabled": data["enabled"], "found": found}

    async def async_confirm(self, entry_id: str, marks: Iterable[str]) -> None:
        """Take the deviations with these marks as wanted."""
        data = await self._async_load()
        known = data["gateways"].get(entry_id)
        found = _deviations(known) if known else {}
        by_mark = {deviation["mark"]: key for key, deviation in found.items()}
        if known is None or any(mark not in by_mark for mark in marks):
            raise JobError(
                tr("Something else was changed meanwhile. Please look again.")
            )
        for key in {by_mark[mark] for mark in marks}:
            different = found[key]["different"]
            for part, name in different:
                # The user has decided on another value than the page wrote.
                known["pending"].get(key, {}).get(part, {}).pop(name, None)
            now = known["seen"]["devices"].get(key)
            confirmed = known["confirmed"]["devices"].get(key)
            if now is None:
                del known["confirmed"]["devices"][key]
                known["pending"].pop(key, None)
            elif confirmed is None:
                known["confirmed"]["devices"][key] = copy.deepcopy(now)
            else:
                # Only what was shown: the rest can be missing at the moment.
                for part, name in different:
                    if (value := now["parts"][part].get(name)) is None:
                        del confirmed["parts"][part][name]
                    else:
                        confirmed["parts"][part][name] = value
                if (OWN, "name") in different:
                    confirmed["name"] = now["name"]
        # The page shows what is left. A notification would name too much now.
        known["told"] = sorted(d["mark"] for d in _deviations(known).values())
        persistent_notification.async_dismiss(self._hass, NOTIFICATION)
        await self._store.async_save(data)

    async def async_tell(self) -> None:
        """Send one notification if the deviations are not the same as in the last."""
        data = await self._async_load()
        if not data["enabled"]:
            return
        for entry_id in list(data["gateways"]):
            if self._hass.config_entries.async_get_entry(entry_id) is None:
                del data["gateways"][entry_id]
        present = {gateway["entry_id"] for gateway, _ in self._present(data)}
        fresh = False
        for entry_id, known in data["gateways"].items():
            # One that is switched off is not shown, and told again afterwards.
            marks = (
                sorted(found["mark"] for found in _deviations(known).values())
                if entry_id in present
                else []
            )
            fresh |= marks != known["told"]
            known["told"] = marks
        await self._store.async_save(data)
        # Nobody asked, so there is no language of a page.
        language = LANGUAGE.set(LANGUAGE.get())
        try:
            set_language(self._hass.config.language)
            found = (await self.async_info())["found"]
            if not found:
                persistent_notification.async_dismiss(self._hass, NOTIFICATION)
            elif fresh:
                persistent_notification.async_create(
                    self._hass,
                    self._message(found),
                    tr("OPUS: unexpected changes on the gateway"),
                    NOTIFICATION,
                )
        finally:
            LANGUAGE.reset(language)

    @staticmethod
    def _message(found: list[dict[str, Any]]) -> str:
        lines = [
            f"- **{_plain_text(device['name'])}**: "
            f"{_plain_text('; '.join(device['changes']))}"
            for device in found[:MAX_NAMED]
        ]
        if (more := len(found) - MAX_NAMED) > 0:
            lines.append(f"- {tr('and {number} more devices', number=more)}")
        intro = tr("This differs from the state you confirmed last:")
        link = tr(
            "Confirm it if you wanted it: [Opus GreenNet Bridge]({page})", page=PAGE
        )
        return "\n".join((intro, "", *lines, "", link))
