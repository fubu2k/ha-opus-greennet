"""Notes people write about their devices."""

from __future__ import annotations

import json
import logging
from types import SimpleNamespace
from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from custom_components.opus_greennet import async_remove_config_entry_device
from custom_components.opus_greennet.const import DOMAIN
from custom_components.opus_greennet.device_notes import (
    CONF_DEVICE_NOTES,
    MAX_NOTE_LENGTH,
    async_set_note,
    clean_note,
    device_notes,
    valid_notes,
)
from custom_components.opus_greennet.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.opus_greennet.system_check import COMMAND_NOTE
from tests.fake_gateway import FakeGateway, device_object
from tests.ha_helpers import setup_bridge
from tests.test_system_check import admin, page  # noqa: F401

DEVICE = "0581AB01"
TEXT = "Dose hinter dem Schrank"


@pytest.mark.parametrize(
    ("text", "note"),
    [
        ("  Dose\t1 \r\n\r\nPumpe \n", "Dose 1\n\nPumpe"),
        ("a\x00b\x1b[31m\u202ec", "ab[31mc"),
        ("👩\u200d🔧", "👩\u200d🔧"),
        ("<b>x</b>", "<b>x</b>"),
        (" \n ", ""),
        ("Pumpe\u00a0im\u2003Keller", "Pumpe im Keller"),
    ],
)
def test_only_what_can_be_seen_is_kept(text: str, note: str) -> None:
    assert clean_note(text) == note


def test_what_a_file_holds_is_checked() -> None:
    odd: dict[Any, Any] = {
        DEVICE: TEXT,
        "0581AB02": 5,
        "0581AB03": " ",
        "0581AB04": "x" * (MAX_NOTE_LENGTH + 1),
        "somewhere": TEXT,
        7: TEXT,
    }
    assert valid_notes(odd) == {DEVICE: TEXT}
    assert valid_notes(None) == valid_notes([TEXT]) == {}


async def test_a_note_is_kept_and_removed(
    hass: HomeAssistant,
    gateway: FakeGateway,
    page: Any,  # noqa: F811
    caplog: pytest.LogCaptureFixture,
) -> None:
    """It stays while the gateway does not list the device, and is never logged."""
    caplog.set_level(logging.DEBUG)
    gateway.devices = [device_object(DEVICE, "D2-01-01", friendly_id="Dose")]
    entry = await setup_bridge(hass, gateway)
    target = {"type": COMMAND_NOTE, "entry_id": entry.entry_id, "device_id": DEVICE}
    async with page() as call:

        async def shown() -> str:
            answer = await call()
            (found,) = answer["result"]["gateways"][0]["devices"]
            return str(found["note"])

        assert await shown() == ""
        answer = await call(**target, note=f" {TEXT} ")
        assert answer["result"] == {"note": TEXT}
        assert await shown() == TEXT
        long = "geheim" * MAX_NOTE_LENGTH
        assert (await call(**target, note=long))["error"]["code"] == "too_long"
        for wrong in ({"device_id": "0581ABFF"}, {"entry_id": "gone"}):
            answer = await call(**(target | wrong), note=TEXT)
            assert answer["error"]["code"] == "not_found"
        assert device_notes(entry) == {DEVICE: TEXT}

        gateway.devices = []
        await hass.config_entries.async_reload(entry.entry_id)
        assert device_notes(entry) == {DEVICE: TEXT}
        diagnostics = await async_get_config_entry_diagnostics(hass, entry)
        assert TEXT not in json.dumps(diagnostics, default=str)
        assert (await call(**target, note=""))["result"] == {"note": ""}
        assert CONF_DEVICE_NOTES not in entry.options
    # Home Assistant itself logs every message if its debug log is switched on.
    ours = [r for r in caplog.records if "websocket_api" not in r.name]
    assert not [r.name for r in ours if TEXT in r.getMessage()]
    assert "geheimgeheim" not in "".join(r.getMessage() for r in ours)


async def test_only_administrators_write_notes(
    hass: HomeAssistant,
    gateway: FakeGateway,
    page: Any,  # noqa: F811
) -> None:
    gateway.devices = [device_object(DEVICE, "D2-01-01")]
    entry = await setup_bridge(hass, gateway)
    user = await hass.auth.async_create_user("User", group_ids=["system-users"])
    async with page(user) as call:
        answer = await call(
            type=COMMAND_NOTE, entry_id=entry.entry_id, device_id=DEVICE, note=TEXT
        )
    assert answer["error"]["code"] == "unauthorized"
    assert device_notes(entry) == {}


async def test_deleting_the_device_deletes_its_note(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    gateway.devices = [device_object(DEVICE, "D2-01-01")]
    entry = await setup_bridge(hass, gateway)
    async_set_note(hass, entry, DEVICE, TEXT)
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, f"{gateway.eurid}_{DEVICE}"), entry.entry_id
    )
    assert device is not None
    assert await async_remove_config_entry_device(hass, entry, device)
    assert device_notes(entry) == {}


def test_ids_are_compared_without_regard_to_case() -> None:
    entry: Any = SimpleNamespace(options={CONF_DEVICE_NOTES: {DEVICE.lower(): TEXT}})
    assert device_notes(entry) == {DEVICE: TEXT}
