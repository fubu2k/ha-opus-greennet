"""Translated errors of the parts."""

from __future__ import annotations

from typing import Final

from homeassistant.exceptions import HomeAssistantError

from ..const import DOMAIN, GATEWAY_ERROR_KEYS, log_text

# A request the gateway rejected: the general message and the messages of the
# documented error codes. Every one of them is handled as a rejection.
REQUEST_REJECTED_KEYS: Final = frozenset(
    {"request_rejected", *GATEWAY_ERROR_KEYS.values()}
)
# Internal reason for a background status check dropped before sending.
SUPERSEDED = "superseded"


def request_error(key: str, device_id: str, reason: str = "") -> HomeAssistantError:
    """Create a translated request error without logging sensitive payloads."""
    return HomeAssistantError(
        translation_domain=DOMAIN,
        translation_key=key,
        # The text of the error also goes into the log.
        translation_placeholders={"device_id": log_text(device_id), "reason": reason},
    )
