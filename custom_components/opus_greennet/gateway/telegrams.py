"""What the event stream tells about devices: their reports and all commands."""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from time import monotonic, time

from homeassistant.core import callback
from homeassistant.util import dt as dt_util

from .. import protocol
from ..const import (
    KEY_ANGLE,
    KEY_CHANNEL,
    KEY_POSITION,
    KEY_QUERY,
    KEY_REPOSITIONING,
    KEY_ROTATION_TIME,
    KEY_VERTICAL_MOVEMENT_TIME,
    LINKABLE_ENTITY_TYPES,
    VALUE_UNKNOWN,
)
from ..enocean_device import EnOceanDevice, RemanSession
from ..last_change import ChangeSource, ChangeTracker
from ..reception_days import ReceptionDays
from ..usage import UsageCounter
from ..wire import JsonObject, WireFunction, WireMapping, as_object, object_items
from .cover_runs import CoverRunTimer
from .feedback import CommandFeedback
from .inventory import DeviceInventory
from .radio_journal import RadioJournal
from .sent_commands import SentCommands
from .usage_feed import UsageFeed

_LOGGER = logging.getLogger(__name__)


def _is_timed_parameter(function: WireFunction) -> bool:
    """Return whether a command sets a cover movement or rotation duration.

    The device list reports these times in seconds; the D2-05-00 "Set
    parameters" command of another controller uses milliseconds. Only a
    positive number has a unit; zero and ``noRotation`` mean no rotation in
    both and stay usable.
    """
    if function.get("key") not in (KEY_ROTATION_TIME, KEY_VERTICAL_MOVEMENT_TIME):
        return False
    number = EnOceanDevice._parse_number(function.get("value"))
    return number is not None and number > 0


class TelegramReader:
    """Apply telegrams and reports to the devices. It sends nothing itself."""

    def __init__(
        self,
        inventory: DeviceInventory,
        feedback: CommandFeedback,
        runs: CoverRunTimer,
        sent: SentCommands,
        journal: RadioJournal,
        *,
        changes: ChangeTracker,
        usage: UsageCounter,
        usage_feed: UsageFeed,
        reception_days: ReceptionDays,
        show: Callable[[EnOceanDevice], None],
    ) -> None:
        """Initialize without a listener. ``show`` tells the entities of a device."""
        self._inventory = inventory
        self._feedback = feedback
        self._runs = runs
        self._sent = sent
        self._journal = journal
        self._changes = changes
        self._usage = usage
        self._usage_feed = usage_feed
        self._reception_days = reception_days
        self._show = show
        # Whoever wants every received telegram, in the order they came.
        self._listeners: dict[Callable[[JsonObject], None], None] = {}

    def diagnostics(self) -> dict[str, object]:
        """Return counts of what this part holds: no identifier, no request."""
        return {"listeners": len(self._listeners)}

    @callback
    def handle_device(self, data: JsonObject) -> None:
        """Apply the document of a single changed device.

        It is live feedback, unlike a list.
        """
        if protocol.is_device_id(device_id := data.get("deviceId")):
            states = protocol.device_state_functions(data)
            self._feedback.confirm(device_id, states)
            self._changes.reported(
                device_id, states, monotonic(), dt_util.utcnow(), telegram=False
            )
            self._usage_feed.count(device_id, states, telegram=False)
        self._inventory.apply_device(
            data, authoritative=True, position_origin="reported"
        )

    @callback
    def listen(self, listener: Callable[[JsonObject], None]) -> Callable[[], None]:
        """Call ``listener`` with every telegram received from now on.

        That includes senders nobody knows, whose address must not be passed on
        or logged. The result ends it; it may be called more than once.
        """
        self._listeners[listener] = None

        @callback
        def stop() -> None:
            self._listeners.pop(listener, None)

        return stop

    @callback
    def _report_telegram(self, telegram: JsonObject) -> None:
        for listener in list(self._listeners):
            try:
                listener(telegram)
            except Exception:
                # The stream and the state of the devices matter more.
                _LOGGER.exception("A listener to OPUS telegrams failed")

    @callback
    def handle(self, telegram: JsonObject) -> None:
        """Apply one radio telegram.

        ``from`` telegrams are device reports. ``to`` telegrams are commands
        the gateway sent: from HomeKit, the gateway's own logic or this
        integration. Commands from elsewhere update state optimistically and
        are verified by delayed status queries; this integration's own
        commands are left to the entity, which applies its estimate after
        the acknowledgement.
        """
        received_at = monotonic()
        device_id = telegram.get("deviceId")
        direction = telegram.get("direction")
        if not protocol.is_device_id(device_id) or direction not in ("from", "to"):
            return
        if (session_end := protocol.reman_session_end(telegram)) is not None:
            self._apply_reman_session_end(device_id, session_end)
            return
        is_outbound = direction == "to"
        if not is_outbound:
            self._report_telegram(telegram)
        raw_functions = telegram.get("functions")
        single = as_object(raw_functions)
        known = self._inventory.devices.get(device_id)
        several = known is not None and known.channel_count > 1
        functions: list[WireFunction] = [
            function
            for function in ([single] if single else object_items(raw_functions))
            if isinstance(function.get("key"), str)
            and (
                function.get("value") is not None
                # Without a readable channel nothing tells which output is meant.
                or (function["key"] == KEY_CHANNEL and several)
            )
        ]
        if is_outbound and self._sent.is_waiting(device_id):
            self._note_foreign_command(device_id, functions, received_at)
            return
        if is_outbound:
            if known is not None and any(
                function.get("key") == KEY_QUERY for function in functions
            ):
                # Whoever asked: the answer is no arrival time.
                queried = protocol.channel_from_functions(functions)
                if queried is not None:
                    self._runs.mark_queried(device_id, queried, received_at)
                    self._changes.queried(device_id, queried, received_at)
                    self._usage.queried(device_id, queried)
            functions = protocol.outbound_state_functions(functions)
            if not protocol.has_target_state(functions):
                return
            if self._sent.is_echo(device_id, functions, received_at):
                return
        if not functions:
            return

        device = self._inventory.devices.get(device_id)
        if device is None:
            self._inventory.lookup_unknown(device_id)
            return

        if device.entity_type in LINKABLE_ENTITY_TYPES:
            if is_outbound:
                self._note_command(device_id, functions, received_at)
            else:
                self._changes.reported(
                    device_id, functions, received_at, dt_util.utcnow()
                )
        if not is_outbound:
            self._usage_feed.count(device_id, functions)
            self._feedback.confirm(device_id, functions)
        applied = functions
        if is_outbound:
            self._runs.start(device, functions, received_at)
            estimated = self._feedback.start_movements(device, functions)
            default = protocol.channel_from_functions(functions)
            applied = [
                function
                for function in functions
                if not (
                    function.get("key") == KEY_POSITION
                    and protocol.function_channel(function, default) in estimated
                )
                # The drive mode only shapes the run estimates above.
                and function.get("key") != KEY_REPOSITIONING
                # A command target of "unknown" is no report of the device.
                and not (
                    function.get("key") in (KEY_POSITION, KEY_ANGLE)
                    and function.get("value") == VALUE_UNKNOWN
                )
                and not _is_timed_parameter(function)
            ]
        update: dict[str, object] = {"functions": applied}
        if not is_outbound:
            # Only a received telegram tells when the device was last heard
            # and how strong it was; sent telegrams report dbm 0.
            update["timestamp"] = telegram.get("timestamp")
            update["telegramInfo"] = telegram.get("telegramInfo")
            self._inventory.heard(device_id, received_at)
            device.reception.add(telegram.get("telegramInfo"), dt_util.utcnow())
            self._reception_days.add(
                device_id, telegram.get("telegramInfo"), dt_util.now().date()
            )
        device.update_from_telegram(update, outbound=is_outbound)
        # A foreign command is applied optimistically; a device report is
        # feedback (diagnostics only).
        self._feedback.note_position(
            device, applied, "estimated" if is_outbound else "reported"
        )
        if not is_outbound and protocol.has_operational_state(functions):
            device.last_command_error = None

        source = "telegram/to" if is_outbound else "telegram/from"
        self._mark_and_log_dispatch(device, source, received_at, telegram)
        self._show(device)
        # Event entities consume button fields synchronously during the
        # dispatch above. Clear them so later dispatches cannot replay them.
        device.clear_button_occurrence()

        if is_outbound:
            for channel_id, fields in protocol.command_fields_by_channel(
                functions, device
            ).items():
                self._feedback.expect(device_id, channel_id, fields=fields)

    def _note_foreign_command(
        self, device_id: str, received: Sequence[WireFunction], now: float
    ) -> None:
        """Note a request from elsewhere while one of ours is waiting."""
        device = self._inventory.devices.get(device_id)
        if device is None or device.entity_type not in LINKABLE_ENTITY_TYPES:
            return
        if (
            any(function.get("key") == KEY_QUERY for function in received)
            and (channel := protocol.channel_from_functions(received)) is not None
        ):
            self._runs.mark_queried(device_id, channel, now)
            self._changes.queried(device_id, channel, now)
            self._usage.queried(device_id, channel)
        functions = protocol.outbound_state_functions(received)
        if protocol.has_target_state(functions) and not self._sent.is_echo(
            device_id, functions, now
        ):
            self._note_command(device_id, functions, now)

    def _note_command(
        self, device_id: str, functions: Sequence[WireFunction], now: float
    ) -> None:
        """Note a command of another controller.

        A command of ours was noted when it was sent.
        """
        if self._sent.is_from_elsewhere(device_id, functions, now):
            self._changes.commanded(
                device_id, functions, ChangeSource.OTHER_CONTROLLER, now
            )

    def _apply_reman_session_end(
        self, device_id: str, session_end: protocol.RemanSessionEnd
    ) -> None:
        """Record how a remote management session with a device ended.

        The gateway reports the end once per session. It tells how a settings
        read or write over the radio ended, for example one whose HTTP answer
        was unclear; it is no state of the device, so channels, signal and
        last-seen time stay as they are and nothing is sent again. A device
        this integration does not know is not looked up for it.
        """
        device = self._inventory.devices.get(device_id)
        if device is None:
            return
        outcome = session_end.result or "unknown"
        self._journal.note(
            device_id, "reman_session", outcome=outcome, dbm=session_end.dbm
        )
        _LOGGER.debug(
            "OPUS remote management session for %s ended: %s (dbm %s)",
            device_id,
            outcome,
            session_end.dbm,
        )
        if session_end.result is None:
            # An unknown status says nothing; the known result stays.
            return
        device.reman_session = RemanSession(
            result=session_end.result,
            dbm=session_end.dbm,
            ended_at=dt_util.utcnow(),
        )
        self._show(device)

    def _mark_and_log_dispatch(
        self,
        device: EnOceanDevice,
        source: str,
        received_at: float,
        telegram: WireMapping,
    ) -> None:
        """Stamp a device update and log the gateway-to-HA latency."""
        device.last_update_source = source
        device.last_update_received_monotonic = received_at
        device.last_update_dispatched_monotonic = monotonic()
        if not _LOGGER.isEnabledFor(logging.DEBUG):
            return
        sent_at = protocol.telegram_timestamp(telegram.get("timestamp"))
        _LOGGER.debug(
            "OPUS %s %s (%s): %s gateway_to_ha_ms=%s",
            source,
            device.friendly_id,
            device.device_id,
            telegram.get("functions"),
            "unknown" if sent_at is None else f"{(time() - sent_at) * 1000:.0f}",
        )
