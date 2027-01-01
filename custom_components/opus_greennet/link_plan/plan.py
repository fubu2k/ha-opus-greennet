"""Build the link plan from what the integration already knows.

Nothing here talks to the gateway: the link tables come from the device list the
coordinator reads anyway, so opening the page causes no request and no radio
traffic. The page only gets codes and values; its texts are in the frontend.
"""

from __future__ import annotations

import secrets
from collections.abc import Collection, Iterable
from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import issue_registry as ir
from homeassistant.util.hass_dict import HassKey

from ..const import (
    CONF_EAG_ID,
    DOMAIN,
    ISSUE_DATA_CONFIG_ENTRY_ID,
    ISSUE_DATA_DEVICE_ID,
    ISSUE_NEW_DEVICE,
    ROCKER_EEP_PREFIXES,
    SIGNAL_GOOD_DBM,
    SIGNAL_POOR_DBM,
)
from ..coordinator import OpusGreenNetCoordinator
from ..enocean_device import EnOceanDevice, LinkedDevice
from ..protocol import parse_last_seen
from ..system_check.checks import (
    ACTUATOR_TYPES,
    WEAK_ACTUATOR_DBM,
    device_kind,
    gateway_addresses,
    helped_by_repeater,
    is_actuator,
    is_base_address,
    is_weak,
    rated_dbm,
)
from ..told_apart import is_disabled, is_shown_as_light, output_names

# Random keys standing for unknown addresses. They stay the same while Home
# Assistant runs, so the page can tell which device of the plan it is about, and
# never name another device after a restart.
DATA_KEYS: HassKey[dict[str, str]] = HassKey(f"{DOMAIN}_link_plan_keys")
UNKNOWN_PREFIX = "unknown-"
ROCKERS = {"A0AI": "A", "B0BI": "B", "C0CI": "C", "D0DI": "D", "all": "all"}
# Roles a link can have (``true`` in its parameters), as the page names them.
ROLES = (
    "centralOn",
    "centralOff",
    "centralUp",
    "centralDown",
    "illuminationThreshold",
    "smartMotionSensor",
)
# Addresses that name no single device: an empty entry and the broadcast.
NO_DEVICE = frozenset({"00000000", "FFFFFFFF"})
# Profiles of wall switches and sensors.
SENDER_EEP_PREFIXES = ("F6-", "D5-", "A5-")
# An unknown address may be another gateway's, whose EURID is its factory
# password. Whatever its profile, only its end is passed on.
SHOWN_ID_CHARS = 4
# Values of parameters the page has no words for that mean "not used".
UNUSED_VALUES = frozenset({"", "0", "false"})


# Python refuses very long numbers, and a longer one is no channel.
MAX_CHANNEL_DIGITS = 3


def _random_key() -> str:
    return f"{UNKNOWN_PREFIX}{secrets.token_hex(8)}"


def _reception(device: EnOceanDevice) -> tuple[int | None, str | None]:
    """Return the signal strength and how to rate it, like the system check."""
    if (dbm := rated_dbm(device)) is None:
        return None, None
    if dbm > SIGNAL_GOOD_DBM:
        return dbm, "good"
    if helped_by_repeater(device):
        return dbm, "relayed"
    return dbm, "weak" if is_weak(device, dbm) else "close"


def _sender_kind(eep: str) -> str:
    """Return what an unknown device is, as far as its profile tells."""
    if eep.startswith(ROCKER_EEP_PREFIXES):
        return "button"
    return "sensor" if eep.startswith(SENDER_EEP_PREFIXES) else "unknown"


def _channel(value: str | None) -> int | str | None:
    """Return the channel counted from 1 like the entities, or its own text."""
    if value is None:
        return None
    if value.isascii() and value.isdigit() and len(value) <= MAX_CHANNEL_DIGITS:
        return int(value) + 1
    return value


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
        self._hass = hass
        self._entry = entry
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
        # Found by the gateway; Home Assistant offers to add them under Repairs.
        self._waiting = {
            str(issue.data[ISSUE_DATA_DEVICE_ID]).casefold(): (
                issue.translation_placeholders or {}
            ).get("name")
            for issue in ir.async_get(hass).issues.values()
            if issue.domain == DOMAIN
            and issue.translation_key == ISSUE_NEW_DEVICE
            and issue.data
            and issue.data.get(ISSUE_DATA_CONFIG_ENTRY_ID) == entry.entry_id
        }
        self._keys = hass.data.setdefault(DATA_KEYS, {})
        self._by_id = {key.casefold(): key for key in coordinator.devices}
        self._names = coordinator.switch_names or {}

    def build(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Return the devices and the links between them."""
        # A gateway can list itself or another one, whose address stays a secret.
        devices = [
            device
            for device in self._coordinator.devices.values()
            if device.device_id.upper() not in self._gateway_ids
        ]
        for device in devices:
            self._add_known(device)
        self._tell_apart()
        inbound: set[tuple[str, str]] = set()
        for device in devices:
            for linked in self._linked(device, "inbound"):
                source = self._node_key(linked, reported_to=False)
                inbound.add((source, device.device_id))
                self._add_link(source, device.device_id, linked, "listens")
        for device in devices:
            for linked in self._linked(device, "outbound"):
                target = self._node_key(linked, reported_to=True)
                # The other device already lists this link, with its details.
                if (device.device_id, target) not in inbound:
                    self._add_link(device.device_id, target, linked, "reports")
        return list(self._nodes.values()), self._links

    def sender(self, address: str, heard: dict[str, str]) -> dict[str, Any]:
        """Return the device that sent a button telegram, as in the plan.

        One that is in no link table and not listed is described the same way.
        Its key is kept in ``heard`` only, so strangers passing by do not add up.
        """
        self.build()
        if address.casefold() not in self._by_id:
            self._keys = heard
        node = self._nodes[
            self._node_key(LinkedDevice(address, eep=""), reported_to=False)
        ]
        return {**node, "kind": "button"} if node["kind"] == "unknown" else node

    def _linked(self, device: EnOceanDevice, side: str) -> Iterable[LinkedDevice]:
        """Return the entries of one table that name a single other device.

        Every actuator is linked to its gateway. That says nothing about direct
        links, and the gateway's address must not be passed on.
        """
        if device.link_tables is None:
            return
        for linked in getattr(device.link_tables, side):
            if (
                linked.device_id.upper() not in self._gateway_ids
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

    def _registry_id(self, device_id: str) -> str | None:
        """Return the ID of the device in Home Assistant."""
        entry = self._registered_devices.get(f"{self._eag_id}_{device_id}".casefold())
        return None if entry is None else entry.id

    def _tell_apart(self) -> None:
        """Name the outputs of devices with the same name in the same room."""
        nodes = [(self._registry_id(key), node) for key, node in self._nodes.items()]
        names = output_names(
            self._hass, [(key, node["name"], node["area"]) for key, node in nodes]
        )
        for key, node in nodes:
            node["outputs"] = names.get(key) if key else None

    def _symbol(self, device: EnOceanDevice) -> str:
        """Return what the device is, where that says more than its kind."""
        # The floor plan builds on this module.
        from ..floor_plan.alarm import shown_symbol

        found = shown_symbol(self._entry, device)
        if found in ("switch", "light") and is_shown_as_light(
            self._hass, self._registry_id(device.device_id)
        ):
            return "light"
        return found

    def _add_known(self, device: EnOceanDevice) -> None:
        name, area = self._registered(device.device_id)
        tables = device.link_tables
        kind = device_kind(device)
        last_seen = parse_last_seen(device.last_seen)
        dbm, signal = _reception(device)
        self._nodes[device.device_id] = {
            "key": device.device_id,
            "id": device.device_id,
            "name": name or device.friendly_id,
            # The room at the gateway, as in the device list.
            "area": area or device.location or None,
            "kind": kind,
            "symbol": self._symbol(device),
            "outputs": None,
            "disabled": is_disabled(self._hass, self._registry_id(device.device_id)),
            "actuator": tables is not None or kind in ACTUATOR_TYPES,
            "state": (
                "deleted"
                if self._coordinator.device_deleted_on_gateway(device.device_id)
                else "known"
            ),
            "channels": device.channel_count,
            "tables_known": tables is not None,
            "tables_expected": is_actuator(device),
            "tables_read_at": (
                tables.read_at.isoformat()
                if tables is not None and tables.read_at is not None
                else None
            ),
            "dbm": dbm,
            "signal": signal,
            "direct_dbm": device.reception.direct.median,
            "repeater_dbm": device.reception.repeated.median,
            "last_seen": None if last_seen is None else last_seen.isoformat(),
        }

    def _node_key(self, linked: LinkedDevice, *, reported_to: bool) -> str:
        """Return the device a link names; one nobody lists is added."""
        folded = linked.device_id.casefold()
        if (key := self._by_id.get(folded)) is not None:
            return key
        # The page never gets the full address, so the key is random.
        key = self._keys.setdefault(folded, _random_key())
        self._by_id[folded] = key
        name, area = self._registered(linked.device_id)
        kind = "unknown" if reported_to else _sender_kind(linked.eep)
        if name:
            # Still registered in Home Assistant: it was there once.
            state = "deleted"
        elif folded in self._waiting:
            state, name = "waiting", self._waiting[folded]
        else:
            # An unknown receiver can be a second gateway or a service tool, so
            # it is no sign of a problem. Whatever is also listened to is there
            # already, from the inbound tables.
            state = "receiver" if reported_to else "unknown"
            if state == "unknown" and is_base_address(linked.device_id):
                # A gateway or a radio stick sends from there, never a wall
                # switch that someone forgot.
                state, kind = "base", "unknown"
            elif kind == "button" and (given := self._names.get(folded.upper())):
                state, name = "named", given
        self._nodes[key] = {
            "key": key,
            "id": (
                linked.device_id
                if name and state != "named"
                else f"…{linked.device_id[-SHOWN_ID_CHARS:]}"
            ),
            "name": name,
            "area": area,
            "kind": kind,
            "symbol": kind,
            "outputs": None,
            "disabled": False,
            "actuator": reported_to and state != "receiver",
            "state": state,
            "channels": 1,
            "tables_known": False,
            "tables_expected": False,
            "tables_read_at": None,
            "dbm": None,
            "signal": None,
            "direct_dbm": None,
            "repeater_dbm": None,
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
def _async_gateway_ids(hass: HomeAssistant) -> frozenset[str]:
    """Return the addresses of all gateways, which are never passed on."""
    # A disabled gateway is not shown, but its address stays a secret.
    return frozenset(
        address
        for entry in hass.config_entries.async_entries(DOMAIN, include_ignore=False)
        for address in gateway_addresses(
            entry.data[CONF_EAG_ID],
            entry.runtime_data.coordinator.gateway_info.get("baseId")
            if entry.state is ConfigEntryState.LOADED
            else None,
        )
    )


@callback
def async_describe_sender(
    hass: HomeAssistant, entry: ConfigEntry[Any], address: str, heard: dict[str, str]
) -> dict[str, Any] | None:
    """Return the device with this address, None for a gateway itself.

    ``heard`` holds the keys of senders that are in no link table.
    """
    gateway_ids = _async_gateway_ids(hass)
    if address.upper() in gateway_ids | NO_DEVICE:
        return None
    return _GatewayPlan(
        hass, entry, gateway_ids, entry.runtime_data.coordinator
    ).sender(address, heard)


@callback
def async_unknown_key(hass: HomeAssistant, address: str) -> str:
    """Return the random key that stands for an unknown address in the plan."""
    return hass.data.setdefault(DATA_KEYS, {}).setdefault(
        address.casefold(), _random_key()
    )


@callback
def async_unknown_switch(
    hass: HomeAssistant,
    entry: ConfigEntry[Any],
    key: str,
    kinds: Collection[str] = ("button",),
) -> str | None:
    """Return the address, in upper case, of an unknown wall switch in the plan.

    ``kinds`` says what else it may be.
    """
    devices, _ = _GatewayPlan(
        hass, entry, _async_gateway_ids(hass), entry.runtime_data.coordinator
    ).build()
    if not any(
        node["key"] == key
        and node["kind"] in kinds
        and node["state"] in ("unknown", "named")
        for node in devices
    ):
        return None
    return next(
        folded.upper() for folded, known in hass.data[DATA_KEYS].items() if known == key
    )


@callback
def async_build_plan(hass: HomeAssistant) -> list[dict[str, Any]]:
    """Return the link plan of every gateway that is set up."""
    gateway_ids = _async_gateway_ids(hass)
    entries = hass.config_entries.async_entries(
        DOMAIN, include_ignore=False, include_disabled=False
    )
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
