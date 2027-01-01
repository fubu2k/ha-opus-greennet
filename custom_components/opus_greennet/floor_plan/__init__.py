"""Floor plan tab: where the devices are and how well each one is received.

The page draws the reception from what the link plan and the last days already
tell, so nothing is asked of the gateway and nothing is sent over the radio. The
gateway does not say which repeater passed a telegram on; the plan only shows
which devices have their repeater switched on.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable, Mapping
from contextlib import suppress
from pathlib import Path
from typing import Any, cast

import probatio as vol
from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.util.hass_dict import HassKey

from ..alarm_outputs import alarm_outputs, async_store_alarms, valid_outputs
from ..bridge_page import DATA_LINK_MODULE, Tab, async_add_tab, async_serve_module
from ..const import CONF_EAG_ID, DOMAIN, KEY_REPEATER_STATE, log_eurid
from ..coordinator import OpusGreenNetCoordinator
from ..enocean_device import EnOceanDevice
from ..link_plan.plan import UNKNOWN_PREFIX, async_unknown_key, async_unknown_switch
from ..page_log import logged_async
from ..protocol import supports_heating_zones, supports_repeater_state
from ..system_check.checks import can_be_watched, can_repeat, repeater_of
from ..wire import sendable
from ..write_access import setting_writes_allowed
from .alarm import async_alarm_choice, can_be_alarm, shown_symbol
from .heating import heating_state
from .store import (
    GATEWAY,
    RADIO,
    FileFloor,
    Floor,
    FloorPlanError,
    Place,
    SavedFloor,
    async_export_by_id,
    async_floors,
    async_image,
    async_import,
    async_move_floor,
    async_place,
    async_remove_floor,
    async_save_floor,
    async_set_image,
    async_set_openings,
    async_set_rooms,
    async_set_signs,
    clean_name,
    placeable,
    revisions,
    valid_device,
    valid_openings,
    valid_place,
    valid_rooms,
    valid_saved,
    valid_signs,
)

_LOGGER = logging.getLogger(__name__)

DATA_READY: HassKey[bool] = HassKey(f"{DOMAIN}_floor_plan")
# The address of the script of this page, which the house dashboard draws with.
DATA_PLAN_MODULE: HassKey[str] = HassKey(f"{DOMAIN}_floor_plan_module")
COMMAND = f"{DOMAIN}/floor_plan"
PANEL_ELEMENT = "opus-floor-plan-panel"
PANEL_FILE = Path(__file__).parent / "frontend" / f"{PANEL_ELEMENT}.js"
# The page is written in several files. It fetches them itself.
PAGE_FILES = tuple(
    PANEL_FILE.with_name(name)
    for name in (
        "opus-plan-tools.js",
        "opus-plan-style.js",
        "opus-plan-rooms.js",
        "opus-plan-house.js",
        "opus-plan-links.js",
        "opus-plan-placing.js",
    )
)
# Loaded by the page itself from the same address, most only when a plan is read.
READER_FILES = PAGE_FILES + tuple(
    PANEL_FILE.with_name(name)
    for name in (
        "opus-plan-reader.js",
        "opus-electric-plan.js",
        "opus-pdf.js",
        "opus-pdf-worker.js",
        # Scanned pages in a PDF: fax and JPEG 2000 pictures, and their colours.
        "jbig2.wasm",
        "openjpeg.wasm",
        "qcms_bg.wasm",
    )
)
REPEATER_ACTIVE = ("level_1", "level_2")
REPEATER_OFF = "off"

_ENTRY: dict[str | vol.Marker, Any] = {vol.Required("entry_id"): str}
_FLOOR: dict[str | vol.Marker, Any] = {**_ENTRY, vol.Required("floor_id"): str}
# The marks of what the page had read, missing from a page that is older.
_KNOWN: dict[str | vol.Marker, Any] = {vol.Optional("revisions"): dict}

type Handler = Callable[
    [HomeAssistant, ConfigEntry[Any], dict[str, Any]], Awaitable[dict[str, Any] | None]
]


async def async_setup_floor_plan(hass: HomeAssistant) -> None:
    """Register the commands once and add the tab.

    Without the frontend there is no page.
    """
    if DATA_READY in hass.data or not {"frontend", "http"}.issubset(
        hass.config.components
    ):
        return
    hass.data[DATA_READY] = True

    websocket_api.async_register_command(hass, _handle_get)
    # What is wrong in these fields is checked by the handlers: Home Assistant
    # logs what a schema refuses, and a picture does not belong in a log.
    _register(hass, "image", {**_ENTRY, vol.Required("image_id"): str}, _image)
    _register(
        hass,
        "save_floor",
        {
            **_ENTRY,
            vol.Optional("floor_id"): str,
            vol.Required("name"): str,
            vol.Optional("unit"): str,
        },
        _save_floor,
    )
    _register(hass, "move_floor", {**_FLOOR, vol.Required("to"): int}, _move_floor)
    _register(hass, "remove_floor", _FLOOR, _remove_floor)
    _register(
        hass,
        "set_image",
        {
            **_FLOOR,
            vol.Required("image"): object,
            vol.Optional("turned"): vol.All(int, vol.Range(0, 3)),
            **_KNOWN,
        },
        _set_image,
    )
    _register(
        hass,
        "set_rooms",
        {
            **_FLOOR,
            vol.Required("rooms"): object,
            vol.Required("image_hidden"): bool,
            **_KNOWN,
        },
        _set_rooms,
    )
    _register(
        hass,
        "set_signs",
        {**_FLOOR, vol.Required("signs"): object, **_KNOWN},
        _set_signs,
    )
    _register(
        hass,
        "set_openings",
        {**_FLOOR, vol.Required("openings"): object, **_KNOWN},
        _set_openings,
    )
    _register(
        hass,
        "place",
        {**_FLOOR, vol.Required("device_id"): str, vol.Required("at"): object},
        _place,
    )
    _register(
        hass,
        "set_repeater",
        {**_ENTRY, vol.Required("device_id"): str, vol.Required("on"): bool},
        _set_repeater,
    )
    _register(
        hass,
        "set_alarm",
        {
            **_ENTRY,
            vol.Required("device_id"): str,
            vol.Required("channel"): int,
            vol.Required("on"): bool,
        },
        _set_alarm,
    )
    _register(
        hass,
        "take_gone",
        {**_ENTRY, vol.Required("devices"): [str]},
        _take_gone,
    )
    _register(
        hass,
        "export",
        {**_ENTRY, vol.Optional("others", default=False): bool},
        _export,
    )
    _register(
        hass,
        "import_floor",
        {**_ENTRY, vol.Required("floor"): object, vol.Required("replace"): bool},
        _import_floor,
    )
    module_url = await async_serve_module(hass, PANEL_FILE, *READER_FILES)
    hass.data[DATA_PLAN_MODULE] = module_url
    async_add_tab(
        hass,
        Tab(
            path="floor-plan",
            element=PANEL_ELEMENT,
            module_url=module_url,
            english="Floor plan",
            german="Grundriss",
            # Reached from the views of the devices.
            nav=False,
            parent="devices",
        ),
    )


@callback
def _register(
    hass: HomeAssistant,
    name: str,
    fields: dict[str | vol.Marker, Any],
    handler: Handler,
) -> None:
    """Register a command about one gateway."""

    @websocket_api.require_admin
    @websocket_api.websocket_command(
        {vol.Required("type"): f"{COMMAND}/{name}", **fields}
    )
    @websocket_api.async_response
    @logged_async
    async def handle(
        hass: HomeAssistant,
        connection: websocket_api.ActiveConnection,
        msg: dict[str, Any],
    ) -> None:
        entry = hass.config_entries.async_get_entry(msg["entry_id"])
        try:
            if entry is None or entry.domain != DOMAIN:
                raise FloorPlanError("not_found")
            result = await handler(hass, entry, msg)
        except FloorPlanError as err:
            connection.send_error(msg["id"], err.code, err.code)
            return
        connection.send_result(msg["id"], result)

    websocket_api.async_register_command(hass, handle)


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): f"{COMMAND}/get"})
@websocket_api.async_response
@logged_async
async def _handle_get(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Send the floors of all gateways, without the pictures."""
    gateways = []
    for entry in hass.config_entries.async_entries(
        DOMAIN, include_ignore=False, include_disabled=False
    ):
        gateway: dict[str, Any] = {
            "entry_id": entry.entry_id,
            # None when they cannot be read.
            "floors": None,
            "repeaters": _repeaters(hass, entry),
            # The devices whose repeater the page may switch, and how it is set.
            "repeater_modes": _repeater_modes(hass, entry),
            # A trial switches one repeater in turns; another change ends it.
            "repeater_trial": _trial_active(hass, entry),
            "writes": setting_writes_allowed(entry),
            # The devices whose settings the page can offer to change.
            "settable": _settable(hass, entry),
            # What each device is, for its icon.
            "symbols": _symbols(hass, entry),
            # Temperatures and valves, for the devices of the heating.
            "heating": _heating(hass, entry),
            # Where the page finds in Home Assistant whether a device is on.
            "live": _live(hass, entry),
            # What can be an alarm system, output by output.
            "alarms": _alarms(hass, entry),
            "live_gateway": (
                entry.runtime_data.gateway_device_id
                if entry.state is ConfigEntryState.LOADED
                else None
            ),
            # Whether its firmware could link them; the page does not do it yet.
            "heating_zones": _heating_zones(entry),
        }
        with suppress(FloorPlanError):
            floors = await async_floors(hass, entry.entry_id)
            gateway["gone"] = _gone(hass, entry, floors)
            for floor in floors:
                floor["places"] = _shown_places(hass, entry, floor["places"])
            # The page sends the revisions back with what it changes.
            gateway["floors"] = [
                {**floor, "revisions": revisions(floor)} for floor in floors
            ]
        gateways.append(gateway)
    # Where the page finds what a wall switch can do; None without the backup tab.
    links = hass.data.get(DATA_LINK_MODULE)
    connection.send_result(
        msg["id"],
        sendable(
            {
                "gateways": gateways,
                "link_module": links,
                # Whether the house dashboard is shown; None without it.
                "house": _house_shown(hass),
                # Whether every user sees the automations there.
                "house_automations": _house_automations(hass),
                # Whether devices of other brands have a place on it.
                "house_others": _house_others(hass),
            }
        ),
    )


@callback
def _house_others(hass: HomeAssistant) -> bool:
    from ..house.store import DATA_HOUSE

    return (house := hass.data.get(DATA_HOUSE)) is not None and bool(house.places)


@callback
def _gone(
    hass: HomeAssistant, entry: ConfigEntry[Any], floors: list[Floor]
) -> dict[str, dict[str, str]]:
    """Return the names of placed devices that do not exist any more.

    Their places stay until somebody takes them away: a device that is learned
    again is back where it was. Nothing is gone while the gateway is not loaded.
    """
    from ..house.store import DATA_HOUSE

    if entry.state is not ConfigEntryState.LOADED:
        return {"opus": {}, "others": {}}
    names = _device_names(hass, entry)
    house = hass.data.get(DATA_HOUSE)
    return {
        "opus": {
            key: names.get(key, key)
            for floor in floors
            for key in floor["places"]
            if _is_gone(hass, entry, key)
        },
        "others": {
            key: house.name_of(key)
            for key in house.gone_of(floor["id"] for floor in floors)
        }
        if house is not None
        else {},
    }


@callback
def _is_gone(hass: HomeAssistant, entry: ConfigEntry[Any], key: str) -> bool:
    return (
        entry.state is ConfigEntryState.LOADED
        and key != GATEWAY
        and not key.startswith(RADIO)
        and not _is_known(hass, entry, key)
    )


def _shown_places(
    hass: HomeAssistant, entry: ConfigEntry[Any], places: dict[str, Place]
) -> dict[str, Place]:
    """Return the places as the page names them.

    The address of a sender that only link tables name may be another gateway's,
    so the page gets the key the link plan has for it.
    """
    known: set[str] = set()
    if entry.state is ConfigEntryState.LOADED:
        known = placeable(entry.runtime_data.coordinator)
    shown = {key: at for key, at in places.items() if not key.startswith(RADIO)}
    for key in places.keys() - shown.keys():
        address = key.removeprefix(RADIO)
        if address in known:
            # The gateway lists it by now.
            shown.setdefault(address, places[key])
        elif key in known:
            shown[async_unknown_key(hass, address).upper()] = places[key]
    return shown


def _symbols(hass: HomeAssistant, entry: ConfigEntry[Any]) -> dict[str, str]:
    if entry.state is not ConfigEntryState.LOADED:
        return {}
    return {
        device_id.upper(): shown_symbol(entry, device)
        for device_id, device in _listed(hass, entry).items()
    }


def _alarms(
    hass: HomeAssistant, entry: ConfigEntry[Any]
) -> dict[str, list[dict[str, Any]]]:
    if entry.state is not ConfigEntryState.LOADED:
        return {}
    coordinator: OpusGreenNetCoordinator = entry.runtime_data.coordinator
    return {
        device_id.upper(): outputs
        for device_id, device in _listed(hass, entry).items()
        if (outputs := async_alarm_choice(hass, entry, coordinator.eag_id, device))
    }


def _live(hass: HomeAssistant, entry: ConfigEntry[Any]) -> dict[str, dict[str, Any]]:
    """Return the ID of each device in Home Assistant."""
    if entry.state is not ConfigEntryState.LOADED:
        return {}
    coordinator: OpusGreenNetCoordinator = entry.runtime_data.coordinator
    registry = dr.async_get(hass)
    found: dict[str, dict[str, Any]] = {}
    for device_id in _listed(hass, entry):
        registered = registry.async_get_device_by_identifier(
            (DOMAIN, f"{coordinator.eag_id}_{device_id}"), entry.entry_id
        )
        if registered is None:
            continue
        found[device_id.upper()] = {"id": registered.id}
    return found


@callback
def _listed(hass: HomeAssistant, entry: ConfigEntry[Any]) -> dict[str, EnOceanDevice]:
    """Return the devices of a loaded gateway, without any gateway among them."""
    from ..system_check import gateway_ids

    coordinator: OpusGreenNetCoordinator = entry.runtime_data.coordinator
    gateways = gateway_ids(hass) | {coordinator.eag_id.upper()}
    return {
        device_id: device
        for device_id, device in coordinator.devices.items()
        if device_id.upper() not in gateways
    }


def _heating(hass: HomeAssistant, entry: ConfigEntry[Any]) -> dict[str, dict[str, Any]]:
    if entry.state is not ConfigEntryState.LOADED:
        return {}
    return {
        device_id.upper(): state
        for device_id, device in _listed(hass, entry).items()
        if (state := heating_state(device)) is not None
    }


def _heating_zones(entry: ConfigEntry[Any]) -> bool:
    if entry.state is not ConfigEntryState.LOADED:
        return False
    coordinator: OpusGreenNetCoordinator = entry.runtime_data.coordinator
    return supports_heating_zones(coordinator.gateway_info.get("version"))


def _repeaters(hass: HomeAssistant, entry: ConfigEntry[Any]) -> list[str]:
    """Return the devices whose repeater is known to be switched on."""
    if entry.state is not ConfigEntryState.LOADED:
        return []
    return [
        device_id
        for device_id, device in _listed(hass, entry).items()
        if supports_repeater_state(device)
        and (channel := device.channels.get(0)) is not None
        and channel.repeater in REPEATER_ACTIVE
    ]


def _switchable(hass: HomeAssistant, entry: ConfigEntry[Any]) -> dict[str, Any]:
    """Return the devices whose repeater the page may switch, by their ID.

    Blinds are left out, as in the repeater trial, and so is a gateway that the
    list of devices names: its ID is its first password.
    """
    if entry.state is not ConfigEntryState.LOADED:
        return {}
    coordinator: OpusGreenNetCoordinator = entry.runtime_data.coordinator
    return {
        device_id.upper(): device
        for device_id, device in _listed(hass, entry).items()
        if device_id not in coordinator.deleted_device_ids and can_repeat(device)
    }


def _settable(hass: HomeAssistant, entry: ConfigEntry[Any]) -> list[str]:
    """Return the actuators, without a gateway that the list of devices names."""
    if entry.state is not ConfigEntryState.LOADED:
        return []
    coordinator: OpusGreenNetCoordinator = entry.runtime_data.coordinator
    return [
        device_id.upper()
        for device_id, device in _listed(hass, entry).items()
        if device_id not in coordinator.deleted_device_ids
        and not device.read_only
        and can_be_watched(device)
    ]


def _repeater_modes(hass: HomeAssistant, entry: ConfigEntry[Any]) -> dict[str, str]:
    """Return how the repeater of each of these devices is set."""
    return {
        device_id: str(repeater_of(device))
        for device_id, device in _switchable(hass, entry).items()
    }


def _house_shown(hass: HomeAssistant) -> bool | None:
    from ..house.store import DATA_HOUSE

    house = hass.data.get(DATA_HOUSE)
    return None if house is None else house.shown


def _house_automations(hass: HomeAssistant) -> bool:
    from ..house.store import DATA_HOUSE

    house = hass.data.get(DATA_HOUSE)
    return house is not None and house.automations


def _trial_active(hass: HomeAssistant, entry: ConfigEntry[Any]) -> bool:
    """Return whether a repeater of this gateway is being tried out."""
    from ..repeater_trial import DATA_REPEATER_TRIAL

    trial = hass.data.get(DATA_REPEATER_TRIAL)
    return (
        trial is not None
        and trial.active
        and trial.trial is not None
        and trial.trial["entry_id"] == entry.entry_id
    )


async def _set_repeater(
    hass: HomeAssistant, entry: ConfigEntry[Any], msg: dict[str, Any]
) -> dict[str, Any]:
    """Switch the repeater of one device on or off and say how it is set then.

    The same way as the select entity and the repeater trial: written, read back
    and adopted only when the device confirms it.
    """
    if entry.state is not ConfigEntryState.LOADED:
        raise FloorPlanError("not_found")
    coordinator: OpusGreenNetCoordinator = entry.runtime_data.coordinator
    device = _switchable(hass, entry).get(msg["device_id"].upper())
    if device is None:
        raise FloorPlanError("not_found")
    if not setting_writes_allowed(entry):
        raise FloorPlanError("write_access")
    if _trial_active(hass, entry):
        raise FloorPlanError("repeater_trial")
    now = repeater_of(device)
    # A level that is already on stays as it is.
    mode = (
        REPEATER_OFF
        if not msg["on"]
        else now
        if now in REPEATER_ACTIVE
        else REPEATER_ACTIVE[0]
    )
    if mode != now:
        try:
            await coordinator.async_set_device_option(
                device.device_id, KEY_REPEATER_STATE, mode
            )
        except HomeAssistantError as err:
            _LOGGER.warning(
                "Repeater of device %s not switched from the floor plan: %s",
                device.device_id,
                type(err).__name__,
            )
            raise FloorPlanError("repeater_failed") from err
        # Written on this page, so nobody has to be warned about it.
        from ..config_backup import DATA_MANAGER

        if (manager := hass.data.get(DATA_MANAGER)) is not None:
            await manager.deviations.async_repeater_set(
                entry.entry_id, device.device_id, mode
            )
    return {"mode": repeater_of(device)}


async def _image(
    hass: HomeAssistant, entry: ConfigEntry[Any], msg: dict[str, Any]
) -> dict[str, Any]:
    data = await async_image(hass, entry.entry_id, msg["image_id"])
    if data is None:
        raise FloorPlanError("not_found")
    return {"data": data}


async def _save_floor(
    hass: HomeAssistant, entry: ConfigEntry[Any], msg: dict[str, Any]
) -> dict[str, Any]:
    if not (name := clean_name(msg["name"])):
        raise FloorPlanError("bad_name")
    unit = clean_name(msg["unit"]) if "unit" in msg else None
    if "unit" in msg and unit is None:
        raise FloorPlanError("bad_name")
    floor_id = await async_save_floor(
        hass, entry.entry_id, msg.get("floor_id"), name, unit
    )
    return sendable({"floor_id": floor_id, "name": name})


async def _move_floor(
    hass: HomeAssistant, entry: ConfigEntry[Any], msg: dict[str, Any]
) -> None:
    await async_move_floor(hass, entry.entry_id, msg["floor_id"], msg["to"])


async def _remove_floor(
    hass: HomeAssistant, entry: ConfigEntry[Any], msg: dict[str, Any]
) -> None:
    await async_remove_floor(hass, entry.entry_id, msg["floor_id"])


async def _set_image(
    hass: HomeAssistant, entry: ConfigEntry[Any], msg: dict[str, Any]
) -> dict[str, Any]:
    picture = msg["image"]
    if picture is not None:
        if not isinstance(picture, dict) or not isinstance(picture.get("data"), str):
            raise FloorPlanError("no_image")
        picture = (picture["data"], picture.get("width"), picture.get("height"))
    turned = int(msg.get("turned", 0))
    image, marks = await async_set_image(
        hass,
        entry.entry_id,
        msg["floor_id"],
        picture,
        turned=turned,
        known=msg.get("revisions"),
    )
    if turned:
        await _turn_others(hass, msg["floor_id"], turned)
    return {
        "image": image,
        "revisions": marks,
    }


async def _set_rooms(
    hass: HomeAssistant, entry: ConfigEntry[Any], msg: dict[str, Any]
) -> dict[str, Any]:
    if (rooms := valid_rooms(msg["rooms"])) is None:
        raise FloorPlanError("bad_room")
    marks = await async_set_rooms(
        hass,
        entry.entry_id,
        msg["floor_id"],
        rooms,
        msg["image_hidden"],
        msg.get("revisions"),
    )
    return {"revisions": marks}


async def _set_signs(
    hass: HomeAssistant, entry: ConfigEntry[Any], msg: dict[str, Any]
) -> dict[str, Any]:
    if (signs := valid_signs(msg["signs"])) is None:
        raise FloorPlanError("bad_sign")
    marks = await async_set_signs(
        hass,
        entry.entry_id,
        msg["floor_id"],
        signs,
        msg.get("revisions"),
    )
    return {"revisions": marks}


async def _set_alarm(
    hass: HomeAssistant, entry: ConfigEntry[Any], msg: dict[str, Any]
) -> dict[str, Any]:
    """Keep that an alarm system hangs on an output; the device is not asked."""
    if entry.state is not ConfigEntryState.LOADED:
        raise FloorPlanError("not_found")
    coordinator: OpusGreenNetCoordinator = entry.runtime_data.coordinator
    wanted = msg["device_id"].upper()
    device = next(
        (d for d in coordinator.devices.values() if d.device_id.upper() == wanted), None
    )
    if (
        device is None
        or not can_be_alarm(device)
        or msg["channel"] not in range(device.channel_count)
    ):
        raise FloorPlanError("not_found")
    key = f"{device.device_id.upper()}_{msg['channel']}"
    chosen = alarm_outputs(entry)
    async_store_alarms(hass, entry, chosen | {key} if msg["on"] else chosen - {key})
    return {
        "symbol": shown_symbol(entry, device),
        "outputs": async_alarm_choice(hass, entry, coordinator.eag_id, device),
    }


async def _set_openings(
    hass: HomeAssistant, entry: ConfigEntry[Any], msg: dict[str, Any]
) -> dict[str, Any]:
    if (openings := valid_openings(msg["openings"])) is None:
        raise FloorPlanError("bad_opening")
    marks = await async_set_openings(
        hass,
        entry.entry_id,
        msg["floor_id"],
        openings,
        msg.get("revisions"),
    )
    return {"revisions": marks}


async def _place(
    hass: HomeAssistant, entry: ConfigEntry[Any], msg: dict[str, Any]
) -> None:
    device = valid_device(msg["device_id"])
    key = msg["device_id"].lower()
    if key.startswith(UNKNOWN_PREFIX):
        if entry.state is not ConfigEntryState.LOADED:
            raise FloorPlanError("not_found")
        address = async_unknown_switch(hass, entry, key, ("button", "sensor"))
        device = None if address is None else f"{RADIO}{address}"
    elif device is not None and device.startswith(RADIO):
        # The page never names an address this way.
        device = None
    if device is None:
        raise FloorPlanError("not_found")
    if msg["at"] is None:
        await async_place(hass, entry.entry_id, msg["floor_id"], device, None)
        return
    if (at := valid_place(msg["at"])) is None:
        raise FloorPlanError("bad_place")
    if (
        device != GATEWAY
        and not device.startswith(RADIO)
        and not _is_known(hass, entry, device)
    ):
        raise FloorPlanError("not_found")
    await async_place(hass, entry.entry_id, msg["floor_id"], device, at)


async def _take_gone(
    hass: HomeAssistant, entry: ConfigEntry[Any], msg: dict[str, Any]
) -> None:
    """Take devices off the plans that do not exist any more, and only those."""
    from ..house.store import DATA_HOUSE, HouseError

    wanted = set(msg["devices"])
    floors = await async_floors(hass, entry.entry_id)
    gone = _gone(hass, entry, floors)
    for floor in floors:
        for key in wanted & gone["opus"].keys() & floor["places"].keys():
            await async_place(hass, entry.entry_id, floor["id"], key, None)
    if others := wanted & gone["others"].keys():
        try:
            await hass.data[DATA_HOUSE].async_place("", dict.fromkeys(others))
        except HouseError as err:
            raise FloorPlanError("save_failed") from err


async def _export(
    hass: HomeAssistant, entry: ConfigEntry[Any], msg: dict[str, Any]
) -> dict[str, Any]:
    """Send the floors as a file holds them, pictures included.

    The devices of other brands belong to the house dashboard, not to OPUS. They
    are only in the file if that was asked for. What does not exist any more is
    left out and named, unless the gateway is not there to tell. The ID of a
    gateway is its first password and is never in the file.
    """
    from ..house.store import DATA_HOUSE
    from ..system_check import gateway_ids

    gateways = gateway_ids(hass)
    house = hass.data.get(DATA_HOUSE) if msg["others"] else None
    marked = alarm_outputs(entry)
    names = _device_names(hass, entry)
    floors: list[FileFloor] = []
    left_out = 0
    gone: dict[str, str] = {}
    gone_others: dict[str, str] = {}
    for floor_id, saved in await async_export_by_id(hass, entry.entry_id):
        # The full address of a sender nobody listed stays here.
        places = {
            key: at for key, at in saved["places"].items() if not key.startswith(RADIO)
        }
        left_out += len(saved["places"]) - len(places)
        lost = {key for key in places if key in gateways or _is_gone(hass, entry, key)}
        gone |= {
            key: names.get(key, log_eurid(key) if key in gateways else key)
            for key in lost
        }
        places = {key: at for key, at in places.items() if key not in lost}
        saved["places"] = places
        floor = cast(FileFloor, saved)
        floor["names"] = {key: names[key] for key in places if key in names}
        if house is not None and (others := house.places.get(floor_id)):
            away = {key: house.name_of(key) for key in house.gone_of([floor_id])}
            gone_others |= away
            floor["others"] = {k: at for k, at in others.items() if k not in away}
            floor["names"] |= {key: house.name_of(key) for key in floor["others"]}
        if alarms := sorted(key for key in marked if key.partition("_")[0] in places):
            floor["alarms"] = alarms
        floors.append(floor)
    return sendable(
        {
            "floors": floors,
            "left_out": left_out,
            "gone": sorted(gone.values()),
            "gone_others": sorted(gone_others.values()),
        }
    )


async def _import_floor(
    hass: HomeAssistant, entry: ConfigEntry[Any], msg: dict[str, Any]
) -> dict[str, Any]:
    """Take one floor from a file. One at a time: a message has a largest size."""
    if (saved := valid_saved(msg["floor"])) is None:
        raise FloorPlanError("bad_file")
    if (
        saved["places"].keys() - {GATEWAY}
        and entry.state is not ConfigEntryState.LOADED
    ):
        # Which devices there are is not known yet; all would lose their place.
        raise FloorPlanError("not_ready")
    names = _names_in(msg["floor"])
    gone = [
        names.get(key, key)
        for key in saved["places"]
        if key != GATEWAY and not _is_known(hass, entry, key)
    ]
    floor_id, _ = await async_import(
        hass,
        entry.entry_id,
        saved,
        replace=msg["replace"],
        known=lambda device: _is_known(hass, entry, device),
        keep_senders=True,
    )
    others, stored = await _import_others(hass, floor_id, msg["floor"].get("others"))
    _import_alarms(hass, entry, saved, msg["floor"].get("alarms"))
    return sendable(
        {
            "floor_id": floor_id,
            "gone": gone,
            "gone_others": [names.get(key, key) for key in others],
            "others_stored": stored,
        }
    )


def _device_names(hass: HomeAssistant, entry: ConfigEntry[Any]) -> dict[str, str]:
    """Return what the user calls the devices of the gateway, by their ID."""
    prefix = f"{entry.data.get(CONF_EAG_ID, '')}_".casefold()
    return {
        identifier[len(prefix) :].upper(): name
        for device in dr.async_entries_for_config_entry(
            dr.async_get(hass), entry.entry_id
        )
        for domain, identifier in device.identifiers
        if domain == DOMAIN
        and identifier.casefold().startswith(prefix)
        and (name := device.name_by_user or device.name)
    }


def _names_in(floor: Mapping[str, Any]) -> dict[str, str]:
    """Return the names of devices in a file; it can come from anywhere."""
    names = floor.get("names")
    return {
        key: name
        for key, value in (names if isinstance(names, dict) else {}).items()
        if (name := clean_name(value))
    }


async def _turn_others(hass: HomeAssistant, floor_id: str, quarters: int) -> None:
    """Turn the devices of other brands with the picture of their floor."""
    from ..house.store import DATA_HOUSE, HouseError

    if (house := hass.data.get(DATA_HOUSE)) is None:
        return
    try:
        await house.async_turn(floor_id, quarters)
    except HouseError as err:
        # The plan is turned already; these can be moved by hand.
        _LOGGER.warning("The house dashboard could not be changed: %s", err.code)


async def _import_others(
    hass: HomeAssistant, floor_id: str, others: object
) -> tuple[list[str], bool]:
    """Put the devices of other brands back.

    Return those that do not exist here, and whether the rest could be stored.

    Those that are on the dashboard and not in the file stay where they are.
    """
    from ..house.store import DATA_HOUSE, HouseError, async_is_other, valid_key

    if not isinstance(others, dict) or not others:
        return [], True
    if (house := hass.data.get(DATA_HOUSE)) is None:
        return [], False
    places = {
        key: place
        for name, at in others.items()
        if (key := valid_key(name))
        and (place := valid_place(at))
        and async_is_other(hass, key)
    }
    try:
        await house.async_place(floor_id, places)
    except HouseError as err:
        _LOGGER.warning("The house dashboard could not be changed: %s", err.code)
        return [], False
    return [str(key) for key in others if key not in places], True


@callback
def _import_alarms(
    hass: HomeAssistant, entry: ConfigEntry[Any], saved: SavedFloor, alarms: object
) -> None:
    """Mark the outputs again that an alarm system hangs on; none is taken away."""
    if entry.state is not ConfigEntryState.LOADED:
        return
    coordinator: OpusGreenNetCoordinator = entry.runtime_data.coordinator
    marked = alarm_outputs(entry)
    for output in valid_outputs(alarms):
        address, _, channel = output.partition("_")
        device = coordinator.get_device(address)
        if (
            address in saved["places"]
            and device is not None
            and can_be_alarm(device)
            and int(channel) < device.channel_count
        ):
            marked.add(f"{address}_{int(channel)}")
    async_store_alarms(hass, entry, marked)


def _is_known(hass: HomeAssistant, entry: ConfigEntry[Any], device_id: str) -> bool:
    """Return whether this is a device of the gateway, and no gateway itself."""
    if entry.state is not ConfigEntryState.LOADED:
        return False
    # The ID of a gateway is its first password and is not written down here.
    if any(
        other.data.get(CONF_EAG_ID, "").upper() == device_id
        for other in hass.config_entries.async_entries(DOMAIN)
    ):
        return False
    return any(
        known.upper() == device_id for known in entry.runtime_data.coordinator.devices
    )
