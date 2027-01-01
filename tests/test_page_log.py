"""What the pages write to the debug log, and what they must never write."""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from homeassistant.auth.models import User
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from custom_components.opus_greennet import page_log
from custom_components.opus_greennet.const import DOMAIN
from custom_components.opus_greennet.page_log import (
    describe,
    device_text,
    error_text,
    safe_text,
)
from tests.fake_gateway import EURID, FakeGateway, device_object
from tests.ha_helpers import setup_bridge
from tests.test_system_check import admin, page  # noqa: F401

DEVICE = "0581AB01"
FOREIGN = "FEFE1234"


@pytest.fixture
async def entry(hass: HomeAssistant, gateway: FakeGateway, admin: User) -> Any:  # noqa: F811
    gateway.devices = [device_object(DEVICE, "D2-01-01", friendly_id="Dose")]
    return await setup_bridge(hass, gateway)


@pytest.fixture
def lines(caplog: pytest.LogCaptureFixture) -> Any:
    """Return what the pages have logged so far."""
    caplog.set_level(logging.DEBUG, logger="custom_components.opus_greennet")

    def read() -> str:
        return "\n".join(
            record.getMessage()
            for record in caplog.records
            if record.name == page_log.__name__
        )

    return read


async def test_ids_of_gateways_and_foreign_addresses_are_not_logged(
    hass: HomeAssistant, entry: Any
) -> None:
    text = safe_text(hass, f"{EURID.lower()} at 127.0.0.1: {DEVICE}, {FOREIGN}\nnext")
    assert text == f"<gateway-id> at <gateway-address>: {DEVICE}, …1234 next"
    assert safe_text(hass, "FE:FE:12:34 fe-fe-12-34") == "…1234 …1234"
    assert safe_text(hass, "05:81:AB:01") == "05:81:AB:01"
    # Nothing that only looks similar.
    backup = "gateway-20261226-101112-ab12"
    assert safe_text(hass, backup) == backup
    assert safe_text(hass, "2026-12-26 10:11:12") == "2026-12-26 10:11:12"
    # An ID is found before the text is cut.
    long = safe_text(hass, "x" * 296 + " " + EURID)
    assert EURID[:3] not in long
    assert len(long) == page_log.LONGEST_TEXT + 1

    assert device_text(hass, EURID) == "<gateway-id>"
    assert device_text(hass, DEVICE) == DEVICE
    assert device_text(hass, FOREIGN) == "…1234"


async def test_the_address_of_the_gateway_is_not_logged(
    hass: HomeAssistant, entry: Any
) -> None:
    """Also with a host name, and that of a gateway from a backup."""

    def named(host: str) -> None:
        hass.config_entries.async_update_entry(entry, data={**entry.data, "host": host})

    named("opus.home.example.org")
    assert safe_text(hass, "host OPUS.home.example.org:8080 is off") == (
        "host <gateway-address>:8080 is off"
    )
    named("gateway")
    assert safe_text(hass, "The gateway: host gateway:8080") == (
        "The gateway: host <gateway-address>:8080"
    )
    assert safe_text(hass, "gateway 192.168.7.9, version 1.21.30.0") == (
        "gateway <address>, version 1.21.30.0"
    )
    assert safe_text(hass, f"0x{FOREIGN}") == "0x…1234"


async def test_only_harmless_values_are_logged(hass: HomeAssistant, entry: Any) -> None:
    text = describe(
        hass,
        {
            "entry_id": "abc",
            "password": "very secret",
            "remanCode": 1234,
            "key": None,
            "name": "Bedroom",
            "apply": True,
            "days": 6,
            "device": EURID,
            "devices": [DEVICE, *[FOREIGN] * 11],
            "settings": ["one", "two"],
            "add": [{"device": FOREIGN}],
            "roles": [1],
            "project": object(),
            "gateways": [{"entry_id": "abc", "title": "Home", "floors": None}],
        },
    )
    assert text == (
        "entry_id=abc password=<hidden> remanCode=<hidden> key=none "
        "name=<7 characters> apply=True days=6 device=<gateway-id> "
        f"devices=[{', '.join([DEVICE, *['…1234'] * 9])}, and 2 more] "
        "settings=[one, two] add=<1 items> roles=<1 items> project=<object> "
        "gateways=[(entry_id=abc title=<4 characters> floors=none)]"
    )


async def test_an_error_is_told_with_its_cause(hass: HomeAssistant, entry: Any) -> None:
    try:
        try:
            raise ValueError("quotes a file")
        except ValueError as err:
            raise HomeAssistantError(f"{EURID} refused") from err
    except HomeAssistantError as err:
        text = error_text(hass, err)
    assert text == "HomeAssistantError: <gateway-id> refused <- ValueError"
    assert error_text(hass, None) == ""


async def test_commands_are_logged_with_their_end(
    hass: HomeAssistant,
    entry: Any,
    page: Any,  # noqa: F811
    lines: Any,
) -> None:
    async with page() as call:
        await call(type=f"{DOMAIN}/link_plan/get")
        await call(
            type=f"{DOMAIN}/system_check/telegrams",
            entry_id=entry.entry_id,
            device_id=EURID,
        )
        with patch(
            "custom_components.opus_greennet.floor_plan.store.Store.async_load",
            side_effect=OSError("disk gone"),
        ):
            await call(
                type=f"{DOMAIN}/floor_plan/save_floor",
                entry_id=entry.entry_id,
                name="Private name",
            )
    text = lines()
    assert "link_plan/get #1 asked" in text
    assert "link_plan/get #1 done duration_ms=" in text
    assert "loaded=True available=True" in text
    assert "device_id=<gateway-id>" in text
    assert "code=not_found message=Unknown device cause=none" in text
    assert "code=unreadable" in text
    assert "cause=FloorPlanError <- OSError: disk gone" in text
    assert EURID not in text
    assert "Private name" not in text


async def test_nothing_is_logged_without_debug_logging(
    hass: HomeAssistant,
    entry: Any,
    page: Any,  # noqa: F811
    lines: Any,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger="custom_components.opus_greennet")
    async with page() as call:
        assert (await call(type=f"{DOMAIN}/link_plan/get"))["success"]
        assert (await call(type=f"{DOMAIN}/system_check"))["success"]
        assert (await call(type=page_log.COMMAND, message="x"))["success"]
    assert lines() == ""


async def test_an_unexpected_error_is_logged_and_passed_on(
    hass: HomeAssistant,
    entry: Any,
    page: Any,  # noqa: F811
    lines: Any,
) -> None:
    async with page() as call:
        with (
            patch(
                "custom_components.opus_greennet.link_plan.async_build_plan",
                side_effect=KeyError(EURID),
            ),
            patch(
                "custom_components.opus_greennet.system_check.async_check_gateway",
                side_effect=KeyError(EURID),
            ),
        ):
            assert not (await call(type=f"{DOMAIN}/link_plan/get"))["success"]
            assert not (await call(type=f"{DOMAIN}/system_check"))["success"]
    text = lines()
    assert "link_plan/get #1 failed" in text
    assert "system_check #2 failed" in text
    assert text.count("cause=KeyError") == 2
    assert EURID not in text


async def test_errors_in_the_browser_are_logged(
    hass: HomeAssistant,
    entry: Any,
    page: Any,  # noqa: F811
    lines: Any,
) -> None:
    async with page() as call:
        await call(
            type=page_log.COMMAND,
            page="floor-plan",
            kind="error",
            name="TypeError",
            message=f"no {EURID} at https://home.example.org/opus.js",
            places=["opus-floor-plan-panel.js:12:5", "http://10.0.0.1/x.js", 7],
            browser="Test",
        )
        # It quotes the file.
        await call(type=page_log.COMMAND, name="SyntaxError", message="deviceKey 12")
        # Made up by somebody: never refused, as Home Assistant would log all of it.
        await call(
            type=page_log.COMMAND, name="a\nb", message=5, places="x", kind=["y"]
        )
    first, second, third = lines().splitlines()
    assert first.endswith(
        "page=floor-plan kind=error TypeError: no <gateway-id> at "
        "<home-assistant>/opus.js at=opus-floor-plan-panel.js:12:5 browser=Test"
    )
    assert "SyntaxError: <hidden>" in second
    assert "deviceKey" not in second
    assert "Error: " in third


async def test_errors_in_the_browser_come_from_administrators_only(
    hass: HomeAssistant,
    entry: Any,
    page: Any,  # noqa: F811
    lines: Any,
) -> None:
    user = await hass.auth.async_create_user("Guest", group_ids=["system-users"])
    async with page(user) as call:
        answer = await call(type=page_log.COMMAND, message="x")
    assert answer["error"]["code"] == "unauthorized"
    assert lines() == ""


async def test_every_command_of_the_page_is_logged(
    hass: HomeAssistant, entry: Any
) -> None:
    """A new command must not be forgotten."""
    commands = {
        name: handler
        for name, (handler, _) in hass.data["websocket_api"].items()
        if name.startswith(f"{DOMAIN}/")
    }
    assert len(commands) > 20
    for name, handler in commands.items():
        files = set()
        step = handler
        while step is not None:
            files.add(step.__code__.co_filename)
            step = getattr(step, "__wrapped__", None)
        assert page_log.__file__ in files, name


def test_every_caught_error_of_the_page_is_passed_on() -> None:
    """Or the comment next to it says why it is not worth a line."""
    silent = []
    for file in sorted(Path(page_log.__file__).parent.rglob("frontend/opus-*.js")):
        if file.name.startswith(
            (
                "opus-pdf",
                "opus-floor-plan",
                "opus-plan-tools",
                "opus-plan-rooms",
                "opus-plan-house",
                "opus-plan-links",
                "opus-plan-placing",
                "opus-electric",
            )
        ):
            continue
        rows = file.read_text(encoding="utf-8").splitlines()
        for number, row in enumerate(rows):
            if not re.search(r"\} catch( \(\w+\))? \{", row):
                continue
            block = "\n".join(rows[number + 1 : number + 4])
            if not re.search(r"opus-page-error|_fail\(|_report\(|throw |//", block):
                silent.append(f"{file.name}:{number + 1}")
    assert silent == ["opus-start-panel.js:337"]  # A browser without a store.
