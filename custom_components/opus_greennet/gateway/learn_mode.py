"""Learn mode of the gateway: starting it, ending it and showing its end."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import datetime, timedelta

from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_call_later
from homeassistant.util import dt as dt_util

from .. import protocol
from ..api import (
    OpusApiError,
    OpusAuthError,
    OpusConnectionError,
    OpusGatewayClient,
    OpusResponseError,
    OpusTimeoutError,
)
from ..const import DOMAIN

SIGNAL_LEARN_MODE_UPDATE = f"{DOMAIN}_learn_mode_update"
# Learn mode of the gateway (REST API 4.1, firmware 1.21 or newer): it ends
# by itself after 180 seconds, and every start restarts the 180 seconds.
RECEIVE_MODE_PATH = "/system/receiveMode"
LEARN_MODE_DURATION = timedelta(seconds=180)


class LearnMode:
    """Own the learn mode of one gateway."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: OpusGatewayClient,
        eag_id: str,
        *,
        firmware: Callable[[], object],
        write_access_allowed: Callable[[], bool] | None,
        on_auth_refused: Callable[[], None],
        mask: Callable[[str], str],
    ) -> None:
        """Initialize the learn mode as not known to be on.

        ``firmware`` returns the version the gateway reports.
        ``write_access_allowed`` tells whether device settings may be written;
        without it they may. ``on_auth_refused`` is called when the gateway
        refuses the login, ``mask`` hides the identifiers of the gateway in a
        text.
        """
        self._hass = hass
        self._client = client
        self._eag_id = eag_id
        self._firmware = firmware
        self._write_access_allowed = write_access_allowed
        self._on_auth_refused = on_auth_refused
        self._mask = mask
        # When learn mode ends, as far as the gateway confirmed its start; None
        # while it is not known to be on. Shown only, never sent anywhere.
        self._ends_at: datetime | None = None
        self._timer: Callable[[], None] | None = None
        self._lock = asyncio.Lock()
        self._closed = False

    def diagnostics(self) -> dict[str, object]:
        """Return counts of what this part holds: no identifier, no request."""
        return {"active": self._ends_at is not None}

    def close(self) -> None:
        """Stop showing anything, for unloading.

        A start that still waits is not sent any more. A stop still is: nobody
        else would end the learn mode.
        """
        self._closed = True
        self._cancel_timer()

    @property
    def ends_at(self) -> datetime | None:
        """Return when learn mode ends, None while it is not known to be on."""
        return self._ends_at

    async def async_set(self, active: bool, *, clean_up: bool = False) -> None:
        """Start or end the learn mode of the gateway.

        One ``POST /system/receiveMode`` (REST API 4.1), never repeated and
        without ``baseId``. Only a ``receiveMode`` the gateway reports in its
        answer changes what is shown: ``learnMode`` shows the end 180 seconds
        from now, ``normalMode`` clears it. Without such an answer the shown
        state stays and the outcome is reported as unclear; learn mode ends by
        itself anyway. An answer after unloading changes nothing shown.

        One request after the other: the gateway could otherwise take start and
        stop in another order than they were asked for.

        ``clean_up`` ends what the assistant for new devices has started, also
        if write access was turned off meanwhile: learn mode must not stay on.
        """
        if not protocol.learn_mode_supported(self._firmware()):
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="learn_mode_not_supported"
            )
        needs_write_access = active or not clean_up
        if needs_write_access:
            self._require_write_access()
        async with self._lock:
            if active and self._closed:
                return
            if needs_write_access:
                # It may have been turned off while this one waited.
                self._require_write_access()
            await self._async_request(active)

    def _require_write_access(self) -> None:
        """Raise while device settings may not be written."""
        if self._write_access_allowed is not None and not self._write_access_allowed():
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="learn_mode_write_access_disabled",
            )

    async def _async_request(self, active: bool) -> None:
        """Send one request for the learn mode and show what the gateway reports."""
        wanted = "learnMode" if active else "normalMode"
        try:
            document = await self._client.async_post(
                RECEIVE_MODE_PATH, {"receiveMode": wanted}
            )
        except (OpusTimeoutError, OpusConnectionError) as err:
            # The gateway may have taken it: nothing is sent again.
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="learn_mode_unclear"
            ) from err
        except OpusApiError as err:
            if isinstance(err, OpusAuthError):
                self._on_auth_refused()
            reason = err.reason if isinstance(err, OpusResponseError) else str(err)
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="learn_mode_rejected",
                translation_placeholders={"reason": self._mask(reason)},
            ) from err
        if self._closed:
            return
        reported = document.get("receiveMode")
        if reported == "learnMode":
            self._show(dt_util.utcnow() + LEARN_MODE_DURATION)
        elif reported == "normalMode":
            self._show(None)
        else:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="learn_mode_unclear"
            )
        if reported != wanted:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="learn_mode_rejected",
                translation_placeholders={"reason": str(reported)},
            )

    @callback
    def _show(self, ends_at: datetime | None) -> None:
        """Show when learn mode ends and clear it at that moment."""
        self._cancel_timer()
        self._ends_at = ends_at
        if ends_at is not None:

            @callback
            def _ended(_now: datetime) -> None:
                # A timer of an earlier start never ends a restarted learn mode.
                if self._ends_at is not ends_at:
                    return
                self._timer = None
                self._ends_at = None
                async_dispatcher_send(
                    self._hass, f"{SIGNAL_LEARN_MODE_UPDATE}_{self._eag_id}"
                )

            self._timer = async_call_later(
                self._hass, LEARN_MODE_DURATION.total_seconds(), _ended
            )
        async_dispatcher_send(self._hass, f"{SIGNAL_LEARN_MODE_UPDATE}_{self._eag_id}")

    def _cancel_timer(self) -> None:
        if self._timer is not None:
            self._timer()
            self._timer = None
