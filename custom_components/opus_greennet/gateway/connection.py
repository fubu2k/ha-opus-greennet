"""Connection to one gateway: its event stream, the health check and its restarts."""

from __future__ import annotations

import asyncio
import logging
import random
from collections.abc import Awaitable, Callable, Coroutine
from contextlib import aclosing
from datetime import datetime, timedelta
from time import monotonic

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_time_interval

from ..api import (
    GENERATION_WEBUI_2026,
    EventLoopPauses,
    OpusApiError,
    OpusAuthError,
    OpusConnectionError,
    OpusGatewayClient,
    OpusPermissionError,
    OpusResponseError,
    OpusStreamLimitError,
    OpusTimeoutError,
    gateway_uptime_value,
)
from ..const import DOMAIN, log_eurid
from ..protocol import device_list_parts
from ..wire import JsonObject, WireMapping, as_object

_LOGGER = logging.getLogger(__name__)

SIGNAL_AVAILABILITY_UPDATE = f"{DOMAIN}_availability_update"
SIGNAL_GATEWAY_UPTIME_UPDATE = f"{DOMAIN}_gateway_uptime_update"

GATEWAY_HEALTH_INTERVAL = timedelta(seconds=60)
# A gateway of the earlier generation that fails this many health probes in a
# row is asked whether a WebUI 2026 gateway answers at its address now (it was
# updated). The question is repeated at most this often; it sends no
# credentials and no radio request.
GENERATION_CHECK_AFTER_FAILURES = 3
GENERATION_CHECK_INTERVAL = 600.0
# Reconnecting the event stream (phase R4, finding B-2). Every new stream
# starts with the complete device list, so each attempt is a full download
# from the gateway (no radio telegram). The pause before the next attempt
# grows exponentially from STREAM_BACKOFF_INITIAL to STREAM_BACKOFF_MAX
# seconds and is lengthened by a random share of up to STREAM_BACKOFF_JITTER,
# so it is never shorter than the nominal value. A pause is taken after every
# stream, also after one that connected: a stream that ended within
# STREAM_MIN_HEALTHY_SECONDS of its first document counts as a failure, so a
# gateway that closes every connection right after the device list cannot
# cause a tight reconnect loop. Only a stream that stayed open longer resets
# the backoff.
STREAM_BACKOFF_INITIAL = 1.0
STREAM_BACKOFF_MAX = 60.0
STREAM_BACKOFF_JITTER = 0.25
STREAM_MIN_HEALTHY_SECONDS = 10.0
# A stream refused because too many are open (409/8700) waits as long as the
# backoff allows at once: the other streams rarely close within seconds, and
# every early attempt is one more stream request.
STREAM_LIMIT_FAILURES = 6
# Setup opens the event stream and waits for its first device list instead of
# reading GET /devices first (phase R5, plan section 7.2, findings B-8/E7).
# The list is the first document the gateway writes; it is as large as the
# answer of GET /devices, which has a 10 s request timeout. 30 s leaves room
# for large installations on a slow gateway; without the list by then, setup
# fails and Home Assistant retries it with its own backoff. Every later stream
# has the same time for its first document: until then nothing tells whether the
# shown states are still true.
FIRST_DEVICE_LIST_TIMEOUT = 30.0


def stream_retry_delay(failures: int, random_share: float | None = None) -> float:
    """Return the pause in seconds before the next event stream attempt.

    ``failures`` counts the stream attempts since the last healthy stream.
    The nominal pause doubles with every failure up to ``STREAM_BACKOFF_MAX``;
    a random share (0 to 1, drawn when ``random_share`` is None) adds up to
    ``STREAM_BACKOFF_JITTER`` of it, so several Home Assistant instances that
    lost the same gateway do not reconnect in lockstep.
    """
    nominal = min(
        STREAM_BACKOFF_MAX,
        STREAM_BACKOFF_INITIAL * 2.0 ** min(max(failures, 0), 32),
    )
    # Jitter against synchronised reconnects, not a security decision.
    share = random.random() if random_share is None else random_share  # noqa: S311
    share = min(max(share, 0.0), 1.0)
    return nominal * (1.0 + STREAM_BACKOFF_JITTER * share)


def _is_device_list(document: JsonObject) -> bool:
    """Return whether a stream document is the complete device list."""
    header = as_object(document.get("header")) or {}
    return header.get("content") == "devices"


class GatewayMismatchError(OpusApiError):
    """The configured address answers with a different gateway identity."""


class GatewayConnection:
    """Keep the connection to one gateway and tell when it is lost.

    It knows nothing about devices: every document of the stream is handed on.
    """

    def __init__(
        self,
        hass: HomeAssistant,
        client: OpusGatewayClient,
        eag_id: str,
        *,
        on_document: Callable[[WireMapping], None],
        on_connected: Callable[[float], None],
        on_lost: Callable[[], None],
        on_unavailable: Callable[[], None],
        on_auth_failed: Callable[[], None] | None,
        verified_info: Callable[[JsonObject], JsonObject],
        generation_check: Callable[[], Awaitable[bool]] | None,
    ) -> None:
        """Initialize a connection that is not open yet.

        ``on_document`` receives every document of the stream, a long device list
        in parts. ``on_connected``
        is called with the monotonic time when a stream delivers its first
        document, ``on_lost`` when no telegrams arrive any more, and
        ``on_unavailable`` when the gateway stops answering, before the entities
        are told. ``on_auth_failed`` is called once when the gateway refuses the
        login. ``verified_info`` returns the information in a document of the
        gateway and raises an ``OpusApiError`` for another gateway.
        ``generation_check`` is given for a gateway of the earlier generation
        only: it tells whether a gateway of the newer generation answers at the
        address now.
        """
        self._hass = hass
        self._client = client
        self._eag_id = eag_id
        self._on_document = on_document
        self._on_connected = on_connected
        self._on_lost = on_lost
        self._on_unavailable = on_unavailable
        self._on_auth_failed = on_auth_failed
        self._verified_info = verified_info
        self._generation_check = generation_check
        self._uptime: str | None = None
        self._probe_system_info = False
        self._missed_probe = False
        self._probe_failures = 0
        self._generation_checked_at: float | None = None
        self._auth_failed = False
        # A refused login is tried once more by the next health check, because a
        # single refusal may be a mistake of the gateway. Refused again, it is not
        # used any more until the entry is reloaded.
        self._login_given_up = False
        # The health check was accepted, but the stream it opened is not yet.
        self._login_unproven = False
        self._closed = False
        self._available = False
        # Incremented whenever the gateway becomes unavailable: requests queued
        # before an outage are never sent after the gateway returns.
        self._outages = 0
        self._stream_connected = False
        self._stream_task: asyncio.Task[None] | None = None
        # Incremented for every new stream reader. A replaced reader may still
        # hold documents it parsed before its cancellation takes effect; it
        # drops them instead of applying stale state (phase R4).
        self._stream_generation = 0
        # Opened stream requests and streams that delivered a document since
        # this connection was created (diagnostics only; a reload resets them).
        self._stream_attempts = 0
        self._stream_limit_rejections = 0
        self._stream_limited = False
        self._stream_connects = 0
        # Resolved by the stream with its first device list during setup, or
        # failed with the error of the first stream attempt (phase R5).
        self._first_device_list: asyncio.Future[None] | None = None
        # Seconds from opening the stream to its first device list at setup
        # (diagnostics; measurement asked for by REST plan R5).
        self._first_device_list_seconds: float | None = None
        self._probe_task: asyncio.Task[None] | None = None
        self._health_timer: Callable[[], None] | None = None
        self._tasks: set[asyncio.Task[None]] = set()

    @property
    def available(self) -> bool:
        """Return whether the gateway answers and its event stream is open."""
        return not self._closed and self._available

    @property
    def listening(self) -> bool:
        """Return whether telegrams arrive: the event stream is open."""
        return self.available and self._stream_connected

    @property
    def outages(self) -> int:
        """Return how often the gateway has become unavailable."""
        return self._outages

    @property
    def uptime(self) -> str | None:
        """Return the uptime the gateway reported last."""
        return self._uptime

    @property
    def stream_attempts(self) -> int:
        """Return how many streams were asked for."""
        return self._stream_attempts

    @property
    def stream_connects(self) -> int:
        """Return how many streams delivered a document."""
        return self._stream_connects

    @property
    def stream_limit_rejections(self) -> int:
        """Return how often the gateway had too many open streams."""
        return self._stream_limit_rejections

    @property
    def first_device_list_seconds(self) -> float | None:
        """Return how long the first device list took at setup."""
        return self._first_device_list_seconds

    async def async_open(self) -> None:
        """Read the uptime, open the stream and wait for its first device list.

        Raises an ``OpusApiError`` when the gateway cannot be used yet: the error
        of the first stream attempt, or ``OpusTimeoutError`` when no device list
        arrives within ``FIRST_DEVICE_LIST_TIMEOUT``.
        """
        try:
            self._uptime = gateway_uptime_value(
                await self._client.async_get("/system/uptime")
            )
        except OpusResponseError as err:
            if self._client.generation != GENERATION_WEBUI_2026 or err.status not in (
                404,
                405,
                501,
            ):
                raise
            # The WebUI 2026 app uses system information as its health check.
            # Use that endpoint if this gateway does not expose uptime.
            self._probe_system_info = True
        first = self._hass.loop.create_future()
        self._first_device_list = first
        opened_at = monotonic()
        self._start_stream()
        try:
            async with asyncio.timeout(FIRST_DEVICE_LIST_TIMEOUT):
                await asyncio.shield(first)
        except TimeoutError as err:
            raise OpusTimeoutError(
                "The event stream sent no device list within "
                f"{FIRST_DEVICE_LIST_TIMEOUT:.0f} s"
            ) from err
        finally:
            self._first_device_list = None
            if not first.done():
                first.cancel()
        self._first_device_list_seconds = round(monotonic() - opened_at, 3)

    def start_health_checks(self) -> None:
        """Ask every minute whether the gateway answers."""
        self._health_timer = async_track_time_interval(
            self._hass, self._async_health_tick, GATEWAY_HEALTH_INTERVAL
        )

    def close(self) -> None:
        """Mark the gateway unavailable and stop everything, for unloading."""
        self._closed = True
        self._set_available(False)
        if self._health_timer is not None:
            self._health_timer()
            self._health_timer = None
        for task in self._tasks:
            task.cancel()

    async def async_close(self) -> None:
        """Close, and wait until the stream and the health check have ended."""
        self.close()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
            self._tasks.clear()

    def diagnostics(self) -> dict[str, object]:
        """Return the counters of the stream: no request, no radio telegram."""
        return {
            "connected": self._stream_connected,
            "framing_requested": self._client.stream_framing,
            "attempts": self._stream_attempts,
            "connects": self._stream_connects,
            "reconnects": max(self._stream_connects - 1, 0),
            "limit_rejections": self._stream_limit_rejections,
        }

    def _create_task(
        self, coroutine: Coroutine[object, object, None], name: str
    ) -> asyncio.Task[None]:
        """Own every background operation until unload."""
        task = self._hass.async_create_background_task(
            coroutine, f"{DOMAIN} {log_eurid(self._eag_id)} {name}"
        )
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    @callback
    def _set_available(self, available: bool) -> None:
        """Notify every entity when gateway health changes."""
        # After a refused login only an accepted one makes it available: a stream
        # that is still open says nothing about the next request.
        available = available and not self._auth_failed
        if self._available == available:
            return
        self._available = available
        if not available:
            self._outages += 1
            self._on_unavailable()
        if not self._closed:
            _LOGGER.info(
                "OPUS gateway %s is %s",
                log_eurid(self._eag_id),
                "available" if available else "unavailable",
            )
        async_dispatcher_send(
            self._hass, f"{SIGNAL_AVAILABILITY_UPDATE}_{self._eag_id}"
        )

    @callback
    def auth_refused(self) -> None:
        """Stop using rejected credentials and ask the user for new ones once."""
        self._set_available(False)
        if self._auth_failed:
            return
        self._auth_failed = True
        _LOGGER.warning(
            "OPUS gateway %s rejected the credentials", log_eurid(self._eag_id)
        )
        if self._on_auth_failed is not None:
            self._on_auth_failed()

    @callback
    def _start_stream(self) -> None:
        if self._closed or self._auth_failed:
            return
        self._stream_generation += 1
        self._stream_task = self._create_task(
            self._async_run_stream(self._stream_generation), "stream"
        )

    @callback
    def _restart_stream(self) -> None:
        """Replace the stream connection, e.g. after a gateway restart."""
        if self._stream_task is not None and not self._stream_task.done():
            self._stream_task.cancel()
        self._stream_lost()
        self._start_stream()

    @callback
    def _stream_lost(self) -> None:
        """Note that no telegrams arrive until the stream is open again."""
        self._stream_connected = False
        self._on_lost()

    def _is_current_stream(self, generation: int) -> bool:
        """Return whether ``generation`` is the reader that may apply state."""
        return not self._closed and generation == self._stream_generation

    async def _async_run_stream(self, generation: int) -> None:
        """Keep the event stream open until unload or replacement.

        Only the reader of the current ``generation`` applies documents and
        changes availability. A pause from ``stream_retry_delay`` follows every
        stream; ``failures`` is reset only by a stream that stayed open for at
        least ``STREAM_MIN_HEALTHY_SECONDS``. Rejected credentials end the
        reader without another attempt, and so does a role that may not read
        the stream (403 on WebUI 2026); that asks for no new login.
        """
        failures = 0
        told_mismatch = False
        while self._is_current_stream(generation) and not self._auth_failed:
            connected_at: float | None = None
            # Setup has just read the identity for the first stream.
            check_identity = self._stream_attempts > 0
            self._stream_attempts += 1
            try:
                if check_identity:
                    await self._async_check_identity()
                    told_mismatch = False
                    if not self._is_current_stream(generation):
                        return
                # ``aclosing`` releases the HTTP response as soon as a replaced
                # reader leaves the loop, not only when the generator is
                # garbage collected.
                async with (
                    asyncio.timeout(FIRST_DEVICE_LIST_TIMEOUT) as first_document,
                    aclosing(self._client.async_stream()) as stream,
                ):
                    async for document in stream:
                        if not self._is_current_stream(generation):
                            return
                        if connected_at is None:
                            connected_at = monotonic()
                            first_document.reschedule(None)
                            self._stream_connected = True
                            self._login_unproven = False
                            self._stream_limited = False
                            self._stream_connects += 1
                            self._on_connected(connected_at)
                            _LOGGER.debug(
                                "OPUS event stream connected for %s",
                                log_eurid(self._eag_id),
                            )
                        if not _is_device_list(document):
                            self._on_document(document)
                        elif not await self._async_apply_list(document, generation):
                            return
                        if not self._available:
                            self._set_available(True)
                        if _is_device_list(document):
                            self._resolve_first_device_list(None)
                _LOGGER.debug("OPUS event stream for %s ended", log_eurid(self._eag_id))
                self._resolve_first_device_list(
                    OpusConnectionError("The event stream ended before its device list")
                )
            except OpusAuthError as err:
                if self._is_current_stream(generation):
                    self._stream_lost()
                    if not self._resolve_first_device_list(err):
                        if self._login_unproven:
                            self._login_given_up = True
                        self.auth_refused()
                return
            except OpusPermissionError as err:
                if self._is_current_stream(generation):
                    self._stream_lost()
                    if not self._resolve_first_device_list(err):
                        self._set_available(False)
                        _LOGGER.warning(
                            "OPUS gateway %s refused the event stream for the "
                            "user's role (%s); reload the entry after changing it",
                            log_eurid(self._eag_id),
                            err.role or "-",
                        )
                return
            except OpusStreamLimitError as err:
                self._stream_limit_rejections += 1
                if not self._stream_limited:
                    self._stream_limited = True
                    _LOGGER.warning(
                        "OPUS gateway %s refused the event stream because too "
                        "many streams are open (code 8700); retrying in at "
                        "least %s s. Other clients of the gateway may hold "
                        "its streams",
                        log_eurid(self._eag_id),
                        STREAM_BACKOFF_MAX,
                    )
                failures = max(failures, STREAM_LIMIT_FAILURES)
                self._resolve_first_device_list(err)
            except GatewayMismatchError as err:
                if not told_mismatch:
                    told_mismatch = True
                    _LOGGER.warning(
                        "The devices of OPUS gateway %s stay unavailable: %s",
                        log_eurid(self._eag_id),
                        err,
                    )
                self._resolve_first_device_list(err)
            except OpusApiError as err:
                _LOGGER.debug(
                    "OPUS event stream for %s failed: %s", log_eurid(self._eag_id), err
                )
                self._resolve_first_device_list(err)
            except TimeoutError:
                _LOGGER.debug(
                    "OPUS event stream for %s sent nothing within %.0f s",
                    log_eurid(self._eag_id),
                    FIRST_DEVICE_LIST_TIMEOUT,
                )
                self._resolve_first_device_list(
                    OpusTimeoutError(
                        "The event stream sent no device list within "
                        f"{FIRST_DEVICE_LIST_TIMEOUT:.0f} s"
                    )
                )
            except Exception as err:
                _LOGGER.exception("Unexpected error in the OPUS event stream")
                self._resolve_first_device_list(
                    OpusResponseError(f"Unexpected error in the event stream: {err}")
                )
            if not self._is_current_stream(generation):
                return
            self._stream_lost()
            if connected_at is None:
                # No document arrived: the gateway cannot be used right now.
                self._set_available(False)
            elif monotonic() - connected_at >= STREAM_MIN_HEALTHY_SECONDS:
                failures = 0
            else:
                # The gateway answers but closed the stream right away. The
                # entities stay available (the device list just arrived); the
                # attempt still counts towards the backoff (finding B-2).
                _LOGGER.debug(
                    "OPUS event stream for %s closed after less than %s s",
                    log_eurid(self._eag_id),
                    STREAM_MIN_HEALTHY_SECONDS,
                )
            delay = stream_retry_delay(failures)
            failures += 1
            await asyncio.sleep(delay)

    async def _async_apply_list(self, document: JsonObject, generation: int) -> bool:
        """Hand on a device list in parts; return whether that came to its end.

        A new stream that replaced this one brings its own list.
        """
        pauses = EventLoopPauses()
        for part in device_list_parts(document):
            self._on_document(part)
            await pauses.async_pause_if_due()
            if not self._is_current_stream(generation):
                return False
        return True

    async def _async_check_identity(self) -> None:
        """Raise an ``OpusApiError`` if another gateway has the address now.

        An address can move to another gateway while the stream is closed. Its
        devices must not appear here, and no command may reach them.
        """
        async with asyncio.timeout(FIRST_DEVICE_LIST_TIMEOUT):
            self._verified_info(await self._client.async_get("/system/info"))

    @callback
    def _resolve_first_device_list(self, error: OpusApiError | None) -> bool:
        """Finish a waiting setup; return whether one was waiting.

        Only the setup's first stream attempt reports here. Later attempts,
        after setup finished, keep the normal reconnect behaviour.
        """
        first = self._first_device_list
        if first is None or first.done():
            return False
        if error is None:
            first.set_result(None)
        else:
            first.set_exception(error)
        return True

    @callback
    def _async_health_tick(self, _now: datetime) -> None:
        if self._login_given_up:
            # The new login comes with a reload, which builds a new connection.
            return
        if self._probe_task is None or self._probe_task.done():
            self._probe_task = self._create_task(self._async_probe(), "health probe")

    async def _async_probe(self) -> None:
        """Check that the gateway answers and detect gateway restarts.

        One lost answer is no outage while the stream is connected: the devices
        become unavailable with the second one in a row. After a refused login
        the check is its second and last try; no answer leaves that open.
        """
        second_try = self._auth_failed
        uptime = None
        try:
            if self._probe_system_info:
                info = await self._client.async_get("/system/info")
                if not self._verified_info(info):
                    raise OpusResponseError(
                        "The gateway returned no system information"
                    )
            else:
                uptime = gateway_uptime_value(
                    await self._client.async_get("/system/uptime")
                )
        except OpusAuthError:
            if second_try:
                self._login_given_up = True
            self.auth_refused()
            return
        except OpusApiError as err:
            _LOGGER.debug(
                "OPUS gateway %s health probe failed: %s", log_eurid(self._eag_id), err
            )
            missed_before = self._missed_probe
            self._missed_probe = True
            if self._available and (missed_before or not self._stream_connected):
                self._set_available(False)
                # The open stream may be half open towards a rebooting gateway.
                self._restart_stream()
            await self._async_check_generation()
            return
        self._probe_failures = 0
        self._missed_probe = False
        if second_try:
            self._auth_failed = False
            self._login_unproven = not self._stream_connected
        previous = self._uptime
        self._uptime = uptime
        async_dispatcher_send(
            self._hass, f"{SIGNAL_GATEWAY_UPTIME_UPDATE}_{self._eag_id}"
        )
        if (
            uptime is not None
            and previous is not None
            and float(uptime) < float(previous)
        ):
            _LOGGER.info(
                "OPUS gateway %s restarted; reopening its stream",
                log_eurid(self._eag_id),
            )
            # A firmware update may have happened: offer line framing again.
            self._client.reset_stream_framing()
            self._restart_stream()
        elif self._stream_connected and not self._available:
            self._set_available(True)
        elif second_try and (self._stream_task is None or self._stream_task.done()):
            # It ended after the refusal.
            self._start_stream()

    async def _async_check_generation(self) -> None:
        """Ask whether the unreachable gateway was updated to WebUI 2026.

        Only after several failed probes in a row and not more often than
        ``GENERATION_CHECK_INTERVAL``, so a gateway that is merely restarting
        is left alone. The answer needs a user login, which the
        reauthentication asks for; nothing is changed before that.
        """
        self._probe_failures += 1
        if (
            self._generation_check is None
            or self._auth_failed
            or self._probe_failures < GENERATION_CHECK_AFTER_FAILURES
        ):
            return
        now = monotonic()
        if (
            self._generation_checked_at is not None
            and now - self._generation_checked_at < GENERATION_CHECK_INTERVAL
        ):
            return
        self._generation_checked_at = now
        if not await self._generation_check():
            return
        _LOGGER.warning(
            "OPUS gateway %s no longer answers as before, but a gateway with "
            "WebUI 2026 does; a user login is needed",
            log_eurid(self._eag_id),
        )
        self.auth_refused()
