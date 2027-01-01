"""Templates: settings of an actuator, kept under a name.

A template holds plain settings and the type of device they are for. It names no
device, so it outlives the one it was made from and a gateway that is replaced.
Writing one works like copying settings, see ``settings_copy.py``.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable, Mapping
from typing import Any, NotRequired, TypedDict, cast
from uuid import uuid4

from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.util.hass_dict import HassKey

from ..const import DOMAIN
from .gateway_engine import as_object, as_objects, as_text
from .saved_device import setting_text
from .settings_copy import copyable, shown_settings
from .texts import tr

_LOGGER = logging.getLogger(__name__)

MAX_NAME = 60
MAX_TEXT = 200
MAX_SETTINGS = 100
MAX_NUMBER = 10**9
MAX_TEMPLATES = 200
ID_RE = re.compile(r"[0-9a-f]{32}")


class SettingTemplate(TypedDict):
    """Settings under a name, for one type of actuator."""

    id: str
    name: str
    type: str
    eep: str | None
    parameters: dict[str, Any]
    units: NotRequired[dict[str, str]]


class TemplateError(Exception):
    """A template cannot be used or stored; the text is meant for the user."""


def clean_name(name: str) -> str:
    """Return a name as it is stored: one line without spaces around it."""
    return " ".join(name.split())


def _is_text(value: Any, longest: int = MAX_TEXT) -> bool:
    return isinstance(value, str) and 0 < len(value) <= longest and value.isprintable()


def _is_value(value: Any) -> bool:
    if isinstance(value, (bool, str)):
        return isinstance(value, bool) or _is_text(value)
    # Leaves out NaN and infinity, and numbers too long to calculate with.
    return isinstance(value, (int, float)) and abs(value) < MAX_NUMBER


def valid_template(record: Any) -> bool:
    """Whether a record is a template as this file writes it.

    It can come from a backup that was uploaded. Only settings that can be copied
    pass, so no backup brings in the name, an ID or a key of a device.
    """
    if not isinstance(record, dict):
        return False
    parameters, units = record.get("parameters"), record.get("units", {})
    return (
        isinstance(record.get("id"), str)
        and ID_RE.fullmatch(record["id"]) is not None
        and _is_text(record.get("name"), MAX_NAME)
        and record["name"] == clean_name(record["name"])
        and _is_text(record.get("type"))
        and (record.get("eep") is None or _is_text(record["eep"]))
        and isinstance(parameters, dict)
        and 0 < len(parameters) <= MAX_SETTINGS
        and copyable(parameters) == parameters
        and all(_is_text(k) and _is_value(v) for k, v in parameters.items())
        and isinstance(units, dict)
        and units.keys() <= parameters.keys()
        and all(_is_text(unit) for unit in units.values())
    )


def as_template(record: Mapping[str, Any]) -> SettingTemplate:
    """Return a copy with the fields of a template and nothing else."""
    if not valid_template(record):
        raise TemplateError(tr("This template is damaged."))
    template: dict[str, Any] = {key: record[key] for key in ("id", "name", "type")}
    return cast(
        "SettingTemplate",
        {
            **template,
            "eep": record.get("eep"),
            "parameters": dict(record["parameters"]),
            "units": dict(record.get("units", {})),
        },
    )


def choices(document: Mapping[str, Any], keys: Iterable[str]) -> dict[str, Any]:
    """Return which values a device accepts for these settings, for the page."""
    wanted = set(keys)
    found: dict[str, Any] = {}
    for entry in as_objects(document.get("parameters")):
        if (key := as_text(entry.get("key"))) not in wanted:
            continue
        values = as_objects(entry.get("values"))
        ranges = [as_object(v["range"]) for v in values if "range" in v]
        found[str(key)] = {
            "values": [v["value"] for v in values if _is_value(v.get("value"))],
            "range": next(
                (
                    {name: area.get(name) for name in ("min", "max", "step")}
                    for area in ranges
                    if _is_value(area.get("min")) and _is_value(area.get("max"))
                ),
                None,
            ),
        }
    return found


def editable_settings(
    parameters: Mapping[str, Any], units: Mapping[str, str], found: Mapping[str, Any]
) -> list[dict[str, Any]]:
    """Return settings for the page to change them, ``found`` as from ``choices``."""
    return [
        {
            **shown,
            "raw": parameters[shown["key"]],
            "unit": units.get(shown["key"]),
            "range": (choice := found.get(shown["key"], {})).get("range"),
            "values": [
                {"value": value, "text": setting_text(shown["key"], value)}
                for value in choice.get("values", [])
            ],
        }
        for shown in shown_settings(parameters, units)
    ]


class SettingTemplates:
    """All templates, in a file of Home Assistant that its backup holds."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Prepare the file; it is read when it is needed first."""
        self._store: Store[dict[str, SettingTemplate]] = Store(
            hass, 1, f"{DOMAIN}.setting_templates"
        )
        self._data: dict[str, SettingTemplate] | None = None
        # What this version cannot use stays in the file as it is.
        self._left_out: dict[str, Any] = {}

    async def async_all(self) -> dict[str, SettingTemplate]:
        """Return all templates by ID.

        A file that cannot be read is an error: with an empty list, the next
        change would overwrite it.
        """
        if self._data is None:
            try:
                loaded = await self._store.async_load() or {}
            except HomeAssistantError as err:
                raise TemplateError(
                    tr("The templates cannot be read. See the Home Assistant log.")
                ) from err
            if not isinstance(loaded, dict):
                # Not written by this page; the next change must not replace it.
                raise TemplateError(
                    tr("The templates cannot be read. See the Home Assistant log.")
                )
            # Two callers can have waited for the file.
            if self._data is None:
                self._data = {
                    key: as_template(record)
                    for key, record in loaded.items()
                    if valid_template(record) and record["id"] == key
                }
                self._left_out = {
                    key: record
                    for key, record in loaded.items()
                    if key not in self._data
                }
                if self._left_out:
                    _LOGGER.warning(
                        "%s of %s templates for settings are damaged and left out",
                        len(self._left_out),
                        len(loaded),
                    )
        return dict(self._data)

    async def async_get(self, template_id: str) -> SettingTemplate:
        """Return one template."""
        if (found := (await self.async_all()).get(template_id)) is None:
            raise TemplateError(tr("This template no longer exists."))
        return found

    async def async_shown(self) -> list[dict[str, Any]] | None:
        """Return the templates for the page, None if they cannot be read."""
        try:
            templates = (await self.async_all()).values()
        except TemplateError:
            return None
        return [
            {
                "id": template["id"],
                "name": template["name"],
                "type": template["type"],
                "settings": shown_settings(
                    template["parameters"], template.get("units", {})
                ),
            }
            for template in sorted(templates, key=lambda t: t["name"].casefold())
        ]

    async def async_save(self, record: Mapping[str, Any]) -> None:
        """Add a template, or replace the one with the same ID."""
        template = as_template(record)
        present = await self.async_all()
        key, name = template["id"], template["name"].casefold()
        if any(t["name"].casefold() == name for k, t in present.items() if k != key):
            raise TemplateError(
                tr("There is already a template named “{name}”.", name=template["name"])
            )
        if key not in present and len(present) >= MAX_TEMPLATES:
            raise TemplateError(
                tr("There are too many templates. Delete one that you do not need.")
            )
        await self._async_store({**present, key: template})

    async def async_delete(self, template_id: str) -> None:
        """Delete a template; what was written with it stays on the devices."""
        present = await self.async_all()
        if present.pop(template_id, None) is not None:
            await self._async_store(present)

    async def _async_store(self, data: dict[str, SettingTemplate]) -> None:
        # Before it waits, so that a second change builds on this one.
        self._data = data
        await self._store.async_save({**self._left_out, **data})


def new_template(
    name: str,
    device_type: str,
    eep: str | None,
    parameters: Mapping[str, Any],
    units: Mapping[str, str],
    template_id: str | None = None,
) -> SettingTemplate:
    """Build a template from settings that were read."""
    if not (name := clean_name(name)):
        raise TemplateError(tr("Give the template a name."))
    if not _is_text(name, MAX_NAME):
        raise TemplateError(
            tr("The name can have at most {number} characters.", number=MAX_NAME)
        )
    return as_template(
        {
            "id": template_id or uuid4().hex,
            "name": name,
            "type": device_type,
            "eep": eep,
            "parameters": dict(parameters),
            "units": {key: units[key] for key in parameters if key in units},
        }
    )


DATA_TEMPLATES: HassKey[SettingTemplates] = HassKey(f"{DOMAIN}_setting_templates")


@callback
def async_setting_templates(hass: HomeAssistant) -> SettingTemplates:
    """Return the templates; the page and a restore have to use the same ones."""
    if DATA_TEMPLATES not in hass.data:
        hass.data[DATA_TEMPLATES] = SettingTemplates(hass)
    return hass.data[DATA_TEMPLATES]
