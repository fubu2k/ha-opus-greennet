"""The page in the sidebar and its tabs."""

from __future__ import annotations

from typing import Any

import aiohttp
import pytest
from homeassistant.auth.models import User
from homeassistant.components.frontend import DATA_PANELS, async_panel_exists
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant

from custom_components.opus_greennet.bridge_page import (
    DATA_SHOWN,
    DATA_TABS,
    PANEL_ELEMENT,
    PANEL_FILE,
    PANEL_URL_PATH,
    async_setup_bridge_page,
)
from custom_components.opus_greennet.config_backup import PANEL_FILE as BACKUP_FILE
from custom_components.opus_greennet.link_plan import PANEL_FILE as LINKS_FILE
from custom_components.opus_greennet.system_check import PANEL_FILE as CHECK_FILE
from tests.fake_gateway import FakeGateway
from tests.ha_helpers import configure_bridge, setup_bridge
from tests.test_system_check import admin

__all__ = ["admin"]


async def test_no_page_without_the_frontend(hass: HomeAssistant) -> None:
    await async_setup_bridge_page(hass)
    assert DATA_SHOWN not in hass.data


async def test_one_page_with_all_tabs(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
) -> None:
    """There is one sidebar entry, for administrators, while a gateway is set up."""
    entry = await setup_bridge(hass, gateway)
    ours = [
        panel
        for panel in hass.data[DATA_PANELS].values()
        if "opus" in panel.frontend_url_path
    ]
    assert [panel.frontend_url_path for panel in ours] == [PANEL_URL_PATH]
    assert ours[0].require_admin
    assert ours[0].sidebar_title == "Opus GreenNet Bridge"
    config: dict[str, Any] = ours[0].config or {}
    assert config["_panel_custom"]["name"] == PANEL_ELEMENT
    assert [(tab["path"], tab["english"], tab["german"]) for tab in config["tabs"]] == [
        ("backup", "Backup", "Sicherung"),
        ("devices", "Devices", "Geräte"),
        ("links", "Who controls what", "Wer schaltet was"),
    ]
    # The travel times are known, but not shown: this gateway has no blind.
    assert [tab.path for tab in hass.data[DATA_TABS]][-1] == "blind-times"

    # Setting up once more changes nothing.
    await async_setup_bridge_page(hass)
    assert len(hass.data[DATA_TABS]) == 4

    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert not async_panel_exists(hass, PANEL_URL_PATH)
    await configure_bridge(hass, gateway)
    await hass.async_block_till_done()
    assert async_panel_exists(hass, PANEL_URL_PATH)


async def test_every_script_of_the_page_is_served(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
) -> None:
    """The address of each script leads to the file that defines the element."""
    await setup_bridge(hass, gateway)
    config = hass.data[DATA_PANELS][PANEL_URL_PATH].config or {}
    frame = config["_panel_custom"]
    scripts = {frame["name"]: frame["module_url"]} | {
        tab["element"]: tab["module_url"] for tab in config["tabs"]
    }
    await hass.http.start()
    try:
        async with aiohttp.ClientSession() as session:
            for element, url in scripts.items():
                async with session.get(
                    f"http://127.0.0.1:{hass.http.server_port}{url}"
                ) as response:
                    assert response.status == 200
                    source = await response.text()
                assert f'customElements.define("{element}"' in source
    finally:
        await hass.http.stop()


@pytest.mark.parametrize(
    "part",
    [
        "async_setup_backup_page",
        "async_setup_system_check",
        "async_setup_link_plan",
        "async_setup_bridge_page",
    ],
)
async def test_the_gateway_works_when_a_part_of_the_page_fails(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    part: str,
) -> None:
    async def fail(hass: HomeAssistant) -> None:
        raise OSError("not readable")

    monkeypatch.setattr(f"custom_components.opus_greennet.{part}", fail)
    entry = await setup_bridge(hass, gateway)
    assert entry.state is ConfigEntryState.LOADED
    assert "could not be set up" in caplog.text
    shown = part != "async_setup_bridge_page"
    assert async_panel_exists(hass, PANEL_URL_PATH) is shown


@pytest.mark.parametrize("file", [BACKUP_FILE, CHECK_FILE, LINKS_FILE])
def test_every_tab_has_a_place_for_the_tabs(file: Any) -> None:
    assert 'el("slot", { name: "tabs" })' in file.read_text(encoding="utf-8")


def test_the_frame_never_writes_html() -> None:
    page = PANEL_FILE.read_text(encoding="utf-8")
    for unsafe in ("innerHTML", "outerHTML", "insertAdjacentHTML", "eval("):
        assert unsafe not in page


def test_a_backup_that_can_be_undone_has_room_for_its_name_on_a_phone() -> None:
    """Its button goes below the name and not beside it."""
    page = "".join(
        path.read_text(encoding="utf-8")
        for path in sorted(BACKUP_FILE.parent.glob("opus-backup-*.js"))
    )
    assert '`item${backup.safety ? " safety" : ""}`' in page
    phone = page.split("@media (max-width: 600px) {")[1].split("\n  }\n")[0]
    assert ".item.safety { flex-wrap: wrap;" in phone
    assert ".item.safety .open { flex-basis: 100%; }" in phone
