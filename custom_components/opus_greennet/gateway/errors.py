"""Translated errors of the parts."""

from __future__ import annotations

from homeassistant.exceptions import HomeAssistantError

from ..const import DOMAIN


def request_error(key: str, device_id: str, reason: str = "") -> HomeAssistantError:
    """Create a translated request error without logging sensitive payloads."""
    return HomeAssistantError(
        translation_domain=DOMAIN,
        translation_key=key,
        translation_placeholders={"device_id": device_id, "reason": reason},
    )
