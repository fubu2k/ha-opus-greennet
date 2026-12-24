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
from typing import TYPE_CHECKING, Any

from homeassistant.components import persistent_notification
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store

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
type Allowed = dict[str, dict[str, list[str]]]


def _different(confirmed: Device, seen: Device) -> list[tuple[str, str]]:
    """Return part and key of each value that is another one now.

    What one of the two does not know says nothing: a part the gateway did not
    list, or a setting it listed without a value.
    """
    unknown = {*confirmed["unread"], *seen["unread"]}
    found = []
    for part, values in seen["parts"].items():
        if (old := confirmed["parts"].get(part)) is None:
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


def _accept(allowed: Allowed, part: str, key: str, value: str | None) -> bool:
    """Return whether the page wrote this value, and forget the ones before it.

    Later ones stay: the gateway can still show an older state of the device.
    """
    values = allowed.get(part, {}).get(key, [])
    if value not in values:
        return False
    del values[: values.index(value) + 1]
    return True


def _settle(known: dict[str, Any]) -> None:
    """Take over into the confirmed state all that needs no confirmation."""
    seen = known["seen"]["devices"]
    for key, confirmed in known["confirmed"]["devices"].items():
        if (now := seen.get(key)) is None:
            continue
        allowed: Allowed = known["allowed"].get(key, {})
        for part, values in now["parts"].items():
            for name, value in values.items():
                if confirmed["parts"].get(part, {}).get(name) == value:
                    _accept(allowed, part, name, value)
        settled = copy.deepcopy(now)
        settled["parts"] = {**confirmed["parts"], **settled["parts"]}
        for part, name in _different(confirmed, now):
            if _accept(allowed, part, name, now["parts"][part].get(name)):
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
            entry_id: self._known(copy.deepcopy(state))
            for entry_id, state in (states or {}).items()
            if enabled
        }
        if not enabled:
            persistent_notification.async_dismiss(self._hass, NOTIFICATION)
        await self._store.async_save(data)

    @staticmethod
    def _known(state: Fingerprint) -> dict[str, Any]:
        """Return the notes on a gateway whose present state is confirmed."""
        return {
            "confirmed": state,
            "seen": copy.deepcopy(state),
            # What the page wrote since, by device, part and key.
            "allowed": {},
            # The marks of what the user was told about.
            "told": [],
        }

    async def async_look(self, entry_id: str, now: Fingerprint) -> None:
        """Compare what was read from a gateway; the user is told separately."""
        data = await self._async_load()
        if not data["enabled"]:
            return
        if (known := data["gateways"].get(entry_id)) is None:
            merge(None, now)
            data["gateways"][entry_id] = self._known(now)
        else:
            # What the gateway does not deliver right now stays as it was seen.
            merge(known["seen"], now)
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
        """Remember what was sent, and accept it if it was seen already.

        Both what was sent and what was read back count, as a device can round a
        value. A value that was refused or a link from elsewhere does not.
        """
        data = await self._async_load()
        known = data["gateways"].get(entry_id or "")
        present = plan.read.get("device")
        if known is None or present is None or not plan.sent:
            return
        keys = {
            OWN: ["name"] if plan.name is not None and "name" in plan.sent else [],
            "settings": list(plan.parameters) if "settings" in plan.sent else [],
        }
        tables = (plan.tables or {}) if "links" in plan.sent else {}
        keys |= {side: [""] for side in SIDES if side in tables}
        sent = {
            **present,
            "friendlyId": plan.name,
            "configuration": {
                "parameters": [
                    {"key": key, "value": value}
                    for key, value in plan.parameters.items()
                ]
            },
            "linkTables": tables,
        }
        states: list[tuple[dict[str, Any], dict[str, Any], set[tuple[str, str]]]] = [
            (sent, {}, set())
        ]
        if read := after.read.get("device"):
            radio = {k: v for k, v in after.read.items() if k != "device"}
            other = {
                ("settings", name)
                for name in plan.parameters
                if f"parameter {name}" in after.changes | after.manual
            }
            if unexpected_links(plan, after):
                other |= {(side, "") for side in SIDES}
            states.append((read, radio, other))
        key = plan.device_id.upper()
        allowed: Allowed = known["allowed"].setdefault(key, {})
        for device, radio, other in states:
            backup = {"devices": [device], "radio_reads": {key: radio}, "eurid": eurid}
            parts = fingerprint(backup, {})["devices"][key]["parts"]
            for part, names in keys.items():
                for name in names:
                    if (part, name) in other:
                        continue
                    if (value := parts.get(part, {}).get(name)) is not None:
                        values = allowed.setdefault(part, {}).setdefault(name, [])
                        if value in values:
                            values.remove(value)
                        values.append(value)
        _settle(known)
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
            for part, name in found[key]["different"]:
                # The user has decided on another value than the page wrote.
                known["allowed"].get(key, {}).get(part, {}).pop(name, None)
            if (now := known["seen"]["devices"].get(key)) is None:
                del known["confirmed"]["devices"][key]
                known["allowed"].pop(key, None)
            else:
                known["confirmed"]["devices"][key] = copy.deepcopy(now)
        # The page shows what is left. A notification would name too much now.
        persistent_notification.async_dismiss(self._hass, NOTIFICATION)
        await self._store.async_save(data)

    async def async_tell(self) -> None:
        """Send one notification if there is a deviation that was not in the last."""
        data = await self._async_load()
        if not data["enabled"]:
            return
        for entry_id in list(data["gateways"]):
            if self._hass.config_entries.async_get_entry(entry_id) is None:
                del data["gateways"][entry_id]
        fresh = False
        for _, known in self._present(data):
            marks = [found["mark"] for found in _deviations(known).values()]
            fresh |= any(mark not in known["told"] for mark in marks)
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
