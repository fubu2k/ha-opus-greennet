"""Put the support package together.

``collect.py`` gathers the content, ``layout.py`` puts it into words. IDs of
gateways are masked in the last step, wherever they are: on older gateways the ID
is the password.

The report has two forms with the same content: sections with finished texts for
the page and the printout, and ``data`` with codes and values for a developer.
"""

from __future__ import annotations

import ipaddress
import logging
from collections.abc import Callable, Sequence
from contextlib import suppress
from typing import TYPE_CHECKING, Any, Final

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST
from homeassistant.const import __version__ as ha_version
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration
from homeassistant.util import dt as dt_util

from ..config_backup.emergency_sheet import file_name, gateway_secrets, masked_texts
from ..config_backup.texts import LANGUAGE, set_language, when_text
from ..const import DOMAIN
from ..coordinator import OpusGreenNetCoordinator, mask_gateway_identifiers
from ..system_check import async_check_gateway
from .collect import (
    async_affected,
    device_links,
    device_rows,
    gateway_data,
    gateway_ids,
    request_results,
    short,
)
from .layout import overview, technical
from .texts import say

if TYPE_CHECKING:
    from .. import OpusGreenNetConfigEntry

_LOGGER = logging.getLogger(__name__)

FORMAT: Final = "opus-greennet-support-package"
FORMAT_VERSION: Final = 1
# Each of them is read from the gateway and fills a page.
MOST_AFFECTED: Final = 5
LONGEST_PROBLEM: Final = 2000
LONGEST_CONTACT: Final = 200
MOST_OF_AN_ID: Final = 5
# Whether the device works without the gateway: if not, it is not the gateway.
BY_HAND: Final = frozenset({"yes", "sometimes", "no", "untested"})


async def async_support_package(
    hass: HomeAssistant,
    entry: OpusGreenNetConfigEntry,
    *,
    language: str | None,
    device_ids: Sequence[str],
    problem: str,
    since: str,
    by_hand: str,
    tried: str,
    contact: str,
) -> dict[str, Any]:
    """Return the report about one gateway, whether it answers or not."""
    set_language(language)
    created = dt_util.utcnow().isoformat()
    check = await async_check_gateway(hass, entry)
    coordinator = (
        entry.runtime_data.coordinator
        if entry.state is ConfigEntryState.LOADED
        else None
    )
    integration = await async_get_integration(hass, DOMAIN)
    secrets = _secrets(hass, coordinator)
    mask = _mask(entry, coordinator, secrets)

    def written(text: str, longest: int) -> str:
        return _written(text, longest, mask, secrets)

    data: dict[str, Any] = {
        "format": FORMAT,
        "format_version": FORMAT_VERSION,
        "created": created,
        "problem": written(problem, LONGEST_PROBLEM),
        "since": short(written(since, LONGEST_CONTACT), LONGEST_CONTACT),
        "by_hand": by_hand if by_hand in BY_HAND else "",
        "tried": written(tried, LONGEST_PROBLEM),
        "contact": short(written(contact, LONGEST_CONTACT), LONGEST_CONTACT),
        "home_assistant": ha_version,
        "integration": str(integration.version),
        "gateway": gateway_data(entry, coordinator, check),
        "devices": device_rows(hass, entry, coordinator, check),
        "requests": request_results(coordinator),
    }
    rows = {row["device_id"]: row for row in data["devices"]}
    data["links"] = device_links(hass, entry, rows)
    # Whatever else is asked for is none of the devices listed here.
    wanted = [key for key in dict.fromkeys(device_ids) if key in rows][:MOST_AFFECTED]
    # A gateway that did not give its list is not asked device by device.
    ask = check["reason"] is None
    data["affected"] = []
    for key in wanted:
        if coordinator is None:
            break
        one, ask = await async_affected(hass, entry, coordinator, rows[key], ask=ask)
        data["affected"].append(one)
    _LOGGER.debug(
        "Support package: reason=%s devices=%d links=%d requests=%d affected=%d of %d",
        check["reason"],
        len(data["devices"]),
        len(data["links"]),
        len(data["requests"]),
        len(data["affected"]),
        len(device_ids),
    )
    # Before the name is made: it has no dots in which an address could be found.
    title = _mask(entry, coordinator, [])(entry.title)
    report = {
        "language": LANGUAGE.get(),
        "name": file_name(created, title, say("file"), secrets),
        "title": say("title"),
        "page_line": say("page_line", date=when_text(created)),
        "parts": [
            {"title": say("part_overview"), "sections": overview(data)},
            {"title": say("part_technical"), "sections": technical(data)},
        ],
        "footer": say("footer"),
        "data": data,
    }
    masked: dict[str, Any] = masked_texts(report, mask)
    return masked


def _written(
    text: str, longest: int, mask: Callable[[Any], Any], secrets: list[str]
) -> str:
    """Return what the user wrote, cut without leaving a part of an ID.

    The page cuts a text that is pasted as well, so an ID can end in the middle.
    """
    # The page counts as JavaScript does, where some characters count twice.
    full = len(text.encode("utf-16-le")) // 2 >= longest
    masked: str = mask(text.strip())
    cut = masked[:longest].rstrip()
    full = full or len(masked) > longest
    folded = cut.casefold()
    # In a text that was not cut, a few characters at its end can be anything,
    # such as the end of a phone number; most of an ID is not left there.
    least = 1 if full else MOST_OF_AN_ID
    left = max(
        (
            length
            for secret in secrets
            for length in range(least, min(len(secret), len(folded) + 1))
            if folded.endswith(secret[:length].casefold())
        ),
        default=0,
    )
    return cut[: len(cut) - left].rstrip()


def _secrets(
    hass: HomeAssistant, coordinator: OpusGreenNetCoordinator | None
) -> list[str]:
    """Return the IDs of all gateways, and the serial number of this one."""
    found = gateway_ids(hass)
    if coordinator is not None:
        found.update(
            gateway_secrets({"system_info": {"systemInfo": coordinator.gateway_info}})
        )
    return sorted(found)


def _mask(
    entry: OpusGreenNetConfigEntry,
    coordinator: OpusGreenNetCoordinator | None,
    secrets: list[str],
) -> Callable[[Any], Any]:
    """Return what hides the IDs and the address of the gateway in a text."""
    known = (
        entry.data.get(CONF_HOST),
        *(coordinator.gateway_address[1:] if coordinator else ()),
    )
    addresses = []
    for address in known:
        # A host name can be an everyday word such as "gateway".
        with suppress(ValueError):
            addresses.append(str(ipaddress.ip_address(address or "")))

    def mask(value: Any) -> Any:
        if not isinstance(value, str):
            return value
        return mask_gateway_identifiers(value, *secrets, *addresses)

    return mask
