"""Findings of the system check a person called fine for them.

Only findings that are worth a look can be accepted, never a fault. What was
accepted is kept with its values, so a finding comes back once it says
something else: another wall switch, a clearly weaker reception, a new silence.
Everything is kept in Home Assistant only.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterable, Mapping
from typing import Any, Final

import probatio as vol
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store
from homeassistant.util.hass_dict import HassKey

from ..const import DOMAIN, SETTING_CONSTRAINTS
from ..coordinator import OpusGreenNetCoordinator
from ..page_log import logged_async
from .checks import CLOCK_TOLERANCE, parse_time

COMMAND_ACCEPT = f"{DOMAIN}/system_check/accept"
STORE_KEY = f"{DOMAIN}.accepted_findings"
STORE_VERSION = 1
# One change at a time, so none is lost.
DATA_LOCK: HassKey[asyncio.Lock] = HassKey(f"{DOMAIN}_accepted_findings_lock")
RECEPTION: Final = "reception_weak"
SILENT: Final = "silent"
# Left out on purpose: a low battery and what a device reports itself. Nothing
# in them would tell a later case from the accepted one.
ACCEPTABLE: Final = frozenset(
    {
        RECEPTION,
        SILENT,
        "link_deleted",
        "link_unknown",
        *(name for name, _, _ in SETTING_CONSTRAINTS),
    }
)
# So much less is a weaker reception: between two medians, and if one of the values
# is a single telegram. Those differ by up to 10 dB without any change.
WEAKER_BY_DB: Final = 5
WEAKER_BY_DB_SINGLE: Final = 11
LINKS: Final = frozenset({"link_deleted", "link_unknown"})
MAX_FINDINGS: Final = 100
MAX_VALUES: Final = 5
MAX_TEXT: Final = 64

type AcceptedFinding = dict[str, object]
type AcceptedFindings = dict[str, list[AcceptedFinding]]

_VALUE = vol.Any(None, int, float, vol.All(str, vol.Length(max=MAX_TEXT)))
_FINDING = vol.Schema(
    {
        vol.Required("code"): vol.In(ACCEPTABLE),
        vol.Required("values"): vol.All(
            {vol.All(str, vol.Length(max=MAX_TEXT)): _VALUE},
            vol.Length(max=MAX_VALUES),
        ),
    }
)
_FINDINGS = vol.All([_FINDING], vol.Length(max=MAX_FINDINGS))


def signal_accepted(entry_id: str) -> str:
    """Return the dispatcher signal sent after something was ticked off or back."""
    return f"{DOMAIN}_accepted_findings_{entry_id}"


def store(hass: HomeAssistant, entry_id: str) -> Store[AcceptedFindings]:
    """Return where the accepted findings of a gateway are saved.

    The file is not named after the gateway's ID: that is its factory password
    and Home Assistant logs the name of a file it cannot write.
    """
    return Store(hass, STORE_VERSION, f"{STORE_KEY}.{entry_id}")


def valid_accepted(value: object) -> AcceptedFindings:
    """Return the usable part of what was saved; a file can hold anything."""
    accepted: AcceptedFindings = {}
    for device_id, findings in (value if isinstance(value, dict) else {}).items():
        try:
            checked = _FINDINGS(findings)
        except vol.Invalid:
            continue
        if isinstance(device_id, str) and checked:
            accepted[device_id.upper()] = checked
    return accepted


def is_accepted(
    finding: Mapping[str, object], accepted: Iterable[AcceptedFinding]
) -> bool:
    """Return whether the finding still says what was accepted."""
    return any(_same(finding, known) for known in accepted)


def _same(finding: Mapping[str, object], known: AcceptedFinding) -> bool:
    if _subject(finding) != _subject(known):
        return False
    now, then = finding["values"], known["values"]
    if not isinstance(now, Mapping) or not isinstance(then, Mapping):
        return False
    if known["code"] == RECEPTION:
        typical = now.get("typical") is True and then.get("typical") is True
        margin = WEAKER_BY_DB if typical else WEAKER_BY_DB_SINGLE
        strength, before = now.get("dbm"), then.get("dbm")
        return (
            isinstance(strength, (int, float))
            and isinstance(before, (int, float))
            and strength > before - margin
        )
    if known["code"] == SILENT:
        # The days go on. The same silence began at the same time, but the clocks
        # of gateway and Home Assistant can both have noted it.
        began, noted = parse_time(now.get("since")), parse_time(then.get("since"))
        return (
            began is not None and noted is not None and began <= noted + CLOCK_TOLERANCE
        )
    if known["code"] in LINKS:
        # A deleted device becomes an unknown one once Home Assistant forgets it.
        # The other way round it was learned in and deleted since: that is news.
        return finding["code"] == known["code"] or finding["code"] == "link_unknown"
    return bool(now == then)


def _subject(finding: Mapping[str, object]) -> object:
    """Return what a finding is about; a later one replaces the accepted one."""
    code, values = finding["code"], finding["values"]
    if code in LINKS and isinstance(values, Mapping):
        # Only the end of an address is ever shown or kept: a whole one can be the
        # ID of another gateway, which is its password.
        return ("link", values.get("id_end"))
    return code


def merged(
    before: Iterable[AcceptedFinding], new: list[AcceptedFinding]
) -> list[AcceptedFinding]:
    """Add newly accepted findings; the newest say of a subject counts.

    What does not show at the moment stays accepted: a reception near the limit
    comes and goes. What still counts as accepted keeps its old values, or each
    tick would move the line a little further.
    """
    known = list(before)
    new = [finding for finding in new if not is_accepted(finding, known)]
    subjects = {_subject(finding) for finding in new}
    kept = [finding for finding in before if _subject(finding) not in subjects]
    return [*kept, *new][-MAX_FINDINGS:]


async def async_load_accepted(hass: HomeAssistant, entry: ConfigEntry[Any]) -> None:
    """Load the accepted findings of a gateway. Until then none can be added."""
    coordinator: OpusGreenNetCoordinator = entry.runtime_data.coordinator
    # Not in the middle of a change that an earlier load of the entry began.
    async with hass.data.setdefault(DATA_LOCK, asyncio.Lock()):
        stored = await store(hass, entry.entry_id).async_load()
        coordinator.accepted_findings = valid_accepted(stored)


async def async_remove_accepted(hass: HomeAssistant, entry_id: str) -> None:
    """Delete what was accepted for a gateway that is removed."""
    async with hass.data.setdefault(DATA_LOCK, asyncio.Lock()):
        await store(hass, entry_id).async_remove()


async def async_set_accepted(
    hass: HomeAssistant,
    entry_id: str,
    device_id: str,
    findings: list[AcceptedFinding],
    coordinator: OpusGreenNetCoordinator | None = None,
) -> bool:
    """Accept findings of a device; an empty list takes all of them back.

    Returns whether it is saved.
    """
    disk = store(hass, entry_id)
    async with hass.data.setdefault(DATA_LOCK, asyncio.Lock()):
        try:
            accepted = (
                valid_accepted(await disk.async_load())
                if coordinator is None or coordinator.accepted_findings is None
                else dict(coordinator.accepted_findings)
            )
            before = accepted.pop(device_id.upper(), [])
            after = merged(before, findings) if findings else []
            if after:
                accepted[device_id.upper()] = after
            if before == after:
                return True
            await disk.async_save(accepted)
            # Home Assistant only logs it when a file cannot be written.
            if await store(hass, entry_id).async_load() != accepted:
                return False
        except OSError, HomeAssistantError, NotImplementedError:
            # The last one: a file of a newer version, after a downgrade.
            return False
        if coordinator is not None:
            coordinator.accepted_findings = accepted
    async_dispatcher_send(hass, signal_accepted(entry_id))
    return True


@callback
def async_register_accept(hass: HomeAssistant) -> None:
    """Register the command that accepts findings or takes that back."""
    # Only importable where the websocket API is installed.
    from homeassistant.components import websocket_api

    @websocket_api.require_admin
    @websocket_api.websocket_command(
        {
            vol.Required("type"): COMMAND_ACCEPT,
            vol.Required("entry_id"): str,
            vol.Required("device_id"): str,
            # What the page showed, so nothing newer is accepted unseen.
            vol.Required("findings"): _FINDINGS,
        }
    )
    @websocket_api.async_response
    @logged_async
    async def accept(
        hass: HomeAssistant,
        connection: websocket_api.ActiveConnection,
        msg: dict[str, Any],
    ) -> None:
        """Accept these findings of a device; an empty list takes all back."""
        entry = hass.config_entries.async_get_entry(msg["entry_id"])
        if (
            entry is None
            or entry.domain != DOMAIN
            or entry.state is not ConfigEntryState.LOADED
            or entry.runtime_data.coordinator.accepted_findings is None
        ):
            connection.send_error(msg["id"], "not_loaded", "The gateway is not ready")
            return
        coordinator: OpusGreenNetCoordinator = entry.runtime_data.coordinator
        if coordinator.get_device(msg["device_id"]) is None:
            connection.send_error(
                msg["id"], websocket_api.const.ERR_NOT_FOUND, "Unknown device"
            )
            return
        if not await async_set_accepted(
            hass, entry.entry_id, msg["device_id"], msg["findings"], coordinator
        ):
            connection.send_error(msg["id"], "save_failed", "It could not be saved")
            return
        connection.send_result(msg["id"])

    websocket_api.async_register_command(hass, accept)
