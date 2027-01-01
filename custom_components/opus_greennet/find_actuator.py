"""Find an actuator by switching it over briefly.

One run asks the actuator for its state, switches the output over, waits a
moment and restores the state the actuator had reported. Without a fresh report
nothing is switched, because the state to restore would be a guess.

The run belongs to the config entry, not to the dialog that started it: closing
the dialog, unloading the entry or stopping Home Assistant never leaves the
actuator switched over as long as the gateway still takes commands. Restoring
sets an absolute state, so unlike other commands it is repeated until the
actuator confirms it. If that fails, a notice under Repairs names the actuator
and the state it had. Only an abrupt end of Home Assistant (power failure)
within those seconds cannot be handled.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from time import monotonic
from typing import Final

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .alarm_outputs import async_alarm_outputs_anywhere, async_is_alarm_anywhere
from .api import OpusConnectionError, OpusResponseError, RadioHold
from .const import (
    CONF_FIND_EXCLUDED,
    DOMAIN,
    ISSUE_DATA_CONFIG_ENTRY_ID,
    KEY_DIMMER,
    KEY_SWITCH,
    log_text,
    markdown_text,
)
from .coordinator import (
    SIGNAL_AVAILABILITY_UPDATE,
    SIGNAL_DEVICE_STATE_UPDATE,
    OpusGreenNetCoordinator,
    certainly_refused,
    output_value,
)
from .enocean_device import EnOceanDevice
from .wire import WireFunction

_LOGGER = logging.getLogger(__name__)

# How long the output stays switched over, counted from the acknowledgement.
BLINK_SECONDS = 2.0
# Between the two looks at a dimmer that tell whether it is fading.
FADE_SECONDS = 1.0
# Pause after a run, so that the radio stays free for everything else.
PAUSE_SECONDS = 5.0
# How long to wait for the actuator's own report after a telegram.
REPORT_SECONDS = 3.0
# Longest wait for the radio and the gateway's answer to one request. Another
# request (a settings read takes up to 45 s) can hold the radio.
REQUEST_SECONDS = 15.0
# Pauses before each attempt to restore the previous state.
RESTORE_DELAYS: tuple[float, ...] = (0.0, 3.0, 10.0, 30.0)
# Without the gateway no attempt is made: the run waits this long for it, in
# total. A restart of the gateway takes a minute or two.
OUTAGE_SECONDS = 300.0
# Pause before trying again after a request that did not reach the gateway.
OUTAGE_RETRY_SECONDS = 5.0
# Pauses this long let status queries of other devices pass, but no settings
# reads: one that started could delay the next attempt by 45 s.
LONG_PAUSE_SECONDS = 10.0
# The dialog gets an answer after this time; the run itself goes on.
ANSWER_SECONDS = 45.0
# Longest delay of an unload or of stopping Home Assistant (which allows 20 s).
SHUTDOWN_SECONDS = 15.0
# A dimmer rounds its percentage; this much counts as the same brightness.
LEVEL_TOLERANCE: Final = 1

# Switches and dimmers. They answer a status query and report their output.
_SUPPORTED_EEP_PREFIX: Final = "D2-01-"
# A pilot wire controller sets the mode of an electric heater.
_PILOT_WIRE_EEP: Final = "D2-01-0C"
# ``header.code`` for a locked channel (REST API 5.5).
_CODE_READ_ONLY: Final = 3804

ISSUE_NOT_RESTORED: Final = "actuator_not_restored"


class FindResult(StrEnum):
    """How a run ended; the values are translation keys of the dialog."""

    FOUND = "found"
    # Nothing was switched.
    UNSUPPORTED = "find_unsupported"
    LOCKED = "find_locked"
    EXCLUDED = "find_excluded"
    BUSY = "find_busy"
    UNAVAILABLE = "find_unavailable"
    NOTICE_OPEN = "find_notice_open"
    STATE_UNKNOWN = "find_state_unknown"
    STATE_CHANGED = "find_state_changed"
    NOT_SENT = "find_not_sent"
    REFUSED = "find_refused"
    # Switched, or possibly switched.
    UNCONFIRMED = "find_unconfirmed"
    RUNNING = "find_running"
    SUPERSEDED = "find_superseded"
    CHANGED = "find_changed"
    NOT_RESTORED = "find_not_restored"


@dataclass(frozen=True, slots=True)
class Output:
    """One output of an actuator."""

    device_id: str
    channel: int

    @property
    def key(self) -> str:
        """Return the value stored for an excluded output."""
        return f"{self.device_id}_{self.channel}"


# On or off for a switch, the percentage for a dimmer.
type Level = bool | int


def supports_finding(device: EnOceanDevice) -> bool:
    """Return whether the device is a switch, socket or dimmer."""
    eep = device.primary_eep
    return (
        eep is not None
        and eep.startswith(_SUPPORTED_EEP_PREFIX)
        and eep != _PILOT_WIRE_EEP
        and device.entity_type in ("switch", "light")
    )


def _is_locked(device: EnOceanDevice) -> bool:
    """Return whether the actuator is locked, at the gateway or on site.

    Local control is a setting of the whole device; an actuator with two
    channels may report it with either of them.
    """
    return device.read_only or any(
        channel.local_control is False for channel in device.channels.values()
    )


def _opposite(level: Level) -> Level:
    """Return the state that shows best which actuator it is."""
    if isinstance(level, bool):
        return not level
    return 0 if level > 0 else 100


def _same_level(current: Level | None, wanted: Level) -> bool:
    if current is None or isinstance(wanted, bool) or isinstance(current, bool):
        return current is wanted
    # A dimmer that is off must not count as one at 1 %.
    return (current > 0) == (wanted > 0) and abs(current - wanted) <= LEVEL_TOLERANCE


def name_placeholders(name: str) -> dict[str, str]:
    """Return the name for titles and, escaped, for Markdown descriptions."""
    return {"name": name, "name_markdown": markdown_text(name)}


def _gateway_lost(err: HomeAssistantError) -> bool:
    """Return whether a request failed before it reached the gateway."""
    cause = err.__cause__
    if cause is None:
        return err.translation_key == "gateway_unavailable"
    return isinstance(cause, OpusConnectionError) and cause.not_sent


def _refusal(err: HomeAssistantError) -> FindResult | None:
    """Return the result for a command the gateway certainly did not send."""
    cause = err.__cause__
    if isinstance(cause, OpusResponseError) and cause.gateway_code == _CODE_READ_ONLY:
        return FindResult.LOCKED
    if not certainly_refused(err):
        return None
    if isinstance(cause, OpusConnectionError) and cause.not_sent:
        return FindResult.UNAVAILABLE
    return FindResult.REFUSED


class _Reported:
    """The level the actuator itself reported last since the creation.

    The level Home Assistant holds can also be the estimate after a command, so
    it only counts at the moment a report arrives: call ``update`` for each one.
    """

    def __init__(
        self, revision: Callable[[], int], held: Callable[[], Level | None]
    ) -> None:
        """Take the counter of the reports and the level held for the output."""
        self._revision = revision
        self._held = held
        self._seen = revision()
        self.level: Level | None = None

    def update(self) -> Level | None:
        """Take over a new report, if any, and return the last reported level."""
        revision = self._revision()
        # A lower one is no report: the counter ends with a deleted device.
        if revision > self._seen:
            self.level = self._held()
        self._seen = revision
        return self.level


class ActuatorFinder:
    """Run at most one search at a time for one gateway."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        coordinator: OpusGreenNetCoordinator,
    ) -> None:
        """Initialize without sending anything."""
        self._hass = hass
        self._entry = entry
        self._coordinator = coordinator
        self._task: asyncio.Task[FindResult] | None = None
        self._ready_at = 0.0
        # The last run ended with the output possibly still switched over.
        self._abandoned = False
        self._closing = asyncio.Event()
        # Wakes the run (only one at a time) for a report or the shutdown.
        self._updated = asyncio.Event()

    # ── selection ─────────────────────────────────────────────────────────

    @property
    def excluded(self) -> frozenset[str]:
        """Return the keys of the outputs the user excluded."""
        # Something that wakes the whole street is never switched to find it.
        marked = async_alarm_outputs_anywhere(self._hass)
        alarms = {
            output.key
            for output in self.outputs().values()
            if output.key.upper() in marked
        }
        return self.chosen_exclusions | alarms

    @property
    def chosen_exclusions(self) -> frozenset[str]:
        """Return what the user excluded, without the marked alarm outputs."""
        stored = self._entry.options.get(CONF_FIND_EXCLUDED)
        if not isinstance(stored, list | tuple):
            return frozenset()
        return frozenset(key for key in stored if isinstance(key, str))

    def outputs(self) -> dict[str, Output]:
        """Return every output that could be searched, by its key."""
        return {
            output.key: output
            for device in self._coordinator.devices.values()
            if supports_finding(device)
            and not self._coordinator.device_deleted_on_gateway(device.device_id)
            for output in (
                Output(device.device_id, channel)
                for channel in range(device.channel_count)
            )
        }

    def available_outputs(self) -> dict[str, Output]:
        """Return the outputs offered for a search."""
        return {
            key: output
            for key, output in self.outputs().items()
            if self._obstacle(output) is None
        }

    def available_channels(self, device_id: str) -> list[tuple[int, str]]:
        """Return the outputs of one device offered for a search.

        Each comes with the name of its own, which is empty for a single output.
        """
        device = self._coordinator.get_device(device_id)
        if device is None or not supports_finding(device):
            return []
        found = []
        for channel in range(device.channel_count):
            output = Output(device.device_id, channel)
            if self._obstacle(output) is not None:
                continue
            entity = (
                self._entity(
                    device, f"{self._coordinator.eag_id}_{output.device_id}_ch{channel}"
                )
                if device.channel_count > 1
                else None
            )
            name = (entity.name or entity.original_name) if entity else None
            found.append((channel, name or ""))
        return found

    def name(self, output: Output) -> str:
        """Return the name Home Assistant shows, with channel and room.

        The device ID is added where another output has the same name: the
        confirmation has to say which one will be switched.
        """
        name = self._plain_name(output)
        if any(
            other != output and self._plain_name(other) == name
            for other in self.outputs().values()
        ):
            return f"{name} [{output.device_id}, {output.channel}]"
        return name

    def _plain_name(self, output: Output) -> str:
        base = f"{self._coordinator.eag_id}_{output.device_id}"
        device = self._coordinator.get_device(output.device_id)
        name = (device.friendly_id if device else "") or output.device_id
        area_id = None
        if (
            entry := dr.async_get(self._hass).async_get_device_by_identifier(
                (DOMAIN, base), self._entry.entry_id
            )
        ) is not None:
            name = entry.name_by_user or entry.name or name
            area_id = entry.area_id
        if device is not None:
            several = device.channel_count > 1
            entity = self._entity(
                device, f"{base}_ch{output.channel}" if several else base
            )
            # A single output is the device, unless the user named it as well.
            own_name = entity.name if entity else None
            if several:
                own_name = (
                    own_name
                    or (entity.original_name if entity else None)
                    or str(output.channel)
                )
            if own_name:
                name = f"{name}, {own_name}"
            # As in Home Assistant, the area of the entity comes first.
            area_id = (entity.area_id if entity else None) or area_id
        area = ar.async_get(self._hass).async_get_area(area_id) if area_id else None
        return name if area is None else f"{name} ({area.name})"

    def _entity(self, device: EnOceanDevice, unique_id: str) -> er.RegistryEntry | None:
        registry = er.async_get(self._hass)
        entity_id = registry.async_get_entity_id(
            device.entity_type or "", DOMAIN, unique_id
        )
        return registry.async_get(entity_id) if entity_id else None

    def _obstacle(self, output: Output) -> FindResult | None:
        """Return why the output must not be switched, if so."""
        device = self._coordinator.get_device(output.device_id)
        if (
            device is None
            or not supports_finding(device)
            or output.channel >= device.channel_count
            or self._coordinator.device_deleted_on_gateway(output.device_id)
        ):
            return FindResult.UNSUPPORTED
        # Something that wakes the whole street is never switched to find it.
        if output.key in self.chosen_exclusions or async_is_alarm_anywhere(
            self._hass, output.device_id, output.channel
        ):
            return FindResult.EXCLUDED
        if _is_locked(device):
            return FindResult.LOCKED
        return None

    # ── run ───────────────────────────────────────────────────────────────

    async def async_find(self, output: Output) -> FindResult:
        """Switch the output over briefly and return how that ended.

        Cancelling the caller does not cancel the run.
        """
        if (obstacle := self._obstacle(output)) is not None:
            return obstacle
        if self._closing.is_set() or not self._coordinator.available:
            return FindResult.UNAVAILABLE
        if self._notice_open(output):
            # The actuator may still be switched over. Another search would
            # take that for the state to restore.
            return FindResult.NOTICE_OPEN
        if (
            self._task is not None and not self._task.done()
        ) or monotonic() < self._ready_at:
            return FindResult.BUSY
        task = self._hass.async_create_background_task(
            self._async_run(output), f"{DOMAIN} find actuator"
        )
        self._task = task
        done, _ = await asyncio.wait({task}, timeout=ANSWER_SECONDS)
        if not done:
            return FindResult.RUNNING
        if task.cancelled():
            return (
                FindResult.NOT_RESTORED if self._abandoned else FindResult.UNAVAILABLE
            )
        return task.result()

    async def async_shutdown(self) -> None:
        """Accept no more searches and let a running one switch back now."""
        self._closing.set()
        self._updated.set()
        task = self._task
        if task is None or task.done():
            return
        await asyncio.wait({task}, timeout=SHUTDOWN_SECONDS)
        if not task.done():
            task.cancel()
            await asyncio.wait({task}, timeout=1)

    async def _async_run(self, output: Output) -> FindResult:
        try:
            result = await self._async_switch_over_and_back(output)
        finally:
            self._ready_at = monotonic() + PAUSE_SECONDS
        _LOGGER.debug(
            "Find actuator %s channel %s: %s",
            log_text(output.device_id),
            output.channel,
            result,
        )
        return result

    async def _async_switch_over_and_back(self, output: Output) -> FindResult:
        self._abandoned = False
        before = await self._async_read(output)
        if isinstance(before, FindResult):
            return before
        if self._coordinator.devices[output.device_id].is_dimmable:
            # While it fades the brightness is only on its way and not the one to
            # go back to.
            await asyncio.sleep(FADE_SECONDS)
            again = await self._async_read(output)
            if isinstance(again, FindResult):
                return again
            if again != before:
                return FindResult.STATE_CHANGED
        # The answer may have reported a lock.
        if (obstacle := self._obstacle(output)) is not None:
            return obstacle
        device = self._coordinator.devices[output.device_id]
        other = _opposite(before)
        # Built now: they must not depend on the device still being known.
        switch_over = self._coordinator.output_command(
            output.device_id, output.channel, other
        )
        switch_back = self._coordinator.output_command(
            output.device_id, output.channel, before
        )
        name = self.name(output)
        sent = False

        def still_wanted() -> bool:
            # Evaluated immediately before sending; the command may have waited
            # for the radio while somebody used the actuator.
            nonlocal sent
            sent = (
                not self._closing.is_set()
                and self._obstacle(output) is None
                and self._level(output) == before
            )
            if sent:
                # Nothing but commands may delay the way back.
                self._coordinator.set_radio_hold(RadioHold.ALL_BUT_COMMANDS)
            return sent

        field = KEY_DIMMER if device.is_dimmable else KEY_SWITCH
        revision = self._revision(output, field)
        restored = FindResult.NOT_RESTORED
        remembered = self._remembered(output)
        try:
            try:
                async with asyncio.timeout(REQUEST_SECONDS):
                    await self._coordinator.async_send_command(
                        output.device_id, switch_over, still_needed=still_wanted
                    )
            except HomeAssistantError as err:
                if not sent:
                    return self._not_sent(output, before)
                if (refusal := _refusal(err)) is not None:
                    sent = False
                    return refusal
                # Without an answer the actuator may have switched: go on.
            except TimeoutError:
                if not sent:
                    return FindResult.NOT_SENT
            await self._async_wait_for(output, self._closing.is_set, BLINK_SECONDS)
            # A dimmer may stop at its own upper limit: only on or off counts.
            level = self._level(output)
            confirmed = (
                self._revision(output, field) != revision
                and level is not None
                and bool(level) == bool(other)
            )
            restored = await self._async_restore(output, field, switch_back, before)
        finally:
            self._coordinator.set_radio_hold(RadioHold.NONE)
            if not before and restored is FindResult.FOUND:
                self._remember(output, remembered)
            if sent and restored is FindResult.NOT_RESTORED:
                self._abandoned = True
                self._report_not_restored(output, name, before)
        if restored is FindResult.FOUND and not confirmed:
            return FindResult.UNCONFIRMED
        return restored

    def _remembered(self, output: Output) -> int | None:
        """Return the brightness a dimmer that is off comes back with."""
        device = self._coordinator.get_device(output.device_id)
        channel = device.channels.get(output.channel) if device else None
        return channel.last_reported_brightness if channel else None

    def _remember(self, output: Output, brightness: int | None) -> None:
        """Forget the brightness the search has set: the user did not choose it."""
        device = self._coordinator.get_device(output.device_id)
        if channel := device.channels.get(output.channel) if device else None:
            channel.last_reported_brightness = brightness

    def _not_sent(self, output: Output, before: Level) -> FindResult:
        if (obstacle := self._obstacle(output)) is not None:
            return obstacle
        if self._closing.is_set() or not self._coordinator.available:
            return FindResult.UNAVAILABLE
        if self._level(output) != before:
            return FindResult.STATE_CHANGED
        return FindResult.NOT_SENT

    async def _async_restore(
        self,
        output: Output,
        field: str,
        command: Sequence[WireFunction],
        before: Level,
    ) -> FindResult:
        """Restore the previous state until the actuator confirms it.

        Returns ``SUPERSEDED`` when Home Assistant asked the output for another
        state after the first attempt: that command counts then.
        """
        # Created once: a late report between two attempts counts as well.
        reports = self._reports(output, field)
        wanted = output_value(command)
        # Number of the last command before the first restoring one was sent.
        # Those are overwritten: an automation may have reacted to the switching.
        baseline: int | None = None
        # The gateway was lost since the last attempt started.
        offline = False
        # Stays set: what happens after the confirmation is not ours to undo.
        reported = False
        # Nobody saw the actuator during an outage: a dimmer is asked after it.
        unseen = False

        def confirmed() -> bool:
            nonlocal reported
            reported = reported or _same_level(reports.update(), before)
            return reported

        def superseded() -> bool:
            number, value = self._last_command(output)
            return baseline is not None and number > baseline and value != wanted

        def go_on() -> bool:
            # Without the gateway an attempt would be wasted, also while closing.
            return (
                confirmed()
                or superseded()
                or (self._coordinator.available and (offline or self._closing.is_set()))
            )

        def still_needed() -> bool:
            # Evaluated immediately before sending.
            nonlocal baseline
            if confirmed() or superseded():
                return False
            if baseline is None:
                baseline, _ = self._last_command(output)
            return True

        @callback
        def _on_change() -> None:
            nonlocal offline, unseen
            if not self._coordinator.available:
                offline = unseen = True
            confirmed()

        def gateway_or_closing() -> bool:
            return self._coordinator.available or self._closing.is_set()

        outage_ends_at = monotonic() + OUTAGE_SECONDS

        def outage_time() -> float:
            return max(0.0, outage_ends_at - monotonic())

        async def attempt() -> bool:
            """Send the command once; False if that was no attempt.

            It is none if the command did not reach the gateway or never got
            the radio.
            """
            nonlocal offline
            self._coordinator.set_radio_hold(RadioHold.ALL_BUT_COMMANDS)
            offline = not self._coordinator.available
            started = False

            def needed() -> bool:
                nonlocal started
                if not still_needed():
                    return False
                # The wait for the radio is over; the request has its own limit.
                started = True
                scope.reschedule(self._hass.loop.time() + REQUEST_SECONDS)
                return True

            try:
                async with asyncio.timeout(REQUEST_SECONDS) as scope:
                    await self._coordinator.async_send_command(
                        output.device_id, command, still_needed=needed
                    )
            except HomeAssistantError as err:
                # Otherwise the actuator may have received it.
                return not _gateway_lost(err)
            except TimeoutError:
                return started
            return True

        disconnect = self._listen(output, _on_change)
        try:
            for delay in RESTORE_DELAYS:
                if delay >= LONG_PAUSE_SECONDS and not self._closing.is_set():
                    self._coordinator.set_radio_hold(RadioHold.LONG_REQUESTS)
                await self._async_wait_for(output, go_on, delay)
                if confirmed():
                    return FindResult.FOUND
                if superseded():
                    return FindResult.SUPERSEDED
                # Without the gateway nothing counts as an attempt.
                while True:
                    if not gateway_or_closing():
                        # Nothing can be sent: whoever waits for the radio
                        # learns it now.
                        self._coordinator.set_radio_hold(RadioHold.NONE)
                        unseen = True
                        await self._async_wait_for(
                            output, gateway_or_closing, outage_time()
                        )
                    if unseen and self._coordinator.available:
                        unseen = False
                        if await self._async_changed_by_hand(output, before):
                            return FindResult.CHANGED
                        if confirmed():
                            return FindResult.FOUND
                    if await attempt() or self._closing.is_set() or not outage_time():
                        break
                    unseen = True
                    # The outage may not be known yet. Short requests pass and
                    # fail; a settings read would hold the radio if it is none.
                    self._coordinator.set_radio_hold(RadioHold.LONG_REQUESTS)
                    await self._async_wait_for(
                        output,
                        self._closing.is_set,
                        min(OUTAGE_RETRY_SECONDS, outage_time()),
                    )
                if not self._coordinator.available:
                    continue
                if await self._async_wait_for(output, confirmed, REPORT_SECONDS):
                    return FindResult.FOUND
                # The report may have been lost: ask once before sending again.
                level = await self._async_read(output, urgent=True)
                if not isinstance(level, FindResult) and _same_level(level, before):
                    return FindResult.FOUND
        finally:
            disconnect()
        return FindResult.SUPERSEDED if superseded() else FindResult.NOT_RESTORED

    async def _async_changed_by_hand(self, output: Output, before: Level) -> bool:
        """Ask a dimmer after an outage whether somebody set another brightness.

        Nobody saw what happened meanwhile. A dimmer that was on and is on at
        another brightness was not left like that by the search, which switched
        it off. On and off alone do not tell.
        """
        if (
            isinstance(before, bool)
            or not before
            or self._closing.is_set()
            or not self._coordinator.available
        ):
            return False
        self._coordinator.set_radio_hold(RadioHold.ALL_BUT_COMMANDS)
        first = await self._async_read(output, urgent=True)
        if isinstance(first, FindResult) or not first or _same_level(first, before):
            return False
        # A dimmer on its way to the restored brightness reports values in
        # between: only a brightness that stays counts.
        await self._async_wait_for(output, self._closing.is_set, REPORT_SECONDS)
        if self._closing.is_set():
            return False
        second = await self._async_read(output, urgent=True)
        return (
            not isinstance(second, FindResult)
            and _same_level(second, first)
            and not _same_level(second, before)
        )

    async def _async_read(
        self, output: Output, *, urgent: bool = False
    ) -> Level | FindResult:
        """Ask the actuator for its state; only a new report counts.

        ``urgent`` lets the query pass while only commands may use the radio.
        """
        device = self._coordinator.get_device(output.device_id)
        if device is None:
            return FindResult.UNSUPPORTED
        field = KEY_DIMMER if device.is_dimmable else KEY_SWITCH
        reports = self._reports(output, field)
        disconnect = self._listen(output, reports.update)
        try:
            async with asyncio.timeout(REQUEST_SECONDS):
                await self._coordinator.async_query_device_status(
                    output.device_id, output.channel, urgent=urgent
                )
            await self._async_wait_for(
                output, lambda: reports.update() is not None, REPORT_SECONDS
            )
        except HomeAssistantError as err:
            if _refusal(err) is FindResult.LOCKED:
                return FindResult.LOCKED
            if not self._coordinator.available:
                return FindResult.UNAVAILABLE
            return FindResult.STATE_UNKNOWN
        except TimeoutError:
            return FindResult.NOT_SENT
        finally:
            disconnect()
        level = reports.level
        return FindResult.STATE_UNKNOWN if level is None else level

    # ── helpers ───────────────────────────────────────────────────────────

    def _revision(self, output: Output, field: str) -> int:
        return self._coordinator.feedback_revision(
            output.device_id, output.channel, field
        )

    def _reports(self, output: Output, field: str) -> _Reported:
        return _Reported(
            lambda: self._revision(output, field), lambda: self._level(output)
        )

    def _last_command(self, output: Output) -> tuple[int, str | None]:
        return self._coordinator.last_command(output.device_id, output.channel)

    def _level(self, output: Output) -> Level | None:
        """Return the state Home Assistant holds for the output."""
        device = self._coordinator.get_device(output.device_id)
        channel = device.channels.get(output.channel) if device else None
        if device is None or channel is None:
            return None
        return channel.brightness if device.is_dimmable else channel.is_on

    def _listen(
        self, output: Output, action: Callable[[], object]
    ) -> Callable[[], None]:
        """Call back for reports of the device and changes of the connection."""

        @callback
        def _on_signal(_device: EnOceanDevice | None = None) -> None:
            action()

        eag_id = self._coordinator.eag_id
        disconnects = [
            async_dispatcher_connect(self._hass, signal, _on_signal)
            for signal in (
                f"{SIGNAL_DEVICE_STATE_UPDATE}_{eag_id}_{output.device_id}",
                f"{SIGNAL_AVAILABILITY_UPDATE}_{eag_id}",
            )
        ]

        @callback
        def _disconnect() -> None:
            for disconnect in disconnects:
                disconnect()

        return _disconnect

    async def _async_wait_for(
        self, output: Output, condition: Callable[[], bool], seconds: float
    ) -> bool:
        """Wait until a report, the gateway or the shutdown fulfils the condition."""
        updated = self._updated

        disconnect = self._listen(output, updated.set)
        try:
            async with asyncio.timeout(seconds):
                while not condition():
                    updated.clear()
                    await updated.wait()
        except TimeoutError:
            return False
        finally:
            disconnect()
        return True

    def _issue_id(self, output: Output) -> str:
        return f"{ISSUE_NOT_RESTORED}_{self._entry.entry_id}_{output.key}"

    def _notice_open(self, output: Output) -> bool:
        issue = ir.async_get(self._hass).async_get_issue(DOMAIN, self._issue_id(output))
        return issue is not None and issue.dismissed_version is None

    @callback
    def _report_not_restored(self, output: Output, name: str, before: Level) -> None:
        """Name the actuator and its previous state under Repairs."""
        _LOGGER.warning(
            "OPUS device %s channel %s did not confirm its previous state (%s) "
            "after the search",
            log_text(output.device_id),
            output.channel,
            before,
        )
        if isinstance(before, bool):
            state = "on" if before else "off"
        else:
            state = "dimmed" if before else "off"
        issue_id = self._issue_id(output)
        # An earlier notice the user chose to ignore would hide this one.
        ir.async_delete_issue(self._hass, DOMAIN, issue_id)
        ir.async_create_issue(
            self._hass,
            DOMAIN,
            issue_id,
            data={ISSUE_DATA_CONFIG_ENTRY_ID: self._entry.entry_id},
            is_fixable=True,
            # Stopping Home Assistant can be the reason, so it survives a start.
            is_persistent=True,
            severity=ir.IssueSeverity.WARNING,
            translation_key=f"{ISSUE_NOT_RESTORED}_{state}",
            translation_placeholders={
                **name_placeholders(name),
                "level": str(int(before)),
            },
        )
