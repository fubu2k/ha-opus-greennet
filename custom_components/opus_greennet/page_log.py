"""What the page in the sidebar writes to the debug log.

Every command of the page is logged with what was asked, how it ended and how
long it took, and errors in the browser are sent here as well. All of it is only
written while debug logging is on.

Logs are posted in public issues. Therefore values are only written for fields
that are known to be harmless; of all others the log shows that they were there
and how long they were. IDs of gateways, which can be passwords, never appear, and
of an address that is none of our devices only the last characters stay.
"""

from __future__ import annotations

import ipaddress
import logging
import re
import sys
from collections.abc import Awaitable, Callable, Mapping
from contextlib import suppress
from functools import wraps
from time import monotonic
from typing import TYPE_CHECKING, Any, Final, cast

import probatio as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError

from .api import OpusApiError
from .const import CONF_EAG_ID, DOMAIN, log_eurid, log_text
from .coordinator import OpusGreenNetCoordinator, mask_gateway_identifiers

if TYPE_CHECKING:
    from homeassistant.components.websocket_api import ActiveConnection

_LOGGER = logging.getLogger(__name__)

COMMAND = f"{DOMAIN}/page_log"
LONGEST_TEXT: Final = 300
MOST_ITEMS: Final = 10
MOST_CAUSES: Final = 4

# Fields with a value of the integration itself, never with a text of the user.
PLAIN_FIELDS: Final = frozenset(
    {
        "action",
        "at",
        "backup_id",
        "checked_at",
        "direction",
        "entry_id",
        "entry_ids",
        "firmware",
        "floor_id",
        "ha_version",
        "image_id",
        "language",
        "outcome",
        "position",
        "reason",
        "rocker",
        "roles",
        "settings",
        "skip",
        "state",
        "step",
        "template_id",
    }
)
# Fields with the ID of a device, or several.
DEVICE_FIELDS: Final = frozenset(
    {
        "address",
        "device",
        "device_id",
        "device_ids",
        "devices",
        "replacement",
        "sender",
        "source",
        "targets",
        "tune",
        "watched",
    }
)
SECRET_PARTS: Final = (
    "password",
    "passphrase",
    "secret",
    "token",
    "code",
    "pin",
    "key",
)

# An EnOcean address, also as it is printed on a label. The date in the name of a
# backup looks the same.
_ADDRESS = re.compile(
    r"(?:(?<![0-9A-Za-z])|(?<=0x))(?!20\d{6}-\d{6}(?!\d))"
    r"[0-9A-F]{2}([:-]?)[0-9A-F]{2}\1[0-9A-F]{2}\1[0-9A-F]{2}(?![0-9A-Za-z])",
    re.IGNORECASE,
)
# "opus-start-panel.js:12:5", without the address of Home Assistant before it.
_PLACE = re.compile(r"[\w.-]{1,60}\.js(?::\d{1,7}){0,2}")
_ORIGIN = re.compile(r"\bhttps?://[^/\s]+", re.IGNORECASE)
# Also of a gateway that is only in a backup.
_IP_ADDRESS = re.compile(r"(?<![\d.])\d{1,3}(?:\.\d{1,3}){3}(?![\d.])")
_NAME = re.compile(r"\w{1,40}")

type Handler = Callable[[HomeAssistant, ActiveConnection, dict[str, Any]], None]
type AsyncHandler = Callable[
    [HomeAssistant, ActiveConnection, dict[str, Any]], Awaitable[None]
]


def _known(hass: HomeAssistant) -> tuple[set[str], set[str], set[str]]:
    """Return the IDs and the hosts of the gateways, and our devices."""
    gateways: set[str] = set()
    hosts: set[str] = set()
    devices: set[str] = set()
    for entry in hass.config_entries.async_entries(DOMAIN):
        # A gateway that was found and ignored only has the second one.
        ids = [entry.data.get(CONF_EAG_ID), entry.unique_id]
        hosts.add(str(entry.data.get(CONF_HOST) or ""))
        if entry.state is ConfigEntryState.LOADED:
            coordinator: OpusGreenNetCoordinator = entry.runtime_data.coordinator
            hosts.update(str(each) for each in coordinator.gateway_address[1:] if each)
            ids += [coordinator.eag_id, coordinator.gateway_info.get("serialNumber")]
            devices.update(key.upper() for key in coordinator.devices)
        gateways.update(each.upper() for each in ids if isinstance(each, str) and each)
    return gateways, hosts - {""}, devices - gateways


def _without_private(match: re.Match[str]) -> str:
    """Hide an address of the home network; a version number looks like others."""
    with suppress(ValueError):
        if ipaddress.ip_address(match[0]).is_private:
            return "<address>"
    return match[0]


def safe_text(hass: HomeAssistant, value: object) -> str:
    """Return a text for the log: one line, not too long, without IDs of gateways."""
    gateways, hosts, devices = _known(hass)

    def shortened(match: re.Match[str]) -> str:
        found = re.sub("[:-]", "", match[0])
        return match[0] if found.upper() in devices else log_eurid(found)

    text = mask_gateway_identifiers(str(value), *gateways)
    # The longest first, as one can be the beginning of another.
    for host in sorted(hosts, key=len, reverse=True):
        # A name such as "gateway" is an everyday word unless a port follows.
        end = r"(?![\w-])" if {".", ":"} & set(host) else r"(?=:\d)"
        text = re.sub(
            rf"(?<![\w.-]){re.escape(host)}{end}",
            "<gateway-address>",
            text,
            flags=re.IGNORECASE,
        )
    text = _IP_ADDRESS.sub(_without_private, text)
    text = _ADDRESS.sub(shortened, text)
    # Cut last, or the rest of an ID would not be recognised.
    if len(text) > LONGEST_TEXT:
        text = f"{text[:LONGEST_TEXT]}…"
    return log_text(text)


def device_text(hass: HomeAssistant, value: object) -> str:
    """Return the ID of a device for the log, in full only for our own devices."""
    gateways, _, devices = _known(hass)
    text = str(value)
    if text.upper() in gateways:
        return "<gateway-id>"
    return log_text(text if text.upper() in devices else log_eurid(text))


def _value(hass: HomeAssistant, name: str, value: object) -> str:
    """Return one field for the log, or only what kind of value it has."""
    if value is None:
        return "none"
    if any(part in name.lower() for part in SECRET_PARTS):
        return "<hidden>"
    if isinstance(value, bool | int | float):
        return str(value)
    if name in PLAIN_FIELDS or name in DEVICE_FIELDS:
        show = device_text if name in DEVICE_FIELDS else safe_text
        if isinstance(value, str):
            return show(hass, value)
        if isinstance(value, list) and all(isinstance(each, str) for each in value):
            shown = [show(hass, each) for each in value[:MOST_ITEMS]]
            more = [f"and {len(value) - MOST_ITEMS} more"] * (len(value) > MOST_ITEMS)
            return f"[{', '.join(shown + more)}]"
    if isinstance(value, str):
        return f"<{len(value)} characters>"
    if isinstance(value, list | tuple | Mapping):
        return f"<{len(value)} items>"
    return f"<{type(value).__name__}>"


def describe(hass: HomeAssistant, fields: Mapping[str, Any]) -> str:
    """Return the fields of a message or an answer for the log."""
    parts = []
    for name, value in fields.items():
        if (
            name == "gateways"
            and isinstance(value, list)
            and all(isinstance(each, Mapping) for each in value)
        ):
            text = ", ".join(f"({describe(hass, each)})" for each in value)
            parts.append(f"gateways=[{text}]")
        else:
            parts.append(f"{log_text(name)}={_value(hass, name, value)}")
    return " ".join(parts)


def error_text(hass: HomeAssistant, err: BaseException | None) -> str:
    """Return an error and what caused it for the log.

    The text of an unexpected error can quote what was read, such as a file, so
    only its type is told.
    """
    parts: list[str] = []
    while err is not None and len(parts) < MOST_CAUSES:
        name = type(err).__name__
        if isinstance(err, HomeAssistantError | OpusApiError | OSError):
            name = f"{name}: {safe_text(hass, err)}"
        parts.append(name)
        err = err.__cause__
    return " <- ".join(parts)


class _Answers:
    """Stands in for the connection and logs how a command ends."""

    def __init__(
        self, hass: HomeAssistant, connection: ActiveConnection, command: str
    ) -> None:
        self._hass = hass
        self._connection = connection
        self._command = command
        self._started = monotonic()

    def __getattr__(self, name: str) -> Any:
        return getattr(self._connection, name)

    @property
    def duration(self) -> int:
        """Return how many milliseconds the command took so far."""
        return round((monotonic() - self._started) * 1000)

    def send_result(self, msg_id: int, result: Any | None = None) -> None:
        """Log what kind of answer there is, then send it."""
        _LOGGER.debug(
            "%s done duration_ms=%d %s",
            self._command,
            self.duration,
            describe(self._hass, result) if isinstance(result, Mapping) else "",
        )
        self._connection.send_result(msg_id, result)

    def send_error(
        self, msg_id: int, code: str, message: str, *args: Any, **kwargs: Any
    ) -> None:
        """Log the error with what caused it, then send it."""
        _LOGGER.debug(
            "%s refused duration_ms=%d code=%s message=%s cause=%s",
            self._command,
            self.duration,
            log_text(code),
            safe_text(self._hass, message),
            # The commands send an error while they handle the exception.
            error_text(self._hass, sys.exception()) or "none",
        )
        self._connection.send_error(msg_id, code, message, *args, **kwargs)

    def failed(self, err: Exception) -> None:
        """Log an error the command did not expect."""
        _LOGGER.debug(
            "%s failed duration_ms=%d cause=%s",
            self._command,
            self.duration,
            error_text(self._hass, err),
        )


def _begin(
    hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
) -> _Answers:
    # The number tells apart commands that run at the same time.
    command = f"OPUS page command {log_text(msg['type'])} #{msg['id']}"
    fields = {name: msg[name] for name in msg if name not in ("id", "type")}
    _LOGGER.debug("%s asked %s", command, describe(hass, fields))
    return _Answers(hass, connection, command)


def logged(handler: Handler) -> Handler:
    """Log a command of the page; goes right above a handler with ``callback``."""

    @wraps(handler)
    def handle(
        hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
    ) -> None:
        if not _LOGGER.isEnabledFor(logging.DEBUG):
            handler(hass, connection, msg)
            return
        answers = _begin(hass, connection, msg)
        try:
            handler(hass, cast("ActiveConnection", answers), msg)
        except Exception as err:
            answers.failed(err)
            raise

    return handle


def logged_async(handler: AsyncHandler) -> AsyncHandler:
    """Log a command of the page; goes right above an ``async`` handler."""

    @wraps(handler)
    async def handle(
        hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
    ) -> None:
        if not _LOGGER.isEnabledFor(logging.DEBUG):
            await handler(hass, connection, msg)
            return
        answers = _begin(hass, connection, msg)
        try:
            await handler(hass, cast("ActiveConnection", answers), msg)
        except Exception as err:
            answers.failed(err)
            raise

    return handle


@callback
def async_register_page_log(hass: HomeAssistant) -> None:
    """Register the command that takes errors from the browser."""
    # Only importable where the websocket API is installed.
    from homeassistant.components import websocket_api

    @websocket_api.require_admin
    @websocket_api.websocket_command(
        {
            vol.Required("type"): COMMAND,
            # Checked below: Home Assistant logs what a schema refuses.
            vol.Optional("page"): object,
            vol.Optional("kind"): object,
            vol.Optional("name"): object,
            vol.Optional("message"): object,
            vol.Optional("places"): object,
            vol.Optional("browser"): object,
        }
    )
    @callback
    def page_log(
        hass: HomeAssistant,
        connection: ActiveConnection,
        msg: dict[str, Any],
    ) -> None:
        """Write an error in the browser to the debug log."""
        if _LOGGER.isEnabledFor(logging.DEBUG):
            _log_browser_error(hass, msg)
        connection.send_result(msg["id"])

    websocket_api.async_register_command(hass, page_log)


def _log_browser_error(hass: HomeAssistant, msg: dict[str, Any]) -> None:
    def text(key: str) -> str:
        value = msg.get(key)
        # Far more than is shown, but no endless work.
        if not isinstance(value, str):
            return ""
        # The address of Home Assistant is nobody's business.
        return safe_text(hass, _ORIGIN.sub("<home-assistant>", value[:4000]))

    name = text("name")
    places = msg.get("places")
    _LOGGER.debug(
        "OPUS page error in the browser: page=%s kind=%s %s: %s at=%s browser=%s",
        text("page"),
        text("kind"),
        name if _NAME.fullmatch(name) else "Error",
        # It quotes what could not be read, such as a file with keys.
        "<hidden>" if name == "SyntaxError" else text("message"),
        " < ".join(
            place
            for place in (places if isinstance(places, list) else [])[:MOST_ITEMS]
            if isinstance(place, str) and _PLACE.fullmatch(place)
        ),
        text("browser"),
    )
