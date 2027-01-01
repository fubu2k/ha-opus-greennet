"""House dashboard: the floor plan to look at and to switch from, for every day.

A page of its own in the sidebar, off until an administrator switches it on in
the floor plan. It takes the rooms and the devices from there and shows devices
of other integrations beside them. Everything is switched by the actions of Home
Assistant. No command here writes to a gateway, to a device or to the floor plan,
so nothing of OPUS can be changed from this page.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Final

import probatio as vol
from homeassistant.auth.models import User
from homeassistant.auth.permissions.const import POLICY_READ
from homeassistant.components import websocket_api
from homeassistant.config_entries import (
    SIGNAL_CONFIG_ENTRY_CHANGED,
    ConfigEntry,
    ConfigEntryChange,
    ConfigEntryState,
)
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.util.hass_dict import HassKey

from ..alarm_outputs import async_alarm_outputs_anywhere
from ..bridge_page import async_serve_module
from ..const import CONF_EAG_ID, DOMAIN
from ..coordinator import (
    SIGNAL_COMMAND_ANSWER,
    SIGNAL_COVER_GOALS,
    OpusGreenNetCoordinator,
)
from ..floor_plan import DATA_PLAN_MODULE
from ..floor_plan.alarm import async_alarm_choice, shown_symbol
from ..floor_plan.heating import heating_state
from ..floor_plan.store import (
    Floor,
    FloorPlanError,
    Place,
    async_floors,
    async_image,
    valid_place,
)
from ..floor_plan.symbols import SIREN, UNKNOWN
from ..link_plan.plan import async_build_plan
from ..listeners import async_listen_while_set_up
from ..page_log import logged, logged_async
from ..told_apart import OUTPUT_DOMAINS
from ..wire import sendable
from .automations import async_automations
from .store import (
    DATA_HOUSE,
    HouseError,
    HouseStore,
    Known,
    async_is_other,
    valid_key,
    valid_scenes,
)

_LOGGER = logging.getLogger(__name__)

COMMAND = f"{DOMAIN}/house"
PANEL_URL_PATH = "opus-house"
PANEL_ELEMENT = "opus-house-panel"
PANEL_FILE = Path(__file__).parent / "frontend" / f"{PANEL_ELEMENT}.js"
TITLES: Final = {"de": "Mein Haus", "en": "My home"}
# The addresses of the script of this page and of the plan it draws.
DATA_MODULES: HassKey[dict[str, str]] = HassKey(f"{DOMAIN}_house_modules")


async def async_setup_house(hass: HomeAssistant) -> None:
    """Register the commands once, and show the page if it is switched on.

    It draws with the script of the floor plan and needs that one first.
    """
    if DATA_HOUSE in hass.data or (plan := hass.data.get(DATA_PLAN_MODULE)) is None:
        return
    hass.data[DATA_HOUSE] = store = HouseStore(hass)
    await store.async_load()
    for command in (
        _get,
        _image,
        _automations,
        _answers,
        _goals,
        _show,
        _share_automations,
        _scenes,
        _place,
    ):
        websocket_api.async_register_command(hass, command)

    @callback
    def _entry_changed(change: ConfigEntryChange, entry: ConfigEntry) -> None:
        if entry.domain == DOMAIN:
            _update_panel(hass)

    async def _entity_changed(event: Event[er.EventEntityRegistryUpdatedData]) -> None:
        # A device without an entry in the device registry is known by its entity ID.
        if event.data["action"] == "update" and "old_entity_id" in event.data:
            await store.async_renamed(
                event.data["old_entity_id"], event.data["entity_id"]
            )

    async_listen_while_set_up(
        hass,
        lambda: hass.bus.async_listen(
            er.EVENT_ENTITY_REGISTRY_UPDATED, _entity_changed
        ),
    )

    hass.data[DATA_MODULES] = {
        "module_url": await async_serve_module(hass, PANEL_FILE),
        "plan_module": plan,
    }
    async_dispatcher_connect(hass, SIGNAL_CONFIG_ENTRY_CHANGED, _entry_changed)
    _update_panel(hass)


@callback
def _update_panel(hass: HomeAssistant) -> None:
    """Show the page in the sidebar, or take it away."""
    # Only importable where the frontend is installed.
    from homeassistant.components.frontend import (
        async_panel_exists,
        async_register_built_in_panel,
        async_remove_panel,
    )

    wanted = hass.data[DATA_HOUSE].shown and bool(_entries(hass))
    if wanted == async_panel_exists(hass, PANEL_URL_PATH):
        return
    if not wanted:
        async_remove_panel(hass, PANEL_URL_PATH)
        return
    modules = hass.data[DATA_MODULES]
    async_register_built_in_panel(
        hass,
        component_name="custom",
        sidebar_title=TITLES["de" if hass.config.language[:2] == "de" else "en"],
        sidebar_icon="mdi:floor-plan",
        frontend_url_path=PANEL_URL_PATH,
        config={
            "_panel_custom": {
                "name": PANEL_ELEMENT,
                "embed_iframe": False,
                "trust_external": False,
                "module_url": modules["module_url"],
            },
            "plan_module": modules["plan_module"],
        },
        # Also for the user of a tablet at the wall.
        require_admin=False,
    )


@callback
def _sees_automations(
    store: HouseStore, connection: websocket_api.ActiveConnection
) -> bool:
    """Return whether this user may know what the automations do.

    Home Assistant itself only tells administrators.
    """
    return connection.user.is_admin or store.automations


@callback
def _entries(hass: HomeAssistant) -> list[ConfigEntry[Any]]:
    return hass.config_entries.async_entries(
        DOMAIN, include_ignore=False, include_disabled=False
    )


def _shown_store(hass: HomeAssistant) -> HouseStore:
    """Return the store while the page is switched on; without it nobody asks."""
    store = hass.data[DATA_HOUSE]
    if not store.shown:
        raise HouseError("not_shown")
    return store


async def _floors(hass: HomeAssistant) -> list[tuple[ConfigEntry[Any], Floor]]:
    found: list[tuple[ConfigEntry[Any], Floor]] = []
    for entry in _entries(hass):
        try:
            floors = await async_floors(hass, entry.entry_id)
        except FloorPlanError:
            continue
        found += [(entry, floor) for floor in floors]
    return found


@callback
def _registered(hass: HomeAssistant, entry: ConfigEntry[Any]) -> dict[str, str]:
    """Return the ID in Home Assistant of each device of a gateway.

    It comes from the registry, so it is known without the gateway.
    """
    prefix = f"{entry.data.get(CONF_EAG_ID)}_"
    return {
        identifier[1].removeprefix(prefix).upper(): device.id
        for device in dr.async_entries_for_config_entry(
            dr.async_get(hass), entry.entry_id
        )
        for identifier in device.identifiers
        if identifier[0] == DOMAIN and identifier[1].startswith(prefix)
    }


@callback
def _output(hass: HomeAssistant, device_id: str, channel: int) -> str | None:
    """Return the entity of an output, counted from 1, as Home Assistant shows it."""
    own = er.async_entries_for_device(er.async_get(hass), device_id)
    for entity in own:
        if (
            entity.platform == DOMAIN
            and entity.domain in OUTPUT_DOMAINS
            and entity.entity_category is None
            and entity.unique_id.endswith(f"_ch{channel - 1}")
        ):
            shown = _shown_as(hass, entity, own) - {entity.entity_id}
            return min(shown, default=entity.entity_id)
    return None


@callback
def _told(
    hass: HomeAssistant, entry: ConfigEntry[Any], ids: dict[str, str]
) -> tuple[dict[str, Known], dict[str, Any]]:
    """Return what a loaded gateway knows: kinds and heating."""
    known: dict[str, Known] = {}
    heating: dict[str, Any] = {}
    if entry.state is not ConfigEntryState.LOADED:
        return known, heating
    coordinator: OpusGreenNetCoordinator = entry.runtime_data.coordinator
    for device_id, device in coordinator.devices.items():
        if (key := ids.get(device_id.upper())) is None:
            continue
        known[key] = {
            "symbol": shown_symbol(entry, device),
            "alarms": [
                one
                for one in async_alarm_choice(hass, entry, coordinator.eag_id, device)
                if one["entity"]
            ],
        }
        if (state := heating_state(device)) is not None:
            heating[key] = state
    return known, heating


@callback
def _may_read(hass: HomeAssistant, user: User, device_id: str) -> bool:
    """Return whether this user may see what a device of the heating measures."""
    if user.permissions.access_all_entities(POLICY_READ):
        return True
    values = [
        entity.entity_id
        for entity in er.async_entries_for_device(er.async_get(hass), device_id)
        if entity.platform == DOMAIN
        and entity.domain in ("climate", "sensor")
        and entity.entity_category is None
    ]
    return bool(values) and all(
        user.permissions.check_entity(entity, POLICY_READ) for entity in values
    )


@callback
def _links(hass: HomeAssistant, by_entry: dict[str, dict[str, str]]) -> list[Any]:
    """Return which switch or sensor controls which devices without Home Assistant.

    From the link tables the gateway told already. A wall switch that is no
    device of its own has only its name; its address is not passed on.
    """
    found: list[Any] = []
    outputs: dict[tuple[str, int], str | None] = {}
    for plan in async_build_plan(hass):
        ids = by_entry.get(plan["entry_id"], {})
        nodes = {node["key"]: node for node in plan["devices"]}
        by_source: dict[str, dict[str, set[str]]] = {}
        parts: dict[str, dict[str, set[str]]] = {}
        for link in plan["links"]:
            source, target = nodes[link["source"]], ids.get(link["target"].upper())
            known = ids.get(link["source"].upper())
            if target is None or target == known:
                continue
            if known is None and source["state"] not in ("unknown", "named"):
                continue
            rockers = by_source.setdefault(link["source"], {}).setdefault(target, set())
            if link["rocker"] in ("A", "B", "C", "D"):
                rockers.add(link["rocker"])
            channel = link["channel"]
            if nodes[link["target"]]["channels"] < 2 or not isinstance(channel, int):
                continue
            if (output := (target, channel)) not in outputs:
                outputs[output] = _output(hass, *output)
            if (entity_id := outputs[output]) is not None:
                parts.setdefault(link["source"], {}).setdefault(target, set()).add(
                    entity_id
                )
        found += [
            {
                "from": (known := ids.get(source.upper())),
                "name": None if known else nodes[source]["name"],
                "kind": nodes[source]["kind"],
                "to": {key: sorted(rockers) for key, rockers in targets.items()},
                # Which lamp or socket it is, where a device has several.
                "outputs": {
                    key: sorted(entities)
                    for key, entities in parts.get(source, {}).items()
                },
            }
            for source, targets in by_source.items()
        ]
    return found


@callback
def _config_of(
    hass: HomeAssistant, entity: er.RegistryEntry
) -> ConfigEntry[Any] | None:
    if entity.config_entry_id is None:
        return None
    return hass.config_entries.async_get_entry(entity.config_entry_id)


@callback
def _shown_as(
    hass: HomeAssistant, entity: er.RegistryEntry, own: list[er.RegistryEntry]
) -> set[str]:
    """Return an entity and those Home Assistant shows the same output as."""
    return {entity.entity_id} | {
        other.entity_id
        for other in own
        if other.platform == "switch_as_x"
        and (config := _config_of(hass, other)) is not None
        and config.options.get("entity_id") in (entity.entity_id, entity.id)
    }


@callback
def _output_entities(
    hass: HomeAssistant, eag_id: str, device_id: str, channel_id: int
) -> set[str]:
    """Return the lamps, sockets and blinds that are one output of a gateway device."""
    entities = er.async_get(hass)
    found: set[str] = set()
    for domain in ("light", "switch", "cover"):
        for unique_id in (
            f"{eag_id}_{device_id}_ch{channel_id}",
            f"{eag_id}_{device_id}",
        ):
            if (
                entity_id := entities.async_get_entity_id(domain, DOMAIN, unique_id)
            ) is None or (entity := entities.async_get(entity_id)) is None:
                continue
            own = (
                er.async_entries_for_device(entities, entity.device_id)
                if entity.device_id
                else []
            )
            found |= _shown_as(hass, entity, own)
            break
    return found


@callback
def _sirens(
    hass: HomeAssistant, entry: ConfigEntry[Any], ids: dict[str, str]
) -> tuple[set[str], set[str]]:
    """Return the devices and the switches an alarm system hangs on.

    From what the user said, not from what the gateway told, so that it holds at
    any time: the page never offers to switch them.
    """
    entities = er.async_get(hass)
    devices: set[str] = set()
    switches: set[str] = set()
    for output in async_alarm_outputs_anywhere(hass):
        address, _, channel = output.partition("_")
        if (key := ids.get(address)) is None:
            continue
        devices.add(key)
        own = er.async_entries_for_device(entities, key)
        named = [
            entity
            for entity in own
            if entity.platform == DOMAIN and entity.domain == "switch"
        ]
        several = any(entity.unique_id.endswith("_ch0") for entity in named)
        for entity in named:
            if several and not entity.unique_id.endswith(f"_ch{channel}"):
                continue
            switches |= _shown_as(hass, entity, own)
    return devices, switches


def _fail(
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
    err: HouseError | FloorPlanError,
) -> None:
    connection.send_error(msg["id"], err.code, err.code)


@websocket_api.websocket_command({vol.Required("type"): f"{COMMAND}/get"})
@websocket_api.async_response
@logged_async
async def _get(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Send the floors with the devices on them, named as in Home Assistant.

    Every user may ask, so no address of a device and no gateway is in it.
    """
    try:
        store = _shown_store(hass)
    except HouseError as err:
        _fail(connection, msg, err)
        return
    floors: list[dict[str, Any]] = []
    known: dict[str, Known] = {}
    heating: dict[str, Any] = {}
    locked: set[str] = set()
    own: set[str] = set()
    waiting = False
    by_entry: dict[str, dict[str, str]] = {}
    for entry in _entries(hass):
        ids = by_entry[entry.entry_id] = _registered(hass, entry)
        own.update(ids.values())
        told, warm = _told(hass, entry, ids)
        waiting = waiting or entry.state is not ConfigEntryState.LOADED
        for key in ids.values():
            # What it told before counts while it cannot be asked.
            if (one := told.get(key) or store.known.get(key)) is not None:
                known[key] = one
        heating |= {
            key: value
            for key, value in warm.items()
            if _may_read(hass, connection.user, key)
        }
        devices, switches = _sirens(hass, entry, ids)
        locked |= switches
        for key in devices:
            known.setdefault(key, {"symbol": SIREN, "alarms": []})
    store.async_remember(known)
    for entry, floor in await _floors(hass):
        ids = by_entry.get(entry.entry_id, {})
        places: dict[str, Place] = {
            ids[device]: at for device, at in floor["places"].items() if device in ids
        }
        floors.append(
            {
                **{key: value for key, value in floor.items() if key != "signs"},
                "entry_id": entry.entry_id,
                "places": {**store.places.get(floor["id"], {}), **places},
            }
        )
    connection.send_result(
        msg["id"],
        sendable(
            {
                "floors": floors,
                "own": sorted(own),
                "symbols": {
                    key: known[key]["symbol"] if key in known else UNKNOWN
                    for key in sorted(own)
                },
                "alarms": {
                    key: one["alarms"] for key, one in known.items() if one["alarms"]
                },
                "locked": sorted(locked),
                "heating": heating,
                "links": _links(hass, by_entry),
                "waiting": waiting,
                # Whether this user may add devices of other integrations.
                "admin": connection.user.is_admin,
                "automations": _sees_automations(store, connection),
                # One that is gone from Home Assistant has no button.
                "scenes": [scene for scene in store.scenes if hass.states.get(scene)],
            }
        ),
    )


@websocket_api.websocket_command(
    {vol.Required("type"): f"{COMMAND}/image", vol.Required("image_id"): str}
)
@websocket_api.async_response
@logged_async
async def _image(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Send the picture of a floor that is shown."""
    try:
        _shown_store(hass)
        for entry, floor in await _floors(hass):
            image = floor["image"]
            if image is None or image["id"] != msg["image_id"]:
                continue
            data = await async_image(hass, entry.entry_id, image["id"])
            if data is not None:
                connection.send_result(msg["id"], {"data": data})
                return
        raise HouseError("not_found")
    except (HouseError, FloorPlanError) as err:
        _fail(connection, msg, err)


@websocket_api.websocket_command({vol.Required("type"): f"{COMMAND}/automations"})
@websocket_api.async_response
@logged_async
async def _automations(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Send which automation switches what."""
    try:
        if not _sees_automations(_shown_store(hass), connection):
            raise HouseError("not_shared")
    except HouseError as err:
        _fail(connection, msg, err)
        return
    connection.send_result(
        msg["id"], {"automations": async_automations(hass, connection.user)}
    )


@websocket_api.websocket_command({vol.Required("type"): f"{COMMAND}/answers"})
@callback
@logged
def _answers(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Tell whether devices report after a command. Nothing is asked for that."""
    try:
        _shown_store(hass)
    except HouseError as err:
        _fail(connection, msg, err)
        return

    @callback
    def _answer(eag_id: str, device_id: str, channel_id: int, answered: bool) -> None:
        may = connection.user.permissions.check_entity
        if entities := sorted(
            entity
            for entity in _output_entities(hass, eag_id, device_id, channel_id)
            if may(entity, POLICY_READ)
        ):
            connection.send_message(
                websocket_api.event_message(
                    msg["id"], {"entities": entities, "answered": answered}
                )
            )

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(
        hass, SIGNAL_COMMAND_ANSWER, _answer
    )
    connection.send_result(msg["id"])


@websocket_api.websocket_command({vol.Required("type"): f"{COMMAND}/goals"})
@callback
@logged
def _goals(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Tell for what position the moving blinds head, whoever sent them there.

    All the way up or down is left out: the direction already says it.
    """
    try:
        _shown_store(hass)
    except HouseError as err:
        _fail(connection, msg, err)
        return
    told: dict[str, int] | None = None

    @callback
    def _tell(_: str | None = None) -> None:
        nonlocal told
        may = connection.user.permissions.check_entity
        goals = {
            entity: percent
            for entry in _entries(hass)
            if entry.state is ConfigEntryState.LOADED
            for (device_id, channel), percent in (
                entry.runtime_data.coordinator.cover_goals.items()
            )
            if 0 < percent < 100
            for entity in _output_entities(
                hass, entry.data[CONF_EAG_ID], device_id, channel
            )
            if may(entity, POLICY_READ)
        }
        if goals != told:
            told = goals
            connection.send_message(
                websocket_api.event_message(msg["id"], {"goals": goals})
            )

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(
        hass, SIGNAL_COVER_GOALS, _tell
    )
    connection.send_result(msg["id"])
    _tell()


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): f"{COMMAND}/show", vol.Required("on"): bool}
)
@websocket_api.async_response
@logged_async
async def _show(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Switch the page in the sidebar on or off."""
    try:
        await hass.data[DATA_HOUSE].async_show(msg["on"])
    except HouseError as err:
        _fail(connection, msg, err)
        return
    _update_panel(hass)
    connection.send_result(msg["id"], {"shown": msg["on"]})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): f"{COMMAND}/share_automations", vol.Required("on"): bool}
)
@websocket_api.async_response
@logged_async
async def _share_automations(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Show the automations to every user, or only to administrators."""
    try:
        await _shown_store(hass).async_share_automations(msg["on"])
    except HouseError as err:
        _fail(connection, msg, err)
        return
    connection.send_result(msg["id"], {"shared": msg["on"]})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{COMMAND}/scenes",
        # Checked below: Home Assistant logs what a schema refuses.
        vol.Required("scenes"): object,
    }
)
@websocket_api.async_response
@logged_async
async def _scenes(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Choose the scenes and scripts that get a button above the plan.

    The page starts them with the action of Home Assistant, which decides
    whether the user may. Nothing is started here.
    """
    try:
        store = _shown_store(hass)
        scenes = valid_scenes(msg["scenes"])
        if scenes is None:
            raise HouseError("bad_scenes")
        if any(hass.states.get(scene) is None for scene in scenes):
            raise HouseError("not_found")
        await store.async_set_scenes(scenes)
    except HouseError as err:
        _fail(connection, msg, err)
        return
    connection.send_result(msg["id"], {"scenes": scenes})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{COMMAND}/place",
        vol.Required("floor_id"): str,
        # Checked below: Home Assistant logs what a schema refuses.
        vol.Required("places"): object,
    }
)
@websocket_api.async_response
@logged_async
async def _place(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Put devices of other integrations on a floor; None takes one away."""
    try:
        store = _shown_store(hass)
        floors = {floor["id"] for _, floor in await _floors(hass)}
        if msg["floor_id"] not in floors:
            raise HouseError("not_found")
        changes = _changes(hass, msg["places"])
        await store.async_place(msg["floor_id"], changes)
    except (HouseError, FloorPlanError) as err:
        _fail(connection, msg, err)
        return
    connection.send_result(msg["id"])


@callback
def _changes(hass: HomeAssistant, wanted: object) -> dict[str, Place | None]:
    """Return the places if all of them are for devices of other integrations."""
    if not isinstance(wanted, dict):
        raise HouseError("bad_place")
    changes: dict[str, Place | None] = {}
    for name, at in wanted.items():
        if (key := valid_key(name)) is None:
            raise HouseError("bad_place")
        place = None
        if at is not None:
            if (place := valid_place(at)) is None:
                raise HouseError("bad_place")
            if not async_is_other(hass, key):
                raise HouseError("not_found")
        changes[key] = place
    return changes
