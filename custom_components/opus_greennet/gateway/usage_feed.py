"""What devices report, handed to the usage counter in the right order."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from homeassistant.core import callback
from homeassistant.util import dt as dt_util

from ..const import LINKABLE_ENTITY_TYPES
from ..enocean_device import EnOceanDevice
from ..usage import UsageCounter
from ..wire import WireFunction


class UsageFeed:
    """Count reports, and keep those of devices whose type is not known yet."""

    def __init__(
        self, usage: UsageCounter, get_device: Callable[[str], EnOceanDevice | None]
    ) -> None:
        """Initialize before the profiles were read."""
        self._usage = usage
        self._get_device = get_device
        # What devices reported whose type only their profile tells, until the
        # profiles are read during setup.
        self._waiting: list[tuple[str, Sequence[WireFunction], bool, bool]] | None = []

    def diagnostics(self) -> dict[str, object]:
        """Return counts of what this part holds: no identifier, no request."""
        return {
            "counting": self._waiting is None,
            "reports_kept": len(self._waiting or ()),
        }

    @callback
    def count_waiting(self) -> None:
        """Count what waited until the profiles were read."""
        waiting, self._waiting = self._waiting or [], None
        for device_id, functions, telegram, listed in waiting:
            self.count(device_id, functions, telegram=telegram, listed=listed)

    @callback
    def interrupted(self, device_id: str | None = None) -> None:
        """Note that reports are missed from now on, of one device or of all."""
        self._usage.interrupted(device_id)
        if self._waiting is not None:
            # The next device list tells the state anew.
            self._waiting = [
                item for item in self._waiting if device_id not in (None, item[0])
            ]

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
        if waiting is not None and (
            device.entity_type is None or any(item[0] == device_id for item in waiting)
        ):
            # Its profile can arrive in between; the order must stay.
            waiting.append((device_id, functions, telegram, listed))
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
