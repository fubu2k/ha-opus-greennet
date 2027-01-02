"""Warns if something was changed on a gateway that nobody has confirmed.

It uses what the nightly look of ``automatic.py`` reads, so it asks nothing itself
and needs no password. Per gateway it keeps two fingerprints, see ``fingerprint.py``:
the state the user has confirmed and the one seen last. Everything that differs
between them is a deviation, until the user confirms it or it is set back.

Values are only known as hashes, so a deviation names a setting but not its values.
"""

from __future__ import annotations

import asyncio
import copy
import logging
import re
from collections.abc import Iterable, Mapping
from dataclasses import replace
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.components import persistent_notification
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from ..const import DOMAIN
from ..page_log import device_text, safe_text
from ..stores import Store
from .errors import JobError
from .fingerprint import (
    OWN,
    Fingerprint,
    fingerprint,
    forget_no_room,
    hashed,
    merge,
)
from .gateway_restore import DevicePlan, part_of, unexpected_links
from .saved_device import SIDES, parameter_name
from .texts import LANGUAGE, set_language, tr

if TYPE_CHECKING:
    from .manager import BackupManager

_LOGGER = logging.getLogger(__name__)

NOTIFICATION = f"{DOMAIN}_deviations"
PAGE = "/opus-backup/backup"
# How many devices the notification names. The page shows all of them.
MAX_NAMED = 20
# By how much the clock of a gateway may be ahead.
CLOCK_AHEAD = timedelta(minutes=10)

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
        if part == OWN and (seen.get("found") or confirmed.get("found")):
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
    # The clock of the gateway can be ahead a little.
    if arrived or not time or _time(time) - _time(sent["time"]) > CLOCK_AHEAD:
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
            if part != OWN or not now.get("found")
            for name in list(pending.get(part, {}))
            if _arrived(pending, part, name, now)
        }
        settled = copy.deepcopy(now)
        settled["parts"] = {**copy.deepcopy(confirmed["parts"]), **settled["parts"]}
        if now.get("found"):
            settled["parts"][OWN] = confirmed["parts"][OWN]
            settled |= {key: confirmed.get(key) for key in ("name", "found")}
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
        values: Any = [[*d, now["parts"][d[0]].get(d[1])] for d in different if now]
        if before is None:
            # Confirming it covers all of it.
            values = now["parts"]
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


def _is_state(state: Any) -> bool:
    """Return whether a stored fingerprint can be compared."""
    return (
        isinstance(state, dict)
        and {"firmware", "complete", "devices"} <= state.keys()
        and isinstance(state["devices"], dict)
        and all(
            isinstance(device, dict)
            and isinstance(device.get("name"), str)
            and isinstance(device.get("unread"), list)
            and isinstance(device.get("times"), dict)
            and all(_is_time(time) for time in device["times"].values())
            and isinstance(device.get("parts"), dict)
            and OWN in device["parts"]
            and all(
                isinstance(values, dict)
                and all(isinstance(value, str) for value in values.values())
                for values in device["parts"].values()
            )
            for device in state["devices"].values()
        )
    )


def _is_time(value: Any) -> bool:
    try:
        return isinstance(value, str) and _time(value).tzinfo is not None
    except ValueError:
        return False


def _is_usable(known: Any) -> bool:
    """Return whether the stored notes on a gateway are complete."""
    return (
        isinstance(known, dict)
        and _is_state(known.get("confirmed"))
        and _is_state(known.get("seen"))
        and isinstance(known.get("told"), list)
        and isinstance(known.get("written"), dict)
        and all(_is_time(time) for time in known["written"].values())
        and isinstance(known.get("adopted"), dict)
        and all(_is_time(time) for time in known["adopted"].values())
        and isinstance(known.get("pending"), dict)
        and all(
            isinstance(sent, dict)
            and isinstance(sent.get("value"), str)
            and _is_time(sent.get("time"))
            for parts in known["pending"].values()
            for names in (parts.values() if isinstance(parts, dict) else [None])
            for sent in (names.values() if isinstance(names, dict) else [None])
        )
    )


class DeviationWarning:
    """The confirmed state of each gateway and what differs from it."""

    def __init__(self, manager: BackupManager) -> None:
        """Prepare the file; it is only written once this is switched on."""
        self._manager = manager
        self._hass = manager.hass
        # What was waited for before the present writing, by gateway and device.
        self._before_sending: dict[tuple[str, str], dict[str, Any]] = {}
        self._store: Store[dict[str, Any]] = Store(
            manager.hass, 1, f"{DOMAIN}.deviations", private=True
        )
        self._data: dict[str, Any] | None = None
        self._lock = asyncio.Lock()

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
                self._data = self._repaired(loaded)
        return self._data

    def _repaired(self, loaded: Any) -> dict[str, Any]:
        """Leave out what cannot be used: nothing else may stop because of it."""
        data = loaded if isinstance(loaded, dict) else {}
        gateways = data.get("gateways")
        usable = {}
        for entry_id, known in gateways.items() if isinstance(gateways, dict) else ():
            if isinstance(known, dict):
                # Files from before there was a guide for new devices lack it.
                known.setdefault("adopted", {})
            if _is_usable(known):
                forget_no_room(known["confirmed"])
                forget_no_room(known["seen"])
                usable[entry_id] = known
            else:
                _LOGGER.warning(
                    "The confirmed state of a gateway is damaged. The next one that "
                    "is seen counts as confirmed"
                )
        return {"enabled": data.get("enabled") is True, "gateways": usable}

    async def async_start(self) -> None:
        """Show again what is still open: a restart removes all notifications."""
        data = await self._async_load()
        if data["enabled"]:
            for known in data["gateways"].values():
                known["told"] = []
            await self.async_tell()

    async def async_set(self, enabled: bool) -> None:
        """Switch it on or off.

        What the gateways have stored right then counts as confirmed. For one that
        does not answer it is the last backup, else what is seen next.
        """
        # Switching off waits until switching on is done, else that would win.
        async with self._lock:
            data = await self._async_load()
            if data["enabled"] == enabled:
                return
            states = await self._async_states() if enabled else {}
            data["enabled"] = enabled
            data["gateways"] = {
                entry_id: self._known(self._without_ids(copy.deepcopy(state)))
                for entry_id, state in states.items()
            }
            if not enabled:
                persistent_notification.async_dismiss(self._hass, NOTIFICATION)
            await self._store.async_save(data)
        self._manager.async_state_changed()

    async def _async_states(self) -> dict[str, Fingerprint]:
        """Read the present states, but not while the page is writing."""
        manager = self._manager
        manager.raise_if_busy()
        job = manager.job
        states = await manager.automatic.async_states()
        if manager.job is not job:
            raise JobError(
                tr("Something else was changed meanwhile. Please look again.")
            )
        # The times of a blind that is being measured since then are raised.
        manager.raise_if_busy()
        return states

    def _without_ids(self, state: Fingerprint) -> Fingerprint:
        """Leave out a gateway in the list: its ID is a password.

        One that is not set up here cannot be told from a device, so a device without
        a name is called by the end of its ID only.
        """
        masked = self._manager.masked
        devices = {}
        for key, device in state["devices"].items():
            if masked(key) != key:
                continue
            name = masked(device["name"])
            devices[key] = {**device, "name": f"…{key[-4:]}" if name == key else name}
            if "settings" in device["parts"]:
                devices[key]["parts"] = {
                    **device["parts"],
                    "settings": {
                        name: value
                        for name, value in device["parts"]["settings"].items()
                        if masked(name) == name
                    },
                }
            for part in ("unread", "carried"):
                texts = device.get(part, [])
                devices[key][part] = [text for text in texts if masked(text) == text]
        state["devices"] = devices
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
            # When the page set up a device that was not confirmed so far.
            "adopted": {},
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
            if not now["devices"]:
                # Else every device would be new the next time.
                return
            merge(None, now)
            data["gateways"][entry_id] = self._known(now)
        else:
            # Another gateway can have been set up since.
            for state in ("confirmed", "seen"):
                self._without_ids(known[state])
            for notes in ("pending", "written", "adopted"):
                for key in [k for k in known[notes] if self._manager.masked(k) != k]:
                    del known[notes][key]
            for key, time in known["written"].items():
                if _time(time) >= started and key in known["seen"]["devices"]:
                    device = copy.deepcopy(known["seen"]["devices"][key])
                    now["devices"][key] = device
            settled = self._set_up(known, now, started)
            known["written"] = {}
            # What the gateway does not deliver right now stays as it was seen.
            held = merge(known["seen"], now).held
            for key, device in now["devices"].items():
                if "settings" in device["carried"]:
                    # Taken over as a whole, so with its gaps.
                    device["unread"] = known["seen"]["devices"][key]["unread"]
            known["seen"] = now
            for key in settled:
                known["confirmed"]["devices"][key] = copy.deepcopy(now["devices"][key])
            _settle(known)
            self._log_look(entry_id, known, held)
        await self._store.async_save(data)

    def _log_look(
        self, entry_id: str, known: Mapping[str, Any], held: Mapping[str, list[str]]
    ) -> None:
        """Write what differs, and what does not count, to the debug log."""
        if not _LOGGER.isEnabledFor(logging.DEBUG):
            return
        found = _deviations(known)
        _LOGGER.debug(
            "Unexpected changes: gateway entry %s has %d devices, %d with changes",
            entry_id,
            len(known["seen"]["devices"]),
            len(found),
        )
        lines = [
            (key, deviation["status"], [f"{p} {k}" for p, k in deviation["different"]])
            for key, deviation in found.items()
        ]
        lines += [
            (key, "not counted, no newer reading", names) for key, names in held.items()
        ]
        for key, status, names in lines:
            _LOGGER.debug(
                "Unexpected changes: device %s %s: %s",
                device_text(self._hass, key),
                status,
                safe_text(self._hass, ", ".join(names)) or "all of it",
            )

    @staticmethod
    def _set_up(
        known: dict[str, Any], now: Fingerprint, started: datetime
    ) -> list[str]:
        """Return the devices set up on the page that can be confirmed as a whole.

        The gateway reads in a new device for a while, so it is not complete before
        a look that began after everything the page has sent to it.
        """
        settled = []
        for key, time in list(known["adopted"].items()):
            times = (time, known["written"].get(key, time))
            device = now["devices"].get(key)
            if any(_time(sent) >= started for sent in times):
                if device and key not in known["seen"]["devices"]:
                    # Half set up: nothing to report and nothing to confirm.
                    del now["devices"][key]
            elif device is None:
                # Gone again. If it comes back, it was somebody else.
                if now["complete"]:
                    del known["adopted"][key]
            elif not device["found"]:
                del known["adopted"][key]
                settled.append(key)
        return settled

    async def async_set_up(
        self, entry_id: str, device_id: str, name: str | None
    ) -> None:
        """Note that the user has taken over or named a device on the page.

        ``name`` is the one the gateway has now, None if it did not take it. A device
        that is not confirmed yet is with all the next look finds. Of any other one
        it is only the name. A failure must not hide what became of the step itself.
        """
        try:
            await self._async_note_set_up(entry_id, device_id.upper(), name)
            await self.async_tell()
        except Exception:
            _LOGGER.exception("A device that was set up can be reported as a change")

    async def _async_note_set_up(
        self, entry_id: str, key: str, name: str | None
    ) -> None:
        data = await self._async_load()
        known = data["gateways"].get(entry_id)
        if known is None or self._manager.masked(key) != key:
            return
        confirmed = known["confirmed"]["devices"]
        seen = known["seen"]["devices"].get(key)
        time = dt_util.utcnow().isoformat()
        if key not in confirmed:
            known["adopted"][key] = time
            if seen is not None:
                confirmed[key] = copy.deepcopy(seen)
        if name is not None:
            known["written"][key] = time
            for state in (confirmed.get(key), seen):
                if state is not None:
                    state["parts"][OWN]["name"] = hashed(name)
                    state["name"] = self._manager.masked(name)
            known["pending"].get(key, {}).get(OWN, {}).pop("name", None)
        await self._store.async_save(data)

    async def async_repeater_set(
        self, entry_id: str, device_id: str, mode: str
    ) -> None:
        """Note the repeater mode the user has chosen on the page after a trial."""
        try:
            data = await self._async_load()
            if (known := data["gateways"].get(entry_id)) is None:
                return
            key = device_id.upper()
            time = dt_util.utcnow().isoformat()
            known["written"][key] = time
            for state in (known["confirmed"], known["seen"]):
                if (device := state["devices"].get(key)) is not None:
                    device["parts"]["repeater"] = {"": hashed(mode)}
                    device["times"]["repeater"] = time
            await self._store.async_save(data)
            await self.async_tell()
        except Exception:
            _LOGGER.exception("The repeater mode can be reported as a change")

    async def async_sending(
        self, entry_id: str | None, eurid: str, plan: DevicePlan
    ) -> None:
        """Note what is about to be sent, until ``async_written`` knows more.

        A restart can cut off the writing. What has arrived by then would be reported
        as a change nobody wanted.
        """
        key = plan.device_id.upper()
        self._before_sending.pop((entry_id or "", key), None)
        try:
            data = await self._async_load()
            if (known := data["gateways"].get(entry_id or "")) is None:
                return
            before = copy.deepcopy(known["pending"].get(key, {}))
            parts = {part_of(change) for change in plan.changes}
            unread = DevicePlan(plan.device_id, plan.label)
            await self._async_note(entry_id, eurid, replace(plan, sent=parts), unread)
            self._before_sending[(entry_id or "", key)] = before
        except Exception:
            _LOGGER.exception("What is written can be reported as a change")

    async def async_written(
        self, entry_id: str | None, eurid: str, plan: DevicePlan, after: DevicePlan
    ) -> None:
        """Note what the page has sent to a device: this is no deviation.

        A failure must not hide what became of the writing itself.
        """
        try:
            await self._async_note(entry_id, eurid, plan, after)
            # A report that is settled by this goes at once.
            await self.async_tell()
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
        waited = self._before_sending.pop(
            (entry_id or "", plan.device_id.upper()), None
        )
        if known is not None and waited is not None:
            # Now it is known what was sent, and what became of it.
            known["pending"][plan.device_id.upper()] = waited
            if not plan.sent:
                await self._store.async_save(data)
        present = plan.read.get("device")
        if known is None or present is None or not plan.sent:
            return
        key = plan.device_id.upper()
        time = dt_util.utcnow().isoformat()
        known["written"][key] = time

        def state_of(device: Any, radio: Mapping[str, Any]) -> Device:
            backup = {"devices": [device], "radio_reads": {key: radio}, "eurid": eurid}
            state: Device = fingerprint(backup, {})["devices"][key]
            return state

        parameters = [{"key": k, "value": v} for k, v in plan.parameters.items()]
        sent = state_of(
            {
                **present,
                "friendlyId": plan.name,
                "configuration": {"parameters": parameters},
                "linkTables": plan.tables or {},
            },
            {},
        )["parts"]
        before = state_of({**present, "linkTables": plan.links or {}}, {})["parts"]
        read = dict(after.read)
        device = read.pop("device", None)
        there_now = state_of(device, read) if device else {"parts": {}, "unread": []}
        after_parts = there_now["parts"]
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
            # Then ``after`` does not say what was refused.
            refused = refused or bool(after.errors and now != value)
            for state in states:
                if state is None or now is None:
                    continue
                if state is confirmed and (refused or now == old):
                    continue
                if part not in state["parts"]:
                    # Not known so far, so there is nothing to compare the rest with.
                    state["parts"][part] = dict(after_parts[part])
                    if part == "settings":
                        state["unread"] = list(there_now["unread"])
                state["parts"][part][name] = (
                    value if state is confirmed and foreign else now
                )
                if part != OWN:
                    # What the gateway still has from before is older than this.
                    state["times"][part] = time
                elif name == "name":
                    state["name"] = self._manager.masked(plan.name)
            known["pending"].get(key, {}).get(part, {}).pop(name, None)

        wrong = after.changes | after.manual
        # One that is being read in is listed without its name.
        named = bool(device) and device.get("operable") is not False
        if "name" in plan.sent and plan.name is not None:
            note(OWN, "name", answered=named, refused="name" in wrong)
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
        _LOGGER.debug(
            "Unexpected changes: the page wrote to %s, sent=%s, waits for %d values",
            device_text(self._hass, key),
            sorted(plan.sent),
            sum(len(names) for names in known["pending"].get(key, {}).values()),
        )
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
        self._manager.async_state_changed()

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
            _LOGGER.debug(
                "Unexpected changes: %d devices to confirm, notification %s",
                len(found),
                "sent" if found and fresh else "not sent",
            )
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
