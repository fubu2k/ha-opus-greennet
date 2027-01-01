"""Coordinator for one OPUS gateway, fed by its REST event stream.

Lifecycle:

* Setup reads the gateway identity and its uptime, then opens the event
  stream and waits for its first document, the complete device list (stream
  first). Every entity is created with current state before the platforms
  start. The streamed list carries no ``configuration`` block, so the device
  list is read once right after setup for cover movement and rotation times
  (never live state).
* The same background task keeps ``GET /devices/stream`` open. Each new
  stream begins with the complete device list (a full resynchronisation) and
  then delivers every telegram the moment the gateway handles it.
* A health probe reads the uptime every minute. It detects an unreachable
  gateway even while the stream is silent, and a gateway restart (falling
  uptime) whose old stream connection could otherwise stay half open. A
  gateway of the earlier generation that fails several probes in a row is
  also asked, at most every ten minutes and without credentials, whether a
  WebUI 2026 gateway answers at its address now (it was updated); the user is
  then asked for a login.
* Commands are HTTP PUTs. The gateway acknowledges them synchronously; one
  radio request is in flight at a time, user commands first.
"""

from __future__ import annotations

import asyncio
import itertools
import logging
import re
from collections.abc import Awaitable, Callable, Coroutine, Iterable, Mapping, Sequence
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from time import monotonic
from typing import Final

from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import (
    async_track_time_interval,
)
from homeassistant.util import dt as dt_util

from . import protocol
from .api import (
    PRIORITY_BACKGROUND,
    PRIORITY_COMMAND,
    PRIORITY_QUERY,
    BlindMove,
    OpusApiError,
    OpusAuthError,
    OpusConnectionError,
    OpusGatewayClient,
    OpusPermissionError,
    OpusResponseError,
    OpusTimeoutError,
    OpusTokenExpiredError,
    RadioHold,
    response_status,
)
from .const import (
    DEFAULT_CHANNEL,
    DOMAIN,
    GATEWAY_ERROR_KEYS,
    GATEWAY_SETPOINT_LIMITS,
    KEY_ANGLE,
    KEY_CHANNEL,
    KEY_DIMMER,
    KEY_HEATER_MODE,
    KEY_LOCKING_MODE,
    KEY_POSITION,
    KEY_QUERY,
    KEY_RAMPING_MODE,
    KEY_REPOSITIONING,
    KEY_STOP,
    KEY_SWITCH,
    KEY_TEMPERATURE_SETPOINT,
    KEY_UNLOCK,
    LOCKING_MODE_BLOCK,
    RAMPING_MODE_FADE,
    RAMPING_MODE_SWITCH,
    SOFT_SMART_ACK_STATUS,
    TARGET_STATE_STATUS,
    UNLOCK_ALLOWED,
    UNLOCK_NOT_ALLOWED,
    log_eurid,
    log_text,
)
from .discovery import async_gateway_address
from .enocean_device import DeviceProfile, EnOceanDevice
from .gateway import radio
from .gateway.catalog import PRODUCT_NAMES_TIMEOUT as PRODUCT_NAMES_TIMEOUT
from .gateway.catalog import DeviceCatalog
from .gateway.connection import FIRST_DEVICE_LIST_TIMEOUT as FIRST_DEVICE_LIST_TIMEOUT
from .gateway.connection import GATEWAY_HEALTH_INTERVAL as GATEWAY_HEALTH_INTERVAL
from .gateway.connection import (
    GENERATION_CHECK_AFTER_FAILURES as GENERATION_CHECK_AFTER_FAILURES,
)
from .gateway.connection import GENERATION_CHECK_INTERVAL as GENERATION_CHECK_INTERVAL
from .gateway.connection import SIGNAL_AVAILABILITY_UPDATE as SIGNAL_AVAILABILITY_UPDATE
from .gateway.connection import (
    SIGNAL_GATEWAY_UPTIME_UPDATE as SIGNAL_GATEWAY_UPTIME_UPDATE,
)
from .gateway.connection import STREAM_BACKOFF_INITIAL as STREAM_BACKOFF_INITIAL
from .gateway.connection import STREAM_BACKOFF_JITTER as STREAM_BACKOFF_JITTER
from .gateway.connection import STREAM_BACKOFF_MAX as STREAM_BACKOFF_MAX
from .gateway.connection import STREAM_LIMIT_FAILURES as STREAM_LIMIT_FAILURES
from .gateway.connection import STREAM_MIN_HEALTHY_SECONDS as STREAM_MIN_HEALTHY_SECONDS
from .gateway.connection import GatewayConnection
from .gateway.connection import GatewayMismatchError as GatewayMismatchError
from .gateway.connection import stream_retry_delay as stream_retry_delay
from .gateway.cover_runs import COVER_RUN_TARGET_TOLERANCE as COVER_RUN_TARGET_TOLERANCE
from .gateway.cover_runs import COVER_RUN_TIMEOUT_SECONDS as COVER_RUN_TIMEOUT_SECONDS
from .gateway.cover_runs import REFERENCE_RUN_ENDS as REFERENCE_RUN_ENDS
from .gateway.cover_runs import CoverRun as CoverRun
from .gateway.cover_runs import CoverRunTimer
from .gateway.device_notices import ISSUE_DEVICE_DELETED as ISSUE_DEVICE_DELETED
from .gateway.device_notices import ISSUE_DEVICE_MISSING as ISSUE_DEVICE_MISSING
from .gateway.device_notices import DeviceNotices
from .gateway.errors import REQUEST_REJECTED_KEYS as REQUEST_REJECTED_KEYS
from .gateway.errors import SUPERSEDED
from .gateway.errors import request_error as request_error
from .gateway.feedback import COVER_ESTIMATE_TIMEOUT as COVER_ESTIMATE_TIMEOUT
from .gateway.feedback import (
    COVER_ESTIMATE_TIMEOUT_UNKNOWN_TRAVEL as COVER_ESTIMATE_TIMEOUT_UNKNOWN_TRAVEL,
)
from .gateway.feedback import DIM_ESTIMATE_TIMEOUT as DIM_ESTIMATE_TIMEOUT
from .gateway.feedback import (
    OUTBOUND_STATE_RECONCILIATION_DELAYS as OUTBOUND_STATE_RECONCILIATION_DELAYS,
)
from .gateway.feedback import SWITCH_ESTIMATE_TIMEOUT as SWITCH_ESTIMATE_TIMEOUT
from .gateway.feedback import CommandFeedback
from .gateway.feedback import CoverMovement as CoverMovement
from .gateway.inventory import UNKNOWN_DEVICE_LIMIT as UNKNOWN_DEVICE_LIMIT
from .gateway.inventory import (
    UNKNOWN_DEVICE_RETRY_SECONDS as UNKNOWN_DEVICE_RETRY_SECONDS,
)
from .gateway.inventory import DeviceInventory
from .gateway.learn_mode import LEARN_MODE_DURATION as LEARN_MODE_DURATION
from .gateway.learn_mode import RECEIVE_MODE_PATH as RECEIVE_MODE_PATH
from .gateway.learn_mode import SIGNAL_LEARN_MODE_UPDATE as SIGNAL_LEARN_MODE_UPDATE
from .gateway.learn_mode import LearnMode
from .gateway.links import DeviceLinks
from .gateway.pairing import DeviceInventoryError as DeviceInventoryError
from .gateway.pairing import DevicePairing
from .gateway.radio import CHANGING_REQUEST_KINDS as CHANGING_REQUEST_KINDS
from .gateway.radio import COMMAND_MAX_QUEUE_SECONDS as COMMAND_MAX_QUEUE_SECONDS
from .gateway.radio import MAX_WAITING_COMMANDS as MAX_WAITING_COMMANDS
from .gateway.radio import SHORT_REQUEST_KINDS as SHORT_REQUEST_KINDS
from .gateway.radio import RadioChannel, RequestValidity
from .gateway.radio_journal import JOURNAL_TEXT_LENGTH as JOURNAL_TEXT_LENGTH
from .gateway.radio_journal import JOURNAL_VALUE_COUNT as JOURNAL_VALUE_COUNT
from .gateway.radio_journal import JOURNAL_VALUE_LENGTH as JOURNAL_VALUE_LENGTH
from .gateway.radio_journal import RADIO_JOURNAL_SIZE as RADIO_JOURNAL_SIZE
from .gateway.radio_journal import RadioJournal, journal_values
from .gateway.sent_commands import OWN_COMMAND_ECHO_SECONDS as OWN_COMMAND_ECHO_SECONDS
from .gateway.sent_commands import SentCommands
from .gateway.setting_guards import SettingGuard as SettingGuard
from .gateway.setting_guards import SettingGuards
from .gateway.setting_guards import StoredSettingGuards as StoredSettingGuards
from .gateway.settings import DeviceSettings
from .gateway.settings import snap_to_step as snap_to_step
from .gateway.telegrams import TelegramReader
from .gateway.usage_feed import UsageFeed
from .last_change import ChangeSource, ChangeTracker
from .protocol import MAX_SERIAL_NUMBER, system_info
from .reception_days import ReceptionDays, StoredDays
from .stores import Store
from .usage import StoredUsage, UsageCounter
from .wire import (
    JsonObject,
    WireFunction,
    WireMapping,
    as_object,
)

_LOGGER = logging.getLogger(__name__)

# Dispatcher signals
SIGNAL_DEVICE_REMOVED = f"{DOMAIN}_device_removed"
SIGNAL_DEVICE_DISCOVERED = f"{DOMAIN}_device_discovered"


class CommandDelivery(StrEnum):
    """How the gateway handled an accepted state command."""

    SENT = "sent"  # 200: the telegram went out over the radio.
    # 201 (SoftSmartAck): queued until the sleeping device wakes up and asks
    # for it; 202: stored as the device's target state for its next request.
    # The device has not received anything yet.
    DEFERRED = "deferred"
    # Not sent: it was late, and a newer command for the same output waited.
    REPLACED = "replaced"


# The device has received nothing of it, so there is nothing to show yet.
NOT_RECEIVED: Final = frozenset({CommandDelivery.DEFERRED, CommandDelivery.REPLACED})

# What goes before the other commands that wait: a stop first, then what keeps a
# blind from moving.
URGENCY_STOP: Final = 2
URGENCY_PROTECT: Final = 1
# What a newer command of the same kind makes pointless.
_MOVES_OR_SWITCHES: Final = frozenset(
    {
        KEY_POSITION,
        KEY_ANGLE,
        KEY_STOP,
        KEY_SWITCH,
        KEY_DIMMER,
        KEY_TEMPERATURE_SETPOINT,
        KEY_HEATER_MODE,
    }
)


SIGNAL_DEVICE_STATE_UPDATE = f"{DOMAIN}_device_state_update"
SIGNAL_GATEWAY_INFO_UPDATE = f"{DOMAIN}_gateway_info_update"
# Whether a device reported after a command, or did not until the estimate was
# withdrawn: gateway ID, device ID, channel, answered.
SIGNAL_COMMAND_ANSWER = f"{DOMAIN}_command_answer"
# A blind starts for another position, or its movement is over: gateway ID.
SIGNAL_COVER_GOALS = f"{DOMAIN}_cover_goals"

# Whether the command being sent was given by somebody at Home Assistant, not by
# an automation. The entities set it for each action.
COMMANDED_BY_HAND: ContextVar[bool] = ContextVar(
    "opus_greennet_commanded_by_hand", default=False
)
# The stream reports live changes; the periodic device list additionally
# refreshes slowly changing metadata (battery level, signal, movement times)
# and picks up newly paired devices.
DEVICE_LIST_REFRESH_INTERVAL = timedelta(minutes=30)


GATEWAY_ID_MARK = "<gateway-id>"
EURID_RE = re.compile(r"[0-9A-F]{8}", re.IGNORECASE)
# One match for each place where an EURID can begin, also if they overlap.
EURID_STARTS_RE = re.compile(r"(?=([0-9A-F]{8}))", re.IGNORECASE)


def gateway_mask(*identifiers: object) -> Callable[[str], str]:
    """Return what replaces these EURIDs and serial numbers in a text.

    Gateway texts reach the journal, the debug log, error messages in the UI
    and the setup warning; neither identifier belongs in a log, report or
    screenshot that is shared for support (the EURID is the default password
    of gateways before WebUI 2026). Identifiers that are not text are skipped.

    A backup file can name any number of EURIDs. They are looked up, so a text
    takes as long with many of them as with one.
    """
    known = {
        each
        for each in identifiers
        if isinstance(each, str) and 0 < len(each) <= MAX_SERIAL_NUMBER
    }
    eurids = {each.upper() for each in known if EURID_RE.fullmatch(each)}
    others = sorted(known, key=lambda each: (-len(each), each))

    def pattern(names: list[str]) -> re.Pattern[str] | None:
        text = "|".join(map(re.escape, names))
        return re.compile(text, re.IGNORECASE) if names else None

    longer = pattern([each for each in others if len(each) > 8])
    shorter = pattern(
        [each for each in others if len(each) <= 8 and each.upper() not in eurids]
    )

    def without_eurids(text: str) -> list[str]:
        parts, end = [], 0
        for found in EURID_STARTS_RE.finditer(text):
            if found.start() >= end and found[1].upper() in eurids:
                parts.append(text[end : found.start()])
                end = found.end(1)
        return [*parts, text[end:]]

    def mask(text: str) -> str:
        # The longest first. What stands for one is not searched for the next one:
        # the text would grow without end.
        parts = [text]
        if longer:
            parts = [part for each in parts for part in longer.split(each)]
        if eurids:
            parts = [part for each in parts for part in without_eurids(each)]
        if shorter:
            parts = [part for each in parts for part in shorter.split(each)]
        return GATEWAY_ID_MARK.join(parts)

    return mask


def mask_gateway_identifiers(text: str, *identifiers: object) -> str:
    """Replace the gateway's EURID and serial number in a text."""
    return gateway_mask(*identifiers)(text)


# Gateway codes for a device that answered wrongly, not at all or too weakly.
RADIO_FAILURE_CODES: Final = frozenset({4000, 4001, 4002})


def certainly_refused(err: HomeAssistantError) -> bool:
    """Return whether the request certainly did not reach the device.

    The gateway refused it, or it never got there.
    """
    cause = err.__cause__
    if err.translation_key in ("command_expired", "gateway_busy"):
        return True
    if isinstance(cause, OpusApiError) and cause.not_sent:
        return True
    return isinstance(
        cause, OpusAuthError | OpusTokenExpiredError | OpusPermissionError
    ) or (
        isinstance(cause, OpusResponseError)
        and cause.status is not None
        and 400 <= cause.status < 500
        # The telegram went out; only the device's answer is missing or wrong.
        and cause.gateway_code not in RADIO_FAILURE_CODES
    )


def output_value(functions: Sequence[WireFunction]) -> str | None:
    """Return the on/off state or percentage a command sets, if any."""
    return next(
        (
            str(function["value"])
            for function in functions
            if function.get("key") in (KEY_SWITCH, KEY_DIMMER)
        ),
        None,
    )


class _Replaced(Exception):
    """A newer command makes this one pointless."""


def command_urgency(functions: Sequence[WireFunction]) -> int:
    """Return how urgent a command is among those that wait."""
    sent = {(function.get("key"), str(function.get("value"))) for function in functions}
    if (KEY_STOP, "true") in sent:
        return URGENCY_STOP
    if (KEY_LOCKING_MODE, LOCKING_MODE_BLOCK) in sent:
        return URGENCY_PROTECT
    return 0


def blind_move(functions: Sequence[WireFunction]) -> BlindMove:
    """Return whether a command moves a blind, and whether it opens it fully."""
    sent = {function.get("key"): str(function.get("value")) for function in functions}
    if sent.get(KEY_POSITION) == "0":
        return BlindMove.OPENS
    return BlindMove.MOVES if {KEY_POSITION, KEY_ANGLE} & set(sent) else BlindMove.NONE


def command_replaces(
    newer: Sequence[WireFunction], older: Sequence[WireFunction]
) -> bool:
    """Return whether nothing of an older command is left after a newer one.

    Both are for the same output. What blocks, unblocks or stops is never
    replaced, and neither is a brightness by switching on. Opening a blind is not
    either: it can be for the wind or a door, and the newer one can still fail.
    """
    if blind_move(older) is BlindMove.OPENS:
        return False
    new = {function.get("key"): function.get("value") for function in newer}
    old = {function.get("key") for function in older} - {KEY_CHANNEL}
    if new.get(KEY_STOP) == "true":
        return old <= {KEY_POSITION, KEY_ANGLE, KEY_REPOSITIONING}
    if KEY_DIMMER in new or new.get(KEY_SWITCH) == "off":
        return old <= {KEY_SWITCH, KEY_DIMMER, KEY_RAMPING_MODE}
    return old <= set(new) & {
        KEY_POSITION,
        KEY_ANGLE,
        KEY_REPOSITIONING,
        KEY_SWITCH,
        KEY_TEMPERATURE_SETPOINT,
        KEY_HEATER_MODE,
    }


@dataclass(eq=False)
class _Sending:
    """One request that waits for the radio or is on its way."""

    # Counts up with every request.
    number: int
    device_id: str
    functions: Sequence[WireFunction]
    is_query: bool
    still_needed: Callable[[], bool] | None
    # How long the radio was held by anything but commands when it was queued.
    others: float
    # It is the newer one of two for an output, and the older one was late.
    send_late: bool = False
    # Called when the request goes out, not while it waits.
    on_sending: Callable[[], None] | None = None
    in_flight: bool = False


@dataclass(eq=False)
class _Shared:
    """A stop or status query that everybody who asks for it waits for."""

    sending: _Sending
    priority: int
    # Raises if the request would not be sent any more.
    still_valid: Callable[[], None]
    task: asyncio.Task[CommandDelivery]
    callers: int = 0


class OpusGreenNetCoordinator:
    """Own the connection to one gateway and the state of its devices."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: OpusGatewayClient,
        eag_id: str,
        *,
        on_auth_failed: Callable[[], None] | None = None,
        generation_check: Callable[[], Awaitable[bool]] | None = None,
        write_access_allowed: Callable[[], bool] | None = None,
        config_entry_id: str | None = None,
        local_travel_times: Callable[[str], dict[int, float]] | None = None,
        reception_days_store: Store[StoredDays] | None = None,
        usage_store: Store[StoredUsage] | None = None,
    ) -> None:
        """Initialize the coordinator.

        ``local_travel_times`` returns the travel times entered in Home
        Assistant for a device, per channel; without it there are none.

        ``config_entry_id`` links the notice for a device the gateway found but
        has not taken over to its entry; without it no notice is shown.

        ``write_access_allowed`` tells whether device settings may be written
        (the option of the config entry); without it they may.

        ``generation_check`` is given for a gateway of the earlier generation
        only: it tells whether a gateway of the newer generation answers at
        the address now.
        """
        self.hass = hass
        self.client = client
        self.eag_id = eag_id
        self._reception_days_store = reception_days_store
        self._usage_store = usage_store
        self.gateway_info: JsonObject = {}
        self.last_changes = ChangeTracker()
        # ``(hostname, ipv4, ipv6)`` of the configured gateway host, as far as
        # it resolves (shown by the gateway's diagnostic sensors).
        self.gateway_address: tuple[str | None, str | None, str | None] = (
            None,
            None,
            None,
        )
        self._write_access_allowed = write_access_allowed
        self._unloaded = False
        self._connection = GatewayConnection(
            hass,
            client,
            eag_id,
            on_document=self._handle_document,
            on_connected=self._stream_opened,
            on_lost=self._stream_lost,
            on_unavailable=lambda: self._feedback.drop_estimates(),
            on_auth_failed=on_auth_failed,
            verified_info=self._verified_system_info,
            generation_check=generation_check,
        )
        self._learn_mode = LearnMode(
            hass,
            client,
            eag_id,
            firmware=lambda: self.gateway_info.get("version"),
            write_access_allowed=write_access_allowed,
            on_auth_refused=self._connection.auth_refused,
            mask=self.mask_gateway_identifiers,
        )
        self._refresh_task: asyncio.Task[None] | None = None
        # When ``gateway_info`` was last read from the gateway (ISO, UTC).
        self.gateway_info_read_at: str | None = None
        self._tasks: set[asyncio.Task[None]] = set()
        self._timers: list[Callable[[], None]] = []
        # Number and value of the last command sent, by device and channel.
        self._last_commands: dict[tuple[str, int], tuple[int, str | None]] = {}
        # The commands that wait for the radio or are on their way, oldest first.
        self._pending: dict[str, list[_Sending]] = {}
        # The stops and status queries that somebody waits for (``_same_waiting``).
        self._shared: dict[str, list[_Shared]] = {}
        self._request_numbers = itertools.count(1)
        # Never reused, also not after a refused command.
        self._command_numbers = itertools.count(1)
        # What was sent over the radio and how the gateway answered, for the
        # diagnostics download only. Never read to decide anything.
        self._radio_journal = RadioJournal(self.mask_gateway_identifiers)
        self._radio = RadioChannel(
            self._radio_journal,
            validity=self._request_validity,
            translate_error=self._request_error,
        )
        self._setting_guards = SettingGuards()
        self._settings = DeviceSettings(
            client,
            self._radio,
            self._setting_guards,
            get_device=self.get_device,
            firmware=lambda: self.gateway_info.get("version"),
            require_write_access=self._require_write_access,
            show=self._dispatch_state,
        )
        self._links = DeviceLinks(
            client,
            self._radio,
            eag_id,
            get_device=self.get_device,
            firmware=lambda: self.gateway_info.get("version"),
            require_write_access=self._require_write_access,
            show=self._dispatch_state,
        )
        self.reception_days = ReceptionDays()
        self.usage = UsageCounter()
        self._usage_feed = UsageFeed(self.usage, self.get_device)
        self._sent_commands = SentCommands()
        self._cover_runs = CoverRunTimer()
        self._feedback = CommandFeedback(
            hass,
            eag_id,
            self._radio_journal,
            self._cover_runs,
            get_device=self.get_device,
            is_available=lambda: self.available,
            show=self._dispatch_state,
            query_status=self._async_check_status,
            on_goals_changed=self._cover_goals_changed,
            on_command_answer=self._command_answered,
        )
        notices = DeviceNotices(hass, config_entry_id)
        self._catalog = DeviceCatalog(
            hass,
            client,
            eag_id,
            config_entry_id=config_entry_id,
            get_devices=lambda: self.devices.values(),
            is_available=lambda: self.available,
            mask=self.mask_gateway_identifiers,
        )
        self._inventory = DeviceInventory(
            hass,
            client,
            eag_id,
            notices,
            config_entry_id=config_entry_id,
            get_profile=self._catalog.profiles.get,
            local_travel_times=local_travel_times,
            without_stale=self._setting_guards.without_stale,
            is_available=lambda: self.available,
            show=self._dispatch_state,
            on_discovered=self._device_discovered,
            on_listed=self._device_listed,
            on_new_start=self.last_changes.forget,
            on_deleted=self._device_deleted,
            on_availability_changed=self._availability_changed,
            on_auth_refused=self._connection.auth_refused,
        )
        self._telegrams = TelegramReader(
            self._inventory,
            self._feedback,
            self._cover_runs,
            self._sent_commands,
            self._radio_journal,
            changes=self.last_changes,
            usage=self.usage,
            usage_feed=self._usage_feed,
            reception_days=self.reception_days,
            show=self._dispatch_state,
        )
        self._pairing = DevicePairing(
            client,
            self._radio,
            firmware=lambda: self.gateway_info.get("version"),
            require_write_access=self._require_write_access,
            setting_lock=self.setting_lock,
            get_known_ids=lambda: self.devices,
            show_listed=self.async_show_listed_device,
            on_auth_refused=self._connection.auth_refused,
        )
        # Names given to wall switches the gateway does not know, by address in
        # upper case. None until they are loaded (see ``link_plan.names``).
        self.switch_names: dict[str, str] | None = None
        # Findings of the system check the user called fine, by device ID; None
        # until they are loaded.
        self.accepted_findings: dict[str, list[dict[str, object]]] | None = None

    # ──────────────────────────────────────────────────────────────────────
    # Lifecycle
    # ──────────────────────────────────────────────────────────────────────

    @property
    def available(self) -> bool:
        """Return whether the gateway answers and its event stream is open."""
        return not self._unloaded and self._connection.available

    @property
    def outages(self) -> int:
        """Return how often the gateway has become unavailable."""
        return self._connection.outages

    @property
    def gateway_uptime(self) -> str | None:
        """Return the uptime the gateway reported last."""
        return self._connection.uptime

    @property
    def stream_attempts(self) -> int:
        """Return how many streams were asked for (diagnostics)."""
        return self._connection.stream_attempts

    @property
    def stream_connects(self) -> int:
        """Return how many streams delivered a document."""
        return self._connection.stream_connects

    @property
    def stream_limit_rejections(self) -> int:
        """Return how often the gateway had too many open streams."""
        return self._connection.stream_limit_rejections

    @property
    def first_device_list_seconds(self) -> float | None:
        """Return how long the first device list took at setup (diagnostics)."""
        return self._connection.first_device_list_seconds

    @property
    def unloaded(self) -> bool:
        """Return whether the entry was unloaded; a reload makes a new coordinator."""
        return self._unloaded

    @property
    def listening(self) -> bool:
        """Return whether telegrams arrive: the event stream is open."""
        return not self._unloaded and self._connection.listening

    async def async_setup(self) -> None:
        """Read identity and uptime, then take the devices from the stream.

        The event stream starts with the complete device list; that list is the
        only snapshot at setup (stream first, phase R5). The same reader keeps
        the stream open afterwards. Raises an ``OpusApiError`` when the gateway
        cannot be used yet: the error of the first stream attempt, or
        ``OpusTimeoutError`` when no device list arrives within
        ``FIRST_DEVICE_LIST_TIMEOUT``.
        """
        if self._reception_days_store is not None:
            # Before the first telegram, which would be counted for nothing.
            await self.reception_days.async_restore(self._reception_days_store)
        if self._usage_store is not None:
            await self.usage.async_restore(self._usage_store)
        info = await self.client.async_get("/system/info")
        self._apply_system_info(info)
        await self._connection.async_open()
        # Entities are created after setup returns, so their type and channel
        # count can follow the gateway profiles read here.
        await self._catalog.async_load_profiles()
        self._usage_feed.count_waiting()
        await self._catalog.async_load_product_names(PRODUCT_NAMES_TIMEOUT)
        # Name resolution can take seconds on a slow network: not part of setup.
        self._create_task(self._async_refresh_gateway_address(), "address lookup")
        _LOGGER.debug(
            "OPUS gateway %s sent its first device list after %.3f s",
            log_eurid(self.eag_id),
            self.first_device_list_seconds,
        )
        self._connection.start_health_checks()
        self._timers.append(
            async_track_time_interval(
                self.hass, self._async_refresh_tick, DEVICE_LIST_REFRESH_INTERVAL
            )
        )
        # The stream's device list carries no ``configuration`` block on real
        # gateways (OPUS-IQ-DOT 1.21.30; phase 21 hardware diagnostics: 0 of
        # 10 covers had a movement time after a stream-first start). Cover
        # movement and rotation times come only from GET /devices, so the
        # metadata refresh runs once before setup returns, so entities start
        # with their movement times. It is not authoritative: live state stays
        # with the stream, and newer telegram metadata is kept (B-5). A failure
        # is only logged; the 30 min refresh tries again. No radio telegram.
        await self._inventory.async_refresh()

    async def async_unload(self) -> None:
        """Stop all background work and mark the gateway unavailable."""
        _LOGGER.debug(
            "Unloading Opus GreenNet coordinator for EAG %s", log_eurid(self.eag_id)
        )
        self._unloaded = True
        self._radio.close()
        self._connection.close()
        self._inventory.close()
        self._pairing.close()
        self._learn_mode.close()
        for cancel in self._timers:
            cancel()
        self._timers.clear()
        self._feedback.close()
        for task in self._tasks:
            task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
            self._tasks.clear()
        await self._connection.async_close()
        await self._inventory.async_close()
        await self._feedback.async_close()
        await self._setting_guards.async_close()
        await self.reception_days.async_close(dt_util.now().date())
        await self.usage.async_close()

    def _apply_system_info(self, document: JsonObject) -> None:
        """Store the gateway information and verify its identity."""
        self.gateway_info = self._verified_system_info(document)
        self.gateway_info_read_at = dt_util.utcnow().isoformat()
        self._log_gateway_versions()

    def _verified_system_info(self, document: JsonObject) -> JsonObject:
        """Read system information and check a reported gateway identity."""
        info = system_info(document)
        eurid = info.get("eurid")
        if isinstance(eurid, str) and eurid.upper() != self.eag_id:
            # The EURID of the other gateway is its default password as well:
            # only its last characters go into the message (and the log).
            raise GatewayMismatchError(
                f"The gateway at {self.client.host} reports another EURID "
                f"(…{eurid[-4:]})"
            )
        return info

    def _gateway_versions(self) -> tuple[object, object, object]:
        """Return firmware, app and API version as the gateway reported them."""
        info = self.gateway_info
        return info.get("version"), info.get("appVersion"), info.get("apiVersion")

    def _log_gateway_versions(self) -> None:
        """Name the gateway versions in the log (support reports include it)."""
        firmware, app, api = self._gateway_versions()
        _LOGGER.info(
            "OPUS gateway versions: firmware=%s app=%s api=%s", firmware, app, api
        )

    def _create_task(
        self, coroutine: Coroutine[object, object, None], name: str
    ) -> asyncio.Task[None]:
        """Own every background operation until unload."""
        task = self.hass.async_create_background_task(
            coroutine, f"{DOMAIN} {log_eurid(self.eag_id)} {name}"
        )
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    # ──────────────────────────────────────────────────────────────────────
    # Event stream
    # ──────────────────────────────────────────────────────────────────────

    @callback
    def _stream_opened(self, connected_at: float) -> None:
        """Note that telegrams arrive again; some may have been missed."""
        self._cover_runs.reports_missed()
        self.last_changes.connected(connected_at)

    @callback
    def _stream_lost(self) -> None:
        """Note that no telegrams arrive until the stream is open again."""
        self._usage_feed.interrupted()

    def stream_diagnostics(self) -> dict[str, object]:
        """Return cached stream facts for diagnostics.

        Reads counters only: no request, no new stream and no radio telegram.
        ``reconnects`` counts streams after the first one that delivered a
        document; attempts that failed before any document are in ``attempts``.
        """
        return {
            **self._connection.diagnostics(),
            "radio_queue_depth": self._radio.queue_depth,
        }

    @callback
    def _handle_document(self, document: WireMapping) -> None:
        """Apply one event stream document, or a part of a device list."""
        header = as_object(document.get("header")) or {}
        content = header.get("content")
        if content == "devices":
            self._inventory.apply_list(document, authoritative=True)
        elif content == "device":
            if (data := as_object(document.get("device"))) is not None:
                if data.get("deleted") is True:
                    # A deletion carries no current state (REST API 5.7).
                    self._inventory.mark_deleted(data)
                    return
                self._telegrams.handle_device(data)
        elif content == "telegram":
            if (telegram := as_object(document.get("telegram"))) is not None:
                self._telegrams.handle(telegram)
        else:
            _LOGGER.debug("Ignoring OPUS stream document of type %r", content)

    # ──────────────────────────────────────────────────────────────────────
    # Device list refresh
    # ──────────────────────────────────────────────────────────────────────

    @callback
    def _async_refresh_tick(self, _now: datetime) -> None:
        # A light that stays on for days reports nothing in between.
        self.usage.save_later()
        if self._refresh_task is None or self._refresh_task.done():
            self._refresh_task = self._create_task(
                self._async_periodic_refresh(), "device list refresh"
            )

    async def _async_periodic_refresh(self) -> None:
        """Run the 30 min reads: gateway information, then the device list."""
        await self._async_refresh_system_info()
        await self._async_refresh_gateway_address()
        await self._catalog.async_retry_product_names()
        await self._inventory.async_refresh()

    async def _async_refresh_gateway_address(self) -> None:
        """Resolve host name and addresses of the gateway for display.

        A local name lookup, no gateway request. Whatever does not resolve is
        None; the sensors are told only when the result changed.
        """
        address = await async_gateway_address(self.hass, self.client.host)
        if self._unloaded or address == self.gateway_address:
            return
        self.gateway_address = address
        async_dispatcher_send(self.hass, f"{SIGNAL_GATEWAY_INFO_UPDATE}_{self.eag_id}")

    async def _async_refresh_system_info(self) -> None:
        """Read ``/system/info`` again for versions and receive statistics.

        A plain gateway read without radio traffic, once per refresh interval
        and never with the health probe. Fields the gateway leaves out keep
        their last value, except the setpoint limits (left out = none set); a
        reply for another gateway is ignored.
        """
        if not self.available:
            return
        try:
            document = await self.client.async_get("/system/info")
        except OpusAuthError:
            self._connection.auth_refused()
            return
        except OpusApiError as err:
            _LOGGER.debug("Could not refresh the OPUS gateway information: %s", err)
            return
        info = system_info(document)
        if not info:
            return
        eurid = info.get("eurid")
        if isinstance(eurid, str) and eurid.upper() != self.eag_id:
            _LOGGER.warning(
                "Ignoring the gateway information of %s: it reports another EURID",
                self.client.host,
            )
            return
        versions = self._gateway_versions()
        gateway_info = {**self.gateway_info, **info}
        # The gateway leaves a setpoint limit out when none is set (REST API
        # 4.1): a missing limit in a valid reply lifts it, unlike other fields.
        for key in GATEWAY_SETPOINT_LIMITS:
            if key not in info:
                gateway_info.pop(key, None)
        self.gateway_info = gateway_info
        self.gateway_info_read_at = dt_util.utcnow().isoformat()
        if self._gateway_versions() != versions:
            self._log_gateway_versions()
        async_dispatcher_send(self.hass, f"{SIGNAL_GATEWAY_INFO_UPDATE}_{self.eag_id}")

    def device_model(self, device: EnOceanDevice) -> str | None:
        """Return the product name with the EEP, or what is known of both."""
        return self._catalog.device_model(device)

    async def async_refresh_rooms(self) -> bool | None:
        """Read the rooms of the known devices from the device list (no radio)."""
        return await self._inventory.async_refresh_rooms()

    async def async_read_device_list(self, *, discover: bool = True) -> JsonObject:
        """Read the gateway's device list, apply its metadata and return it."""
        return await self._inventory.async_read(discover=discover)

    async def async_read_telegrams(self, device_id: str) -> JsonObject:
        """Read the telegrams of one device since the gateway's last restart.

        They come from the gateway's memory, without radio traffic. The list of
        all devices has several megabytes, so it is never read.
        """
        return await self.client.async_get(
            OpusGatewayClient.device_path(device_id, "telegrams")
        )

    # ──────────────────────────────────────────────────────────────────────
    # Devices
    # ──────────────────────────────────────────────────────────────────────

    @property
    def devices(self) -> dict[str, EnOceanDevice]:
        """Return the known devices by ID."""
        return self._inventory.devices

    @property
    def profiles(self) -> dict[tuple[str, ...], DeviceProfile | None]:
        """Return the gateway profiles by announced EEP combination."""
        return self._catalog.profiles

    @property
    def last_vertical_movement_times(self) -> dict[str, dict[int, float]]:
        """Return the last run durations by device and channel (diagnostics)."""
        return self._inventory.last_movement_times

    @property
    def deleted_device_ids(self) -> frozenset[str]:
        """Return the devices the gateway deleted or did not list at the start."""
        return self._inventory.deleted_ids

    def device_deleted_on_gateway(self, device_id: str) -> bool:
        """Return whether the gateway reported this device as deleted."""
        return self._inventory.is_deleted(device_id)

    async def async_adopt_device(self, device_id: str, friendly_id: str) -> None:
        """Take over a device the gateway found (REST API 5.4)."""
        await self._pairing.async_adopt(device_id, friendly_id)

    @callback
    def async_flag_missing_device(self, device_id: str, name: str) -> None:
        """Explain a registered device the gateway did not list at this start."""
        self._inventory.flag_missing(device_id, name)

    @callback
    def _device_discovered(self, device: EnOceanDevice) -> None:
        """Let the platforms create the entities of a new device."""
        async_dispatcher_send(
            self.hass, f"{SIGNAL_DEVICE_DISCOVERED}_{self.eag_id}", device
        )

    @callback
    def _device_listed(
        self, device: EnOceanDevice, functions: list[WireFunction], origin: str
    ) -> None:
        """Take the state the gateway listed for a device."""
        self.last_changes.listed(
            device.device_id, functions, monotonic(), dt_util.utcnow()
        )
        self._feedback.note_position(device, functions, origin)
        self._usage_feed.count(device.device_id, functions, telegram=False, listed=True)

    @callback
    def _device_deleted(self, device_id: str) -> None:
        """End what is under way for a device the gateway deleted."""
        self._cancel_device_commands(device_id)
        # Taught in again it may hang elsewhere. A device that is only missing
        # from a list keeps its days: that is no deletion.
        self.reception_days.forget(device_id, dt_util.now().date())
        # What was counted stays: it belongs to the hardware, not to its place.
        self._usage_feed.interrupted(device_id)

    @callback
    def _availability_changed(self) -> None:
        async_dispatcher_send(self.hass, f"{SIGNAL_AVAILABILITY_UPDATE}_{self.eag_id}")

    @callback
    def async_show_listed_device(self, data: JsonObject) -> None:
        """Show a device as the gateway has just listed it, before the next refresh."""
        self._inventory.apply_device(data, authoritative=False)

    def telegram_received_at(self, device_id: str) -> float | None:
        """Return when a device was heard last, on the monotonic clock."""
        return self._inventory.heard_at(device_id)

    def position_origin(self, device_id: str, channel_id: int) -> str | None:
        """Return where a channel's current position came from (diagnostics)."""
        return self._feedback.position_origin(device_id, channel_id)

    @callback
    def async_forget_device(self, device_id: str) -> None:
        """Discard only this child's state and queued work, without gateway writes."""
        # First, while the device is still known: its run is no longer shown.
        self._cancel_device_commands(device_id)
        self._inventory.forget(device_id)
        self.last_changes.forget(device_id)
        self.reception_days.forget(device_id, dt_util.now().date())
        self.usage.forget(device_id)
        self._setting_guards.forget(device_id)
        self._settings.forget(device_id)
        self._cover_runs.forget(device_id)
        self._feedback.forget(device_id)
        async_dispatcher_send(
            self.hass, f"{SIGNAL_DEVICE_REMOVED}_{self.eag_id}", device_id
        )

    def _cancel_device_commands(self, device_id: str) -> None:
        """Prevent queued commands and estimates from outliving a deletion."""
        self._cover_runs.cancel(device_id)
        self._feedback.cancel(device_id)
        self._sent_commands.forget(device_id)

    def get_device(self, device_id: str) -> EnOceanDevice | None:
        """Get a device by ID."""
        return self.devices.get(device_id)

    def get_devices_by_type(self, entity_type: str) -> list[EnOceanDevice]:
        """Get all devices of a specific entity type."""
        return [
            device
            for device in self.devices.values()
            if device.entity_type == entity_type
        ]

    @callback
    def _dispatch_state(self, device: EnOceanDevice) -> None:
        async_dispatcher_send(
            self.hass,
            f"{SIGNAL_DEVICE_STATE_UPDATE}_{self.eag_id}_{device.device_id}",
            device,
        )

    # ──────────────────────────────────────────────────────────────────────
    # Telegrams
    # ──────────────────────────────────────────────────────────────────────

    @property
    def cover_goals(self) -> dict[tuple[str, int], int]:
        """Return how far open (100 = fully) each moving blind is to be, by channel."""
        return self._feedback.goals

    @property
    def last_cover_runs(self) -> dict[tuple[str, int], CoverRun]:
        """Return the last timed run of each blind, by device and channel."""
        return self._cover_runs.last

    @callback
    def _cover_goals_changed(self) -> None:
        async_dispatcher_send(self.hass, SIGNAL_COVER_GOALS, self.eag_id)

    @callback
    def _command_answered(self, device_id: str, channel: int, answered: bool) -> None:
        """Tell the pages; a report alone does not say the target was reached."""
        async_dispatcher_send(
            self.hass, SIGNAL_COMMAND_ANSWER, self.eag_id, device_id, channel, answered
        )

    async def _async_check_status(
        self, device_id: str, channel: int, still_needed: Callable[[], bool]
    ) -> None:
        """Ask for the status after a command, behind everything else."""
        await self.async_query_device_status(
            device_id, channel, background=True, still_needed=still_needed
        )

    @callback
    def async_listen_to_telegrams(
        self, listener: Callable[[JsonObject], None]
    ) -> Callable[[], None]:
        """Call ``listener`` with every telegram received from now on."""
        return self._telegrams.listen(listener)

    # ──────────────────────────────────────────────────────────────────────
    # Requests
    # ──────────────────────────────────────────────────────────────────────

    def _request_error(self, err: OpusApiError, device_id: str) -> HomeAssistantError:
        """Translate a transport failure for one request."""
        if isinstance(err, OpusAuthError):
            self._connection.auth_refused()
            return request_error(
                "request_rejected", device_id, self.mask_gateway_identifiers(str(err))
            )
        if isinstance(err, OpusTimeoutError):
            return request_error("request_timeout", device_id)
        if isinstance(err, OpusConnectionError):
            return request_error("gateway_unavailable", device_id)
        key = "request_rejected"
        if isinstance(err, OpusResponseError):
            reason = err.reason
            if err.gateway_code is not None:
                key = GATEWAY_ERROR_KEYS.get(err.gateway_code, key)
        else:
            reason = str(err)
        # The reason is shown in the UI and kept as the device's last command
        # error (diagnostics): the gateway text may name the gateway.
        return request_error(key, device_id, self.mask_gateway_identifiers(reason))

    def _request_validity(self, device_id: str) -> RequestValidity:
        """Tie a request to the device and the connection it is queued for."""
        outage = self._connection.outages
        generation = self._inventory.generation(device_id)

        def after_answer() -> None:
            # The gateway answered: only unload or a removed device make the
            # result meaningless. An outage declared meanwhile does not undo
            # an accepted request.
            if self._unloaded or generation != self._inventory.generation(device_id):
                raise request_error("request_cancelled", device_id)

        def before_sending() -> None:
            after_answer()
            if not self.available or outage != self._connection.outages:
                raise request_error("gateway_unavailable", device_id)

        return RequestValidity(before_sending, after_answer)

    @property
    def stored_changes(self) -> int:
        """Return a counter that is odd while a change of stored data is on its way."""
        return self._radio.stored_changes

    def radio_journal(self) -> list[dict[str, object]]:
        """Return the recorded radio requests, oldest first (diagnostics).

        A copy of memory: reading it sends nothing.
        """
        return self._radio_journal.entries()

    def mask_gateway_identifiers(self, text: str) -> str:
        """Hide this gateway's EURID and serial number in a text."""
        return mask_gateway_identifiers(
            text, self.eag_id, self.gateway_info.get("serialNumber")
        )

    @callback
    def async_commands_only(self, active: bool) -> None:
        """Hold back everything but commands while a blind moves on request."""
        self._radio.commands_only(active)

    async def async_send_command(
        self,
        device_id: str,
        functions: Sequence[WireFunction],
        *,
        background: bool = False,
        urgent: bool = False,
        still_needed: Callable[[], bool] | None = None,
        on_sending: Callable[[], None] | None = None,
    ) -> CommandDelivery:
        """Send state functions to a device and wait for the acknowledgement.

        ``background`` marks delayed reconciliation queries, which are only
        sent when no user command or interactive query is waiting. ``urgent``
        gives a query the priority of a command.
        ``still_needed`` is checked right before sending; a superseded request
        is dropped without being sent. ``on_sending`` is called when it goes out.
        A command given by hand that waited too long behind a long request is
        dropped. One of an automation and a stop are sent late rather than never,
        unless a newer command for the same output waits by then: that one is sent
        instead, whoever gave it.

        A stop or a status query is not queued a second time while the same one
        waits: it ends with that one.

        A deferred command (status 201) gets no estimate and no status
        queries: until the device fetches the telegram, a query would be
        deferred as well, and the stream delivers the device's report later.
        """
        keys = {function.get("key") for function in functions}
        if background:
            priority = PRIORITY_BACKGROUND
        elif KEY_QUERY in keys and not urgent:
            priority = PRIORITY_QUERY
        else:
            priority = PRIORITY_COMMAND
        # One with a condition of its own stands for itself only.
        if (
            still_needed is not None
            or on_sending is not None
            or not keys & {KEY_STOP, KEY_QUERY}
        ):
            sending = self._prepare(device_id, functions, still_needed)
            sending.on_sending = on_sending
            return await self._async_run(sending, priority)
        shared = self._same_waiting(device_id, functions, priority)
        if shared is None:
            sending = self._prepare(device_id, functions, None)
            # Queued at once, like a command without a task of its own.
            task = asyncio.create_task(
                self._async_run(sending, priority), eager_start=True
            )
            shared = _Shared(
                sending, priority, self._radio.validity(device_id).before_sending, task
            )
            self._shared.setdefault(device_id, []).append(shared)
        return await self._async_result(shared)

    async def _async_result(self, shared: _Shared) -> CommandDelivery:
        """Wait for a request together with everybody else who asked for it.

        It keeps its place while anybody waits for it, whoever asked first.
        """
        shared.callers += 1
        try:
            await asyncio.wait({shared.task})
        finally:
            shared.callers -= 1
            if not shared.callers:
                self._forget(shared)
                if shared.task.cancel():
                    await asyncio.wait({shared.task})
        return shared.task.result()

    def _forget(self, shared: _Shared) -> None:
        device_id = shared.sending.device_id
        left = [one for one in self._shared[device_id] if one is not shared]
        if left:
            self._shared[device_id] = left
        else:
            del self._shared[device_id]

    def _same_waiting(
        self, device_id: str, functions: Sequence[WireFunction], priority: int
    ) -> _Shared | None:
        """Return the same stop or status query if that still waits for the radio.

        After a command that was given in between it would come too early, and one
        from before an outage is not sent any more.
        """
        pending = self._pending.get(device_id)
        newest = pending[-1].number if pending else 0
        for shared in self._shared.get(device_id, ()):
            sending = shared.sending
            if (
                sending.number >= newest
                and not sending.in_flight
                and not shared.task.done()
                and shared.priority == priority
                and list(sending.functions) == list(functions)
            ):
                try:
                    shared.still_valid()
                except HomeAssistantError:
                    continue
                return shared
        return None

    def _prepare(
        self,
        device_id: str,
        functions: Sequence[WireFunction],
        still_needed: Callable[[], bool] | None,
    ) -> _Sending:
        return _Sending(
            next(self._request_numbers),
            device_id,
            functions,
            any(function.get("key") == KEY_QUERY for function in functions),
            still_needed,
            self._radio.seconds_of_others(),
        )

    def _is_replaced(self, sending: _Sending) -> bool:
        """Return whether a newer command is to be sent instead of a late one.

        The newer ones for the output must not expire then: an older command
        would have the last word.
        """
        waited = self._radio.seconds_of_others() - sending.others
        if sending.is_query or waited <= radio.COMMAND_MAX_QUEUE_SECONDS:
            return False
        pending = self._pending[sending.device_id]
        channel = protocol.channel_from_functions(sending.functions)
        newer = [
            other
            for other in pending[pending.index(sending) + 1 :]
            if protocol.channel_from_functions(other.functions) == channel
            # Dropped without a word if it is not wanted any more by then.
            and other.still_needed is None
        ]
        for other in newer:
            other.send_late = True
        if sending.still_needed is not None:
            return False
        for other in newer:
            if command_replaces(other.functions, sending.functions):
                return True
            # Blocked or released in between: the order matters.
            if not _MOVES_OR_SWITCHES & {item.get("key") for item in other.functions}:
                return False
        return False

    async def _async_run(self, sending: _Sending, priority: int) -> CommandDelivery:
        """Queue one request, send it and note what came of it."""
        device_id, functions = sending.device_id, sending.functions
        is_query, still_needed = sending.is_query, sending.still_needed
        device = self.get_device(device_id)
        fields_by_channel = protocol.command_fields_by_channel(functions, device)
        revisions: dict[tuple[int, str], int] = {}
        started_movements: dict[int, CoverMovement] = {}
        sent_at: list[float] = []
        previous_commands: dict[int, tuple[int, str | None]] = {}
        body = {"state": {"functions": list(functions)}}
        _LOGGER.debug("Sending command to OPUS device %s: %s", device_id, body)

        @callback
        def snapshot_feedback() -> None:
            # Runs while owning the request slot, immediately before sending.
            # Feedback for an earlier queued command cannot confirm this one.
            if still_needed is not None and not still_needed():
                raise request_error("request_cancelled", device_id, SUPERSEDED)
            if self._is_replaced(sending):
                raise _Replaced
            sending.in_flight = True
            self._sent_commands.request_started(device_id)
            sent_at.append(monotonic())
            if sending.on_sending is not None:
                sending.on_sending()
            if not is_query:
                # Recorded before the answer: a command without one may have
                # reached the device.
                for channel_id in fields_by_channel:
                    previous_commands[channel_id] = self.last_command(
                        device_id, channel_id
                    )
                    self._last_commands[device_id, channel_id] = (
                        next(self._command_numbers),
                        output_value(functions),
                    )
            if is_query:
                default = protocol.channel_from_functions(functions)
                if default is not None:
                    self._cover_runs.mark_queried(device_id, default, sent_at[0])
                    self.last_changes.queried(device_id, default, sent_at[0])
                    self.usage.queried(device_id, default)
            else:
                self._sent_commands.sending(device_id, functions)
                self.last_changes.commanded(
                    device_id, functions, ChangeSource.HOME_ASSISTANT, sent_at[0]
                )
            started_movements.update(
                self._feedback.start_movements(device, functions, only_new=True)
            )
            for movement in started_movements.values():
                movement.accepted = False
            revisions.update(
                {
                    (channel_id, field): self._feedback.revision(
                        device_id, channel_id, field
                    )
                    for channel_id, fields in fields_by_channel.items()
                    for field in fields
                }
            )

        if not is_query:
            self._pending.setdefault(device_id, []).append(sending)
        try:
            try:
                response = await self._radio.async_request(
                    device_id,
                    lambda: self.client.async_put(
                        OpusGatewayClient.device_path(device_id, "state"), body
                    ),
                    priority=priority,
                    kind="status_query" if is_query else "command",
                    values=journal_values(functions),
                    before_send=snapshot_feedback,
                    urgency=command_urgency(functions),
                    move=blind_move(functions),
                    sent_late=lambda: sending.send_late,
                    expires=COMMANDED_BY_HAND.get()
                    and not any(
                        function.get("key") in (KEY_QUERY, KEY_STOP)
                        for function in functions
                    ),
                )
            except _Replaced:
                _LOGGER.debug(
                    "A late command to OPUS device %s was replaced by a newer one",
                    device_id,
                )
                return CommandDelivery.REPLACED
            except HomeAssistantError as err:
                if sent_at and certainly_refused(err):
                    # The device never got it. The radio slot was held since
                    # the entry was made, so no newer one can be lost.
                    self.last_changes.refused(device_id, functions, sent_at[0])
                    for channel_id, previous in previous_commands.items():
                        self._last_commands[device_id, channel_id] = previous
                if err.translation_key in REQUEST_REJECTED_KEYS and device is not None:
                    device.last_command_error = (
                        err.translation_placeholders or {}
                    ).get("reason") or "rejected"
                    # A rejected cover command can repeat an accepted move.
                    # The exception handler below cleans up only moves this
                    # request started. Keep checks for earlier moves intact.
                    if device.entity_type != "cover" or is_query:
                        self._feedback.cancel_checks(device_id)
                    self._dispatch_state(device)
                elif err.translation_key == "request_timeout":
                    # A missing acknowledgement only fails this entity action.
                    _LOGGER.warning(
                        "OPUS device %s did not acknowledge a %s within the timeout",
                        log_text(device_id),
                        "status query" if is_query else "command",
                    )
                raise
            for channel_id in protocol.stopped_channels(functions):
                self._feedback.stop_accepted(device_id, channel_id)
            delivery = (
                CommandDelivery.DEFERRED
                if response_status(response)
                in (SOFT_SMART_ACK_STATUS, TARGET_STATE_STATUS)
                else CommandDelivery.SENT
            )
            if delivery is CommandDelivery.DEFERRED:
                _LOGGER.debug(
                    "OPUS gateway queued the command for %s until the device "
                    "wakes up (SoftSmartAck)",
                    device_id,
                )
                for channel_id, movement in started_movements.items():
                    self._feedback.withdraw_movement(device_id, channel_id, movement)
                started_movements.clear()
                fields_by_channel = {}
            if device is not None:
                if delivery is CommandDelivery.SENT and sent_at:
                    self._cover_runs.start(device, functions, sent_at[0])
                if device.last_command_error is not None:
                    device.last_command_error = None
                    self._dispatch_state(device)
                for channel_id, fields in fields_by_channel.items():
                    unconfirmed = {
                        field
                        for field in fields
                        if self._feedback.revision(device_id, channel_id, field)
                        == revisions[channel_id, field]
                    }
                    if unconfirmed:
                        self._feedback.expect(device_id, channel_id, fields=unconfirmed)
                for channel_id, movement in started_movements.items():
                    self._feedback.accept_movement(device_id, channel_id, movement)
        except BaseException:
            for channel_id, movement in started_movements.items():
                if self._feedback.withdraw_movement(device_id, channel_id, movement):
                    self._feedback.cancel_checks(device_id, channel_id)
            for channel_id in protocol.stopped_channels(functions):
                self._feedback.stop_failed(device_id, channel_id)
            raise
        else:
            return delivery
        finally:
            if not is_query:
                pending = self._pending[device_id]
                pending.remove(sending)
                if not pending:
                    del self._pending[device_id]
            if sent_at:
                self._sent_commands.was_sent(
                    device_id, functions, monotonic(), is_query=is_query
                )
            if sending.in_flight:
                self._sent_commands.request_ended(device_id)

    def _with_channel_if_needed(
        self,
        device_id: str,
        functions: Sequence[WireFunction],
        channel: int,
    ) -> list[WireFunction]:
        """Prepend the mandatory selector for multi-channel actuator commands."""
        device = self.get_device(device_id)
        if channel > 0 or (device is not None and device.channel_count > 1):
            return [{"key": KEY_CHANNEL, "value": str(channel)}, *functions]
        return list(functions)

    def _dim_functions(
        self, device_id: str, dim_value: int, *, transition: bool
    ) -> list[WireFunction]:
        """Return a dim command, with the ramping mode where the device has one."""
        functions: list[WireFunction] = [{"key": KEY_DIMMER, "value": str(dim_value)}]
        device = self.get_device(device_id)
        if device is not None and device.supports_ramping_mode:
            functions.append(
                {
                    "key": KEY_RAMPING_MODE,
                    "value": RAMPING_MODE_FADE if transition else RAMPING_MODE_SWITCH,
                }
            )
        return functions

    def output_command(
        self, device_id: str, channel: int, level: bool | int
    ) -> list[WireFunction]:
        """Return the command for one output: on/off, or a dimmer's percentage."""
        functions: list[WireFunction]
        if isinstance(level, bool):
            functions = [{"key": KEY_SWITCH, "value": "on" if level else "off"}]
        else:
            functions = self._dim_functions(device_id, level, transition=False)
        return self._with_channel_if_needed(device_id, functions, channel)

    def set_radio_hold(self, hold: RadioHold) -> None:
        """Hold back requests that would delay a command that must follow soon."""
        self._radio.set_hold(hold)

    def feedback_revision(self, device_id: str, channel: int, field: str) -> int:
        """Return a counter that changes with every device report of a field."""
        return self._feedback.revision(device_id, channel, field)

    def last_command(self, device_id: str, channel: int) -> tuple[int, str | None]:
        """Return the rising number and the output value of the last command sent."""
        return self._last_commands.get((device_id, channel), (0, None))

    async def async_turn_on(
        self,
        device_id: str,
        channel: int = 0,
        brightness: int | None = None,
        is_dimmable: bool = False,
        *,
        transition: bool = False,
    ) -> CommandDelivery:
        """Turn on a switch or light.

        Dimmers use dimValue, not switch (OPUS reference section 5.3).
        ``transition`` keeps the dimmer's own fade instead of switching at once.
        """
        functions: list[WireFunction]
        if brightness is not None or is_dimmable:
            functions = self._dim_functions(
                device_id,
                100 if brightness is None else brightness,
                transition=transition,
            )
        else:
            functions = [{"key": "switch", "value": "on"}]
        return await self.async_send_command(
            device_id, self._with_channel_if_needed(device_id, functions, channel)
        )

    async def async_turn_off(
        self,
        device_id: str,
        channel: int = 0,
        is_dimmable: bool = False,
        *,
        transition: bool = False,
    ) -> CommandDelivery:
        """Turn off a switch or light (dimmers: dimValue 0)."""
        functions: list[WireFunction]
        if is_dimmable:
            functions = self._dim_functions(device_id, 0, transition=transition)
        else:
            functions = [{"key": "switch", "value": "off"}]
        return await self.async_send_command(
            device_id, self._with_channel_if_needed(device_id, functions, channel)
        )

    async def async_set_cover_position(
        self,
        device_id: str,
        position: int,
        channel: int = 0,
        repositioning: str | None = None,
        angle: int | None = None,
        *,
        still_needed: Callable[[], bool] | None = None,
    ) -> CommandDelivery:
        """Set OPUS position (0 = open, 100 = closed).

        ``repositioning`` (D2-05 "Go to Position and Angle") makes the blind
        drive to an end position first (``firstUp``/``firstDown``) and so
        recalibrates its position tracking; ``direct`` is the default.
        ``angle`` (0-100) is sent in the same command, so the blind receives
        position and slat angle in one telegram.
        """
        functions: list[WireFunction] = [{"key": "position", "value": str(position)}]
        if angle is not None:
            functions.append({"key": KEY_ANGLE, "value": str(angle)})
        if repositioning is not None:
            functions.append({"key": KEY_REPOSITIONING, "value": repositioning})
        return await self.async_send_command(
            device_id,
            self._with_channel_if_needed(device_id, functions, channel),
            still_needed=still_needed,
        )

    async def async_set_handle_unlock(
        self,
        device_id: str,
        *,
        allowed: bool,
    ) -> CommandDelivery:
        """Unlock (``allowed``) or lock (``notAllowed``) a HOPPE AutoLock handle.

        The handle sleeps between uses; the gateway then queues the answer
        (201, SoftSmartAck) until the handle wakes up, e.g. when its button
        is pressed.

        Other reports of the handle say nothing about the stored answer. Without
        a clear result it is unknown until the gateway was asked: an unlocked
        handle must not look locked.
        """
        functions: list[WireFunction] = [
            {
                "key": KEY_UNLOCK,
                "value": UNLOCK_ALLOWED if allowed else UNLOCK_NOT_ALLOWED,
            }
        ]
        device = self.get_device(device_id)
        if device is None:
            return await self.async_send_command(device_id, functions)
        channel = device.get_or_create_channel(DEFAULT_CHANNEL)
        sent_with: float | None = None

        def sending() -> None:
            nonlocal sent_with
            sent_with = channel.unlock_allowed_at

        try:
            delivery = await self.async_send_command(
                device_id, functions, on_sending=sending
            )
        except (HomeAssistantError, asyncio.CancelledError) as err:
            if sent_with is not None and not (
                isinstance(err, HomeAssistantError) and certainly_refused(err)
            ):
                channel.set_unlock_allowed(None)
                self._inventory.read_unlock_answer(device_id)
            raise
        # The gateway stores the answer at once (200/201/202), even while the
        # handle sleeps; it takes effect at the handle's next request.
        if sent_with is None or sent_with == channel.unlock_allowed_at:
            channel.set_unlock_allowed(allowed)
        else:
            # It reported one meanwhile, and only it knows which was later.
            self._inventory.read_unlock_answer(device_id)
        return delivery

    async def async_set_cover_locking_mode(
        self, device_id: str, locking_mode: str, channel: int = 0
    ) -> CommandDelivery:
        """Set the blockage of a blind (``block`` or ``unblock``).

        Position and angle keep their profile default ``noChange``.
        """
        functions: list[WireFunction] = [
            {"key": KEY_LOCKING_MODE, "value": locking_mode}
        ]
        return await self.async_send_command(
            device_id, self._with_channel_if_needed(device_id, functions, channel)
        )

    async def async_set_cover_tilt(
        self, device_id: str, tilt: int, channel: int = 0
    ) -> CommandDelivery:
        """Set cover tilt angle."""
        functions: list[WireFunction] = [{"key": "angle", "value": str(tilt)}]
        return await self.async_send_command(
            device_id, self._with_channel_if_needed(device_id, functions, channel)
        )

    async def async_stop_cover(
        self,
        device_id: str,
        channel: int = 0,
        *,
        still_needed: Callable[[], bool] | None = None,
    ) -> CommandDelivery:
        """Stop cover movement.

        Only for a stop nobody pressed: ``still_needed`` tells right before the
        sending whether the blind is still on the run that is to be stopped.
        """
        self._feedback.prepare_stop(device_id, channel)
        functions: list[WireFunction] = [{"key": KEY_STOP, "value": "true"}]
        return await self.async_send_command(
            device_id,
            self._with_channel_if_needed(device_id, functions, channel),
            still_needed=still_needed,
        )

    async def async_query_device_status(
        self,
        device_id: str,
        channel: int = 0,
        *,
        background: bool = False,
        urgent: bool = False,
        still_needed: Callable[[], bool] | None = None,
    ) -> CommandDelivery:
        """Query the current device status."""
        functions: list[WireFunction] = [{"key": KEY_QUERY, "value": "status"}]
        return await self.async_send_command(
            device_id,
            self._with_channel_if_needed(device_id, functions, channel),
            background=background,
            urgent=urgent,
            still_needed=still_needed,
        )

    async def async_set_climate_setpoint(
        self, device_id: str, temperature: float
    ) -> CommandDelivery:
        """Set the temperature setpoint for a climate device."""
        return await self.async_send_command(
            device_id, [{"key": "temperatureSetpoint", "value": str(temperature)}]
        )

    async def async_set_climate_mode(
        self, device_id: str, mode: str
    ) -> CommandDelivery:
        """Set the heater mode for a climate device."""
        return await self.async_send_command(
            device_id, [{"key": "heaterMode", "value": mode}]
        )

    # ReCom service requests

    async def async_get_device_configuration(
        self, device_id: str, *, priority: int = PRIORITY_QUERY
    ) -> JsonObject:
        """Read the configuration stored on a device."""
        return await self._settings.async_get_device_configuration(
            device_id, priority=priority
        )

    def _require_write_access(self, device_id: str) -> None:
        """Refuse to write a device setting while write access is off."""
        if self._write_access_allowed is not None and not self._write_access_allowed():
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="write_access_disabled",
                translation_placeholders={"device_id": device_id},
            )

    async def async_delete_gateway_device(
        self, device_id: str, *, force: bool = False
    ) -> None:
        """Delete a device on the gateway (REST API 5.4)."""
        await self._pairing.async_delete(device_id, force=force)

    async def async_add_device(
        self, iot_label: str, friendly_id: str, device_id: str
    ) -> bool:
        """Create a device on the gateway from its IoT label (REST API 5.4)."""
        return await self._pairing.async_add(iot_label, friendly_id, device_id)

    async def async_set_device_configuration(
        self, device_id: str, config: WireMapping, *, check: bool = False
    ) -> None:
        """Write a configuration; ``check`` asks the device before what it takes."""
        if check:
            await self._settings.async_check_device_configuration(device_id, config)
        await self._settings.async_set_device_configuration(device_id, config)

    @property
    def learn_mode_ends_at(self) -> datetime | None:
        """Return when learn mode ends, None while it is not known to be on."""
        return self._learn_mode.ends_at

    async def async_set_learn_mode(
        self, active: bool, *, clean_up: bool = False
    ) -> None:
        """Start or end the learn mode of the gateway (see ``LearnMode``)."""
        await self._learn_mode.async_set(active, clean_up=clean_up)

    async def async_reread_device_settings(
        self, device_id: str, *, priority: int = PRIORITY_QUERY
    ) -> None:
        """Read the settings stored on a device and show them."""
        await self._settings.async_reread_device_settings(device_id, priority=priority)

    def setting_lock(self, device_id: str) -> asyncio.Lock:
        """Return the lock that keeps two changes of a device's settings apart."""
        return self._settings.setting_lock(device_id)

    async def async_read_and_show_settings(
        self, device_id: str, written: Iterable[str] = ()
    ) -> JsonObject:
        """Read the settings of a device for a gateway restore and show them."""
        return await self._settings.async_read_and_show_settings(device_id, written)

    async def async_restore_setting_guards(
        self, store: Store[StoredSettingGuards]
    ) -> None:
        """Take the protection saved before the last restart, and keep it saved."""
        await self._setting_guards.async_restore(store)

    async def async_set_device_parameter(
        self,
        device_id: str,
        key: str,
        value: float,
        *,
        step: float,
        minimum: float = 0,
    ) -> None:
        """Write one numeric parameter and show it only once the device confirms."""
        await self._settings.async_set_device_parameter(
            device_id, key, value, step=step, minimum=minimum
        )

    async def async_set_device_option(
        self, device_id: str, key: str, option: str
    ) -> None:
        """Write one text setting and show it only once the device confirms."""
        await self._settings.async_set_device_option(device_id, key, option)

    async def async_set_blind_times(
        self,
        device_id: str,
        times: Mapping[str, float],
        *,
        before_write: Callable[[], None] | None = None,
    ) -> None:
        """Write times that belong together in one request and read them back."""
        await self._settings.async_set_blind_times(
            device_id, times, before_write=before_write
        )

    async def async_get_repeater_state(
        self, device_id: str, *, priority: int = PRIORITY_QUERY
    ) -> JsonObject:
        """Read the repeater mode of a device (``GET .../repeaterState``)."""
        return await self._settings.async_get_repeater_state(
            device_id, priority=priority
        )

    async def async_get_device_calendar(self, device_id: str) -> JsonObject:
        """Read the calendar of a heating zone (``GET .../calendar``)."""
        return await self._settings.async_get_device_calendar(device_id)

    async def async_get_device_parameters(self, device_id: str) -> JsonObject:
        """Read the configurable parameters a device supports."""
        return await self._settings.async_get_device_parameters(device_id)

    async def async_get_device_key_overrides(self, device_id: str) -> JsonObject:
        """Read the measurement corrections of a device (read only)."""
        return await self._settings.async_get_device_key_overrides(device_id)

    async def async_rename_gateway_device(
        self, device_id: str, friendly_id: str
    ) -> None:
        """Give a device a name on the gateway; sent once, never repeated."""
        await self._settings.async_rename_gateway_device(device_id, friendly_id)

    async def async_set_device_link_tables(
        self, device_id: str, tables: JsonObject
    ) -> None:
        """Write the link tables of a device; sent once, never repeated."""
        await self._links.async_set_device_link_tables(device_id, tables)

    async def async_get_device_link_tables(
        self, device_id: str, *, mask: bool = True
    ) -> JsonObject:
        """Read the link tables stored on a device."""
        return await self._links.async_get_device_link_tables(device_id, mask=mask)

    async def async_get_link_rules(self, device_id: str) -> JsonObject:
        """Read which links a device accepts (``GET .../linkTablesMetadata``)."""
        return await self._links.async_get_link_rules(device_id)

    async def async_get_device_link_table_capacity(self, device_id: str) -> JsonObject:
        """Read how many entries the link tables of a device hold (read only)."""
        return await self._links.async_get_device_link_table_capacity(device_id)
