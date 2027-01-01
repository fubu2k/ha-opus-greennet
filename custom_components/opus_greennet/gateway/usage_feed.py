"""What devices report, handed to the usage counter in the right order."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Sequence

from homeassistant.core import callback
from homeassistant.util import dt as dt_util

from ..const import LINKABLE_ENTITY_TYPES
from ..enocean_device import EnOceanDevice
from ..usage import UsageCounter
from ..wire import WireFunction

# More reports of one device before the profiles were read than any device sends
# in that time; the oldest are dropped beyond it.
MAX_WAITING_REPORTS = 200


class UsageFeed:
    """Count reports, and keep those of devices whose type is not known yet."""

    def __init__(
        self, usage: UsageCounter, get_device: Callable[[str], EnOceanDevice | None]
    ) -> None:
        """Initialize before the profiles were read."""
        self._usage = usage
        self._get_device = get_device
        # What devices reported whose type only their profile tells, by device and
        # in order, until the profiles are read during setup.
        self._waiting: (
            dict[str, deque[tuple[Sequence[WireFunction], bool, bool]]] | None
        ) = {}

    def diagnostics(self) -> dict[str, object]:
        """Return counts of what this part holds: no identifier, no request."""
        return {
            "counting": self._waiting is None,
            "reports_kept": sum(map(len, (self._waiting or {}).values())),
        }

    @callback
    def count_waiting(self) -> None:
        """Count what waited until the profiles were read."""
        waiting, self._waiting = self._waiting or {}, None
        for device_id, reports in waiting.items():
            for functions, telegram, listed in reports:
                self.count(device_id, functions, telegram=telegram, listed=listed)

    @callback
    def interrupted(self, device_id: str | None = None) -> None:
        """Note that reports are missed from now on, of one device or of all."""
        self._usage.interrupted(device_id)
        if self._waiting is not None:
            # The next device list tells the state anew.
            if device_id is None:
                self._waiting.clear()
            else:
                self._waiting.pop(device_id, None)

    @callback
    def count(
        self,
        device_id: str,
        functions: Sequence[WireFunction],
        *,
        telegram: bool = True,
        listed: bool = False,
    ) -> None:
        """Count what an actuator reports towards its usage."""
        device = self._get_device(device_id)
        if device is None:
            return
        waiting = self._waiting
        if waiting is not None and (device.entity_type is None or device_id in waiting):
            # Its profile can arrive in between; the order must stay.
            waiting.setdefault(device_id, deque(maxlen=MAX_WAITING_REPORTS)).append(
                (functions, telegram, listed)
            )
            return
        if device.entity_type in LINKABLE_ENTITY_TYPES:
            self._usage.reported(
                device_id,
                functions,
                dt_util.utcnow(),
                telegram=telegram,
                listed=listed,
                travel_time=device.travel_time,
            )
