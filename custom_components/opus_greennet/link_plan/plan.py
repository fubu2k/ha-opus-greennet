"""Build the link plan from what the integration already knows.

Nothing here talks to the gateway: the link tables come from the device list the
coordinator reads anyway, so opening the page causes no request and no radio
traffic. The page only gets codes and values; its texts are in the frontend.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr

from ..const import (
    CONF_EAG_ID,
    DOMAIN,
    LINKABLE_ENTITY_TYPES,
    ROCKER_EEP_PREFIXES,
    SIGNAL_GOOD_DBM,
    SIGNAL_POOR_DBM,
)
from ..coordinator import OpusGreenNetCoordinator
from ..enocean_device import EnOceanDevice, LinkedDevice
from ..protocol import parse_last_seen

# Heating zones are actuators too, but the gateway may keep no table for them.
ACTUATOR_TYPES = LINKABLE_ENTITY_TYPES | {"climate"}
ROCKERS = {"A0AI": "A", "B0BI": "B", "C0CI": "C", "D0DI": "D", "all": "all"}
# Roles a link can have (``true`` in its parameters), as the page names them.
ROLES = ("centralOn", "centralOff", "illuminationThreshold", "smartMotionSensor")
# Addresses that name no single device: an empty entry and the broadcast.
NO_DEVICE = frozenset({"00000000", "FFFFFFFF"})
# Profiles only wall switches and sensors announce. An unknown address with
# another profile may be another gateway, whose EURID is its factory password.
SENDER_EEP_PREFIXES = ("F6-", "D5-", "A5-")
GATEWAY_EEP_PREFIX = "A5-38-"
SHOWN_ID_CHARS = 4
# Values of parameters the page has no words for that mean "not used".
# On one installation every failed radio read came from the actuators received
# with -82 dBm or weaker on average. Other devices only send; they are weak where
# the signal quality sensor says "poor".
WEAK_ACTUATOR_DBM = -82
MAINS_ACTUATOR_EEP_PREFIXES = ("D2-01-", "D2-05-")
UNUSED_VALUES = frozenset({"", "0", "false"})


def _is_sender(eep: str) -> bool:
    """Return whether only wall switches and sensors announce this profile."""
    return eep.startswith(SENDER_EEP_PREFIXES) and not eep.startswith(
        GATEWAY_EEP_PREFIX
    )


def _reception(device: EnOceanDevice) -> tuple[int | None, str | None]:
    """Return the signal strength and how to rate it."""
    dbm = device.dbm
    # Zero stands for no measurement, never for a strong signal.
    if dbm is None or dbm >= 0:
        return None, None
    if dbm > SIGNAL_GOOD_DBM:
        return dbm, "good"
    actuator = (device.primary_eep or "").startswith(MAINS_ACTUATOR_EEP_PREFIXES)
    weak = dbm <= WEAK_ACTUATOR_DBM if actuator else dbm < SIGNAL_POOR_DBM
    return dbm, "weak" if weak else "close"


def _kind(device: EnOceanDevice) -> str:
    """Return what the device is, as a code the page has a word for."""
    if device.is_opus_motion_detector or device.is_presence_detector:
        return "motion"
    entity_type = device.entity_type
    if entity_type == "event":
        return "button"
    if entity_type in ACTUATOR_TYPES:
        return str(entity_type)
    return "sensor"


def _sender_kind(eep: str) -> str:
    """Return what an unknown device is, as far as its profile tells."""
    if eep.startswith(ROCKER_EEP_PREFIXES):
        return "button"
    return "sensor" if eep.startswith(SENDER_EEP_PREFIXES) else "unknown"


def _channel(value: str | None) -> int | str | None:
    """Return the channel counted from 1 like the entities, or its own text."""
    if value is None:
        return None
    return int(value) + 1 if value.isascii() and value.isdigit() else value


def _link_details(linked: LinkedDevice) -> dict[str, Any]:
    """Split the parameters of a link into what the page can name."""
    parameters = dict(linked.parameters)
    rocker = parameters.pop("rocker", None)
    channel = parameters.pop("channel", None)
    roles = [
        role for role in ROLES if parameters.pop(role, "false").casefold() == "true"
    ]
    return {
        "eep": linked.eep,
        "rocker": None if rocker is None else ROCKERS.get(rocker, rocker),
        "channel": _channel(channel),
        "roles": roles,
        "other": [
            [key, value]
            for key, value in parameters.items()
            if value.casefold() not in UNUSED_VALUES
        ],
    }


class _GatewayPlan:
    """The devices and links of one gateway."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry[Any],
        gateway_ids: frozenset[str],
        coordinator: OpusGreenNetCoordinator,
    ) -> None:
        self._eag_id = entry.data[CONF_EAG_ID]
        self._gateway_ids = gateway_ids
        self._coordinator = coordinator
        self._areas = ar.async_get(hass)
        self._registered_devices = {
            identifier.casefold(): device
            for device in dr.async_entries_for_config_entry(
                dr.async_get(hass), entry.entry_id
            )
            for domain, identifier in device.identifiers
            if domain == DOMAIN
        }
        self._nodes: dict[str, dict[str, Any]] = {}
        self._links: list[dict[str, Any]] = []
        self._maybe_gateways: set[str] = set()
        self._by_id = {key.casefold(): key for key in coordinator.devices}

    def build(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Return the devices and the links between them."""
        devices = self._coordinator.devices
        for device in devices.values():
            self._add_known(device)
        # One doubtful entry is enough, whatever the others say.
        self._maybe_gateways = {
            linked.device_id.casefold()
            for device in devices.values()
            for side in ("inbound", "outbound")
            for linked in self._linked(device, side)
            if side == "outbound" or not _is_sender(linked.eep)
        }
        inbound: set[tuple[str, str]] = set()
        for device in devices.values():
            for linked in self._linked(device, "inbound"):
                source = self._node_key(linked, reported_to=False)
                inbound.add((source, device.device_id))
                self._add_link(source, device.device_id, linked, "listens")
        for device in devices.values():
            for linked in self._linked(device, "outbound"):
                target = self._node_key(linked, reported_to=True)
                # The other device already lists this link, with its details.
                if (device.device_id, target) not in inbound:
                    self._add_link(device.device_id, target, linked, "reports")
        return list(self._nodes.values()), self._links

    def _linked(self, device: EnOceanDevice, side: str) -> Iterable[LinkedDevice]:
        """Return the entries of one table that name a single other device.

        Every actuator is linked to its gateway. That says nothing about direct
        links, and the gateway's address must not be passed on.
        """
        if device.link_tables is None:
            return
        for linked in getattr(device.link_tables, side):
            if (
                linked.device_id.casefold() not in self._gateway_ids
                and linked.device_id.upper() not in NO_DEVICE
            ):
                yield linked

    def _registered(self, device_id: str) -> tuple[str | None, str | None]:
        """Return the name and the area of a device in Home Assistant."""
        entry = self._registered_devices.get(f"{self._eag_id}_{device_id}".casefold())
        if entry is None:
            return None, None
        area = self._areas.async_get_area(entry.area_id) if entry.area_id else None
        return entry.name_by_user or entry.name, None if area is None else area.name

    def _add_known(self, device: EnOceanDevice) -> None:
        name, area = self._registered(device.device_id)
        tables = device.link_tables
        kind = _kind(device)
        last_seen = parse_last_seen(device.last_seen)
        dbm, signal = _reception(device)
        self._nodes[device.device_id] = {
            "key": device.device_id,
            "id": device.device_id,
            "name": name or device.friendly_id,
            "area": area,
            "kind": kind,
            "actuator": tables is not None or kind in ACTUATOR_TYPES,
            "state": (
                "deleted"
                if self._coordinator.device_deleted_on_gateway(device.device_id)
                else "known"
            ),
            "channels": device.channel_count,
            "tables_known": tables is not None,
            "tables_expected": kind in LINKABLE_ENTITY_TYPES,
            "tables_read_at": (
                tables.read_at.isoformat()
                if tables is not None and tables.read_at is not None
                else None
            ),
            "dbm": dbm,
            "signal": signal,
            "last_seen": None if last_seen is None else last_seen.isoformat(),
        }

    def _node_key(self, linked: LinkedDevice, *, reported_to: bool) -> str:
        """Return the device a link names; one nobody lists is added."""
        folded = linked.device_id.casefold()
        if (key := self._by_id.get(folded)) is not None:
            return key
        # The page never gets the full address of a device that may be a
        # gateway, so the key of an unknown device is only a number.
        key = f"unknown-{len(self._nodes)}"
        self._by_id[folded] = key
        name, area = self._registered(linked.device_id)
        self._nodes[key] = {
            "key": key,
            "id": (
                linked.device_id
                if name
                else f"…{linked.device_id[-SHOWN_ID_CHARS:]}"
                if folded in self._maybe_gateways
                else linked.device_id
            ),
            "name": name,
            "area": area,
            "kind": "unknown" if reported_to else _sender_kind(linked.eep),
            "actuator": reported_to,
            # Still registered in Home Assistant: it was there once.
            "state": "deleted" if name else "unknown",
            "channels": 1,
            "tables_known": False,
            "tables_expected": False,
            "tables_read_at": None,
            "dbm": None,
            "signal": None,
            "last_seen": None,
        }
        return key

    def _add_link(
        self, source: str, target: str, linked: LinkedDevice, direction: str
    ) -> None:
        self._links.append(
            {
                "source": source,
                "target": target,
                "direction": direction,
                **_link_details(linked),
            }
        )


@callback
def async_build_plan(hass: HomeAssistant) -> list[dict[str, Any]]:
    """Return the link plan of every gateway that is set up."""
    known = hass.config_entries.async_entries(DOMAIN, include_ignore=False)
    # A disabled gateway is not shown, but its address stays a secret.
    gateway_ids = frozenset(entry.data[CONF_EAG_ID].casefold() for entry in known)
    entries = [entry for entry in known if entry.disabled_by is None]
    plans: list[dict[str, Any]] = []
    for entry in entries:
        plan: dict[str, Any] = {
            "entry_id": entry.entry_id,
            "title": entry.title,
            "loaded": entry.state is ConfigEntryState.LOADED,
            "available": False,
            "signal_limits": {
                "good": SIGNAL_GOOD_DBM,
                "actuator": WEAK_ACTUATOR_DBM,
                "other": SIGNAL_POOR_DBM,
            },
            "devices": [],
            "links": [],
        }
        if entry.state is ConfigEntryState.LOADED:
            coordinator: OpusGreenNetCoordinator = entry.runtime_data.coordinator
            plan["available"] = coordinator.available
            plan["devices"], plan["links"] = _GatewayPlan(
                hass, entry, gateway_ids, coordinator
            ).build()
        plans.append(plan)
    return plans
