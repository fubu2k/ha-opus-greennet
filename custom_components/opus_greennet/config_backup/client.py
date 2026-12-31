"""Home Assistant's own API, called in-process on behalf of an administrator.

The backup engine speaks the WebSocket and REST API. The command and view
handlers are called directly with the user who pressed the button, so their
validation and permission checks stay in force and no token exists.
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
from collections.abc import Coroutine, Iterable, Mapping
from typing import Any

from aiohttp import web
from homeassistant.auth.models import User
from homeassistant.components import websocket_api
from homeassistant.components.websocket_api.connection import ActiveConnection
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_NAME, __version__
from homeassistant.core import HomeAssistant
from homeassistant.helpers.http import KEY_AUTHENTICATED, KEY_HASS
from homeassistant.loader import async_get_integration
from homeassistant.util.aiohttp import MockRequest
from yarl import URL

from ..alarm_outputs import alarm_outputs, async_store_alarms
from ..const import CONF_FIND_EXCLUDED, DOMAIN
from ..device_notes import async_store_notes, device_notes
from ..floor_plan.store import (
    GATEWAY,
    FloorPlanError,
    Place,
    SavedFloor,
    async_export,
    async_floor_ids,
    async_floors,
    async_import,
    placeable,
)
from ..house.store import (
    DATA_HOUSE,
    HouseError,
    async_is_other,
    valid_key,
)
from .ha_engine import TRAVEL_TIMES, HAError, OtherBrand
from .settings_templates import TemplateError, async_setting_templates
from .texts import tr

_LOGGER = logging.getLogger(__name__)

COMMAND_TIMEOUT = 120.0


class _InternalRequest(MockRequest):
    """A request that never left Home Assistant, made by ``user``."""

    def __init__(
        self, hass: HomeAssistant, user: User, method: str, path: str, body: bytes
    ) -> None:
        super().__init__(
            body,
            "opus_greennet",
            method=method,
            headers={"Content-Type": "application/json"},
            url=path,
        )
        self.app = {KEY_HASS: hass}
        self.rel_url = URL(path)
        self.path = self.rel_url.path
        self.match_info: Any = {}
        self._values: dict[str, Any] = {KEY_AUTHENTICATED: True, "hass_user": user}

    def __getitem__(self, key: str) -> Any:
        return self._values[key]

    def get(self, key: str, default: Any = None) -> Any:
        """Return a request value like aiohttp's mapping interface."""
        return self._values.get(key, default)


class InternalClient:
    """What the engine uses to talk to Home Assistant.

    The engine runs in a worker thread with its own event loop, because it
    walks through every entity and automation. Each call hops to Home
    Assistant's loop and back.
    """

    ha_version = __version__

    def __init__(
        self,
        hass: HomeAssistant,
        user: User,
        stopping: threading.Event | None = None,
    ) -> None:
        """Remember who asked; the engine only runs for administrators.

        Nothing more is asked or written once ``stopping`` is set.
        """
        self._hass = hass
        self._user = user
        self._stopping = stopping

    def missing(self, commands: Iterable[str]) -> list[str]:
        """Return which of these commands this Home Assistant does not know."""
        known = self._hass.data.get(websocket_api.DOMAIN, {})
        return [command for command in commands if command not in known]

    async def ws(self, msg_type: str, **payload: Any) -> Any:
        """Run one WebSocket command and return its result."""
        return await self._on_hass_loop(self._async_ws(msg_type, payload))

    async def rest(
        self, method: str, path: str, payload: Any | None = None
    ) -> tuple[int, Any]:
        """Call a REST view and return status and decoded body."""
        return await self._on_hass_loop(self._async_rest(method, path, payload))

    async def _on_hass_loop[T](self, coro: Coroutine[Any, Any, T]) -> T:
        if self._stopping is not None and self._stopping.is_set():
            # The worker thread is not cancelled with the job. No error: the
            # engine would note it and go on with the next step.
            coro.close()
            raise asyncio.CancelledError
        return await asyncio.wrap_future(
            asyncio.run_coroutine_threadsafe(coro, self._hass.loop)
        )

    @staticmethod
    def _without_ids(path: str) -> str:
        """Return the fixed part of a path; the rest may come from a file."""
        return "/".join(path.split("/")[:5])

    async def helper_options(self, entry_id: str) -> dict[str, Any] | None:
        """Return everything a helper has stored, also what no form shows again.

        Only for helpers: other integrations may keep passwords there.
        """
        return await self._on_hass_loop(self._async_helper_options(entry_id))

    async def _async_helper_options(self, entry_id: str) -> dict[str, Any] | None:
        entry = self._hass.config_entries.async_get_entry(entry_id)
        # With settings in "data" the options alone would look complete. A name is
        # none: it is the title, which the backup holds anyway.
        if entry is None or entry.data.keys() - {CONF_NAME}:
            return None
        integration = await async_get_integration(self._hass, entry.domain)
        if integration.integration_type != "helper":
            return None
        try:
            # As in a file, so that both can be compared.
            options: dict[str, Any] = json.loads(json.dumps(dict(entry.options)))
        except TypeError, ValueError:
            return None
        return options

    async def find_excluded(self, entry_id: str) -> list[str]:
        """Return the actuators a gateway keeps out of "Find an actuator".

        No dialog shows this list in a form the engine could read.
        """
        return await self._on_hass_loop(self._async_find_excluded(entry_id))

    async def exclude_from_find(self, entry_id: str, outputs: Iterable[str]) -> None:
        """Add actuators to that list; nothing is ever taken off it."""
        await self._on_hass_loop(
            self._async_find_excluded(entry_id, frozenset(outputs))
        )

    async def _async_find_excluded(
        self, entry_id: str, add: frozenset[str] = frozenset()
    ) -> list[str]:
        entry = self._hass.config_entries.async_get_entry(entry_id)
        if entry is None or entry.domain != DOMAIN:
            return []
        stored = entry.options.get(CONF_FIND_EXCLUDED)
        if not isinstance(stored, list | tuple):
            stored = []
        known = {item for item in stored if isinstance(item, str)}
        if add - known:
            known |= add
            self._hass.config_entries.async_update_entry(
                entry, options={**entry.options, CONF_FIND_EXCLUDED: sorted(known)}
            )
        return sorted(known)

    async def alarm_outputs(self, entry_id: str) -> list[str]:
        """Return the outputs that an alarm system is connected to."""
        return await self._on_hass_loop(self._async_alarm_outputs(entry_id))

    async def add_alarm_outputs(self, entry_id: str, outputs: Iterable[str]) -> None:
        """Add outputs to them; nothing is ever taken off."""
        await self._on_hass_loop(
            self._async_alarm_outputs(entry_id, frozenset(outputs))
        )

    async def _async_alarm_outputs(
        self, entry_id: str, add: frozenset[str] = frozenset()
    ) -> list[str]:
        entry = self._hass.config_entries.async_get_entry(entry_id)
        if entry is None or entry.domain != DOMAIN:
            return []
        if add:
            async_store_alarms(self._hass, entry, alarm_outputs(entry) | add)
        return sorted(alarm_outputs(entry))

    async def gateway_travel_times(self, entry_id: str) -> Any:
        """Return the travel times of blinds that were entered in Home Assistant."""

        async def read() -> Any:
            entry = self._hass.config_entries.async_get_entry(entry_id)
            if entry is None or entry.domain != DOMAIN:
                return None
            return entry.options.get(TRAVEL_TIMES)

        return await self._on_hass_loop(read())

    async def set_gateway_travel_times(
        self, entry_id: str, times: dict[str, dict[str, float]]
    ) -> bool:
        """Store them; no form does that for all blinds at once."""

        async def write() -> bool:
            entry = self._hass.config_entries.async_get_entry(entry_id)
            if entry is None or entry.domain != DOMAIN:
                return False
            options = {k: v for k, v in entry.options.items() if k != TRAVEL_TIMES}
            if times:
                options[TRAVEL_TIMES] = times
            self._hass.config_entries.async_update_entry(entry, options=options)
            return True

        return await self._on_hass_loop(write())

    async def gateway_notes(self, entry_id: str) -> dict[str, str]:
        """Return the notes about the devices of a gateway."""

        async def read() -> dict[str, str]:
            entry = self._hass.config_entries.async_get_entry(entry_id)
            if entry is None or entry.domain != DOMAIN:
                return {}
            return device_notes(entry)

        return await self._on_hass_loop(read())

    async def set_gateway_notes(self, entry_id: str, notes: dict[str, str]) -> bool:
        """Store them all; False if the gateway is gone."""

        async def write() -> bool:
            entry = self._hass.config_entries.async_get_entry(entry_id)
            if entry is None or entry.domain != DOMAIN:
                return False
            async_store_notes(self._hass, entry, notes)
            return True

        return await self._on_hass_loop(write())

    async def floor_plans(self, entry_id: str) -> list[dict[str, Any]]:
        """Return the floor plans of a gateway with their pictures."""

        async def read() -> list[dict[str, Any]]:
            try:
                plans = await async_export(self._hass, entry_id)
            except FloorPlanError as err:
                raise HAError(tr("The floor plans cannot be read.")) from err
            # As in a file, so that both can be compared.
            shown: list[dict[str, Any]] = json.loads(json.dumps(plans))
            return shown

        return await self._on_hass_loop(read())

    async def floor_devices(self, entry_id: str) -> set[str] | None:
        """Return what can have a place on a plan, None while it is not known."""

        async def read() -> set[str] | None:
            return self._floor_devices(entry_id)

        return await self._on_hass_loop(read())

    def _floor_devices(self, entry_id: str) -> set[str] | None:
        entry = self._hass.config_entries.async_get_entry(entry_id)
        if (
            entry is None
            or entry.domain != DOMAIN
            # Which devices there are is only known while it runs.
            or entry.state is not ConfigEntryState.LOADED
        ):
            return None
        return {GATEWAY, *placeable(entry.runtime_data.coordinator)}

    async def set_floor_plan(
        self, entry_id: str, plan: SavedFloor, *, move: bool
    ) -> bool:
        """Put a floor plan back, in the place of the one with its name.

        Devices that the gateway does not know get no place, and without ``move``
        neither do those that are on another plan. False if it failed.
        """

        async def write() -> bool:
            if (known := self._floor_devices(entry_id)) is None:
                return False
            try:
                await async_import(
                    self._hass,
                    entry_id,
                    plan,
                    replace=True,
                    known=known.__contains__,
                    move=move,
                )
            except FloorPlanError:
                return False
            return True

        return await self._on_hass_loop(write())

    async def other_brands(self, entry_id: str) -> dict[str, OtherBrand] | None:
        """Return the devices of other brands on the plans of a gateway.

        They belong to the house dashboard. None if their places cannot be read.
        """

        async def read() -> dict[str, OtherBrand] | None:
            house = self._hass.data.get(DATA_HOUSE)
            if house is None or not house.readable:
                return None
            try:
                floors = await async_floors(self._hass, entry_id)
            except FloorPlanError:
                return None
            return {
                key: {
                    "name": house.name_of(key),
                    "unit": floor["unit"],
                    "floor": floor["name"],
                    "at": [*at],
                }
                for floor in floors
                for key, at in house.places.get(floor["id"], {}).items()
                # One that is gone has no place that could come back.
                if async_is_other(self._hass, key)
            }

        return await self._on_hass_loop(read())

    async def known_others(self, keys: Iterable[str]) -> set[str]:
        """Return which of these are devices of other brands here."""

        async def read() -> set[str]:
            return {
                key
                for key in keys
                if valid_key(key) and async_is_other(self._hass, key)
            }

        return await self._on_hass_loop(read())

    async def others_elsewhere(self, entry_id: str, keys: Iterable[str]) -> set[str]:
        """Return which of these are on a floor plan of another gateway."""

        async def read() -> set[str]:
            house = self._hass.data.get(DATA_HOUSE)
            if house is None:
                return set()
            try:
                here = {f["id"] for f in await async_floors(self._hass, entry_id)}
            except FloorPlanError:
                return set()
            # The places of a plan that was deleted can still be stored.
            there = await async_floor_ids(self._hass)
            return {
                key
                for floor, places in house.places.items()
                if floor not in here and (there is None or floor in there)
                for key in places.keys() & {*keys}
            }

        return await self._on_hass_loop(read())

    async def set_other_brands(
        self, entry_id: str, changes: Mapping[str, OtherBrand | None]
    ) -> bool:
        """Give these devices their places, None takes one away; all others stay.

        False if the places cannot be stored or a floor plan is missing.
        """

        async def write() -> bool:
            if (house := self._hass.data.get(DATA_HOUSE)) is None:
                return False
            try:
                floors = {
                    (floor["unit"].casefold(), floor["name"].casefold()): floor["id"]
                    for floor in reversed(await async_floors(self._hass, entry_id))
                }
                placed: dict[str, dict[str, Place | None]] = {}
                missing = False
                for key, brand in changes.items():
                    # Which floor does not matter for one that is taken away.
                    floor_id: str | None = ""
                    if brand is not None:
                        floor_id = floors.get(
                            (brand["unit"].casefold(), brand["floor"].casefold())
                        )
                    if floor_id is None:
                        missing = True
                        continue
                    placed.setdefault(floor_id, {})[key] = brand and brand["at"]
                for floor_id, places in placed.items():
                    await house.async_place(floor_id, places)
            except FloorPlanError, HouseError:
                return False
            return not missing

        return await self._on_hass_loop(write())

    async def setting_templates(self) -> list[dict[str, Any]]:
        """Return the templates for settings of actuators."""

        async def read() -> list[dict[str, Any]]:
            templates = await async_setting_templates(self._hass).async_all()
            # As in a file, so that both can be compared.
            shown: list[dict[str, Any]] = json.loads(json.dumps([*templates.values()]))
            return shown

        return await self._templates(read())

    async def save_setting_template(self, template: dict[str, Any]) -> None:
        """Add a template, or replace the one with this ID."""
        await self._templates(async_setting_templates(self._hass).async_save(template))

    async def _templates[T](self, coro: Coroutine[Any, Any, T]) -> T:
        try:
            return await self._on_hass_loop(coro)
        except TemplateError as err:
            raise HAError(str(err)) from err

    async def _async_ws(self, msg_type: str, payload: dict[str, Any]) -> Any:
        answer: asyncio.Future[dict[str, Any]] = self._hass.loop.create_future()

        def receive(message: bytes | str | dict[str, Any]) -> None:
            data = message if isinstance(message, dict) else json.loads(message)
            if data.get("type") == "result" and not answer.done():
                answer.set_result(data)

        connection = ActiveConnection(
            _LOGGER,  # type: ignore[arg-type]
            self._hass,
            receive,
            self._user,
            None,
            None,
        )
        try:
            # Through JSON like a real message, so nothing is shared by reference.
            # id and type come last: no payload field can replace the command.
            connection.async_handle(
                json.loads(json.dumps({**payload, "id": 1, "type": msg_type}))
            )
            async with asyncio.timeout(COMMAND_TIMEOUT):
                data = await answer
        except TimeoutError as err:
            raise HAError(tr("{msg_type}: no answer", msg_type=msg_type)) from err
        finally:
            connection.async_handle_close()
        if not data.get("success"):
            error = data.get("error") or {}
            raise HAError(f"{msg_type}: {error.get('code')} {error.get('message')}")
        return data.get("result")

    async def _async_rest(
        self, method: str, path: str, payload: Any | None
    ) -> tuple[int, Any]:
        body = b"" if payload is None else json.dumps(payload).encode()
        request: Any = _InternalRequest(self._hass, self._user, method, path, body)
        request.match_info = await self._hass.http.app.router.resolve(request)
        try:
            response = await request.match_info.handler(request)
        except web.HTTPException as err:
            return err.status, err.text
        except Exception:
            # Like Home Assistant's own server: one broken flow or view is an
            # answer with an error, not the end of the whole backup.
            _LOGGER.exception("%s %s failed", method, self._without_ids(path))
            return 500, tr("see the Home Assistant log")
        text = getattr(response, "text", None)
        try:
            return response.status, json.loads(text) if text else None
        except json.JSONDecodeError:
            return response.status, text
