"""Translated errors of the parts."""

from __future__ import annotations

from homeassistant.exceptions import HomeAssistantError

from ..const import DOMAIN, log_text


def request_error(key: str, device_id: str, reason: str = "") -> HomeAssistantError:
    """Create a translated request error without logging sensitive payloads."""
    return HomeAssistantError(
        translation_domain=DOMAIN,
        translation_key=key,
        # The text of the error also goes into the log.
        translation_placeholders={"device_id": log_text(device_id), "reason": reason},
    )
